"""Write food_comparison.csv: the app's per-100 g values next to the matched USDA values, for dietitian review."""
import csv, os, tempfile
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())   # do not touch real data
import main, reference

with open("food_comparison.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["app food","usda food","usda code","match kind"] + [f"{k} {s}" for k in reference.CORE for s in ("app","usda","diff %")]
               + [f"usda {k}" for k in reference.EXTRA])
    for name, (code, kind) in reference.MATCHES.items():
        item, app = reference.BY_CODE[code], main.BASE_F[name]
        row = [name, item["name"], code, kind]
        for i, k in enumerate(reference.CORE):
            row += [app[i], item[k], round(100*(item[k]-app[i])/app[i]) if app[i] else ""]
        w.writerow(row + [item[k] for k in reference.EXTRA])
print("Wrote food_comparison.csv")
