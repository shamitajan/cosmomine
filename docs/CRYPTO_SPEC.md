# Cryptographic design, message format 1

No cipher, hash, KDF or random generator was invented or implemented here. All come from the `cryptography` package, which uses OpenSSL.

## Primitives

| Purpose | Choice |
|---|---|
| Encryption with authentication | AES-256-GCM (default) or ChaCha20-Poly1305 |
| Key derivation | HKDF-SHA-256 (RFC 5869) |
| Passphrases | Argon2id, 64 MiB, 3 passes, 4 lanes (RFC 9106, second recommended option), 16-byte salt, NFC-normalised UTF-8 |
| Hash | SHA-256 |
| Random values | `os.urandom` |

## Keys

The master key K is 32 bytes from `os.urandom`, or the Argon2id output for a passphrase. Its text form is `cosmokey1_` and base64url of K with a 4-byte checksum against typing mistakes.

For each message, with a new random 32-byte salt, and LP as in the mapping specification:

```
aead_key   = HKDF(ikm=K, salt, info=LP("cosmomine/v1/aead-key",       suite, F), 32 bytes)
commitment = HKDF(ikm=K, salt, info=LP("cosmomine/v1/key-commitment", suite, F), 32 bytes)
```

F is the map fingerprint. The nonce is 12 random bytes. Because the salt gives each message its own key, a nonce would have to repeat *together with* a salt before it mattered.

The commitment is stored and compared in constant time before decryption. AES-GCM and ChaCha20-Poly1305 do not by themselves bind a ciphertext to one key; the commitment adds this and also tells "wrong secret" apart from "altered ciphertext". It gives no practical help in guessing a 256-bit key. For a passphrase it allows an offline test of guesses, just as the authentication tag does.

## File

```
"COSMO1\n" || length of header (4 bytes, big-endian) || header || ciphertext || 16-byte tag
```

The header is canonical JSON: format, suite, KDF name, passphrase settings and salt (or null), salt, nonce, commitment, message id, creation time, representation, map settings, map fingerprint. **All bytes before the ciphertext are associated data**, so any change makes decryption fail. The encrypted part holds a 4-byte length, a small JSON object with the file name and type, and the content.

## Decryption order

1. Parse strictly: known fields only, canonical form only, fixed Argon2id settings only (a hostile file cannot demand huge memory).
2. Find the catalogue by id and digest. Missing or different: stop.
3. Rebuild the map from this installation's catalogue; its fingerprint must equal the header's.
4. Derive keys from the *recomputed* fingerprint; compare the commitment.
5. Decrypt and authenticate. Nothing is released before this succeeds.
6. Record the message id and apply the replay policy.

## Why the stars cannot weaken this

K is the only secret input, and F appears only in HKDF's `info`. HKDF is designed for a public `info`, including one an attacker chooses: without K the outputs are expected to look random and independent for different `info` (Krawczyk, CRYPTO 2010, under assumptions on HMAC). So a public, predictable or hostile catalogue leaves the message as strong as the same cipher with a plain context string. For the same reason the stars add no strength.

## Optional star-index representation

With `star-index-1`, content byte b at position i becomes perm[(b + i) mod 256], where perm ranks the first 256 mapped stars by x cell. It has no key. The experiment and the tests undo it with public data. It exists to demonstrate that a map-based transformation alone gives no protection, and it is always followed by the real cipher.

## Experimental key mixing

`K = HKDF(ikm=LP(32 bytes from os.urandom, observations), salt="cosmomine/v1/combine", info="cosmomine/v1/master-key")`. The full operating-system secret is always included, so the observations cannot reduce its strength under the usual HKDF assumptions. They are credited with 0 bits.

## Status of the analysis

| Statement | Basis |
|---|---|
| Changed files, wrong keys and wrong maps are refused | Tested here |
| AES-GCM, ChaCha20-Poly1305, HKDF and Argon2id are sound choices | Public literature, not re-examined here |
| The way COSMOMINE combines them is secure | **Argued above, not formally proved and not independently reviewed** |
| Astronomy improves security | **Not claimed. Experiment 3 found no evidence for it** |

## Not provided

- **Sender identity.** Anyone with the shared key can create messages. There are no signatures.
- **Forward secrecy.** A stolen key opens all old messages.
- **Hidden length or metadata.** Message size, time, epoch and catalogue are visible.
- **Key exchange, rotation or revocation.** The two parties must share the key safely themselves.
- **Memory protection.** Python cannot reliably erase secrets from memory.
