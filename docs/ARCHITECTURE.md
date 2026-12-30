# Architecture

COSMOMINE is a Python package with a local web interface and a command line. It runs on one computer and needs no online service.

```
web/ (Flask + static page)   cli.py
              \              /
               service.py            joins the parts; replay policy; file names
              /          \
        astro/            crypto/            entropy/ + experiments/
 catalogue, ingest,   keys, envelope,        statistics and measurements;
 units, epoch,        representation,        they call the parts above and
 propagation, mapping replay                 nothing depends on them
              \          /
             canonical.py, errors.py
```

| Module | Responsibility | Never does |
|---|---|---|
| `astro/` | Read, check, convert, digest, propagate, select, order, quantise | Handle a secret |
| `crypto/` | Keys, HKDF, Argon2id, AEAD, message format, replay record | Know what a star is: it receives an opaque public object and a 32-byte fingerprint |
| `service.py` | Rebuild the map from a message's metadata, compare it, then decrypt | Implement mathematics or a primitive |
| `web/`, `cli.py` | Input, output, wording | Make decisions about security |
| `entropy/`, `experiments/` | Measure | Feed the encryption path |

## Main decisions

| Decision | Reason |
|---|---|
| Canonical mathematics uses Python's `decimal` at 50 digits, not floats | `sin` and `cos` in C libraries may differ in the last digits between systems, and a hash cannot tolerate that. `decimal` arithmetic is exactly specified. |
| Catalogue values are kept as decimal text | No digit is rounded without anyone noticing. |
| The map is stored as integer grid cells | Integers have one text form. The grid step is an explicit setting. |
| The map fingerprint goes into HKDF `info` and the header, not into the key material | The map is public. This placement stays safe if an attacker chooses the map. See [CRYPTO_SPEC.md](CRYPTO_SPEC.md). |
| Header in canonical JSON, authenticated byte for byte | Readable by people, with one valid encoding. |
| Data files instead of a database | Easy to inspect, copy and hash. SQLite holds only the replay record. |
| Web interface on `127.0.0.1`, with a host check, a session token and a strict content policy | Stops other computers and other web sites from using it. |
| Experiments started from the interface run in a separate process | Keeps the interface responsive and the timings clean. |

## Local data

Default folder: `%LOCALAPPDATA%\Cosmomine` on Windows, `~/.local/share/cosmomine` on Linux; change it with `COSMOMINE_HOME` or `--home`.

| Content | Secret? |
|---|---|
| `catalogues/` imported star data | No |
| `replay.sqlite3` message numbers already opened and when | No, but it shows usage |
| `experiments/` results | No |

Keys, passphrases and plaintext are never written there. Key files are saved only when you ask, encrypted with a passphrase.

## Dependencies

`cryptography` (OpenSSL) for every primitive, `numpy` and `scipy` for statistics, `flask` and `waitress` for the interface. Tests add `pytest`, `ruff`, `mypy` and `pyerfa`. Exact versions with hashes are in `requirements.lock`.
