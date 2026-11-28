#!/usr/bin/env python3
"""One-time script to clean up recipe instruction text in the database."""
import os, sys
from pathlib import Path
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from sqlmodel import Session, select
from core.db import init_engine
from core.schema import Recipe

engine = init_engine()  # DATABASE_URL env var, else .streamlit/secrets.toml, else local SQLite
print(f"Database: {engine.url.render_as_string(hide_password=True)}")

NOTES = {
"Lasagna": """\
Make the bolognese sauce:
1. Cook 4 ounces diced pancetta in a Dutch oven over medium heat, stirring occasionally, until the fat is rendered and the pancetta is lightly browned, 6–8 minutes. Stir in 1 finely diced yellow onion, 1 finely diced carrot, 1 finely diced celery stalk, and 3 minced garlic cloves. Cook until softened, 5–8 minutes. If the pan begins to dry out, add up to 1 tablespoon olive oil.
2. Add 1 pound lean ground beef, season with 1 teaspoon kosher salt and 1/4 teaspoon black pepper. Cook, breaking up the beef, until cooked through, 5–6 minutes.
3. Stir in 2 tablespoons tomato paste and cook until darkened, 2–3 minutes. Add 1/2 cup dry white wine and cook until almost evaporated, 2–3 minutes. Stir in 1 (28-oz) can crushed tomatoes and 1 (15-oz) can tomato sauce; bring to a simmer.
4. Reduce heat and simmer until slightly thickened and flavors meld, about 30 minutes. Season with salt as needed. While simmering, soak the noodles and make the béchamel.

Soak the noodles and make the béchamel sauce:
1. Heat oven to 350°F. Arrange 15 dried lasagna noodles in a 9x13-inch baking dish. Cover with very hot tap water and soak 20 minutes, separating any stuck noodles.
2. Melt 4 tablespoons unsalted butter in a medium saucepan over medium heat. Whisk in 1/4 cup flour and cook until bubbling and slightly dry, about 2 minutes. Gradually whisk in 2 cups room-temperature whole milk until smooth. Bring to a boil over medium-high heat.
3. Reduce to a simmer and cook, stirring, until thickened, about 2 minutes. Season with 1 teaspoon kosher salt and 1/8 teaspoon ground nutmeg. Remove from heat.

Assemble and bake:
1. Drain the noodles and wipe the baking dish dry.
2. Spread 1/2 cup bolognese in the dish. Layer 5 noodles on top, breaking to fit.
3. Spread ~2 1/2 cups bolognese over the noodles, then 3/4 cup béchamel on top. Sprinkle with 1/4 of the Parmesan (about 1/3 cup freshly grated).
4. Repeat: noodles, bolognese, béchamel, Parmesan. Top with the remaining 5 noodles. Stir the remaining bolognese and béchamel together and spread over the top. Sprinkle with remaining Parmesan.
5. Bake uncovered until the sauce is bubbling, about 30 minutes. Broil until lightly browned in spots, 2–3 minutes. Cool at least 15 minutes before serving.\
""",

"Spaghetti & Meatballs": """\
1. Preheat the oven to 350°F with a rack in the middle position.
2. In a large bowl, whisk together the egg, basil, parsley, oregano, salt, pepper, garlic, and water. Add the meat, breadcrumbs, and cheese; mix until just combined. Do not overwork.
3. Roll into golf ball-sized meatballs and place on an ungreased baking sheet. Bake 10 minutes, flip with a spatula, then bake another 10 minutes until browned and almost cooked through.
4. Bring the marinara to a simmer in a large skillet; taste and adjust seasoning. Add the meatballs, cover loosely, and simmer 10 minutes until cooked through. Keep warm.
5. Cook spaghetti in a large pot of well-salted boiling water until al dente. Drain and toss with sauce and meatballs. Serve topped with fresh basil and extra grated cheese.

Note: Meatballs can be frozen in their sauce for up to 3 months. Thaw overnight in the refrigerator and reheat on the stovetop.\
""",

"Tacos": """\
1. In a medium bowl, mash the beef with the baking soda and salt. Let sit for at least 15 minutes (up to 1 hour).
2. Heat oil in a large nonstick skillet over medium heat. Add the onion and cook, stirring, until softened, about 4 minutes. Add garlic and cook 1 minute more. Do not brown.
3. Add the beef, chili powder, cumin, coriander, paprika, oregano, and cayenne. Cook, breaking up the meat, until no longer pink, about 5 minutes.
4. Add the tomato sauce, water, sugar, and lime juice; bring to a simmer. Reduce heat to medium-low and cook, uncovered and stirring frequently, until the liquid reduces and thickens (should not be completely dry), 10–15 minutes. Taste and adjust seasonings.
5. Divide filling evenly among taco shells. Serve immediately with toppings on the side.

Note: Taco meat keeps refrigerated for up to 3 days, or frozen for up to 3 months. Reheat in a skillet over medium heat with a splash of water if needed.\
""",

"Hamburger": """\
1. In a mixing bowl, combine beef, onion, and Worcestershire sauce. Mix just until combined — do not overwork.
2. Shape into 4 patties, about 3/4-inch thick. Press a shallow indent into the center of each with your thumb to prevent puffing while cooking.
3. Refrigerate for at least 20 minutes before cooking.
4. Preheat the grill to medium heat. Season the outside of the patties with salt, pepper, or burger seasoning.
5. Grill 4–6 minutes per side, or until internal temperature reaches 160°F.
6. Rest 5 minutes before serving on toasted buns.\
""",

"Salmon": """\
1. Take salmon out of the fridge 30 minutes before cooking. Pat dry and season both sides with salt and pepper.
2. Heat oil in a large nonstick skillet over medium-high heat. Add salmon presentation-side down and cook for 3 minutes until golden.
3. Flip and cook the other side for 1 minute, then add the butter and garlic.
4. Once the butter is melted and foaming, immediately begin basting: tilt the pan so the butter pools on one side and spoon it continuously over the salmon for 1 1/2 minutes.
5. Remove from heat. The internal temperature should read 122°F (50°C) for medium-rare. Transfer to a plate and rest 3 minutes — it will rise to about 127°F (53°C).
6. Add lemon juice to the butter in the pan. Spoon over the salmon and garnish with parsley.\
""",

"Mashed Potatoes": """\
1. Peel and quarter the potatoes. Place in a pot of cold salted water with the garlic cloves (if using).
2. Bring to a boil and cook uncovered for 15 minutes, or until fork-tender. Drain well.
3. Warm the milk on the stovetop or in the microwave.
4. Add butter to the hot potatoes and begin mashing. Pour in the warm milk a little at a time, mashing to your desired consistency.
5. Season generously with salt and pepper. Serve hot.\
""",
}

with Session(engine) as s:
    for name, notes in NOTES.items():
        r = s.exec(select(Recipe).where(Recipe.name == name)).first()
        if r:
            r.notes = notes
            s.add(r)
            print(f"Updated: {name}")
        else:
            print(f"Not found: {name}")
    s.commit()

print("\nDone.")
