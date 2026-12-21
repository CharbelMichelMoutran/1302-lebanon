# 1302: roadside displays in Lebanon, checked against the law

**Film a drive with a phone. 1302 finds every roadside display, puts it on a map, and flags the ones that may break Lebanon's outdoor-advertising decree, for a person to review.**

**Live site: [lebanon-roadside-displays.vercel.app](https://lebanon-roadside-displays.vercel.app)** · Python · PyTorch / YOLO · Postgres + PostGIS (Supabase) · Next.js + MapLibre · Docker on Cloud Run

![1302 landing page](docs/images/landing.jpg)

---

## Why I built this

Lebanese roads are lined with billboards, unipoles, posters strapped to lampposts and banners across the street. Many of them are dangerous: they block the view at intersections, hide traffic signs, stand on the median, or lean after years without upkeep. They also go unregulated. **Decree 1302 (2015)** sets clear rules for where outdoor ads may stand. Article 4-4, for example, bans ads on lighting, electricity and phone poles and on trees. But nobody checks. A municipality has no inventory of what stands on its roads, and walking every street with a clipboard doesn't scale.

I talked with people working on this, including a mayor who named unipoles as the problem. What they lacked was a cheap way to **know what is on their roads, where, and in what state**. I want to work where technology, infrastructure and road safety meet, and this is my attempt at a useful tool for that: **a free first-pass audit for municipalities, to help make Lebanese roads safer.** It is not a startup and not an ad marketplace.

Results are always **candidates for human review**. The app says "possible violation, needs review", never "illegal". A blue point means "nothing found in the articles we can check", never "legal".

## What it does

Three layers. Each one is useful on its own.

1. **Catch everything.** A detector finds every fixed roadside display in the video, and a tracker follows each one across frames so it's counted once. The result is an **inventory map**: photo, location, first seen, last seen.
2. **Describe everything.** A vision model answers fixed-choice questions about the best crop of each board: what structure it is, what it's mounted on, what it shows, and what condition it's in.
3. **Apply the law, article by article.** Each checkable article of Decree 1302 is a separate, unit-tested Python rule that turns those answers into a flag: *"possible violation of Art. 4-4, needs review"*. **The model describes; code decides.**

| Map of one drive (Zahle) | A flagged board |
|---|---|
| ![map](docs/images/map.jpg) | ![board panel](docs/images/board-panel.jpg) |

The flagged board above is a good example of why a human stays in the loop: the model saw a poster strapped to a utility pole (Art. 4-4) but couldn't read the content, so the flag says "check it is an advertisement".

## How it works

```mermaid
flowchart LR
    A["Phone in the browser<br/>1080p video + GPS (1 Hz)<br/>2-min segments"] -->|"tus resumable upload"| B[("Supabase Storage")]
    B -->|"Next.js API route starts a job<br/>(keyless, Workload Identity Federation)"| C["Cloud Run job (Docker)"]
    subgraph C [Worker, one run per segment]
      direction TB
      C1["Auto-orient video<br/>(phone gravity sensor)"] --> C2["YOLO detector<br/>+ ByteTrack"]
      C2 --> C3["Merge fragmented tracks<br/>keep tracks with ≥3 hits"]
      C3 --> C4["Locate: triangulate bearings<br/>across frames, else side offset"]
      C4 --> C5["Match to boards from earlier drives<br/>(Hungarian assignment)"]
      C5 --> C6["Vision model describes<br/>the best crop (strict JSON)"]
      C6 --> C7["Decree 1302 rules → flags"]
    end
    C --> D[("Postgres + PostGIS")]
    D -->|"Realtime"| E["Next.js + MapLibre map<br/>on Vercel"]
```

**Some design choices I'd defend in an interview:**

- **One board, many sightings.** Each physical structure is one `board`. Every pass is a `sighting` with its own date, photo and travel direction. A new ad on the same structure is a new sighting, not a new board, so the map keeps the history ("ad changed on…").
- **Matching across drives is a global assignment, not nearest neighbour.** On dense streets two or three boards often stand within 12 m of each other, and greedy nearest-neighbour matching swaps them. The worker uses a 12 m radius only to pick candidates. It then solves a one-to-one assignment over every board on the stretch (`scipy.optimize.linear_sum_assignment`). The cost combines distance, side of the road, travel direction, order along the road, and box size. Close calls go to the vision model with both crops ("same structure?").
- **The newest drive is the truth.** If a new drive passes a board's spot in the same direction and doesn't see it, the board is marked `removed` and hidden. It stays a matching candidate and comes back if it is seen again.
- **Triangulation instead of "car GPS = board position".** Phone GPS is off by 2–4 m, and the board stands 5–15 m to the side of the car. The worker turns each box into a compass bearing (pinhole model, 63° horizontal field of view) and finds the least-squares crossing point of those rays across frames. It only accepts a fix that passes sanity checks: ≥4 rays, ≥5 m baseline, ≥4° angular spread, ≤4 m residual, 2–80 m from the car. Otherwise it falls back to the car position shifted toward the board's side of the road.
- **The website is the only way in.** Municipal staff are not technical, so there's no app to install. The recorder runs in iPhone Safari or Android Chrome. It keeps the screen awake, won't start without a GPS lock, checks the phone is mounted roughly level, cuts the video into 2-minute segments, and uploads them resumably in the background.
- **Docker + Cloud Run jobs, not Kubernetes.** The work is bursty, one job per uploaded segment, so scale-to-zero batch jobs fit. A cluster would cost money while idle and add operations work that a one-person project doesn't need.
- **Atomic reprocessing.** Re-running a segment writes the new sightings first and only then deletes the old ones and their photos, so a crash never leaves a hole in the map. Cloud Run's SIGTERM on cancel or timeout is turned into an exception, so a segment is marked failed instead of hanging in "processing".

## The detector: Lebanese data, labeling and fine-tuning

No public dataset covers Lebanese roadside displays, so most of the ML work was data work.

### Labeling pipeline (auto-label, then human correction in Roboflow)

1. **Machine pre-labels.** I ran **Grounding DINO** zero-shot (prompted for billboards, signs, posters and banners) on every image. I merged the tiny and base models' boxes with cross-label NMS and an area filter to drop junk boxes.
2. **Upload to Roboflow** as pre-annotations, with dataset versions and train/test splits.
3. **Hand correction.** I reviewed and redrew the boxes myself. On the test set only 3 of 326 boxes survived unchanged, so the pre-labels didn't bias the ground truth.
4. **Roboflow's own Auto Label** (a Gemini-based labeler) was benchmarked as an alternative pre-labeler on the same test set. It scored precision 0.45 / recall 0.45 / AP50 0.24, against Grounding DINO's 0.47 / 0.51 / 0.31, so I kept DINO.
5. **A 40 px rule**, applied in code to all labels: boxes with a short side under 40 px in the 4K frame are dropped. Far displays are seen up close later in the same video, so labeling them only added inconsistency and false positives.

**Lebanese data:**
- **Test set:** 60 street-level photos from Lebanon (Mapillary, CC BY-SA; Hamra, Dora, Jal el Dib, Jounieh) with 363 hand-drawn boxes. It is never trained on.
- **Training frames:** 192 frames from two of my own drives (iPhone, 4K) with ~1,400 hand-drawn boxes, plus ~300 Lebanese Mapillary photos (Tripoli to Saida) pre-labeled for later use.

### Fine-tuning on Lebanese images: what worked and what didn't

All scores are on the held-out Lebanese test set (AP50 at IoU ≥ 0.5). Medium/large = recall on medium and large boxes, the boards that matter most for an inventory.

| Model | AP50 | Medium | Large | Notes |
|---|---|---|---|---|
| Grounding DINO, zero-shot | 0.31 | 49/58 | 6/6 | Strong on big boards, misses far ones |
| YOLOv8m Open Images V7 (off the shelf) | 0.10 | 14/58 | – | Precise, but finds little |
| YOLO-World v2-L, prompted (off the shelf) | 0.25 | 29/58 | – | |
| YOLO11n on a public billboard set (Arslan) | 0.29 | – | – | Domain gap: foreign billboards ≠ Lebanese streets |
| YOLO11n, Vistas 5k → **fine-tuned on 192 Lebanese frames** | 0.28 | 26/58 | 1/6 | **0.62 vs DINO 0.51 on held-out Lebanese drive frames** |
| … + 1,000 Arslan billboards mixed in | 0.30 | 32/58 | 3/6 | 0.63 on drive frames |
| **YOLO26s, full Mapillary Vistas (18k images, Kaggle 2× T4)** | **0.45** | 41/58 | 5/6 | **Deployed**, recall 0.60 |
| … fine-tuned on 205 Lebanese frames | 0.44 | 31/58 | 1/6 | Higher precision (0.47), but forgot big boards |

**What I learned:**
- **Fine-tuning on my Lebanese frames made the model better at my roads** (drive frames: 0.62 vs 0.51).
- **But with ~200 frames it overfit.** Most labels in a drive are small shop and street signs, so the fine-tuned model got worse at the large billboards it had learned from pre-training.
- **The biggest jump came from more and more varied pre-training data:** full Vistas on a bigger model, 0.30 → 0.45.
- **So the deployed detector is the Vistas model without the Lebanese fine-tune.** The Lebanese data is the yardstick: every model choice was made on Lebanese test images.
- **The next step is a larger, better-balanced Lebanese set**, with more big boards per frame. The planned route is pseudo-labels from the current model, filtered by tracking and reviewed by hand.

Model card and download: [`models/README.md`](models/README.md).

## Results on a real drive

One clean drive through Zahle (Bekaa): 3 recordings, 11 two-minute segments.

| Metric | Value |
|---|---|
| Visible boards on the map | 186 |
| Boards flagged "possible violation" | 17 |
| Boards with a triangulated position | 60 of 193 (31%) |
| Vision-model cost per board | ≈ $0.012 |
| Worker processing time, 2-min segment, CPU | ≈ 3 min |
| Unit tests (pytest) | 61 passing |

## Honest bottlenecks

These are the problems I hit and haven't fully solved:

1. **Duplicates in stop-and-go traffic.** In one segment the car moved 7.9 m in 2 minutes and the map got 17 boards for about 4–5 real signs. While the car is stopped, the detector flickers on and off the same sign and ByteTrack hands out new IDs. A longer track buffer didn't help (17 → 18). Sampling frames by **distance travelled** instead of time cut it to 3, but lost one real sign. That fix is experimental and not deployed yet.
2. **Location accuracy is unmeasured.** Triangulation works on 31% of boards. The rest are seen while the car is stopped, from rays that are nearly parallel, or in too few frames. Those fall back to a side-of-road guess (5 m right, 8 m left). The plan is to hand-place ~20 boards on satellite imagery and measure the error of both methods. Until then, distance-based rules (50 m from an intersection, spacing between unipoles) stay "not checkable".
3. **Vision-model accuracy is unmeasured.** The flags are only as good as the model's answers about structure and mounting. A labeling page for ~100 crops exists (`scripts/make_label_page.py`). The accuracy test has not been run yet.
4. **Small and far boards.** Detector recall is 0.60 on the test set. Far rooftop boards are the weak spot, partly by design (the 40 px rule).
5. **The Lebanese fine-tune didn't pay off yet**, as shown above. Not enough local data with large boards.
6. **What the law needs, a video can't give.** Permits (Art. 7), size categories (Art. 6: the size table is an annex that isn't online) and the 1–1.5 m setback from the asphalt (Art. 2-14: phone GPS isn't precise enough) can't be checked. The app lists them on every board as "not checked", with the reason.
7. **No public municipality boundaries.** I loaded OCHA's governorate, district and cadastral polygons (1,609 cadastral areas). Cadastral areas stand in for municipalities.
8. **Privacy is not finished.** Stored crops can include license plates and faces. Blurring them is the planned last step before wider use.

## Decree 1302 coverage

Only articles I could cite from the official text are implemented (sources in [`docs/legal-sources.md`](docs/legal-sources.md)). No regulation is invented.

| Checked from the image (rules in `worker/pipeline/rules.py`) | Not checkable (shown as "not checked") |
|---|---|
| Art. 4-4: ads on lighting/electricity/phone poles or trees | Art. 7: permit (needs municipal records) |
| Art. 4-5: ads above bridges, at tunnel entrances and exits | Art. 6: size category (annex not online) |
| Art. 4-7: ads on traffic signs or blocking their visibility | Art. 2-14: setback from the asphalt |
| Art. 4-9: ads on roundabouts | Art. 2-15: spacing between unipoles |
| Art. 13, 15-1/15-2, 15-6: owner label, maintenance and storm safety, bare frames left behind | Art. 4-9 (50 m from intersections), Art. 4 distances to worship sites, sea, etc. |
| Traffic Law 243/2012 Art. 53-2: ads on the road or hung above it | Art. 5: LED brightness and timing |

## Tech stack

| Tool | What it does here |
|---|---|
| **Python** | Worker pipeline, data and evaluation scripts |
| **PyTorch + Ultralytics YOLO** (YOLO11n, YOLO26s) | Roadside display detector; trained on Kaggle GPUs, runs on CPU in production |
| **ByteTrack** | Gives each physical board one ID across frames |
| **Grounding DINO** (Hugging Face Transformers) | Zero-shot pre-labels for the labeling pipeline |
| **Roboflow** | Labeling, dataset versions, train/test splits; Auto Label benchmarked |
| **Mapillary Vistas v2.0** | 18,000-image pre-training set (merged to one display class) |
| **Mapillary API** | Lebanese street-level photos for the test set |
| **Kaggle** (2× T4) | Full-Vistas training run |
| **OpenCV + ffmpeg** | Frame extraction, rotation, crops |
| **NumPy + SciPy** | Triangulation (least squares) and Hungarian matching |
| **OpenAI API (GPT-6.3 Astra)** | Fixed-choice description of each board crop (strict JSON schema), duplicate tiebreak, natural-language map search |
| **Supabase** | Postgres, Storage (videos, crops), Realtime (new points appear live), Row Level Security |
| **PostgreSQL + PostGIS** | Data model, 9 SQL migrations, spatial queries (candidate boards within 12 m, point-in-area) |
| **OCHA COD-AB boundaries** | Governorate, district and cadastral polygons (CC BY-IGO) |
| **Docker** | Worker image (CPU-only PyTorch), built with **Google Cloud Build** |
| **Google Cloud Run jobs** | One job per uploaded segment, scales to zero |
| **Workload Identity Federation** | Vercel starts Cloud Run jobs with no stored service-account key |
| **Next.js 15 + React + TypeScript** | Website, in-browser recorder, API routes |
| **MapLibre GL + OpenFreeMap** | Map: clusters, coloured points, area layers |
| **Tailwind CSS v4** | Styling |
| **tus (resumable uploads)** | Upload over flaky mobile connections |
| **Vercel** | Hosting (HTTPS is required for camera and GPS) |
| **pytest** | 61 tests: triangulation, matching, removal rule, track merging, orientation, Decree 1302 rules |
| **Claude Code** | AI coding agent (see below) |

## How I worked with Claude Code

I built this with **Claude Code** as my coding agent, and I want to be clear about the split.

**What Claude Code did:** wrote nearly all of the code (worker, SQL migrations, website, scripts and tests), ran the experiments, and explained each design option so I could choose.

**What I did:**
- **Scope and product decisions.** For example: one detector class instead of many, global assignment instead of nearest neighbour, "the newest drive is the truth", and the website as the only capture method.
- **Every label by hand.** I drew the test set and the drive frames myself. When Claude tried labeling some frames by eye, I judged them not good enough and redrew them.
- **The real-world work.** I filmed the drives in Lebanon, read the decree, and talked to the people who would use the tool.
- **Review against reality.** I checked outputs by looking at real crops and the map, not only at metrics. That is how I found the sideways crops, the duplicate boards in traffic, and boards from the same drive being marked as removed.

**How we worked:**
- I kept a running project spec, with decisions, open questions and status, that the agent read at the start of every session.
- Work went in small steps, each one tested before the next began.
- I delegated the code. I kept the judgment calls: what counts as a display, what to flag, and when a result is good enough.

## Repository layout

```
worker/            Python processing worker (Cloud Run job)
  pipeline/        track.py, triangulate.py, matching.py, classify.py, rules.py, flags.py, process.py
  tests/           pytest suite
  Dockerfile
web/               Next.js site: story page, map, in-browser recorder, API routes
supabase/          SQL migrations (schema, RLS policies, RPCs, PostGIS)
scripts/           data, labeling, training and evaluation scripts
training/kaggle/   Vistas conversion, training and fine-tuning scripts (Kaggle)
docs/              legal sources, taxonomy, labeling and capture guides
models/            model card (weights are a release download)
```

## Run it yourself

You need a Supabase project, a Google Cloud project, and an OpenAI API key.

```bash
# 1. Database
supabase link --project-ref <your-ref>
supabase db push

# 2. Worker (local run on a video + GPS log)
python -m venv .venv && .venv/bin/pip install -r worker/requirements.txt
# download best.pt from the v1.0 release into models/vistas_v2_kaggle/
export SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... OPENAI_API_KEY=...
.venv/bin/python -m worker.main local path/to/video.mp4 path/to/gps.json
.venv/bin/python -m pytest worker/tests

# 3. Website
cd web && npm install
# web/.env.local: NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_ANON_KEY, OPENAI_API_KEY, GCP settings
npm run dev

# 4. Deploy the worker image (Cloud Build, no local Docker needed)
./worker/build.sh
```

## Roadmap

- Fix stop-and-go duplicates: distance-based frame sampling, tuned on more segments.
- Measure location error against satellite imagery (v1 side offset vs v2 triangulation).
- Measure vision-model accuracy on ~100 hand-labeled crops.
- Distance rules from OpenStreetMap road data (Art. 4-9 intersections, Art. 2-15 spacing).
- Blur plates and faces; municipal login and a review page with a "false positive" button that also produces training data.
- Arabic interface.

## License and credits

- Code: **[AGPL-3.0](LICENSE)**. The detector is built on [Ultralytics YOLO](https://github.com/ultralytics/ultralytics), which is AGPL-3.0.
- Training data: [Mapillary Vistas](https://www.mapillary.com/dataset/vistas) (research license); Lebanese street-level photos from Mapillary (CC BY-SA).
- Boundaries: OCHA / CDR COD-AB (CC BY-IGO). Base map: OpenFreeMap / OpenStreetMap contributors.
- Law: Decree 1302 of 15 January 2015, Lebanon; Traffic Law 243/2012. See [`docs/legal-sources.md`](docs/legal-sources.md).
