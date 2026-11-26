"""Build reference/india_context.json (national context) from three FAOSTAT bulk zips:
  python build_india_context.py Supply_Utilization_Accounts_Food_and_Diet_..zip Food_Security_Data_..zip Cost_Affordability_Healthy_Diet_..zip
Standard library only."""
import csv, io, json, sys, zipfile
from pathlib import Path

OUT = Path(__file__).parent / "reference" / "india_context.json"
# SUA indicator code -> (label, unit). Only indicators that cover the whole diet are used.
SUPPLY = {"4003": ("Energy", "kcal"), "4004": ("Protein", "g"), "4005": ("Fat", "g"), "4007": ("Fibre", "g"),
          "4009": ("Calcium", "mg"), "4010": ("Iron", "mg"), "4015": ("Zinc", "mg"), "4013": ("Potassium", "mg")}
HEALTH = {"21043": "Anaemia among women aged 15-49", "21042": "Obesity among adults (18+)", "210041": "Undernourishment (all ages)"}

def india(path):
    z = zipfile.ZipFile(path)
    name = next(n for n in z.namelist() if n.endswith("(Normalized).csv"))
    return [r for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")) if r["Area"] == "India"]

def diet_cost(path):
    """Latest cost of a healthy diet in rupees and the share of people unable to afford it."""
    rows = india(path)
    def latest(item, unit):
        found = [r for r in rows if r["Item Code"] == item and r["Unit"] == unit and r["Value"]]
        if not found: sys.exit(f"Cost indicator {item} not found")
        return max(found, key=lambda r: r["Year"])
    cost, unable = latest("70041", "LCU/cap/d"), latest("7005", "%")
    return {"rupees_per_day": float(cost["Value"]), "cost_year": cost["Year"],
            "unaffordable_percent": float(unable["Value"]), "unaffordable_year": unable["Year"]}

def main(sua_path, security_path, cost_path):
    rows = [r for r in india(sua_path) if r["Food Group Code"] == "FG0" and r["Indicator Code"] in SUPPLY]
    if not rows: sys.exit("No India supply rows found")
    values = {(r["Indicator Code"], r["Year"]): float(r["Value"]) for r in rows}
    last = max(y for _, y in values); first = min(y for _, y in values)
    supply = [{"nutrient": f"{label} ({unit})", "first": values[(c, first)], "last": values[(c, last)]} for c, (label, unit) in SUPPLY.items()]
    health, sec = [], india(security_path)
    for code, label in HEALTH.items():
        found = [r for r in sec if r["Item Code"] == code and r["Element"] == "Value" and r["Value"]]
        if not found: sys.exit(f"Indicator {code} not found")
        r = max(found, key=lambda x: x["Year Code"])
        health.append({"label": label, "percent": float(r["Value"]), "period": r["Year"]})
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"first_year": first, "last_year": last, "supply": supply, "health": health,
                               "diet_cost": diet_cost(cost_path)}, indent=1), encoding="utf-8")
    print(f"Written {OUT}: supply {first}-{last}, {len(health)} health indicators")

if __name__ == "__main__":
    if len(sys.argv) != 4: sys.exit(__doc__)
    main(*sys.argv[1:])
