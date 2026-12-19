"""Turn drive videos into a small set of distinct frames worth labeling.

Video is mostly near-duplicates (30 frames of the same pole, or a car stopped at a light).
We sample a few frames per second with ffmpeg, then drop any frame that looks almost the
same as the last one we kept. Each kept frame records its offset into the video and the
video's start time, so it can be matched to a GPX track later.

Usage: .venv/bin/python tools/labeling/frames.py VIDEO [VIDEO ...] [--fps 1] [--min-diff 6]
Output: data/frames/<video name>/*.jpg + manifest.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

OUT = Path("data/frames")
THUMB = (32, 32)  # compare tiny grayscale thumbnails: cheap, and ignores noise and small motion


def creation_time(video: Path) -> str | None:
    """Recording start time. iPhones write it as com.apple.quicktime.creationdate (with timezone)."""
    out = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(video)],
        capture_output=True, text=True, check=True,
    )
    tags = json.loads(out.stdout)["format"].get("tags", {})
    return tags.get("com.apple.quicktime.creationdate") or tags.get("creation_time")


def extract(video: Path, fps: float, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", f"fps={fps}", "-q:v", "2",
         str(out_dir / "%06d.jpg")],
        check=True,
    )
    return sorted(out_dir.glob("*.jpg"))


def thumb(path: Path) -> Image.Image:
    return Image.open(path).convert("L").resize(THUMB)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("videos", nargs="+", type=Path)
    ap.add_argument("--fps", type=float, default=1.0, help="frames sampled per second of video")
    ap.add_argument("--min-diff", type=float, default=6.0,
                    help="mean pixel difference (0-255) a frame needs vs the last kept one")
    args = ap.parse_args()

    for video in args.videos:
        out_dir = OUT / video.stem
        frames = extract(video, args.fps, out_dir)
        start = creation_time(video)

        kept, last = [], None
        for i, path in enumerate(frames):  # ffmpeg numbers from 1; frame i sits at i / fps seconds
            t = thumb(path)
            if last is not None and ImageStat.Stat(ImageChops.difference(t, last)).mean[0] < args.min_diff:
                path.unlink()
                continue
            last = t
            kept.append({"file": path.name, "video": video.name, "offset_s": round(i / args.fps, 2),
                         "video_start": start})

        (out_dir / "manifest.json").write_text(json.dumps(kept, indent=2))
        print(f"{video.name}: sampled {len(frames)}, kept {len(kept)} -> {out_dir}")


if __name__ == "__main__":
    main()
