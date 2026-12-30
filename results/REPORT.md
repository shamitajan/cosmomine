# COSMOMINE experiment report

## Experiment 1: reproducibility

Run 20261230T173213Z-reproducibility, 8.73 s, on Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39, Python 3.13.18, Intel(R) Xeon(R) Processor @ 2.10GHz.

| Condition | Identical maps | Python | Platform |
|---|---|---|---|
| 20 repeats in one process | yes | same | same |
| catalogue rows in random order | yes | same | same |
| separate process, TZ=UTC, PYTHONHASHSEED=1 | yes | 3.13.18 | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| separate process, TZ=Asia/Kolkata, PYTHONHASHSEED=2, LC_ALL=de_DE.UTF-8 | yes | 3.13.18 | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| separate process, TZ=America/New_York, PYTHONHASHSEED=3, LC_ALL=C | yes | 3.13.18 | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| separate installation | yes | 3.11.18 | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |

| Epoch | Stars | Fingerprint |
|---|---|---|
| 2016 | 64 | `b40ecb3f0eff25e812cc309ebe933309891d4a5ed1da0d4e36f1adc4704d532c` |
| 2016 | 1,000 | `a3ee9a71ba2fd49e9dd5d2aa373c8bd55d3a2640152ed7ce017b6ce6d4853985` |
| 2026.5 | 64 | `812b7f03c261e611cce52c42729b46035068aec03e3c2eef6adab09628ba4b25` |
| 2026.5 | 1,000 | `1a1af7a16b5cfd9541935583119de3edc48c17f3cddfe3cfbe11854f637ff64a` |
| 2100 | 64 | `f0076dc83da137a1f1c92ee9815446badfdcd1e23ff24caa006db649ca055eb5` |
| 2100 | 1,000 | `bc19c862c265ed545aac20395c787296a6f70e986889532884ccb0c71295976c` |

## Experiment 2: sensitivity

Run 20261230T173222Z-sensitivity, 0.73 s, on Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39, Python 3.13.18, Intel(R) Xeon(R) Processor @ 2.10GHz.

| Group | Change | Catalogue digest changed | Geometry changed | Fingerprint changed | Stars in a new cell | Largest shift (mas) | As expected |
|---|---|---|---|---|---|---|---|
| no real change | rows in random order | no | no | no | 0 | 0 | yes |
| no real change | a trailing zero added to every value | no | no | no | 0 | 0 | yes |
| no real change | epoch written as J2026.50 | no | no | no | 0 | 0 | yes |
| epoch | +0.00000001 yr | no | no | yes | 0 | 0 | yes |
| epoch | +0.00001 yr | no | no | yes | 0 | 0 | yes |
| epoch | +0.0001 yr | no | yes | yes | 2 | 0.0206 | yes |
| epoch | +0.001 yr | no | yes | yes | 24 | 0.0945 | yes |
| epoch | +0.01 yr | no | yes | yes | 62 | 0.859 | yes |
| epoch | +0.1 yr | no | yes | yes | 64 | 8.65 | yes |
| epoch | +1 yr | no | yes | yes | 64 | 86.5 | yes |
| epoch | +10 yr | no | yes | yes | 64 | 865 | yes |
| position | declination of one selected star +0.001 mas | yes | no | yes | 0 | 0 | yes |
| position | declination of one selected star +0.1 mas | yes | yes | yes | 1 | 0.111 | yes |
| position | declination of one selected star +1 mas | yes | yes | yes | 1 | 1.01 | yes |
| position | declination of one selected star +1 arcsec | yes | yes | yes | 1 | 1,000 | yes |
| position | declination of one unselected star +1 arcsec | yes | no | yes | 0 | 0 | yes |
| proper motion | pmdec of one selected star +1 mas/yr | yes | yes | yes | 1 | 10.5 | yes |
| selection | one selected star removed | yes | yes | yes | 0 | 0 | yes |
| selection | one more star requested | no | yes | yes | 0 | 0 | yes |
| catalogue version | same rows, different release label | yes | no | yes | 0 | 0 | yes |
| catalogue version | Gaia DR2 sample instead of DR3 (different stars) | yes | yes | yes | 0 | n/a | yes |
| precision | ra and dec rounded to 12 decimals of a degree | yes | no | yes | 0 | 0 | yes |
| precision | ra and dec rounded to 10 decimals of a degree | yes | no | yes | 0 | 0 | yes |
| precision | ra and dec rounded to 9 decimals of a degree | yes | yes | yes | 4 | 0.0206 | yes |
| precision | ra and dec rounded to 8 decimals of a degree | yes | yes | yes | 37 | 0.0357 | yes |
| precision | ra and dec rounded to 7 decimals of a degree | yes | yes | yes | 64 | 0.224 | yes |
| precision | ra and dec rounded to 6 decimals of a degree | yes | yes | yes | 64 | 2.07 | yes |

Mean fingerprint bits changed when it changes: 126.7 of 256. This is a property of SHA-256, not of astronomy.

Implementation error: 64-bit floats used in place of exact decimals

| Grid exponent | Stars | Stars in a different cell |
|---|---|---|
| 8 | 1,000 | 0 |
| 10 | 1,000 | 0 |
| 12 | 1,000 | 0 |
| 14 | 1,000 | 45 |

If the catalogue digest and settings match but the fingerprint differs, the inputs are identical, so the fault is in an implementation.

## Experiment 3: entropy assessment

Run 20261230T173222Z-entropy, 21.16 s, on Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39, Python 3.13.18, Intel(R) Xeon(R) Processor @ 2.10GHz.

| Source | Kind | Credited min-entropy | Rebuilt exactly from public files | SP 800-22 tests consistent | SP 800-90B minimum per bit |
|---|---|---|---|---|---|
| Operating-system generator (os.urandom) | operating system | 8 per byte, by the design of the operating system | no | 9 of 9 | 0.877 |
| Gaia DR3 positions, motions and parallaxes | public, deterministic | 0: anyone can recompute it from public files | yes | 1 of 9 | 0.595 |
| Gaia DR3 published standard errors | public, deterministic | 0: anyone can recompute it from public files | yes | 0 of 9 | 0.581 |
| Celestial map cells | public, deterministic | 0: anyone can recompute it from public files | yes | 0 of 9 | 0.136 |
| SHA-256 stream seeded by the public map fingerprint | public, deterministic | 0: anyone can recompute it from public files | yes | 9 of 9 | 0.892 |
| Low bits of real TESS brightness measurements | real observations, published | 0: anyone can recompute it from public files | yes | 8 of 8 | 0.803 |
| The same TESS bits after SHA-256 | real observations, published | 0: anyone can recompute it from public files | yes | 8 of 8 | 0.804 |
| Operating-system secret mixed with TESS bits (HKDF) | operating system plus published observations | 256 per 32-byte key, all from the operating system | no | 9 of 9 | 0.922 |

No astronomical source tested adds credited entropy, because each one is published and was recomputed exactly. The hash stream of public data gives results like the operating-system generator while containing no secret at all.

Noise in real TESS measurements

| Light curve | Samples | Measured noise / stated error | Marginal min-entropy per sample | Gaussian theory |
|---|---|---|---|---|
| tess-tic160148385-s02 | 18,314 | 0.963 | 2.82 | 3.33 |
| tess-tic55652896-s01 | 18,103 | 0.989 | 2.88 | 3.33 |

Would a second survey agree? (simulation from published covariances)

| At | Grid exponent | Cell (mas) | Stars in the same cell | log10 chance that the whole map agrees | Uncertainty bits per star |
|---|---|---|---|---|---|
| reference epoch | 5 | 2,063 | 1 | -0.000434 | 0 |
| reference epoch | 6 | 206 | 0.997 | -0.00804 | 0 |
| reference epoch | 7 | 20.6 | 0.967 | -0.0788 | 0 |
| reference epoch | 8 | 2.06 | 0.73 | -0.78 | 0 |
| reference epoch | 9 | 0.206 | 0.194 | -8.04 | 4.75 |
| reference epoch | 10 | 0.0206 | 0.0117 | -67.4 | 11.4 |
| epoch 2026.5 | 5 | 2,063 | 0.995 | -0.0102 | 0 |
| epoch 2026.5 | 6 | 206 | 0.955 | -0.0961 | 0 |
| epoch 2026.5 | 7 | 20.6 | 0.665 | -0.986 | 0 |
| epoch 2026.5 | 8 | 2.06 | 0.151 | -10.5 | 5.47 |
| epoch 2026.5 | 9 | 0.206 | 0.00734 | -80.6 | 12.1 |
| epoch 2026.5 | 10 | 0.0206 | 8.55e-05 | too small to measure | 18.8 |

Limits

- Statistical tests can reject a bad generator. They can never show that data is secret or unpredictable.
- The estimators assume the attacker sees only the source's statistics. Here the attacker has the published files, so the credited entropy of every astronomical source is 0.
- Only 9 of 15 SP 800-22 tests and 5 of 10 SP 800-90B estimators are implemented; neither is NIST's own validated software.
- SP 800-90B asks for 1,000,000 raw consecutive samples. The TESS and Gaia sources have far fewer, and TESS cadences with quality flags were removed.
- Results for the operating-system and combined sources differ slightly in every run, because fresh random bytes are drawn.

## Experiment 4: performance

Run 20261230T173243Z-performance, 9.69 s, on Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39, Python 3.13.18, Intel(R) Xeon(R) Processor @ 2.10GHz.

| Operation | Median ms |
|---|---|
| HKDF-SHA-256 | 0.00274 |
| Argon2id (passphrase only) | 63.6 |
| Map of 16 stars | 1.83 |
| Map of 64 stars | 5.34 |
| Map of 256 stars | 19.4 |
| Map of 1000 stars | 57 |

| Cipher | Message | Encrypt ms | Encrypt, map ready ms | Baseline encrypt ms | Decrypt ms | Baseline decrypt ms | Overhead | Baseline overhead | Peak memory | Baseline peak |
|---|---|---|---|---|---|---|---|---|---|---|
| AES-256-GCM | 16 B | 5.84 | 0.088 | 0.00492 | 6 | 0.00404 | 1012 B | 60 B | 32.3 KiB | 426 B |
| AES-256-GCM | 1 KiB | 5.94 | 0.0882 | 0.00519 | 6.03 | 0.00443 | 1012 B | 60 B | 32.3 KiB | 2.38 KiB |
| AES-256-GCM | 64 KiB | 5.93 | 0.0955 | 0.0126 | 6.05 | 0.0117 | 1012 B | 60 B | 214 KiB | 128 KiB |
| AES-256-GCM | 1 MiB | 6.62 | 0.404 | 0.217 | 6.43 | 0.251 | 1012 B | 60 B | 3.02 MiB | 2 MiB |
| AES-256-GCM | 16 MiB | 14.1 | 4.72 | 4 | 13.4 | 3.85 | 1012 B | 60 B | 48 MiB | 32 MiB |
| ChaCha20-Poly1305 | 16 B | 7 | 0.107 | 0.00555 | 7.48 | 0.00484 | 1018 B | 60 B | 32.3 KiB | 426 B |
| ChaCha20-Poly1305 | 1 KiB | 7.25 | 0.11 | 0.0084 | 7.66 | 0.00754 | 1018 B | 60 B | 32.3 KiB | 2.38 KiB |
| ChaCha20-Poly1305 | 64 KiB | 7.38 | 0.14 | 0.0291 | 7.33 | 0.0287 | 1018 B | 60 B | 214 KiB | 128 KiB |
| ChaCha20-Poly1305 | 1 MiB | 8.2 | 0.598 | 0.416 | 8.04 | 0.434 | 1018 B | 60 B | 3.02 MiB | 2 MiB |
| ChaCha20-Poly1305 | 16 MiB | 19 | 8.88 | 8.14 | 20 | 8.08 | 1018 B | 60 B | 48 MiB | 32 MiB |

- The baseline uses the same library, cipher, HKDF, salt and nonce sizes, so the difference is the celestial map plus metadata handling.
- encrypt_map_ready excludes building the map, as when several messages share one configuration.
- peak_bytes counts Python-managed memory only; memory used inside OpenSSL is not included. Argon2id uses 64 MiB there by design.
- Times depend on the machine. Compare ratios, not absolute values.

## Experiment 5: security tests

Run 20261230T173253Z-security, 2.24 s, on Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39, Python 3.13.18, Intel(R) Xeon(R) Processor @ 2.10GHz.

44 of 44 checks passed.

| Group | Check | Passed | Detail |
|---|---|---|---|
| round trip | correct key opens the message | yes | content is identical |
| wrong secret | another random key | yes | refused: wrong_key_or_metadata |
| wrong secret | key with one bit changed | yes | refused: wrong_key_or_metadata |
| wrong secret | passphrase given instead of the key | yes | refused: invalid_key |
| ciphertext | one bit flipped in each of 86 ciphertext and tag bytes | yes | 0 accepted |
| ciphertext | last byte removed | yes | refused: authentication_failed |
| ciphertext | one byte appended | yes | refused: authentication_failed |
| metadata | one bit flipped in each of 950 metadata bytes | yes | 0 accepted |
| metadata | creation time changed | yes | refused: authentication_failed |
| metadata | message id changed | yes | refused: authentication_failed |
| metadata | nonce changed | yes | refused: authentication_failed |
| metadata | cipher name changed | yes | refused: wrong_key_or_metadata |
| metadata | salt changed | yes | refused: wrong_key_or_metadata |
| metadata | epoch changed | yes | refused: mapping_mismatch |
| metadata | epoch and fingerprint both changed consistently | yes | refused: wrong_key_or_metadata |
| metadata | unknown entry added | yes | refused: invalid_envelope |
| nonces | nonce, salt and message id all unique over 2000 messages | yes | each message also has its own derived key |
| replay | first opening on a receiver | yes | accepted once |
| replay | same message sent again | yes | refused: replay_detected |
| replay | replay with a new message id | yes | refused: authentication_failed |
| reference data | catalogue not installed | yes | refused: catalogue_missing |
| reference data | installed catalogue has other content | yes | refused: catalogue_mismatch |
| malformed records | right ascension of 360 | yes | refused: invalid_catalogue |
| malformed records | declination of 91 | yes | refused: invalid_catalogue |
| malformed records | NaN position | yes | refused: invalid_catalogue |
| malformed records | infinite proper motion | yes | refused: invalid_catalogue |
| malformed records | missing cell | yes | refused: invalid_catalogue |
| malformed records | duplicate source | yes | refused: invalid_catalogue |
| malformed records | only one proper-motion component | yes | refused: invalid_catalogue |
| malformed records | negative source id | yes | refused: invalid_catalogue |
| malformed records | no rows | yes | refused: invalid_catalogue |
| units and epochs | unsupported unit | yes | refused: invalid_catalogue |
| units and epochs | epoch 'B1950.0' | yes | refused: invalid_input |
| units and epochs | epoch '1500' | yes | refused: invalid_input |
| units and epochs | epoch '2016-01-01' | yes | refused: invalid_input |
| units and epochs | epoch '' | yes | refused: invalid_input |
| units and epochs | epoch 'NaN' | yes | refused: invalid_input |
| units and epochs | epoch '2016.0000000001' | yes | refused: invalid_input |
| units and epochs | row epoch differs from the stated one | yes | refused: invalid_catalogue |
| hostile astronomy | attacker-chosen observations still give different keys for different system secrets | yes | the operating-system bytes are always mixed in whole |
| no secrecy from the map | star-index representation undone without any key | yes | expected: this encoding is public and is not protection |
| no secrecy from the map | message using that representation still needs the key | yes | refused without the key |
| secret handling | key does not appear in the exported file | yes | checked raw, hex and text forms |
| secret handling | key hidden in printed form | yes | SecretKey() |
