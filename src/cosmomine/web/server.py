"""Local web interface. Presentation only: every operation goes through the service module.

Listens on 127.0.0.1 only. Secrets arrive in request bodies, are used and dropped:
they are never logged, stored, or put in a URL.
"""

from __future__ import annotations

import base64
import hmac
import logging
import secrets
import subprocess
import sys
import threading
import webbrowser
from datetime import UTC, datetime
from typing import Any

from flask import Flask, Response, jsonify, render_template_string, request
from werkzeug.exceptions import HTTPException

from .. import __version__
from ..astro.catalogue import FIELD_UNITS, Catalogue
from ..astro.epoch import julian_year_from_utc
from ..astro.ingest import PM_CONVENTIONS
from ..astro.mapping import ORDERINGS, PROPAGATIONS, RANKINGS, MappingConfig, Selection
from ..astro.units import allowed_units
from ..crypto.envelope import SUITES
from ..crypto.keys import MIN_PASSPHRASE, SecretKey, generate_key, generate_key_with_observations, protect_key, unprotect_key
from ..crypto.representation import REPRESENTATIONS
from ..entropy.sources import flux_low_bits, load_observations
from ..errors import CosmomineError, ValidationError
from ..experiments import runner
from ..service import REPLAY_POLICIES, Cosmomine, bundled_data

MAX_REQUEST = 96 * 1024 * 1024
log = logging.getLogger("cosmomine")


class _Jobs:
    """At most one experiment at a time, in its own process so that timings are not disturbed."""

    def __init__(self, app: Cosmomine) -> None:
        self._app, self._lock = app, threading.Lock()
        self._process: subprocess.Popen[bytes] | None = None
        self._name = ""

    def start(self, name: str) -> None:
        if name not in runner.EXPERIMENTS:
            raise ValidationError("unknown experiment")
        with self._lock:
            if self._process and self._process.poll() is None:
                raise ValidationError(f"the {self._name} experiment is still running")
            self._name = name
            self._process = subprocess.Popen(
                [sys.executable, "-m", "cosmomine", "--home", str(self._app.home), "experiment", name],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )  # fmt: skip

    def state(self) -> dict[str, Any]:
        with self._lock:
            if self._process is None:
                return {"name": None, "running": False, "failed": False}
            code = self._process.poll()
            # Exit code 1 means the run finished but a check inside it failed; the report shows which.
            return {"name": self._name, "running": code is None, "failed": code not in (None, 0, 1)}


def _text(body: dict[str, Any], name: str, default: str | None = None) -> str:
    value = body.get(name, default)
    if not isinstance(value, str):
        raise ValidationError(f"{name} must be text")
    return value


def _data(body: dict[str, Any], name: str) -> bytes:
    try:
        return base64.b64decode(_text(body, name), validate=True)
    except ValueError:
        raise ValidationError(f"{name} is not valid base64") from None


def _optional(value: Any) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str):
        raise ValidationError("numbers must be sent as text")
    return value


def _secret(body: dict[str, Any]) -> SecretKey | str:
    if body.get("key"):
        return SecretKey.from_text(_text(body, "key"))
    return _text(body, "passphrase")


def _mapping(app: Cosmomine, body: dict[str, Any]) -> tuple[Catalogue, MappingConfig]:
    m = body.get("mapping")
    if not isinstance(m, dict):
        raise ValidationError("mapping settings are missing")
    catalogue = app.catalogue(_text(m, "catalogue"))
    cone = [_optional(m.get(k)) for k in ("cone_ra", "cone_dec", "cone_radius")]
    if any(cone) and not all(cone):
        raise ValidationError("a sky region needs a centre RA, a centre Dec and a radius")
    selection = Selection(
        count=m.get("count"), rank_by=_text(m, "rank_by", "magnitude"), shuffle_label=_text(m, "shuffle_label", ""),  # type: ignore[arg-type]
        mag_min=_optional(m.get("mag_min")), mag_max=_optional(m.get("mag_max")), parallax_snr_min=_optional(m.get("parallax_snr_min")),
        ruwe_max=_optional(m.get("ruwe_max")), cone=(cone[0], cone[1], cone[2]) if all(cone) else None,  # type: ignore[arg-type]
    )  # fmt: skip
    return catalogue, MappingConfig.for_catalogue(
        catalogue, _text(m, "epoch"), selection=selection, ordering=_text(m, "ordering", "declination"),
        quantum_exponent=m.get("quantum_exponent", 10), propagation=_text(m, "propagation", "standard-model-1"),
    )  # fmt: skip


def create_app(core: Cosmomine, port: int = 8765) -> Flask:
    web = Flask(__name__, static_folder="static", static_url_path="/static")
    web.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST
    token = secrets.token_urlsafe(32)
    web.config["COSMOMINE_TOKEN"] = token
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    jobs = _Jobs(core)

    @web.before_request
    def guard() -> Response | None:
        if request.host not in hosts:  # stops DNS rebinding
            return _refuse(403, "forbidden", "this address is not allowed")
        if request.path.startswith("/api/"):  # stops other web sites from using this server
            if not hmac.compare_digest(request.headers.get("X-Cosmomine-Token", "").encode(), token.encode()):
                return _refuse(403, "forbidden", "reload the page: this window belongs to an earlier session")
        return None

    @web.after_request
    def headers(response: Response) -> Response:
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    def _refuse(status: int, code: str, message: str) -> Response:
        response = jsonify({"error": {"code": code, "message": message}})
        response.status_code = status
        return response

    @web.errorhandler(CosmomineError)
    def known(exc: CosmomineError) -> Response:
        return _refuse(400, exc.code, str(exc))

    @web.errorhandler(HTTPException)
    def http(exc: HTTPException) -> Response:
        too_big = exc.code == 413
        return _refuse(exc.code or 500, "too_large" if too_big else "http_error", "the file is too large for this interface" if too_big else exc.name)

    @web.errorhandler(Exception)
    def unknown(exc: Exception) -> Response:
        log.error("internal error: %s", type(exc).__name__)  # the message could contain input, so it is not logged
        return _refuse(500, "internal_error", "something went wrong inside COSMOMINE")

    def body() -> dict[str, Any]:
        value = request.get_json(silent=True)
        if not isinstance(value, dict):
            raise ValidationError("a JSON object is required")
        return value

    @web.get("/")
    def index() -> str:
        page = (bundled_data().parent / "web" / "static" / "index.html").read_text("utf-8")
        return render_template_string(page, token=token, version=__version__)

    @web.get("/api/status")
    def status() -> Any:
        found, problems = core.catalogues()
        return jsonify({
            "version": __version__, "environment": runner.environment(), "catalogues": len(found), "catalogue_problems": problems,
            "real_catalogues": sum(c.kind == "real" for c in found), "replay_entries": core.replay.count(), "runs": len(runner.history(core)),
            "epoch_now": julian_year_from_utc(datetime.now(UTC)),
            "options": {"suites": list(SUITES), "rankings": RANKINGS, "orderings": ORDERINGS, "propagations": PROPAGATIONS,
                        "representations": REPRESENTATIONS, "replay": REPLAY_POLICIES, "pm_conventions": PM_CONVENTIONS,
                        "min_passphrase": MIN_PASSPHRASE, "units": {f: allowed_units(FIELD_UNITS[f]) for f in ("ra", "dec", "parallax", "pmra", "pmdec", "radial_velocity")}},
        })  # fmt: skip

    @web.get("/api/catalogues")
    def catalogues() -> Any:
        return jsonify([c.summary() for c in core.catalogues()[0]])

    @web.get("/api/catalogues/<cid>/rows")
    def rows(cid: str) -> Any:
        stars = core.catalogue(cid).stars[:20]
        names = ("ra", "dec", "parallax", "pmra", "pmdec", "radial_velocity", "mag", "ra_error", "dec_error")
        return jsonify({"fields": ["source_id", *names], "rows": [[str(s.source_id), *(None if s[n] is None else str(s[n]) for n in names)] for s in stars]})

    @web.post("/api/catalogues")
    def import_catalogue() -> Any:
        b = body()
        units = b.get("units") or {}
        if not isinstance(units, dict):
            raise ValidationError("units must be an object")
        c = core.import_catalogue(
            _data(b, "file"), id=_text(b, "id"), name=_text(b, "name"), release=_text(b, "release"), reference_epoch=_text(b, "epoch"),
            units={k: v for k, v in units.items() if v}, pm_convention=_text(b, "pm_convention", "mu_alpha_star"),
            provenance={"origin_url": _text(b, "source_url", "")[:500], "licence": _text(b, "licence", "")[:200],
                        "selection": _text(b, "selection", "")[:2000], "accessed": f"{datetime.now(UTC):%Y-%m-%d}"},
        )  # fmt: skip
        return jsonify(c.summary())

    @web.post("/api/map")
    def build() -> Any:
        catalogue, config = _mapping(core, body())
        m = core.map(config)
        cells = {str(s.source_id): s for s in m.stars}
        stars = [{**p, "cell": [str(c) for c in cells[p["source_id"]].cell]} for p in m.display_positions()]
        chosen = set(cells)
        pool = [[round(float(s["ra"]), 3), round(float(s["dec"]), 3)] for s in catalogue.stars[:5000] if str(s.source_id) not in chosen]  # type: ignore[arg-type]
        return jsonify({"config": m.config.to_dict(), "fingerprint": m.fingerprint, "geometry_sha256": m.geometry_sha256, "eligible": m.eligible,
                        "stars": stars, "others": pool, "with_radial_velocity": sum(s.used_radial_velocity for s in m.stars)})  # fmt: skip

    @web.post("/api/keys")
    def new_key() -> Any:
        if body().get("mix_observations") is True:
            key = generate_key_with_observations(flux_low_bits(load_observations(bundled_data() / "observations")).tobytes())
        else:
            key = generate_key()
        return jsonify({"key": key.to_text(), "key_id": key.key_id})

    @web.post("/api/keys/check")
    def check_key() -> Any:
        return jsonify({"key_id": SecretKey.from_text(_text(body(), "key")).key_id})

    @web.post("/api/keys/protect")
    def protect() -> Any:
        b = body()
        key = SecretKey.from_text(_text(b, "key"))
        return jsonify({"file": base64.b64encode(protect_key(key, _text(b, "passphrase"))).decode(), "key_id": key.key_id})

    @web.post("/api/keys/open")
    def open_key() -> Any:
        b = body()
        key = unprotect_key(_data(b, "file"), _text(b, "passphrase"))
        return jsonify({"key": key.to_text(), "key_id": key.key_id})

    @web.post("/api/encrypt")
    def encrypt() -> Any:
        b = body()
        _, config = _mapping(core, b)
        sealed = core.encrypt(_data(b, "content"), _secret(b), config, filename=_text(b, "filename", "message.txt"), media_type=_text(b, "media_type", "text/plain"),
                              suite=_text(b, "suite", "AES-256-GCM"), representation=_text(b, "representation", "none"))  # fmt: skip
        return jsonify({"file": base64.b64encode(sealed).decode(), "report": core.inspect(sealed)})

    @web.post("/api/inspect")
    def inspect() -> Any:
        return jsonify(core.inspect(_data(body(), "file")))

    @web.post("/api/decrypt")
    def decrypt() -> Any:
        b = body()
        o = core.decrypt(_data(b, "file"), _secret(b), replay=_text(b, "replay", "reject"))
        return jsonify({"content": base64.b64encode(o.content).decode(), "filename": o.filename, "media_type": o.media_type,
                        "created_utc": o.header["created_utc"], "seen_before": o.seen_before})  # fmt: skip

    @web.get("/api/experiments")
    def experiments() -> Any:
        return jsonify({"available": {k: v[0] for k, v in runner.EXPERIMENTS.items()}, "runs": runner.history(core), "job": jobs.state()})

    @web.post("/api/experiments")
    def start() -> Any:
        jobs.start(_text(body(), "name"))
        return jsonify(jobs.state())

    @web.get("/api/experiments/<run_id>")
    def one(run_id: str) -> Any:
        return jsonify(runner.load(core, run_id))

    @web.get("/api/experiments/<run_id>/report")
    def report(run_id: str) -> Any:
        return jsonify({"markdown": runner.markdown(runner.load(core, run_id))})

    return web


def serve(core: Cosmomine, port: int, open_browser: bool = True) -> None:
    from waitress import create_server

    if not 1 <= port <= 65535:
        raise ValidationError("the port must be from 1 to 65535")
    server = create_server(create_app(core, port), host="127.0.0.1", port=port, threads=4, max_request_body_size=MAX_REQUEST)
    url = f"http://127.0.0.1:{port}/"
    print(f"COSMOMINE is running at {url}  (press Ctrl+C to stop)", flush=True)
    if open_browser:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        server.run()
    except KeyboardInterrupt:
        pass
