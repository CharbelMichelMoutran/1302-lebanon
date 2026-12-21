import itertools

from worker.pipeline.attributes import ATTRIBUTES
from worker.pipeline.rules import ARTICLES, evaluate

BASE = {
    "structure": "attached_display", "mounted_on": "own_support", "content": "commercial_ad",
    "condition": "intact", "location": "roadside", "blocks_sign": "no", "owner_label": "unsure",
    "digital": "no", "reason": "",
}


def arts(**over):
    return [f.article for f in evaluate({**BASE, **over})]


def test_clean_board_has_no_flags():
    assert arts() == []


def test_not_classified_has_no_flags():
    assert evaluate(None) == [] and evaluate({}) == []


def test_4_4_ad_on_utility_pole_or_tree():
    assert arts(mounted_on="utility_pole") == ["1302 Art. 4-4"]
    assert arts(mounted_on="tree") == ["1302 Art. 4-4"]


def test_4_4_needs_an_advertisement():
    assert arts(mounted_on="utility_pole", content="official_notice") == []
    assert arts(mounted_on="utility_pole", content="empty") == []
    assert arts(mounted_on="utility_pole", content="own_premises") == []
    assert arts(mounted_on="utility_pole", structure="traffic_sign") == []


def test_political_is_an_ad_and_tagged():
    f = evaluate({**BASE, "mounted_on": "utility_pole", "content": "political"})
    assert [(x.article, x.tag) for x in f] == [("1302 Art. 4-4", "political")]


def test_religious_is_an_ad_tagged_with_holiday_note():
    f = evaluate({**BASE, "mounted_on": "tree", "content": "religious"})
    assert f[0].tag == "religious" and "Art. 3-1" in f[0].reason and "check the date" in f[0].reason


def test_religious_seen_over_a_month_says_so():
    f = evaluate({**BASE, "mounted_on": "tree", "content": "religious"}, seen_days=45)
    assert "45 days" in f[0].reason
    assert "check the date" in evaluate({**BASE, "mounted_on": "tree", "content": "religious"}, seen_days=20)[0].reason


def test_commercial_has_no_tag_and_unreadable_has_note():
    assert evaluate({**BASE, "mounted_on": "tree"})[0].tag is None
    assert "unreadable" in evaluate({**BASE, "mounted_on": "tree", "content": "unreadable"})[0].reason


def test_4_5_bridges_and_tunnels():
    assert arts(location="above_bridge") == ["1302 Art. 4-5"]
    assert arts(location="tunnel_entrance") == ["1302 Art. 4-5"]


def test_4_7_on_or_blocking_traffic_sign():
    assert arts(mounted_on="traffic_sign") == ["1302 Art. 4-7"]
    assert arts(blocks_sign="yes") == ["1302 Art. 4-7"]
    assert arts(blocks_sign="unsure") == []


def test_4_9_roundabout_and_53_2_over_road():
    assert arts(location="in_roundabout") == ["1302 Art. 4-9"]
    assert arts(structure="banner", location="over_road") == ["Traffic Law 243 Art. 53-2"]


def test_13_only_big_commercial_boards_when_sure():
    assert arts(structure="unipole", owner_label="not_visible") == ["1302 Art. 13"]
    assert arts(structure="unipole", owner_label="unsure") == []
    assert arts(structure="attached_display", owner_label="not_visible") == []


def test_15_condition_and_bare_structures():
    assert arts(condition="damaged") == ["1302 Art. 15-2"]
    assert arts(condition="leaning") == ["1302 Art. 15-1/15-2"]
    assert arts(structure="traffic_sign", condition="damaged") == []
    assert arts(structure="bare_structure", content="empty") == ["1302 Art. 15-6"]


def test_traffic_signs_and_false_detections_never_flagged():
    for s in ("traffic_sign", "not_a_display"):
        assert arts(structure=s, mounted_on="utility_pole", location="over_road", condition="damaged") == []


def test_several_articles_at_once():
    assert set(arts(mounted_on="utility_pole", condition="damaged")) == {"1302 Art. 4-4", "1302 Art. 15-2"}


def test_every_flag_article_is_listed():
    # every combination of the rule-relevant answers: no flag may use an unlisted article name
    keys = ["structure", "mounted_on", "content", "condition", "location", "blocks_sign", "owner_label"]
    for combo in itertools.product(*(ATTRIBUTES[k]["choices"] for k in keys)):
        for f in evaluate({**BASE, **dict(zip(keys, combo))}):
            assert f.article in ARTICLES


def test_days_with_current_content_counts_newest_unbroken_run():
    from worker.pipeline.flags import _days_with_current_content
    rel = {"content": "religious"}
    s = [  # newest first
        {"seen_at": "2026-03-10T10:00:00+00:00", "attributes": rel},
        {"seen_at": "2026-02-20T10:00:00+00:00", "attributes": None},  # unclassified: skipped
        {"seen_at": "2026-02-01T10:00:00+00:00", "attributes": rel},
        {"seen_at": "2026-01-01T10:00:00+00:00", "attributes": {"content": "commercial_ad"}},
    ]
    assert _days_with_current_content(s) == 37
    assert _days_with_current_content([]) is None
