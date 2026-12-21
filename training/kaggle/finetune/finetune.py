"""Stage 2: fine-tune the stage-1 Vistas model on the 205 Lebanese train photos.

The 60-photo Lebanese test set is not in this dataset; it is scored locally afterwards.
No validation split exists, so training runs a fixed number of epochs and keeps last.pt.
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

WORK = "/tmp/lebanon_yolo"


def find(name):
    hits = glob.glob(f"/kaggle/input/**/{name}", recursive=True)
    if not hits:
        sys.exit(f"{name} not found under /kaggle/input")
    return hits[0]


# Kaggle unpacks uploaded tars, so the dataset arrives as a folder; copy it to a writable place.
tars = glob.glob("/kaggle/input/**/lebanon_yolo.tar", recursive=True)
if tars:
    os.makedirs(WORK, exist_ok=True)
    with tarfile.open(tars[0]) as tar:
        tar.extractall(WORK)
else:
    shutil.copytree(os.path.dirname(find("lebanon_yolo/data.yaml")), WORK)
with open(f"{WORK}/data.yaml") as f:
    yaml = f.read().replace("path: .", f"path: {WORK}")
with open(f"{WORK}/data.yaml", "w") as f:
    f.write(yaml)

n_gpu = torch.cuda.device_count()
print("GPUs:", n_gpu, flush=True)

# Stage-1 weights: best.pt from the vistas-yolo-train kernel output.
weights = glob.glob("/kaggle/input/**/stage1_best.pt", recursive=True) or [find("best.pt")]
print("stage-1 weights:", weights[0], flush=True)
model = YOLO(weights[0])
model.train(
    data=f"{WORK}/data.yaml",
    imgsz=1280,
    epochs=40,
    batch=8 * max(n_gpu, 1),
    device=list(range(n_gpu)) if n_gpu > 1 else 0,
    workers=4,
    val=False,  # no held-out split here; the test set is scored locally
    project="/tmp/runs",
    name="lebanon_ft",
    exist_ok=True,
)

run = "/tmp/runs/lebanon_ft"
for item in ("weights/last.pt", "results.csv", "args.yaml"):
    if os.path.exists(f"{run}/{item}"):
        shutil.copy(f"{run}/{item}", f"/kaggle/working/{os.path.basename(item)}")
print("saved:", os.listdir("/kaggle/working"))
