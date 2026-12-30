"""The celestial mapping: a deterministic function of (catalogue, configuration).

See docs/MAPPING_SPEC.md for the normative definition. Nothing here is secret and
nothing here provides secrecy.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Any

from ..canonical import canonical_json, decimal_text, length_prefixed, parse_decimal
from ..errors import CatalogueMismatch, ValidationError
from .catalogue import Catalogue, Star
from .decimal_math import CONTEXT, dot, sincos_deg
from .epoch import epoch_text, parse_epoch
from .propagation import direction, propagate, uses_radial_velocity

VERSION = "cosmomine-map-1"
CONTEXT_LABEL = b"cosmomine/mapping-context/1"
RANKINGS = ("magnitude", "source_id", "public_shuffle")
ORDERINGS = ("declination", "source_id", "magnitude")
PROPAGATIONS = ("standard-model-1", "none")
MAX_STARS = 5000
MIN_EXPONENT, MAX_EXPONENT = 4, 14


@dataclass(frozen=True)
class Selection:
    """Filters are applied at the reference epoch, then stars are ranked and the first `count` kept."""

    count: int = 64
    rank_by: str = "magnitude"
    shuffle_label: str = ""
    mag_min: str | None = None
    mag_max: str | None = None
    parallax_snr_min: str | None = None
    ruwe_max: str | None = None
    cone: tuple[str, str, str] | None = None  # ra, dec, radius in deg

    def __post_init__(self) -> None:
        if type(self.count) is not int or not 1 <= self.count <= MAX_STARS:
            raise ValidationError(f"the number of stars must be from 1 to {MAX_STARS}")
        if self.rank_by not in RANKINGS:
            raise ValidationError(f"rank_by must be one of {', '.join(RANKINGS)}")
        if not isinstance(self.shuffle_label, str) or len(self.shuffle_label) > 100:
            raise ValidationError("the shuffle label must be at most 100 characters")
        if self.shuffle_label and self.rank_by != "public_shuffle":
            raise ValidationError("a shuffle label only applies when ranking by public_shuffle")
        for name in ("mag_min", "mag_max", "parallax_snr_min", "ruwe_max"):
            v = getattr(self, name)
            if v is not None:
                object.__setattr__(self, name, _number(v, name))
        if self.cone is not None:
            if not isinstance(self.cone, (tuple, list)) or len(self.cone) != 3:
                raise ValidationError("a cone needs ra, dec and radius")
            ra, dec, radius = (_number(v, "cone") for v in self.cone)
            if not (0 <= Decimal(ra) < 360 and -90 <= Decimal(dec) <= 90 and 0 < Decimal(radius) <= 180):
                raise ValidationError("the cone's ra, dec or radius is out of range")
            object.__setattr__(self, "cone", (ra, dec, radius))


def _number(value: Any, name: str) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{name} must be written as text, so that no digit is changed")
    return decimal_text(parse_decimal(value, name))


@dataclass(frozen=True)
class MappingConfig:
    catalogue_id: str
    catalogue_release: str
    catalogue_sha256: str
    epoch: str
    selection: Selection = Selection()
    ordering: str = "declination"
    quantum_exponent: int = 10  # grid step 10^-k in each unit-vector component; 1e-10 is about 0.02 mas
    propagation: str = "standard-model-1"

    def __post_init__(self) -> None:
        object.__setattr__(self, "epoch", epoch_text(parse_epoch(self.epoch)))
        for name in ("catalogue_id", "catalogue_release", "catalogue_sha256"):
            if not isinstance(getattr(self, name), str) or len(getattr(self, name)) > 100:
                raise ValidationError(f"{name} is not valid")
        if self.ordering not in ORDERINGS:
            raise ValidationError(f"ordering must be one of {', '.join(ORDERINGS)}")
        if self.propagation not in PROPAGATIONS:
            raise ValidationError(f"propagation must be one of {', '.join(PROPAGATIONS)}")
        if type(self.quantum_exponent) is not int or not MIN_EXPONENT <= self.quantum_exponent <= MAX_EXPONENT:
            raise ValidationError(f"quantum_exponent must be from {MIN_EXPONENT} to {MAX_EXPONENT}")

    @classmethod
    def for_catalogue(cls, catalogue: Catalogue, epoch: str, **options: Any) -> MappingConfig:
        return cls(catalogue.id, catalogue.release, catalogue.sha256, epoch, **options)

    def to_dict(self) -> dict[str, Any]:
        s = self.selection
        return {
            "version": VERSION,
            "catalogue": {
                "id": self.catalogue_id,
                "release": self.catalogue_release,
                "sha256": self.catalogue_sha256,
            },
            "epoch": self.epoch,
            "time_scale": "TCB",
            "frame": "ICRS",
            "propagation": self.propagation,
            "quantum_exponent": self.quantum_exponent,
            "ordering": self.ordering,
            "selection": {
                "count": s.count,
                "rank_by": s.rank_by,
                "shuffle_label": s.shuffle_label,
                "mag_min": s.mag_min,
                "mag_max": s.mag_max,
                "parallax_snr_min": s.parallax_snr_min,
                "ruwe_max": s.ruwe_max,
                "cone": list(s.cone) if s.cone else None,
            },
        }

    @classmethod
    def from_dict(cls, data: Any) -> MappingConfig:
        """Strict inverse of to_dict: unknown, missing or non-canonical content is refused."""
        try:
            cat, sel = data["catalogue"], data["selection"]
            cone = sel["cone"]
            selection = Selection(
                count=sel["count"], rank_by=sel["rank_by"], shuffle_label=sel["shuffle_label"],
                mag_min=sel["mag_min"], mag_max=sel["mag_max"], parallax_snr_min=sel["parallax_snr_min"],
                ruwe_max=sel["ruwe_max"], cone=tuple(cone) if cone is not None else None,
            )  # fmt: skip
            config = cls(
                cat["id"], cat["release"], cat["sha256"], data["epoch"], selection,
                data["ordering"], data["quantum_exponent"], data["propagation"],
            )  # fmt: skip
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValidationError("the mapping configuration is incomplete or malformed") from exc
        if canonical_json(config.to_dict()) != canonical_json(data):
            raise ValidationError("the mapping configuration is not in canonical form or has unknown settings")
        return config


@dataclass(frozen=True)
class MappedStar:
    source_id: int
    cell: tuple[int, int, int]  # unit vector components in steps of 10^-quantum_exponent
    used_radial_velocity: bool


@dataclass(frozen=True)
class CelestialMap:
    config: MappingConfig
    stars: tuple[MappedStar, ...]
    eligible: int

    def serialise(self) -> bytes:
        head = f"{VERSION}\nquantum=1e-{self.config.quantum_exponent}\nstars={len(self.stars)}\n"
        return (head + "".join("{},{},{},{}\n".format(s.source_id, *s.cell) for s in self.stars)).encode("ascii")

    @property
    def geometry_sha256(self) -> str:
        """Digest of the mapped positions only. Unchanged if an unselected star changes."""
        return hashlib.sha256(self.serialise()).hexdigest()

    @property
    def fingerprint(self) -> str:
        """Digest of configuration (including the catalogue digest) and geometry. Public."""
        return hashlib.sha256(length_prefixed(CONTEXT_LABEL, canonical_json(self.config.to_dict()), bytes.fromhex(self.geometry_sha256))).hexdigest()

    def display_positions(self) -> list[dict[str, Any]]:
        """Approximate ra/dec for drawing only. Never hashed."""
        out = []
        for s in self.stars:
            x, y, z = (c / 10**self.config.quantum_exponent for c in s.cell)
            out.append({"source_id": str(s.source_id), "ra": math.degrees(math.atan2(y, x)) % 360,
                        "dec": math.degrees(math.atan2(z, math.hypot(x, y)))})  # fmt: skip
        return out


def _rank_key(selection: Selection) -> Callable[[Star], tuple[Any, ...]]:
    if selection.rank_by == "magnitude":
        return lambda s: (s["mag"], s.source_id)
    if selection.rank_by == "source_id":
        return lambda s: (s.source_id,)
    label = selection.shuffle_label.encode("utf-8")
    return lambda s: (hashlib.sha256(length_prefixed(b"cosmomine/public-shuffle/1", label, str(s.source_id).encode())).digest(),)


def eligible_stars(catalogue: Catalogue, config: MappingConfig) -> list[Star]:
    """Every star that passes the filters. A star that lacks a value a filter needs is not eligible."""
    s = config.selection
    lo, hi = (None if v is None else Decimal(v) for v in (s.mag_min, s.mag_max))
    snr, ruwe = (None if v is None else Decimal(v) for v in (s.parallax_snr_min, s.ruwe_max))
    needs_mag = lo is not None or hi is not None or "magnitude" in (s.rank_by, config.ordering)
    centre = cos_radius = None
    if s.cone:
        centre = direction(Star(0, {"ra": Decimal(s.cone[0]), "dec": Decimal(s.cone[1])}))
        cos_radius = sincos_deg(Decimal(s.cone[2]))[1]
    out = []
    for star in catalogue.stars:
        if config.propagation != "none" and star["pmra"] is None:
            continue
        mag = star["mag"]
        if needs_mag and (mag is None or (lo is not None and mag < lo) or (hi is not None and mag > hi)):
            continue
        if snr is not None:
            plx, err = star["parallax"], star["parallax_error"]
            if plx is None or err is None or plx < snr * err:
                continue
        if ruwe is not None and ((r := star["ruwe"]) is None or r > ruwe):
            continue
        if centre is not None and cos_radius is not None and dot(direction(star), centre) < cos_radius:
            continue
        out.append(star)
    return out


def build_map(catalogue: Catalogue, config: MappingConfig) -> CelestialMap:
    """Select, propagate, quantise, order. Pure function; no clock, locale, or float is involved."""
    if (catalogue.id, catalogue.release, catalogue.sha256) != (
        config.catalogue_id, config.catalogue_release, config.catalogue_sha256,
    ):  # fmt: skip
        raise CatalogueMismatch(f"this catalogue is not the one named in the mapping configuration (needs {config.catalogue_id} with SHA-256 {config.catalogue_sha256[:16]}...)")
    pool = eligible_stars(catalogue, config)
    want = config.selection.count
    if len(pool) < want:
        raise ValidationError(f"only {len(pool)} stars pass the filters but {want} were requested")
    chosen = sorted(pool, key=_rank_key(config.selection))[:want]
    with localcontext(CONTEXT):
        years = Decimal(config.epoch) - Decimal(catalogue.reference_epoch)
        scale = Decimal(10) ** config.quantum_exponent
        mapped = []
        for star in chosen:
            moved = config.propagation != "none"
            u = propagate(star, years) if moved else direction(star)
            cell = tuple(int((c * scale).to_integral_value(rounding=ROUND_HALF_EVEN)) for c in u)
            mapped.append((star, MappedStar(star.source_id, cell, moved and uses_radial_velocity(star))))  # type: ignore[arg-type]
    if config.ordering == "declination":  # z is sin(dec), so this is declination at the mapping epoch
        mapped.sort(key=lambda m: (m[1].cell[2], m[1].source_id))
    elif config.ordering == "source_id":
        mapped.sort(key=lambda m: m[1].source_id)
    else:
        mapped.sort(key=lambda m: (m[0]["mag"], m[1].source_id))
    return CelestialMap(config, tuple(m for _, m in mapped), len(pool))
