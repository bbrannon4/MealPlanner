# File: core/ingredients.py
import re
from typing import Dict, List, Optional, Tuple

from rapidfuzz import fuzz, process

# Descriptors that don't identify the ingredient itself
_STRIP_WORDS = {
    # size/quantity qualifiers
    "large", "small", "medium", "extra", "big",
    # freshness/state
    "fresh", "dried", "frozen", "canned", "raw", "cooked", "whole",
    "organic", "unsalted", "salted", "low-sodium", "reduced-fat",
    # preparation
    "finely", "roughly", "coarsely", "thinly", "thickly", "lightly", "well",
    "chopped", "diced", "minced", "sliced", "grated", "shredded", "crushed",
    "peeled", "pitted", "trimmed", "halved", "quartered", "cubed", "zested",
    "packed", "heaping", "level", "ground", "sifted", "softened", "melted",
    # color (sometimes meaningful, but usually not for matching)
    # omitted intentionally — "black pepper" vs "white pepper" are different
}


def normalize_name(name: str) -> str:
    """Lowercase, strip prep descriptors, collapse whitespace."""
    name = name.lower().strip()
    name = re.sub(r"\(.*?\)", "", name)  # drop parenthetical notes
    words = [w for w in re.split(r"\s+", name) if w not in _STRIP_WORDS]
    return " ".join(words).strip()


# Words that turn a base ingredient into a different one: "coconut milk" is not
# "milk", "brown sugar" is not "sugar".
_IDENTITY_WORDS = {
    "coconut", "almond", "oat", "soy", "rice", "cashew", "goat", "buttermilk",
    "brown", "powdered", "confectioners", "condensed", "evaporated", "smoked",
    "sweet", "sour", "baking", "cream", "corn", "cornstarch", "self-rising",
    "bread", "cake", "pastry", "wine", "vinegar", "sesame", "olive", "vegetable",
    "canola", "peanut", "chicken", "beef", "pork", "turkey", "fish", "oyster",
    "rich", "dark", "light", "spiced", "golden", "white", "black", "red", "green",
}

# Packaging, not the ingredient: "Earl Grey tea bags" is Earl Grey tea.
_PACKAGING_WORDS = {"bag", "can", "jar", "bottle", "packet", "package", "box", "tin", "carton"}

# How alike two words must be to count as the same word (typos, plurals):
# "basking"/"baking" passes, "lime"/"lemon" and "soda"/"powder" don't.
_WORD_SIMILARITY = 80.0


def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("oes", "shes", "ches")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _word_list(norm_name: str) -> List[str]:
    words = [_singular(w) for w in re.findall(r"[a-z][a-z'-]*", norm_name)]
    return [w for w in words if w not in _PACKAGING_WORDS] or words


def _same_word(a: str, b: str) -> bool:
    return a == b or fuzz.ratio(a, b) >= _WORD_SIMILARITY


def same_ingredient(a: str, b: str) -> bool:
    """Could two normalized names be the same ingredient?

    Word by word, not letter by letter:
      - every word of the shorter name must appear (allowing typos and
        plurals) in the longer one, so "baking powder" never matches
        "baking soda", and "black pepper" never matches "white pepper";
      - the last word, the kind of thing it is, must agree, so "garlic
        powder" never matches "garlic";
      - extra words in the longer name can't be ones that make it a
        different product ("coconut milk" vs "milk").
    """
    wa, wb = _word_list(a), _word_list(b)
    if not wa or not wb:
        return False
    short, long_ = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    if not _same_word(short[-1], long_[-1]):
        return False
    unused = list(long_)
    for w in short:
        hit = next((u for u in unused if _same_word(w, u)), None)
        if hit is None:
            return False
        unused.remove(hit)
    return not any(u in _IDENTITY_WORDS for u in unused)


def find_match(
    name: str,
    existing_names: List[str],
    high: float = 92.0,
    medium: float = 72.0,
) -> Tuple[Optional[str], float, str]:
    """
    Compare `name` against `existing_names` using fuzzy token-sort matching
    on normalized forms.

    Returns (best_existing_name, score, confidence) where confidence is one of:
      "high"   — auto-merge (score >= high)
      "medium" — ask the user (medium <= score < high)
      "none"   — treat as new ingredient
    """
    if not existing_names or not name.strip():
        return None, 0.0, "none"

    norm_input = normalize_name(name)
    norm_map: Dict[str, str] = {normalize_name(e): e for e in existing_names}

    # Best-scoring candidate that could really be the same ingredient: a high
    # letter score alone isn't enough ("baking powder" vs "baking soda").
    candidates = process.extract(
        norm_input, list(norm_map.keys()), scorer=fuzz.token_sort_ratio, limit=None
    )
    best = next(
        ((m, sc) for m, sc, _ in candidates if sc >= medium and same_ingredient(norm_input, m)),
        None,
    )
    if best is None:
        return None, 0.0, "none"
    matched_norm, score = best
    matched_original = norm_map[matched_norm]

    # Don't match a name to itself (happens when re-importing a recipe)
    if matched_original.lower() == name.strip().lower():
        return None, score, "none"

    if score >= high:
        return matched_original, score, "high"
    return matched_original, score, "medium"


def resolve_lines(
    lines: List[dict],
    existing_names: List[str],
    high: float = 92.0,
    medium: float = 72.0,
) -> Tuple[List[dict], List[dict]]:
    """
    Walk import lines and fuzzy-match ingredient names against existing ones.

    Returns:
      resolved   — lines with high-confidence names already replaced;
                   each auto-merged line has an "_auto_merged_from" key
      pending    — list of medium-confidence hits for the user to review:
                   [{line_idx, original, suggested, score}, ...]
    """
    resolved: List[dict] = []
    pending: List[dict] = []

    for i, line in enumerate(lines):
        name = (line.get("ingredient") or "").strip()
        new_line = dict(line)

        if name:
            matched, score, confidence = find_match(name, existing_names, high, medium)
            if confidence == "high":
                new_line["ingredient"] = matched
                new_line["_auto_merged_from"] = name
            elif confidence == "medium":
                pending.append({
                    "line_idx": i,
                    "original": name,
                    "suggested": matched,
                    "score": round(score),
                })

        resolved.append(new_line)

    return resolved, pending
