"""Food-group variety based on FAO's Minimum Dietary Diversity for Women (MDD-W): 10 groups, goal of 5 or more,
a group counts from 15 g a day. The dish-to-group list below is this app's approximation: have a dietitian review it.
MDD-W was designed to describe populations of non-pregnant women aged 15-49, not to assess one person."""
GROUPS = {"grain": "Grains, white roots, tubers and plantains", "pulse": "Pulses (beans, peas, lentils)", "nut": "Nuts and seeds",
  "dairy": "Milk and milk products", "flesh": "Meat, poultry and fish", "egg": "Eggs", "leafy": "Dark green leafy vegetables",
  "vita": "Other vitamin A-rich fruits and vegetables", "veg": "Other vegetables", "fruit": "Other fruits"}
TARGET, MIN_GRAMS = 5, 15

_BY_GROUPS = {   # groups a usual serving of the dish supplies in more than a trivial amount ("" = counts for none)
 "grain": "upma|poha|oats porridge|chapati|cooked rice|ragi mudde|jowar roti|bajra roti|makki roti|puttu|appam|thepla|white bread|samosa|boiled corn",
 "grain pulse": "idli|plain dosa|bisi bele bath",
 "grain dairy": "curd rice",
 "pulse": "moong dal chilla|dal (cooked)|rajma curry|roasted chana|sprouts salad|dhokla|pesarattu|chana masala|soya chunks curry|green gram sundal|chickpea salad",
 "pulse veg": "sambar|tomato pappu", "pulse leafy": "palak dal|gongura dal",
 "veg": "mixed veg curry|bhindi sabzi|brinjal curry|cabbage poriyal|beans poriyal|bottle gourd curry|mushroom curry|vegetable soup",
 "leafy": "spinach sabzi", "dairy": "paneer|curd|milk|buttermilk|kadhi", "dairy veg": "vegetable raita",
 "egg": "boiled egg|egg curry", "flesh": "chicken curry|fish curry", "nut": "peanuts|almonds", "vita": "mango|papaya",
 "fruit": "banana|guava|apple|orange|pomegranate|watermelon|grapes|sapota|amla|pineapple|jackfruit|dates",
 "": "coconut water|mango pickle|papad|gulab jamun|jalebi",
}
DISHES = {name: tuple(groups.split()) for groups, names in _BY_GROUPS.items() for name in names.split("|")}

# USDA reference foods: only categories that are clearly one food group. Everything else stays unclassified.
_CATEGORIES = {
 "grain": "Rice;Pasta, noodles, cooked grains;Yeast breads;Rolls and buns;Tortillas;Oatmeal;Grits and other cooked cereals;White potatoes, baked or boiled",
 "pulse": "Beans, peas, legumes", "nut": "Nuts and seeds",
 "dairy": "Milk, whole;Milk, reduced fat;Milk, lowfat;Milk, nonfat;Cheese;Yogurt, regular;Yogurt, Greek",
 "flesh": "Beef, excludes ground;Ground beef;Pork;Lamb, goat, game;Chicken, whole pieces;Turkey, duck, other poultry;Fish;Shellfish;Liver and organ meats",
 "egg": "Eggs and omelets", "leafy": "Spinach;Other dark green vegetables", "vita": "Carrots;Mango and papaya",
 "veg": "Tomatoes;Onions;Cabbage;String beans",
 "fruit": "Apples;Bananas;Grapes;Melons;Citrus fruits;Pineapple;Strawberries;Blueberries and other berries;Peaches and nectarines;Pears;Dried fruits;Other fruits and fruit salads",
}
CATEGORY = {c: g for g, cats in _CATEGORIES.items() for c in cats.split(";")}

def groups_for(name, reference_item=None):
    """Tuple of groups, () if the food counts for none, or None if the app cannot classify it."""
    if reference_item is None: return DISHES.get(name)
    g = CATEGORY.get(reference_item["category"])
    if not g: return None
    if g == "fruit" and any(w in reference_item["name"] for w in ("cantaloupe", "apricot")): g = "vita"
    return (g,)
