"""Epoch propagation with the standard model of stellar motion (uniform space velocity).

Gaia DR3 documentation, section 4.1.7, eqs 4.9 to 4.12:
    u(t) = [r0 (1 + mu_r0 t) + mu0 t] f
    f    = [1 + 2 mu_r0 t + (mu0^2 + mu_r0^2) t^2]^(-1/2)
    mu0  = p0 mu_alpha* + q0 mu_delta,   mu_r0 = v_r parallax / A_V
The result is the barycentric direction. Annual parallax, light-time, aberration,
light deflection, binary motion and acceleration are not modelled.
"""

from __future__ import annotations

from decimal import Decimal, localcontext

from ..errors import CatalogueError
from .catalogue import Star
from .decimal_math import CONTEXT, PI, Vector, sincos_deg

A_V = Decimal("4.740470464")  # km yr / s, the astronomical unit expressed for mas and mas/yr


def direction(star: Star) -> Vector:
    ra, dec = star["ra"], star["dec"]
    assert ra is not None and dec is not None
    (sa, ca), (sd, cd) = sincos_deg(ra), sincos_deg(dec)
    with localcontext(CONTEXT):
        return cd * ca, cd * sa, sd


def uses_radial_velocity(star: Star) -> bool:
    """Perspective acceleration needs a radial velocity and a physically meaningful parallax."""
    parallax = star["parallax"]
    return star["radial_velocity"] is not None and parallax is not None and parallax > 0


def propagate(star: Star, years: Decimal) -> Vector:
    """Unit vector towards the star `years` Julian years after the catalogue's reference epoch."""
    pmra, pmdec = star["pmra"], star["pmdec"]
    if pmra is None or pmdec is None:
        raise CatalogueError(f"source {star.source_id} has no proper motion")
    ra, dec = star["ra"], star["dec"]
    assert ra is not None and dec is not None
    (sa, ca), (sd, cd) = sincos_deg(ra), sincos_deg(dec)
    with localcontext(CONTEXT):
        rad = PI / 648000000  # one mas in radians
        r = (cd * ca, cd * sa, sd)
        p = (-sa, ca, Decimal(0))
        q = (-sd * ca, -sd * sa, cd)
        radial = Decimal(0)
        if uses_radial_velocity(star):
            radial = star["radial_velocity"] * star["parallax"] / A_V * rad  # type: ignore[operator]
        mu = tuple((p[i] * pmra + q[i] * pmdec) * rad for i in range(3))
        mu2 = sum((m * m for m in mu), Decimal(0))
        f = 1 / (1 + 2 * radial * years + (mu2 + radial * radial) * years * years).sqrt()
        x, y, z = ((r[i] * (1 + radial * years) + mu[i] * years) * f for i in range(3))
        return x, y, z
