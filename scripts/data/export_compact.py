import json
import os

with open("data/playmcp-snapshot.json", "r", encoding="utf-8") as f:
    servers = json.load(f)

os.makedirs("scripts/data/compact", exist_ok=True)
batch_size = 65  # 8 batches of ~65 servers -> ~32KB each, well under 46KB

for i in range(0, len(servers), batch_size):
    batch = servers[i : i + batch_size]
    bnum = i // batch_size + 1
    out_path = f"scripts/data/compact/compact_{bnum:02d}.txt"
    with open(out_path, "w", encoding="utf-8") as out:
        for idx, s in enumerate(batch, start=i + 1):
            sid = s.get("id")
            name = s.get("name", "").replace("\n", " ")
            auth = (s.get("authConfigSummary") or {}).get("type", "NONE")
            m = s.get("monthlyToolCallCount", "0")
            t = s.get("totalToolCallCount", "0")
            desc = " ".join((s.get("description") or "").split())
            if len(desc) > 160:
                desc = desc[:160] + "..."
            tools = [tl.get("name", "") for tl in (s.get("formattedTools") or [])]
            tstr = ", ".join(tools[:8]) + (f" (+{len(tools)-8})" if len(tools) > 8 else "")
            out.write(f"[{idx}] {sid} | {name} | {auth} | m={m} t={t}\n")
            out.write(f"  D: {desc}\n")
            out.write(f"  T({len(tools)}): {tstr}\n")

print("Done:", (len(servers) + batch_size - 1) // batch_size, "files")
