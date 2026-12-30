# Limitations and future work

## What this prototype does not show

- That COSMOMINE is more secure than ordinary encryption. It is as strong as the cipher and key inside it, at best.
- That astronomy adds entropy. Experiment 3 found none in published data.
- That the design is secure. It uses established parts, but the combination was not formally analysed or independently reviewed.
- That the idea is new. The literature searches are not complete.
- Any scientific validation. Working software is not a validated theory.

## Known limitations

| Area | Limitation |
|---|---|
| Gaia sample | Second-hand copy, not yet compared with ESA's archive; original query unknown; no star in common between the DR2 and DR3 samples |
| Archive tool | `tools/fetch_gaia.py` was tested offline only |
| Motion model | Uniform straight motion. Wrong for binaries and accelerating stars. No annual parallax |
| Grid | At the default setting the map identifies a catalogue, not true positions |
| Statistics | 9 of 15 SP 800-22 tests, 5 of 10 SP 800-90B estimators, not NIST's validated tools |
| Observations | Two public TESS light curves, about 36,000 samples, already processed by the mission pipeline |
| Simulation | Uses published covariances and independent stars; ignores shared systematic errors |
| Timings | One shared cloud computer |
| Interface | About 64 MiB per file; the command line allows up to 1 GiB, held in memory |
| Replay | The record is local to one installation |
| Messages | No sender signatures, forward secrecy, key exchange or hidden length |
| Memory | Python cannot reliably erase secrets |

## Open research questions

1. **Is there a use where a celestial context is better than a plain label?** Candidates: a date that both sides can check, or proof of which catalogue release was used. None is demonstrated yet.
2. **Can private, fresh observations give creditable entropy?** This needs raw detector data, a physical model of the noise, 1,000,000 or more samples, restart tests as in SP 800-90B, and an argument that nobody else can record the same sky.
3. **Can two observers agree on a secret from noisy, correlated observations?** Fuzzy extractors and secure sketches address this in theory. An attacker who can see the same sky is the main obstacle.
4. **How do the same stars change between releases?** Needs a matched DR2, DR3 and DR4 sample.

## Next steps

- Run `tools/fetch_gaia.py verify` on a computer with internet access.
- Settle the Gaia licence before publication, and choose a licence for the code.
- Ask a cryptographer to review [CRYPTO_SPEC.md](CRYPTO_SPEC.md).
- Run NIST's own tools on the exported sources.
