"""Convert WFP price units to a price per kilogram (or per litre for vegetable oil).

WFP unit strings look like ``"KG"``, ``"50 KG"``, ``"500 G"``, ``"L"``, ``"750 ML"``,
``"Pound"`` or ``"Bunch"``. We parse an optional leading quantity and a base unit, then
return how many kg (or litres) one unit is. Units that cannot be converted (bunch, loaf,
piece, ...) return ``None`` and the caller drops and logs them.

For vegetable oil, prices quoted by weight are converted to litres with a density of
0.92 kg/L (typical of edible vegetable oils), so every oil series is per litre.
"""

from __future__ import annotations

import re

# Base units: (dimension, size in kg or litres)
_BASE_UNITS: dict[str, tuple[str, float]] = {
    "kg": ("mass", 1.0),
    "kgs": ("mass", 1.0),
    "kilogram": ("mass", 1.0),
    "g": ("mass", 0.001),
    "gr": ("mass", 0.001),
    "gram": ("mass", 0.001),
    "mt": ("mass", 1000.0),
    "tonne": ("mass", 1000.0),
    "ton": ("mass", 1000.0),
    "pound": ("mass", 0.45359237),
    "lb": ("mass", 0.45359237),
    "lbs": ("mass", 0.45359237),
    "libra": ("mass", 0.46),  # Central American libra (~460 g)
    "l": ("volume", 1.0),
    "litre": ("volume", 1.0),
    "liter": ("volume", 1.0),
    "ml": ("volume", 0.001),
    "cl": ("volume", 0.01),
    "gallon": ("volume", 3.78541),
}

VEG_OIL_DENSITY_KG_PER_L = 0.92

_UNIT_RE = re.compile(r"^\s*(?P<qty>\d+(?:[.,]\d+)?)?\s*(?P<unit>[a-z]+)\.?\s*$")


def parse_unit(unit: str) -> tuple[str, float] | None:
    """Return ``(dimension, quantity in kg or L)`` for a WFP unit string, or None."""
    if not isinstance(unit, str):
        return None
    m = _UNIT_RE.match(unit.strip().lower())
    if not m:
        return None
    base = _BASE_UNITS.get(m.group("unit"))
    if base is None:
        return None
    qty = float(m.group("qty").replace(",", ".")) if m.group("qty") else 1.0
    if qty <= 0:
        return None
    dimension, size = base
    return dimension, qty * size


def price_per_standard_unit(price: float, unit: str, commodity: str) -> float | None:
    """Convert a price for ``unit`` to a price per kg (per litre for vegetable oil).

    Returns None when the unit cannot be converted for this commodity.
    """
    parsed = parse_unit(unit)
    if parsed is None:
        return None
    dimension, qty = parsed
    if commodity == "vegetable_oil":
        litres = qty if dimension == "volume" else qty / VEG_OIL_DENSITY_KG_PER_L
        return price / litres
    if dimension != "mass":
        return None  # grains sold by volume cannot be converted reliably
    return price / qty


def standard_unit(commodity: str) -> str:
    """The unit every harmonised price for this commodity is expressed in."""
    return "L" if commodity == "vegetable_oil" else "KG"
