# File: core/ingredients.py
import re
from typing import AbstractSet, Dict, FrozenSet, List, Optional, Tuple

from rapidfuzz import fuzz
from rapidfuzz.distance import Indel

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
# "milk", "brown sugar" is not "sugar". Plain describing words ("black pepper"
# vs "pepper", "yellow onion" vs "onion") aren't here: those get offered as a
# possible match for the user to confirm.
_IDENTITY_WORDS = {
    "coconut", "almond", "oat", "soy", "rice", "cashew", "goat", "buttermilk",
    "brown", "powdered", "confectioners", "condensed", "evaporated", "smoked",
    "sweet", "sour", "baking", "cream", "corn", "cornstarch", "self-rising",
    "bread", "cake", "pastry", "wine", "vinegar", "sesame", "olive", "vegetable",
    "canola", "peanut", "chicken", "beef", "pork", "turkey", "fish", "oyster",
    "rich", "spiced", "cayenne", "chili", "chile", "demerara", "turbinado",
    "muscovado",
}

# Packaging, not the ingredient: "Earl Grey tea bags" is Earl Grey tea.
_PACKAGING_WORDS = {"bag", "can", "jar", "bottle", "packet", "package", "box", "tin", "carton"}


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


def name_key(name: str) -> str:
    """Lookup key for the saved same-as / not-the-same lists: lowercase,
    singular, packaging words dropped ("Scallions" and "scallion" share a key).
    Prep words are kept, so "crushed tomatoes" and "tomatoes" stay apart."""
    return " ".join(_word_list((name or "").lower()))


def pair_key(a: str, b: str) -> FrozenSet[str]:
    return frozenset((name_key(a), name_key(b)))


def _same_word(a: str, b: str) -> bool:
    """Same word, or a likely typo of it: one letter missing or extra
    ("basking"/"baking", "tomatos"/"tomatoes") or two letters swapped
    ("galric"/"garlic"). A different letter in the same place is not a typo
    here, because it is too often a different word ("butter"/"bitter").
    """
    if a == b:
        return True
    if min(len(a), len(b)) < 4:
        return False
    if Indel.distance(a, b) <= 1:
        return True
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]
    return False


def _relation(a: str, b: str) -> Optional[str]:
    """How two normalized names relate, word by word:

      "same"  — the same words, allowing typos, plurals and word order
                ("baking sodas" / "baking soda", "dark aged rum" / "aged dark rum");
      "extra" — one is the other plus describing words ("black pepper" /
                "pepper"): could be the same, worth asking;
      None    — different ingredients.

    Different when a word of the shorter name is missing from the longer one
    ("baking powder" / "baking soda", "black pepper" / "white pepper"), when
    the last word, the kind of thing it is, differs ("garlic powder" /
    "garlic"), or when an extra word makes a different product ("coconut
    milk" / "milk").
    """
    wa, wb = _word_list(a), _word_list(b)
    if not wa or not wb:
        return None
    short, long_ = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    if not _same_word(short[-1], long_[-1]):
        return None
    unused = list(long_)
    for w in short:
        hit = next((u for u in unused if _same_word(w, u)), None)
        if hit is None:
            return None
        unused.remove(hit)
    if not unused:
        return "same"
    if any(u in _IDENTITY_WORDS for u in unused):
        return None
    return "extra"


def find_match(
    name: str,
    existing_names: List[str],
    high: float = 92.0,
    medium: float = 72.0,
    aliases: Optional[Dict[str, str]] = None,
    not_same: Optional[AbstractSet[FrozenSet[str]]] = None,
) -> Tuple[Optional[str], float, str]:
    """
    Compare `name` against `existing_names` on normalized forms: a
    word-by-word check decides whether two names could be the same
    ingredient, and fuzzy token-sort similarity decides how sure that is.

    Returns (best_existing_name, score, confidence) where confidence is one of:
      "high"   — auto-merge (score >= high): typos, plurals, word order
      "medium" — ask the user (medium <= score < high), including a name
                 plus describing words ("black pepper" for "pepper")
      "none"   — treat as new ingredient

    `aliases` ({name_key: target name}) and `not_same` (set of pair_key) are
    the user's saved answers. They win over the built-in rules: an alias is
    always a high-confidence match, and a not-same pair is never suggested.
    """
    if not name.strip():
        return None, 0.0, "none"

    target = (aliases or {}).get(name_key(name))
    if target and target.strip().lower() != name.strip().lower():
        return target, 100.0, "high"

    if not existing_names:
        return None, 0.0, "none"

    norm_input = normalize_name(name)
    norm_map: Dict[str, str] = {normalize_name(e): e for e in existing_names}

    # Don't match a name to itself (happens when re-importing a recipe)
    if any(e.strip().lower() == name.strip().lower() for e in existing_names):
        return None, 100.0, "none"

    # Letter similarity ranks the candidates, but only names that pass the
    # word-by-word check count: "baking powder" is never "baking soda".
    best: Optional[Tuple[float, float, str]] = None
    for cand_norm in norm_map:
        if not_same and pair_key(name, norm_map[cand_norm]) in not_same:
            continue
        rel = _relation(norm_input, cand_norm)
        if rel is None:
            continue
        score = fuzz.token_sort_ratio(norm_input, cand_norm)
        if rel == "same" and sorted(_word_list(norm_input)) == sorted(_word_list(cand_norm)):
            # Identical once plurals and packaging are set aside: "onions"
            score = max(score, high)
        elif rel == "extra":
            # "pepper" vs "black pepper": always ask, never merge silently
            score = min(max(score, medium), high - 0.1)
        elif score < medium:
            continue
        # On a tie, prefer the closer spelling
        key = (score, fuzz.ratio(norm_input, cand_norm), cand_norm)
        if best is None or key[:2] > best[:2]:
            best = key
    if best is None:
        return None, 0.0, "none"

    score, _, matched_norm = best
    matched_original = norm_map[matched_norm]
    if score >= high:
        return matched_original, score, "high"
    return matched_original, score, "medium"


def resolve_lines(
    lines: List[dict],
    existing_names: List[str],
    high: float = 92.0,
    medium: float = 72.0,
    aliases: Optional[Dict[str, str]] = None,
    not_same: Optional[AbstractSet[FrozenSet[str]]] = None,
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
            matched, score, confidence = find_match(name, existing_names, high, medium, aliases, not_same)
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
