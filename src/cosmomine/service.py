"""Application facade: joins the astronomical and cryptographic modules. Used by the web app, CLI and experiments."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from . import __version__
from .astro import catalogue as cat
from .astro.catalogue import Catalogue
from .astro.ingest import ingest_csv
from .astro.mapping import CelestialMap, MappingConfig, build_map
from .canonical import canonical_json, strict_json
from .crypto import envelope as env
from .crypto import representation as rep
from .crypto.keys import SecretKey
from .crypto.replay import ReplayStore
from .errors import CatalogueMismatch, CatalogueNotFound, EnvelopeError, MappingMismatch, ReplayDetected, ValidationError

REPLAY_POLICIES = ("reject", "warn", "off")


def default_home() -> Path:
    if custom := os.environ.get("COSMOMINE_HOME"):
        return Path(custom)
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Cosmomine"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "cosmomine"


def bundled_data() -> Path:
    return Path(str(resources.files("cosmomine"))) / "data"


@dataclass(frozen=True)
class Opened:
    content: bytes
    filename: str
    media_type: str
    header: dict[str, Any]
    seen_before: str | None  # time of the earlier opening on this installation, if any


def _ranking(m: CelestialMap) -> list[tuple[int, int]]:
    return [(s.cell[0], s.source_id) for s in m.stars]


class Cosmomine:
    def __init__(self, home: Path | None = None, include_bundled: bool = True) -> None:
        self.home = home or default_home()
        self.home.mkdir(parents=True, exist_ok=True)
        self._roots = [self.home / "catalogues"] + ([bundled_data() / "catalogues"] if include_bundled else [])
        self._cache: dict[Path, Catalogue] = {}
        self.replay = ReplayStore(self.home / "replay.sqlite3")

    # Catalogues -----------------------------------------------------------------------------

    def catalogues(self) -> tuple[list[Catalogue], list[str]]:
        """All readable catalogues, plus one message per catalogue that failed its checks."""
        found, problems = [], []
        for root in self._roots:
            for path in sorted(p.parent for p in root.glob("*/catalogue.json")):
                try:
                    if path not in self._cache:
                        self._cache[path] = cat.load(path)
                    found.append(self._cache[path])
                except Exception as exc:  # one broken catalogue must not hide the others
                    problems.append(f"{path.name}: {exc}")
        return found, problems

    def catalogue(self, id: str, sha256: str | None = None) -> Catalogue:
        same_id = [c for c in self.catalogues()[0] if c.id == id]
        for c in same_id:
            if sha256 is None or c.sha256 == sha256:
                return c
        if same_id:
            raise CatalogueMismatch(f"the installed catalogue {id} has different content from the one this message needs")
        raise CatalogueNotFound(f"the reference catalogue {id[:64]!r} is not installed here; import it first")

    def import_catalogue(self, data: bytes, **options: Any) -> Catalogue:
        catalogue = ingest_csv(data, **options)
        for c in self.catalogues()[0]:
            if c.id == catalogue.id:
                if c.sha256 == catalogue.sha256:
                    return c
                raise ValidationError(f"a different catalogue named {c.id} is already installed; choose another id")
        cat.save(catalogue, self.home / "catalogues" / f"{catalogue.id}-{catalogue.sha256[:12]}")
        return catalogue

    # Mapping --------------------------------------------------------------------------------

    def map(self, config: MappingConfig) -> CelestialMap:
        return build_map(self.catalogue(config.catalogue_id, config.catalogue_sha256), config)

    # Messages -------------------------------------------------------------------------------

    def encrypt(
        self,
        content: bytes,
        secret: SecretKey | str,
        config: MappingConfig,
        *,
        filename: str = "message.txt",
        media_type: str = "text/plain",
        suite: str = "AES-256-GCM",
        representation: str = rep.NONE,
    ) -> bytes:
        celestial = self.map(config)
        if representation not in rep.REPRESENTATIONS:
            raise ValidationError("unknown message representation")
        if representation == rep.STAR_INDEX:
            content = rep.encode(content, _ranking(celestial))
        info = canonical_json({"name": _safe_name(filename), "type": str(media_type)[:100]})
        inner = len(info).to_bytes(4, "big") + info + content
        return env.seal(inner, secret, mapping=config.to_dict(), mapping_fingerprint=celestial.fingerprint,
                        suite=suite, representation=representation)  # fmt: skip

    def inspect(self, data: bytes) -> dict[str, Any]:
        """Public metadata of a message plus whether this installation can rebuild its map. No secret needed."""
        e = env.parse(data)
        report: dict[str, Any] = {"header": e.header, "sha256": e.digest, "ciphertext_bytes": len(e.ciphertext),
                                  "total_bytes": len(data), "cosmomine_version": __version__}  # fmt: skip
        try:
            fingerprint = self._rebuild(e.header).fingerprint
            report["mapping_check"] = {"ok": True, "recomputed_fingerprint": fingerprint}
        except Exception as exc:
            report["mapping_check"] = {"ok": False, "code": getattr(exc, "code", "error"), "reason": str(exc)}
        return report

    def _rebuild(self, header: dict[str, Any]) -> CelestialMap:
        try:
            config = MappingConfig.from_dict(header["mapping"])
        except ValidationError as exc:
            raise EnvelopeError(str(exc)) from None
        celestial = self.map(config)
        if celestial.fingerprint != header["mapping_fingerprint"]:
            raise MappingMismatch("the map rebuilt here does not match the one named in the message")
        return celestial

    def decrypt(self, data: bytes, secret: SecretKey | str, *, replay: str = "reject") -> Opened:
        if replay not in REPLAY_POLICIES:
            raise ValidationError(f"the replay policy must be one of {', '.join(REPLAY_POLICIES)}")
        e = env.parse(data)
        celestial = self._rebuild(e.header)
        inner = env.open_sealed(e, secret, celestial.fingerprint)
        # Authenticated from here on.
        seen = None if replay == "off" else self.replay.register(e.header["message_id"])
        if seen and replay == "reject":
            raise ReplayDetected(f"this message is authentic but was already opened here at {seen}")
        size = int.from_bytes(inner[:4], "big")
        try:
            info = strict_json(inner[4 : 4 + size])
            name, media_type = _safe_name(info["name"]), str(info["type"])
        except (ValidationError, KeyError, TypeError):
            raise EnvelopeError("the decrypted content has an unexpected layout") from None
        content = inner[4 + size :]
        if e.header["representation"] == rep.STAR_INDEX:
            content = rep.decode(content, _ranking(celestial))
        return Opened(content, name, media_type, e.header, seen)


def _safe_name(name: str) -> str:
    """A bare file name that is safe on Windows and Linux."""
    base = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", str(name).replace("\\", "/").rsplit("/", 1)[-1])[:120].strip(". ")
    return base or "message.bin"
