"""Recompute every board's Decree 1302 flags from the attributes already stored (no AI calls).
Run after changing worker/pipeline/rules.py:

    set -a && . ./.env && set +a && PYTHONPATH=. .venv/bin/python scripts/refresh_flags.py
"""

from collections import Counter

from worker.pipeline.db import Supabase
from worker.pipeline.flags import update_flags


def main() -> None:
    db = Supabase()
    boards = db.select("boards", {"select": "id", "visible": "eq.true", "attributes": "not.is.null"})
    n = Counter()
    for b in boards:
        for f in update_flags(db, b["id"]):
            n[f.article] += 1
    print(f"{len(boards)} classified boards; flags: {dict(n)}")


if __name__ == "__main__":
    main()
