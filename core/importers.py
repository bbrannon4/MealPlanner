# File: core/importers.py
from typing import List, Dict, Any
import re


# Optional URL scraping via recipe-scrapers
try:
    from recipe_scrapers import scrape_me
    _HAS_SCRAPER = True
except Exception:
    _HAS_SCRAPER = False

from .units import normalize_unit_str, is_known_unit

# Words that mean "a number of these" rather than a measurable unit
_COUNT_WORDS = {
    "clove", "cloves", "can", "cans", "package", "packages", "pkg", "pinch", "pinches",
    "dash", "dashes", "sprig", "sprigs", "bunch", "bunches", "slice", "slices",
}
# Count words that add nothing once the quantity is known
_SILENT_COUNT_WORDS = {"clove", "cloves"}

_UNICODE_FRACTIONS = {
    "½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4", "⅕": "1/5",
    "⅛": "1/8", "⅜": "3/8", "⅝": "5/8", "⅞": "7/8", "⅙": "1/6",
}

# number, fraction, or decimal (supports "1 1/2" or "3/4")
_NUM = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)"
_QTY_RE = re.compile(rf"^\s*(?P<qty>{_NUM})(?:\s*(?:-|–|to)\s*(?P<qty2>{_NUM}))?\s*")
# "(28-ounce)" or "(15 oz)" package size right after the quantity
_SIZE_RE = re.compile(r"^\(\s*(?P<n>\d+(?:\.\d+)?)\s*-?\s*(?P<u>[A-Za-z. ]+?)\s*\)\s*")
_HYPHEN_SIZE_RE = re.compile(r"^(?P<n>\d+(?:\.\d+)?)-(?P<u>[A-Za-z]+)\b\s*")


def _parse_qty(q: str) -> float:
    if not q:
        return 0.0
    q = q.strip()
    if ' ' in q and '/' in q:
        whole, frac = q.split(' ', 1)
        num, den = frac.split('/')
        return float(whole) + (float(num) / float(den))
    if '/' in q:
        num, den = q.split('/')
        return float(num) / float(den)
    return float(q)


def _take_unit(rest: str):
    """Return (unit, remaining_text, count_word) for a known unit at the start of rest."""
    words = rest.split()
    for n in (2, 1):  # try "fl oz" / "fluid ounces" before "oz"
        if len(words) >= n:
            cand = " ".join(words[:n]).rstrip(".").lower()
            if is_known_unit(cand):
                return normalize_unit_str(cand), " ".join(words[n:]), None
            if n == 1 and cand in _COUNT_WORDS:
                return "count", " ".join(words[1:]), cand
    return None, rest, None


def parse_ingredient_line(line: str) -> Dict[str, Any]:
    """Parse a single free-text ingredient line into name/qty/unit/form.
    Only real units (cup, g, tbsp…) are taken as units; any other word stays in the name.
    """
    line = (line or "").strip()
    for ch, frac in _UNICODE_FRACTIONS.items():
        line = line.replace(ch, f" {frac}")
    line = re.sub(r"\s+", " ", line).strip()
    if not line:
        return {"ingredient": "", "quantity": 0.0, "unit": "count", "form": ""}

    qty, rest, unit, extra_form = 0.0, line, None, []
    m = _QTY_RE.match(rest)
    if m:
        # for a range like "1-2 cups", buy for the upper end
        qty = _parse_qty(m.group("qty2") or m.group("qty"))
        if m.group("qty2"):
            extra_form.append(f"{m.group('qty')}–{m.group('qty2')}")
        rest = rest[m.end():]

        size = _SIZE_RE.match(rest) or _HYPHEN_SIZE_RE.match(rest)
        if size and is_known_unit(size.group("u").strip().rstrip(".")):
            qty = qty * float(size.group("n"))
            unit = normalize_unit_str(size.group("u").strip().rstrip("."))
            rest = rest[size.end():]
            # drop the container word: "1 (28-ounce) can tomatoes" → 28 oz tomatoes
            rest = re.sub(r"^(cans?|packages?|jars?|bottles?|boxes|box|bags?)\b\s*", "", rest, flags=re.I)

    if unit is None:
        unit, rest, count_word = _take_unit(rest)
        if count_word and count_word not in _SILENT_COUNT_WORDS:
            extra_form.append(count_word)
    unit = unit or "count"

    name = re.sub(r"^of\s+", "", rest.strip(), flags=re.I)
    form = ""
    if ',' in name:
        name, form = [x.strip() for x in name.split(',', 1)]
    tt = re.search(r",?\s+to taste$", name, flags=re.I)
    if tt:
        name = name[:tt.start()].strip()
        extra_form.append("to taste")
    form = "; ".join([f for f in extra_form + [form] if f])

    return {"ingredient": name, "quantity": qty, "unit": unit, "form": form}

def parse_ingredients_block(block: str) -> List[Dict[str, Any]]:
    """Parse a multi-line block of ingredients."""
    if block is None:
        return []
    lines = [l for l in block.splitlines() if (l or '').strip()]
    return [parse_ingredient_line(l) for l in lines]

def fetch_and_parse_recipe(url: str) -> Dict[str, Any]:
    """Fetch a recipe page and return structured data.
    Returns: {name, notes, lines[list of {ingredient, quantity, unit, form}]}
    """
    if not _HAS_SCRAPER:
        raise RuntimeError("recipe-scrapers not available; install it from requirements.txt")
    s = scrape_me(url)

    # Defensive reads because some scrapers return None
    name = s.title() or "Imported Recipe"
    raw_ingredients = s.ingredients() or []
    # guard against None entries from some sites
    safe_ingredients = [i for i in raw_ingredients if isinstance(i, str) and i.strip()]
    instructions = s.instructions() or ""

    lines = parse_ingredients_block("\n".join(safe_ingredients))
    return {"name": name, "notes": instructions, "lines": lines}
