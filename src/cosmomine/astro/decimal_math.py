"""Platform-independent trigonometry.

math.sin and math.cos call the C library, whose last digits differ between
Windows, Linux and macOS. A mapping that is hashed cannot tolerate that, so the
canonical path uses Python's decimal module, whose +, -, *, / and sqrt are
exactly specified. sin and cos are Taylor series on top of those operations.
"""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext

PRECISION = 50
CONTEXT = Context(prec=PRECISION, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999, capitals=1, clamp=0)
PI = Decimal("3.14159265358979323846264338327950288419716939937510582097494459230781640628620899")

Vector = tuple[Decimal, Decimal, Decimal]


def _series(x: Decimal, first: Decimal, n: int) -> Decimal:
    x2 = x * x
    term = total = first
    limit = Decimal(10) ** -(PRECISION + 5)
    while abs(term) > limit:
        term = -term * x2 / (n * (n + 1))
        total += term
        n += 2
    return total


def sincos_deg(angle: Decimal) -> tuple[Decimal, Decimal]:
    """(sin, cos) of an angle in degrees. Range reduction is exact, in degrees."""
    with localcontext(CONTEXT):
        a = angle % 360
        if a < 0:
            a += 360
        quadrant, rest = divmod(a, Decimal(90))
        swap = rest > 45
        if swap:
            rest = 90 - rest
        x = rest * PI / 180
        s, c = _series(x, x, 2), _series(x, Decimal(1), 1)
        if swap:
            s, c = c, s
        q = int(quadrant)
        return ((s, c), (c, -s), (-s, -c), (-c, s))[q]


def dot(a: Vector, b: Vector) -> Decimal:
    with localcontext(CONTEXT):
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
