# File: app.py
import json
import re
from datetime import date

import sys

import pandas as pd
import streamlit as st
from sqlalchemy import func
from sqlmodel import SQLModel, select
from sqlmodel.main import default_registry


def _drop_stale_models():
    """Start the app's own modules afresh after Streamlit reloads changed code.

    On a code change (a git push on Streamlit Cloud) Streamlit re-imports the
    changed files into the running server. Re-running core/schema.py would
    declare the models a second time next to the old ones, and SQLAlchemy then
    fails every query with 'Multiple classes found for path "Recipe"'. So when
    the models were reloaded, or are already doubled, forget all of core.* and
    the old model definitions, and import everything again together.
    """
    names = [m.class_.__name__ for m in default_registry.mappers]
    schema_reloaded = bool(names) and "core.schema" not in sys.modules
    if schema_reloaded or len(names) != len(set(names)):
        for mod in [m for m in sys.modules if m == "core" or m.startswith("core.")]:
            del sys.modules[mod]
        default_registry.dispose()
        # dispose() leaves empty placeholders in the name lookup ("Recipe" ->
        # nothing), which then break relationship setup; SQLAlchemy rebuilds
        # the lookup as the models are declared again.
        default_registry._class_registry.clear()
        SQLModel.metadata.clear()


_drop_stale_models()

from core.db import init_engine, init_db, get_session
from core.schema import Recipe, Ingredient, RecipeIngredient, Category
from core.logic import (
    upsert_recipe_with_lines,
    list_recipes,
    list_ingredients,
    find_recipe_by_name,
    export_all,
    consolidate_for_shopping,
    ingredient_usage_counts,
    update_ingredient_fields,
    rename_or_merge_ingredient,
    delete_unused_ingredients,
    load_match_memory,
    remember_same,
    remember_not_same,
    list_aliases,
    list_not_same,
    forget_aliases,
    forget_not_same,
    apply_aliases,
)
from core.importers import fetch_and_parse_recipe
from core.pdf import recipe_pdf_bytes
from core.ingredients import resolve_lines
from core.steps import parse_instructions, format_amount

APP_TITLE = "Meal Planner"


@st.cache_resource
def _engine():
    """Create the engine and tables once per server process, not on every click."""
    e = init_engine()
    init_db(e)
    return e


@st.cache_resource
def _ensure_tables(_eng, table_names: tuple):
    """Create any missing tables once per set of models, so a deploy that adds
    a table creates it without rebooting the app."""
    init_db(_eng)
    return table_names


engine = _engine()
_ensure_tables(engine, tuple(sorted(SQLModel.metadata.tables)))

st.set_page_config(page_title=APP_TITLE, layout="wide")
st.title(APP_TITLE)

# Sidebar: storage info + counts + backup
with st.sidebar:
    if engine.url.drivername.startswith("postgresql"):
        st.caption("Storage: PostgreSQL (shared)")
    else:
        st.caption("Storage: SQLite (this computer only)")
    with get_session(engine) as ses:
        recipe_count = ses.exec(select(func.count(Recipe.id))).one()
        ingredient_count = ses.exec(select(func.count(Ingredient.id))).one()
    st.caption(f"Recipes: {recipe_count}  •  Ingredients: {ingredient_count}")
    if st.button("Prepare backup", help="Download every recipe and ingredient as a JSON file"):
        with get_session(engine) as ses:
            st.session_state["backup_json"] = json.dumps(export_all(ses), indent=2, ensure_ascii=False)
    if st.session_state.get("backup_json"):
        st.download_button(
            "Download backup (.json)",
            data=st.session_state["backup_json"],
            file_name=f"mealplanner-backup-{date.today().isoformat()}.json",
            mime="application/json",
        )


def _fmt_qty(q) -> str:
    try:
        q = float(q or 0.0)
    except Exception:
        return ""
    return "" if q == 0 else f"{round(q, 2):g}"

PAGES = ["Recipe Library", "Recipe Viewer", "Meal Plan", "Ingredients"]
page = st.sidebar.radio("Navigate", PAGES)

# -------------------------
# Helpers
# -------------------------
def _df_or_blank(rows):
    df = pd.DataFrame(rows or [])
    if df.empty:
        df = pd.DataFrame([{"ingredient": "", "quantity": 0.0, "unit": "count", "form": ""}])
    for c in ["ingredient", "quantity", "unit", "form"]:
        if c not in df.columns:
            df[c] = "" if c in ("ingredient", "unit", "form") else 0.0
    return df[["ingredient", "quantity", "unit", "form"]]

def _clean_lines_for_save(rows):
    out = []
    for r in rows:
        name = (str(r.get("ingredient") or "")).strip()
        if not name:
            continue
        qty_raw = r.get("quantity")
        try:
            qty = float(qty_raw) if qty_raw is not None and str(qty_raw) != "nan" else 0.0
        except Exception:
            qty = 0.0
        unit = (str(r.get("unit") or "count")).strip() or "count"
        form = (str(r.get("form") or "")).strip()
        out.append({"ingredient": name, "quantity": qty, "unit": unit, "form": form})
    return out

def _load_recipe_for_edit(session, recipe_id: int):
    r = session.get(Recipe, recipe_id)
    if not r:
        return None, None, None, None, _df_or_blank([])
    cat_name = r.category.name if r.category else "(none)"
    lines = session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe_id)).all()
    rows = []
    for ln in lines:
        ing = session.get(Ingredient, ln.ingredient_id)
        rows.append({
            "ingredient": ing.name if ing else "",
            "quantity": ln.quantity,
            "unit": ln.unit,
            "form": ln.form or "",
        })
    df = _df_or_blank(rows)
    return r.name or "", r.url or "", r.notes or "", cat_name, df

def _save_edit(session, recipe_id: int, name: str, url: str, notes: str, category_name: str, lines_rows):
    r = session.get(Recipe, recipe_id)
    if not r:
        return "Edit failed (recipe not found)."
    clash = find_recipe_by_name(session, name or "Untitled Recipe", exclude_id=recipe_id)
    if clash:
        return f'Another recipe is already called "{clash.name}". Pick a different name.'
    # category
    if category_name and category_name != "(none)":
        cat = session.exec(select(Category).where(Category.name == category_name)).first()
        if not cat:
            cat = Category(name=category_name)
            session.add(cat)
            session.commit()
            session.refresh(cat)
        r.category_id = cat.id
    else:
        r.category_id = None
    r.name = (name or "Untitled Recipe").strip()
    r.url = url or None
    r.notes = notes or None
    session.add(r)
    session.commit()
    # clear and re-add lines
    existing = session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe_id)).all()
    for e in existing:
        session.delete(e)
    session.commit()
    for row in apply_aliases(session, _clean_lines_for_save(lines_rows)):
        ing = session.exec(select(Ingredient).where(Ingredient.name == row["ingredient"])).first()
        if not ing:
            ing = Ingredient(name=row["ingredient"])
            session.add(ing)
            session.commit()
            session.refresh(ing)
        session.add(RecipeIngredient(
            recipe_id=recipe_id,
            ingredient_id=ing.id,
            quantity=float(row["quantity"] or 0.0),
            unit=row["unit"] or (ing.preferred_unit or "count"),
            form=(row["form"] or None),
        ))
    session.commit()
    return None

def _md_escape(text: str) -> str:
    """Show recipe text literally: no stray bold/italics, headings or LaTeX ($)."""
    return re.sub(r"([\\`*_{}\[\]<>#+|$~])", r"\\\1", str(text or ""))

def _auto_df_height(nrows: int, row_px: int = 34, base_px: int = 68, max_px: int = 900) -> int:
    """
    Compute a dataframe height that fits its rows, up to a max.
    - base_px ~ header + padding
    - row_px ~ per-row height
    """
    try:
        n = int(nrows or 0)
    except Exception:
        n = 0
    return min(max_px, base_px + row_px * max(3, n))

# -------------------------
# Recipe Library
# -------------------------
if page == "Recipe Library":
    st.header("Recipe Library")

    # State for importer + editing
    if "import_data" not in st.session_state:
        st.session_state["import_data"] = None
    if "import_url_final" not in st.session_state:
        st.session_state["import_url_final"] = None
    if "import_pending" not in st.session_state:
        st.session_state["import_pending"] = []   # medium-confidence matches awaiting review
    if "editing_recipe_id" not in st.session_state:
        st.session_state["editing_recipe_id"] = None

    # Two prominent ways to add recipes
    st.subheader("Add a recipe")
    tab_url, tab_manual = st.tabs(["➕ From URL", "✍️ Manually"])

    # From URL (primary)
    with tab_url:
        u = st.text_input("Recipe URL", key="import_url")
        if st.button("Fetch", key="fetch_url") and u.strip():
            try:
                data = fetch_and_parse_recipe(u.strip())
                # Fuzzy-match ingredient names against existing DB ingredients
                with get_session(engine) as ses:
                    existing_names = [i.name for i in list_ingredients(ses)]
                    aliases, not_same = load_match_memory(ses)
                resolved, pending = resolve_lines(
                    data["lines"], existing_names, aliases=aliases, not_same=not_same
                )
                data["lines"] = resolved
                st.session_state["import_data"] = data
                st.session_state["import_url_final"] = u.strip()
                st.session_state["import_pending"] = pending
                st.success(f"Fetched: {data['name']}")
            except Exception as e:
                st.error(f"Import failed: {e}")

        if st.session_state["import_data"]:
            data = st.session_state["import_data"]
            st.text_area("Instructions (edit if you like)", value=data.get("notes") or "", key="imp_notes")
            imp_df = _df_or_blank(data.get("lines") or [])

            # Show any auto-merged ingredients
            auto_merged = [l for l in (data.get("lines") or []) if l.get("_auto_merged_from")]
            if auto_merged:
                with st.expander(f"Auto-matched {len(auto_merged)} ingredient(s) to existing names", expanded=False):
                    for l in auto_merged:
                        st.caption(f'"{l["_auto_merged_from"]}" → **{l["ingredient"]}**')

            # Medium-confidence matches — ask the user
            pending = st.session_state.get("import_pending", [])
            if pending:
                st.markdown("**Review these possible matches:**")
                st.caption("Your answers are remembered when you save, so you won't be asked about these again. You can change them on the Ingredients page.")
                user_choices = {}
                for hit in pending:
                    choice = st.radio(
                        f'"{hit["original"]}"',
                        options=[hit["suggested"], hit["original"]],
                        format_func=lambda x, hit=hit: f'Use existing "{x}"' if x == hit["suggested"] else f'Keep as new "{x}"',
                        key=f"match_{hit['line_idx']}",
                        horizontal=True,
                    )
                    user_choices[hit["line_idx"]] = choice
                # Apply choices back to the dataframe data
                lines_with_choices = list(data.get("lines") or [])
                for hit in pending:
                    lines_with_choices[hit["line_idx"]]["ingredient"] = user_choices[hit["line_idx"]]
                imp_df = _df_or_blank(lines_with_choices)

            edited = st.data_editor(imp_df, num_rows="dynamic", use_container_width=True, key="imp_table")
            with get_session(engine) as ses:
                cat_options = [c.name for c in ses.exec(select(Category)).all()]
            colA, colB = st.columns(2)
            with colA:
                new_name = st.text_input("Save as recipe name", value=data.get("name") or "Imported Recipe", key="imp_name")
            with colB:
                new_cat = st.selectbox("Category (optional)", ["(none)"] + cat_options, index=0, key="imp_cat")
            save_col1, save_col2 = st.columns([1,1])
            with save_col1:
                if st.button("Save Imported Recipe", key="save_import"):
                    lines = _clean_lines_for_save(edited.to_dict(orient="records"))
                    save_name = (new_name or "Imported Recipe").strip()
                    with get_session(engine) as ses:
                        clash = find_recipe_by_name(ses, save_name)
                        if clash:
                            st.error(f'A recipe called "{clash.name}" already exists. Change the name above, or edit the existing recipe instead.')
                        else:
                            # Remember each review answer so it's never asked again
                            for hit in st.session_state.get("import_pending", []):
                                choice = st.session_state.get(f"match_{hit['line_idx']}")
                                if choice == hit["suggested"]:
                                    remember_same(ses, hit["original"], hit["suggested"])
                                elif choice == hit["original"]:
                                    remember_not_same(ses, hit["original"], hit["suggested"])
                            upsert_recipe_with_lines(
                                ses,
                                name=save_name,
                                url=st.session_state.get("import_url_final", None),
                                notes=st.session_state.get("imp_notes", ""),
                                category_name=None if new_cat == "(none)" else new_cat,
                                lines=lines,
                            )
                    if not clash:
                        st.session_state["import_data"] = None
                        st.session_state["import_url_final"] = None
                        st.session_state["import_pending"] = []
                        st.rerun()
            with save_col2:
                if st.button("Cancel import"):
                    st.session_state["import_data"] = None
                    st.session_state["import_url_final"] = None
                    st.session_state["import_pending"] = []
                    st.rerun()

    # Manual add
    with tab_manual:
        with get_session(engine) as ses:
            categories = ses.exec(select(Category)).all()
            cat_options = [c.name for c in categories]
        with st.form("manual_form"):
            r_name = st.text_input("Recipe name")
            url = st.text_input("URL (optional)")
            notes = st.text_area("Notes / Instructions (optional)")
            category = st.selectbox("Category", ["(none)"] + cat_options)
            edit_df = st.data_editor(
                _df_or_blank(
                    [
                        {"ingredient": "", "quantity": 0.0, "unit": "count", "form": ""},
                        {"ingredient": "", "quantity": 0.0, "unit": "count", "form": ""},
                    ]
                ),
                num_rows="dynamic",
                use_container_width=True,
                key="manual_lines_new",
            )
            submitted = st.form_submit_button("Add Recipe")
        if submitted:
            lines = _clean_lines_for_save(edit_df.to_dict(orient="records"))
            save_name = (r_name or "").strip()
            with get_session(engine) as ses:
                clash = find_recipe_by_name(ses, save_name) if save_name else None
                if not save_name:
                    st.error("Give the recipe a name.")
                elif clash:
                    st.error(f'A recipe called "{clash.name}" already exists. Pick a different name, or edit the existing recipe instead.')
                else:
                    upsert_recipe_with_lines(
                        ses,
                        name=save_name,
                        url=url,
                        notes=notes,
                        category_name=None if category == "(none)" else category,
                        lines=lines,
                    )
                    st.rerun()

    # All Recipes + Edit/Delete
    st.subheader("All Recipes")
    search = st.text_input("Search by name or text")
    with get_session(engine) as ses:
        recipes = list_recipes(ses, search)
        data = []
        for r in recipes:
            data.append({
                "id": r.id,
                "name": r.name,
                "category": r.category.name if r.category else "",
                "url": r.url or "",
                "notes": (r.notes or "")[:120],
            })
        df_recipes = pd.DataFrame(data)
        st.dataframe(df_recipes, use_container_width=True)

        if recipes:
            sel = st.selectbox("Select a recipe", [f"{r.id}: {r.name}" for r in recipes], key="select_recipe_row")
            rid = int(sel.split(":")[0])
            colE, colP, colD = st.columns([1, 1, 1])
            with colE:
                if st.button("Edit selected"):
                    st.session_state["editing_recipe_id"] = rid
                    st.rerun()
            with colP:
                with get_session(engine) as ses:
                    pdf_data = recipe_pdf_bytes(ses, rid)
                recipe_name = sel.split(": ", 1)[-1]
                st.download_button(
                    "Print to PDF",
                    data=pdf_data,
                    file_name=f"{recipe_name}.pdf",
                    mime="application/pdf",
                )
            with colD:
                if st.button("Delete selected"):
                    # Remove lines first (avoid FK/orphans), keep ingredients table intact
                    with get_session(engine) as del_ses:
                        lines = del_ses.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == rid)).all()
                        for ln in lines:
                            del_ses.delete(ln)
                        r = del_ses.get(Recipe, rid)
                        if r:
                            del_ses.delete(r)
                        del_ses.commit()
                    st.rerun()

    # Inline editor (after clicking "Edit selected")
    if st.session_state.get("editing_recipe_id"):
        with get_session(engine) as ses:
            rid = st.session_state["editing_recipe_id"]
            init_name, init_url, init_notes, init_cat, init_df = _load_recipe_for_edit(ses, rid)
            cat_options = [c.name for c in ses.exec(select(Category)).all()]
        st.markdown("---")
        with st.expander(f"Editing: {init_name or '(unnamed)'}", expanded=True):
            with st.form("edit_form"):
                r_name = st.text_input("Recipe name", value=init_name)
                url = st.text_input("URL (optional)", value=init_url or "")
                notes = st.text_area("Notes / Instructions (optional)", value=init_notes or "")
                category = st.selectbox(
                    "Category",
                    ["(none)"] + cat_options,
                    index=(["(none)"] + cat_options).index(init_cat) if init_cat in ["(none)"] + cat_options else 0
                )
                edit_df = st.data_editor(
                    init_df,
                    num_rows="dynamic",
                    use_container_width=True,
                    key="manual_lines_edit",
                )
                c1, c2 = st.columns(2)
                with c1:
                    save_edit = st.form_submit_button("Save changes")
                with c2:
                    cancel_edit = st.form_submit_button("Cancel")
            if save_edit:
                with get_session(engine) as ses:
                    err = _save_edit(
                        ses,
                        rid,
                        r_name or "Untitled Recipe",
                        url,
                        notes,
                        None if category == "(none)" else category,
                        edit_df.to_dict(orient="records"),
                    )
                if err:
                    st.error(err)
                else:
                    st.session_state["editing_recipe_id"] = None
                    st.rerun()
            elif cancel_edit:
                st.session_state["editing_recipe_id"] = None
                st.rerun()

# -------------------------
# Recipe Viewer: ingredients and instructions side by side, each scrolling on its own
# -------------------------
elif page == "Recipe Viewer":
    st.header("Recipe Viewer")
    with get_session(engine) as ses:
        recipes = sorted(ses.exec(select(Recipe)).all(), key=lambda r: (r.name or "").lower())
    if not recipes:
        st.info("Add some recipes first in the Recipe Library.")
    else:
        by_label = {f"{r.name} (id {r.id})": r.id for r in recipes}
        label = st.selectbox("Recipe", list(by_label), key="viewer_recipe")
        rid = by_label[label]
        with get_session(engine) as ses:
            r = ses.get(Recipe, rid)
            meta = [r.category.name] if r.category else []
            notes = r.notes or ""
            url = r.url or ""
            rows = ses.exec(
                select(RecipeIngredient, Ingredient)
                .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
                .where(RecipeIngredient.recipe_id == rid)
                .order_by(RecipeIngredient.id)
            ).all()
            lines = [(format_amount(ln.quantity, ln.unit), ing.name, ln.form or "") for ln, ing in rows]

        if url:
            meta.append(f"[Source]({url})")
        if meta:
            st.caption("  •  ".join(meta))

        pane_px = 620
        left, right = st.columns([2, 3], gap="large")
        with left:
            st.subheader("Ingredients")
            with st.container(height=pane_px, border=True):
                if not lines:
                    st.caption("No ingredients recorded.")
                items = []
                for amount, name, form in lines:
                    desc = _md_escape(name) + (f", *{_md_escape(form)}*" if form else "")
                    items.append(f"- **{_md_escape(amount)}** {desc}" if amount else f"- {desc}")
                if items:
                    st.markdown("\n".join(items))
        with right:
            st.subheader("Instructions")
            with st.container(height=pane_px, border=True):
                blocks = parse_instructions(notes)
                if not blocks:
                    st.caption("No instructions recorded.")
                for b in blocks:
                    text = _md_escape(b["text"])
                    if b["kind"] == "heading":
                        st.markdown(f"##### {text}")
                    elif b["kind"] == "step":
                        st.markdown(f"**{b['number']}.** {text}")
                    else:
                        st.markdown(text)

# -------------------------
# Meal Plan (ephemeral shopping list)
# -------------------------
elif page == "Meal Plan":
    st.header("Meal Plan")
    with get_session(engine) as ses:
        recipes = ses.exec(select(Recipe)).all()
    if not recipes:
        st.info("Add some recipes first in the Recipe Library.")
    else:
        names = [f"{r.name} (id {r.id})" for r in recipes]
        selections = st.multiselect("Select recipes for this period", names)
        selected_ids = []
        for s_opt in selections:
            try:
                selected_ids.append(int(s_opt.split("id ")[-1].rstrip(")")))
            except Exception:
                pass

        if selected_ids:
            with get_session(engine) as ses:
                consolidated = consolidate_for_shopping(ses, selected_ids)
            st.subheader("Combined Ingredients")
            df = pd.DataFrame(
                consolidated["preview_rows"],
                columns=["aisle", "ingredient", "qty", "unit", "staple", "sources"],
            )
            if df.empty:
                st.info("The selected recipes don't have any ingredients listed yet.")
                st.stop()
            for w in consolidated["warnings"]:
                st.warning(w)

            have_df = df[df["staple"]].copy()
            buy_df  = df[~df["staple"]].copy()

            left, right = st.columns(2)
            with left:
                st.write("Likely on hand")
                st.dataframe(
                    have_df,
                    use_container_width=True,
                    height=_auto_df_height(len(have_df)),
                )
            with right:
                st.write("To buy")
                st.dataframe(
                    buy_df,
                    use_container_width=True,
                    height=_auto_df_height(len(buy_df)),
                )

            st.subheader("Export (no save)")
            md_lines = [f"# Shopping List — {', '.join([n.split(' (id ')[0] for n in selections])}\n"]
            for grp, sub in df.groupby("aisle", dropna=False):
                md_lines.append(f"## {grp or 'Other'}\n")
                for _, row in sub.iterrows():
                    src = row.get("sources") or []
                    src_txt = ", ".join(src) if isinstance(src, list) else str(src)
                    amount = _fmt_qty(row["qty"])
                    unit = "" if row["unit"] == "count" else str(row["unit"]).replace("_", " ")
                    amount_txt = f"{amount} {unit}".strip()
                    md_lines.append(
                        f"- {row['ingredient']}{': ' + amount_txt if amount_txt else ''} "
                        f"({'staple' if row['staple'] else 'buy'}) — {src_txt}"
                    )
            md_text = "\n".join(md_lines)
            st.download_button("Download Markdown", data=md_text, file_name="shopping_list.md")
        else:
            st.caption("Pick one or more recipes to see the combined list preview.")

# -------------------------
# Ingredients (replaces Pantry)
# -------------------------
elif page == "Ingredients":
    st.header("Ingredients")

    with get_session(engine) as ses:
        ings = list_ingredients(ses)
        usage = ingredient_usage_counts(ses)

    rows = []
    for i in ings:
        rows.append({
            "id": i.id,
            "name": i.name,
            "default_aisle": i.default_aisle,
            "is_staple": bool(i.is_staple),
            "preferred_unit": i.preferred_unit or "count",
            "used_in": usage.get(i.id, 0),
        })
    df_ing = pd.DataFrame(rows)

    if df_ing.empty:
        st.info("No ingredients yet—add a recipe first.")
    else:
        st.caption("Edit aisle/unit/staple. Rename to merge duplicates (same name) automatically.")
        original = df_ing.copy()
        edited = st.data_editor(
            df_ing,
            use_container_width=True,
            num_rows="fixed",
            column_config={
                "is_staple": st.column_config.CheckboxColumn("staple"),
                "used_in": st.column_config.NumberColumn("used in", disabled=True),
                "id": st.column_config.NumberColumn("id", disabled=True),
            },
            hide_index=True,
            key="ingredient_editor",
        )

        c1, c2 = st.columns([1,1])
        with c1:
            if st.button("Save ingredient changes"):
                orig_by_id = original.set_index("id")
                field_changes, renames = [], []
                for _, row in edited.iterrows():
                    old = orig_by_id.loc[row["id"]]
                    new_vals = {
                        "id": int(row["id"]),
                        "default_aisle": str(row["default_aisle"] or "Dry goods").strip() or "Dry goods",
                        "is_staple": bool(row["is_staple"]),
                        "preferred_unit": str(row["preferred_unit"] or "count").strip() or "count",
                    }
                    if (new_vals["default_aisle"] != old["default_aisle"]
                            or new_vals["is_staple"] != bool(old["is_staple"])
                            or new_vals["preferred_unit"] != old["preferred_unit"]):
                        field_changes.append(new_vals)
                    if str(row["name"]).strip() != str(old["name"]).strip():
                        renames.append((int(row["id"]), str(row["name"])))
                with get_session(engine) as ses:
                    # Field edits first (by id), then renames/merges
                    update_ingredient_fields(ses, field_changes)
                    for ing_id, new_name in renames:
                        rename_or_merge_ingredient(ses, ing_id, new_name)
                st.rerun()

        with c2:
            unused_count = int((edited["used_in"] == 0).sum()) if not edited.empty else 0
            if st.button(f"Delete all {unused_count} unused ingredients"):
                with get_session(engine) as ses:
                    removed = delete_unused_ingredients(ses)
                st.success(f"Deleted {removed} unused ingredients.")
                st.rerun()

    # Saved matching answers: what the importer treats as the same / different
    st.subheader("Matching memory")
    st.caption(
        "How new recipes' ingredient names are matched to yours. These fill in "
        "by themselves from your answers when importing and from renames/merges "
        "above; you can also add or remove them here."
    )
    with get_session(engine) as ses:
        aliases = [(a.id, a.alias, a.target) for a in list_aliases(ses)]
        pairs = [(p.id, p.name_a, p.name_b) for p in list_not_same(ses)]
    ing_names = sorted((i.name for i in ings), key=str.lower)

    col_same, col_diff = st.columns(2, gap="large")
    with col_same:
        st.markdown("**Same as**: recipes that say the left name get your ingredient on the right")
        if aliases:
            st.dataframe(
                pd.DataFrame([{"recipe says": a, "means": t} for _, a, t in aliases]),
                use_container_width=True, hide_index=True,
                height=_auto_df_height(len(aliases), max_px=400),
            )
            labels = {f"{a} → {t}": i for i, a, t in aliases}
            drop = st.multiselect("Remove", list(labels), key="alias_remove")
            if drop and st.button("Remove selected", key="alias_remove_btn"):
                with get_session(engine) as ses:
                    forget_aliases(ses, [labels[d] for d in drop])
                st.rerun()
        else:
            st.caption("Nothing saved yet.")
        with st.form("alias_add", clear_on_submit=True):
            new_alias = st.text_input("Recipe says", placeholder="scallions")
            new_target = st.selectbox("Means", ing_names, index=None, placeholder="Choose an ingredient")
            if st.form_submit_button("Add"):
                with get_session(engine) as ses:
                    ok = remember_same(ses, new_alias, new_target or "")
                if ok:
                    st.rerun()
                else:
                    st.warning("Give a name and pick a different ingredient for it to mean.")

    with col_diff:
        st.markdown("**Not the same**: never suggested as a match")
        if pairs:
            st.dataframe(
                pd.DataFrame([{"name": a, "is not": b} for _, a, b in pairs]),
                use_container_width=True, hide_index=True,
                height=_auto_df_height(len(pairs), max_px=400),
            )
            labels = {f"{a} ≠ {b}": i for i, a, b in pairs}
            drop = st.multiselect("Remove", list(labels), key="notsame_remove")
            if drop and st.button("Remove selected", key="notsame_remove_btn"):
                with get_session(engine) as ses:
                    forget_not_same(ses, [labels[d] for d in drop])
                st.rerun()
        else:
            st.caption("Nothing saved yet.")
        with st.form("notsame_add", clear_on_submit=True):
            name_a = st.text_input("Name", placeholder="cayenne pepper")
            name_b = st.selectbox("Is not", ing_names, index=None, placeholder="Choose an ingredient")
            if st.form_submit_button("Add"):
                with get_session(engine) as ses:
                    ok = remember_not_same(ses, name_a, name_b or "")
                if ok:
                    st.rerun()
                else:
                    st.warning("Give a name and pick a different ingredient, or that pair is already saved.")
