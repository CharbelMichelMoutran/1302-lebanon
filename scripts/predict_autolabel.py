"""Run one of Roboflow's Auto Label models (default Gemini 4 Argon) on local images, for scoring.

Uses the Auto Label *preview* endpoint: one image per call, nothing is written to the
dataset and no labeling job is created (limit: 200 previews per workspace per day; the
Gemini call itself is billed in Roboflow credits, about 0.009 per image for Argon).

Same prompt idea as our DINO runs: several short noun phrases, all mapped to the one class
roadside_display. Gemini returns no real confidence (always 1), so AP50 on its output is
not meaningful: compare it on precision/recall.

Images are shrunk to --max-side before sending (4K frames are too big to post) and the
boxes scaled back to original pixels. Output: <out>/detections.json in the format of our
other runs, so scripts/evaluate.py and scripts/eval_drive_val.py can score it.

Usage: .venv/bin/python scripts/predict_autolabel.py data/testset_v5/test --out data/pred_gemini_argon
       .venv/bin/python scripts/predict_autolabel.py data/frames/IMG_2603 --names IMG_2603_t0808.0.jpg ... --out data/pred_gemini_argon_drive
"""

import argparse
import base64
import io
import json
import sys
import time
from pathlib import Path

import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from upload_roboflow import load_key  # noqa: E402

URL = "https://api.roboflow.com/charbels-workspace-lybwj/lebanon-roadside-displays/autolabel/preview"
PROMPTS = ["billboard", "advertisement sign", "shop sign", "poster", "banner", "traffic sign"]


def preview(key: str, model: str, image_path: Path, max_side: int):
    img = Image.open(image_path).convert("RGB")
    scale = min(1.0, max_side / max(img.size))
    if scale < 1.0:
        img = img.resize((round(img.width * scale), round(img.height * scale)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    body = {"modelType": model, "image": {"type": "base64", "value": base64.b64encode(buf.getvalue()).decode()},
            "ontology": {p: "roadside_display" for p in PROMPTS}}
    for attempt in range(3):
        try:
            r = requests.post(URL, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=300)
        except requests.RequestException as e:
            print(f"  {image_path.name}: {type(e).__name__}, retrying")
            continue
        if r.status_code == 200 and not r.json().get("blockErrors"):
            break
        if r.status_code == 200:
            # a Workflow step failed: an empty result here is not a real "no display"
            print(f"  {image_path.name}: blockErrors {str(r.json()['blockErrors'])[:200]}, retrying")
        if r.status_code == 429:
            raise SystemExit("daily preview limit (200) reached")
        time.sleep(5 * (attempt + 1))
    else:
        return None  # gave up on this image; a rerun retries it
    r.raise_for_status()
    # Roboflow boxes are center x/y + width/height
    return [{"box": [(p["x"] - p["width"] / 2) / scale, (p["y"] - p["height"] / 2) / scale,
                     (p["x"] + p["width"] / 2) / scale, (p["y"] + p["height"] / 2) / scale],
             "score": float(p.get("confidence", 1.0)), "label": "roadside_display"}
            for p in r.json().get("predictions", [])]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", help="folder of images")
    ap.add_argument("--names", nargs="*", help="only these file names (default: every .jpg)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="gemini-4-argon-boxes")
    ap.add_argument("--max-side", type=int, default=2048)
    args = ap.parse_args()

    src, out = Path(args.src), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    paths = [src / n for n in args.names] if args.names else sorted(src.glob("*.jpg"))
    # Saved after every image and resumed on rerun: calls are slow and sometimes time out
    done_file = out / "detections.json"
    rows = json.loads(done_file.read_text()) if done_file.exists() else []
    done = {r["file"] for r in rows}
    key = load_key()
    for p in paths:
        if p.name in done:
            continue
        t0 = time.time()
        dets = preview(key, args.model, p, args.max_side)
        if dets is None:
            print(f"{p.name}: failed 3 times, skipped")
            continue
        # Roboflow renames test images to <mapillary id>_jpg.rf.<hash>.jpg; evaluate.py keys on the id
        rows.append({"id": p.name.split("_jpg")[0], "file": p.name, "detections": dets})
        done_file.write_text(json.dumps(rows, indent=1))
        print(f"{p.name}: {len(dets)} boxes ({time.time() - t0:.0f}s)")
    print(f"{len(rows)} images, {sum(len(r['detections']) for r in rows)} boxes -> {out}/detections.json")


if __name__ == "__main__":
    main()
