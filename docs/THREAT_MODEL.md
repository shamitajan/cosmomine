# Threat model

**Protected:** message content and file name (confidential); content and metadata (integrity).
**Trusted:** the computers of sender and receiver, their operating-system random generator, the Python packages in `requirements.lock`, and the route used to share the secret.
**Not trusted:** the catalogue and its supplier, the network, stored files, anyone without the secret.

| Attacker | What they gain | Defence | Checked by |
|---|---|---|---|
| Knows the whole catalogue | Nothing: it is public by design | Secrecy rests on the key alone | Experiment 5, "no secrecy from the map" |
| Knows the mapping algorithm | Nothing: it is published here | Same | Same |
| Has ciphertext and metadata | Size, time, map settings, message id | AEAD hides content and file name | `test_two_installations`, `test_nothing_secret_is_written_to_disk` |
| Changes ciphertext or metadata | Can make a message unreadable | Every byte is authenticated | One bit changed in every byte of a message: all refused |
| Rebuilds the map | The same fingerprint as everybody else | It is not a key | Experiment 3 |
| Guesses the secret | Hopeless for a generated key; realistic for a weak passphrase | 256-bit keys; Argon2id slows passphrase guessing | Wrong-key tests |
| Supplies altered star records | Denial of service: maps differ and messages do not open | Digest in every message; stored files re-checked when loaded. Confidentiality does not depend on the data | "installed catalogue has other content", `test_altered_stored_catalogue_is_refused` |
| Replays an old message | Accepted once per installation, or whenever the check is off | Local record of authenticated message ids; authenticated creation time shown | Experiment 5, "replay" |
| Sends a hostile file | An error message | Strict parser, size limits, fixed Argon2id cost, safe file names | `test_junk_files`, `test_hostile_argon2_settings...` |
| Runs a malicious web site in your browser | Nothing | Local address only, host check, session token, content policy | `test_other_sites_cannot_use_it` |
| Controls your computer | Everything | Out of scope | |

## Terms kept apart

| Term | In COSMOMINE |
|---|---|
| Confidentiality | From AEAD under a secret key |
| Integrity | From the AEAD tag over header and content |
| Authentication | Proves that somebody with the shared key made the message, not which person |
| Key derivation | Turns one strong secret into per-message keys. It cannot make a weak secret strong |
| Entropy | What an attacker does not know. From the operating system or the user, never from published data |
| Reproducibility | From exact arithmetic and canonical encoding. It requires public, fixed inputs, the opposite of entropy |
| Replay resistance | From the receiver's local record, not from the cipher |
| Availability | Both sides need the same catalogue file. If it is lost, messages cannot be opened, even with the key. **Keep a copy** |

## Remaining risks

- A new installation, another computer or a deleted data folder has no replay record.
- A catalogue that was wrong *before* both sides installed it is reproduced faithfully. COSMOMINE detects differences, not astronomical errors. Finding such errors is a separate research question and is not implemented here.
- Side channels, compromised dependencies and malware are not addressed.
