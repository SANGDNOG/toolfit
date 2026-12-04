import json
import math
import re
from collections import Counter

with open("data/playmcp-snapshot.json", "r", encoding="utf-8") as f:
    snapshot_list = json.load(f)
with open("data/snapshot-meta.json", "r", encoding="utf-8") as f:
    meta = json.load(f)
with open("data/catalog_tags.json", "r", encoding="utf-8") as f:
    catalog = json.load(f)
with open("data/questions.json", "r", encoding="utf-8") as f:
    questions_data = json.load(f)

snapshot = {s["id"]: s for s in snapshot_list}


def validate_all():
    errors = []
    # 1. catalog_tags.json
    if catalog.get("snapshot_sha256") != meta["sha256"]:
        errors.append("snapshot_sha256 mismatch")
    tags = catalog.get("tags", [])
    if not (8 <= len(tags) <= 14):
        errors.append(f"tags count {len(tags)} not in 8..14")
    tag_ids = set()
    for t in tags:
        tid = t["id"]
        if not re.match(r"^[a-z][a-z0-9_]*$", tid):
            errors.append(f"tag id not snake_case: {tid}")
        if tid in tag_ids:
            errors.append(f"duplicate tag id: {tid}")
        tag_ids.add(tid)

    servers = catalog.get("servers", [])
    seen_ids = []
    for s in servers:
        sid = s["id"]
        seen_ids.append(sid)
        if sid not in snapshot:
            errors.append(f"unknown server id: {sid}")
        fit = s["fit"]
        if not isinstance(fit, int) or not (0 <= fit <= 3):
            errors.append(f"invalid fit on {sid}: {fit}")
        stags = s["tags"]
        note = s["note"]
        if fit >= 1:
            if not (1 <= len(stags) <= 3):
                errors.append(f"fit>=1 server {sid} tags count {len(stags)}")
            for st in stags:
                if st not in tag_ids:
                    errors.append(f"unknown tag {st} on {sid}")
            if not note or len(note) > 60:
                errors.append(f"fit>=1 server {sid} invalid note len {len(note)}")
        else:
            if stags != []:
                errors.append(f"fit=0 server {sid} has tags {stags}")
            if note != "":
                errors.append(f"fit=0 server {sid} has note {note}")

    if len(seen_ids) != len(snapshot_list) or set(seen_ids) != set(snapshot.keys()):
        errors.append(f"server coverage mismatch: seen={len(seen_ids)}, unique={len(set(seen_ids))}, expected={len(snapshot_list)}")

    # Each tag has >= 2 servers with fit >= 2 (task requirement)
    for tid in tag_ids:
        cnt = sum(1 for s in servers if s["fit"] >= 2 and tid in s["tags"])
        if cnt < 2:
            errors.append(f"tag {tid} has only {cnt} servers with fit>=2 (<2)")

    # try_saying checks (contract 2.2 + task 2)
    try_target = 0
    try_filled = 0
    try_over50 = 0
    try_not2 = 0
    for s in servers:
        if s["fit"] >= 2 and s["excluded_reason"] is None:
            try_target += 1
            ts = s.get("try_saying")
            if not isinstance(ts, list):
                try_not2 += 1
                errors.append(f"missing try_saying on {s['id']}")
                continue
            try_filled += 1
            if len(ts) != 2:
                try_not2 += 1
                errors.append(f"try_saying len != 2 on {s['id']}: {len(ts)}")
            for sent in ts:
                if not isinstance(sent, str) or not sent.strip():
                    errors.append(f"empty try_saying on {s['id']}")
                elif len(sent) > 50:
                    try_over50 += 1
                    errors.append(f"try_saying > 50 chars ({len(sent)}) on {s['id']}: {sent}")
    print(f"try_saying stats: target={try_target}, filled={try_filled}, over50={try_over50}, not2={try_not2}")

    # 2. questions.json
    qs = questions_data.get("questions", [])
    if not (5 <= len(qs) <= 7):
        errors.append(f"questions count {len(qs)} not in 5..7")
    choice_ids = set()
    reachable_tags = set()
    allow_login_false_count = 0
    for q in qs:
        qtype = q["type"]
        max_sel = q["max_select"]
        if qtype == "single" and max_sel != 1:
            errors.append(f"single question {q['id']} has max_select={max_sel}")
        if qtype == "multi" and not (2 <= max_sel <= 3):
            errors.append(f"multi question {q['id']} has max_select={max_sel}")
        choices = q["choices"]
        if not (3 <= len(choices) <= 6):
            errors.append(f"question {q['id']} choices count {len(choices)} not in 3..6")
        for c in choices:
            cid = c["id"]
            if cid in choice_ids:
                errors.append(f"duplicate choice id: {cid}")
            choice_ids.add(cid)
            for k, v in c.get("weights", {}).items():
                if k not in tag_ids:
                    errors.append(f"unknown weight tag {k} in {cid}")
                if not isinstance(v, int) or not (1 <= v <= 3):
                    errors.append(f"invalid weight {v} in {cid}")
                reachable_tags.add(k)
            flags = c.get("flags", {})
            if flags:
                if list(flags.keys()) != ["allow_login"] or not isinstance(flags["allow_login"], bool):
                    errors.append(f"invalid flags in {cid}: {flags}")
                if flags.get("allow_login") is False:
                    allow_login_false_count += 1

    missing_tags = tag_ids - reachable_tags
    if missing_tags:
        errors.append(f"unreachable tags in questions: {missing_tags}")
    if allow_login_false_count == 0:
        errors.append("no choice with allow_login: false")

    return errors


def recommend(answers, max_tools=6):
    q_map = {q["id"]: q for q in questions_data["questions"]}
    c_map = {}
    for q in questions_data["questions"]:
        for c in q["choices"]:
            c_map[c["id"]] = c

    need = {t["id"]: 0.0 for t in catalog["tags"]}
    allow_login = True
    login_ok = False
    for qid, cids in answers.items():
        q = q_map[qid]
        assert len(cids) <= q["max_select"] and len(cids) == len(set(cids))
        for cid in cids:
            c = c_map[cid]
            for tid, w in c.get("weights", {}).items():
                need[tid] += w
            flag_val = c.get("flags", {}).get("allow_login")
            if flag_val is False:
                allow_login = False
            elif flag_val is True:
                login_ok = True

    candidates = []
    for s in catalog["servers"]:
        if s["fit"] < 1 or s["excluded_reason"] is not None:
            continue
        snap = snapshot[s["id"]]
        auth = (snap.get("authConfigSummary") or {}).get("type", "NONE")
        if not allow_login and auth != "NONE":
            continue
        monthly = int(snap.get("monthlyToolCallCount") or 0)
        total = int(snap.get("totalToolCallCount") or 0)
        act = math.log10(1 + monthly)
        q_score = (1 + s["fit"]) * (1 + 0.3 * act)
        auth_coef = 1.0 if (auth == "NONE" or login_ok) else 0.7
        dormant_coef = 0.5 if (monthly == 0 and total < 10) else 1.0
        m_score = q_score * auth_coef * dormant_coef
        candidates.append((s, snap, m_score, monthly))

    rem = dict(need)
    picked = []
    used_ids = set()

    # 5a: 핵심 채우기 — need > 0 인 태그 상위 min(3, max_tools)개에 대해 주 태그(tags[0])가 t인 최고 m(s) 서버 선택
    core_tags = [tid for tid, val in sorted(need.items(), key=lambda x: (-x[1], x[0])) if val > 0][:min(3, max_tools)]
    for tid in core_tags:
        if len(picked) >= max_tools:
            break
        best = None
        for s, snap, m_score, monthly in candidates:
            if s["id"] in used_ids or s["tags"][0] != tid:
                continue
            key = (m_score, monthly, -int(s["id"]))
            if best is None or key > best[0]:
                best = (key, s, snap, m_score)
        if best is not None:
            _, s, snap, m_score = best
            gain = round(sum(rem[t] * m_score for t in s["tags"]), 4)
            picked.append((s["id"], snap["name"], s["fit"], s["tags"], gain, snap.get("monthlyToolCallCount"), (snap.get("authConfigSummary") or {}).get("type")))
            used_ids.add(s["id"])
            for t in s["tags"]:
                rem[t] = rem[t] / 2.0

    # 5b: 나머지 채우기
    while len(picked) < max_tools:
        best = None
        best_gain = -1.0
        for s, snap, m_score, monthly in candidates:
            if s["id"] in used_ids:
                continue
            gain = round(sum(rem[t] * m_score for t in s["tags"]), 4)
            if gain <= 0:
                continue
            key = (gain, monthly, -int(s["id"]))
            if best is None or key > best[0]:
                best = (key, s, snap, gain)
                best_gain = gain
        if best is None or best_gain <= 0:
            break
        _, s, snap, gain = best
        picked.append((s["id"], snap["name"], s["fit"], s["tags"], gain, snap.get("monthlyToolCallCount"), (snap.get("authConfigSummary") or {}).get("type")))
        used_ids.add(s["id"])
        for t in s["tags"]:
            rem[t] = rem[t] / 2.0

    top_tags = sorted(need.items(), key=lambda x: (-x[1], x[0]))[:3]
    return top_tags, picked


with open("data/personas.json", "r", encoding="utf-8") as f:
    personas_data = json.load(f)

errs = validate_all()
print("Validation errors:", len(errs))
for e in errs:
    print("  ERROR:", e)

print("\n=== Fit & Tag Distribution ===")
fit_counts = Counter(s["fit"] for s in catalog["servers"])
print("Fit counts:", dict(sorted(fit_counts.items())))
for t in catalog["tags"]:
    tid = t["id"]
    total = sum(1 for s in catalog["servers"] if tid in s["tags"])
    fit2 = sum(1 for s in catalog["servers"] if s["fit"] >= 2 and tid in s["tags"])
    print(f"  {tid}: total={total}, fit>=2={fit2}")

server_map = {s["id"]: s for s in catalog["servers"]}
persona_failures = 0
for p in personas_data["personas"]:
    pid = p["id"]
    desc = p["description"]
    ans = p["answers"]
    top_tags, picked = recommend(ans)
    picked_ids = set(item[0] for item in picked)
    top_tag_ids = [t[0] for t in top_tags]

    bundles = p["expect_in_top6"]
    assert 1 <= len(bundles) <= 3, f"{pid} expect_in_top6 bundle count {len(bundles)}"

    # 앞 두 태그마다 그 태그를 주 태그로 가진 서버 묶음이 하나 이상 있는지 검사
    primary_tags_in_bundles = {server_map[sid]["tags"][0] for b in bundles for sid in b}
    missing_primary = [t for t in p["expect_tags_top3"][:2] if t not in primary_tags_in_bundles]

    missing_bundles = [b for b in bundles if not any(sid in picked_ids for sid in b)]
    missing_tags = [tid for tid in p["expect_tags_top3"] if tid not in top_tag_ids]
    print(f"\n=== {pid}: {desc} ===")
    print("Top3 tags:", top_tags)
    for rank, item in enumerate(picked, 1):
        print(f"  {rank}. [{item[0]}] {item[1]} (fit={item[2]}, tags={item[3]}, gain={item[4]}, m={item[5]}, auth={item[6]})")
    if missing_bundles or missing_tags or missing_primary:
        persona_failures += 1
        print(f"  MISMATCH: missing_bundles={missing_bundles}, missing_tags={missing_tags}, missing_primary={missing_primary}")
    else:
        print("  EXPECTATION CHECK: PASS")

assert len(errs) == 0, "Contract validation failed!"
assert persona_failures == 0, "Persona expectation check failed!"
print("\nALL CHECKS PASSED!")
