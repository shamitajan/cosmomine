"""Experiment 2: what changes the map, what does not, and can mistakes be told apart?"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from typing import Any

from ..astro.catalogue import Catalogue, Star, make_star
from ..astro.mapping import CelestialMap, MappingConfig, Selection, build_map
from ..astro.propagation import uses_radial_velocity
from ..service import Cosmomine


def _with(catalogue: Catalogue, stars: list[Star], **changes: Any) -> Catalogue:
    return replace(catalogue, stars=tuple(stars), **changes)


def _edit(catalogue: Catalogue, source_id: int, name: str, change: Callable[[Decimal], Decimal]) -> Catalogue:
    out = []
    for s in catalogue.stars:
        if s.source_id == source_id:
            s = make_star(str(s.source_id), {**s.values, name: change(s[name])})  # type: ignore[arg-type]
        out.append(s)
    return _with(catalogue, out)


def _largest_shift_mas(a: CelestialMap, b: CelestialMap) -> float | None:
    """Largest angle between the two positions of any star present in both maps."""
    cells = {s.source_id: s.cell for s in b.stars}
    steps = [math.dist(s.cell, cells[s.source_id]) for s in a.stars if s.source_id in cells]
    return max(steps) * 10.0**-a.config.quantum_exponent * 206264806.247 if steps else None


def _float_cells(star: Star, years: float, k: int) -> tuple[int, ...]:
    """The same model in ordinary 64-bit floats: what a careless implementation would do."""
    ra, dec = math.radians(float(star["ra"])), math.radians(float(star["dec"]))  # type: ignore[arg-type]
    rad = math.pi / 648000000
    radial = float(star["radial_velocity"]) * float(star["parallax"]) / 4.740470464 * rad if uses_radial_velocity(star) else 0.0  # type: ignore[arg-type]
    r = (math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec))
    p = (-math.sin(ra), math.cos(ra), 0.0)
    q = (-math.sin(dec) * math.cos(ra), -math.sin(dec) * math.sin(ra), math.cos(dec))
    mu = [(p[i] * float(star["pmra"]) + q[i] * float(star["pmdec"])) * rad for i in range(3)]  # type: ignore[arg-type]
    f = 1 / math.sqrt(1 + 2 * radial * years + (sum(m * m for m in mu) + radial**2) * years**2)
    return tuple(round((r[i] * (1 + radial * years) + mu[i] * years) * f * 10**k) for i in range(3))


def run(app: Cosmomine, cfg: dict[str, Any]) -> dict[str, Any]:
    cat = app.catalogue(cfg["catalogue"])
    base_config = MappingConfig.for_catalogue(cat, cfg["epoch"], selection=Selection(count=cfg["count"]), quantum_exponent=cfg["quantum_exponent"])
    base = build_map(cat, base_config)
    selected = {s.source_id for s in base.stars}
    star = base.stars[len(base.stars) // 2].source_id
    other_star = next(s.source_id for s in cat.stars if s.source_id not in selected)
    rng = random.Random(cfg["seed"])
    rows: list[dict[str, Any]] = []

    def case(group: str, name: str, catalogue: Catalogue, config: MappingConfig | None, expect: tuple[bool, bool | None, bool]) -> None:
        """expect = (catalogue digest changes, geometry changes, fingerprint changes); None = either is legitimate."""
        c = config or replace(base_config, catalogue_id=catalogue.id, catalogue_release=catalogue.release, catalogue_sha256=catalogue.sha256)
        m = build_map(catalogue, c)
        got = (catalogue.sha256 != cat.sha256, m.geometry_sha256 != base.geometry_sha256, m.fingerprint != base.fingerprint)
        cells = {s.source_id: s.cell for s in m.stars}
        rows.append({
            "group": group, "change": name, "catalogue_digest_changed": got[0], "geometry_changed": got[1], "fingerprint_changed": got[2],
            "stars_kept": len(selected & set(cells)), "stars_in_new_cell": sum(cells.get(s.source_id, s.cell) != s.cell for s in base.stars),
            "order_changed": [s.source_id for s in m.stars if s.source_id in selected] != [s.source_id for s in base.stars if s.source_id in cells],
            "largest_shift_mas": _largest_shift_mas(base, m),
            "fingerprint_bits_changed": (int(m.fingerprint, 16) ^ int(base.fingerprint, 16)).bit_count(),
            "as_expected": all(e is None or e == g for e, g in zip(expect, got)),
        })  # fmt: skip

    shuffled = list(cat.stars)
    rng.shuffle(shuffled)
    case("no real change", "rows in random order", _with(cat, shuffled), None, (False, False, False))
    padded = [make_star(str(s.source_id), {k: None if v is None else Decimal(str(v) + ("0" if "." in str(v) else ".0")) for k, v in s.values.items()}) for s in cat.stars]
    case("no real change", "a trailing zero added to every value", _with(cat, padded), None, (False, False, False))
    case("no real change", "epoch written as J" + cfg["epoch"] + "0", cat, replace(base_config, epoch="J" + cfg["epoch"] + "0"), (False, False, False))

    for step in cfg["sensitivity"]["epoch_steps"]:
        epoch = str(Decimal(cfg["epoch"]) + Decimal(step))
        case("epoch", f"+{step} yr", cat, replace(base_config, epoch=epoch), (False, None, True))
    for label, delta in (("0.001 mas", "0.001"), ("0.1 mas", "0.1"), ("1 mas", "1"), ("1 arcsec", "1000")):
        shift = Decimal(delta) / 3600000
        case("position", f"declination of one selected star +{label}", _edit(cat, star, "dec", lambda v, d=shift: v + d), None,  # type: ignore[misc]
             (True, None if delta == "0.001" else True, True))  # fmt: skip
    case("position", "declination of one unselected star +1 arcsec", _edit(cat, other_star, "dec", lambda v: v + Decimal(1) / 3600), None, (True, False, True))
    case("proper motion", "pmdec of one selected star +1 mas/yr", _edit(cat, star, "pmdec", lambda v: v + 1), None, (True, True, True))
    case("selection", "one selected star removed", _with(cat, [s for s in cat.stars if s.source_id != star]), None, (True, True, True))
    case("selection", "one more star requested", cat, replace(base_config, selection=Selection(count=cfg["count"] + 1)), (False, True, True))
    case("catalogue version", "same rows, different release label", _with(cat, list(cat.stars), release=cat.release + " (relabelled)"), None, (True, False, True))
    case("catalogue version", "Gaia DR2 sample instead of DR3 (different stars)", app.catalogue(cfg["other_catalogue"]), None, (True, True, True))
    for places in cfg["sensitivity"]["precision_decimals"]:
        q = Decimal(1).scaleb(-places)
        cut = [make_star(str(s.source_id), {**s.values, "ra": s["ra"].quantize(q) % 360, "dec": s["dec"].quantize(q)}) for s in cat.stars]  # type: ignore[union-attr]
        case("precision", f"ra and dec rounded to {places} decimals of a degree", _with(cat, cut), None, (True, None, True))

    # Implementation mistakes: the inputs are right and the catalogue digest matches, but the geometry is wrong.
    chosen = [s for s in cat.stars if s["pmra"] is not None]
    years = float(Decimal(cfg["epoch"]) - Decimal(cat.reference_epoch))
    full = Selection(count=len(chosen), rank_by="source_id")
    floats = []
    for k in (8, 10, 12, 14):
        exact = {s.source_id: s.cell for s in build_map(cat, replace(base_config, selection=full, quantum_exponent=k)).stars}
        wrong = sum(_float_cells(s, years, k) != exact[s.source_id] for s in chosen)
        floats.append({"quantum_exponent": k, "stars": len(chosen), "stars_in_different_cell": wrong})
    double_cos = [make_star(str(s.source_id), {**s.values, "pmra": s["pmra"] * Decimal(repr(math.cos(math.radians(float(s["dec"])))))}) for s in chosen]  # type: ignore[operator, arg-type]
    wrong_map = build_map(wrong_cat := _with(cat, double_cos), replace(base_config, catalogue_sha256=wrong_cat.sha256))
    good = {s.source_id: s.cell for s in base.stars}
    changed = [r["fingerprint_bits_changed"] for r in rows if r["fingerprint_changed"]]
    return {
        "baseline": {"catalogue": cat.id, "epoch": base_config.epoch, "stars": cfg["count"], "quantum_exponent": base_config.quantum_exponent, "fingerprint": base.fingerprint},
        "cases": rows,
        "all_as_expected": all(r["as_expected"] for r in rows),
        "mean_fingerprint_bits_changed": sum(changed) / len(changed),
        "implementation_errors": {
            "float64_instead_of_decimal": floats,
            "cos_dec_applied_twice": {"stars": len(good), "stars_in_different_cell": sum(good.get(s.source_id) != s.cell for s in wrong_map.stars)},
            "how_told_apart": "If the catalogue digest and settings match but the fingerprint differs, the inputs are identical, so the fault is in an implementation.",
        },
    }  # fmt: skip
