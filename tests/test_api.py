"""End-to-end check against a running server:  BASE=http://127.0.0.1:8000 ADMIN_TOKEN=... python tests/test_api.py
Creates throw-away accounts and uploads a one-row food table: run it on a TEST server only."""
import io, os, secrets, requests
from PIL import Image
B = os.getenv("BASE", "http://127.0.0.1:8000"); ADM = {"X-Admin-Token": os.environ["ADMIN_TOKEN"]}; n = 0
def check(cond, what):
    global n; assert cond, what; n += 1
def call(m, path, tok=None, code=200, **kw):
    if tok: kw["headers"] = {"Authorization": "Bearer " + tok}
    r = requests.request(m, B + path, **kw); check(r.status_code == code, f"{m} {path}: {r.status_code} {r.text[:300]}")
    return r.json() if "json" in r.headers.get("content-type", "") else r.text

tag = secrets.token_hex(3); PW = "correct horse 1"
reg = lambda name, **kw: {"username": name, "password": PW, "consent": True, "adult": True, **kw}
call("GET", "/api/health")
for page in ("/", "/privacy", "/delete-account", "/static/logo.png"): call("GET", page)
for path in ("/api/me", "/api/dashboard", "/api/me/export", "/api/plan"): call("GET", path, code=401)
call("POST", "/api/auth/register", code=400, json={**reg("x" + tag), "consent": False})
call("POST", "/api/auth/register", code=422, json={**reg("y" + tag), "password": "short"})
a = call("POST", "/api/auth/register", json=reg("alice" + tag, train_consent=True))["token"]
b = call("POST", "/api/auth/register", json=reg("bob" + tag))["token"]
call("POST", "/api/auth/register", code=409, json=reg("ALICE" + tag))
call("POST", "/api/auth/login", code=401, json={"username": "alice" + tag, "password": "wrong password"})
call("POST", "/api/auth/login", json={"username": "Alice" + tag, "password": PW})
call("GET", "/api/dashboard", a, code=404)
prof = dict(age=30, sex="F", height_cm=160, weight_kg=60, diet="veg", conditions=["diabetes"], allergies=["milk"], state="Karnataka")
call("POST", "/api/profile", a, json=prof); call("POST", "/api/profile", a, json={**prof, "weight_kg": 59})
call("POST", "/api/profile", a, code=422, json={**prof, "conditions": ["diabetic"]})
call("POST", "/api/profile", a, code=400, json={**prof, "sex": "M", "conditions": ["pregnancy"]})
call("POST", "/api/profile", b, json={**prof, "conditions": [], "allergies": []})
lose = call("POST", "/api/profile", b, json={**prof, "conditions": ["pregnancy"], "goal": "lose"})["targets"]["kcal"]
keep = call("POST", "/api/profile", b, json={**prof, "conditions": ["pregnancy"]})["targets"]["kcal"]
check(lose == keep, "pregnancy must not create a deficit")
check(call("GET", "/api/profile", a)["profile"]["weight_kg"] == 59, "profile saved")
plan = call("GET", "/api/plan?days=30", a)["plan"]; foods = {i["food"] for d in plan for m in d["meals"] for i in m["items"]}
check(not foods & {"milk", "paneer", "curd", "buttermilk", "vegetable raita", "curd rice", "kadhi", "gulab jamun"}, f"dairy in plan {foods}")
r = call("POST", "/api/log", a, json={"food": "paneer", "grams": 50}); check(r["warnings"][0]["level"] == "AVOID", "allergy warning")
call("POST", "/api/log", a, code=422, json={"food": "idli", "grams": -5})
call("POST", "/api/log", a, code=404, json={"food": "nothing", "grams": 5})
item = r["items"][0]["id"]
check(call("GET", "/api/dashboard", b)["items"] == [], "users are isolated")
call("DELETE", "/api/log/" + item, b); check(len(call("GET", "/api/dashboard", a)["items"]) == 1, "other user cannot delete")
call("POST", "/api/workout", a, json={"kind": "walking", "minutes": 30})
for path in ("/api/suggest", "/api/alerts", "/api/guide", "/api/workouts/types", "/api/states", "/api/foods"): call("GET", path, a)
buf = io.BytesIO(); Image.new("RGB", (80, 60), "green").save(buf, "PNG"); png = buf.getvalue()
up = lambda tok, data=png, code=200: call("POST", "/api/analyze", tok, code=code, files={"file": ("m.png", data)})
pid = up(a)["photo_id"]; check(pid, "consented photo stored"); check(up(b)["photo_id"] is None, "no consent, no storage")
up(a, b"not an image", 400); up(a, b"0" * (8 * 1024 * 1024 + 1), 413)
call("POST", "/api/log", a, json={"food": "idli", "grams": 100, "photo_id": pid})
exp = call("GET", "/api/me/export", a); check(exp["photos"][0]["label"] == "idli" and exp["photos"][0]["status"] == "labelled", "label saved")
check(len(exp["weights"]) == 1 and len(exp["meals"]) == 2 and "pw_hash" not in str(exp), "export")
call("POST", "/api/log", a, json={"food": "sambar", "grams": 100, "photo_id": pid})
check(call("GET", "/api/me/export", a)["photos"][0]["status"] == "mixed", "mixed photo excluded")
call("PUT", "/api/me/consent", a, json={"train_consent": False}); check(call("GET", "/api/me/export", a)["photos"] == [], "withdrawal deletes")
# USDA reference foods
prof2 = {**prof, "conditions": ["hypertension", "kidney"], "allergies": ["egg"]}
c = call("POST", "/api/auth/register", json=reg("carol" + tag))["token"]; call("POST", "/api/profile", c, json=prof2)
check(call("GET", "/api/health")["reference_foods"] > 5000, "reference data loaded")
hits = [f["name"] for f in call("GET", "/api/foods?q=paratha")]; check("bread, paratha" in hits, f"search {hits}")
det = call("GET", "/api/food?name=guava", c); check(det["portions"] and det["sodium"] >= 0 and det["kcal"] == round(50*det["serving_g"]/100, 1), "app values kept, extras added")
call("GET", "/api/food?name=zzzz", c, code=404)
empty = call("POST", "/api/log", c, json={"food": "ragi mudde", "grams": 100})["extras"]; check(empty["counted"] == 0 and empty["items"] == 1, "unknown is not counted")
r = call("POST", "/api/log", c, json={"food": "Orange, raw", "grams": 150}); check(any(w["level"] == "AVOID" for w in r["warnings"]), "similar food warning")
check(r["fruit_g"] == 0, "avoided fruit not counted")
r = call("POST", "/api/log", c, json={"food": "egg, whole, boiled or poached", "grams": 50}); check(r["warnings"][0]["level"] == "AVOID", "reference allergy")
r = call("POST", "/api/log", c, json={"food": "papad", "grams": 400}); check(r["extras"]["counted"] == 3 and r["extras"]["estimates"] == 1, "coverage")
al = call("GET", "/api/alerts", c)["alerts"]; check(any("Sodium is about" in x["msg"] for x in al), f"sodium alarm {al}")
plan2 = call("GET", "/api/plan?days=7", c)["plan"]; check(all("," not in i["food"] for d in plan2 for m in d["meals"] for i in m["items"]), "plans use app foods only")
call("POST", "/api/me/delete", c, json={"password": PW})

# State comparison
e = call("POST", "/api/auth/register", json=reg("dina" + tag))["token"]
call("GET", "/api/state-compare", e, code=404)
for state, has, note in (("Karnataka", True, False), ("Telangana", True, True), ("Northeast (other states)", False, True)):
    call("POST", "/api/profile", e, json={**prof, "state": state}); s = call("GET", "/api/state-compare", e)
    check((s["compare"][0]["state"] is not None) == has and bool(s["note"]) == note, f"survey area {state}")
call("POST", "/api/log", e, json={"food": "idli", "grams": 100})
s = call("GET", "/api/state-compare", e); check(s["days"] == 0 and s["compare"][0]["you"] is None and s["compare"][0]["india"] == 2112, "today excluded")
for st in call("GET", "/api/states"):
    call("POST", "/api/profile", e, json={**prof, "state": st["state"]})
    check(st["state"] == "Northeast (other states)" or call("GET", "/api/state-compare", e)["compare"][0]["state"], "mapped " + st["state"])
call("POST", "/api/me/delete", e, json={"password": PW})

# National context
x = call("GET", "/api/india-context"); h = {i["label"]: i["percent"] for i in x["health"]}
check(h["Anaemia among women aged 15-49"] == 53.7 and h["Obesity among adults (18+)"] == 8 and x["last_year"] == "2024", f"context {h}")
check(next(s for s in x["supply"] if s["nutrient"].startswith("Calcium"))["last"] == 848, "supply figure")

# Food variety and diet cost
cost = call("GET", "/api/india-context")["diet_cost"]; check(cost["rupees_per_day"] == 81.4 and cost["unaffordable_percent"] == 35.5, f"cost {cost}")
w = call("POST", "/api/auth/register", json=reg("esha" + tag))["token"]
base = dict(age=30, sex="F", height_cm=160, weight_kg=60, diet="veg", allergies=["milk"])
for change in ({"sex": "M"}, {"age": 50}, {"conditions": ["pregnancy"]}):
    call("POST", "/api/profile", w, json={**base, **change}); check(call("GET", "/api/diversity", w)["applies"] is False, f"not applicable {change}")
call("POST", "/api/profile", w, json=base); v = call("GET", "/api/diversity", w); check(v["applies"] and v["today"]["score"] == 0, "empty")
ideas = {i for m in v["missing"] for i in m["ideas"]}; check(not ideas & {"milk", "curd", "paneer", "boiled egg", "chicken curry"}, f"ideas respect diet and allergy {ideas}")
for food, grams in (("idli", 120), ("spinach sabzi", 100), ("mango", 100), ("almonds", 10), ("guava", 14), ("jalebi", 50), ("pizza, cheese, from frozen, thin crust", 100)):
    r = requests.post(B + "/api/log", headers={"Authorization": "Bearer " + w}, json={"food": food, "grams": grams})
    if r.status_code != 200: check(food.startswith("pizza"), r.text)
v = call("GET", "/api/diversity", w)["today"]; check(set(v["met"]) == {"grain", "pulse", "leafy", "vita"} and v["score"] == 4, f"15 g rule {v}")
call("POST", "/api/log", w, json={"food": "almonds", "grams": 6}); call("POST", "/api/log", w, json={"food": "Bananas, raw" if False else "banana, raw", "grams": 80})
v = call("GET", "/api/diversity", w)["today"]; check({"nut", "fruit"} <= set(v["met"]) and v["score"] == 6, f"amounts add up {v}")
call("POST", "/api/me/delete", w, json={"password": PW})

call("GET", "/api/admin/stats", code=403); call("GET", "/api/admin/stats", code=403, headers={"X-Admin-Token": "bad"})
call("GET", "/api/admin/stats", headers=ADM)
head = "name,kcal,protein,carb,fat,fiber,iron,calcium,serving_g,diet,meals,is_fruit\n"
call("POST", "/api/admin/foods", code=400, headers=ADM, files={"file": ("f.csv", head + "<img>,1,1,1,1,1,1,1,1,veg,,0\n")})
call("POST", "/api/admin/foods", code=400, headers=ADM, files={"file": ("f.csv", head + "x,nan,1,1,1,1,1,1,1,veg,,0\n")})
call("POST", "/api/admin/foods", headers=ADM, files={"file": ("f.csv", head + "test ragi java,60,2,12,0.5,1,1,80,200,veg,b,0\n")})
check(call("GET", "/api/foods?q=ragi java"), "new food live without restart")
call("POST", "/api/admin/model/nope", code=400, headers=ADM); call("POST", "/api/admin/rollback", code=400, headers=ADM)
call("POST", "/api/me/delete", a, code=403, json={"password": "wrong password"})
call("POST", "/api/auth/logout", b); call("GET", "/api/me", b, code=401)
call("POST", "/api/me/delete", a, json={"password": PW}); call("GET", "/api/me", a, code=401)
call("POST", "/api/auth/login", code=401, json={"username": "alice" + tag, "password": PW})
for _ in range(10): requests.post(B + "/api/auth/login", json={"username": "bob" + tag, "password": "wrong password"})
call("POST", "/api/auth/login", code=429, json={"username": "bob" + tag, "password": PW})
print(f"OK: {n} checks passed")
