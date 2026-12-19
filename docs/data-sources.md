# Data sources

| Source | What | License | Notes |
|---|---|---|---|
| Mapillary (`scripts/fetch_mapillary.py`) | Street-level photos of Lebanese streets (Hamra, Dora, Jal el Dib, Jounieh), with GPS, compass angle and sequence | CC BY-SA 4.0 | Faces and plates auto-blurred by Mapillary. Per-image source URL in each `data/mapillary/<area>/metadata.json`. Accessed through the Graph API with the user's token (in `.env`, never committed). Mostly captured in 2019–2020. |
