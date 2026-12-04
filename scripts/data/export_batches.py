import json
import os

with open("data/playmcp-snapshot.json", "r", encoding="utf-8") as f:
    servers = json.load(f)

os.makedirs("scripts/data/batches", exist_ok=True)
batch_size = 40

for i in range(0, len(servers), batch_size):
    batch = servers[i : i + batch_size]
    batch_num = i // batch_size + 1
    out_path = f"scripts/data/batches/batch_{batch_num:02d}.txt"
    with open(out_path, "w", encoding="utf-8") as out:
        for idx, s in enumerate(batch, start=i + 1):
            sid = s.get("id")
            name = s.get("name", "").replace("\n", " ")
            auth = (s.get("authConfigSummary") or {}).get("type", "NONE")
            monthly = s.get("monthlyToolCallCount", "0")
            total = s.get("totalToolCallCount", "0")
            team = (s.get("teamProfile") or {}).get("name", "")
            desc = (s.get("description") or "").replace("\r", "").strip()
            desc_short = " / ".join(line.strip() for line in desc.splitlines() if line.strip())
            if len(desc_short) > 260:
                desc_short = desc_short[:260] + "..."
            tools = s.get("formattedTools") or []
            tool_strs = []
            for t in tools[:10]:
                tname = t.get("name", "")
                tdesc = (t.get("description") or "").replace("\n", " ").strip()
                if len(tdesc) > 60:
                    tdesc = tdesc[:60] + "..."
                tool_strs.append(f"{tname}({tdesc})")
            if len(tools) > 10:
                tool_strs.append(f"...+{len(tools)-10} more")
            starters = s.get("starterMessages") or []
            starter_str = " | ".join(st.replace("\n", " ").strip()[:60] for st in starters[:3])
            out.write(f"[{idx}] ID={sid} | {name} | auth={auth} | m={monthly} t={total} | team={team}\n")
            out.write(f"  DESC: {desc_short}\n")
            out.write(f"  TOOLS({len(tools)}): {'; '.join(tool_strs)}\n")
            if starter_str:
                out.write(f"  STARTERS: {starter_str}\n")
            out.write("\n")

print(f"Exported {len(servers)} servers into {(len(servers) + batch_size - 1) // batch_size} batches.")
