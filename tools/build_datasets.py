"""Rebuild the bundled datasets from their published source archives.

    python tools/build_datasets.py --pyia pyia-2.0.0.tar.gz --eleanor eleanor-2.0.5.tar.gz

Needs astropy and numpy, which the application itself does not need for this. Both archives are on PyPI; their
SHA-256 values are checked below. No value is generated here except in the catalogue
whose name starts with 'synthetic'.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import random
import tarfile
import warnings
from pathlib import Path

import numpy as np
from astropy.io import fits

from cosmomine.astro import catalogue as cat
from cosmomine.astro.ingest import ingest_csv

ROOT = Path(__file__).resolve().parents[1] / "src" / "cosmomine" / "data"
ACCESSED = "2026-12-30"
PYIA = ("https://files.pythonhosted.org/packages/e1/e1/56454c1ce5145f2ec46bb41bc41d3aa9d697715d93eb7dfb0191de08079b/pyia-2.0.0.tar.gz",
        "5054b15f0d324bb05b4ad2f4d223390fef7d670894e591257d5a38d06372ce99")  # fmt: skip
ELEANOR = ("https://files.pythonhosted.org/packages/a2/c8/9e7e352a78645cd49e33e8f4c5d20b562ee82fabbba5bb11dfe73ce7bb1a/eleanor-2.0.5.tar.gz",
           "e0b579e405c6a8c3f5cd48d3c26ec77ac57a07e61d34609a69a936b501376436")  # fmt: skip


def members(path: Path, sha256: str, wanted: dict[str, str]) -> dict[str, bytes]:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise SystemExit(f"{path} does not have the expected SHA-256")
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        return {k: tar.extractfile(v).read() for k, v in wanted.items()}  # type: ignore[union-attr]


def text(value: object) -> str:
    """Shortest text that reads back to the same binary number, so FITS values are kept exactly."""
    if np.ma.is_masked(value) or (isinstance(value, np.floating) and not np.isfinite(value)):
        return ""
    return str(int(value)) if isinstance(value, np.integer) else str(value.item() if isinstance(value, np.float64) else value)


def gaia_csv(raw: bytes) -> bytes:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with fits.open(io.BytesIO(raw)) as hdus:
            table = hdus[1].data
            names = {c.lower(): c for c in hdus[1].columns.names}
            wanted = ["source_id", "ref_epoch", *("phot_g_mean_mag" if f == "mag" else f for f in cat.FIELDS)]
            wanted = [w for w in wanted if w in names]
            columns = [table[names[w]] for w in wanted]
            lines = [",".join(wanted)] + [",".join(text(c[i]) for c in columns) for i in range(len(table))]
    return ("\n".join(lines) + "\n").encode("ascii")


def build_gaia(archive: Path) -> None:
    base = "pyia-2.0.0/tests/data/"
    raw = members(archive, PYIA[1], {"dr3": base + "gdr3_sm.fits", "dr2": base + "gdr2_sm.fits"})
    for key, epoch in (("dr3", "2016.0"), ("dr2", "2015.5")):
        label = key.upper()
        provenance = {
            "origin": f"ESA Gaia Archive, table gaia{key}.gaia_source",
            "origin_url": "https://gea.esac.esa.int/archive/",
            "obtained_from": PYIA[0],
            "obtained_from_sha256": PYIA[1],
            "obtained_file": base + f"g{key}_sm.fits",
            "obtained_file_sha256": hashlib.sha256(raw[key]).hexdigest(),
            "obtained_note": "Second-hand copy: test data of the open-source pyia package. The rows have not been compared with the ESA archive, because the build machine could not reach it.",
            "accessed": ACCESSED,
            "licence": "CC BY-NC 3.0 IGO",
            "licence_url": "https://www.cosmos.esa.int/web/gaia-users/license",
            "licence_note": "As stated on ESA's Gaia licence page (stored copy of 2026-10-27). Non-commercial use with attribution. Other sites describe Gaia data as CC BY-SA 3.0 IGO; confirm with ESA before redistributing.",
            "credit": "This work has made use of data from the European Space Agency (ESA) mission Gaia, processed by the Gaia Data Processing and Analysis Consortium (DPAC). Funding for the DPAC has been provided by national institutions, in particular the institutions participating in the Gaia Multilateral Agreement.",
            "selection": "All 1,000 rows of the source file. The query that made the file is not recorded in it. Its random_index values are all low and every row has a parallax, which suggests a random_index cut with a parallax requirement; that is an inference.",
            "selected_fields": "source_id and the fields listed under units",
            "preprocessing": "FITS binary values written as the shortest decimal text that restores the same binary number. No rounding, no unit change, no row removed.",
        }
        if key == "dr3":
            provenance["doi"] = "https://doi.org/10.5270/esa-qa4lep3"
        catalogue = ingest_csv(gaia_csv(raw[key]), id=f"gaia-{key}-sample-1000", name=f"Gaia {label} sample (1,000 stars)",
                               release=f"Gaia {label}", reference_epoch=epoch, kind="real", provenance=provenance)  # fmt: skip
        cat.save(catalogue, ROOT / "catalogues" / catalogue.id)
        print(catalogue.id, len(catalogue.stars), catalogue.sha256)


def build_synthetic() -> None:
    rng = random.Random("cosmomine synthetic fixture 1")
    lines = ["source_id,ra,dec,parallax,pmra,pmdec,radial_velocity,phot_g_mean_mag,ruwe,ra_error,dec_error,parallax_error,pmra_error,pmdec_error"]
    for i in range(1, 401):
        z = rng.uniform(-1, 1)
        dec = np.degrees(np.arcsin(z))
        rv = f"{rng.gauss(0, 30):.3f}" if i % 3 == 0 else ""
        lines.append(f"{i},{rng.uniform(0, 360):.12f},{dec:.12f},{rng.uniform(0.5, 100):.6f},{rng.gauss(0, 200):.6f},"
                     f"{rng.gauss(0, 200):.6f},{rv},{rng.uniform(3, 15):.4f},1.0,0.05,0.05,0.06,0.06,0.06")  # fmt: skip
    catalogue = ingest_csv(("\n".join(lines) + "\n").encode(), id="synthetic-fixture-400", kind="synthetic",
        name="SYNTHETIC test fixture (400 invented stars, not real data)", release="synthetic-1", reference_epoch="2016.0",
        provenance={"origin": "Generated by tools/build_datasets.py with a fixed seed", "accessed": ACCESSED,
                    "licence": "None needed: invented numbers", "selection": "Not applicable",
                    "preprocessing": "Not applicable", "warning": "These stars do not exist. For software tests only."})  # fmt: skip
    cat.save(catalogue, ROOT / "catalogues" / catalogue.id)
    print(catalogue.id, len(catalogue.stars), catalogue.sha256)


def build_tess(archive: Path) -> None:
    base = "eleanor-2.0.5/notebooks/"
    files = {
        "tess-tic55652896-s01": "hlsp_tess-data-alerts_tess_phot_00055652896-s01_tess_v1_lc.fits",
        "tess-tic160148385-s02": "hlsp_tess-data-alerts_tess_phot_00160148385-s02_tess_v1_lc.fits",
    }
    raw = members(archive, ELEANOR[1], {k: base + v for k, v in files.items()})
    for key, data in raw.items():
        with fits.open(io.BytesIO(data)) as hdus:
            head, t = hdus[0].header, hdus[1].data
            keep = (t["QUALITY"] == 0) & np.isfinite(t["SAP_FLUX"]) & np.isfinite(t["SAP_FLUX_ERR"])
            rows = zip(t["CADENCENO"][keep], t["SAP_FLUX"][keep], t["SAP_FLUX_ERR"][keep])
            body = "cadence,sap_flux,sap_flux_err\n" + "".join(f"{text(c)},{text(f)},{text(e)}\n" for c, f, e in rows)
            meta = {
                "id": key, "object": head["OBJECT"], "sector": head["SECTOR"], "pipeline": head["PROCVER"], "kind": "real",
                "description": "TESS 2-minute simple aperture photometry: measured flux and its estimated error.",
                "units": {"sap_flux": "electron/s", "sap_flux_err": "electron/s"},
                "rows_in_source": int(len(t)), "rows_kept": int(keep.sum()),
                "selection": "QUALITY == 0 and finite flux and error",
                "origin": "MAST, high-level science product tess-data-alerts",
                "origin_url": "https://archive.stsci.edu/", "obtained_from": ELEANOR[0], "obtained_from_sha256": ELEANOR[1],
                "obtained_file": base + files[key], "obtained_file_sha256": hashlib.sha256(data).hexdigest(),
                "obtained_note": "Second-hand copy shipped with the open-source eleanor package.", "accessed": ACCESSED,
                "licence": "CC BY 4.0 (MAST policy for high-level science products)",
                "licence_url": "https://archive.stsci.edu/publishing/data-use",
                "credit": "This work includes data collected by the TESS mission, obtained from MAST at STScI. Funding for TESS is provided by NASA.",
                "preprocessing": "Rows filtered as above; values written as the shortest decimal text that restores the same 32-bit number.",
                "csv_sha256": hashlib.sha256(body.encode()).hexdigest(),
            }  # fmt: skip
        out = ROOT / "observations"
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{key}.csv.gz").write_bytes(gzip.compress(body.encode(), 9, mtime=0))
        (out / f"{key}.json").write_bytes((json.dumps(meta, indent=2) + "\n").encode())
        print(key, meta["rows_kept"], meta["csv_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pyia", type=Path, required=True)
    parser.add_argument("--eleanor", type=Path, required=True)
    args = parser.parse_args()
    build_gaia(args.pyia)
    build_synthetic()
    build_tess(args.eleanor)
