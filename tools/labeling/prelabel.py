"""Pre-label images with Grounding DINO and write a folder Roboflow imports with boxes already drawn.

Correcting a model's boxes is much faster than drawing every box by hand. This gives the
first pass; you fix it in Roboflow. Later, once our own YOLO beats Grounding DINO, the same
folder layout lets YOLO do the pre-labeling instead.

Every box gets one class, roadside_display (see docs/taxonomy.md: structure is decided later,
per tracked object). With --blur, faces and license plates are blurred before export, because
free Roboflow projects are public. Blurring is best-effort: check what it missed.

Usage: .venv/bin/python tools/labeling/prelabel.py SRC_DIR [SRC_DIR ...] --name drive1 [--blur]
Output: data/roboflow_upload/<name>/ (images + YOLO .txt labels + data.yaml); drag it into Roboflow.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import torch
from PIL import Image, ImageFilter
from torchvision.ops import nms
from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

# Same model and filters as scripts/detect_zero_shot.py, so pre-labels match the feasibility test.
MODEL_ID = "IDEA-Research/grounding-dino-base"
DISPLAY_PROMPT = "billboard . advertisement sign . poster . banner ."
PRIVACY_PROMPT = "human face . license plate ."
DISPLAY_THRESHOLD = 0.2
PRIVACY_THRESHOLD = 0.25  # lower than this blurs random patches; higher misses small plates
MAX_AREA = 0.5  # boxes covering more than half the frame are "the whole scene", not a display
NMS_IOU = 0.5
CLASS_NAME = "roadside_display"
OUT = Path("data/roboflow_upload")


def pick_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def detect(model, processor, image, device, prompt, threshold) -> list[list[float]]:
    """Boxes as [x0, y0, x1, y1] in pixels, after NMS and the whole-scene filter."""
    inputs = processor(images=image, text=prompt, return_tensors="pt").to(device)
    with torch.no_grad():
        outputs = model(**inputs)
    result = processor.post_process_grounded_object_detection(
        outputs, inputs.input_ids, threshold=threshold, text_threshold=0.25,
        target_sizes=[image.size[::-1]],
    )[0]
    boxes, scores = result["boxes"].cpu(), result["scores"].cpu()
    w, h = image.size
    areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    return [boxes[i].tolist() for i in nms(boxes, scores, NMS_IOU).tolist() if areas[i] <= MAX_AREA * w * h]


def to_yolo(box: list[float], w: int, h: int) -> str:
    """YOLO label line: class x_center y_center width height, all as fractions of the image."""
    x0, y0, x1, y1 = box
    return f"0 {(x0 + x1) / 2 / w:.6f} {(y0 + y1) / 2 / h:.6f} {(x1 - x0) / w:.6f} {(y1 - y0) / h:.6f}"


def blur(image: Image.Image, boxes: list[list[float]]) -> Image.Image:
    image = image.copy()
    for x0, y0, x1, y1 in boxes:
        region = tuple(int(v) for v in (x0, y0, x1, y1))
        radius = max(8, (region[2] - region[0]) // 4)  # scale with the box so big faces still blur
        image.paste(image.crop(region).filter(ImageFilter.GaussianBlur(radius)), region[:2])
    return image


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="+", type=Path, help="folders of .jpg images (searched recursively)")
    ap.add_argument("--name", required=True, help="batch name, e.g. drive1")
    ap.add_argument("--blur", action="store_true", help="blur faces and plates (use for your own footage)")
    ap.add_argument("--limit", type=int, default=None, help="only the first N images (for a quick test)")
    args = ap.parse_args()

    images = sorted(p for src in args.src for p in src.rglob("*.jpg"))[: args.limit]
    out = OUT / args.name
    out.mkdir(parents=True, exist_ok=True)

    device = pick_device()
    processor = AutoProcessor.from_pretrained(MODEL_ID)
    model = AutoModelForZeroShotObjectDetection.from_pretrained(MODEL_ID).to(device)
    print(f"model loaded on {device}, {len(images)} images")

    total = 0
    for path in images:
        image = Image.open(path).convert("RGB")
        try:
            displays = detect(model, processor, image, device, DISPLAY_PROMPT, DISPLAY_THRESHOLD)
            private = detect(model, processor, image, device, PRIVACY_PROMPT, PRIVACY_THRESHOLD) if args.blur else []
        except RuntimeError:  # some ops are unsupported on MPS; retry on CPU
            model.to("cpu")
            device = "cpu"
            displays = detect(model, processor, image, device, DISPLAY_PROMPT, DISPLAY_THRESHOLD)
            private = detect(model, processor, image, device, PRIVACY_PROMPT, PRIVACY_THRESHOLD) if args.blur else []

        # Prefix with the parent folder: frame 000001.jpg exists once per video.
        stem = f"{path.parent.name}_{path.stem}"
        blur(image, private).save(out / f"{stem}.jpg", quality=92)
        w, h = image.size
        (out / f"{stem}.txt").write_text("\n".join(to_yolo(b, w, h) for b in displays))
        total += len(displays)
        print(f"{stem}: {len(displays)} displays, {len(private)} blurred")

    (out / "data.yaml").write_text(f"nc: 1\nnames: ['{CLASS_NAME}']\n")
    print(f"done: {len(images)} images, {total} pre-labels -> {out}")


if __name__ == "__main__":
    main()
