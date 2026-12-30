"""The astronomical path, checked against independent software (ERFA) and against known geometry."""

import importlib.util
import json
import math
import random
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from pathlib import Path

import erfa
import numpy as np
import pytest

from cosmomine.astro.catalogue import CORRELATIONS, Catalogue, load, make_star, save
from cosmomine.astro.decimal_math import CONTEXT, PI, sincos_deg
from cosmomine.astro.epoch import julian_year_from_utc, parse_epoch
from cosmomine.astro.ingest import ingest_csv
from cosmomine.astro.mapping import MappingConfig, Selection, build_map, eligible_stars
from cosmomine.astro.propagation import propagate
from cosmomine.errors import CatalogueError, CatalogueMismatch, ValidationError
from cosmomine.service import bundled_data

INFO = {"id": "t", "name": "t", "release": "t", "reference_epoch": "2016.0"}
RAD = math.pi / 180


@pytest.fixture(scope="module")
def dr3():
    return load(bundled_data() / "catalogues" / "gaia-dr3-sample-1000")


def test_trigonometry_matches_libm_and_exact_values():
    for a in ("0", "30", "45", "90", "135", "180", "225", "270", "315", "359.999999", "-30", "12.192710556687654", "720.5"):
        s, c = sincos_deg(Decimal(a))
        assert float(s) == pytest.approx(math.sin(float(a) * RAD), abs=1e-14)
        assert float(c) == pytest.approx(math.cos(float(a) * RAD), abs=1e-14)
    assert abs(sincos_deg(Decimal(30))[0] - Decimal("0.5")) < Decimal("1e-48")
    with localcontext(CONTEXT):
        for a in range(0, 360, 7):
            s, c = sincos_deg(Decimal(a))
            assert abs(s * s + c * c - 1) < Decimal("1e-47")
    assert str(PI).startswith("3.14159265358979323846264338327950288419716939937510")


@pytest.mark.parametrize("years", [10.5, -100.0])
def test_propagation_agrees_with_erfa_on_real_stars(dr3, years):
    """ERFA's starpm also models light-time, hence the small allowance."""
    stars = [s for s in dr3.stars if s["parallax"] > Decimal("0.1")]
    get = lambda n: np.array([float(s[n] or 0) for s in stars])  # noqa: E731
    ra, dec = get("ra") * RAD, get("dec") * RAD
    mas = RAD / 3600000
    end = erfa.starpm(ra, dec, get("pmra") * mas / np.cos(dec), get("pmdec") * mas, get("parallax") / 1000, get("radial_velocity"), 2457389.0, 0.0, 2457389.0, years * 365.25)
    theirs = np.stack([np.cos(end[1]) * np.cos(end[0]), np.cos(end[1]) * np.sin(end[0]), np.sin(end[1])], 1)
    ours = np.array([[float(c) for c in propagate(s, Decimal(str(years)))] for s in stars])
    assert len(stars) == 695
    assert np.linalg.norm(ours - theirs, axis=1).max() / mas < 0.001  # one microarcsecond


def test_propagation_of_a_fast_nearby_star():
    """Barnard-like values, chosen to exercise perspective acceleration over a century."""
    star = make_star(
        "1", {k: Decimal(v) for k, v in {"ra": "269.448", "dec": "4.739", "parallax": "546.98", "pmra": "-801.55", "pmdec": "10362.39", "radial_velocity": "-110.5"}.items()}
    )
    u = [float(x) for x in propagate(star, Decimal(100))]
    mas = RAD / 3600000
    end = erfa.starpm(269.448 * RAD, 4.739 * RAD, -801.55 * mas / math.cos(4.739 * RAD), 10362.39 * mas, 0.54698, -110.5, 2457389.0, 0, 2457389.0, 36525.0)
    v = [math.cos(end[1]) * math.cos(end[0]), math.cos(end[1]) * math.sin(end[0]), math.sin(end[1])]
    assert math.dist(u, v) / mas < 100  # light-time terms that this model leaves out; total motion is over 1,000,000 mas
    still = make_star("1", {**star.values, "radial_velocity": None})
    assert math.dist(u, [float(x) for x in propagate(still, Decimal(100))]) / mas > 1000


def test_propagation_reverses_and_stays_on_the_sphere():
    star = make_star("1", {"ra": Decimal(10), "dec": Decimal(0), "pmra": Decimal(1000), "pmdec": Decimal(0)})
    x, y, z = propagate(star, Decimal(3600))  # tan(angle) = 1 degree in radians
    assert math.degrees(math.atan2(float(y), float(x))) == pytest.approx(10 + math.degrees(math.atan(RAD)), abs=1e-12)
    with localcontext(CONTEXT):
        assert abs(x * x + y * y + z * z - 1) < Decimal("1e-45")


def test_poles_are_handled():
    star = make_star("1", {"ra": Decimal(0), "dec": Decimal(90), "pmra": Decimal(0), "pmdec": Decimal(-1000)})
    assert float(propagate(star, Decimal(1))[2]) == pytest.approx(1, abs=1e-10)


def test_epochs():
    assert parse_epoch("J2016.0") == Decimal(2016)
    assert julian_year_from_utc(datetime(2000, 1, 1, 12, tzinfo=UTC)) == "2000"
    assert julian_year_from_utc(datetime(2016, 1, 1, 12, tzinfo=UTC)) == "2016"
    for bad in ("B1950", "1799.9", "2200.1", "2016-01-01", "now", "2016.123456789", "", "JJ2016"):
        with pytest.raises(ValidationError):
            parse_epoch(bad)
    with pytest.raises(ValidationError):
        julian_year_from_utc(datetime(2016, 1, 1))


def test_units_and_conventions_give_the_same_catalogue():
    a = ingest_csv(b"source_id,ra,dec,pmra,pmdec,parallax\n1,15,60,100,50,2.5\n", **INFO)
    b = ingest_csv(b"source_id,ra,dec,pmra,pmdec,parallax\n1,1,60,0.1,0.05,2500\n", units={"ra": "hourangle", "pmra": "arcsec/yr", "pmdec": "arcsec/yr", "parallax": "uas"}, **INFO)
    assert a.sha256 == b.sha256
    c = ingest_csv(b"source_id,ra,dec,pmra,pmdec,parallax\n1,15,60,200,50,2.5\n", pm_convention="mu_alpha", **INFO)
    assert c.stars[0]["pmra"] == 100  # cos(60 deg) is one half


def test_ingest_keeps_every_digit():
    c = ingest_csv(b"source_id,ra,dec\n1,41.553376110637814,-0.000000000000000001\n", **INFO)
    assert (str(c.stars[0]["ra"]), c.stars[0]["dec"]) == ("41.553376110637814", Decimal("-1e-18"))


@pytest.mark.parametrize(
    "row",
    [
        "1,360,0,0,0",
        "1,-1,0,0,0",
        "1,0,90.0001,0,0",
        "x,0,0,0,0",
        "1.5,0,0,0,0",
        "1,,0,0,0",
        "1,0,0,1,",
        "1,abc,0,0,0",
        "1,0,0,99999,0",
        "1,0,0,0",
        "1,0,0,0,0,0",
        "9223372036854775808,0,0,0,0",
        "1,0,0,0,0\n1,1,1,1,1",
        "",
        '1,"0,0,0,0',
    ],
)
def test_malformed_records_reject_the_file(row):
    with pytest.raises(CatalogueError):
        ingest_csv(b"source_id,ra,dec,pmra,pmdec\n" + row.encode(), **INFO)


@pytest.mark.parametrize("data", [b"", b"ra,dec\n1,2\n", b"source_id,ra,ra\n1,2,3\n", b"\xff\xfe", b"source_id,ra,dec,ref_epoch\n1,1,1,2015.5\n"])
def test_malformed_files(data):
    with pytest.raises(CatalogueError):
        ingest_csv(data, **INFO)


def test_metadata_rules():
    good = b"source_id,ra,dec\n1,1,1\n"
    for change in ({"id": "../up"}, {"id": "UPPER"}, {"release": ""}, {"units": {"ra": "rad"}}, {"units": {"nope": "deg"}}, {"pm_convention": "?"}):
        with pytest.raises(CatalogueError):
            ingest_csv(good, **{**INFO, **change})
    star = ingest_csv(good, **INFO).stars
    with pytest.raises(CatalogueError, match="ICRS"):
        Catalogue("t", "t", "t", "real", "2000", star, frame="FK5")
    with pytest.raises(CatalogueError, match="TCB"):
        Catalogue("t", "t", "t", "real", "2000", star, time_scale="UTC")


def test_altered_stored_catalogue_is_refused(tmp_path, dr3):
    save(dr3, tmp_path / "c")
    assert load(tmp_path / "c").sha256 == dr3.sha256
    f = tmp_path / "c" / "records.csv"
    f.write_bytes(f.read_bytes().replace(b"41.553376110637814", b"41.553376110637815"))
    with pytest.raises(CatalogueError, match="altered"):
        load(tmp_path / "c")


def test_bundled_catalogues_have_provenance():
    for path in sorted((bundled_data() / "catalogues").iterdir()):
        c = load(path)
        assert c.kind == ("synthetic" if c.id.startswith("synthetic") else "real")
        for k in ("origin", "accessed", "licence", "selection", "preprocessing"):
            assert c.provenance[k], (c.id, k)
        if c.kind == "synthetic":
            assert "SYNTHETIC" in c.name
            assert "do not exist" in c.provenance["warning"]
        else:
            assert len(c.stars) == 1000
            assert all(s[f] is not None for s in c.stars for f in CORRELATIONS)


def test_mapping_ignores_row_order_and_number_format(dr3):
    config = MappingConfig.for_catalogue(dr3, "2026.5")
    stars = list(dr3.stars)
    random.Random(1).shuffle(stars)
    assert build_map(replace(dr3, stars=tuple(stars)), config).fingerprint == build_map(dr3, config).fingerprint
    assert MappingConfig.for_catalogue(dr3, "J2026.50").to_dict() == config.to_dict()


def test_mapping_reacts_to_every_setting(dr3):
    base = MappingConfig.for_catalogue(dr3, "2026.5")
    s = base.selection
    variants = [replace(base, epoch="2026.50000001"), replace(base, ordering="source_id"), replace(base, quantum_exponent=9), replace(base, propagation="none")]
    variants += [replace(base, selection=replace(s, **c)) for c in ({"count": 63}, {"rank_by": "source_id"}, {"rank_by": "public_shuffle"}, {"rank_by": "public_shuffle", "shuffle_label": "x"},
                 {"mag_max": "20"}, {"mag_min": "1"}, {"parallax_snr_min": "0.1"}, {"ruwe_max": "1.4"}, {"cone": ("266", "-29", "60")})]  # fmt: skip
    prints = [build_map(dr3, v).fingerprint for v in [base, *variants]]
    assert len(set(prints)) == len(prints)


def test_filters(dr3):
    c = MappingConfig.for_catalogue(dr3, "2016", selection=Selection(count=1, mag_min="15", mag_max="16", ruwe_max="1.2", parallax_snr_min="5", cone=("266.4", "-28.9", "90")))
    got = eligible_stars(dr3, c)
    assert got
    for s in got:
        assert 15 <= s["mag"] <= 16
        assert s["ruwe"] <= Decimal("1.2")
        assert s["parallax"] >= 5 * s["parallax_error"]
        a, d, a0, d0 = (float(x) * RAD for x in (s["ra"], s["dec"], 266.4, -28.9))
        assert math.sin(d) * math.sin(d0) + math.cos(d) * math.cos(d0) * math.cos(a - a0) >= -1e-12
    with pytest.raises(ValidationError, match="only"):
        build_map(dr3, replace(c, selection=replace(c.selection, count=1000)))


def test_order_follows_declination_at_the_epoch(dr3):
    decs = [p["dec"] for p in build_map(dr3, MappingConfig.for_catalogue(dr3, "2100")).display_positions()]
    assert decs == sorted(decs)


def test_wrong_catalogue_is_refused(dr3):
    other = replace(dr3, release="Gaia DR4")
    with pytest.raises(CatalogueMismatch):
        build_map(other, MappingConfig.for_catalogue(dr3, "2026.5"))


def test_config_parsing_is_strict(dr3):
    d = MappingConfig.for_catalogue(dr3, "2026.5", selection=Selection(cone=("1", "2", "3"))).to_dict()
    assert MappingConfig.from_dict(json.loads(json.dumps(d))).to_dict() == d
    for change in (
        {"extra": 1},
        {"epoch": "2026.50"},
        {"epoch": 2026},
        {"quantum_exponent": True},
        {"quantum_exponent": "10"},
        {"version": "2"},
        {"selection": None},
        {"frame": "FK5"},
        {"catalogue": {}},
    ):
        with pytest.raises(ValidationError):
            MappingConfig.from_dict({**d, **change})
    for bad in ({"count": 0}, {"count": True}, {"count": 10**9}, {"rank_by": "x"}, {"mag_max": 5}, {"cone": ("1", "2")}, {"cone": ("1", "2", "0")}, {"shuffle_label": "x"}):
        with pytest.raises(ValidationError):
            Selection(**bad)


def test_archive_comparison_tool(dr3):
    """Offline test of tools/fetch_gaia.py with a table in the archive's CSV layout."""
    path = Path(__file__).parents[1] / "tools" / "fetch_gaia.py"
    spec = importlib.util.spec_from_file_location("fetch_gaia", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    names = [n for n in tool.COLUMNS if n != "ref_epoch"]
    lines = [",".join(names)] + [
        ",".join([str(s.source_id)] + ["" if s["mag" if n == "phot_g_mean_mag" else n] is None else str(s["mag" if n == "phot_g_mean_mag" else n]) for n in names[1:]])
        for s in dr3.stars
    ]
    assert tool.compare(dr3, "\n".join(lines).encode()) == []
    assert "not returned" in tool.compare(dr3, "\n".join(lines[:-1]).encode())[0]
    assert "ra is" in tool.compare(dr3, "\n".join(lines).replace("41.553376110637814", "41.553376110637914").encode())[0]
