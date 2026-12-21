"""What stage 2 says about each board, as fixed choices (from docs/taxonomy.md).

One definition serves three uses: the hand-labeling page (scripts/make_label_page.py), the
prompt and JSON schema every vision model must answer with, and the model comparison
(scripts/compare_classifiers.py). Fixed choices instead of free text so answers can be scored
against hand labels and fed to the Decree 1302 rules without parsing prose.

The model only describes what it sees. It never decides legality: separate, tested rules in
code turn attributes into "possible violation of Art. X, needs review" flags.
"""

ATTRIBUTES: dict[str, dict] = {
    "structure": {
        "question": "What kind of structure is it?",
        "choices": {
            "unipole": "One thick pole with a large panel high up",
            "ground_billboard": "Board on legs or a short frame, eye level to mid height",
            "building_bridge_board": "Mounted on a rooftop, wall or bridge",
            "mini_pole_sign": "Small freestanding sign on its own thin pole",
            "attached_display": "Poster, panel or flag strapped to a pole, tree or traffic sign",
            "banner": "Fabric strung between poles or across the road",
            "bare_structure": "Frame or pole with no panel",
            "traffic_sign": "An official traffic or direction sign",
            "not_a_display": "Not a display at all (false detection)",
        },
    },
    # Art. 4-4 bans ads on lighting, electricity and phone poles and on trees. The three pole
    # kinds are merged: they often look alike in a crop and the article treats them the same.
    "mounted_on": {
        "question": "What is the display attached to?",
        "choices": {
            "own_support": "Its own pole, legs or frame",
            "utility_pole": "A lighting, electricity or phone pole",
            "tree": "A tree",
            "traffic_sign": "A traffic sign or its pole",
            "building_or_bridge": "A building, wall, rooftop or bridge",
            "other": "Something else",
            "unsure": "Can't tell from the photo",
        },
    },
    "content": {
        "question": "What does it show?",
        "choices": {
            "commercial_ad": "Advertises a product, service or business elsewhere",
            "own_premises": "Name of the shop or station it stands at",
            "political": "Political party, candidate or slogan",
            "religious": "Religious content",
            "official_notice": "Government or municipal notice",
            "empty": "Empty, blank or 'for rent'",
            "unreadable": "Too far or blurry to tell",
        },
    },
    "condition": {
        "question": "What condition is it in?",
        "choices": {
            "intact": "Looks intact",
            "damaged": "Torn, broken or rusted",
            "leaning": "Tilted or leaning",
            "unsure": "Can't tell",
        },
    },
    # The questions below feed specific Decree 1302 / Traffic Law 243 rules (docs/legal-sources.md).
    "location": {  # Art. 4-5 (bridges, tunnels), Art. 4-9 (roundabouts)
        "question": "Where does the display stand?",
        "choices": {
            "above_bridge": "On or above a bridge",
            "tunnel_entrance": "At a tunnel entrance or exit",
            "in_roundabout": "Inside a roundabout",
            "over_road": "Hanging above the road itself",
            "roadside": "Beside the road, none of the above",
            "unsure": "Can't tell",
        },
    },
    "blocks_sign": {  # Art. 4-7: banned where it blocks the view of a traffic sign
        "question": "Does it block the view of a traffic sign?",
        "choices": {"yes": "Yes", "no": "No", "unsure": "Can't tell"},
    },
    "owner_label": {  # Art. 13: owner name and licence number must be shown
        "question": "Is an owner name or licence number visible on it?",
        "choices": {"visible": "Yes", "not_visible": "No, clearly absent", "unsure": "Too small or far to tell"},
    },
    "digital": {  # Art. 5: rules for LED / electronic boards
        "question": "Is it an LED or electronic screen?",
        "choices": {"yes": "Yes", "no": "No", "unsure": "Can't tell"},
    },
}

# The labeling page only asks these; the rest are checked against the boards Astra flags.
LABELED = ["structure", "mounted_on", "content", "condition"]
