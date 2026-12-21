"""Write a board's Decree 1302 flags from its current attributes (rules.py decides them).

Open flags ('needs_review') are replaced each time; flags a human already confirmed or
dismissed are left alone, so re-running the rules never undoes a review.
"""

from __future__ import annotations

from datetime import date

from . import rules
from .db import Supabase


def _days_with_current_content(sightings: list) -> int | None:
    """Days between the first and last sighting in the newest unbroken run of the same content
    (sightings newest first). Unclassified sightings are skipped."""
    run = [s for s in sightings if s["attributes"]]
    if not run:
        return None
    content = run[0]["attributes"].get("content")
    first = last = date.fromisoformat(run[0]["seen_at"][:10])
    for s in run[1:]:
        if s["attributes"].get("content") != content:
            break
        first = date.fromisoformat(s["seen_at"][:10])
    return (last - first).days


def update_flags(db: Supabase, board_id: str) -> list[rules.Flag]:
    rows = db.select("boards", {"select": "attributes", "id": f"eq.{board_id}"})
    if not rows:
        return []  # board deleted meanwhile
    sightings = db.select("sightings", {"select": "seen_at,attributes", "board_id": f"eq.{board_id}",
                                        "order": "seen_at.desc"})
    new = {f.article: f for f in rules.evaluate(rows[0]["attributes"], _days_with_current_content(sightings))}
    old = db.select("flags", {"select": "article,status", "board_id": f"eq.{board_id}"})
    reviewed = {f["article"] for f in old if f["status"] != "needs_review"}
    for f in old:
        if f["status"] == "needs_review" and f["article"] not in new:
            db.delete("flags", {"board_id": board_id, "article": f["article"]})
    open_now = {f["article"] for f in old if f["status"] == "needs_review"}
    for art, f in new.items():
        if art in reviewed:
            continue
        details = {"reason": f.reason, "tag": f.tag, "attributes": rows[0]["attributes"]}
        if art in open_now:
            db.update("flags", {"board_id": board_id, "article": art}, {"details": details})
        else:
            db.insert("flags", {"board_id": board_id, "article": art, "details": details})
    return list(new.values())
