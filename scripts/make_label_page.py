"""Build a local page for hand-labeling board crops with the stage-2 attributes.

These hand labels are the answer key for comparing vision models (scripts/compare_classifiers.py).
The page is a single static HTML file next to local copies of the crops; labels autosave
in the browser (localStorage) and "Export" downloads them as crop_labels.json.

    PYTHONPATH=. .venv/bin/python scripts/make_label_page.py --limit 100
    open data/label/index.html
    # label, click Export, move the file to data/label/crop_labels.json
"""

import argparse
import json
import os
import random
from pathlib import Path

import requests

from worker.pipeline.attributes import ATTRIBUTES, LABELED


def load_env(path=".env"):
    for line in Path(path).read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="data/label/index.html")
    a = ap.parse_args()

    load_env()
    url, key = os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    r = requests.get(
        f"{url}/rest/v1/boards",
        params={"select": "id,cover_crop_path,last_seen", "visible": "eq.true", "cover_crop_path": "not.is.null"},
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
        timeout=(10, 60),
    )
    r.raise_for_status()
    boards = r.json()
    # random sample, not the first N: the first N would all come from one street
    random.Random(a.seed).shuffle(boards)

    # Copy crops locally and key labels by file name: reprocessing a segment recreates its boards
    # with new ids and photo paths, and the answer key must not break when that happens.
    out = Path(a.out)
    crops = out.parent / "crops"
    crops.mkdir(parents=True, exist_ok=True)
    items = []
    for b in boards[: a.limit]:
        name = f"{b['id']}.jpg"
        if not (crops / name).exists():
            img = requests.get(f"{url}/storage/v1/object/public/photos/{b['cover_crop_path']}", timeout=(10, 60))
            img.raise_for_status()
            (crops / name).write_bytes(img.content)
        items.append({"id": name, "img": f"crops/{name}"})

    html = TEMPLATE.replace("__ITEMS__", json.dumps(items)).replace("__ATTRS__", json.dumps({k: ATTRIBUTES[k] for k in LABELED}))
    out.write_text(html)
    print(f"{len(items)} crops -> {out}")


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Label crops</title>
<style>
  body{font:15px system-ui,sans-serif;margin:0;background:#f1f5f9;color:#0f172a}
  main{max-width:1100px;margin:0 auto;padding:16px;display:grid;grid-template-columns:1fr 380px;gap:16px}
  @media(max-width:800px){main{grid-template-columns:1fr}}
  img{width:100%;max-height:75vh;object-fit:contain;background:#0f172a;border-radius:10px}
  .bar{display:flex;gap:8px;align-items:center;margin-bottom:8px}
  .q{background:#fff;border-radius:10px;padding:10px;margin-bottom:10px}
  .q h3{margin:0 0 6px;font-size:13px;color:#475569}
  .q.active{outline:2px solid #4f46e5}
  button{font:inherit;border:1px solid #cbd5e1;background:#fff;border-radius:8px;padding:6px 10px;margin:2px;cursor:pointer;text-align:left}
  button.on{background:#4f46e5;color:#fff;border-color:#4f46e5}
  kbd{font-size:11px;color:#64748b;margin-right:4px}
  button.on kbd{color:#c7d2fe}
  .muted{color:#64748b;font-size:13px}
</style></head><body>
<main>
  <section>
    <div class="bar">
      <button id="prev">← Prev</button><button id="next">Next →</button>
      <button id="skip">Next unlabeled</button>
      <span id="pos" class="muted"></span>
      <span style="flex:1"></span><button id="export">Export</button>
    </div>
    <img id="img" alt="board crop">
    <p class="muted">Number keys pick a choice for the highlighted question (it then moves on). ←/→ change crop.</p>
  </section>
  <section id="qs"></section>
</main>
<script>
const ITEMS = __ITEMS__, ATTRS = __ATTRS__, KEYS = Object.keys(ATTRS);
const store = (() => { try { return JSON.parse(localStorage.getItem("crop_labels") || "{}"); } catch { return {}; } })();
const save = () => { try { localStorage.setItem("crop_labels", JSON.stringify(store)); } catch {} };
let i = 0, active = 0;
const done = (id) => store[id] && KEYS.every((k) => store[id][k]);

function render() {
  const it = ITEMS[i], lab = store[it.id] || {};
  document.getElementById("img").src = it.img;
  document.getElementById("pos").textContent = `${i + 1} / ${ITEMS.length} · ${ITEMS.filter((x) => done(x.id)).length} labeled`;
  const qs = document.getElementById("qs"); qs.innerHTML = "";
  KEYS.forEach((k, qi) => {
    const d = document.createElement("div"); d.className = "q" + (qi === active ? " active" : "");
    d.innerHTML = `<h3>${ATTRS[k].question}</h3>`;
    Object.entries(ATTRS[k].choices).forEach(([v, label], ci) => {
      const b = document.createElement("button");
      b.className = lab[k] === v ? "on" : "";
      b.innerHTML = `<kbd>${ci + 1}</kbd>${label}`;
      b.onclick = () => pick(qi, v);
      d.appendChild(b);
    });
    qs.appendChild(d);
  });
}
function pick(qi, v) {
  const id = ITEMS[i].id; store[id] = { ...(store[id] || {}), [KEYS[qi]]: v };
  // a false detection has no mount, content or condition
  if (KEYS[qi] === "structure" && v === "not_a_display") { store[id] = { structure: v, mounted_on: "other", content: "unreadable", condition: "unsure" }; }
  save();
  active = qi + 1;
  if (active >= KEYS.length || done(id)) { active = 0; if (done(id)) go(1); else render(); } else render();
}
function go(d) { i = Math.min(Math.max(i + d, 0), ITEMS.length - 1); active = 0; render(); }
document.getElementById("prev").onclick = () => go(-1);
document.getElementById("next").onclick = () => go(1);
document.getElementById("skip").onclick = () => { const j = ITEMS.findIndex((x) => !done(x.id)); if (j >= 0) { i = j; active = 0; render(); } };
document.getElementById("export").onclick = () => {
  const blob = new Blob([JSON.stringify(store, null, 1)], { type: "application/json" });
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "crop_labels.json"; a.click();
};
document.addEventListener("keydown", (e) => {
  if (e.key === "ArrowRight") go(1); else if (e.key === "ArrowLeft") go(-1);
  else if (/^[1-9]$/.test(e.key)) { const ch = Object.keys(ATTRS[KEYS[active]].choices); const v = ch[+e.key - 1]; if (v) pick(active, v); }
});
render();
</script></body></html>
"""

if __name__ == "__main__":
    main()
