import base64
import logging

import pytest

from cosmomine.web.server import create_app

MAPPING = {"catalogue": "synthetic-fixture-400", "epoch": "2026.5", "count": 32}


@pytest.fixture
def call(app):
    web = create_app(app, 8765)
    client = web.test_client()

    def send(path, body=None, host="127.0.0.1:8765", token=web.config["COSMOMINE_TOKEN"]):
        kw = {"base_url": f"http://{host}", "headers": {"X-Cosmomine-Token": token}}
        return client.get("/" + path, **kw) if body is None else client.post("/" + path, json=body, **kw)

    return send


def b64(data):
    return base64.b64encode(data).decode()


def test_page_and_headers(call):
    r = call("")
    assert b"COSMOMINE" in r.data
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]
    assert r.headers["Cache-Control"] == "no-store"
    assert call("static/app.js").status_code == 200


def test_other_sites_cannot_use_it(call):
    assert call("api/status", host="evil.example").status_code == 403
    assert call("api/status", token="wrong").status_code == 403
    assert call("api/keys", {}, token="").status_code == 403


def test_full_flow(call, caplog):
    caplog.set_level(logging.DEBUG)
    key = call("api/keys", {}).json["key"]
    m = call("api/map", {"mapping": MAPPING}).json
    r = call("api/encrypt", {"content": b64(b"hello"), "key": key, "mapping": MAPPING, "filename": "a.txt"}).json
    assert r["report"]["header"]["mapping_fingerprint"] == m["fingerprint"]
    assert key not in str(r)
    assert call("api/inspect", {"file": r["file"]}).json["mapping_check"]["ok"]
    wrong = call("api/decrypt", {"file": r["file"], "key": call("api/keys", {"mix_observations": True}).json["key"]})
    assert (wrong.status_code, wrong.json["error"]["code"]) == (400, "wrong_key_or_metadata")
    opened = call("api/decrypt", {"file": r["file"], "key": key}).json
    assert base64.b64decode(opened["content"]) == b"hello"
    assert call("api/decrypt", {"file": r["file"], "key": key}).json["error"]["code"] == "replay_detected"
    assert key not in caplog.text


def test_key_files(call):
    key = call("api/keys", {}).json
    f = call("api/keys/protect", {"key": key["key"], "passphrase": "long enough pass"}).json["file"]
    assert call("api/keys/open", {"file": f, "passphrase": "long enough pass"}).json == key
    assert call("api/keys/open", {"file": f, "passphrase": "not the same one"}).status_code == 400


@pytest.mark.parametrize(
    ("path", "body"),
    [("api/map", {}), ("api/map", {"mapping": {**MAPPING, "count": "x"}}), ("api/map", {"mapping": {**MAPPING, "cone_ra": "1"}}), ("api/map", {"mapping": {**MAPPING, "mag_max": 5}}), ("api/map", {"mapping": {**MAPPING, "catalogue": "none"}}),
     ("api/map", {"mapping": {**MAPPING, "ordering": ["x"]}}), ("api/map", {"mapping": {**MAPPING, "quantum_exponent": None}}),
     ("api/encrypt", {"content": "%%%", "mapping": MAPPING, "key": "x"}), ("api/encrypt", {"content": "", "mapping": MAPPING}), ("api/encrypt", {"content": "", "mapping": MAPPING, "passphrase": "short"}),
     ("api/decrypt", {"file": b64(b"junk"), "key": "cosmokey1_x"}), ("api/inspect", {}), ("api/keys/check", {"key": 5}), ("api/catalogues", {"file": b64(b"x"), "id": "a", "name": "a", "release": "a", "epoch": "2016"}), ("api/experiments", {"name": "rm"})],
)  # fmt: skip
def test_bad_requests_get_a_clear_refusal(call, path, body):
    r = call(path, body)
    assert r.status_code == 400, r.json
    assert r.json["error"]["message"]


def test_import_and_experiment_listing(call):
    csv = b"source_id,ra,dec,pmra,pmdec\n1,1,1,0,0\n"
    r = call("api/catalogues", {"file": b64(csv), "id": "mine", "name": "Mine", "release": "1", "epoch": "2016", "units": {"ra": "hourangle"}})
    assert r.json["records"] == 1
    assert call("api/catalogues/mine/rows").json["rows"][0][1] == "15"
    assert len(call("api/catalogues").json) == 4
    assert set(call("api/experiments").json["available"]) == {"reproducibility", "sensitivity", "entropy", "performance", "security"}
    assert call("api/experiments/..%2Fx").status_code in (400, 404)
