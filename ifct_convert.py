"""Convert an IFCT 2017 table (xlsx/csv you obtain from NIN-ICMR) into foods.csv for NutriScan.
Usage: python ifct_convert.py IFCT2017.xlsx   (needs: pip install pandas openpyxl)
IMPORTANT: edit COLS to match the actual column headings in YOUR file. Check units against the file's notes
(IFCT lists energy in kJ and iron/calcium in mg per 100 g edible portion; I could not verify the layout offline)."""
import sys, pandas as pd
COLS = {"name": "Food Name", "kj": "Energy", "protein": "Protein", "carb": "Carbohydrate",
        "fat": "Total Fat", "fiber": "Total Dietary Fibre", "iron": "Iron", "calcium": "Calcium"}
SERVING_G = 100          # default; edit foods.csv later for realistic servings (e.g. idli 120, chapati 40)
FRUIT_WORDS = ("apple","banana","mango","guava","papaya","orange","grape","pomegranate","pineapple","sapota","melon","jackfruit","amla")
src = sys.argv[1]
df = pd.read_excel(src) if src.endswith(("xlsx", "xls")) else pd.read_csv(src)
out = pd.DataFrame({
    "name": df[COLS["name"]].astype(str).str.lower().str.strip(),
    "kcal": (pd.to_numeric(df[COLS["kj"]], errors="coerce") / 4.184).round(1),
    "protein": pd.to_numeric(df[COLS["protein"]], errors="coerce"), "carb": pd.to_numeric(df[COLS["carb"]], errors="coerce"),
    "fat": pd.to_numeric(df[COLS["fat"]], errors="coerce"), "fiber": pd.to_numeric(df[COLS["fiber"]], errors="coerce"),
    "iron": pd.to_numeric(df[COLS["iron"]], errors="coerce"), "calcium": pd.to_numeric(df[COLS["calcium"]], errors="coerce")}).dropna()
out["serving_g"] = SERVING_G; out["diet"] = "veg"   # set nonveg/egg for meat, fish, egg rows
out["meals"] = ""                                   # "" = loggable but not auto-planned; use b/l/s/d letters to allow planning
out["is_fruit"] = out["name"].apply(lambda n: int(any(w in n for w in FRUIT_WORDS)))
out.to_csv("foods.csv", index=False); print(len(out), "foods written to foods.csv - review diet/meals/serving columns, then upload it (see README)")
