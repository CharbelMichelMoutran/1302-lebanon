"""Decree 1302 (and Traffic Law 243) as separate rules over the attributes Astra gives a board.

Each rule is one small function: attributes -> a Flag or None. The model only describes what it
sees; these rules are the only place a "possible violation" is decided, so every flag can be
explained ("Art. 4-4: mounted on a utility pole") and every rule is unit-tested.

Only rules from docs/legal-sources.md. A flag always means "possible violation, needs review",
never a legal finding. Articles that a photo + GPS cannot check are listed in NOT_CHECKABLE
so the map can say what was NOT checked, instead of implying a board is legal.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

# Decree 1302 never mentions political content, and Art. 4 bans "advertisements and advertising
# boards of all kinds" (checked in the Arabic text, docs/legal-sources.md). So political and
# religious posters are treated as advertisements, tagged so reviewers can filter them (user's
# decision, 2026-12-19). Religious ones get the Art. 3-1 note: banners for official religious and
# national holidays are allowed for at most one month, in agreement with the municipality.
# Unreadable posters are flagged with a note (on a pole they are almost always posters).
AD_CONTENT = {"commercial_ad", "political", "religious"}
TAGGED = {"political", "religious"}
NOT_ADS = {"traffic_sign", "not_a_display"}  # structures that are never "an advertisement"
BIG_BOARDS = {"unipole", "ground_billboard", "building_bridge_board"}
HOLIDAY_MAX_DAYS = 31  # Art. 3-1: "one month at most"


@dataclass(frozen=True)
class Flag:
    article: str               # e.g. "1302 Art. 4-4"
    reason: str                # one sentence a reviewer can check against the photo
    tag: Optional[str] = None  # "political" / "religious": content type, for filtering and review


def _ad_note(a: dict) -> Optional[str]:
    """None if not an advertisement; otherwise a note to append to the reason ('' if none)."""
    if a.get("structure") in NOT_ADS:
        return None
    c = a.get("content")
    if c == "religious":
        days = a.get("_seen_days")
        if days is not None and days > HOLIDAY_MAX_DAYS:
            return f" Religious content seen over {days} days: longer than the one-month holiday allowance (Art. 3-1)."
        return (" Religious content: Art. 3-1 allows holiday banners for at most one month with the"
                " municipality's agreement; check the date and permission.")
    if c in AD_CONTENT:
        return ""
    if c == "unreadable":
        return " Content unreadable: check it is an advertisement."
    return None


def _flag(a: dict, article: str, reason: str) -> Flag:
    c = a.get("content")
    return Flag(article, reason, c if c in TAGGED else None)


def art_4_4(a: dict) -> Optional[Flag]:
    """Ads banned on lighting, electricity and phone poles and on trees."""
    note = _ad_note(a)
    if note is None:
        return None
    if a.get("mounted_on") == "utility_pole":
        return _flag(a, "1302 Art. 4-4", "Advertisement attached to a lighting, electricity or phone pole." + note)
    if a.get("mounted_on") == "tree":
        return _flag(a, "1302 Art. 4-4", "Advertisement attached to a tree." + note)
    return None


def art_4_5(a: dict) -> Optional[Flag]:
    """Ads banned above bridges and at tunnel entrances and exits."""
    note = _ad_note(a)
    if note is None:
        return None
    if a.get("location") == "above_bridge":
        return _flag(a, "1302 Art. 4-5", "Advertisement on or above a bridge." + note)
    if a.get("location") == "tunnel_entrance":
        return _flag(a, "1302 Art. 4-5", "Advertisement at a tunnel entrance or exit." + note)
    return None


def art_4_7(a: dict) -> Optional[Flag]:
    """Ads banned on traffic signs, within 10 m of them, or where they block visibility.
    (The 10 m part needs positions more precise than car GPS; not checked here.)"""
    note = _ad_note(a)
    if note is None:
        return None
    if a.get("mounted_on") == "traffic_sign":
        return _flag(a, "1302 Art. 4-7", "Advertisement attached to a traffic sign." + note)
    if a.get("blocks_sign") == "yes":
        return _flag(a, "1302 Art. 4-7", "Advertisement blocks the view of a traffic sign." + note)
    return None


def art_4_9_roundabout(a: dict) -> Optional[Flag]:
    """Ads banned inside roundabouts. (The 50 m-from-intersection part needs road data.)"""
    note = _ad_note(a)
    if note is not None and a.get("location") == "in_roundabout":
        return _flag(a, "1302 Art. 4-9", "Advertisement inside a roundabout." + note)
    return None


def traffic_law_53_2(a: dict) -> Optional[Flag]:
    """Traffic Law 243 Art. 53-2: no advertising objects on the public road or hung above it."""
    note = _ad_note(a)
    if note is not None and a.get("location") == "over_road":
        return _flag(a, "Traffic Law 243 Art. 53-2", "Advertisement hanging above the road." + note)
    return None


def art_13(a: dict) -> Optional[Flag]:
    """Each board must show the owner's name and licence number. Only for big commercial boards,
    and only when the model is sure the label is absent (small labels are often unreadable)."""
    if a.get("structure") in BIG_BOARDS and a.get("content") == "commercial_ad" and a.get("owner_label") == "not_visible":
        return Flag("1302 Art. 13", "No owner name or licence number visible on the board.")
    return None


def art_15_2(a: dict) -> Optional[Flag]:
    """Continuous maintenance required (15-2); built to resist wind and storms (15-1)."""
    if a.get("structure") in NOT_ADS:
        return None
    if a.get("condition") == "damaged":
        return Flag("1302 Art. 15-2", "Board looks damaged (maintenance required).")
    if a.get("condition") == "leaning":
        return Flag("1302 Art. 15-1/15-2", "Structure looks tilted or leaning (must resist wind and storms).")
    return None


def art_15_6(a: dict) -> Optional[Flag]:
    """On dismantling, the base remnants must be removed. A bare frame may be a remnant, or may
    just be waiting for a new poster: a human decides."""
    if a.get("structure") == "bare_structure":
        return Flag("1302 Art. 15-6", "Bare frame or pole with no panel: possible remnant of a dismantled board.")
    return None


RULES: list[Callable[[dict], Optional[Flag]]] = [
    art_4_4, art_4_5, art_4_7, art_4_9_roundabout, traffic_law_53_2, art_13, art_15_2, art_15_6,
]

# Every article a rule can flag (the search bar lets users filter by these).
ARTICLES = [
    "1302 Art. 4-4", "1302 Art. 4-5", "1302 Art. 4-7", "1302 Art. 4-9", "Traffic Law 243 Art. 53-2",
    "1302 Art. 13", "1302 Art. 15-2", "1302 Art. 15-1/15-2", "1302 Art. 15-6",
]

# What the map lists as "not checked" so a blue board is never read as "legal".
NOT_CHECKABLE = {
    "1302 Art. 7": "Permit: needs the municipality's permit records.",
    "1302 Art. 6": "Size category: the size table is an annex that is not online.",
    "1302 Art. 2-14": "Setback from the asphalt: phone GPS is not precise enough.",
    "1302 Art. 2-15": "Spacing and island width: needs precise positions (not built yet).",
    "1302 Art. 4-7 (10 m)": "Within 10 m of a traffic sign: needs precise positions.",
    "1302 Art. 4-9 (50 m)": "Within 50 m of intersections and bends: needs road data (not built yet).",
    "1302 Art. 4 (other)": "Distance to places of worship, cemeteries, sea, archaeological sites: not built yet.",
    "1302 Art. 5": "LED brightness and timing: can't be measured from a video.",
}


def evaluate(attributes: Optional[dict], seen_days: Optional[int] = None) -> list[Flag]:
    """All flags for one board. No attributes yet (not classified) -> no flags.
    seen_days: how long the board has shown its current content (first to last sighting with
    that content), used by the Art. 3-1 holiday allowance for religious banners."""
    if not attributes:
        return []
    a = {**attributes, "_seen_days": seen_days}
    return [f for f in (rule(a) for rule in RULES) if f is not None]
