"""Build reference/india_diet.json from the FAOSTAT bulk file
"Household Consumption and Expenditure Surveys: Food and Diet" (normalized CSV zip).
  python build_state_diet.py Household_..._All_Data_Normalized.zip
Uses the newest India survey in the file. Standard library only."""
import csv, io, json, sys, zipfile
from pathlib import Path

NUTRIENTS = {"3302": "kcal", "3303": "protein", "3304": "fat", "3306": "fiber", "3307": "calcium", "3308": "iron"}
FOOD_QUANTITY = "3300"
OUT = Path(__file__).parent / "reference" / "india_diet.json"

def main(path):
    z = zipfile.ZipFile(path)
    name = next(n for n in z.namelist() if n.endswith("(Normalized).csv"))
    rows = [r for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig"))
            if r["Survey Code"].startswith("356_") and r["Element"] == "Average"]
    if not rows: sys.exit("No India survey in this file")
    latest = max(r["Survey Code"] for r in rows); rows = [r for r in rows if r["Survey Code"] == latest]
    areas, note = {}, ""
    for r in rows:
        a = areas.setdefault(r["Geographic Level"].upper(), {"nutrients": {}, "foods": {}})
        code, value = r["Indicator Code"], float(r["Value"]); note = note or r["Note"]
        if r["Food Group Code"] == "FG0" and code in NUTRIENTS: a["nutrients"][NUTRIENTS[code]] = value
        elif code == FOOD_QUANTITY and r["Food Group Code"] not in ("FG0", "FGD"): a["foods"][r["Food Group"]] = value
    bad = [k for k, a in areas.items() if set(a["nutrients"]) != set(NUTRIENTS.values())]
    if bad: sys.exit(f"Incomplete data for {bad}")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"survey": rows[0]["Survey"], "note": note, "areas": areas}, indent=1), encoding="utf-8")
    print(f"{rows[0]['Survey']}: {len(areas)} areas written to {OUT}")

if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
