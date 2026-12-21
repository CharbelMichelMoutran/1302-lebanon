"""Stream Mapillary Vistas v2.0 from its download URL and convert it to a YOLO
detection dataset, without ever storing the 29 GB zip on disk.

Output: /kaggle/working/vistas_yolo.tar containing
    images/{train,val}/*.jpg   (long side resized to MAX_SIDE)
    labels/{train,val}/*.txt   (YOLO format, normalized xywh)
    data.yaml
"""
import io
import json
import os
import subprocess
import sys
import tarfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "stream-unzip"], check=True)

import requests
from PIL import Image
from stream_unzip import stream_unzip

# Vistas v2.0 research edition. Signed link, expires 2027-01-17.
URL = (
    "https://scontent.fbey14-1.fna.fbcdn.net/m1/v/t6/AQOOcvUUvQN8wtSffeguK_gO5v0_tW02hGXU2Vo2qrW-6fEqNBVHaY34eJhQ7LCM2fnv8GfoVPMoM5-E62Xe-oxO2g05jdPcbfsoIC-wxHhFoVQUi27ymOAbPHkhyaqZWj1YvyDCxHhZ77OJ9emqdjGumhaRjJwmCZsOuzdVYAujf-MG9cakSv2Ez9Uj.zip"
    "?_nc_gid=ZIaf-EYiYAhVjKUtrgnY2w&_nc_oc=Adrk-JzzrFU3zjuVumMMMV_nsqqDTEXGhLP-rWN5hpVmOJjrZJuZkNbTRnD-V0ZzR9k"
    "&ccb=10-5&oh=00_AQV-pTcV1unzEeOjelTLWGdRRBxWF5Dl1UiIaN7THOOeWA&oe=6B4CC5BE&_nc_sid=6de079"
)

MAX_SIDE = 1280
MIN_BOX_PX = 12  # drop boxes smaller than this (after resize) on either side
OUT = "/tmp/vistas_yolo"
SPLITS = {"training": "train", "validation": "val"}

# YOLO class index -> name. Order matters: it is the label id.
# v2.0 has no object--billboard; billboards are labeled object--sign--advertisement.
CLASSES = ["advertisement", "banner", "store_sign", "traffic_sign"]


def vistas_to_class(name):
    """Map a full Vistas label name (e.g. 'object--sign--store') to our class, or None."""
    if name in ("object--sign--advertisement", "object--billboard"):
        return "advertisement"
    if name == "object--banner":
        return "banner"
    if name == "object--sign--store":
        return "store_sign"
    if name.startswith("object--traffic-sign--") and "back" not in name:
        return "traffic_sign"
    return None


def http_chunks(url, chunk=1 << 20, max_retries=30):
    """Yield the body of url, resuming with Range requests after network errors."""
    pos, retries, t0 = 0, 0, time.time()
    while True:
        try:
            r = requests.get(url, headers={"Range": f"bytes={pos}-"}, stream=True, timeout=120)
            r.raise_for_status()
            for c in r.iter_content(chunk):
                pos += len(c)
                if pos % (1 << 30) < len(c):
                    print(f"  downloaded {pos / 1e9:.1f} GB ({pos / 1e6 / (time.time() - t0):.0f} MB/s)", flush=True)
                yield c
            return
        except requests.RequestException as e:
            retries += 1
            if retries > max_retries:
                raise
            print(f"  network error at {pos} bytes ({e}); retry {retries}", flush=True)
            time.sleep(min(60, 2 ** retries))


def save_resized(data, dst):
    img = Image.open(io.BytesIO(data))
    img.draft("RGB", (MAX_SIDE, MAX_SIDE))  # fast JPEG DCT downscale
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    img.save(dst, quality=90)


def main():
    for d in ("images", "labels"):
        for s in SPLITS.values():
            os.makedirs(f"{OUT}/{d}/{s}", exist_ok=True)

    panoptic = {}  # split -> parsed panoptic json (v2.0 preferred)
    config = None
    saved = {s: set() for s in SPLITS.values()}
    pool = ThreadPoolExecutor(os.cpu_count() or 4)
    futures = []

    for raw_name, _size, chunks in stream_unzip(http_chunks(URL)):
        name = raw_name.decode("utf-8", "replace")
        parts = name.split("/")
        top = next((p for p in parts if p in SPLITS), None)
        base = os.path.basename(name)

        if base.startswith("config") and base.endswith(".json"):
            data = b"".join(chunks)
            if config is None or "v2.0" in base:
                config = json.loads(data)
                print("config:", name, flush=True)
        elif top and "panoptic" in name and base.endswith(".json"):
            data = b"".join(chunks)
            split = SPLITS[top]
            # A v2.0 zip may also ship v1.2 labels; keep v2.0 when both exist.
            if split not in panoptic or "v2.0" in name:
                panoptic[split] = json.loads(data)
                print("panoptic:", name, flush=True)
        elif top and "/images/" in f"/{name}" and base.lower().endswith(".jpg"):
            data = b"".join(chunks)
            split = SPLITS[top]
            stem = os.path.splitext(base)[0]
            futures.append(pool.submit(save_resized, data, f"{OUT}/images/{split}/{stem}.jpg"))
            saved[split].add(stem)
            if len(futures) % 2000 == 0:
                print(f"  images queued: {len(futures)}", flush=True)
        else:
            for _ in chunks:  # must drain every member
                pass

    for f in futures:
        f.result()
    pool.shutdown()
    print({k: len(v) for k, v in saved.items()}, "images saved", flush=True)

    missing = [s for s in SPLITS.values() if s not in panoptic]
    if missing:
        sys.exit(f"panoptic json not found for {missing}")

    write_labels(panoptic, saved)
    with open(f"{OUT}/data.yaml", "w") as f:
        f.write("path: .\ntrain: images/train\nval: images/val\nnames:\n")
        for i, c in enumerate(CLASSES):
            f.write(f"  {i}: {c}\n")

    print("writing tar...", flush=True)
    with tarfile.open("/kaggle/working/vistas_yolo.tar", "w") as tar:
        tar.add(OUT, arcname="vistas_yolo")
    print("done", os.path.getsize("/kaggle/working/vistas_yolo.tar") / 1e9, "GB")


def category_name(cat):
    # Vistas puts the full 'object--billboard' style name in either field.
    for key in ("supercategory", "name", "readable"):
        v = cat.get(key, "")
        if "--" in v:
            return v
    return cat.get("name", "")


def write_labels(panoptic, saved):
    cats = {c["id"]: category_name(c) for c in panoptic["train"]["categories"]}
    print("categories:", len(cats))
    mapped = {cid: vistas_to_class(n) for cid, n in cats.items()}
    for cls in CLASSES:
        src = sorted(cats[cid] for cid, m in mapped.items() if m == cls)
        print(f"  {cls:13s} <- {src}")
        if not src:
            sys.exit(f"no Vistas category maps to {cls}; check names above:\n{sorted(cats.values())}")

    for split, pj in panoptic.items():
        images = {im["id"]: im for im in pj["images"]}
        counts, n_imgs = Counter(), 0
        for ann in pj["annotations"]:
            im = images[ann["image_id"]]
            stem = os.path.splitext(im["file_name"])[0]
            if stem not in saved[split]:
                continue
            W, H = im["width"], im["height"]
            scale = MAX_SIDE / max(W, H)
            lines = []
            for seg in ann["segments_info"]:
                cls = mapped.get(seg["category_id"])
                if cls is None:
                    continue
                x, y, w, h = seg["bbox"]
                if min(w, h) * scale < MIN_BOX_PX:
                    continue
                lines.append(f"{CLASSES.index(cls)} {(x + w / 2) / W:.6f} {(y + h / 2) / H:.6f} {w / W:.6f} {h / H:.6f}")
                counts[cls] += 1
            # Empty label file = background image; YOLO uses these as negatives.
            with open(f"{OUT}/labels/{split}/{stem}.txt", "w") as f:
                f.write("\n".join(lines))
            n_imgs += 1
        print(f"{split}: {n_imgs} labeled images, boxes: {dict(counts)}", flush=True)


if __name__ == "__main__":
    main()
