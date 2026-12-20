# File: core/steps.py
"""Split recipe instructions into steps, and format ingredient amounts, for the viewer."""
import re
from typing import Dict, List, Optional

_STEP_RE = re.compile(r"^\s*(\d+)\s*[.)]\s+(.*)$")
_HEADING_MAX_LEN = 80


def parse_instructions(notes: Optional[str]) -> List[Dict]:
    """Return blocks of {"kind": "heading"|"step"|"text", "number", "text"}.

    Numbered lines ("1. ...") are steps. A short line ending in ":" is a section
    heading. Anything else is a plain text paragraph; when the recipe has no
    numbered steps at all, each paragraph becomes a step.
    """
    blocks: List[Dict] = []
    para: List[str] = []

    def flush_para():
        if para:
            blocks.append({"kind": "text", "number": None, "text": " ".join(para)})
            para.clear()

    for raw in (notes or "").splitlines():
        line = raw.strip()
        if not line:
            flush_para()
            continue
        m = _STEP_RE.match(line)
        if m:
            flush_para()
            blocks.append({"kind": "step", "number": int(m.group(1)), "text": m.group(2).strip()})
        elif line.endswith(":") and len(line) <= _HEADING_MAX_LEN:
            flush_para()
            blocks.append({"kind": "heading", "number": None, "text": line[:-1].strip()})
        elif blocks and blocks[-1]["kind"] == "step" and not para:
            # Wrapped continuation of a numbered step
            blocks[-1]["text"] += " " + line
        else:
            para.append(line)
    flush_para()

    if not any(b["kind"] == "step" for b in blocks):
        n = 0
        for b in blocks:
            if b["kind"] == "text":
                n += 1
                b["kind"], b["number"] = "step", n
    return blocks


_FRACTIONS = {
    0.125: "⅛", 0.25: "¼", 0.333: "⅓", 0.375: "⅜", 0.5: "½",
    0.625: "⅝", 0.667: "⅔", 0.75: "¾", 0.875: "⅞",
}


def format_quantity(qty) -> str:
    """1.5 -> '1½', 0.25 -> '¼', 0 -> ''."""
    try:
        q = float(qty or 0.0)
    except (TypeError, ValueError):
        return ""
    if q <= 0:
        return ""
    whole = int(q)
    frac = q - whole
    if frac < 0.01:
        return str(whole)
    for value, glyph in _FRACTIONS.items():
        if abs(frac - value) < 0.01:
            return f"{whole}{glyph}" if whole else glyph
    return f"{round(q, 2):g}"


def format_amount(qty, unit: Optional[str]) -> str:
    """Quantity plus unit, leaving out 'count' ('3' rather than '3 count')."""
    q = format_quantity(qty)
    u = (unit or "").strip().replace("_", " ")
    if u.lower() in ("", "count"):
        return q
    return f"{q} {u}".strip()
