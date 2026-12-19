"""Feasibility test: zero-shot roadside display detection with Grounding DINO.

Runs on the Mapillary sample (data/mapillary/<area>/*.jpg), no training, no labels.
Writes, per image: the image with boxes drawn, one crop per box, and a detections.json;
plus data/zeroshot/gallery.html to review everything in a browser.

Usage: .venv/bin/python scripts/detect_zero_shot.py [--model base] [--threshold 0.2] [--out data/zeroshot_base]
"""

import argparse
import json
from pathlib import Path

import torch
from torchvision.ops import nms
from PIL import Image, ImageDraw
from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

MODELS = {"tiny": "IDEA-Research/grounding-dino-tiny", "base": "IDEA-Research/grounding-dino-base"}
MAX_AREA = 0.5  # boxes covering more than half the frame are "the whole scene", not a display
NMS_IOU = 0.5  # merge overlapping boxes even when their prompt labels differ
# Grounding DINO wants lowercase phrases separated by " . "
PROMPT = "billboard . advertisement sign . poster . banner ."


def pick_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def detect(model, processor, image, device, threshold):
    inputs = processor(images=image, text=PROMPT, return_tensors="pt").to(device)
    with torch.no_grad():
        outputs = model(**inputs)
    result = processor.post_process_grounded_object_detection(
        outputs,
        inputs.input_ids,
        threshold=threshold,
        text_threshold=0.25,
        target_sizes=[image.size[::-1]],
    )[0]
    labels = result.get("text_labels", result.get("labels"))
    boxes, scores = result["boxes"].cpu(), result["scores"].cpu()
    w, h = image.size
    areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    keep = [i for i in nms(boxes, scores, NMS_IOU).tolist() if areas[i] <= MAX_AREA * w * h]
    return [
        {"box": [round(v, 1) for v in boxes[i].tolist()], "score": round(float(scores[i]), 3), "label": str(labels[i])}
        for i in keep
    ]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=MODELS, default="base")
    ap.add_argument("--threshold", type=float, default=0.2)
    ap.add_argument("--out", default=None, help="default: data/zeroshot_<model>")
    ap.add_argument("--src", default="data/mapillary", help="folder of <group>/metadata.json + images")
    args = ap.parse_args()
    out = Path(args.out or f"data/zeroshot_{args.model}")

    device = pick_device()
    processor = AutoProcessor.from_pretrained(MODELS[args.model])
    model = AutoModelForZeroShotObjectDetection.from_pretrained(MODELS[args.model]).to(device)
    print(f"model loaded on {device}")

    rows = []
    for meta_file in sorted(Path(args.src).glob("*/metadata.json")):
        area = meta_file.parent.name
        (out / area / "crops").mkdir(parents=True, exist_ok=True)
        for meta in json.loads(meta_file.read_text()):
            image = Image.open(meta_file.parent / meta["file"]).convert("RGB")
            try:
                dets = detect(model, processor, image, device, args.threshold)
            except RuntimeError:  # some ops are unsupported on MPS; retry on CPU
                model.to("cpu")
                device = "cpu"
                dets = detect(model, processor, image, device, args.threshold)

            drawn = image.copy()
            draw = ImageDraw.Draw(drawn)
            for i, d in enumerate(dets):
                x0, y0, x1, y1 = d["box"]
                draw.rectangle([x0, y0, x1, y1], outline=(255, 0, 80), width=6)
                draw.text((x0 + 6, y0 + 6), f"{i}: {d['label']} {d['score']:.2f}", fill=(255, 255, 0))
                crop_name = f"{meta['id']}_{i}.jpg"
                image.crop((x0, y0, x1, y1)).save(out / area / "crops" / crop_name)
                d["crop"] = f"{area}/crops/{crop_name}"
            drawn.save(out / area / meta["file"], quality=85)

            rows.append({**meta, "area": area, "detections": dets})
            print(f"{area}/{meta['file']}: {len(dets)} boxes")

    (out / "detections.json").write_text(json.dumps(rows, indent=2))
    write_gallery(rows, out, args.model)
    total = sum(len(r["detections"]) for r in rows)
    print(f"done: {len(rows)} images, {total} boxes -> {out / 'gallery.html'}")


def write_gallery(rows, out: Path, model: str) -> None:
    cards = []
    for r in rows:
        dets = "".join(
            f"<li>#{i} {d['label']} ({d['score']:.2f})</li>" for i, d in enumerate(r["detections"])
        ) or "<li><em>no boxes</em></li>"
        cards.append(
            f"<figure><img src='{r['area']}/{r['file']}' loading='lazy'>"
            f"<figcaption><b>{r['area']}</b> · {r['id']} · {r['source']}"
            f"<ul>{dets}</ul></figcaption></figure>"
        )
    html = (
        "<!doctype html><meta charset='utf-8'><title>Zero-shot detections</title>"
        "<style>body{font:14px system-ui;margin:16px;background:#111;color:#eee}"
        "figure{margin:0 0 32px}img{max-width:100%;border-radius:6px}a{color:#8cf}"
        "ul{margin:4px 0;padding-left:20px}</style>"
        f"<h1>Zero-shot detections: grounding-dino-{model} ({len(rows)} images)</h1>" + "".join(cards)
    )
    (out / "gallery.html").write_text(html)


if __name__ == "__main__":
    main()
