# Meal Planner

Meal-planning tool for two people: add recipes, pick some for the week, and get a combined shopping list split into staples ("likely on hand") vs. things to buy.

## How we use it

There is **one shared database** (Supabase Postgres) and **one hosted app** (Streamlit Community Cloud). Both of us just open the app's URL in a browser: nothing to install, and every change is visible to the other person straight away.

Running the app locally is only for development. If `DATABASE_URL` isn't configured, the app quietly falls back to a local `data/mealplanner.db` SQLite file that **only exists on that computer**. The sidebar shows which one you're using ("PostgreSQL (shared)" vs "SQLite (this computer only)").

## Local development

```bash
git clone <repo-url> && cd MealPlanner
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

To work against the shared database instead of local SQLite, put the connection string in `.streamlit/secrets.toml` (gitignored, never commit it):

```toml
DATABASE_URL = "postgresql://postgres.[ref]:[password]@aws-0-[region].pooler.supabase.com:6543/postgres"
```

Scripts in `scripts/` read `DATABASE_URL` from the environment instead:

```bash
DATABASE_URL="postgresql://..." python scripts/add_milk_punches.py
```

---

## Hosting setup (already done, kept for reference)

### Supabase database

1. Create a free project at [supabase.com](https://supabase.com).
2. **Project Settings → Database → Connection string → URI**, and copy it.

### Streamlit Community Cloud

1. Go to [share.streamlit.io](https://share.streamlit.io), sign in with GitHub, click **New app**, and pick this repo and `app.py`.
2. In **Advanced settings → Secrets**, paste `DATABASE_URL = "postgresql://..."`.
3. Deploy, and share the URL.

---

## Things to know

- **Supabase pauses idle free projects.** If the database sees little activity for about a week, Supabase pauses it and the app will show a connection error. To fix it, open the Supabase dashboard, select the project, and click **Resume project**. Data is kept.
- **Backups:** the free plan has no downloadable backups, so use **Prepare backup → Download backup (.json)** in the app's sidebar now and then. The file has every recipe, ingredient line, category and ingredient setting.
- **The app is public:** anyone with the URL can view and edit recipes. Database credentials stay server-side in Streamlit secrets, and crash messages only show the error type.
- **Streamlit Cloud sleeps** after inactivity and takes a few seconds to wake.

## Features

- **Recipe import:** *Recipe Library → From URL* uses `recipe-scrapers`. Ingredient names are fuzzy-matched to existing ones; check the table before saving. Recipe names must be unique.
- **Ingredient matching memory:** when an import asks whether two ingredients are the same, your answer is saved and never asked again. Renaming or merging an ingredient on the Ingredients page also saves the old name. See and edit both lists ("Same as" / "Not the same") under *Ingredients → Matching memory*. They're shared and included in the backup file.
- **Staples:** tick *staple* on the Ingredients page. Staples show under "likely on hand" instead of "to buy".
- **Units:** shopping-list amounts are converted to each ingredient's *preferred unit* where possible (mass↔mass, volume↔volume). Amounts that can't be combined (e.g. cups vs grams) are listed on separate rows with a warning.
- **PDF:** print any recipe to a one-page PDF.
- **Recipe Viewer:** ingredients on the left and instructions on the right, each in its own box that scrolls separately, so the amounts stay on screen while you work through the steps.

## Project structure

```
app.py                     # Streamlit UI
core/
  db.py                    # Engine: DATABASE_URL (Postgres) or local SQLite fallback
  schema.py                # SQLModel tables
  logic.py                 # CRUD, search, shopping-list consolidation, backup export
  importers.py             # URL scraper + ingredient-line parser
  ingredients.py           # Fuzzy ingredient-name matching
  units.py                 # Unit aliases and conversion
  pdf.py                   # Recipe PDF
  steps.py                 # Instruction steps + amount formatting for the Recipe Viewer
scripts/
  add_milk_punches.py      # One-off: adds the clarified milk punch recipes
  fix_recipe_notes.py      # One-off: rewrote instructions for the original recipes
  export_recipes_pdf.py    # Export recipes to PDF
.streamlit/
  config.toml              # App settings (committed)
  secrets.toml             # Local secrets: DO NOT COMMIT (gitignored)
```
