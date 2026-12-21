"""Copy the attribute choices and the not-checkable articles to the web app, so the map shows
the same labels the model was asked with. Re-run after editing worker/pipeline/attributes.py
or rules.py:  PYTHONPATH=. .venv/bin/python scripts/export_attributes.py
"""

import json
from pathlib import Path

from worker.pipeline.attributes import ATTRIBUTES
from worker.pipeline.rules import ARTICLES, NOT_CHECKABLE

out = Path("web/src/lib/attributes.json")
out.write_text(json.dumps({"attributes": ATTRIBUTES, "articles": ARTICLES, "not_checkable": NOT_CHECKABLE}, indent=1, ensure_ascii=False) + "\n")
print("wrote", out)
