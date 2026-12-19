"""Extract training frames from a drive video.

ffmpeg applies the phone's rotation flag (iPhone portrait clips are stored sideways),
samples one frame every --every seconds, and we then drop near-duplicates (car stopped
at a light) with a tiny perceptual hash, so labeling time goes to new scenes.

Usage: .venv/bin/python scripts/extract_frames.py data/footage/IMG_2603.MOV --every 2 --max 150
Output: data/frames/<video stem>/<stem>_t<seconds>.jpg
"""

import argparse
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

HASH_SIZE = 16
MIN_HAMMING = 24  # out of 256 bits; below this, two frames show essentially the same scene


def ahash(path: Path) -> np.ndarray:
    small = np.asarray(Image.open(path).convert("L").resize((HASH_SIZE, HASH_SIZE)), dtype=np.float32)
    return (small > small.mean()).flatten()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--every", type=float, default=2.0, help="seconds between sampled frames")
    ap.add_argument("--max", type=int, default=150, help="keep at most this many, spread evenly")
    args = ap.parse_args()

    video = Path(args.video)
    out = Path("data/frames") / video.stem
    out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps=1/{args.every}", "-q:v", "2", f"{tmp}/%05d.jpg"],
            check=True,
        )
        frames = sorted(Path(tmp).glob("*.jpg"))
        kept, last = [], None
        for f in frames:
            h = ahash(f)
            if last is None or np.count_nonzero(h != last) >= MIN_HAMMING:
                kept.append(f)
                last = h
        if len(kept) > args.max:  # spread the picks evenly along the drive
            idx = np.linspace(0, len(kept) - 1, args.max).round().astype(int)
            kept = [kept[i] for i in idx]
        for f in kept:
            seconds = (int(f.stem) - 1) * args.every
            Image.open(f).save(out / f"{video.stem}_t{seconds:06.1f}.jpg", quality=92)

    print(f"{len(frames)} sampled, {len(kept)} kept after dropping near-duplicates -> {out}")


if __name__ == "__main__":
    main()
