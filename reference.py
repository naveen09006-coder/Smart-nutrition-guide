"""USDA FNDDS reference foods: extra nutrients, household portions and a searchable food library.
Reference foods can be logged but are never used in meal plans or suggestions."""
import gzip, json, re
from pathlib import Path

PATH = Path(__file__).parent / "reference" / "fndds.json.gz"
CORE = ("kcal", "protein", "carb", "fat", "fiber", "iron", "calcium")
EXTRA = ("sodium", "potassium", "phosphorus", "sugar", "satfat", "cholesterol", "vitc", "folate", "b12")
FIELDS = list(CORE + EXTRA + ("alcohol",))

# Built-in dish -> (FNDDS food code, kind). "plain": same single food. "recipe": a USDA recipe that may differ
# a lot from the Indian preparation (especially salt and oil). Built-in main values are NOT replaced.
# A dietitian should review this list (see compare_foods.py).
MATCHES = {
 "banana": (63107010,"plain"), "guava": (63125010,"plain"), "papaya": (63133010,"plain"), "apple": (63101000,"plain"),
 "mango": (63129010,"plain"), "orange": (61119010,"plain"), "pomegranate": (63145010,"plain"), "watermelon": (63149010,"plain"),
 "grapes": (63123000,"plain"), "pineapple": (63141010,"plain"), "dates": (62110100,"plain"), "coconut water": (42403010,"plain"),
 "milk": (11111000,"plain"), "buttermilk": (11115300,"recipe"), "curd": (11411100,"plain"), "paneer": (14110050,"plain"),
 "boiled egg": (31103010,"plain"), "cooked rice": (56205008,"recipe"), "peanuts": (42111040,"plain"), "almonds": (42101000,"plain"),
 "white bread": (51101000,"recipe"), "chapati": (51300175,"recipe"), "idli": (55702000,"recipe"), "plain dosa": (55702100,"recipe"),
 "upma": (58174000,"recipe"), "sambar": (41311020,"recipe"), "dal (cooked)": (41305050,"recipe"), "samosa": (58124500,"recipe"),
 "papad": (41311000,"recipe"), "chicken curry": (27146150,"recipe"), "fish curry": (27150320,"recipe"),
}
FRUIT_CATEGORIES = {"Apples","Bananas","Grapes","Melons","Citrus fruits","Mango and papaya","Pineapple","Strawberries",
                    "Blueberries and other berries","Peaches and nectarines","Pears","Other fruits and fruit salads"}

FOODS, BY_CODE, SOURCE = {}, {}, ""
if PATH.exists():
    with gzip.open(PATH, "rt", encoding="utf-8") as f: _d = json.load(f)
    SOURCE = _d["source"]
    for code, name, alt, cat, vals, usual, portions in _d["foods"]:
        item = {"code": code, "name": name.lower(), "alt": alt.lower(), "category": cat,
                **dict(zip(_d["fields"], vals)), "serving_g": usual, "portions": portions}
        BY_CODE[code] = item

def index(builtin_names):
    """Key reference foods by name; ones that clash with an app food get a ' (usda)' suffix."""
    FOODS.clear()
    for item in BY_CODE.values():
        key = item["name"] + (" (usda)" if item["name"] in builtin_names else "")
        FOODS[key] = item

def match(name):
    m = MATCHES.get(name)
    return (BY_CODE.get(m[0]), m[1]) if m else (None, None)

def _words(text): return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in re.findall(r"[a-z0-9%]+", text.lower())]

def search(q, limit=25):
    words = _words(q)
    if not words: return []
    found = []
    for key, it in FOODS.items():
        hay = key + " " + it["alt"]
        if all(w in hay for w in words):
            tokens = _words(key)
            rank = (not all(w in tokens for w in words), not key.startswith(words[0]),
                    not all(w in key for w in words), not (" raw" in key or "nfs" in key), len(key))
            found.append((rank, key))
    return [k for _, k in sorted(found)[:limit]]

def is_fruit(item): return item["category"] in FRUIT_CATEGORIES and ", raw" in item["name"]

# ---------- warnings for reference foods (keyword based, deliberately cautious) ----------
ALLERGY_WORDS = {
 ("milk","dairy","lactose"): "milk cheese paneer yogurt butter buttermilk cream ghee whey lassi custard pudding",
 ("egg",): "egg eggs omelet omelette mayonnaise meringue custard quiche",
 ("peanut","groundnut"): "peanut peanuts",
 ("nut","tree nut"): "almond almonds cashew cashews walnut walnuts pecan pecans pistachio pistachios hazelnut hazelnuts macadamia nut nuts peanut peanuts",
 ("fish",): "fish salmon tuna cod sardine sardines anchovy anchovies mackerel trout tilapia catfish",
 ("shellfish","prawn","shrimp","crab"): "shellfish shrimp prawn prawns crab lobster clam clams oyster oysters mussel mussels scallop scallops",
 ("soy","soya"): "soy soya tofu edamame miso tempeh",
 ("gluten","wheat"): "wheat bread pasta noodle noodles cake cookie cookies cracker crackers biscuit roll bun barley rye chappatti roti naan paratha samosa pizza sandwich burger doughnut pastry pie pancake waffle",
 ("sesame",): "sesame tahini hummus",
}

def allergy_hit(item, allergies):
    text = " ".join((item["name"], item["alt"], item["category"].lower()))
    tokens = set(re.findall(r"[a-z]+", text))
    for raw in allergies:
        a = raw.strip().lower()
        if not a: continue
        forms = {a, a[:-1] if a.endswith("s") else a}
        if any(f in text for f in forms): return True
        if any(forms & set(keys) and tokens & set(words.split()) for keys, words in ALLERGY_WORDS.items()): return True
    return False

# built-in guide food -> words that identify a similar reference food
SIMILAR = {"banana": r"bananas?", "orange": r"oranges?", "mango": r"mango(es)?", "grapes": r"grapes?", "dates": r"dates?",
 "papaya": r"papaya", "pineapple": r"pineapple", "sapota": r"sapodilla", "jackfruit": r"jackfruit", "watermelon": r"watermelon",
 "coconut water": r"coconut water", "spinach sabzi": r"spinach|palak", "milk": r"milk", "paneer": r"paneer|cheese",
 "curd": r"yogurt", "rajma curry": r"kidney beans", "almonds": r"almonds?", "peanuts": r"peanuts?", "cooked rice": r"rice, white",
 "mango pickle": r"pickle[ds]?", "papad": r"papad", "samosa": r"samosa", "gulab jamun": r"gulab", "jalebi": r"jalebi",
 "white bread": r"bread, white"}
SWEET_CATEGORIES = {"Soft drinks","Fruit drinks","Sport and energy drinks","Candy containing chocolate","Candy not containing chocolate",
 "Cakes and pies","Cookies and brownies","Doughnuts, sweet rolls, pastries","Ice cream and frozen dairy desserts",
 "Jams, syrups, toppings","Sugars and honey","Pudding"}
ALCOHOL_CATEGORIES = {"Beer","Wine","Liquor and cocktails"}
# FDA guide: 20% or more of the Daily Value is "high" (sodium DV 2300 mg, saturated fat DV 20 g). Applied to the amount eaten.
HIGH_SODIUM_MG, HIGH_SATFAT_G = 460, 4.0

def warnings(item, conditions, grams, guide):
    out, name = [], item["name"]
    add = lambda level, msg: out.append({"level": level, "msg": f"{name}: {msg}"})
    sodium, satfat = item["sodium"]*grams/100, item["satfat"]*grams/100
    for c in conditions:
        g = guide.get(c, {})
        for level, key in (("AVOID", "avoid"), ("LIMIT", "limit")):
            for food in g.get(key, []):
                if food in SIMILAR and re.search(rf"\b({SIMILAR[food]})\b", name):
                    add(level, f"similar to '{food}' on the {level} list for {c}. {g['why']}")
        if c in ("diabetes", "pcos") and item["category"] in SWEET_CATEGORIES and "sugar-free" not in name:
            add("LIMIT", f"sweet food or drink; limit with {c}.")
        if c == "pregnancy" and (item["alcohol"] > 0.5 or item["category"] in ALCOHOL_CATEGORIES):
            add("AVOID", "contains alcohol; avoid in pregnancy.")
    if set(conditions) & {"hypertension", "kidney"} and sodium >= HIGH_SODIUM_MG:
        add("LIMIT", f"high sodium (about {round(sodium)} mg in this amount).")
    if "cholesterol" in conditions and satfat >= HIGH_SATFAT_G:
        add("LIMIT", f"high saturated fat (about {satfat:.1f} g in this amount).")
    return out
