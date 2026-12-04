import json
import os

with open("data/catalog_tags.json", "r", encoding="utf-8") as f:
    ct = json.load(f)
with open("data/playmcp-snapshot.json", "r", encoding="utf-8") as f:
    snap = {s["id"]: s for s in json.load(f)}

targets = [s for s in ct["servers"] if s["fit"] >= 2 and s["excluded_reason"] is None]
os.makedirs("scripts/data/try_batches", exist_ok=True)
batch_size = 60

for i in range(0, len(targets), batch_size):
    batch = targets[i : i + batch_size]
    bnum = i // batch_size + 1
    with open(f"scripts/data/try_batches/batch_{bnum:02d}.txt", "w", encoding="utf-8") as out:
        for idx, entry in enumerate(batch, start=i + 1):
            sid = entry["id"]
            s = snap[sid]
            name = s.get("name", "").replace("\n", " ")
            tools = []
            for t in (s.get("formattedTools") or [])[:6]:
                tdesc = " ".join((t.get("description") or "").split())[:65]
                tools.append(f"{t.get('name')}({tdesc})")
            starters = " | ".join(st.replace("\n", " ").strip()[:50] for st in (s.get("starterMessages") or [])[:2])
            out.write(f"[{idx}] {sid} | {name} | tags={entry['tags']}\n")
            out.write(f"  T: {'; '.join(tools)}\n")
            if starters:
                out.write(f"  S: {starters}\n")

print(f"Exported {len(targets)} target servers into {(len(targets)+batch_size-1)//batch_size} batches.")
