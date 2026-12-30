"""Whole messages between separate installations, and the shipped security experiment."""

import json
import socket
import subprocess
import sys
from dataclasses import replace

import pytest
from conftest import FIXTURES

from cosmomine.astro.mapping import MappingConfig, Selection
from cosmomine.cli import fingerprint_report, main
from cosmomine.crypto.keys import SecretKey, generate_key
from cosmomine.errors import CatalogueMismatch, CatalogueNotFound, ReplayDetected, ValidationError, WrongKeyOrMetadata
from cosmomine.experiments import runner
from cosmomine.service import Cosmomine

KNOWN = json.loads((FIXTURES / "known.json").read_text())


def test_maps_match_the_recorded_reference():
    """The same values are checked on every operating system and Python version in CI."""
    assert fingerprint_report() == KNOWN["reference_fingerprints"]


def test_message_made_elsewhere_opens_here(app):
    """Made once on Linux and committed; the key is a test key and protects nothing."""
    opened = app.decrypt((FIXTURES / "known.cosmo").read_bytes(), SecretKey.from_text(KNOWN["test_key"]))
    assert opened.content.decode() == KNOWN["plaintext"]
    assert opened.filename == "known.txt"


@pytest.mark.parametrize("catalogue", ["gaia-dr3-sample-1000", "synthetic-fixture-400"])
@pytest.mark.parametrize("representation", ["none", "star-index-1"])
def test_two_installations(tmp_path, key, catalogue, representation):
    sender, receiver = Cosmomine(tmp_path / "a"), Cosmomine(tmp_path / "b")
    config = MappingConfig.for_catalogue(sender.catalogue(catalogue), "2026.5", selection=Selection(count=256))
    message = "Ω message ✨".encode() * 50
    sealed = sender.encrypt(message, key, config, filename="../..\\evil:name?.txt", suite="ChaCha20-Poly1305", representation=representation)
    assert receiver.inspect(sealed)["mapping_check"]["ok"]
    opened = receiver.decrypt(sealed, key)
    assert opened.content == message
    assert opened.filename == "evil_name_.txt"
    assert b"evil" not in sealed  # the name travels encrypted
    with pytest.raises(WrongKeyOrMetadata):
        receiver.decrypt(sealed, generate_key())


def test_imported_catalogue_travels_by_file(tmp_path, key):
    csv = b"source_id,ra,dec,pmra,pmdec,phot_g_mean_mag\n1,10,20,1,2,5\n2,30,40,3,4,6\n"
    info = {"id": "mine", "name": "Mine", "release": "R1", "reference_epoch": "2016"}
    a, b = (Cosmomine(tmp_path / n, include_bundled=False) for n in "ab")
    config = MappingConfig.for_catalogue(a.import_catalogue(csv, **info), "2020", selection=Selection(count=2))
    sealed = a.encrypt(b"hi", key, config)
    with pytest.raises(CatalogueNotFound):
        b.decrypt(sealed, key)
    b.import_catalogue(csv.replace(b"1,10,20", b"1,10,21"), **info)
    with pytest.raises(CatalogueMismatch):
        b.decrypt(sealed, key)
    with pytest.raises(ValidationError, match="already installed"):
        b.import_catalogue(csv, **info)
    c = Cosmomine(tmp_path / "c", include_bundled=False)
    c.import_catalogue(csv.replace(b"\n", b"\r\n"), **info)  # Windows line endings do not matter
    assert c.decrypt(sealed, key).content == b"hi"


def test_replay_policies(app, key, config):
    sealed = app.encrypt(b"once", key, config)
    with pytest.raises(WrongKeyOrMetadata):
        app.decrypt(sealed, generate_key())
    assert app.decrypt(sealed, key).seen_before is None  # a failed attempt must not count as an opening
    with pytest.raises(ReplayDetected):
        app.decrypt(sealed, key)
    assert app.decrypt(sealed, key, replay="warn").seen_before
    assert app.decrypt(sealed, key, replay="off").seen_before is None


def test_no_network_is_used(app, key, config, monkeypatch):
    def blocked(*a, **k):
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    assert app.decrypt(app.encrypt(b"offline", key, config), key).content == b"offline"


def test_nothing_secret_is_written_to_disk(app, key, config):
    app.decrypt(app.encrypt(b"PLAINTEXT-MARKER", key, config), key)
    for path in app.home.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            for secret in (key.expose(), key.expose().hex().encode(), key.to_text().encode(), b"PLAINTEXT-MARKER"):
                assert secret not in data


def test_mapping_config_of_another_catalogue_is_refused(app, key, config):
    with pytest.raises(CatalogueMismatch):
        app.encrypt(b"x", key, replace(config, catalogue_sha256="0" * 64))


def test_one_broken_catalogue_does_not_stop_the_rest(app):
    bad = app.home / "catalogues" / "bad"
    bad.mkdir(parents=True)
    (bad / "catalogue.json").write_text("{")
    found, problems = app.catalogues()
    assert len(found) == 3
    assert len(problems) == 1


def test_command_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("COSMOMINE_PASSPHRASE", "a test passphrase")
    p = {n: str(tmp_path / n) for n in ("key", "in.bin", "sealed", "out", "other")}
    (tmp_path / "in.bin").write_bytes(bytes(range(256)))
    a, b = ["--home", str(tmp_path / "A")], ["--home", str(tmp_path / "B")]
    assert main([*a, "keygen", "--out", p["key"]]) == 0
    assert main([*a, "encrypt", p["in.bin"], "--out", p["sealed"], "--key-file", p["key"], "--stars", "16"]) == 0
    assert main([*b, "inspect", p["sealed"]]) == 0
    assert main([*b, "decrypt", p["sealed"], "--out", p["out"], "--key-file", p["key"]]) == 0
    assert (tmp_path / "out").read_bytes() == bytes(range(256))
    assert main([*b, "decrypt", p["sealed"], "--out", p["other"], "--key-file", p["key"]]) == 2
    assert not (tmp_path / "other").exists()
    assert main([*a, "encrypt", p["in.bin"], "--out", p["sealed"], "--key-file", p["key"]]) == 2  # no silent overwrite
    err = capsys.readouterr().err
    assert "replay_detected" in err
    assert "already exists" in err
    assert "passphrase" not in err


def test_separate_process_builds_the_same_maps():
    out = subprocess.run([sys.executable, "-m", "cosmomine", "fingerprints"], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == KNOWN["reference_fingerprints"]


@pytest.mark.parametrize("name", ["security", "sensitivity", "reproducibility"])
def test_experiment(app, name):
    cfg = runner.load_config()
    cfg["security"]["nonce_messages"] = 200
    cfg["reproducibility"]["subprocess_runs"] = 1
    record = runner.run(app, name, cfg)
    r = record["results"]
    failed = [x for x in r.get("checks", r.get("cases", r.get("conditions"))) if not x.get("passed", x.get("as_expected", x.get("identical")))]
    assert failed == []
    assert runner.load(app, record["id"]) == json.loads(json.dumps(record))
    assert record["title"] in runner.markdown(record)
    for bad in ("../../etc/passwd", "x", ""):
        with pytest.raises(ValidationError):
            runner.load(app, bad)


def test_performance_and_entropy_experiments_run_small(app):
    cfg = runner.load_config()
    cfg["performance"] = {"message_bytes": [16, 1024], "repeats": 3, "map_counts": [16]}
    cfg["entropy"] = {**cfg["entropy"], "stream_sequences": 3, "sequence_bits": 40000, "estimator_bits": 50000, "remeasure_trials": 20, "remeasure_exponents": [6, 9]}
    assert all(m["overhead_bytes"] > m["baseline_overhead_bytes"] for m in runner.run(app, "performance", cfg)["results"]["messages"])
    sources = {s["key"]: s for s in runner.run(app, "entropy", cfg)["results"]["sources"]}
    for name, s in sources.items():
        secret = name in ("os_csprng", "combined")
        assert s["recomputed_from_public_files"] is not secret
        assert s["credited_min_entropy"].startswith("0") is not secret
