# File: core/logic.py
from typing import List, Dict, Any, Optional
from collections import defaultdict
from datetime import datetime, timezone
from sqlalchemy import func, or_
from sqlmodel import select

from .schema import Ingredient, Recipe, RecipeIngredient, Category, IngredientAlias, IngredientNotSame
from .ingredients import name_key, pair_key
from .units import normalize_unit_str, try_convert

# --- CRUD helpers ---

def upsert_ingredient(session, name: str, default_aisle: str, is_staple: bool, preferred_unit: str) -> Ingredient:
    name_key = name.strip()
    ing = session.exec(select(Ingredient).where(Ingredient.name == name_key)).first()
    if not ing:
        ing = Ingredient(name=name_key)
    ing.default_aisle = default_aisle
    ing.is_staple = is_staple
    ing.preferred_unit = normalize_unit_str(preferred_unit)
    session.add(ing)
    session.commit()
    session.refresh(ing)
    # Pantry rows are legacy; safe to ignore
    return ing


def _get_or_create_category(session, name: Optional[str]) -> Optional[Category]:
    if not name:
        return None
    c = session.exec(select(Category).where(Category.name == name)).first()
    if not c:
        c = Category(name=name)
        session.add(c)
        session.commit()
        session.refresh(c)
    return c


def upsert_recipe_with_lines(session, name: str, url: str, notes: str, category_name: Optional[str], lines: List[Dict[str, Any]]) -> Recipe:
    r = session.exec(select(Recipe).where(Recipe.name == name.strip())).first()
    if not r:
        r = Recipe(name=name.strip())
    r.url = url or None
    r.notes = notes or None
    r.category = _get_or_create_category(session, category_name)
    session.add(r)
    session.commit()
    session.refresh(r)

    # Clear existing lines
    existing = session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == r.id)).all()
    for e in existing:
        session.delete(e)
    session.commit()

    # Insert new lines; auto-create ingredients if missing
    for line in apply_aliases(session, lines):
        ing_name = (line.get("ingredient") or "").strip()
        if not ing_name:
            continue
        ing = session.exec(select(Ingredient).where(Ingredient.name == ing_name)).first()
        if not ing:
            ing = Ingredient(name=ing_name)
            session.add(ing)
            session.commit()
            session.refresh(ing)
        qty = float(line.get("quantity") or 0.0)
        unit = normalize_unit_str(line.get("unit") or ing.preferred_unit or "count")
        form = (line.get("form") or None)
        session.add(RecipeIngredient(recipe_id=r.id, ingredient_id=ing.id, quantity=qty, unit=unit, form=form))
    session.commit()
    return r


def list_recipes(session, search: Optional[str] = None) -> List[Recipe]:
    stmt = select(Recipe)
    if search and search.strip():
        s = f"%{search.strip()}%"
        stmt = stmt.where(or_(Recipe.name.ilike(s), Recipe.notes.ilike(s)))
    return session.exec(stmt.order_by(func.lower(Recipe.name))).all()


def find_recipe_by_name(session, name: str, exclude_id: Optional[int] = None) -> Optional[Recipe]:
    """Case-insensitive lookup by name, optionally ignoring one recipe id."""
    stmt = select(Recipe).where(func.lower(Recipe.name) == (name or "").strip().lower())
    if exclude_id is not None:
        stmt = stmt.where(Recipe.id != exclude_id)
    return session.exec(stmt).first()


def export_all(session) -> Dict[str, Any]:
    """Everything needed to rebuild the recipe library, as plain JSON-able data."""
    ings = {i.id: i for i in session.exec(select(Ingredient)).all()}
    recipes = []
    for r in session.exec(select(Recipe).order_by(Recipe.name)).all():
        lines = session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == r.id)).all()
        recipes.append({
            "name": r.name,
            "url": r.url,
            "notes": r.notes,
            "category": r.category.name if r.category else None,
            "lines": [
                {"ingredient": ings[l.ingredient_id].name if l.ingredient_id in ings else None,
                 "quantity": l.quantity, "unit": l.unit, "form": l.form}
                for l in lines
            ],
        })
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "categories": sorted(c.name for c in session.exec(select(Category)).all()),
        "ingredients": [
            {"name": i.name, "default_aisle": i.default_aisle, "is_staple": i.is_staple,
             "preferred_unit": i.preferred_unit}
            for i in sorted(ings.values(), key=lambda i: i.name.lower())
        ],
        "recipes": recipes,
        "ingredient_aliases": [
            {"alias": a.alias, "ingredient": a.target} for a in list_aliases(session)
        ],
        "ingredients_not_same": [
            [p.name_a, p.name_b] for p in list_not_same(session)
        ],
    }


def list_ingredients(session) -> List[Ingredient]:
    return session.exec(select(Ingredient)).all()

# --- Ingredient maintenance helpers ---

def ingredient_usage_counts(session) -> Dict[int, int]:
    """Return {ingredient_id: count_of_recipe_lines_using_it}."""
    rows = session.exec(
        select(RecipeIngredient.ingredient_id, func.count(RecipeIngredient.id))
        .group_by(RecipeIngredient.ingredient_id)
    ).all()
    counts = {ing_id: int(cnt) for ing_id, cnt in rows if ing_id is not None}
    return counts


def update_ingredient_fields(session, changes: List[Dict[str, Any]]) -> None:
    """Apply aisle/staple/unit edits by ingredient id in a single commit."""
    for ch in changes:
        ing = session.get(Ingredient, int(ch["id"]))
        if not ing:
            continue
        ing.default_aisle = ch["default_aisle"]
        ing.is_staple = bool(ch["is_staple"])
        ing.preferred_unit = normalize_unit_str(ch["preferred_unit"]) or "count"
        session.add(ing)
    session.commit()


def rename_or_merge_ingredient(session, ingredient_id: int, new_name: str) -> bool:
    """Rename an ingredient. If another ingredient already has new_name, merge by
    re-pointing lines to that ingredient and deleting the old one.

    Either way the old name is remembered as meaning the new one, so recipes
    imported later that use the old wording land on the right ingredient."""
    new_name = (new_name or "").strip()
    if not new_name:
        return False
    src = session.get(Ingredient, ingredient_id)
    if not src:
        return False
    if src.name == new_name:
        return True
    old_name = src.name

    tgt = session.exec(select(Ingredient).where(Ingredient.name == new_name)).first()
    if tgt and tgt.id != src.id:
        # Merge: repoint lines, then delete src
        lines = session.exec(select(RecipeIngredient).where(RecipeIngredient.ingredient_id == src.id)).all()
        for ln in lines:
            ln.ingredient_id = tgt.id
            session.add(ln)
        session.delete(src)
    else:
        # Simple rename
        src.name = new_name
        session.add(src)
    # Saved answers follow the rename
    for a in session.exec(select(IngredientAlias)).all():
        if a.target == old_name:
            a.target = new_name
            session.add(a)
    for p in session.exec(select(IngredientNotSame)).all():
        if p.name_a == old_name:
            p.name_a = new_name
        if p.name_b == old_name:
            p.name_b = new_name
        if name_key(p.name_a) == name_key(p.name_b):
            session.delete(p)
        else:
            session.add(p)
    remember_same(session, old_name, new_name, commit=False)
    session.commit()
    return True


def delete_unused_ingredients(session) -> int:
    """Delete ingredients that are not referenced by any recipe line."""
    used_ids = {iid for iid in session.exec(select(RecipeIngredient.ingredient_id)).all() if iid is not None}
    all_ings = session.exec(select(Ingredient)).all()
    deleted = 0
    for ing in all_ings:
        if ing.id not in used_ids:
            session.delete(ing)
            deleted += 1
    session.commit()
    return deleted


# --- Learned ingredient equivalences ("same as" / "not the same") ---

def load_match_memory(session):
    """The user's saved answers, in the form find_match/resolve_lines take:
    ({name_key(alias): target name}, {pair_key(a, b), ...})."""
    aliases = {name_key(a.alias): a.target for a in session.exec(select(IngredientAlias)).all()}
    not_same = {pair_key(p.name_a, p.name_b) for p in session.exec(select(IngredientNotSame)).all()}
    return aliases, not_same


def list_aliases(session) -> List[IngredientAlias]:
    return sorted(session.exec(select(IngredientAlias)).all(), key=lambda a: (a.target.lower(), a.alias.lower()))


def list_not_same(session) -> List[IngredientNotSame]:
    return sorted(session.exec(select(IngredientNotSame)).all(), key=lambda p: (p.name_a.lower(), p.name_b.lower()))


def remember_same(session, alias: str, target: str, commit: bool = True) -> bool:
    """From now on, `alias` means the ingredient `target`. Returns False if
    there's nothing to save (blank, or the same name)."""
    alias, target = (alias or "").strip(), (target or "").strip()
    if not alias or not target or name_key(alias) == name_key(target):
        return False
    rows = session.exec(select(IngredientAlias)).all()
    # Follow an existing alias of the target, so we never store a chain
    for a in rows:
        if name_key(a.alias) == name_key(target):
            target = a.target
    if name_key(alias) == name_key(target):
        return False
    for a in rows:
        if name_key(a.alias) == name_key(alias):
            session.delete(a)                 # replaced below
        elif name_key(a.target) == name_key(alias):
            a.target = target                 # X -> alias becomes X -> target
            session.add(a)
    session.add(IngredientAlias(alias=alias, target=target))
    # A pair can't be both "same" and "not the same"
    for p in session.exec(select(IngredientNotSame)).all():
        if pair_key(p.name_a, p.name_b) == pair_key(alias, target):
            session.delete(p)
    if commit:
        session.commit()
    return True


def remember_not_same(session, a: str, b: str, commit: bool = True) -> bool:
    """Never suggest `a` and `b` as the same ingredient again."""
    a, b = (a or "").strip(), (b or "").strip()
    if not a or not b or name_key(a) == name_key(b):
        return False
    key = pair_key(a, b)
    for p in session.exec(select(IngredientNotSame)).all():
        if pair_key(p.name_a, p.name_b) == key:
            return False
    for al in session.exec(select(IngredientAlias)).all():
        if pair_key(al.alias, al.target) == key:
            session.delete(al)
    session.add(IngredientNotSame(name_a=a, name_b=b))
    if commit:
        session.commit()
    return True


def forget_aliases(session, ids: List[int]) -> None:
    for i in ids:
        row = session.get(IngredientAlias, i)
        if row:
            session.delete(row)
    session.commit()


def forget_not_same(session, ids: List[int]) -> None:
    for i in ids:
        row = session.get(IngredientNotSame, i)
        if row:
            session.delete(row)
    session.commit()


def apply_aliases(session, lines: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Swap any ingredient name on the same-as list for the ingredient it means."""
    aliases, _ = load_match_memory(session)
    if not aliases:
        return lines
    out = []
    for line in lines:
        name = (line.get("ingredient") or "").strip()
        target = aliases.get(name_key(name)) if name else None
        out.append({**line, "ingredient": target} if target else line)
    return out

# --- Planning / consolidation ---

def consolidate_for_shopping(session, recipe_ids: List[int]) -> Dict[str, Any]:
    """Combine ingredient lines across recipes.

    Amounts are converted to the ingredient's preferred unit when possible,
    otherwise to another unit of the same family already seen for that
    ingredient. Amounts that can't be converted (e.g. cups vs grams) get
    their own row rather than being added together.
    """
    if not recipe_ids:
        return {"preview_rows": [], "warnings": []}
    lines = session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id.in_(recipe_ids))).all()
    ing_map = {i.id: i for i in session.exec(select(Ingredient)).all()}
    recipe_names = {r.id: r.name for r in session.exec(select(Recipe).where(Recipe.id.in_(recipe_ids))).all()}

    buckets: Dict[tuple, Dict[str, Any]] = {}
    for line in lines:
        ing = ing_map.get(line.ingredient_id)
        if not ing:
            continue
        unit = normalize_unit_str(line.unit) or "count"
        qty = float(line.quantity or 0.0)
        preferred = normalize_unit_str(ing.preferred_unit) if ing.preferred_unit else unit
        ok, converted = try_convert(qty, unit, preferred)
        if ok:
            unit, qty = preferred, converted
        else:
            for (iid, existing_unit) in list(buckets):
                if iid == ing.id:
                    ok, converted = try_convert(qty, unit, existing_unit)
                    if ok:
                        unit, qty = existing_unit, converted
                        break
        b = buckets.setdefault((ing.id, unit), {"qty": 0.0, "sources": set()})
        b["qty"] += qty
        b["sources"].add(recipe_names.get(line.recipe_id, "recipe"))

    rows = []
    units_per_ing: Dict[int, List[str]] = defaultdict(list)
    for (ing_id, unit), b in buckets.items():
        ing = ing_map[ing_id]
        units_per_ing[ing_id].append(unit)
        rows.append({
            "aisle": ing.default_aisle or "",
            "ingredient": ing.name,
            "qty": round(b["qty"], 2),
            "unit": unit,
            "staple": bool(ing.is_staple),
            "sources": sorted(b["sources"]),
        })

    warnings = [
        f"{ing_map[i].name} is listed in units that can't be combined ({', '.join(sorted(us))}); add them up yourself."
        for i, us in units_per_ing.items() if len(us) > 1
    ]
    rows.sort(key=lambda r: (r["staple"], r["aisle"], r["ingredient"].lower(), r["unit"]))
    return {"preview_rows": rows, "warnings": sorted(warnings)}
