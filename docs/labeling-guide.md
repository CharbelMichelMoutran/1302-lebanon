# Labeling guide: `roadside_display` + `traffic_sign`

Two classes. Consistency matters more than perfection: the model learns your rules, including your mistakes.

## Box it
Any **fixed** display carrying an image or text, visible from the road:
- unipoles, ground billboards, rooftop, wall and bridge boards
- mini-pole signs (including shop signs on their own pole)
- posters, panels and flags attached to utility poles, lampposts, trees or traffic-sign poles
- banners strung between poles or across the road
- signs **projecting** out from a building (perpendicular to the facade)
- empty frames ("for rent", blank panel): still a display

## Don't box it as `roadside_display`
- official traffic signs (those get their own class, `traffic_sign`, below)
- lettering or signs **flat on a shop facade** (the shop's fascia)
- anything inside a shop window, window stickers
- ads on vehicles (buses, trucks, taxis)
- plain poles, lampposts or utility poles with nothing attached (no box at all)

## How to draw the box
- **Box the panel only**, not the pole or building under it. The structure (unipole versus rooftop) is decided later from a wider crop.
- **Tight**: edges touch the panel's edges.
- **Partly hidden**: box the visible part if you can still tell it's a display.
- **Far away**: with the whole image fitting the screen (no zoom), if you can recognize it as a display, box it (zoom in only to draw the box precisely). If you'd have to zoom in to decide, skip it. Reason: in video the car keeps approaching, so the system gets closer, clearer views of every display anyway.
- **Stacked or side-by-side boards**: one box per panel.
- **Double-sided board seen at an angle**: one box.

## `traffic_sign` (added 2026-12-15 at the mayor's request: signage studies, and Decree 1302 Arts. 4-6/4-7/4-8)
- **Box:** official road signs of any standard type: regulatory (stop, yield, no entry, speed limit, no parking), warning (curve, pedestrian crossing), direction/guide signs, place-name signs.
- **Box the sign plate only**, not its pole. Back of a sign (you can't see the face): skip it.
- **Don't box:** traffic lights, street-name plates on walls, painted road markings, private or shop direction arrows (those are `roadside_display` if they're on their own pole).
- Same far-away rule: recognizable without zooming, box it.
- Type the class name exactly `traffic_sign` the first time; afterwards pick it from the menu.

## Displays on buildings
- **Box:** billboard-type panels mounted on a wall or roof, large vinyl ads covering a facade (often for another brand), signs projecting from the building.
- **Don't box:** the shop's own name strip or lettering flat on its facade, directly above its door or window.
- Quick test: *would this panel make sense anywhere else?* An ad board, yes, so box it. "Abou Joseph Pharmacy" over the pharmacy, no, so don't.

## Every image, every display
- Box **every** display in the image. A display you skip teaches the model it's background.
- Delete wrong pre-labels, fix loose ones, add missed ones.
- An image with **no displays**: delete all boxes and mark it "null" (no objects). These are valuable.

## Hard cases
Write down any case you're unsure about, with the image ID. We decide a rule and add it here, so the dataset stays consistent.
