# Experiment methodology

Run everything with `cosmomine experiment all --report report.md`. Settings and seeds are in `src/cosmomine/experiments/config.json`; pass a changed copy with `--config`. Each result file records the settings, software versions, processor and time. The reference run is in `src/cosmomine/data/reference_results/` and, as text, in [results/REPORT.md](../results/REPORT.md).

**Repeatable exactly:** fingerprints, experiment 2, all public-source rows and the simulation in experiment 3, the outcomes in experiment 5. **Different each time:** timings, and rows that use fresh operating-system random bytes.

## 1. Reproducibility

*Question:* do equal inputs give equal maps? Six maps (three epochs, 64 and 1,000 stars) are rebuilt in one process, with shuffled rows, in new processes with other time zones, locales and hash seeds, and in a separately installed copy (`--other-python`). The recorded fingerprints and a recorded message are also checked by the test suite on Windows and Linux. *Fails if* one fingerprint differs.

## 2. Sensitivity

*Question:* which changes alter which digest? Expected outcomes were written into the code for each case. Where either outcome is legitimate, for example a shift smaller than a grid cell, the geometry result is only reported. Two deliberate mistakes, 64-bit floats and cos(dec) applied twice, show how a faulty implementation looks.

The bundled DR2 and DR3 samples contain different stars, so "DR2 instead of DR3" is a different star set, not a measurement of how the same stars changed between releases.

## 3. Entropy

*Question:* what does each source contribute? Two things are kept apart:

- **Statistics:** nine SP 800-22 tests and five SP 800-90B estimators.
- **Credited entropy:** what an attacker with all public files does not know. For each source the program tries to rebuild the output from public files alone. If that succeeds the credit is 0, whatever the statistics say.

Sources: operating-system generator; Gaia values; Gaia errors; map cells; a SHA-256 stream seeded with the public fingerprint, as a control that looks random and has no secret; the two lowest bits of real TESS brightness measurements in steps of a quarter of the stated error; those bits after SHA-256; and the operating-system secret mixed with the TESS bits.

SP 800-22 rules: significance 0.01. With 55 sequences or more, the pass proportion and the uniformity of P-values are judged as in section 4.2 of the publication; with fewer, every sequence must pass. Eight worked examples from the publication are reproduced in `tests/test_statistics.py`.

*Second-survey simulation:* measurement errors are drawn from each star's published covariance, propagated linearly to the epoch, and we count how often the re-measured star stays in its grid cell. The chance for the whole map assumes independent stars. Real surveys have shared systematic errors as well, so this is a simplified model.

**Limits**

- Fewer estimators and tests than the full NIST suites. The missing SP 800-90B estimators could only lower the reported minimum.
- About 73,000 TESS bits, far below the 1,000,000 samples SP 800-90B asks for.
- The TESS data are pipeline products, not raw detector output, and flagged rows were removed.
- NIST decided in 2022 to revise SP 800-22, and one aim is to reject its use for assessing cryptographic generators. It is used here only to describe the data.
- Private, fresh observations were not available, so "could an unpublished measurement add entropy?" is answered only by an estimate, not by a test.

## 4. Performance

*Question:* what does the celestial layer cost? The baseline uses the same library, cipher, HKDF, salt size and nonce size, without a map or metadata. Each operation has one uncounted warm-up; medians and 10th and 90th percentiles are kept. Memory is the peak of Python-managed memory. The machine was a shared cloud computer.

## 5. Security tests

Negative tests that must be refused with the *right* reason, not just any error. The metadata tests re-encode the header correctly, as a capable attacker would. Passing shows that the software behaves as designed; it does not prove the design secure.
