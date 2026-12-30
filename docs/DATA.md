# Data sources and licences

The exact record of each file (address, SHA-256, date, fields, units, epoch, selection, preprocessing, credit) is in its own `catalogue.json` or `.json` file, and in the interface under Catalogues.

| Dataset | Content | Origin | Obtained from | Licence |
|---|---|---|---|---|
| `gaia-dr3-sample-1000` | 1,000 real stars, J2016.0 | ESA Gaia Archive, `gaiadr3.gaia_source` | Test data in the `pyia` 2.0.0 package on PyPI | CC BY-NC 3.0 IGO |
| `gaia-dr2-sample-1000` | 1,000 other real stars, J2015.5 | ESA Gaia Archive, `gaiadr2.gaia_source` | Same | CC BY-NC 3.0 IGO |
| `synthetic-fixture-400` | **Invented** stars for software tests | `tools/build_datasets.py`, fixed seed | | None needed |
| `tess-tic55652896-s01`, `tess-tic160148385-s02` | Real TESS 2-minute brightness measurements | MAST, `tess-data-alerts` | Notebooks in the `eleanor` 2.0.5 package on PyPI | CC BY 4.0 |

## Points to settle before you publish

1. **The Gaia rows are a second-hand copy.** The build computer could not reach ESA's archive. On a computer with internet access, `python tools/fetch_gaia.py verify` compares all rows with ESA's values. The live connection of that tool has not been tested.
2. **The original query is unknown.** The rows are not a random sample of Gaia: every one has a parallax, and magnitudes run from 11.5 to 21.0. Do not draw conclusions about Gaia from them.
3. **Licence.** ESA's licence page gives CC BY-NC 3.0 IGO: attribution, no commercial use. Some other sites say CC BY-SA 3.0 IGO. Read https://www.cosmos.esa.int/web/gaia-users/license and ESA's terms before making the repository public or using it commercially. No permission has been asked for or received.

## Limits of a public catalogue

- It is public, so it can hold no secret, and it is stable and precise, so its values are predictable by design.
- A later release changes the values. A message stays tied to the exact release and rows it was made with.
- Both sides must keep the same file.

## Use your own subset

`python tools/fetch_gaia.py download --limit 2000 --mag-max 10 --out mine.csv`, or save a CSV from the [Gaia Archive](https://gea.esac.esa.int/archive/), then import it in the interface or with `cosmomine import-catalogue`.

## Credits

This work has made use of data from the European Space Agency (ESA) mission [Gaia](https://www.cosmos.esa.int/gaia), processed by the Gaia Data Processing and Analysis Consortium ([DPAC](https://www.cosmos.esa.int/web/gaia/dpac/consortium)). Funding for the DPAC has been provided by national institutions, in particular the institutions participating in the Gaia Multilateral Agreement.

This work includes data collected by the TESS mission, obtained from the MAST archive at the Space Telescope Science Institute. Funding for the TESS mission is provided by NASA.
