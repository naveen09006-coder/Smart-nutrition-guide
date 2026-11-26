"""Food recognition from photos, in two parts that can be used together:
1. Gemini (Google AI), used only when GEMINI_API_KEY is set and the user has agreed to send photos to Google.
2. Photo memory: compares a new photo with earlier photos whose food was confirmed. It needs no extra service
   and gets better as examples are added, but it only knows how things look (colour, layout, texture)."""
import base64, io, json, logging, math, os, urllib.error, urllib.request

log = logging.getLogger("nutriscan.vision")
KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
MATCH = float(os.getenv("PHOTO_MATCH", "0.86"))   # least similarity for a remembered photo to count

SAME = float(os.getenv("PHOTO_SAME", "0.93"))     # similarity at which a user's removal applies to a new photo

def external_enabled(): return bool(KEY)

def prepare(data: bytes, side=512):
    """Upright RGB image, at most `side` pixels, as (image, JPEG bytes). Re-encoding drops EXIF/GPS data."""
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB"); img.thumbnail((side, side))
    out = io.BytesIO(); img.save(out, "JPEG", quality=82)
    return img, out.getvalue()

# ---------- Photo memory ----------
def features(img) -> str:
    """A small description of the central part of the photo, as base64 text for the database."""
    from PIL import Image, ImageFilter
    w, h = img.size
    mid = img.crop((int(w*.1), int(h*.1), max(int(w*.9), 1), max(int(h*.9), 1))).resize((64, 64), Image.BILINEAR)
    colour = [0]*(12*4*3)                                   # hue x saturation x brightness histogram
    raw = mid.convert("HSV").tobytes()
    for i in range(0, len(raw), 3):
        colour[(raw[i]*12 >> 8)*12 + (raw[i+1]*4 >> 8)*3 + (raw[i+2]*3 >> 8)] += 1
    grid = list(mid.resize((4, 4), Image.BOX).tobytes())    # where the colours are
    grey = mid.convert("L").filter(ImageFilter.FIND_EDGES).crop((1, 1, 63, 63))
    edges = [0]*16                                          # how grainy or smooth
    for v in grey.tobytes(): edges[v >> 4] += 1
    part = lambda xs: [round(255*math.sqrt(x/(max(xs) or 1))) for x in xs]
    return base64.b64encode(bytes(part(colour) + grid + part(edges))).decode()

def _blocks(text):
    b = base64.b64decode(text)
    return b[:144], b[144:192], b[192:]

def _cos(a, b):
    n = math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
    return sum(x*y for x, y in zip(a, b))/n if n else 0.0

def similarity(a, b) -> float:
    (c1, g1, e1), (c2, g2, e2) = _blocks(a), _blocks(b)
    place = 1 - sum(abs(x - y) for x, y in zip(g1, g2))/(255*len(g1))
    return .6*_cos(c1, c2) + .25*place + .15*_cos(e1, e2)

def recall(query: str, examples, k=7, top=5):
    """examples: (confirmed foods separated by |, features), one per photo. Returns [(food, similarity)] from the closest ones."""
    near = sorted(((similarity(query, f), label) for label, f in examples), reverse=True)[:k]
    votes, best = {}, {}
    for s, labels in near:
        if s < MATCH: continue
        for label in labels.split("|"):
            votes[label] = votes.get(label, 0) + (s - MATCH + .02); best[label] = max(best.get(label, 0), s)
    if not votes: return []
    least = .4*max(votes.values())
    return [(label, round(best[label], 2)) for label in sorted(votes, key=votes.get, reverse=True) if votes[label] >= least][:top]

def mistakes(query: str, history, close=SAME):
    """history: (confirmed foods, suggested foods, features). Foods that users removed from very similar photos
    more often than they kept them."""
    removed, kept = {}, {}
    for labels, suggested, f in history:
        if similarity(query, f) < close: continue
        right = set(labels.split("|"))
        for food in right: kept[food] = kept.get(food, 0) + 1
        for food in set(suggested) - right: removed[food] = removed.get(food, 0) + 1
    return {food for food, n in removed.items() if n > kept.get(food, 0)}

# ---------- Gemini ----------
def gemini(jpeg: bytes, food_names):
    """Returns [(name, grams, confidence)]. Raises RuntimeError with a message safe to show."""
    prompt = ("List the foods and drinks visible in this meal photo (often Indian dishes). Use a name from this list when it "
              "fits: " + "; ".join(food_names) + ". Otherwise use a short common English name. Estimate the grams of each "
              'portion. Reply with JSON only: [{"food": "...", "grams": 100, "confidence": 0.8}]. At most 6 items. '
              "If there is no food, reply [].")
    body = {"contents": [{"parts": [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}},
                                    {"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": KEY})
    try:
        with urllib.request.urlopen(req, timeout=30) as r: reply = json.load(r)
        text = "".join(p.get("text", "") for p in reply["candidates"][0]["content"]["parts"] if not p.get("thought"))
        return parse(text)
    except urllib.error.HTTPError as e:
        log.warning("Gemini HTTP %s: %s", e.code, e.read()[:500])
        raise RuntimeError("The photo service is busy (limit reached). Try again later." if e.code == 429
                           else f"The photo service refused the request (error {e.code}).")
    except Exception:
        log.exception("Gemini request failed")
        raise RuntimeError("The photo service could not be reached.")

def parse(text: str):
    text = text.strip()
    if text.startswith("```"): text = text.strip("`").removeprefix("json")
    items = json.loads(text)
    if isinstance(items, dict): items = items.get("items") or items.get("foods") or []
    out = []
    for it in items[:6]:
        try:
            name = str(it["food"]).strip().lower()[:80]
            grams, conf = float(it.get("grams") or 0), float(it.get("confidence") or 0)
        except (KeyError, TypeError, ValueError, AttributeError): continue
        if name: out.append((name, min(max(grams, 0), 800) if math.isfinite(grams) else 0, min(max(conf, 0), 1) if math.isfinite(conf) else 0))
    return out
