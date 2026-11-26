"""NutriScan backend: accounts, targets, food DB, photo analysis, tracker, recommender, meal planner.
Run: uvicorn main:app --reload   then open http://127.0.0.1:8000
Food values are APPROXIMATE per 100 g (IFCT-2017 style). Replace with full IFCT/USDA import for production.
Not medical advice."""
import base64, csv, hmac, io, json, difflib, logging, math, os, uuid, datetime as dt
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends, Header, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import auth, complete, db, diversity, ml, reference, vision

BASE = Path(__file__).parent
TZ = ZoneInfo(os.getenv("APP_TZ", "Asia/Kolkata"))
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
MAX_UPLOAD = 8 * 1024 * 1024
PHOTO_LIMIT = int(os.getenv("PHOTO_LIMIT", "3000"))   # stored user photos (about 80 KB each in the database)
FOODS_CSV = db.DATA_DIR / "foods.csv"
app = FastAPI(title="NutriScan")
db.init()
me = Depends(auth.current_user)

# name: (kcal, protein, carb, fat, fiber, iron_mg, calcium_mg, serving_g, veg_type, meals)
# veg_type: veg | egg | nonveg ; meals: b=breakfast l=lunch s=snack d=dinner
F = {
 "idli": (130,3.9,26,0.4,1,0.7,15,120,"veg","b"), "plain dosa": (168,3.9,29,3.7,1.2,1,20,100,"veg","bd"),
 "moong dal chilla": (170,10,22,4.5,4,2.5,40,100,"veg","bds"), "upma": (150,3.5,24,4.5,2,1,15,200,"veg","b"),
 "poha": (130,2.6,25,2.5,1.5,2.5,10,150,"veg","bs"), "oats porridge": (70,2.5,12,1.5,1.7,0.9,80,250,"veg","b"),
 "chapati": (300,9,55,4,4,3.5,40,40,"veg","ld"), "cooked rice": (130,2.7,28,0.3,0.4,0.2,10,150,"veg","l"),
 "dal (cooked)": (105,6.5,15,2,3,1.8,30,150,"veg","ld"), "rajma curry": (120,7,17,2.5,5,2,50,150,"veg","ld"),
 "sambar": (60,3,9,1.5,2.5,1.2,40,150,"veg","bl"), "mixed veg curry": (90,2.5,10,4.5,3,1,35,150,"veg","ld"),
 "spinach sabzi": (70,3,5,4,2.5,3.5,120,120,"veg","ld"), "paneer": (265,18,1.2,20,0,0.2,480,50,"veg","ld"),
 "curd": (60,3.5,4.5,3.3,0,0.1,120,150,"veg","bls"), "milk": (60,3.2,4.6,3.5,0,0.1,120,200,"veg","bs"),
 "boiled egg": (155,13,1.1,11,0,1.8,50,50,"egg","bs"), "chicken curry": (150,16,4,8,1,1.5,25,150,"nonveg","ld"),
 "fish curry": (130,17,3,5,0.8,1.2,60,150,"nonveg","ld"), "roasted chana": (365,20,58,5,17,5,190,30,"veg","s"),
 "sprouts salad": (90,7,14,0.6,4,2,30,100,"veg","s"), "peanuts": (567,26,16,49,8.5,2.1,90,25,"veg","s"),
 "almonds": (580,21,20,50,12,3.7,260,20,"veg","s"), "banana": (90,1.1,23,0.3,1.8,0.4,6,100,"veg","s"),
 "guava": (50,0.9,11,0.3,5,0.3,10,100,"veg","s"), "papaya": (32,0.6,7,0.1,1.8,0.3,20,150,"veg","bs"),
 "apple": (52,0.3,14,0.2,2.4,0.1,6,150,"veg","s"), "buttermilk": (25,1.5,3,0.5,0,0.1,60,200,"veg","ls"),
}
F.update({
 "mango": (60,.8,15,.4,1.6,.2,10,150,"veg","s"), "orange": (47,.9,12,.1,2.4,.1,40,150,"veg","s"),
 "pomegranate": (83,1.7,19,1.2,4,.3,10,100,"veg","s"), "watermelon": (30,.6,8,.2,.4,.2,7,200,"veg","s"),
 "grapes": (69,.7,18,.2,.9,.4,10,100,"veg","s"), "sapota": (83,.4,20,1.1,5.3,.8,21,100,"veg","s"),
 "amla": (44,.9,10,.6,4.3,1.2,25,50,"veg","s"), "pineapple": (50,.5,13,.1,1.4,.3,13,150,"veg","s"),
 "jackfruit": (95,1.7,23,.6,1.5,.6,24,100,"veg","s"), "dates": (282,2.5,75,.4,8,1,39,20,"veg","s"),
 "coconut water": (19,.7,3.7,.2,1.1,.3,24,200,"veg","s"),
 # foods never auto-planned (meals ""), but loggable so they can trigger warnings
 "mango pickle": (150,1,10,12,2,1,30,15,"veg",""), "papad": (370,25,56,3,5,2,40,10,"veg",""),
 "samosa": (260,5,28,14,2,1.5,25,60,"veg",""), "gulab jamun": (320,5,50,12,.5,1,60,50,"veg",""),
 "jalebi": (380,2,70,10,.3,.5,20,40,"veg",""), "white bread": (265,9,49,3,2.7,3.6,150,50,"veg",""),
})
FRUITS = {"banana","guava","papaya","apple","mango","orange","pomegranate","watermelon","grapes",
          "sapota","amla","pineapple","jackfruit","dates"}

F.update({  # regional staples (approximate per 100 g; replace with IFCT values)
 "ragi mudde": (125,3,26,.5,2.5,1.5,100,150,"veg","ld"), "jowar roti": (250,7.5,52,1.5,5,2.5,20,40,"veg","ld"),
 "bajra roti": (260,8,48,4,4.5,4,30,40,"veg","ld"), "puttu": (160,3.5,33,1.5,1.5,.8,10,120,"veg","bd"),
 "appam": (150,2.5,30,2,1,.6,10,80,"veg","bd"), "thepla": (300,9,43,10,5,3,50,40,"veg","bd"),
 "dhokla": (160,6,25,3.5,2,1.5,40,100,"veg","bs"), "makki roti": (250,6,48,3.5,5,1.5,12,50,"veg","ld"),
 "pesarattu": (160,8,22,4,3,2,35,100,"veg","b"), "curd rice": (120,3.5,20,3,.5,.3,60,200,"veg","l"),
 "bisi bele bath": (140,4.5,22,4,3,1.5,30,200,"veg","l"), "kadhi": (80,3,7,4.5,.5,.3,60,150,"veg","ld"),
})
F.update({  # more dishes for variety (approximate per 100 g; replace with IFCT values)
 "chana masala": (130,6.5,18,3.5,5,2,45,150,"veg","ld"), "palak dal": (95,6,12,2.5,3.5,2.5,60,150,"veg","ld"),
 "gongura dal": (100,6,13,2.5,3.5,2.8,80,150,"veg","ld"), "tomato pappu": (95,5.5,13,2.5,3,1.5,35,150,"veg","ld"),
 "bhindi sabzi": (80,2,8,4.5,3.5,.8,70,120,"veg","ld"), "brinjal curry": (85,1.8,8,5,3,.7,25,120,"veg","ld"),
 "cabbage poriyal": (70,2,7,3.5,2.5,.6,40,120,"veg","ld"), "bottle gourd curry": (60,1.5,6,3,1.5,.4,20,150,"veg","ld"),
 "beans poriyal": (80,2.5,8,4,3.5,1,50,120,"veg","ld"), "mushroom curry": (70,3,5,4,1.5,1,10,150,"veg","ld"),
 "egg curry": (130,9,5,8,1,1.6,50,150,"egg","ld"), "soya chunks curry": (130,13,9,4.5,4,3,70,100,"veg","ld"),
 "vegetable raita": (50,2.5,4,2.5,.5,.2,80,100,"veg","ls"), "green gram sundal": (110,7,17,1.5,5,2,40,100,"veg","bs"),
 "boiled corn": (96,3.4,21,1.5,2.4,.5,2,100,"veg","s"), "chickpea salad": (120,7,19,2,5,2,40,100,"veg","s"),
 "vegetable soup": (35,1.5,6,.8,1.5,.5,20,200,"veg","ds"),
})
KEYS = ("kcal","protein","carb","fat","fiber","iron","calcium")

# Optional full food table: DATA_DIR/foods.csv (per 100 g), uploaded via the admin API. See ifct_convert.py / README.
BASE_F, BASE_FRUITS = None, None   # built-in tables, captured once all are defined (see below)
_csv_stamp = None

def parse_foods(text):
    """Validate a foods.csv. Returns (foods, fruits) or raises ValueError naming the bad row."""
    foods, fruits = {}, set()
    for line, r in enumerate(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))), start=2):
        try:
            nm = r["name"].strip().lower()
            vals = [float(r[k]) for k in ("kcal","protein","carb","fat","fiber","iron","calcium","serving_g")]
            diet = (r.get("diet") or "veg").strip(); meals = (r.get("meals") or "").strip()
            if not nm or any(c in nm for c in "<>\"'`&|"): raise ValueError("bad name")
            if not all(math.isfinite(v) and v >= 0 for v in vals) or vals[0] > 950 or vals[7] <= 0: raise ValueError("number out of range")
            if diet not in ("veg","egg","nonveg") or set(meals) - set("blsd"): raise ValueError("bad diet/meals")
        except (KeyError, TypeError, AttributeError, ValueError) as e:
            raise ValueError(f"row {line}: {e}")
        foods[nm] = (*vals, diet, meals)
        if (r.get("is_fruit") or "").strip() == "1": fruits.add(nm)
    if not foods: raise ValueError("no food rows found")
    return foods, fruits

def load_foods():
    """Rebuild the food table when the CSV changes (no restart needed)."""
    global F, FRUITS, _csv_stamp
    stamp = FOODS_CSV.stat().st_mtime_ns if FOODS_CSV.exists() else 0
    if stamp == _csv_stamp: return
    try: extra, fruits = parse_foods(FOODS_CSV.read_text(encoding="utf-8")) if stamp else ({}, set())
    except (OSError, ValueError, csv.Error):   # keep the last good table if a hand-edited file is broken
        logging.getLogger("nutriscan").exception("foods.csv ignored"); _csv_stamp = stamp; return
    F, FRUITS, _csv_stamp = {**BASE_F, **extra}, BASE_FRUITS | fruits, stamp

def nut(name, grams):
    v = F[name]; return {k: round(v[i]*grams/100, 1) for i, k in enumerate(KEYS)}

def known(name):
    """Name of a food that can be logged: an app food first, then a USDA reference food."""
    n = name.strip().lower()
    return n if n in F or n in reference.FOODS else None

def usda_for(name):
    """(reference item, kind) giving extra nutrients for a food, or (None, None)."""
    if name in F:
        if F[name] != BASE_F.get(name): return None, None      # replaced by foods.csv: old match no longer applies
        return reference.match(name)
    return reference.FOODS.get(name), "usda"

def full_nutrients(name, grams):
    """Main values plus, where a USDA match exists, extra nutrients. Unknown extras are omitted, never zero."""
    item, kind = usda_for(name)
    out = nut(name, grams) if name in F else {k: round(item[k]*grams/100, 1) for k in KEYS}
    if item:
        out.update({k: round(item[k]*grams/100, 2) for k in reference.EXTRA})
        if kind == "recipe": out["estimate"] = True
    return out

def describe(name):
    item, kind = usda_for(name)
    serving = F[name][7] if name in F else item["serving_g"]
    return {"name": name, "source": "app" if name in F else reference.SOURCE, "serving_g": serving,
            "portions": [{"label": d, "grams": g} for d, g in item["portions"]] if item else [], **full_nutrients(name, serving)}

Condition = Literal["diabetes","hypertension","cholesterol","kidney","anemia","pcos","thyroid","pregnancy"]

class Profile(BaseModel):
    age: int = Field(ge=1, le=110); sex: Literal["M","F"]
    height_cm: float = Field(ge=100, le=230); weight_kg: float = Field(ge=30, le=250)
    activity: Literal["sedentary","light","moderate","heavy"] = "light"
    goal: Literal["lose","maintain","gain"] = "maintain"; diet: Literal["veg","egg","nonveg"] = "veg"
    conditions: list[Condition] = []; allergies: list[str] = Field(default=[], max_length=20)
    wake: str = Field(default="06:30", pattern=r"^([01]\d|2[0-3]):[0-5]\d$"); state: str = "Andhra Pradesh"

def targets(p: Profile):
    if p.age < 18: raise HTTPException(400, "Under-18 needs growth-based plans; not supported in v1.")
    if "pregnancy" in p.conditions and p.sex != "F": raise HTTPException(400, "Pregnancy applies to female profiles only.")
    bmr = 10*p.weight_kg + 6.25*p.height_cm - 5*p.age + (5 if p.sex.upper().startswith("M") else -161)
    fac = {"sedentary":1.2,"light":1.375,"moderate":1.55,"heavy":1.725}.get(p.activity, 1.375)
    adj = {"lose":-400,"maintain":0,"gain":300}.get(p.goal, 0)
    if "pregnancy" in p.conditions: adj = max(adj, 0)   # never plan a calorie deficit in pregnancy
    floor = 1500 if p.sex.upper().startswith("M") else 1200
    kcal = max(bmr*fac + adj, floor)
    c = set(p.conditions); gkg = 1.0
    if "kidney" in c: gkg = 0.8
    elif p.goal == "gain" or p.age > 60: gkg = 1.3
    if c & {"diabetes", "pcos"}: gkg = max(gkg, 1.2)
    protein = gkg*p.weight_kg
    fat = kcal*0.30/9 if (c & {"diabetes", "pcos", "cholesterol"}) else kcal*0.25/9
    carb = (kcal - protein*4 - fat*9)/4   # remainder; choose low-GI sources for diabetes/PCOS
    fiber = max(14*kcal/1000, 30 if ({"diabetes","cholesterol"} & c) else 0)
    return {"bmr": round(bmr), "kcal": round(kcal), "protein": round(protein), "carb": round(carb),
            "fat": round(fat), "fiber": round(fiber), "iron": 19 if p.sex.upper().startswith("F") else 17,
            "calcium": 1000, "sodium_mg_max": 1500 if ({"hypertension","kidney"} & c) else 2000,
            "water_l": round(p.weight_kg*0.035, 1),
            "fruit_g": 100 if "kidney" in c else (150 if (c & {"diabetes","pcos"}) else 200)}

RULES = {"diabetes": "Prefer low-GI carbs, spread carbs evenly, fixed meal times, avoid sugary drinks.",
 "hypertension": "Keep sodium <1.5 g/day, avoid pickles/papad/processed food, add potassium-rich fruit/veg.",
 "cholesterol": "Limit ghee/fried food/trans fat, add oats, pulses, nuts, soluble fiber.",
 "kidney": "Protein/potassium/phosphorus/fluid limits MUST be set by your nephrologist; plan shown is generic.",
 "anemia": "Pair iron foods (spinach, dal, sprouts) with vitamin C (guava, lemon); avoid tea with meals.",
 "pcos": "Low-GI, higher protein and fiber, regular meals.", "thyroid": "Keep fixed timing around medication; discuss iodine with doctor.",
 "pregnancy": "Needs ICMR increments (energy, protein, iron, folate, calcium); follow your obstetrician's plan."}


GRAINS = {"idli","plain dosa","upma","poha","oats porridge","chapati","cooked rice","ragi mudde","jowar roti","bajra roti",
          "puttu","appam","thepla","dhokla","makki roti","pesarattu","curd rice","bisi bele bath","white bread"}
# Regional staple habits (general pattern, not individual diets). alt = millet/whole-grain options if the usual staple is restricted.
PROFILES = {
 "andhra": {"label": "Rice (with dal, sambar & curries)", "breakfast": ["idli","plain dosa","pesarattu","upma"], "lunch": ["cooked rice"], "dinner": ["plain dosa","cooked rice","jowar roti"], "alt": ["jowar roti","ragi mudde"]},
 "karnataka": {"label": "Ragi mudde & rice", "breakfast": ["idli","plain dosa","upma","poha"], "lunch": ["ragi mudde","bisi bele bath","cooked rice"], "dinner": ["jowar roti","ragi mudde","chapati"], "alt": ["ragi mudde","jowar roti"]},
 "tamil": {"label": "Rice (idli, dosa, curd rice)", "breakfast": ["idli","plain dosa","upma"], "lunch": ["cooked rice","curd rice"], "dinner": ["idli","plain dosa","chapati"], "alt": ["ragi mudde","chapati"]},
 "kerala": {"label": "Rice (puttu, appam)", "breakfast": ["puttu","appam","idli"], "lunch": ["cooked rice"], "dinner": ["appam","puttu","chapati"], "alt": ["ragi mudde","chapati"]},
 "maharashtra": {"label": "Jowar/bajra bhakri & chapati", "breakfast": ["poha","upma"], "lunch": ["jowar roti","chapati","bajra roti"], "dinner": ["jowar roti","cooked rice","bajra roti"], "alt": ["jowar roti","bajra roti"]},
 "gujarat": {"label": "Bajra roti, thepla & chapati", "breakfast": ["thepla","dhokla"], "lunch": ["chapati","bajra roti"], "dinner": ["bajra roti","chapati"], "alt": ["bajra roti","jowar roti"]},
 "rajasthan": {"label": "Bajra roti & wheat chapati", "breakfast": ["poha","thepla"], "lunch": ["bajra roti","chapati"], "dinner": ["chapati","bajra roti"], "alt": ["bajra roti","jowar roti"]},
 "punjab": {"label": "Wheat chapati & makki roti", "breakfast": ["chapati","oats porridge"], "lunch": ["chapati","makki roti"], "dinner": ["chapati","makki roti"], "alt": ["makki roti","jowar roti"]},
 "gangetic": {"label": "Chapati & rice", "breakfast": ["poha","chapati"], "lunch": ["chapati","cooked rice"], "dinner": ["chapati","bajra roti"], "alt": ["chapati","jowar roti"]},
 "east": {"label": "Rice (with fish/dal)", "breakfast": ["poha","chapati"], "lunch": ["cooked rice"], "dinner": ["cooked rice","chapati"], "alt": ["chapati","ragi mudde"]},
 "central": {"label": "Wheat chapati & rice", "breakfast": ["poha","upma"], "lunch": ["chapati","cooked rice","jowar roti"], "dinner": ["chapati","jowar roti"], "alt": ["jowar roti","chapati"]},
 "coastal": {"label": "Rice (with fish curry)", "breakfast": ["poha","appam"], "lunch": ["cooked rice"], "dinner": ["cooked rice","chapati"], "alt": ["chapati","ragi mudde"]},
 "hills": {"label": "Wheat chapati, rice & ragi (mandua)", "breakfast": ["chapati","oats porridge"], "lunch": ["cooked rice","chapati"], "dinner": ["chapati","ragi mudde"], "alt": ["ragi mudde","chapati"]},
}
STATES = {"Andhra Pradesh":"andhra","Assam":"east","Bihar":"gangetic","Chhattisgarh":"central","Delhi":"gangetic","Goa":"coastal",
 "Gujarat":"gujarat","Haryana":"punjab","Himachal Pradesh":"hills","Jammu & Kashmir":"hills","Jharkhand":"gangetic","Karnataka":"karnataka",
 "Kerala":"kerala","Madhya Pradesh":"central","Maharashtra":"maharashtra","Northeast (other states)":"east","Odisha":"east","Punjab":"punjab",
 "Rajasthan":"rajasthan","Tamil Nadu":"tamil","Telangana":"andhra","Uttar Pradesh":"gangetic","Uttarakhand":"hills","West Bengal":"east"}
def region(state): return PROFILES[STATES.get(state or "", "andhra")]

@app.get("/api/states")
def states(): return [{"state": s, "staple": PROFILES[k]["label"]} for s, k in STATES.items()]

# ---------- Food-group variety (MDD-W) ----------
def day_variety(items):
    grams, unknown = {}, []
    for it in items:
        n = it["food"]; ref = None if n in F else reference.FOODS.get(n)
        gs = diversity.groups_for(n, ref)
        if gs is None: unknown.append(n)
        for g in gs or (): grams[g] = grams.get(g, 0) + it["grams"]
    met = [g for g in diversity.GROUPS if grams.get(g, 0) >= diversity.MIN_GRAMS]
    return {"logged": len(items), "score": len(met), "met": met, "unclassified": sorted(set(unknown))}

@app.get("/api/diversity")
def variety(user=me):
    uid = user["id"]; p = get(uid)["profile"]
    mddw = p["sex"] == "F" and p["age"] <= 49 and "pregnancy" not in p["conditions"]   # the FAO goal applies only here
    t = now().date(); days = {"today": t, "yesterday": t - dt.timedelta(days=1)}; out = {}
    with db.connect() as c:
        for key, d in days.items():
            out[key] = day_variety(c.all("SELECT food, grams FROM meal_logs WHERE user_id = ? AND day = ?", (uid, d.isoformat())))
    # ideas for groups still missing today, from foods this user's diet, allergies and conditions allow
    ok = allowed(p); _, _, preferred = lists(p["conditions"])
    missing = [{"group": diversity.GROUPS[g], "ideas": sorted((n for n in ok if g in (diversity.groups_for(n) or ())),
                key=lambda n: (n not in preferred, n))[:3]} for g in diversity.GROUPS if g not in out["today"]["met"]]
    return {"mddw": mddw, "target": diversity.TARGET, "groups": diversity.GROUPS, **out,
            "missing": [m for m in missing if m["ideas"]],
            "caveat": "Approximate: based on logged foods and typical ingredients. A group counts from 15 g a day of dishes containing it. "
                      + ("The goal of 5 groups comes from an FAO measure designed for groups of women, not a personal diagnosis." if mddw
                         else "The FAO goal of 5 groups is defined only for women aged 15-49, so no goal is shown for you.")}

# Food guide per condition (general guidance, NOT medical advice; clinician must individualize)
GUIDE = {
 "diabetes": {"avoid": ["gulab jamun","jalebi","white bread","dates"],
   "limit": ["mango","grapes","banana","sapota","jackfruit","watermelon","pineapple","cooked rice","mango pickle"],
   "prefer": ["guava","apple","papaya","orange","amla","pomegranate","sprouts salad","moong dal chilla","roasted chana","dal (cooked)","spinach sabzi"],
   "why": "High sugar/high-GI foods spike glucose. Eat whole low-GI fruit (~100-150 g) with meals/snacks, never as juice."},
 "hypertension": {"avoid": ["papad","mango pickle","samosa"], "limit": [],
   "prefer": ["banana","coconut water","orange","papaya","guava","spinach sabzi","oats porridge","buttermilk"],
   "why": "Salty/processed foods raise BP. Potassium-rich fruit and vegetables help (unless kidney disease)."},
 "cholesterol": {"avoid": ["samosa","gulab jamun","jalebi"], "limit": ["paneer","peanuts"],
   "prefer": ["oats porridge","apple","guava","pomegranate","amla","rajma curry","almonds","sprouts salad"],
   "why": "Cut fried/ghee-heavy foods; soluble fiber (oats, pulses, fruit) lowers LDL."},
 "kidney": {"avoid": ["banana","orange","coconut water","dates","spinach sabzi","papad","mango pickle"],
   "limit": ["milk","paneer","curd","rajma curry","almonds","peanuts","mango","jackfruit"],
   "prefer": ["apple","pineapple","grapes","papaya"],
   "why": "Potassium/phosphorus/salt/protein limits depend on your stage: follow your nephrologist's list."},
 "anemia": {"avoid": [], "limit": ["milk"],
   "prefer": ["spinach sabzi","dates","pomegranate","amla","guava","orange","sprouts salad","roasted chana","rajma curry"],
   "why": "Pair iron foods with vitamin C (amla, guava, orange); keep milk/tea away from iron-rich meals."},
 "pcos": {"avoid": ["white bread","jalebi","gulab jamun"], "limit": ["mango","grapes","banana"],
   "prefer": ["guava","apple","amla","sprouts salad","moong dal chilla","almonds"],
   "why": "Low-GI, high-fiber, protein-rich choices improve insulin response."},
 "pregnancy": {"avoid": ["papaya","pineapple"], "limit": [],
   "prefer": ["orange","guava","pomegranate","spinach sabzi","milk","curd","dal (cooked)"],
   "why": "Traditional precautions: avoid raw/semi-ripe papaya and large amounts of pineapple. Confirm with your obstetrician."},
 "general": {"avoid": [], "limit": ["jalebi","gulab jamun","papad","mango pickle","samosa"],
   "prefer": ["guava","apple","papaya","orange","amla","pomegranate","sprouts salad"],
   "why": "Limit fried, sugary and very salty foods; aim for 2 fruit servings a day."},
}
def lists(conds):
    av, li, pr = set(), set(), set()
    for c in conds:
        g = GUIDE.get(c)
        if g: av |= set(g["avoid"]); li |= set(g["limit"]); pr |= set(g["prefer"])
    return av, li - av, pr - av - li

# Common allergens -> dishes that usually contain them. NOT exhaustive: recipes vary.
ALLERGENS = {
 ("milk","dairy","lactose"): {"milk","paneer","curd","buttermilk","vegetable raita","kadhi","curd rice","gulab jamun"},
 ("peanut","groundnut"): {"peanuts"}, ("nut","tree nut"): {"almonds","peanuts"},
 ("egg",): {"boiled egg","egg curry"}, ("fish",): {"fish curry"}, ("soy","soya"): {"soya chunks curry"},
 ("gluten","wheat"): {"chapati","thepla","makki roti","white bread","upma","samosa","jalebi","gulab jamun"},
}
def allergic(food, allergies):
    for raw in allergies:
        a = raw.strip().lower()
        if not a: continue
        forms = {a, a[:-1] if a.endswith("s") else a}
        if any(x in food for x in forms): return True
        if any(forms & set(keys) and food in dishes for keys, dishes in ALLERGENS.items()): return True
    return False

def check(p, food, grams):
    out = []; av, li, pr = lists(p["conditions"])
    if food not in F and food in reference.FOODS:
        item = reference.FOODS[food]
        if reference.allergy_hit(item, p["allergies"]): out.append({"level": "AVOID", "msg": f"{food}: may contain something on your allergy list!"})
        elif any(a.strip() for a in p["allergies"]): out.append({"level": "LIMIT", "msg": f"{food}: ingredients are not verified for your allergies. Check before eating."})
        return out + reference.warnings(item, p["conditions"], grams, GUIDE)
    if allergic(food, p["allergies"]): out.append({"level": "AVOID", "msg": f"{food}: matches your allergy list!"})
    for c in p["conditions"]:
        g = GUIDE.get(c)
        if not g: continue
        if food in g["avoid"]: out.append({"level": "AVOID", "msg": f"{food} is on the AVOID list for {c}. {g['why']}"})
        elif food in g["limit"] and food in F: out.append({"level": "LIMIT", "msg": f"Limit {food} with {c} (about {F[food][7]//2} g, not daily). {g['why']}"})
        elif food in g["prefer"]: out.append({"level": "GOOD", "msg": f"{food} is a preferred food for {c}."})
    if not p["conditions"] and food in GUIDE["general"]["limit"]: out.append({"level": "LIMIT", "msg": f"Limit {food}: fried/sugary/salty."})
    return out

def fruit_pick(p, k):
    _, _, pr = lists(p["conditions"]); al = allowed(p)
    fl = sorted((f for f in FRUITS if f in al), key=lambda f: (F[f][7] < 100, f))
    fl = [f for f in fl if f in pr] or fl
    return fl[k % len(fl)] if fl else None

def allowed(p):
    ok = {"veg":("veg",),"egg":("veg","egg"),"nonveg":("veg","egg","nonveg")}[p["diet"]]
    av, li, _ = lists(p["conditions"])
    return [n for n,v in F.items() if v[8] in ok and v[9] and not allergic(n, p["allergies"]) and n not in av | li]

def now(): return dt.datetime.now(TZ)
def today(): return now().date().isoformat()
def get(user):
    """Saved profile plus targets computed from it (so rule updates apply to everyone)."""
    with db.connect() as c: row = c.one("SELECT data FROM profiles WHERE user_id = ?", (user,))
    if not row: raise HTTPException(404, "Save your profile first")
    p = Profile(**json.loads(row["data"]))
    return {"profile": p.model_dump(), "targets": targets(p)}
def consumed(user):
    with db.connect() as c:
        items = c.all("SELECT id, food, grams, meal, time, nutrients FROM meal_logs WHERE user_id = ? AND day = ? ORDER BY time", (user, today()))
    tot = {k: 0 for k in KEYS}
    for it in items:
        it["nutrients"] = json.loads(it["nutrients"])
        for k in KEYS: tot[k] += it["nutrients"][k]
    return {k: round(v,1) for k,v in tot.items()}, items

def extra_totals(items):
    """Sums of the extra nutrients over the items that have them, with how many items that is."""
    have = [i["nutrients"] for i in items if "sodium" in i["nutrients"]]
    return {"totals": {k: round(sum(n[k] for n in have), 1) for k in reference.EXTRA}, "counted": len(have),
            "items": len(items), "estimates": sum(1 for n in have if n.get("estimate"))}
def remaining(user):
    t = eff(user); c,_ = consumed(user)
    return {k: round(t[k]-c[k],1) for k in KEYS}

# ---------- Activity: workouts and smartwatch data ----------
MET = {"walking": 3.5, "brisk walking": 4.3, "jogging": 7.0, "running": 9.8, "cycling": 7.5, "swimming": 8.0,
       "yoga": 2.5, "gym / weights": 5.0, "dancing": 5.0, "badminton": 5.5, "football": 7.0, "skipping": 11.0,
       "HIIT": 8.0, "farm / garden work": 5.0}

class Workout(BaseModel):
    kind: str = Field(min_length=1, max_length=40); minutes: float; kcal: float = Field(default=0, ge=0)
    source: Literal["manual","watch"] = "manual"; steps: int = Field(default=0, ge=0, le=200000)

def activity(user):
    u = get(user)
    with db.connect() as c:
        items = c.all("SELECT id, kind, minutes, kcal, source, steps, time FROM workouts WHERE user_id = ? AND day = ? ORDER BY time", (user, today()))
    burned = round(sum(i["kcal"] for i in items)); k = .5 if u["profile"]["goal"] == "lose" else .75
    return {"workouts": items, "burned": burned, "addback": round(min(burned, 1200)*k),
            "water_extra": round(min(burned, 1200)/500*0.5, 1)}

def eff(user):
    """Targets for today = base targets + share of exercise calories (50% if losing weight, else 75%) + extra water."""
    t = dict(get(user)["targets"]); a = activity(user)
    t["kcal"] += a["addback"]; t["water_l"] = round(t["water_l"] + a["water_extra"], 1); return t

@app.get("/api/workouts/types")
def wtypes(): return list(MET)

@app.post("/api/workout")
def add_workout(w: Workout, user=me):
    uid = user["id"]; u = get(uid)
    if not 0 < w.minutes <= 600: raise HTTPException(400, "Enter minutes between 1 and 600")
    if w.source == "watch" and w.kcal > 0: kcal = w.kcal            # measured by the watch
    elif w.kind in MET: kcal = MET[w.kind]*u["profile"]["weight_kg"]*w.minutes/60   # MET estimate
    else: raise HTTPException(400, "Unknown workout")
    with db.connect() as c:
        c.run("INSERT INTO workouts VALUES (?,?,?,?,?,?,?,?,?)",
              (uuid.uuid4().hex, uid, today(), now().strftime("%H:%M"), w.kind, w.minutes, round(min(kcal, 2500)), w.source, w.steps))
    return build_dashboard(uid)

@app.delete("/api/workout/{item_id}")
def del_workout(item_id: str, user=me):
    with db.connect() as c: c.run("DELETE FROM workouts WHERE id = ? AND user_id = ?", (item_id, user["id"]))
    return {"ok": True}

@app.post("/api/profile")
def save_profile(p: Profile, user=me):
    t = targets(p)
    with db.connect() as c:
        c.run("INSERT INTO profiles VALUES (?,?,?) ON CONFLICT (user_id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
              (user["id"], p.model_dump_json(), now().isoformat()))
        c.run("INSERT INTO weights VALUES (?,?,?) ON CONFLICT (user_id, day) DO UPDATE SET weight_kg = excluded.weight_kg",
              (user["id"], today(), p.weight_kg))
    return profile_view(p.model_dump(), t)

def profile_view(p, t):
    return {"profile": p, "targets": t, "notes": [RULES[c] for c in p["conditions"] if c in RULES],
            "disclaimer": "Not medical advice. Consult a doctor/dietitian.", "staple": region(p["state"])["label"], "state": p["state"]}

@app.get("/api/profile")
def read_profile(user=me):
    u = get(user["id"]); return profile_view(u["profile"], u["targets"])

@app.get("/api/foods")
def foods(q: str = ""):
    q = q.strip().lower()[:80]
    out = [{"name": n, "serving_g": v[7], **nut(n, v[7])} for n, v in F.items() if q in n]
    if len(q) >= 2:
        out += [{"name": n, "serving_g": reference.FOODS[n]["serving_g"], **{k: v for k, v in full_nutrients(n, reference.FOODS[n]["serving_g"]).items() if k in KEYS}}
                for n in reference.search(q)]
    return out

@app.get("/api/food")
def food_detail(name: str):
    n = known(name)
    if not n: raise HTTPException(404, "Unknown food")
    return describe(n)

def store_photo(user, features, jpeg, preds, version):
    """Keeps a small copy for learning, only for users who opted in. Returns its id, or None when storage is full."""
    pid = uuid.uuid4().hex
    with db.connect() as c:
        old = (now() - dt.timedelta(days=7)).isoformat()      # photos never matched to a food are dropped
        c.run("DELETE FROM feedback WHERE status = 'pending' AND created_at < ?", (old,))
        if c.one("SELECT COUNT(*) AS n FROM feedback")["n"] >= PHOTO_LIMIT: return None
        c.run("INSERT INTO feedback VALUES (?,?,?,?,?,?,?,?)",
              (pid, user, "", json.dumps(preds), version, None, "pending", now().isoformat()))
        c.run("INSERT INTO photo_data VALUES (?,?,?)", (pid, features, base64.b64encode(jpeg).decode()))
    return pid

def photo_history():
    """Confirmed photos: (foods kept separated by |, foods that were suggested, features). Opted-in users and the team's own."""
    with db.connect() as c:
        rows = c.all("SELECT f.label, f.predictions, p.features FROM photo_data p JOIN feedback f ON f.id = p.id "
                     "JOIN users u ON u.id = f.user_id WHERE f.status = 'labelled' AND u.train_consent = 1")
        rows += c.all("SELECT label, '[]' AS predictions, features FROM photo_seed")
    out = []
    for r in rows:
        labels = "|".join(n for n in r["label"].split("|") if known(n))
        if labels: out.append((labels, [x[0] for x in json.loads(r["predictions"])], r["features"]))
    return out

def match_food(label):
    n = known(label)
    if n: return n
    if label in ("rice", "steamed rice", "boiled rice", "white rice", "plain rice"): return "cooked rice"
    m = difflib.get_close_matches(label, F.keys(), n=1, cutoff=0.85)
    if m: return m[0]
    words = set(label.split())
    part = sorted((n for n in F if set(n.split()) <= words), key=len)    # "masala dosa with chutney" -> longest app dish inside it
    if part: return part[-1]
    found = next(iter(reference.search(label, 1)), None)
    if found: return found
    return next((food for word, food in (("dosa", "plain dosa"), ("idli", "idli"), ("roti", "chapati"), ("sambhar", "sambar"),
                                         ("dal", "dal (cooked)"), ("rice", "cooked rice")) if word in label.split()), None)

@app.get("/api/photo-info")
def photo_info(user=me):
    return {"external": vision.external_enabled(), "examples": len(photo_history())}

@app.post("/api/analyze")
def analyze(file: UploadFile = File(...), external_ok: bool = Form(False), user=me):
    """Returns candidate foods + portions. The user confirms or edits via /api/log."""
    auth.throttle("photo:" + user["id"], 60)
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD: raise HTTPException(413, "Photo is larger than 8 MB")
    try: img, jpeg = vision.prepare(data, 768); feats = vision.features(img); small = vision.prepare(jpeg, 512)[1]
    except Exception: raise HTTPException(400, "That file is not a readable image")
    found, problem, version, seen, unknown = [], "", "memory", set(), []
    def add(label, grams, confidence, source):
        name = match_food(label)
        if not name: unknown.append(label); return
        if name in seen: return
        seen.add(name); grams = round(grams) if grams >= 5 else describe(name)["serving_g"]
        found.append({"food": name, "seen_as": label, "confidence": round(confidence, 2), "source": source,
                      "grams": grams, **{k: v for k, v in full_nutrients(name, grams).items() if k in KEYS}})
    if vision.external_enabled() and external_ok:
        version = vision.MODEL
        try:
            for label, grams, conf in vision.gemini(jpeg, list(F)): add(label, grams, conf, "AI")
        except RuntimeError as e: problem = str(e)
    history = photo_history()
    learned = vision.recall(feats, [(labels, f) for labels, _, f in history])
    for label, score in learned: add(label, 0, score, "similar photo")
    local_version, preds, _ = ml.classify(data)        # optional on-server model, if installed
    if preds: version = local_version
    for label, score in preds: add(label, 0, score, "model")
    wrong = vision.mistakes(feats, history)             # suggestions users have removed from near-identical photos
    found = [c for c in found if c["food"] not in wrong]
    consent = bool(user["train_consent"])
    pid = store_photo(user["id"], feats, small, [(c["food"], c["confidence"]) for c in found], version) if consent else None
    if found: msg = problem or ("Also seen, but not in the food list: " + ", ".join(unknown) + "." if unknown else "")
    else:
        msg = (problem or "No food recognised.") + " Search for the food below, enter grams and tap Add."
        if pid: msg += " The app will remember this photo with the food you add."
        elif not consent: msg += " To let the app learn from your photos, tick the photo option in My account."
    return {"candidates": found, "message": msg.strip(), "photo_id": pid, "model_version": version,
            "note": "Portions are estimates; adjust grams. Hidden oil/ghee is not visible."}

class Log(BaseModel):
    food: str = Field(max_length=250); grams: float = Field(gt=0, le=3000)
    meal: Literal["breakfast","lunch","snack","dinner"] = "lunch"; photo_id: str | None = None

@app.post("/api/log")
def log(l: Log, user=me):
    uid = user["id"]; p = get(uid)["profile"]
    food = known(l.food)
    if not food: raise HTTPException(404, "Unknown food. Pick one from the list")
    with db.connect() as c:
        c.run("INSERT INTO meal_logs VALUES (?,?,?,?,?,?,?,?)",
              (uuid.uuid4().hex, uid, today(), now().strftime("%H:%M"), l.meal, food, l.grams, json.dumps(full_nutrients(food, l.grams))))
        if l.photo_id:   # the confirmed food becomes the photo's training label; a second food marks it mixed
            c.run("UPDATE feedback SET status = CASE WHEN label IS NULL OR label = ? THEN 'labelled' ELSE 'mixed' END, "
                  "label = COALESCE(label, ?) WHERE id = ? AND user_id = ? AND status <> 'mixed'", (food, food, l.photo_id, uid))
    res = build_dashboard(uid); res["warnings"] = check(p, food, l.grams); return res

class Item(BaseModel):
    food: str = Field(max_length=250); grams: float = Field(gt=0, le=3000)

class PhotoMeal(BaseModel):
    items: list[Item] = Field(min_length=1, max_length=12)
    meal: Literal["breakfast","lunch","snack","dinner"] = "lunch"; photo_id: str | None = None

@app.post("/api/photo/confirm")
def confirm_photo(m: PhotoMeal, user=me):
    """Saves the foods the user kept or added for one photo. That corrected list is what the app learns."""
    uid = user["id"]; p = get(uid)["profile"]; foods = []
    for it in m.items:
        food = known(it.food)
        if not food: raise HTTPException(404, f"Unknown food: {it.food}. Pick one from the list")
        foods.append((food, it.grams))
    learned = False
    with db.connect() as c:      # one transaction: all foods are saved, or none
        for food, grams in foods:
            c.run("INSERT INTO meal_logs VALUES (?,?,?,?,?,?,?,?)",
                  (uuid.uuid4().hex, uid, today(), now().strftime("%H:%M"), m.meal, food, grams, json.dumps(full_nutrients(food, grams))))
        if m.photo_id:
            label = "|".join(dict.fromkeys(f for f, _ in foods))
            learned = c.run("UPDATE feedback SET status = 'labelled', label = ? WHERE id = ? AND user_id = ? AND status = 'pending'",
                            (label, m.photo_id, uid)).rowcount == 1
    res = build_dashboard(uid)
    res["warnings"] = list({w["msg"]: w for food, grams in foods for w in check(p, food, grams)}.values())
    res["learned"] = learned; return res

@app.delete("/api/log/{item_id}")
def del_log(item_id: str, user=me):
    with db.connect() as c: c.run("DELETE FROM meal_logs WHERE id = ? AND user_id = ?", (item_id, user["id"]))
    return {"ok": True}

def build_dashboard(user):
    c, items = consumed(user); u = get(user); t = eff(user); av, li, _ = lists(u["profile"]["conditions"])
    def fruit(i):
        n = i["food"]
        if n in F: return n in FRUITS and n not in av | li
        r = reference.FOODS.get(n)
        return bool(r and reference.is_fruit(r) and not check(u["profile"], n, i["grams"]))
    return {"targets": t, "consumed": c, "remaining": remaining(user), "items": items, "extras": extra_totals(items),
            "activity": activity(user), "fruit_g": sum(i["grams"] for i in items if fruit(i))}

@app.get("/api/dashboard")
def dashboard(user=me): return build_dashboard(user["id"])

@app.get("/api/suggest")
def suggest(n: int = 5, user=me):
    n = max(1, min(n, 20)); user = user["id"]
    p = get(user)["profile"]; rem = remaining(user); d = build_dashboard(user)
    fruit_rem = d["targets"]["fruit_g"] - d["fruit_g"]; _, _, pr = lists(p["conditions"]); eaten = {i["food"] for i in d["items"]}
    scored = []; reg_ = region(p.get("state")); rg = set(reg_["breakfast"]) | set(reg_["lunch"]) | set(reg_["dinner"])
    for name in allowed(p):
        s = nut(name, F[name][7]); score = 0
        for k, w in (("protein",3),("fiber",2),("iron",1.5),("calcium",1)):
            if rem[k] > 0: score += w*min(s[k], rem[k])/rem[k]
        if name in pr: score += 2
        if name in rg: score += 1
        if name in FRUITS and fruit_rem > 0: score += 2.5
        if name in eaten: score -= 1.5
        if s["kcal"] > max(rem["kcal"], 0): score -= 3
        scored.append((score, name, s))
    scored.sort(reverse=True)
    return {"remaining": rem, "fruit_left_g": max(fruit_rem, 0), "suggestions": [{"food": n_, "serving_g": F[n_][7], **s} for _, n_, s in scored[:n]]}

@app.get("/api/complete")
def complete_day(user=me):
    """What to eat for the rest of today to get close to the targets."""
    uid = user["id"]; p = get(uid)["profile"]; d = build_dashboard(uid); t = d["targets"]
    eaten = {**d["consumed"], "fruit": d["fruit_g"]}; pool = set(allowed(p))
    if STATES.get(p.get("state") or "", "andhra") != "andhra": pool -= {"gongura dal", "tomato pappu"}
    reg_ = region(p.get("state")); local = set(reg_["breakfast"]) | set(reg_["lunch"]) | set(reg_["dinner"]) | set(reg_["alt"])
    had = {i["food"] for i in d["items"]}; had_groups = set(day_variety(d["items"])["met"])
    if "kidney" in p["conditions"]: pool = set()   # potassium, phosphorus and fluid limits are not modelled: never auto-suggest
    hour = now().hour; room = complete.budget(hour, t["kcal"], eaten["kcal"])
    items, added = complete.fill(t, eaten, F, pool, FRUITS, nut, hour, had, had_groups, lists(p["conditions"])[2], local)
    items = complete.assign_meals(items, hour, F)
    rows = []
    for k, (label, unit, _) in complete.NUTRIENTS.items():
        target = t["fruit_g" if k == "fruit" else k]
        rows.append({"key": k, "label": label, "unit": unit, "target": target, "eaten": round(eaten[k], 1),
                     "added": added[k], "short": round(max(target - eaten[k] - added[k], 0), 1)})
    left = t["kcal"] - eaten["kcal"]; short = [r["label"].lower() for r in rows if r["short"] > .15*r["target"]]
    if left <= 50: msg = "You have reached today's calorie target. There is no need to eat more to fill other gaps; plan them into tomorrow."
    elif "kidney" in p["conditions"]: msg = ("With kidney disease, food choices depend on your potassium, phosphorus, protein and fluid limits, "
                                             "so the app does not suggest foods. Ask your nephrologist or renal dietitian.")
    elif not items: msg = "No suitable foods fit what is left today with your diet, allergies and conditions."
    elif short: msg = "These foods bring you closer to your targets. Still short afterwards: " + ", ".join(short) + "."
    else: msg = "Eating these brings you close to all of today's targets."
    if items and room < left - 100:
        msg += f" Only {', '.join(complete.meals_ahead(hour))} left today, so these cover about {round(room)} kcal, a sensible amount, not the whole gap."
    return {"items": items, "rows": rows, "message": msg, "budget_kcal": round(room)}

@app.get("/api/alerts")
def alerts(user=me):
    user = user["id"]; u = get(user); t = eff(user); p = u["profile"]; d = build_dashboard(user); c = d["consumed"]; hr = now().hour; a = []
    if c["kcal"] > t["kcal"]: a.append({"level": "ALARM", "msg": f"Calories exceeded by {round(c['kcal']-t['kcal'])} kcal."})
    elif c["kcal"] > .9*t["kcal"]: a.append({"level": "CAUTION", "msg": "90% of today's calories used."})
    if d["fruit_g"] < t["fruit_g"] and hr >= 16: a.append({"level": "ALARM", "msg": f"Fruit missing: only {d['fruit_g']} of {t['fruit_g']} g today. Try {fruit_pick(p, hr) or 'a fruit'}."})
    if c["fiber"] < .5*t["fiber"] and hr >= 17: a.append({"level": "CAUTION", "msg": "Fiber is below half of target: add fruit, dal or vegetables."})
    if c["protein"] < .5*t["protein"] and hr >= 17: a.append({"level": "CAUTION", "msg": "Protein is below half of target."})
    ex = d["extras"]; na = ex["totals"]["sodium"]
    if na > t["sodium_mg_max"]:
        a.append({"level": "ALARM", "msg": f"Sodium is about {round(na)} mg, above your {t['sodium_mg_max']} mg limit (counted from {ex['counted']} of {ex['items']} foods)."})
    seen = set()
    for it in d["items"]:
        for w in check(p, it["food"], it["grams"]):
            if w["level"] in ("AVOID", "LIMIT") and w["msg"] not in seen: seen.add(w["msg"]); a.append(w)
    return {"alerts": a}

@app.get("/api/guide")
def guide(user=me):
    user = user["id"]; u = get(user); p = u["profile"]; conds = [c for c in p["conditions"] if c in GUIDE] or ["general"]
    _, _, pr = lists(p["conditions"]); av, li, _ = lists(p["conditions"])
    return {"guide": [{"condition": c, **GUIDE[c]} for c in conds], "fruit_g": u["targets"]["fruit_g"],
            "fruits_best": sorted(f for f in FRUITS if f in pr or (f not in av and f not in li and not p["conditions"])) or sorted(f for f in FRUITS if f not in av | li),
            "fruits_limit": sorted(f for f in FRUITS if f in av | li)}

PROT_V = ["dal (cooked)","rajma curry","paneer","chana masala","soya chunks curry","palak dal","gongura dal","tomato pappu","moong dal chilla","mushroom curry"]
PROT_N = ["dal (cooked)","fish curry","rajma curry","chicken curry","egg curry","chana masala","fish curry","palak dal","soya chunks curry","paneer"]
VEGS = ["mixed veg curry","spinach sabzi","bhindi sabzi","sambar","brinjal curry","cabbage poriyal","beans poriyal","bottle gourd curry"]
B_SIDE = ["boiled egg","sambar","moong dal chilla","sprouts salad","curd","green gram sundal","milk"]
DAIRY_L = ["curd","buttermilk","vegetable raita"]
SNACKS = ["roasted chana","sprouts salad","peanuts","boiled corn","chickpea salad","buttermilk","dhokla","green gram sundal","almonds","boiled egg","moong dal chilla"]
LEAFY = {"spinach sabzi","palak dal","gongura dal"}; MILLET = {"ragi mudde","jowar roti","bajra roti","makki roti"}
DAYN = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
rot = lambda l, k: (l[k % len(l):] + l[:k % len(l)]) if l else []

def choose(order, pool, avoid, k=1):
    out = []
    for relax in (0, 1):                       # first avoid recent dishes, then relax if options run out
        for n in order:
            if n in pool and n not in out and (relax or n not in avoid): out.append(n)
            if len(out) == k: return out
    return out

@app.get("/api/plan")
def plan(days: int = 7, start: str = "", user=me):
    user = user["id"]
    try: d0 = dt.date.fromisoformat(start)
    except ValueError: d0 = now().date()
    days = max(1, min(int(days), 30)); u = get(user); p, t = u["profile"], eff(user)
    reg = region(p.get("state")); pool = set(allowed(p))
    if STATES.get(p.get("state") or "", "andhra") != "andhra": pool -= {"gongura dal", "tomato pappu"}
    egg_ok = p["diet"] in ("egg", "nonveg")
    PROT = PROT_N if p["diet"] == "nonveg" else PROT_V[:3] + (["egg curry"] if egg_ok else []) + PROT_V[3:]
    h, mi = map(int, p["wake"].split(":")); w0 = h*60 + mi
    times = {"breakfast": w0+90, "lunch": 13*60, "snack": 17*60, "dinner": max(20*60, w0+13*60)}
    share = {"breakfast": .25, "lunch": .30, "snack": .15, "dinner": .30}
    two = t["fruit_g"] >= 200
    fg = lambda n: min(max(F[n][7], t["fruit_g"]/(2 if two else 1)), 250)
    out, hist = [], []
    for d in range(days):
        recent = set().union(*hist[-2:]) if hist else set(); used = set()
        def stp(meal, shift):
            lst = [n for n in reg[meal] if n in pool]; alt = [n for n in reg["alt"] if n in pool]
            if alt and (not lst or (meal == "lunch" and d % 3 == 2) or (meal == "dinner" and d % 3 == 0 and d > 0)): lst = alt   # millet rotation
            r = choose(rot(lst, d + shift), pool, recent | used); used.update(r); return r
        def pick(order, k=1):
            r = choose(order, pool, recent | used, k); used.update(r); return r
        b = stp("breakfast", 0) + pick(rot(B_SIDE, d), 2)
        lp = rot(PROT, d)
        if p["diet"] == "nonveg" and d % 7 in (1, 4): lp = ["fish curry"] + lp      # fish about twice a week
        l = stp("lunch", 0); l += pick(lp) + pick(rot(VEGS, d*2)) + pick(rot(DAIRY_L, d))
        s = pick(rot(SNACKS, d))
        dv = rot(VEGS, d*2 + 3)
        if d % 7 in (0, 3): dv = ["spinach sabzi"] + dv                                # leafy greens several days a week
        dn = stp("dinner", 1); dn += pick(rot(PROT, d + 4)) + pick(dv)
        f1, f2 = fruit_pick(p, 2*d), fruit_pick(p, 2*d + 1)
        fixed = {"breakfast": [f1] if (two and f1) else [], "snack": [f2 or f1] if (f2 or f1) else []}
        day = []
        for meal, items in (("breakfast", b), ("lunch", l), ("snack", s), ("dinner", dn)):
            fx = fixed.get(meal, []); fk = sum(nut(n, fg(n))["kcal"] for n in fx)
            base = sum(nut(n, F[n][7])["kcal"] for n in items) or 1
            sc = max(.6, min(1.8, (t["kcal"]*share[meal] - fk)/base))
            its = [{"food": n, "grams": round(fg(n)), **nut(n, fg(n))} for n in fx] + \
                  [{"food": n, "grams": round(F[n][7]*sc), **nut(n, F[n][7]*sc)} for n in items]
            if its: day.append({"meal": meal, "time": f"{times[meal]//60%24:02d}:{times[meal]%60:02d}", "items": its})
        hist.append({i["food"] for m_ in day for i in m_["items"]})
        tot = {k: round(sum(i[k] for m_ in day for i in m_["items"])) for k in ("kcal", "protein", "fiber")}
        dd_ = d0 + dt.timedelta(days=d); out.append({"day": d + 1, "date": dd_.isoformat(), "weekday": dd_.strftime("%a"), "meals": day, "totals": tot})
    weeks = []
    for w in range(0, days, 7):
        ch = out[w:w+7]; foods = [i["food"] for dd in ch for m_ in dd["meals"] for i in m_["items"]]; gro = {}
        for dd in ch:
            for m_ in dd["meals"]:
                for i in m_["items"]: gro[i["food"]] = gro.get(i["food"], 0) + i["grams"]
        avg = lambda k: round(sum(dd["totals"][k] for dd in ch)/len(ch))
        weeks.append({"week": w//7 + 1, "days": len(ch), "unique_foods": len(set(foods)),
            "leafy_days": sum(1 for dd in ch if any(i["food"] in LEAFY for m_ in dd["meals"] for i in m_["items"])),
            "millet_meals": sum(1 for f in foods if f in MILLET), "fish_meals": foods.count("fish curry"),
            "fruit_types": len({f for f in foods if f in FRUITS}), "avg_kcal": avg("kcal"), "avg_protein": avg("protein"), "avg_fiber": avg("fiber"),
            "grocery": sorted(({"food": f, "grams": round(g, -1)} for f, g in gro.items()), key=lambda x: -x["grams"])})
    blocked = [n for n in reg["lunch"] if n not in pool]
    note = f"Usual staple ({', '.join(blocked)}) is restricted for your condition, so millet/whole-grain alternatives from your region are used." if blocked else ""
    return {"plan": out, "weeks": weeks, "notes": [RULES[c] for c in p["conditions"] if c in RULES],
            "state": p.get("state") or "Andhra Pradesh", "staple": reg["label"], "staple_note": note}

# ---------- Accounts and personal data ----------
class Register(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9._@+-]{3,64}$"); password: str = Field(min_length=8, max_length=128)
    consent: bool; adult: bool; train_consent: bool = False

class Login(BaseModel):
    username: str = Field(max_length=64); password: str = Field(max_length=128)

class Consent(BaseModel):
    train_consent: bool

class Confirm(BaseModel):
    password: str = Field(max_length=128)

def client_ip(request): return request.client.host if request.client else "?"

@app.post("/api/auth/register")
def register(r: Register, request: Request):
    auth.throttle("reg:" + client_ip(request), int(os.getenv("REGISTER_LIMIT", "30")), 3600)
    if not (r.consent and r.adult): raise HTTPException(400, "You must be 18 or older and accept the privacy notice")
    return {"token": auth.create_user(r.username.lower(), r.password, r.train_consent)}

@app.post("/api/auth/login")
def login(body: Login, request: Request):
    name = body.username.strip().lower(); auth.throttle(f"login:{client_ip(request)}:{name}", 10)
    u = auth.check_login(name, body.password)
    with db.connect() as c: return {"token": auth.new_session(c, u["id"])}

@app.post("/api/auth/logout")
def logout(authorization: str = Header(default="")):
    auth.logout(authorization); return {"ok": True}

@app.get("/api/me")
def whoami(user=me):
    with db.connect() as c: has = c.one("SELECT 1 AS x FROM profiles WHERE user_id = ?", (user["id"],))
    return {"username": user["username"], "train_consent": bool(user["train_consent"]), "has_profile": bool(has)}

def delete_photos(c, uid):
    c.run("DELETE FROM feedback WHERE user_id = ?", (uid,))   # the stored images cascade

@app.put("/api/me/consent")
def set_consent(body: Consent, user=me):
    with db.connect() as c:
        c.run("UPDATE users SET train_consent = ? WHERE id = ?", (int(body.train_consent), user["id"]))
        if not body.train_consent: delete_photos(c, user["id"])    # withdrawal removes stored photos
    return {"train_consent": body.train_consent}

@app.get("/api/me/export")
def export(user=me):
    uid = user["id"]
    with db.connect() as c:
        q = lambda sql: c.all(sql, (uid,))
        prof = c.one("SELECT data FROM profiles WHERE user_id = ?", (uid,))
        return {"account": {k: user[k] for k in ("username","created_at","consent_version","consent_at","train_consent")},
                "profile": json.loads(prof["data"]) if prof else None,
                "weights": q("SELECT day, weight_kg FROM weights WHERE user_id = ? ORDER BY day"),
                "meals": q("SELECT day, time, meal, food, grams, nutrients FROM meal_logs WHERE user_id = ? ORDER BY day, time"),
                "workouts": q("SELECT day, time, kind, minutes, kcal, source, steps FROM workouts WHERE user_id = ? ORDER BY day, time"),
                "photos": q("SELECT created_at, label, status, predictions FROM feedback WHERE user_id = ?")}

def erase(uid):
    with db.connect() as c:
        delete_photos(c, uid); c.run("DELETE FROM users WHERE id = ?", (uid,))   # other tables cascade

@app.post("/api/me/delete")
def delete_account(body: Confirm, user=me):
    auth.throttle("del:" + user["id"], 10)
    if not auth.verify_password(body.password, user["pw_hash"]): raise HTTPException(403, "Wrong password")
    erase(user["id"]); return {"deleted": True}

# ---------- Admin: food table and model updates (header X-Admin-Token) ----------
def admin(x_admin_token: str = Header(default="")):
    if len(ADMIN_TOKEN) < 24 or not hmac.compare_digest(x_admin_token.encode(), ADMIN_TOKEN.encode()):
        raise HTTPException(403, "Admin access denied")
    return True

@app.get("/api/admin/stats")
def stats(ok=Depends(admin)):
    with db.connect() as c:
        n = lambda sql: c.one(sql)["n"]
        return {"users": n("SELECT COUNT(*) AS n FROM users"), "meal_logs": n("SELECT COUNT(*) AS n FROM meal_logs"),
                "photos": c.all("SELECT status, COUNT(*) AS n FROM feedback GROUP BY status"),
                "example_photos": n("SELECT COUNT(*) AS n FROM photo_seed"), "photo_ai": vision.MODEL if vision.external_enabled() else None,
                "foods": len(F), "models": ml.registry()}

@app.post("/api/admin/foods")
def upload_foods(file: UploadFile = File(...), ok=Depends(admin)):
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD: raise HTTPException(413, "File too large")
    try: text = data.decode("utf-8-sig"); new, _ = parse_foods(text)
    except (UnicodeDecodeError, ValueError, csv.Error) as e: raise HTTPException(400, f"foods.csv rejected: {e}")
    db.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if FOODS_CSV.exists(): FOODS_CSV.replace(FOODS_CSV.with_name(f"foods.{now():%Y%m%d-%H%M%S}.bak.csv"))
    tmp = FOODS_CSV.with_suffix(".tmp"); tmp.write_text(text, encoding="utf-8"); tmp.replace(FOODS_CSV); load_foods()
    return {"loaded": len(new), "total_foods": len(F)}

@app.post("/api/admin/model/{version}")
def activate_model(version: str, ok=Depends(admin)):
    try: ml.activate(version)
    except ValueError as e: raise HTTPException(400, str(e))
    return ml.registry()

@app.post("/api/admin/rollback")
def rollback_model(ok=Depends(admin)):
    try: ml.rollback()
    except ValueError as e: raise HTTPException(400, str(e))
    return ml.registry()

BASE_F, BASE_FRUITS = dict(F), set(FRUITS)
load_foods()
reference.index(set(F))

@app.middleware("http")
async def refresh_and_secure(request: Request, call_next):
    load_foods()
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"): response.headers["Cache-Control"] = "no-store"
    return response

@app.get("/api/health")
def health():
    with db.connect() as c: c.run("SELECT 1")
    return {"ok": True, "model": ml.registry()["active"], "foods": len(F), "reference_foods": len(reference.FOODS)}

app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
@app.get("/privacy")
def privacy(): return FileResponse(BASE / "static/privacy.html")
@app.get("/delete-account")
def delete_page(): return FileResponse(BASE / "static/delete-account.html")
@app.get("/")
def index(): return FileResponse(BASE / "static/index.html")
