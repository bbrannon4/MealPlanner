# File: core/units.py
from typing import Optional, Tuple
from pint import UnitRegistry

_ureg = UnitRegistry(autoconvert_offset_to_baseunit=True)
Q_ = _ureg.Quantity

# Three families: mass, volume, count. Only mass↔mass and volume↔volume convert.
_UNIT_FAMILY = {
    "g": "mass", "kg": "mass", "oz": "mass", "lb": "mass",
    "ml": "volume", "l": "volume", "tsp": "volume", "tbsp": "volume", "cup": "volume",
    "fl_oz": "volume", "pint": "volume", "qt": "volume", "gal": "volume",
    "count": "count",
}

# Our unit names → pint unit names (where they differ)
_PINT_NAME = {"fl_oz": "floz", "gal": "gallon"}

# Free-text spellings → canonical unit names
_ALIASES = {
    "ea": "count", "each": "count", "pcs": "count", "piece": "count", "pieces": "count",
    "teaspoon": "tsp", "teaspoons": "tsp", "t": "tsp",
    "tablespoon": "tbsp", "tablespoons": "tbsp", "tbs": "tbsp", "tbl": "tbsp",
    "cups": "cup", "c": "cup",
    "ounce": "oz", "ounces": "oz",
    "fl oz": "fl_oz", "floz": "fl_oz", "fl. oz": "fl_oz", "fluid ounce": "fl_oz", "fluid ounces": "fl_oz",
    "pound": "lb", "pounds": "lb", "lbs": "lb",
    "gram": "g", "grams": "g", "kilogram": "kg", "kilograms": "kg",
    "milliliter": "ml", "milliliters": "ml", "millilitre": "ml", "millilitres": "ml",
    "liter": "l", "liters": "l", "litre": "l", "litres": "l",
    "pints": "pint", "pt": "pint",
    "quart": "qt", "quarts": "qt",
    "gallon": "gal", "gallons": "gal",
}


def normalize_unit_str(u: str) -> str:
    u = (u or "").strip().lower()
    return _ALIASES.get(u, u)


def unit_family(u: str) -> Optional[str]:
    return _UNIT_FAMILY.get(normalize_unit_str(u))


def is_known_unit(u: str) -> bool:
    return unit_family(u) is not None


def try_convert(qty: float, from_unit: str, to_unit: str) -> Tuple[bool, float]:
    f, t = normalize_unit_str(from_unit), normalize_unit_str(to_unit)
    if f == t:
        return True, qty
    fam_f, fam_t = unit_family(f), unit_family(t)
    if fam_f is None or fam_f != fam_t or fam_f == "count":
        return False, qty
    try:
        v = Q_(qty, _PINT_NAME.get(f, f)).to(_PINT_NAME.get(t, t)).magnitude
        return True, float(v)
    except Exception:
        return False, qty
