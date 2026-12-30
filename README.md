# COSMOMINE

A research prototype that ties an encrypted message to a reproducible map of real stars at a chosen date.

> **What protects a message is a standard cipher and a secret key.** The stars are public. They add no secrecy and no strength. This software has not been independently reviewed: do not use it for information that matters.

## Install and start

You need Python 3.11 or newer. Internet access is needed for installation only.

**Windows:** double-click `start-windows.bat`. The first start installs what is needed.

**Linux, macOS, or by hand:**

```
python3 -m venv .venv
. .venv/bin/activate                 # Windows: .venv\Scripts\activate
python -m pip install --require-hashes -r requirements.lock
python -m pip install --no-deps .
cosmomine serve
```

Your browser opens http://127.0.0.1:8765. Only your own computer can reach it.

## Encrypt and decrypt

In the interface: **Keys**, *Generate secret key*; **Encrypt**, type a message, *Encrypt*, *Download encrypted file*; **Decrypt**, choose the file, *Decrypt*. The [user guide](docs/USER_GUIDE.md) has the details. On the command line:

```
cosmomine keygen --out my.cosmokey
cosmomine encrypt letter.txt --out letter.cosmo --key-file my.cosmokey
cosmomine decrypt letter.cosmo --out letter-copy.txt --key-file my.cosmokey
```

A second computer with COSMOMINE rebuilds the same star map from the metadata in the file. It also needs the secret, which you must send separately.

## Test and reproduce the experiments

```
python -m pytest
cosmomine experiment all --report my-report.md
```

The first takes about 30 seconds and the second about 45. Compare your report with the reference run in [results/REPORT.md](results/REPORT.md).

## What the experiments found

Measured on one Linux cloud computer on 2026-12-30; the tests, maps and security checks were also run on Windows. Every figure is in the [report](results/REPORT.md).

| Question | Result |
|---|---|
| Is the map reproducible? | Yes. Identical in every condition tried, including a second installation with other Python and NumPy versions, and on Windows |
| Does it react to changes? | Yes. All 27 cases behaved as predicted. Row order and trailing zeros change nothing; any changed digit changes the fingerprint |
| Does public astronomical data add entropy? | **No.** Every astronomical source was rebuilt exactly from public files, so it is credited with 0 bits |
| Do statistical tests reveal that? | **No.** A hash of the public map passed all nine tests, like the operating-system generator, with no secret in it |
| Could fresh, private measurements add entropy? | Perhaps. Real TESS noise shows about 2.8 bits per two-minute sample by one simple estimate. Not tested with private data |
| Can noise serve both goals? | They conflict. In a simulation, noise large enough to be useful stops two observers from agreeing on the map |
| What does it cost? | About 6 ms and 1 KB per message with 64 stars, against 0.005 ms and 60 bytes for the plain cipher. Encrypting 16 MiB takes about 14 ms against 4 ms |
| Are misuse attempts refused? | Yes, all 44 checks |

So the map is a reproducible, date-dependent **context** for a message. A plain text label in the same place would give the same cryptographic protection.

## Documents

| | |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | [Mapping specification](docs/MAPPING_SPEC.md) |
| [Cryptographic design](docs/CRYPTO_SPEC.md) | [Threat model](docs/THREAT_MODEL.md) |
| [Experiment methodology](docs/METHODOLOGY.md) | [Data, licences and credits](docs/DATA.md) |
| [Limitations and future work](docs/LIMITATIONS.md) | [User guide](docs/USER_GUIDE.md) |

## Licence

No licence has been chosen for the code yet, so others have no permission to reuse it. The bundled Gaia data are for **non-commercial use with attribution**; read [docs/DATA.md](docs/DATA.md) before making this repository public.
