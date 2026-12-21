"""Stage 1: train YOLO on the Vistas-derived dataset produced by vistas-to-yolo.

Classes: advertisement (includes billboards), banner, store_sign, traffic_sign.
Outputs best.pt / last.pt and metrics to /kaggle/working.
"""
import glob
import os
import shutil
import subprocess
import sys
import tarfile

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "ultralytics"], check=True)

import torch
from ultralytics import YOLO

IMGSZ = 1280
HOURS = 11  # Kaggle sessions stop at 12 h; leave time to copy results out
WORK = "/tmp/vistas_yolo"

# Kernel outputs are mounted under /kaggle/input; the exact subpath varies.
tars = glob.glob("/kaggle/input/**/vistas_yolo.tar", recursive=True)
if not tars:
    sys.exit("vistas_yolo.tar not found under /kaggle/input")
print("dataset:", tars[0], flush=True)
with tarfile.open(tars[0]) as tar:
    tar.extractall("/tmp")

with open(f"{WORK}/data.yaml") as f:
    yaml = f.read().replace("path: .", f"path: {WORK}")
with open(f"{WORK}/data.yaml", "w") as f:
    f.write(yaml)

n_gpu = torch.cuda.device_count()
print("GPUs:", n_gpu, [torch.cuda.get_device_name(i) for i in range(n_gpu)], flush=True)
device = list(range(n_gpu)) if n_gpu > 1 else 0

# Newest Ultralytics weights first, fall back to YOLO11 if unavailable.
for weights in ("yolo26s.pt", "yolo11s.pt"):
    try:
        model = YOLO(weights)
        break
    except Exception as e:
        print(f"could not load {weights}: {e}", flush=True)
print("base weights:", weights, flush=True)

model.train(
    data=f"{WORK}/data.yaml",
    imgsz=IMGSZ,
    epochs=60,
    time=HOURS,  # hard wall-clock budget; LR schedule adapts to it
    batch=8 * max(n_gpu, 1),
    device=device,
    workers=4,
    patience=15,
    project="/tmp/runs",
    name="stage1",
    exist_ok=True,
    plots=True,
)

run = "/tmp/runs/stage1"
for item in ("weights/best.pt", "weights/last.pt", "results.csv", "results.png",
             "confusion_matrix.png", "PR_curve.png", "args.yaml"):
    src = f"{run}/{item}"
    if os.path.exists(src):
        shutil.copy(src, f"/kaggle/working/{os.path.basename(item)}")
print("saved:", os.listdir("/kaggle/working"))
