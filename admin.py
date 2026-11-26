"""Server-side admin tool.
  python admin.py stats
  python admin.py reset-password USERNAME
  python admin.py delete-user USERNAME
  python admin.py import-photos DIR            # your own example photos, DIR/<food name>/*.jpg
  python admin.py export-training OUT_DIR      # consented + example photos -> OUT_DIR/<food>/*.jpg
  python admin.py purge-photos [DAYS]          # delete never-labelled photos older than DAYS (default 7)
  python admin.py models | activate VERSION | rollback
"""
import base64, datetime as dt, hashlib, json, secrets, sys
from pathlib import Path
import auth, db, ml

def find(c, name):
    u = c.one("SELECT id FROM users WHERE username = ?", (name.lower(),))
    if not u: sys.exit("No such user")
    return u["id"]

def stats():
    with db.connect() as c:
        print("users:", c.one("SELECT COUNT(*) AS n FROM users")["n"])
        for r in c.all("SELECT label, COUNT(*) AS n FROM feedback WHERE status = 'labelled' GROUP BY label ORDER BY n DESC"):
            print(f"  {r['label']}: {r['n']} photos")

def reset_password(name):
    temp = secrets.token_urlsafe(9)
    with db.connect() as c:
        uid = find(c, name)
        c.run("UPDATE users SET pw_hash = ? WHERE id = ?", (auth.hash_password(temp), uid))
        c.run("DELETE FROM sessions WHERE user_id = ?", (uid,))
    print("Temporary password (share it securely):", temp)

def delete_user(name):
    with db.connect() as c:
        uid = find(c, name); c.run("DELETE FROM users WHERE id = ?", (uid,))
    print("Deleted", name)

def import_photos(folder):
    import main, vision                       # main knows the food names (needs requirements.txt installed)
    added, skipped = 0, []
    for d in sorted(p for p in Path(folder).iterdir() if p.is_dir()):
        food = main.known(d.name)
        if not food: skipped.append(d.name); continue
        for f in sorted(d.iterdir()):
            if f.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"): continue
            data = f.read_bytes(); pid = hashlib.sha256(data).hexdigest()[:32]
            try: img, jpeg = vision.prepare(data, 512)
            except Exception: print("Not a readable image:", f); continue
            with db.connect() as c:
                added += c.run("INSERT INTO photo_seed VALUES (?,?,?,?,?) ON CONFLICT (id) DO NOTHING",
                    (pid, food, vision.features(img), base64.b64encode(jpeg).decode(), dt.datetime.now(dt.timezone.utc).isoformat())).rowcount
    print("Added", added, "example photos")
    if skipped: print("Skipped folders (not a food name in the app):", ", ".join(skipped))

def export_training(out):
    out = Path(out)
    if out.exists() and any(out.iterdir()): sys.exit("OUT_DIR must be new or empty, so deleted or withdrawn photos never linger")
    with db.connect() as c:
        rows = c.all("SELECT f.id, f.label, p.jpeg FROM feedback f JOIN users u ON u.id = f.user_id JOIN photo_data p ON p.id = f.id "
                     "WHERE f.status = 'labelled' AND u.train_consent = 1")
        rows += c.all("SELECT id, label, jpeg FROM photo_seed")
    mixed = sum("|" in r["label"] for r in rows)
    rows = [r for r in rows if "|" not in r["label"]]     # the classifier trainer needs one dish per photo
    if mixed: print("Left out", mixed, "photos that show several foods")
    for r in rows:
        d = out / r["label"].replace("/", "-"); d.mkdir(parents=True, exist_ok=True)
        (d / f"{r['id']}.jpg").write_bytes(base64.b64decode(r["jpeg"]))
    print(f"Exported {len(rows)} photos to {out}. Check the labels by eye before training.")

def purge_photos(days="7"):
    cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=int(days)))
    n = 0
    with db.connect() as c:
        for r in c.all("SELECT id, created_at FROM feedback WHERE status <> 'labelled'"):
            if dt.datetime.fromisoformat(r["created_at"]) < cutoff:
                c.run("DELETE FROM feedback WHERE id = ?", (r["id"],)); n += 1
    print("Purged", n, "photos")

def models(): print(json.dumps(ml.registry(), indent=2))
def activate(v): ml.activate(v); print("Active model:", v)
def rollback(): print("Rolled back to", ml.rollback())

CMDS = {"stats": stats, "reset-password": reset_password, "delete-user": delete_user, "export-training": export_training,
        "import-photos": import_photos,
        "purge-photos": purge_photos, "models": models, "activate": activate, "rollback": rollback}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in CMDS: sys.exit(__doc__)
    db.init(); CMDS[sys.argv[1]](*sys.argv[2:])
