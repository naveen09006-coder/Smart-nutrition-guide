"""Photo model registry. models/registry.json names the active version; changes apply without a restart."""
import io, json, logging, os, threading
from pathlib import Path
import db

log = logging.getLogger("nutriscan.ml")
MODELS_DIR = Path(os.getenv("MODELS_DIR", db.DATA_DIR / "models"))
BASE_MODEL = os.getenv("BASE_MODEL", "nateraw/food")
_lock = threading.Lock()
_loaded = (None, None)   # (version, pipeline)

def registry() -> dict:
    f = MODELS_DIR / "registry.json"
    return json.loads(f.read_text()) if f.exists() else {"active": "base", "previous": None, "versions": {}}

def _write(reg: dict):
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = MODELS_DIR / "registry.tmp"; tmp.write_text(json.dumps(reg, indent=2)); tmp.replace(MODELS_DIR / "registry.json")

def register(version: str, info: dict):
    reg = registry(); reg["versions"][version] = info; _write(reg)

def activate(version: str):
    reg = registry()
    if version != "base":
        if version not in reg["versions"]: raise ValueError(f"Unknown model version: {version}")
        if not (MODELS_DIR / version / "config.json").exists(): raise ValueError(f"Model files missing for {version}")
    if version != reg["active"]: reg["previous"], reg["active"] = reg["active"], version
    _write(reg)

def rollback() -> str:
    prev = registry().get("previous")
    if not prev: raise ValueError("No previous version to roll back to")
    activate(prev); return prev

def classify(data: bytes):
    """Returns (version, [(label, score)], available)."""
    global _loaded
    version = registry()["active"]
    try:
        from PIL import Image
        from transformers import pipeline
        with _lock:
            if _loaded[0] != version:
                source = BASE_MODEL if version == "base" else str(MODELS_DIR / version)
                _loaded = (version, pipeline("image-classification", model=source))
            clf = _loaded[1]
        img = Image.open(io.BytesIO(data)).convert("RGB")
        return version, [(r["label"].replace("_", " "), float(r["score"])) for r in clf(img, top_k=3)], True
    except ImportError:
        return version, [], False
    except Exception:
        log.exception("Photo recognition failed (model %s)", version)
        return version, [], False
