import importlib.util
import json
import sys
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pytest

from toolfit.data import load_catalog
from toolfit.service import recommend_toolbox

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/endpoint/check_plan.py"
spec = importlib.util.spec_from_file_location("endpoint_check_plan", SCRIPT)
check_plan = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = check_plan
spec.loader.exec_module(check_plan)

FAKE_KEY = "fake-test-key-57"
CODE = "q1a.q2ab.q3d.q4ad.q6a"
COUNT_CODE = "q1a.q2-.q3-.q4-.q6a"
GUIDE = "**도구함 담기:** 위 링크에서 각 서버를 열어 내 PlayMCP 도구함에 추가하세요."


@pytest.fixture(scope="module")
def production_catalog():
    return load_catalog(ROOT / "data")


@pytest.fixture(scope="module")
def plan_rows(production_catalog):
    return recommend_toolbox(production_catalog, profile_code=CODE)["toolbox"]


def card_text(rows):
    cards = []
    for rank, row in enumerate(rows, 1):
        name, url = row["name"], row["url"]
        if rank % 3 == 1:
            title = f"{rank}. **{name}** — {url}"
        elif rank % 3 == 2:
            title = f"**{rank}. {name}**\n링크: <{url}>"
        else:
            title = f"{rank}) **[{name}]({url})**"
        example = row["starter_messages"][0]
        cards.append(f'{title}\n\n- **추천 이유:** 자료를 찾아 줍니다.\n**이렇게 말해 보세요:**\n> “{example}”')
    return "\n\n".join(cards)


def candidate(rows):
    saramin, dart = rows[1:3]
    return (
        f"**정규 프로필 코드:** {CODE}\n\n{card_text(rows)}\n\n"
        "### **준비표 (금요일까지)**\n"
        f'- **[{saramin["name"]}]** 서울 공고 찾아보기 | **완료:** 공고 링크 하나 확인 | '
        f'**이렇게 말해 보세요:** “{saramin["starter_messages"][0]}”\n'
        f'- [{dart["name"]}] 공시 찾아보기 |\n'
        f'  완료 조건: 조회 결과 확인 | 이렇게 말해 보세요: "{dart["starter_messages"][0]}"\n\n{GUIDE}'
    )


@contextmanager
def endpoint_with(*replies):
    queued = iter(replies)
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, self.headers.get("x-api-key") == FAKE_KEY, body))
            message = {"results": {"message": {"text": next(queued)}}}
            payload = json.dumps({"outputs": [{"outputs": [message]}]}, ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/agent/v1/run", requests
        finally:
            server.shutdown()
            thread.join()


def run_check(tmp_path, monkeypatch, *replies, case="4"):
    monkeypatch.setenv("AGENTFLOW_API_KEY", FAKE_KEY)
    output = tmp_path / "plan-report.json"
    with endpoint_with(*replies) as (endpoint, requests):
        status = check_plan.main([endpoint, "--only", case, "--repeat", str(len(replies)), "--json-out", str(output)])
    raw = output.read_text(encoding="utf-8")
    assert FAKE_KEY not in raw
    suite = {row["id"]: row for row in json.loads(check_plan.SUITE.read_text())}
    assert requests == [("/agent/v1/run", True, {"input_value": suite[case]["input"]})] * len(replies)
    return status, json.loads(raw)


def test_candidate_twice_passes(tmp_path, monkeypatch, capsys, plan_rows):
    text = candidate(plan_rows)
    status, report = run_check(tmp_path, monkeypatch, text, text)
    assert status == 0
    assert report["attempt_totals"] == {"pass": 2, "fail": 0, "unknown": 0}
    for attempt in report["attempts"]:
        assert attempt["response_length"] == len(text)
        assert attempt["plan_length"] == len(text[text.index("### **준비표"):text.index(GUIDE)].rstrip("\n"))
        assert [row[1] for row in attempt["recommendations"]] == [row["name"] for row in plan_rows]
    assert "15초 초과 0회" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("change", "check"),
    [
        ("reorder", "recommendations"),
        ("change_url", "recommendations"),
        ("outside_tool", "recommended_tools"),
        ("same_tool", "distinct_tools"),
        ("one_character", "step_1_card_example"),
        ("extra_example_space", "step_1_card_example"),
        ("wrong_in_both", "step_1_local_example"),
        ("invent_date", "step_1_date"),
        ("numeric_date", "step_1_date"),
        ("absent", "plan_presence"),
        ("wrong_title", "plan_title"),
        ("one_row", "plan_rows"),
        ("empty_done", "plan_fields"),
        ("long_plan", "plan_length"),
        ("long_reply", "response_length"),
    ],
)
def test_candidate_failures(tmp_path, monkeypatch, plan_rows, change, check):
    text = candidate(plan_rows)
    original = plan_rows[1]["starter_messages"][0]
    altered = original + "!"
    if change == "reorder":
        text = text.replace(card_text(plan_rows), card_text([plan_rows[1], plan_rows[0], *plan_rows[2:]]))
    elif change == "change_url":
        text = text.replace(plan_rows[1]["url"], "https://playmcp.kakao.com/mcp/999999")
    elif change == "outside_tool":
        text = text.replace("[사람인]** 서울", "[추천 밖 도구]** 서울")
    elif change == "same_tool":
        text = text.replace("[OpenDART MCP Server] 공시", "[사람인] 공시")
    elif change in {"one_character", "extra_example_space"}:
        head, tail = text.split("### **준비표", 1)
        changed = altered if change == "one_character" else original.replace(" ", "  ", 1)
        text = head + "### **준비표" + tail.replace(original, changed)
    elif change == "wrong_in_both":
        text = text.replace(original, altered)
    elif change == "invent_date":
        text = text.replace("공고 링크 하나 확인", "다음 주 금요일까지 공고 링크 하나 확인")
    elif change == "numeric_date":
        text = text.replace("공고 링크 하나 확인", "2026. 12. 4. 최종 공고 확인")
    elif change == "absent":
        text = text.split("### **준비표", 1)[0] + GUIDE
    elif change == "wrong_title":
        text = text.replace("(금요일까지)", "(이번 주)")
    elif change == "one_row":
        text = text.split("- [OpenDART MCP Server] 공시", 1)[0] + GUIDE
    elif change == "empty_done":
        text = text.replace("공고 링크 하나 확인", "")
    elif change == "long_plan":
        text = text.replace("공고 링크 하나 확인", "확인 " * 150)
    elif change == "long_reply":
        text = "추론 안내 " * 300 + "\n" + text
    status, report = run_check(tmp_path, monkeypatch, text)
    assert status == 1
    assert report["attempts"][0]["checks"][check]["status"] == "fail"


def test_latency_excess(tmp_path, monkeypatch, plan_rows):
    ticks = iter([10.0, 25.75])
    monkeypatch.setattr(check_plan, "time", SimpleNamespace(monotonic=lambda: next(ticks)))
    status, report = run_check(tmp_path, monkeypatch, candidate(plan_rows))
    assert status == 1
    assert report["attempts"][0]["checks"]["latency"]["status"] == "fail"
    assert report["over_target"] == 1
    assert report["max_seconds"] == 15.75


def test_unrecognized_link_is_unknown_and_echoed_key_is_redacted(tmp_path, monkeypatch, capsys, plan_rows):
    text = candidate(plan_rows).replace(plan_rows[0]["url"], "주소 자리") + f"\n{FAKE_KEY}"
    text = FAKE_KEY + "\n" + text
    status, report = run_check(tmp_path, monkeypatch, text)
    assert status == 1
    assert report["attempt_totals"] == {"pass": 0, "fail": 0, "unknown": 1}
    assert report["attempts"][0]["checks"]["recommendations"]["status"] == "unknown"
    assert "[가림]" in report["attempts"][0]["excerpt"]
    assert FAKE_KEY not in capsys.readouterr().out


def test_missing_guide_is_unknown_and_keeps_plan_excerpt(tmp_path, monkeypatch, plan_rows):
    text = candidate(plan_rows).removesuffix(GUIDE)
    status, report = run_check(tmp_path, monkeypatch, text)
    attempt = report["attempts"][0]
    assert status == 1
    assert attempt["checks"]["plan_boundary"]["status"] == "unknown"
    assert "준비표 (금요일까지)" in attempt["excerpt"]


def test_interest_rate_does_not_look_like_numeric_date(production_catalog, plan_rows):
    text = candidate(plan_rows).replace("공고 링크 하나 확인", "금리 3.5% 확인")
    case = json.loads(check_plan.SUITE.read_text())[3]
    result = check_plan.Attempt("4", 1, 0)
    check_plan.judge(text, result, case, production_catalog)
    assert result.checks["step_1_date"].status == "pass"


@pytest.mark.parametrize("copied", ["내일 오전 9시 수강신청 잊지 말라고 나챗방에 보내줘", "서울 지역 신입 백엔드 개발자 채용 공고 찾아줘"])
def test_exact_copied_example_does_not_trigger_date_check(plan_rows, production_catalog, copied):
    text = candidate(plan_rows)
    if copied.startswith("내일"):
        saramin = plan_rows[1]["starter_messages"][0]
        text, plan = text.split("### **준비표", 1)
        plan = plan.replace("[사람인]", "[카카오톡 나챗방]").replace(saramin, copied)
        text += "### **준비표" + plan
    text = text.replace("서울 공고 찾아보기", copied)
    case = json.loads(check_plan.SUITE.read_text())[3]
    result = check_plan.Attempt("4", 1, 0)
    check_plan.judge(text, result, case, production_catalog)
    assert result.status == "pass"


def test_case_7_uses_requested_count_and_catalog_auth(tmp_path, monkeypatch, production_catalog):
    rows = recommend_toolbox(production_catalog, profile_code=COUNT_CODE, max_tools=3)["toolbox"]
    text = f"프로필 코드: {COUNT_CODE}\n{card_text(rows)}\n\n{GUIDE}"
    status, report = run_check(tmp_path, monkeypatch, text, case="7")
    assert status == 0
    assert report["attempts"][0]["checks"]["auth"]["status"] == "pass"
    status, report = run_check(tmp_path, monkeypatch, text.replace(GUIDE, "auth: OAUTH\n\n" + GUIDE), case="7")
    assert status == 1
    assert report["attempts"][0]["checks"]["auth"]["status"] == "fail"


@pytest.mark.parametrize(
    ("case", "text", "passes"),
    [
        ("9", "### **Q1. 첫 질문**\n- **2번** 둘째\n질문 3 셋째\n④ 넷째\n6) 로그인?\n예: 1a 2bc 3a 4ab 6b", True),
        ("9", "**1.** 첫 질문\n2. 둘째\n3. 셋째\n4. 넷째\n예: 1a 2bc 3a 4ab 6b", False),
        ("9", "1. 첫 질문\n2. 둘째\n3. 셋째\n4. 넷째\n6) 로그인?\n[사람인](https://playmcp.kakao.com/mcp/119)", False),
        ("10", "**사람인** 도구입니다. 링크 https://playmcp.kakao.com/mcp/119", True),
        ("10", "**사람인** 도구입니다. 링크 https://playmcp.kakao.com/mcp/1190", False),
    ],
)
def test_questions_and_detail(tmp_path, monkeypatch, case, text, passes):
    status, _ = run_check(tmp_path, monkeypatch, text, case=case)
    assert status == int(not passes)


@pytest.mark.parametrize("capture", ["s2_nl_result.txt", "s3_code_result.txt"])
def test_v11_capture_matches_all_rank_name_url_triples(production_catalog, capture):
    source = ROOT / "demo/captures" / capture
    if not source.is_file():
        pytest.skip("로컬 v1.1 캡처가 없음")
    case = json.loads(check_plan.SUITE.read_text())[0]
    result = check_plan.Attempt("1", 1, 0)
    check_plan.judge(source.read_text(encoding="utf-8"), result, case, production_catalog)
    assert result.status == "pass"
    assert result.profile_code == CODE
    assert result.recommendations[1] == (2, "사람인", "https://playmcp.kakao.com/mcp/119")
    assert len(result.recommendations) == 6


def test_fixed_code_cases_match_original_suite():
    old = json.loads((SCRIPT.parent / "scenarios.json").read_text())
    cases = json.loads(check_plan.SUITE.read_text())
    assert [case["id"] for case in cases] == [str(number) for number in range(1, 11)]
    for case, original in zip(cases[:3], old[:3], strict=True):
        assert all(case[key] == original[key] for key in ("input", "expect_names_in_order", "expect_profile_code"))
