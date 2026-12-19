# Roadside display taxonomy

A **roadside display** is any structure or surface along the road that carries an image or text. Classes are by **mounting** (visible from a car), not by size or legal category (the Decree 1302 A–D size table is not online, and a camera can't measure size precisely). Legal references: `docs/legal-sources.md`.

Agreed 2026-12-14. Extend it as the roads reveal displays the list doesn't cover.

## Axis 1: Structure (detector classes)
| # | Class | Looks like | Main Decree 1302 hook |
|---|---|---|---|
| 1 | `unipole` | One thick pole, large panel high up, often 2–3 faces | Engineering study (Art. 7), 500 m spacing (2-15), storm resistance (15-1) |
| 2 | `ground_billboard` | 4x3-type board on legs or a short frame, roughly eye level to mid height | Setback (2-14), 75–100 m spacing |
| 3 | `building_bridge_board` | Mounted on a rooftop, wall or bridge | 2-7 to 2-9, 2-16, 4-5 |
| 4 | `mini_pole_sign` | Small freestanding sign on its own thin pole (MUPI, minipole) | 2-14, 75 m spacing |
| 5 | `attached_display` | Poster, panel or flag strapped to a utility pole, tree or traffic sign | Flat ban (4-4, 4-7) |
| 6 | `banner` | Fabric strung between poles or across the road | Temporary only (Art. 3) |
| 7 | `bare_structure` | Frame or pole with no panel (remnant) | Remove with base (15-6) |

**Build order:** class 1 first, then 5, then the rest.

## Axis 2: Content (vision-language model on each crop, no training)
`commercial_ad`, `political`, `religious`, `own_premises` (shop or station name; legal within limits per 2-10, 2-11, 2-13, so **never flag as an ad**), `official_notice`, `empty`.

## Axis 3: Condition (attributes)
`intact` / `damaged` / `leaning`; owner label visible yes/no (Art. 13); LED/digital yes/no.

## Not targets
Traffic and direction signs, delineator posts, streetlights and utility poles with nothing attached, signs flat on shop facades. Hard negatives for the detector: telecom masts, water towers, plain lampposts.
