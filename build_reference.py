"""Build reference/fndds.json.gz from USDA FNDDS "At A Glance" spreadsheets (public domain, CC0).
  python build_reference.py NUTRIENTS.xlsx FOODS_AND_BEVERAGES.xlsx PORTIONS.xlsx [--release 2021-2023]
Needs openpyxl. Re-run for each new USDA release, then redeploy."""
import argparse, gzip, json
from pathlib import Path
import openpyxl
import reference

HEADERS = {"kcal": "Energy (kcal)", "protein": "Protein (g)", "carb": "Carbohydrate (g)", "fat": "Total Fat (g)",
  "fiber": "Fiber, total dietary (g)", "iron": "Iron (mg)", "calcium": "Calcium (mg)", "sodium": "Sodium (mg)",
  "potassium": "Potassium (mg)", "phosphorus": "Phosphorus (mg)", "sugar": "Sugars, total (g)",
  "satfat": "Fatty acids, total saturated (g)", "cholesterol": "Cholesterol (mg)", "vitc": "Vitamin C (mg)",
  "folate": "Folate, DFE (mcg_DFE)", "b12": "Vitamin B-12 (mcg)", "alcohol": "Alcohol (g)"}
SKIP_CATEGORIES = ("baby", "formula", "human milk")     # adult app

def table(path):
    """Rows as dicts. Row 1 is a title, row 2 the column names."""
    rows = openpyxl.load_workbook(path, read_only=True).worksheets[0].iter_rows(values_only=True)
    next(rows); head = [" ".join(str(h).split()) for h in next(rows)]
    for r in rows:
        if r[0] is not None: yield dict(zip(head, r))

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("nutrients"); ap.add_argument("foods"); ap.add_argument("portions"); ap.add_argument("--release", default="2021-2023")
    a = ap.parse_args()
    alt = {r["Food code"]: r["Additional food description"] or "" for r in table(a.foods)}
    portions = {}
    for r in table(a.portions):
        portions.setdefault(r["Food code"], []).append([str(r["Portion description"]), float(r["Portion weight (g)"] or 0)])
    out, names = [], set()
    for r in table(a.nutrients):
        code, name, cat = r["Food code"], " ".join(r["Main food description"].split()), r["WWEIA Category description"]
        if cat.lower().startswith(SKIP_CATEGORIES) or "as ingredient" in name.lower(): continue
        vals = [r[HEADERS[k]] for k in reference.FIELDS]
        if any(not isinstance(v, (int, float)) or v < 0 for v in vals): raise SystemExit(f"Bad value for {code} {name}")
        if name.lower() in names: raise SystemExit(f"Duplicate name: {name}")
        names.add(name.lower())
        ps = portions.get(code, [])
        usual = next((g for d, g in ps if d == "Quantity not specified" and g > 0), 100)
        useful = [[d, g] for d, g in ps if g > 0 and d != "Quantity not specified"]
        out.append([code, name, alt.get(code, ""), cat, vals, usual, useful])
    missing = {m[0] for m in reference.MATCHES.values()} - {f[0] for f in out}
    if missing: raise SystemExit(f"Food codes used in reference.MATCHES are missing: {missing}")
    reference.PATH.parent.mkdir(exist_ok=True)
    with gzip.open(reference.PATH, "wt", encoding="utf-8") as f:
        json.dump({"source": f"USDA FNDDS {a.release}", "fields": reference.FIELDS, "foods": out}, f, separators=(",", ":"))
    print(f"{len(out)} foods written to {reference.PATH} ({reference.PATH.stat().st_size//1024} KB)")

if __name__ == "__main__":
    main()
