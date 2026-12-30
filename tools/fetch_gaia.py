"""Get Gaia DR3 data straight from the ESA archive (needs internet access; the application never does).

    python tools/fetch_gaia.py verify                      compare the bundled sample with ESA's own values
    python tools/fetch_gaia.py download --limit 2000 --mag-max 10 --out mine.csv

STATUS: the comparison and parsing code is tested offline. The live download has NOT
been tested, because the machine this was built on could not reach the archive.
Import a downloaded file with `cosmomine import-catalogue`, or in the web interface.
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from cosmomine.astro.catalogue import FIELDS, Catalogue, load
from cosmomine.service import bundled_data

URL = "https://gea.esac.esa.int/tap-server/tap/sync"
COLUMNS = ["source_id", "ref_epoch", *("phot_g_mean_mag" if f == "mag" else f for f in FIELDS)]


def query(adql: str) -> bytes:
    body = urllib.parse.urlencode({"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": adql}).encode()
    with urllib.request.urlopen(urllib.request.Request(URL, body), timeout=300) as r:
        data: bytes = r.read()
    if not data.startswith(b"source_id"):
        raise SystemExit("the archive did not return a table:\n" + data[:500].decode("utf-8", "replace"))
    return data


def compare(sample: Catalogue, data: bytes) -> list[str]:
    """Differences between the bundled rows and archive rows. Single-precision columns are compared as such."""
    theirs = {r["source_id"]: r for r in csv.DictReader(io.StringIO(data.decode()))}
    out = []
    for star in sample.stars:
        row = theirs.get(str(star.source_id))
        if row is None:
            out.append(f"{star.source_id}: not returned by the archive")
            continue
        for f in FIELDS:
            text = row["phot_g_mean_mag" if f == "mag" else f]
            a, b = star[f], None if text in ("", "null") else float(text)
            double = f in ("ra", "dec", "parallax", "pmra", "pmdec")
            if (a is None) != (b is None) or (a is not None and b is not None and abs(float(a) - b) > (1e-15 if double else 1e-6) * max(abs(b), 1e-3)):
                out.append(f"{star.source_id}: {f} is {a} here and {text or 'empty'} in the archive")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("verify")
    d = sub.add_parser("download")
    d.add_argument("--limit", type=int, default=1000)
    d.add_argument("--mag-max", type=float, default=12.0)
    d.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    columns = ", ".join(COLUMNS)
    if args.command == "download":
        adql = (f"SELECT TOP {args.limit} {columns} FROM gaiadr3.gaia_source WHERE phot_g_mean_mag < {args.mag_max} "
                "AND parallax IS NOT NULL ORDER BY random_index")  # fmt: skip
        args.out.write_bytes(query(adql))
        print(f"Saved {args.out}. Record this query as the selection when you import it:\n{adql}")
        return 0
    sample = load(bundled_data() / "catalogues" / "gaia-dr3-sample-1000")
    ids = ", ".join(str(s.source_id) for s in sample.stars)
    differences = compare(sample, query(f"SELECT TOP 2000 {columns} FROM gaiadr3.gaia_source WHERE source_id IN ({ids})"))
    print("\n".join(differences) or f"All {len(sample.stars)} rows agree with the ESA archive.")
    return 1 if differences else 0


if __name__ == "__main__":
    sys.exit(main())
