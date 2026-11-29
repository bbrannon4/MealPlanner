#!/usr/bin/env python3
"""Add 25 clarified milk punch recipes (category "Cocktails").

Safe to re-run: recipes are upserted by name (existing lines replaced).
Targets DATABASE_URL (env var or .streamlit/secrets.toml), otherwise the local data/mealplanner.db.
"""
import os, sys
from pathlib import Path
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from sqlmodel import Session, select, SQLModel
from core.db import init_engine
from core import schema  # noqa: F401  (register tables)
from core.schema import Ingredient
from core.logic import upsert_recipe_with_lines

engine = init_engine()  # DATABASE_URL env var, else .streamlit/secrets.toml, else local SQLite
print(f"Database: {engine.url.render_as_string(hide_password=True)}")

CATEGORY = "Cocktails"

DEFAULT_METHOD = """\
1. Mix everything except the milk.
2. Pour the mix into the milk (not the reverse), stir gently, and let it curdle for about an hour.
3. Strain through cheesecloth or a coffee filter. Pour the cloudy first runnings back through the curds until clear.
4. Chill."""


def L(ingredient, quantity=0.0, unit="count", form=None):
    return {"ingredient": ingredient, "quantity": quantity, "unit": unit, "form": form}


def notes(source, method=None, extra=None):
    parts = [source]
    if extra:
        parts.append(extra)
    parts.append(method or DEFAULT_METHOD)
    return "\n\n".join(parts)


REDDIT = "https://www.reddit.com/r/cocktails/comments/z025qz/your_best_clarified_milk_punch_recipes/"
LTK = "https://www.lovetoknow.com/food-drink/cocktails/clarified-milk-punch"

RECIPES = [
    # ---------------- From the Reddit thread ----------------
    dict(
        name="Billy Dawson's Milk Punch",
        url=REDDIT,
        notes=notes(
            "Dan Souza's version, posted by u/Thirsty-Tiger on r/cocktails.",
            """\
1. Muddle the lemon zest with the sugar and dissolve in the boiling water.
2. Whisk in everything but the milk, then pour the mix into the milk.
3. Rest 30 min, or up to 24 h refrigerated.
4. Strain through a coffee filter, then again through the curds.

Variation: one commenter added green tea leaves to the water.""",
        ),
        lines=[
            L("Jamaican rum", 145, "g", "half of 290 g rum"),
            L("dark rum", 145, "g", "half of 290 g rum"),
            L("brandy", 150, "g"),
            L("Batavia arrack", 25, "g", "or cachaça / white rhum agricole"),
            L("porter or stout", 90, "g"),
            L("demerara sugar", 113, "g"),
            L("lemon zest", 25, "g", "strips"),
            L("water", 227, "g", "boiling"),
            L("lemon juice", 85, "g"),
            L("milk", 227, "g", "whole"),
        ],
    ),
    dict(
        name="Gin & Triple Sec Milk Punch",
        url="dobbernationloves.com",
        notes=notes(
            "From dobbernationloves.com, posted by u/mangusCake on r/cocktails. Serves 4.",
            extra="The poster found it strong and liked it topped with tonic.",
        ),
        lines=[
            L("gin", 8, "fl_oz"),
            L("triple sec", 2, "fl_oz"),
            L("simple syrup", 3, "fl_oz"),
            L("lemon juice", 3, "fl_oz"),
            L("orange juice", 3, "fl_oz"),
            L("milk", 4, "fl_oz"),
        ],
    ),
    dict(
        name="Pineapple Clarified Milk Punch",
        url="https://craftandcocktails.co/2018/09/02/pineapple-clarified-milk-punch-how-to-clarify-cocktails/",
        notes=notes(
            "Ashley Rose Conway (Craft & Cocktails), linked by u/TQH on r/cocktails. Serves 16.",
            """\
1. Steep the peels and spices in the spirits 2–12 h, then strain.
2. Stir in the sugar, water and juices.
3. Pour into cold milk, stir once, and refrigerate 2–24 h.
4. Strain through cheesecloth, then coffee filters.
5. Garnish with nutmeg and lemon peel.""",
            "Note: the author also mentions 2 star anise in a comment reply.",
        ),
        lines=[
            L("brandy", 16, "fl_oz"),
            L("rum", 16, "fl_oz"),
            L("lemon", 4, "count", "peels only"),
            L("nutmeg", 2, "count", "whole, chopped"),
            L("cinnamon sticks", 2, "count", "chopped"),
            L("star anise", 1, "count", "chopped"),
            L("lemon juice", 8, "fl_oz"),
            L("pineapple juice", 8, "fl_oz"),
            L("sugar", 1.75, "cup", "1½–2 cups, to taste"),
            L("water", 16, "fl_oz"),
            L("milk", 12, "fl_oz", "cold"),
            L("nutmeg", 0, "count", "garnish"),
            L("lemon", 0, "count", "peel, garnish"),
        ],
    ),
    dict(
        name="Improved Green Russian Milk Punch",
        url="https://www.cocktailchemistrylab.com/home/green-russian",
        notes=notes(
            "Cocktail Chemistry, named by xMCioffi1986x on r/cocktails. About five 5 oz servings.",
            """\
1. Mix everything except the milk.
2. Pour the mix into the milk, stir gently, and let it curdle for about an hour.
3. Strain through a nut milk bag or cheesecloth, then twice through a coffee filter.
4. Chill.""",
        ),
        lines=[
            L("green tea", 2, "cup", "brewed"),
            L("Green Chartreuse", 0.667, "cup"),
            L("vodka", 0.667, "cup"),
            L("sugar", 70, "g", "⅓ cup"),
            L("lime juice", 0.333, "cup"),
            L("milk", 1, "cup", "whole"),
        ],
    ),
    dict(
        name="Fruity Pebbles Milk Punch",
        url=REDDIT,
        notes=notes(
            "Posted by u/Dismal-Ad-2970 on r/cocktails. A commenter asked for the original creator to be credited; none is named.",
            """\
Cereal milk: shake 12 oz milk with ⅓ cup Fruity Pebbles, infuse 1–2 h, fine strain. Use 10 fl oz.

1. Muddle the strawberries in the citrus juices and fine strain.
2. Dissolve the sugar with the pineapple juice and gin.
3. In this recipe the cereal milk is poured slowly into the punch. Do not stir.
4. Refrigerate a few hours, then strain slowly without disturbing the curds.
5. Serve over a large ice cube with a cereal, salt and honey rim, and an orange peel.""",
            "Note: the post gives no quantity for the sliced strawberries.",
        ),
        lines=[
            L("gin", 16, "fl_oz", "citrus-forward"),
            L("strawberry Fruitful liqueur", 4, "fl_oz"),
            L("sugar", 170, "g", "about 6 oz"),
            L("strawberries", 0, "count", "sliced; quantity not given"),
            L("pineapple juice", 5, "fl_oz"),
            L("lime juice", 4, "fl_oz"),
            L("lemon juice", 6, "fl_oz"),
            L("milk", 12, "fl_oz", "for cereal milk (use 10 fl oz)"),
            L("Fruity Pebbles cereal", 0.333, "cup", "for cereal milk, plus more for rim"),
            L("salt", 0, "count", "rim"),
            L("honey", 0, "count", "rim"),
            L("orange", 0, "count", "peel, garnish"),
        ],
    ),
    dict(
        name="Bloody Mary Milk Punch",
        url=REDDIT,
        notes=notes(
            "Posted by u/DaiquiriDave123 on r/cocktails.",
            """\
1. Make a Bloody Mary to your own spec.
2. Pour it onto whole milk weighing 20% of the drink's weight.
3. Wait 30 min, then strain 2–3 times through a chinois or cheesecloth and a coffee filter.""",
        ),
        lines=[
            L("Bloody Mary", 0, "count", "your own spec"),
            L("milk", 0, "g", "whole; 20% of the drink's weight"),
        ],
    ),
    # ---------------- Historical ----------------
    dict(
        name="Mary Rockett's Milk Punch (1711)",
        url="https://www.jamesbeard.org/recipes/mary-rocketts-milk-punch",
        notes=notes(
            "David Wondrich's adaptation (James Beard Foundation). Makes 25 servings.",
            """\
1. Steep the lemon peels in the cognac for 48 h.
2. Add the sugar and lemon juice.
3. Stir in near-boiling milk and add the nutmeg.
4. Rest 1 h, then strain.
5. Thin with seltzer or hot water if needed.""",
        ),
        lines=[
            L("cognac", 4, "cup", "1 qt, VS or VSOP"),
            L("lemon", 2, "count", "peels only, minimal pith"),
            L("sugar", 1, "cup"),
            L("lemon juice", 3, "fl_oz"),
            L("milk", 2, "cup", "1 pint, whole"),
            L("nutmeg", 0.5, "count", "grated"),
        ],
    ),
    dict(
        name="Benjamin Franklin's Milk Punch (1763)",
        url="https://masshist.org/database/263",
        notes=notes(
            "Massachusetts Historical Society; quarter-scale.",
            """\
1. Steep the lemon zest in the brandy for 24 h, then strain.
2. Add the water, nutmeg, lemon juice and sugar.
3. Stir in boiling milk and rest 2 h.
4. Strain through a jelly bag or pillowcase.""",
        ),
        lines=[
            L("brandy", 6, "cup"),
            L("lemon", 11, "count", "zested"),
            L("lemon juice", 2, "cup"),
            L("water", 4, "cup", "spring water"),
            L("nutmeg", 1, "count", "grated"),
            L("sugar", 1.125, "cup", "½ lb"),
            L("milk", 3, "cup", "whole"),
        ],
    ),
    dict(
        name="Jerry Thomas English Milk Punch",
        url="https://atlasobscura.com/articles/clarified-milk-punch-recipe",
        notes=notes(
            "Adapted (Atlas Obscura). Makes 12–16 servings.",
            """\
1. Steep the lemon zest and spices in the spirits at least 3 h, then strain.
2. Add everything else but the milk.
3. Pour into warm milk.
4. Refrigerate overnight and filter 3–4 times.
5. Garnish with nutmeg if you like. Keeps up to 6 months refrigerated.""",
        ),
        lines=[
            L("cognac", 2, "cup"),
            L("rum", 2, "cup"),
            L("Batavia arrack", 0.5, "cup"),
            L("lemon", 6, "count", "juiced"),
            L("lemon", 2, "count", "zested"),
            L("pineapple", 1, "count", "juiced (or 500 ml juice)"),
            L("sugar", 2, "cup"),
            L("cloves", 6, "count", "whole"),
            L("coriander seeds", 20, "count"),
            L("cinnamon sticks", 1, "count"),
            L("green tea", 1, "cup", "strong, brewed"),
            L("water", 4, "cup", "1 qt, boiling"),
            L("milk", 4, "cup", "1 qt, whole, preferably not ultra-pasteurized"),
            L("nutmeg", 0, "count", "garnish, optional"),
        ],
    ),
    # ---------------- Tea, port and spice ----------------
    dict(
        name="Black Tea & Port Milk Punch",
        url="https://nick-fisher-8eg2.squarespace.com/home/milk-punch",
        notes=notes(
            "Cocktail Chemistry. About 8 servings.",
            """\
1. Mix everything except the milk.
2. Pour the mix into the milk, stir gently, and let it curdle for about an hour.
3. Strain through the curds twice, then through a coffee filter.
4. Chill.""",
            "Note: the source says ⅓ cup sugar, which doesn't match 85 g. 85 g is ⅓ cup + 4 tsp.",
        ),
        lines=[
            L("black tea", 2, "cup", "brewed"),
            L("Batavia arrack", 0.667, "cup"),
            L("ruby port", 0.667, "cup"),
            L("sugar", 85, "g", "⅓ cup + 4 tsp"),
            L("lemon juice", 0.333, "cup"),
            L("milk", 1, "cup", "whole"),
        ],
    ),
    dict(
        name="Alton Brown's Earl Grey Allspice Milk Punch",
        url="https://www.foodnetwork.com/recipes/alton-brown/clarified-milk-punch-7994227.amp",
        notes=notes(
            "Alton Brown (Food Network). Makes 1 qt. Also recommended in the r/cocktails thread.",
            """\
1. Steep the tea in the 208°F water for 3 min without squeezing the bags.
2. Add the rest (except the milk) and cool before pouring into the milk.
3. Rest 1 h, then strain until clear.
4. Keeps 2 months refrigerated.

Homemade allspice dram: steep ½ cup toasted, crushed allspice in 2½ cups navy-strength rum for 10 days, strain, and dissolve 200 g sugar into it over heat.""",
        ),
        lines=[
            L("Earl Grey tea bags", 8, "count"),
            L("water", 2.25, "cup", "at 208°F"),
            L("sugar", 85, "g"),
            L("ruby port", 1, "cup"),
            L("aged dark rum", 4, "fl_oz"),
            L("allspice dram", 2, "fl_oz"),
            L("lemon juice", 2, "fl_oz"),
            L("milk", 1, "cup", "whole"),
        ],
    ),
    dict(
        name="Rye & Pedro Ximénez Milk Punch",
        url="https://saveur.com/recipes/clarified-milk-punch",
        notes=notes(
            "Saveur. Serves 12–15.",
            """\
1. Mix everything except the milk.
2. Pour the mix into the milk and stir gently.
3. Rest 2 h at room temperature, then 8–24 h refrigerated.
4. Strain through cheesecloth or a coffee filter, pouring the cloudy first runnings back through the curds until clear.""",
        ),
        lines=[
            L("rye whiskey", 1.5, "cup"),
            L("Pedro Ximénez sherry", 1, "cup"),
            L("allspice dram", 0.25, "cup"),
            L("pineapple juice", 1, "cup"),
            L("lime juice", 0.75, "cup"),
            L("Angostura bitters", 2, "tbsp"),
            L("tiki bitters", 0.25, "cup"),
            L("milk", 0.875, "cup", "whole; ¾ cup + 2 Tbsp"),
        ],
    ),
    dict(
        name="Arnold Palmer Milk Punch",
        url="https://punchdrink.com/recipes/arnold-palmer-milk-punch/",
        notes=notes(
            "Kyle Davidson (Punch).",
            """\
Earl Grey: 3.5 g tea to 240 ml boiling water, steeped 10 min.

1. Muddle the orange peel with the sugar and rest 15 min.
2. Combine everything, refrigerate overnight.
3. Filter at least twice.""",
        ),
        lines=[
            L("vodka", 620, "g"),
            L("lemon juice", 320, "g"),
            L("sugar", 200, "g"),
            L("orange peel", 10, "g", "fresh"),
            L("Earl Grey tea", 200, "g", "brewed: 3.5 g tea / 240 ml water, 10 min"),
            L("Italicus", 75, "g"),
            L("water", 40, "g"),
            L("Angostura bitters", 1, "dash"),
            L("milk", 150, "g", "cold, whole"),
        ],
    ),
    dict(
        name="Vodka, Tea & Citrus Milk Punch",
        url="https://www.diffordsguide.com/en-au/cocktails/recipe/4789/clarified-vodka-milk-punch",
        notes=notes(
            "Difford's Guide. Base makes about 12 drinks.",
            """\
1. Infuse everything but the milk for 12 h.
2. Pour into the milk to curdle, chill at least 2–3 h, then strain.
3. To serve: stir 50 ml base, 50 ml vodka and 7.5 ml 2:1 sugar syrup over ice. Garnish with a lemon twist.""",
        ),
        lines=[
            L("breakfast tea", 200, "ml", "brewed, cold"),
            L("lemon juice", 200, "ml"),
            L("orange juice", 200, "ml"),
            L("lemon", 1, "count", "peel"),
            L("orange", 1, "count", "peel"),
            L("vodka", 60, "ml", "plus 50 ml per drink to serve"),
            L("rich simple syrup", 30, "ml", "2:1, plus 7.5 ml per drink to serve"),
            L("milk", 200, "ml", "whole"),
        ],
    ),
    dict(
        name="Earl Grey, Port & Dark Rum Milk Punch",
        url=LTK,
        notes=notes(
            "LoveToKnow (No. 1). Serves 8–10.",
            extra="Garnish with lemon peel and nutmeg. Milk is scalded.",
        ),
        lines=[
            L("Earl Grey tea", 2, "cup", "brewed"),
            L("simple syrup", 1, "cup"),
            L("ruby port", 0.75, "cup"),
            L("lemon juice", 0.75, "cup"),
            L("dark rum", 0.5, "cup"),
            L("allspice dram", 4, "fl_oz"),
            L("milk", 1, "cup", "whole, scalded"),
            L("lemon", 0, "count", "peel, garnish"),
            L("nutmeg", 0, "count", "garnish"),
        ],
    ),
    dict(
        name="Black Tea, Light Rum & Port Milk Punch",
        url=LTK,
        notes=notes(
            "LoveToKnow (No. 3). Serves 8.",
            extra="Garnish with mint. Milk is scalded.",
        ),
        lines=[
            L("black tea", 2, "cup", "brewed"),
            L("light rum", 1, "cup"),
            L("ruby port", 0.5, "cup"),
            L("sugar", 0.5, "cup"),
            L("lemon juice", 0.5, "cup"),
            L("milk", 1, "cup", "whole, scalded"),
            L("mint", 0, "count", "garnish"),
        ],
    ),
    dict(
        name="Earl Grey Lemon Milk Punch",
        url=LTK,
        notes=notes(
            "LoveToKnow (No. 2). Serves about 4.",
            extra="Caution: as published, ¾ cup lemon juice against 2 Tbsp syrup looks very sour. Taste before clarifying. Garnish with orange wheels. Milk is scalded.",
        ),
        lines=[
            L("Earl Grey tea", 1, "cup", "brewed"),
            L("lemon juice", 0.75, "cup"),
            L("vodka", 0.25, "cup"),
            L("rum", 0.25, "cup"),
            L("simple syrup", 2, "tbsp"),
            L("milk", 0.5, "cup", "whole, scalded"),
            L("orange", 0, "count", "wheels, garnish"),
        ],
    ),
    # ---------------- Tropical and rum ----------------
    dict(
        name="Piña Colada Milk Punch",
        url="https://punchdrink.com/recipes/pina-colada-milk-punch/",
        notes=notes(
            "Punch. Serves 8–10.",
            """\
1. Mix everything except the milk.
2. Add warm (not boiled) milk to the mix.
3. Rest 15 min, then strain until clear.
4. Chill. Garnish with pineapple and a cherry.""",
        ),
        lines=[
            L("aged rum", 14, "fl_oz"),
            L("coconut water", 8, "fl_oz"),
            L("Velvet Falernum", 4, "fl_oz"),
            L("pineapple juice", 4, "fl_oz"),
            L("lime juice", 3, "fl_oz"),
            L("demerara syrup", 1, "fl_oz", "1:1"),
            L("milk", 6, "fl_oz", "warm"),
            L("pineapple", 0, "count", "garnish"),
            L("cocktail cherry", 0, "count", "garnish"),
        ],
    ),
    dict(
        name="Clarified Pineapple Daiquiri",
        url="https://punchdrink.com/recipes/clarified-pineapple-daiquiri/",
        notes=notes(
            "Kern Rodriguez (Punch). Serves 8–9.",
            """\
Acid-adjusted pineapple juice: 200 ml pineapple juice + 6.4 g citric acid + 4 g malic acid.

1. Combine everything and rest 8 h.
2. Strain through rinsed coffee filters.""",
            "CHECK BEFORE MAKING: the yogurt/kefir volume (4 qt) is as retrieved, but 4 qt against about 28 oz of cocktail looks wrong.",
        ),
        lines=[
            L("Jamaican rum", 12.75, "fl_oz"),
            L("unaged rum", 4.25, "fl_oz"),
            L("pineapple juice", 6.375, "fl_oz", "acid-adjusted (200 ml juice, 6.4 g citric, 4 g malic)"),
            L("citric acid", 6.4, "g", "per 200 ml pineapple juice"),
            L("malic acid", 4, "g", "per 200 ml pineapple juice"),
            L("lime juice", 4.25, "fl_oz"),
            L("whole-milk yogurt", 8, "cup", "half of 4 qt 1:1 yogurt/kefir; volume looks wrong, check"),
            L("plain kefir", 8, "cup", "half of 4 qt 1:1 yogurt/kefir; volume looks wrong, check"),
        ],
    ),
    dict(
        name="Rum, Brandy & Pineapple Milk Punch",
        url=LTK,
        notes=notes(
            "LoveToKnow. Serves about 8.",
            """\
1. Mix everything except the milk.
2. Pour the mix into the scalded milk, stir gently, and let it curdle for 90 min.
3. Strain through cheesecloth or a coffee filter. Pour the cloudy first runnings back through the curds until clear.
4. Chill.""",
        ),
        lines=[
            L("rum", 8, "fl_oz"),
            L("brandy", 4, "fl_oz"),
            L("pineapple juice", 8, "fl_oz"),
            L("lemon juice", 4, "fl_oz"),
            L("simple syrup", 3, "fl_oz"),
            L("milk", 4, "fl_oz", "whole, scalded"),
        ],
    ),
    dict(
        name="Coconut Rum Piña Colada Milk Punch",
        url=LTK,
        notes=notes(
            "LoveToKnow. Serves about 4.",
            extra="Garnish with lime wheels. Milk is scalded.",
        ),
        lines=[
            L("coconut rum", 1.5, "fl_oz"),
            L("aged rum", 2, "fl_oz"),
            L("falernum", 2, "fl_oz"),
            L("pineapple juice", 4, "fl_oz"),
            L("coconut water", 4, "fl_oz"),
            L("lime juice", 1.5, "fl_oz"),
            L("demerara syrup", 0.5, "fl_oz"),
            L("milk", 4, "fl_oz", "whole, scalded"),
            L("lime", 0, "count", "wheels, garnish"),
        ],
    ),
    dict(
        name="Oleo Saccharum Rum & Brandy Milk Punch",
        url=LTK,
        notes=notes(
            "LoveToKnow. Serves about 8.",
            extra="Oleo saccharum: muddle the zest of 2 lemons with 4 oz sugar, rest 3–24 h, strain.\n\nNote: the published milk volume (4 cups) is far higher than the usual 4:1 punch-to-milk starting point. Garnish with lemon wheels. Milk is scalded.",
        ),
        lines=[
            L("dark aged rum", 2, "cup"),
            L("brandy", 1, "cup"),
            L("lemon juice", 0.75, "cup"),
            L("simple syrup", 0.75, "cup"),
            L("lemon", 2, "count", "zested, for oleo saccharum"),
            L("sugar", 4, "oz", "for oleo saccharum"),
            L("milk", 4, "cup", "whole, scalded"),
            L("lemon", 0, "count", "wheels, garnish"),
        ],
    ),
    # ---------------- Aquavit, gin and tequila ----------------
    dict(
        name="Nordic Honey Punch",
        url="https://punchdrink.com/recipes/nordic-honey-punch/",
        notes=notes(
            "Alex Anderson (Punch). Serves 5.",
            """\
1. Whisk the vermouth, Gran Classico and honey syrup in a pitcher.
2. Boil the milk, take off the heat, add the lemon juice, and wait 5 min.
3. Add the aquavit to the milk.
4. Strain into the vermouth mix, then strain again, finishing through a doubled coffee filter.
5. Garnish with dill.""",
        ),
        lines=[
            L("aquavit", 8, "fl_oz"),
            L("bianco vermouth", 4, "fl_oz"),
            L("Gran Classico", 2, "fl_oz"),
            L("honey syrup", 2, "fl_oz", "2:1"),
            L("lemon juice", 2, "fl_oz"),
            L("milk", 8, "fl_oz", "whole"),
            L("dill", 0, "count", "garnish"),
        ],
    ),
    dict(
        name="Gin & Orange Milk Punch",
        url=LTK,
        notes=notes(
            "LoveToKnow. Serves about 4.",
            extra="Garnish with lemon slices. Milk is scalded.",
        ),
        lines=[
            L("gin", 8, "fl_oz"),
            L("orange liqueur", 2, "fl_oz"),
            L("lemon juice", 4, "fl_oz"),
            L("orange juice", 2, "fl_oz"),
            L("simple syrup", 4, "fl_oz"),
            L("milk", 6, "fl_oz", "whole, scalded"),
            L("lemon", 0, "count", "slices, garnish"),
        ],
    ),
    dict(
        name="Paloma Milk Punch",
        url=LTK,
        notes=notes(
            "LoveToKnow. Serves about 5.",
            """\
1. Mix everything except the milk and soda.
2. Pour the mix into the scalded milk and stir gently.
3. Rest 6–12 h, refrigerating after the first hour.
4. Filter three times.
5. Serve topped with grapefruit soda (or grapefruit club soda) and a lime wedge.

Alternate version: Paloma Milk Punch (Aaron Deary, R&D, Philadelphia; posted by u/JDeane_mk5)
https://www.reddit.com/r/cocktails/comments/z025qz/your_best_clarified_milk_punch_recipes/
About 30 oz.

- 6 oz blanco tequila
- 3 oz Giffard pamplemousse liqueur
- 2 oz Ancho Reyes Verde
- 8 oz tarragon and hoja santa tea (strength not given)
- 4 oz grapefruit juice
- 4 oz lime juice
- 4 oz coconut milk
- Spice blend of anise, cinnamon, clove, cardamom and Sichuan peppercorn, about 10 g each (amount to use is unclear)
- Club soda to serve

Toast the spices and steep in the tequila and liqueurs 2 h, then strain. Add tea. Slowly add the coconut milk and citrus, held in separate bowls, to that mixture. Refrigerate a few hours and strain until clear. Serve 3–4 oz over ice, topped with soda.""",
        ),
        lines=[
            L("blanco tequila", 8, "fl_oz"),
            L("pink grapefruit juice", 8, "fl_oz"),
            L("lime juice", 4, "fl_oz"),
            L("agave syrup", 2, "fl_oz", "or honey syrup"),
            L("milk", 6, "fl_oz", "whole, scalded"),
            L("grapefruit soda", 0, "count", "to top"),
            L("lime", 0, "count", "wedges, garnish"),
        ],
    ),
]

# Aisle for ingredients this script creates (existing ingredients are left alone).
PRODUCE = {"lemon", "lime", "orange", "pineapple", "strawberries", "mint", "dill", "lemon zest", "orange peel"}
DAIRY = {"milk", "whole-milk yogurt", "plain kefir"}
MIXERS = {"club soda", "grapefruit soda", "coconut water", "coconut milk", "grapefruit juice", "pink grapefruit juice",
          "orange juice", "pineapple juice", "lemon juice", "lime juice"}
PANTRY = {"sugar", "demerara sugar", "water", "salt", "honey", "nutmeg", "anise", "cinnamon", "cloves", "cardamom",
          "Sichuan peppercorn", "star anise", "cinnamon sticks", "coriander seeds", "citric acid", "malic acid",
          "Fruity Pebbles cereal", "green tea", "black tea", "Earl Grey tea", "Earl Grey tea bags", "breakfast tea",
          "tarragon and hoja santa tea", "simple syrup", "rich simple syrup", "demerara syrup", "honey syrup",
          "agave syrup", "cocktail cherry", "Bloody Mary"}


def aisle_for(name):
    if name in PRODUCE:
        return "Produce"
    if name in DAIRY:
        return "Dairy"
    if name in MIXERS or name in PANTRY:
        return "Dry goods"
    return "Liquor"


# Likely on hand; excluded from the buy list.
STAPLES = {"honey", "cinnamon sticks", "cloves", "simple syrup"}


assert len(RECIPES) == 25, len(RECIPES)

SQLModel.metadata.create_all(engine)
with Session(engine) as s:
    before = {i.name for i in s.exec(select(Ingredient)).all()}
    for rec in RECIPES:
        r = upsert_recipe_with_lines(s, rec["name"], rec["url"], rec["notes"], CATEGORY, rec["lines"])
        print(f"Saved: {r.name} ({len(rec['lines'])} lines)")

    # Set aisle / preferred unit on ingredients created by this run
    first_unit = {}
    for rec in RECIPES:
        for ln in rec["lines"]:
            if ln["quantity"]:
                first_unit.setdefault(ln["ingredient"], ln["unit"])
    new = [i for i in s.exec(select(Ingredient)).all() if i.name not in before]
    for ing in new:
        ing.default_aisle = aisle_for(ing.name)
        ing.preferred_unit = first_unit.get(ing.name, "count")
        s.add(ing)
    for ing in s.exec(select(Ingredient).where(Ingredient.name.in_(STAPLES))).all():
        ing.is_staple = True
        s.add(ing)
    s.commit()
    print(f"\nCreated {len(new)} new ingredients.")

print("Done.")
