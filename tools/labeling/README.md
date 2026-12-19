# Labeling tools

Turn drive footage into a pre-labeled batch for Roboflow, so labeling means correcting boxes, not drawing them.

## Capture (iPhone), same setup every drive

Training frames must look like the footage the tool will see in real use.

- **Mount:** windshield, centered, landscape, level. Lens clear of wipers and dashboard glare.
- **Settings > Camera > Record Video:** 1080p HD at 30 fps. **HDR Video off** (HDR frames come out washed out once converted to JPG).
- **Lens:** main 1×. The ultrawide bends straight lines, which hurts location math later.
- **GPS:** Camera stores only one location per video, so run a GPS logger (e.g. Open GPX Tracker) for the whole drive and export the `.gpx`. Frames are matched to the track by time (`video_start` + `offset_s` in each manifest).
- **Conditions:** daytime first, poster-dense streets, normal city speed.
- **Safety:** set everything up before driving. A passenger operates the phone, or nobody does.

## Workflow

```bash
# 1. Video -> distinct frames (1 per second, near-duplicates dropped)
.venv/bin/python tools/labeling/frames.py ~/Downloads/IMG_1234.MOV

# 2. Frames -> pre-labeled batch (--blur for own footage: free Roboflow projects are public)
.venv/bin/python tools/labeling/prelabel.py data/frames/IMG_1234 --name drive1 --blur

# 3. Drag data/roboflow_upload/drive1/ into a Roboflow project. Boxes come in as roadside_display.
#    Fix them, and check the blur: it is best-effort and misses small plates.
```

Mapillary photos skip step 1 (they are already blurred): `prelabel.py data/mapillary --name mapillary`.

Needs `ffmpeg` (`brew install ffmpeg`).
