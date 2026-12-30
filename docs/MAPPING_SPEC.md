# Celestial mapping specification, `cosmomine-map-1`

The mapping is a deterministic public function M(C, S): C is a catalogue and S the settings. It gives a list of integer cells and a 32-byte fingerprint. It is not secret and adds no secrecy.

## 1. Catalogue

Frame ICRS, epochs as Julian years in TCB, units as below. Every value is an exact decimal.

| Field | Unit | Rule |
|---|---|---|
| `source_id` | integer | 0 to 2^63 - 1, unique |
| `ra` | deg | 0 <= ra < 360 |
| `dec` | deg | -90 to 90 |
| `parallax`, `ra_error`, `dec_error`, `parallax_error` | mas | errors positive; negative parallaxes are valid measurements |
| `pmra`, `pmdec`, `pmra_error`, `pmdec_error` | mas/yr | `pmra` includes cos(dec); both motions present or both absent |
| `radial_velocity` | km/s | optional |
| `mag`, `ruwe` | mag, none | optional |
| ten correlations `a_b_corr` | none | -1 to 1 |

Import accepts other declared units and multiplies by an exact factor. `mu_alpha` is multiplied by cos(dec) and rounded to 12 decimals, only when declared. One bad record rejects the file.

**Number text.** Fixed point, no exponent, no trailing zeros, no `-0`. Nothing is rounded. Missing is an empty cell.

**Catalogue digest.** SHA-256 of a canonical JSON line with schema, id, release, frame, time scale, reference epoch, fields and units, then `\n`, then one line per record sorted by `source_id`: the cells joined with commas, then `\n`. Row order in the source file therefore has no effect. The descriptive name and the provenance text are not part of the digest.

## 2. Settings

Catalogue id, release and digest; epoch; motion model; grid exponent k (4 to 14); ordering; selection (count N, ranking, optional magnitude range, minimum parallax/error, maximum RUWE, sky region). The complete object is in every message header. Unknown or non-canonical settings are refused.

## 3. Algorithm

1. **Check** that the catalogue's id, release and digest equal those in the settings.
2. **Filter.** A star needs both proper motions unless motion is ignored, a magnitude if magnitude is used in any way, and any value a filter uses. The region test is r · c >= cos(radius) at the reference epoch.
3. **Rank and keep N.** By (magnitude, id), by id, or by SHA-256 of a public label and the id. Fewer than N eligible stars is an error, not a shorter map.
4. **Propagate** by t = epoch - reference epoch, with the standard model of stellar motion (Gaia DR3 documentation 4.1.7, equations 4.9 to 4.12):

   ```
   r = (cos d cos a, cos d sin a, sin d)
   p = (-sin a, cos a, 0)         q = (-sin d cos a, -sin d sin a, cos d)
   mu = p pmra + q pmdec          m_r = v_r parallax / 4.740470464    (both converted to rad/yr)
   f = [1 + 2 m_r t + (|mu|^2 + m_r^2) t^2]^(-1/2)
   u = [r (1 + m_r t) + mu t] f
   ```
   m_r is 0 when the radial velocity is missing or the parallax is missing or not positive.
5. **Quantise** each component of u: n = round-half-even(u · 10^k).
6. **Order** by (n_z, id), by id, or by (magnitude, id). n_z rises with declination at the epoch.
7. **Serialise** as ASCII: `cosmomine-map-1\n`, `quantum=1e-k\n`, `stars=N\n`, then `id,nx,ny,nz\n` per star.

**Geometry digest** G = SHA-256(serialisation).
**Fingerprint** F = SHA-256(LP(`cosmomine/mapping-context/1`, canonical JSON of the settings, G)), where LP puts an 8-byte big-endian length before each part.

## 4. Arithmetic

Python `decimal`, 50 significant digits, round-half-even. Angles are reduced exactly in degrees to 0 to 45, then sin and cos use Taylor series until terms fall below 1e-55. No float, clock, locale or random number takes part. Positions in decimal degrees shown on screen are floats and are never hashed.

## 5. What the two digests tell you

| Catalogue digest | Settings | Geometry | Meaning |
|---|---|---|---|
| same | same | same | Reproduced |
| same | same | different | Fault in an implementation |
| different | same choices | same | Data changed, but not for the selected stars at this grid |
| different | same choices | different | Data changed for the selection |
| same | different | either | A deliberate change of settings |

## 6. Limits

- The direction is barycentric. Annual parallax, aberration, light deflection, light-time, orbital motion and acceleration are left out.
- At the default grid (k = 10, about 0.02 mas) one cell is smaller than most Gaia uncertainties. The map identifies the *catalogue*; it does not say where the stars really are to that precision. An independent survey would not reproduce it.
- Results match ERFA `starpm` to better than 0.001 mas for the 695 sample stars with parallax above 0.1 mas, over +10.5 and -100 years (`tests/test_astronomy.py`).
