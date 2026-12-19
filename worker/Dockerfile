# Processing worker: one container run per uploaded video segment (Cloud Run job).
FROM python:3.11-slim

# ffprobe reads the phone's rotation flag; libglib is needed by OpenCV even when headless
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
# CPU-only PyTorch: the default wheel bundles CUDA (~2 GB) we can't use on Cloud Run
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu
COPY worker/requirements.txt worker/requirements.txt
RUN pip install --no-cache-dir -r worker/requirements.txt \
    && pip uninstall -y opencv-python 2>/dev/null; pip install --no-cache-dir --force-reinstall --no-deps opencv-python-headless==4.10.0.84

COPY models/vistas_v2_kaggle/best.pt models/vistas_v2_kaggle/best.pt
COPY worker/ worker/

ENV WEIGHTS=/app/models/vistas_v2_kaggle/best.pt YOLO_CONFIG_DIR=/tmp/ultralytics PYTHONUNBUFFERED=1
CMD ["python", "-m", "worker.main", "job"]
