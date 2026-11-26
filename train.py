"""Fine-tune the food photo model and register it as a new version.
  python train.py --data DATASET_DIR [--data MORE_DIR] [--epochs 5] [--unfreeze]
DATASET_DIR/<food name>/*.jpg ; folder names must equal food names in the app (e.g. "plain dosa").
Combine a curated base dataset with 'admin.py export-training' output, so every dish stays covered.
About 15% of images (chosen by file content, so the split is stable) are held out and never trained on.
The new model is activated only if it covers every dish the current fine-tuned model knows and
scores at least as well on the held-out images. Needs: pip install -r requirements-ml.txt"""
import argparse, collections, datetime as dt, hashlib, random, sys
from pathlib import Path
import ml

EXT = {".jpg", ".jpeg", ".png", ".webp"}

def scan(dirs, min_images):
    items, seen = collections.defaultdict(list), set()
    for d in dirs:
        for f in sorted(Path(d).glob("*/*")):
            if f.suffix.lower() not in EXT: continue
            digest = hashlib.sha256(f.read_bytes()).hexdigest()
            if digest in seen: continue
            seen.add(digest); items[f.parent.name.strip().lower()].append((f, digest))
    for name in [k for k, v in items.items() if len(v) < min_images]:
        print(f"skipping '{name}': only {len(items.pop(name))} images (need {min_images})")
    train, test = [], []
    for name, files in items.items():
        files.sort(key=lambda x: x[1])
        held = [x for x in files if int(x[1][:8], 16) % 100 < 15] or files[:1]
        test += [(f, name) for f, _ in held]; train += [(x[0], name) for x in files if x not in held]
    return sorted(items), train, test

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", action="append", required=True); ap.add_argument("--epochs", type=int, default=5)
    ap.add_argument("--batch", type=int, default=16); ap.add_argument("--lr", type=float, default=0)
    ap.add_argument("--min-images", type=int, default=20); ap.add_argument("--unfreeze", action="store_true", help="train all layers (GPU advised)")
    ap.add_argument("--allow-drop", action="store_true", help="allow activation even if some dishes are no longer covered")
    a = ap.parse_args()
    labels, train, test = scan(a.data, a.min_images)
    if len(labels) < 2: sys.exit("Need at least 2 dishes with enough images")
    import torch
    from PIL import Image
    from transformers import AutoImageProcessor, AutoModelForImageClassification
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    reg = ml.registry(); active = reg["active"]
    source = ml.BASE_MODEL if active == "base" else str(ml.MODELS_DIR / active)
    proc = AutoImageProcessor.from_pretrained(source)
    model = AutoModelForImageClassification.from_pretrained(source, num_labels=len(labels), id2label=dict(enumerate(labels)),
                label2id={n: i for i, n in enumerate(labels)}, ignore_mismatched_sizes=True).to(dev)
    if not a.unfreeze:
        for p in model.base_model.parameters(): p.requires_grad = False
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr or (3e-5 if a.unfreeze else 1e-3))
    load = lambda batch: proc(images=[Image.open(f).convert("RGB") for f, _ in batch], return_tensors="pt").to(dev)
    for epoch in range(a.epochs):
        model.train(); random.shuffle(train); total = 0.0
        for i in range(0, len(train), a.batch):
            batch = train[i:i+a.batch]; y = torch.tensor([labels.index(n) for _, n in batch], device=dev)
            loss = model(**load(batch), labels=y).loss; loss.backward(); opt.step(); opt.zero_grad(); total += loss.item()*len(batch)
        print(f"epoch {epoch+1}/{a.epochs} loss {total/len(train):.3f}")

    def accuracy(m, pr):
        m.eval(); hit = 0
        for i in range(0, len(test), a.batch):
            batch = test[i:i+a.batch]
            with torch.no_grad():
                out = m(**pr(images=[Image.open(f).convert("RGB") for f, _ in batch], return_tensors="pt").to(dev)).logits.argmax(-1)
            hit += sum(m.config.id2label[int(j)].replace("_", " ").lower() == n for j, (_, n) in zip(out, batch))
        return hit/len(test)

    new_acc = accuracy(model, proc)
    old = AutoModelForImageClassification.from_pretrained(source).to(dev)
    old_acc = accuracy(old, AutoImageProcessor.from_pretrained(source))
    version = "food-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S"); out = ml.MODELS_DIR / version
    model.save_pretrained(out); proc.save_pretrained(out)
    ml.register(version, {"created": dt.datetime.now().isoformat(timespec="seconds"), "base": active, "dishes": labels,
                          "train_images": len(train), "test_images": len(test),
                          "accuracy": round(new_acc, 4), "previous_accuracy": round(old_acc, 4)})
    dropped = sorted(set(reg["versions"].get(active, {}).get("dishes", [])) - set(labels))
    print(f"held-out accuracy: new {new_acc:.1%} vs current {old_acc:.1%} on {len(test)} images")
    if dropped: print("Dishes the new model no longer covers:", ", ".join(dropped))
    if new_acc >= old_acc and (not dropped or a.allow_drop):
        ml.activate(version); print("Activated", version)
    else:
        print(f"Saved {version} but NOT activated. To force it: python admin.py activate {version}")

if __name__ == "__main__":
    main()
