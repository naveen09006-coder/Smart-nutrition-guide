"""Server-side admin tool.
  python admin.py stats
  python admin.py reset-password USERNAME
  python admin.py delete-user USERNAME
  python admin.py export-training OUT_DIR      # consented, labelled photos -> OUT_DIR/<food>/*.jpg
  python admin.py purge-photos [DAYS]          # delete never-labelled photos older than DAYS (default 7)
  python admin.py models | activate VERSION | rollback
"""
import datetime as dt, json, secrets, shutil, sys
from pathlib import Path
import auth, db, ml

UPLOADS = db.DATA_DIR / "uploads"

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
    shutil.rmtree(UPLOADS / uid, ignore_errors=True); print("Deleted", name)

def export_training(out):
    out = Path(out)
    if out.exists() and any(out.iterdir()): sys.exit("OUT_DIR must be new or empty, so deleted or withdrawn photos never linger")
    with db.connect() as c:
        rows = c.all("SELECT f.id, f.image, f.label FROM feedback f JOIN users u ON u.id = f.user_id "
                     "WHERE f.status = 'labelled' AND u.train_consent = 1")
    n = 0
    for r in rows:
        src = UPLOADS / r["image"]
        if not src.exists(): continue
        d = out / r["label"].replace("/", "-"); d.mkdir(parents=True, exist_ok=True); shutil.copy(src, d / f"{r['id']}.jpg"); n += 1
    print(f"Exported {n} photos to {out}. Check the labels by eye before training.")

def purge_photos(days="7"):
    cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=int(days)))
    n = 0
    with db.connect() as c:
        for r in c.all("SELECT id, image, created_at FROM feedback WHERE status <> 'labelled'"):
            if dt.datetime.fromisoformat(r["created_at"]) < cutoff:
                (UPLOADS / r["image"]).unlink(missing_ok=True); c.run("DELETE FROM feedback WHERE id = ?", (r["id"],)); n += 1
    print("Purged", n, "photos")

def models(): print(json.dumps(ml.registry(), indent=2))
def activate(v): ml.activate(v); print("Active model:", v)
def rollback(): print("Rolled back to", ml.rollback())

CMDS = {"stats": stats, "reset-password": reset_password, "delete-user": delete_user, "export-training": export_training,
        "purge-photos": purge_photos, "models": models, "activate": activate, "rollback": rollback}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in CMDS: sys.exit(__doc__)
    db.init(); CMDS[sys.argv[1]](*sys.argv[2:])
