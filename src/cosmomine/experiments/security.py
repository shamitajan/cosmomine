"""Experiment 5: negative tests that must all be refused. Also used as the interface's self-check."""

from __future__ import annotations

import copy
import tempfile
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..astro.epoch import parse_epoch
from ..astro.ingest import ingest_csv
from ..astro.mapping import MappingConfig, Selection, build_map
from ..canonical import canonical_json
from ..crypto import envelope as env
from ..crypto.keys import SecretKey, combine, generate_key
from ..crypto.representation import STAR_INDEX, decode, encode
from ..errors import CosmomineError
from ..service import Cosmomine


def _rewrite(data: bytes, change: Callable[[dict[str, Any]], None]) -> bytes:
    """Alter the public metadata and re-encode it properly, as a competent attacker would."""
    e = env.parse(data)
    header = copy.deepcopy(e.header)
    change(header)
    body = canonical_json(header)
    return env.MAGIC + len(body).to_bytes(4, "big") + body + e.ciphertext


def run(app: Cosmomine, cfg: dict[str, Any]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    message = b"COSMOMINE security check"
    key = generate_key()
    cat = app.catalogue(cfg["catalogue"])
    config = MappingConfig.for_catalogue(cat, cfg["epoch"], selection=Selection(count=cfg["count"]), quantum_exponent=cfg["quantum_exponent"])
    sealed = app.encrypt(message, key, config)

    def ok(group: str, name: str, passed: bool, detail: str) -> None:
        rows.append({"group": group, "check": name, "passed": bool(passed), "detail": detail})

    def refused(group: str, name: str, work: Callable[[], Any], codes: set[str]) -> None:
        try:
            work()
        except CosmomineError as exc:
            ok(group, name, exc.code in codes, f"refused: {exc.code}")
        except Exception as exc:
            ok(group, name, False, f"unexpected {type(exc).__name__}")
        else:
            ok(group, name, False, "ACCEPTED")

    def opened(data: bytes, secret: SecretKey | str = key, where: Cosmomine = app) -> Any:
        return where.decrypt(data, secret, replay="off")

    ok("round trip", "correct key opens the message", opened(sealed).content == message, "content is identical")
    refused("wrong secret", "another random key", lambda: opened(sealed, generate_key()), {"wrong_key_or_metadata"})
    flipped = SecretKey(bytes([key.expose()[0] ^ 1]) + key.expose()[1:])
    refused("wrong secret", "key with one bit changed", lambda: opened(sealed, flipped), {"wrong_key_or_metadata"})
    refused("wrong secret", "passphrase given instead of the key", lambda: opened(sealed, "a passphrase instead"), {"invalid_key"})

    start = len(env.parse(sealed).prefix)
    survivors = 0
    for i in range(start, len(sealed)):
        try:
            opened(sealed[:i] + bytes([sealed[i] ^ 1]) + sealed[i + 1 :])
            survivors += 1
        except CosmomineError:
            pass
    ok("ciphertext", f"one bit flipped in each of {len(sealed) - start} ciphertext and tag bytes", survivors == 0, f"{survivors} accepted")
    refused("ciphertext", "last byte removed", lambda: opened(sealed[:-1]), {"authentication_failed", "invalid_envelope"})
    refused("ciphertext", "one byte appended", lambda: opened(sealed + b"\0"), {"authentication_failed"})

    survivors = 0
    for i in range(start):
        try:
            opened(sealed[:i] + bytes([sealed[i] ^ 1]) + sealed[i + 1 :])
            survivors += 1
        except CosmomineError:
            pass
    ok("metadata", f"one bit flipped in each of {start} metadata bytes", survivors == 0, f"{survivors} accepted")
    refused("metadata", "creation time changed", lambda: opened(_rewrite(sealed, lambda h: h.update(created_utc="2020-01-01T00:00:00Z"))), {"authentication_failed"})
    refused("metadata", "message id changed", lambda: opened(_rewrite(sealed, lambda h: h.update(message_id="00" * 16))), {"authentication_failed"})
    refused("metadata", "nonce changed", lambda: opened(_rewrite(sealed, lambda h: h.update(nonce="00" * 12))), {"authentication_failed"})
    refused("metadata", "cipher name changed", lambda: opened(_rewrite(sealed, lambda h: h.update(suite="ChaCha20-Poly1305"))), {"wrong_key_or_metadata"})
    refused("metadata", "salt changed", lambda: opened(_rewrite(sealed, lambda h: h.update(salt="00" * 32))), {"wrong_key_or_metadata"})
    refused("metadata", "epoch changed", lambda: opened(_rewrite(sealed, lambda h: h["mapping"].update(epoch="2030"))), {"mapping_mismatch"})

    def move_epoch(h: dict[str, Any]) -> None:
        h["mapping"]["epoch"] = "2030"
        h["mapping_fingerprint"] = build_map(cat, replace(config, epoch="2030")).fingerprint

    refused("metadata", "epoch and fingerprint both changed consistently", lambda: opened(_rewrite(sealed, move_epoch)), {"wrong_key_or_metadata"})
    refused("metadata", "unknown entry added", lambda: opened(_rewrite(sealed, lambda h: h.update(extra=1))), {"invalid_envelope"})

    count = cfg["security"]["nonce_messages"]
    headers = [env.parse(app_seal).header for app_seal in _many(message, key, config, build_map(cat, config).fingerprint, count)]
    unique = len({h["nonce"] for h in headers}) == len({h["salt"] for h in headers}) == len({h["message_id"] for h in headers}) == count
    ok("nonces", f"nonce, salt and message id all unique over {count} messages", unique, "each message also has its own derived key")

    with tempfile.TemporaryDirectory() as folder:
        receiver = Cosmomine(Path(folder) / "receiver")
        ok("replay", "first opening on a receiver", receiver.decrypt(sealed, key).content == message, "accepted once")
        refused("replay", "same message sent again", lambda: receiver.decrypt(sealed, key), {"replay_detected"})
        forged = _rewrite(sealed, lambda h: h.update(message_id="11" * 16))
        refused("replay", "replay with a new message id", lambda: receiver.decrypt(forged, key), {"authentication_failed"})
        refused("reference data", "catalogue not installed", lambda: opened(sealed, where=Cosmomine(Path(folder) / "empty", include_bundled=False)), {"catalogue_missing"})
        altered = Cosmomine(Path(folder) / "altered", include_bundled=False)
        body = "source_id,ra,dec,pmra,pmdec,phot_g_mean_mag\n" + "".join(
            f"{s.source_id},{s['ra']},{s['dec'] + (Decimal('0.0001') if i == 0 and s['dec'] < 0 else 0)},{s['pmra']},{s['pmdec']},{s['mag']}\n"  # type: ignore[operator]
            for i, s in enumerate(cat.stars)
        )
        altered.import_catalogue(body.encode(), id=cat.id, name="altered copy", release=cat.release, reference_epoch=cat.reference_epoch)
        refused("reference data", "installed catalogue has other content", lambda: opened(sealed, where=altered), {"catalogue_mismatch"})

    good = "source_id,ra,dec,pmra,pmdec,phot_g_mean_mag\n"

    def ingest(rows_: str, **kw: Any) -> Any:
        return ingest_csv((good + rows_).encode(), **{"id": "check", "name": "check", "release": "check", "reference_epoch": "2016.0", **kw})

    for name, text in (("right ascension of 360", "1,360,0,0,0,9\n"), ("declination of 91", "1,10,91,0,0,9\n"), ("NaN position", "1,NaN,0,0,0,9\n"),
                       ("infinite proper motion", "1,10,0,inf,0,9\n"), ("missing cell", "1,10,0,0,0\n"), ("duplicate source", "1,10,0,0,0,9\n1,11,0,0,0,9\n"),
                       ("only one proper-motion component", "1,10,0,5,,9\n"), ("negative source id", "-1,10,0,0,0,9\n"), ("no rows", "")):  # fmt: skip
        refused("malformed records", name, lambda t=text: ingest(t), {"invalid_catalogue"})  # type: ignore[misc]
    refused("units and epochs", "unsupported unit", lambda: ingest("1,10,0,0,0,9\n", units={"ra": "rad"}), {"invalid_catalogue"})
    for bad in ("B1950.0", "1500", "2016-01-01", "", "NaN", "2016.0000000001"):
        refused("units and epochs", f"epoch {bad!r}", lambda b=bad: parse_epoch(b), {"invalid_input"})  # type: ignore[misc]
    refused("units and epochs", "row epoch differs from the stated one",
            lambda: ingest_csv(b"source_id,ra,dec,ref_epoch\n1,1,1,2015.5\n", id="c", name="c", release="c", reference_epoch="2016"), {"invalid_catalogue"})  # fmt: skip

    zero = combine(bytes(range(32)), b"\0" * 1000).expose()
    ok("hostile astronomy", "attacker-chosen observations still give different keys for different system secrets",
       zero != combine(bytes(range(1, 33)), b"\0" * 1000).expose(), "the operating-system bytes are always mixed in whole")  # fmt: skip
    wide = replace(config, selection=Selection(count=256))
    celestial = build_map(cat, wide)
    ranking = [(s.cell[0], s.source_id) for s in celestial.stars]
    ok("no secrecy from the map", "star-index representation undone without any key", decode(encode(message, ranking), ranking) == message,
       "expected: this encoding is public and is not protection")  # fmt: skip
    ok("no secrecy from the map", "message using that representation still needs the key",
       _code(lambda: opened(app.encrypt(message, key, wide, representation=STAR_INDEX), generate_key())) == "wrong_key_or_metadata", "refused without the key")  # fmt: skip
    public = env.parse(sealed).prefix
    ok(
        "secret handling",
        "key does not appear in the exported file",
        key.expose() not in sealed and key.expose().hex().encode() not in public and key.to_text().encode() not in sealed,
        "checked raw, hex and text forms",
    )
    ok("secret handling", "key hidden in printed form", key.to_text() not in repr(key) + str(key) and key.expose().hex() not in repr(key) + str(key), repr(key))
    return {"checks": rows, "passed": sum(r["passed"] for r in rows), "total": len(rows), "all_passed": all(r["passed"] for r in rows)}


def _code(work: Callable[[], Any]) -> str:
    try:
        work()
    except CosmomineError as exc:
        return exc.code
    return "accepted"


def _many(message: bytes, key: SecretKey, config: MappingConfig, fingerprint: str, count: int) -> list[bytes]:
    return [env.seal(message, key, mapping=config.to_dict(), mapping_fingerprint=fingerprint) for _ in range(count)]
