"""준비표 후보판을 엔드포인트 응답과 로컬 툴핏 카탈로그로 점검한다."""

import argparse
import json
import os
import re
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from toolfit.data import DataError, load_catalog
from toolfit.models import Catalog, InputError, Server
from toolfit.service import recommend_toolbox

SUITE = Path(__file__).with_name("plan_suite.json")
DATA = SUITE.parents[2] / "data"
RESPONSE_LIMIT = 2500
PLAN_LIMIT = 450
SECONDS_TARGET = 15
LABELS = {"pass": "통과", "fail": "실패", "unknown": "확인 불가"}

_HEADING = r"[ \t]*(?:#{1,6}[ \t]+)?[ \t]*(?:\*{1,3}|_{1,3})?"
_RANK = re.compile(
    rf"^{_HEADING}(?:[-+*][ \t]+)?(?:\*{{1,3}}|_{{1,3}})?"
    rf"(?P<rank>[0-9]+)(?:[.)](?![0-9])|위[:：]?)[ \t]*(?:\*\*[ \t]+)?(?P<name>[^\r\n]*)", re.M
)
_URL = re.compile(r"""https?://[^\s<>()\[\]\x60*"”]+""")
_PLAYMCP = re.compile(r"https://playmcp\.kakao\.com/mcp/([0-9]+)")
_PLAN = re.compile(rf"^{_HEADING}준비표(?![A-Za-z0-9가-힣])[^\r\n]*", re.M)
_GUIDE = re.compile(
    rf"^{_HEADING}(?:[-*][ \t]+)?(?:\*{{1,3}})?"
    r"(?:도구함[ \t]*(?:담기|추가)|[^|\r\n]*도구함(?:에|으로)[ \t]*(?:담|추가))[^\r\n]*",
    re.M,
)
_CODE = re.compile(r"(?<![\w.-])q[0-9]+(?:[a-z]+|-)(?:\.q[0-9]+(?:[a-z]+|-))+(?![\w-]|\.[\w-])")
_CODE_LABEL = re.compile(r"profile[ _]code|(?:정규[ \t]*)?프로필[ \t]*코드|정규[ \t]*코드", re.I)
_QUESTIONS = re.compile(
    rf"^{_HEADING}(?:[-+*][ \t]+)?(?:\*{{1,3}})?"
    r"(?:(?:질문[ \t]*|Q[ \t]*)([0-9]+)(?![0-9A-Za-z])|([0-9]+)[ \t]*(?:번|[.):：])(?![0-9]))"
    rf"|^{_HEADING}([①②③④⑤⑥⑦⑧⑨⑩])", re.M | re.I,
)
_STEP = re.compile(r"^[ \t]*(?:[-*+•]|[0-9]+[.)])[ \t]+", re.M)
_LABEL = r"(?:\*{1,3}|_{1,3})?"
_EXAMPLE_LABEL = r"이렇게[ \t]+말해[ \t]*보세요"
_EXAMPLE = re.compile(rf"^{_HEADING}(?:[-*][ \t]+)?{_LABEL}{_EXAMPLE_LABEL}{_LABEL}[ \t]*[:：]?{_LABEL}", re.M)
_DONE_FIELD = re.compile(rf"^\s*{_LABEL}완료(?:[ \t]*조건)?{_LABEL}[ \t]*[:：]{_LABEL}\s*")
_EXAMPLE_FIELD = re.compile(rf"^\s*{_LABEL}{_EXAMPLE_LABEL}{_LABEL}[ \t]*[:：]{_LABEL}\s*")
_REPEATED_FIELD = re.compile(rf"\|[ \t]*{_LABEL}(?:완료(?:[ \t]*조건)?|{_EXAMPLE_LABEL}){_LABEL}[ \t]*[:：]")
_MARKUP = re.compile(r"^(\*{1,3}|_{1,3}|\x60{1,3})(?=\S)(.*?)(?<=\S)\1$", re.S)
_DATE = re.compile(
    r"오늘|내일|모레|글피|어제|그제|명일|금일|익일|전일|당일|차주|금주|익주|내주|전주(?=\s*까지)"
    r"|(?:이번|다음|지난|오는|그다음)[ \t]*(?:주|달|해|월초|월말)"
    r"|[월화수목금토일][ \t]*요일|(?<![가-힣])[월화수목금토일]요(?![가-힣])"
    r"|(?<![0-9])[0-9]{4}[ \t]*년|(?<![0-9])[0-9]{1,2}[ \t]*(?:월|일)(?![0-9A-Za-z가-힣]|[ \t]*(?:개|치))"
    r"|(?<![0-9.])[0-9]{1,4}[./-][ \t]*[0-9]{1,2}(?:[./-][ \t]*[0-9]{1,2})?"
    r"(?![0-9]|[ \t]*(?:%|퍼센트))"
    r"|(?<![0-9])[0-9]+[ \t]*(?:일|주|개월)[ \t]*(?:뒤|후|전|내|안|이내|까지)"
    r"|(?<![0-9])[0-9]{1,2}월[ \t]*[0-9]{1,2}일|(?<![0-9])[0-9]{1,2}[월일](?=까지|에|부터|로)",
)
_AUTH = re.compile(
    r"(?:\bauth|인증(?:[ \t]*방식)?)[\x60*]*[ \t]*[:=：][ \t]*[\x60*]*(NONE|OAUTH2?|API[_ -]?KEY)\b",
    re.I,
)
_QUOTES = {'"': '"', "'": "'", "“": "”", "‘": "’", "「": "」", "『": "』"}


@dataclass(frozen=True)
class Card:
    rank: int
    name: str
    url: str
    example: str | None

    @property
    def identity(self) -> tuple[int, str, str]:
        return self.rank, self.name, self.url


@dataclass(frozen=True)
class Step:
    name: str
    task: str
    done: str
    example: str


@dataclass(frozen=True)
class Check:
    status: str
    detail: str = ""


@dataclass
class Attempt:
    scenario: str
    attempt: int
    elapsed_seconds: float
    response_length: int | None = None
    plan_length: int | None = None
    profile_code: str | None = None
    recommendations: list[tuple[int, str, str]] = field(default_factory=list)
    checks: dict[str, Check] = field(default_factory=dict)
    excerpt: str = ""

    @property
    def status(self) -> str:
        statuses = {check.status for check in self.checks.values()}
        if "fail" in statuses:
            return "fail"
        return "unknown" if "unknown" in statuses else "pass"

    def check(self, item: str, condition: bool | None, detail: str = "") -> None:
        self.checks[item] = Check("unknown" if condition is None else "pass" if condition else "fail", detail)


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ResponseShapeError(ValueError):
    def __init__(self, body: str):
        super().__init__("message.text")
        self.body = body


def call(endpoint: str, key: str, prompt: str, timeout: float) -> str:
    request = Request(
        endpoint, method="POST", data=json.dumps({"input_value": prompt}, ensure_ascii=False).encode(),
        headers={"x-api-key": key, "Content-Type": "application/json"},
    )
    with build_opener(NoRedirects()).open(request, timeout=timeout) as response:
        raw = response.read().decode("utf-8", errors="replace")
    try:
        body = json.loads(raw)
        text = body["outputs"][0]["outputs"][0]["results"]["message"]["text"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise ResponseShapeError(raw) from None
    if not isinstance(text, str):
        raise ResponseShapeError(raw)
    return text


def unstyle(value: str) -> str:
    value = value.strip()
    while match := _MARKUP.fullmatch(value):
        value = match[2]
    return value


def unquote(value: str) -> str:
    value = unstyle(value)
    if len(value) >= 2 and _QUOTES.get(value[0]) == value[-1]:
        return value[1:-1]
    return value


def extract_profile_code(text: str) -> str | None:
    matches = list(_CODE.finditer(text))
    labelled = {
        match[0] for match in matches
        if _CODE_LABEL.search(text[text.rfind("\n", 0, match.start()) + 1:match.start()])
    }
    unique = labelled or {match[0] for match in matches}
    return next(iter(unique)) if len(unique) == 1 else None


def card_name(header: str, rank_emphasis: str) -> str:
    lines = header.strip().splitlines()
    if not lines:
        return ""
    name = lines[0].strip()
    name = re.sub(r"[ \t]*(?:[—–|:：]|링크[ \t]*[:：])[ \t]*(?:\[.*?\]\()?[ \t]*<?$", "", name)
    name = name.removesuffix("(").rstrip().removesuffix("<").rstrip()
    name = re.sub(r"^(?:\*{1,3}|_{1,3})(?=\[)", "", name)
    if rank_emphasis:
        name = name.removesuffix(rank_emphasis)
    name = unstyle(name)
    if name.startswith("[") and name.endswith("]"):
        name = unstyle(name[1:-1])
    return name


def parse_cards(text: str) -> tuple[list[Card], bool]:
    """Return parsed cards in display order and whether every rank header was readable."""
    headers = list(_RANK.finditer(text))
    cards = []
    for index, header in enumerate(headers):
        end = headers[index + 1].start() if index + 1 < len(headers) else len(text)
        block = text[header.start("name"):end]
        example = _EXAMPLE.search(block)
        # Look for the card URL above reason/example text, where a second link may appear.
        link_region = re.split(r"\r?\n[ \t]*(?:[-*][ \t]+)?\**(?:추천[ \t]*이유|이유)[ \t]*[:：*]", block, maxsplit=1)[0]
        if example:
            link_region = link_region[:example.start()]
        link = _URL.search(link_region)
        before_rank = text[header.start():header.start("rank")]
        after_rank = text[header.end("rank"):header.start("name")]
        emphasis = re.search(r"(\*{1,3}|_{1,3})$", before_rank)
        rank_emphasis = emphasis[1] if emphasis and emphasis[1] not in after_rank else ""
        if not link or not (name := card_name(link_region[:link.start()], rank_emphasis)):
            continue
        example_text = None
        if example:
            example_line = block[example.end():].lstrip().split("\n", 1)[0]
            example_text = unquote(re.sub(r"^>[ \t]*", "", example_line))
        cards.append(Card(int(header["rank"]), name, link[0].rstrip(".,"), example_text or None))
    return cards, bool(headers) and len(cards) == len(headers)


def parse_step(line: str) -> Step | None:
    fields = line.split("|", 2)
    if len(fields) != 3:
        return None
    first, done, example = fields
    named = re.fullmatch(rf"\s*{_LABEL}\[(.*?)\]{_LABEL}[ \t\r\n]*(.*)", first.strip(), re.S)
    done_label = _DONE_FIELD.match(done)
    example_label = _EXAMPLE_FIELD.match(example)
    if not named or not done_label or not example_label:
        return None
    step = Step(unstyle(named[1]), unstyle(named[2]), unstyle(done[done_label.end():]),
                unquote(example[example_label.end():]))
    if _REPEATED_FIELD.search(example[example_label.end():]):
        return None
    return step


def question_numbers(text: str) -> set[int]:
    return {
        int(match[1] or match[2]) if match[1] or match[2] else "①②③④⑤⑥⑦⑧⑨⑩".index(match[3]) + 1
        for match in _QUESTIONS.finditer(text)
    }


def server_for_card(catalog: Catalog, card: Card) -> Server | None:
    link = _PLAYMCP.fullmatch(card.url)
    return catalog.servers.get(link[1]) if link else None


def check_recommendations(
    result: Attempt, case: dict, catalog: Catalog, prefix: str,
) -> tuple[list[Card], bool]:
    code = result.profile_code = extract_profile_code(prefix)
    expected_code = case.get("expect_profile_code")
    result.check("profile_code", None if code is None else expected_code in (None, code), code or "정규 코드 식별 불가")
    cards, complete = parse_cards(prefix)
    result.recommendations = [card.identity for card in cards]
    expected = None
    if profile := expected_code or code:
        try:
            expected = recommend_toolbox(catalog, profile_code=profile, max_tools=case.get("max_tools", 6))
        except InputError:
            result.check("profile_code", False, "로컬 카탈로그가 거부한 코드")
        else:
            if not expected_code and expected["profile_code"] != profile:
                result.check("profile_code", False, "로컬 정규 코드와 다름")

    expected_cards = expected["toolbox"] if expected else None
    identities = [(item["rank"], item["name"], item["url"]) for item in expected_cards or []]
    matched = complete and expected_cards is not None and identities == result.recommendations
    result.check(
        "recommendations",
        matched if complete and expected_cards is not None else None,
        "추천 행 또는 로컬 결과를 확정할 수 없음" if not complete or expected_cards is None
        else "" if matched else f"기대 {identities}, 실제 {result.recommendations}",
    )
    if "expect_names_in_order" in case:
        result.check("fixed_names", [card.name for card in cards] == case["expect_names_in_order"] if complete else None)
    if "expect_count" in case:
        result.check("count", len(cards) == case["expect_count"] if complete else None, f"추출 {len(cards)}개")
    if "expect_auth" in case:
        servers = [server_for_card(catalog, card) for card in cards]
        visible = {match.upper() for match in _AUTH.findall(prefix)}
        other_auth = visible - {case["expect_auth"]}
        local_auth = [server.auth for server in servers if server is not None]
        auth_ok = None
        if other_auth or any(auth != case["expect_auth"] for auth in local_auth):
            auth_ok = False
        elif complete and len(local_auth) == len(cards):
            auth_ok = True
        result.check(
            "auth", auth_ok, "응답에 다른 인증 방식 표시" if other_auth else "추천 링크별 로컬 인증 방식",
        )
    return cards, complete


def check_plan(
    result: Attempt, case: dict, text: str, heading: re.Match | None,
    cards: list[Card], complete: bool, catalog: Catalog,
) -> None:
    result.check("plan_presence", bool(heading) == case["expect_plan"])
    if not heading:
        return

    title = unstyle(re.sub(r"^[ \t]*#{1,6}[ \t]+", "", heading[0]))
    title = re.sub(r"^(\*{1,3}|_{1,3})준비표\1", "준비표", title)
    if "expect_title" in case:
        result.check("plan_title", title == case["expect_title"], title)

    guide = _GUIDE.search(text, heading.end())
    if not guide:
        result.check("plan_boundary", None, "도구함 담기 안내를 찾지 못함")
        return

    result.plan_length = len(text[heading.start():guide.start()].rstrip("\r\n"))
    result.check("plan_length", result.plan_length <= PLAN_LIMIT)
    body = text[heading.end():guide.start()].strip("\r\n")
    bullets = list(_STEP.finditer(body))
    if not bullets and body.strip():
        result.check("plan_rows", None, "목록 기호로 시작하는 준비표 줄을 찾지 못함")
        return
    before_rows = body[:bullets[0].start()].strip() if bullets else ""
    result.check("plan_rows", len(bullets) == 2 and not before_rows,
                 f"{len(bullets)}줄" + (" 외에 앞부분 문장 있음" if before_rows else ""))
    if len(bullets) != 2:
        return

    first = parse_step(body[bullets[0].end():bullets[1].start()])
    second = parse_step(body[bullets[1].end():])
    if first is None or second is None:
        result.check("plan_fields", None, "도구 이름, 할 일, 완료, 예문 중 읽을 수 없는 항목이 있음")
        return
    rows = (first, second)
    populated = all(value for row in rows for value in (row.name, row.task, row.done, row.example))
    result.check("plan_fields", populated, "" if populated else "도구 이름, 할 일, 완료, 예문 중 빈 항목이 있음")
    if not populated:
        return
    names = {card.name for card in cards}
    result.check("distinct_tools", first.name != second.name)
    result.check("recommended_tools", {first.name, second.name} <= names if complete else None)

    by_name = {card.name: card for card in cards}
    for index, step in enumerate(rows, 1):
        card = by_name.get(step.name)
        card_ok = step.example == card.example if card and card.example is not None else None
        server = server_for_card(catalog, card) if card else None
        local_ok = step.example in server.suggested_messages if server else None
        result.check(f"step_{index}_card_example", card_ok)
        result.check(f"step_{index}_local_example", local_ok)
        masked = f"{step.task}\n{step.done}"
        mask = names | {step.name}
        if card_ok and local_ok:
            mask.add(step.example)
        for phrase in sorted(mask, key=lambda value: (-len(value), value)):
            masked = masked.replace(phrase, " ")
        invented = _DATE.search(masked)
        result.check(f"step_{index}_date", not invented, f"새 기한 표현 {invented[0]!r}" if invented else "")


def judge(text: str, result: Attempt, case: dict, catalog: Catalog, *, key: str = "") -> None:
    result.response_length = len(text)
    result.check("response_length", result.response_length <= RESPONSE_LIMIT)
    heading = _PLAN.search(text)
    guides = list(_GUIDE.finditer(text)) if not heading else []
    boundary = heading or (guides[-1] if guides else None)
    prefix = text[:boundary.start()] if boundary else text
    cards, complete = [], False
    if case["kind"] == "recommend":
        cards, complete = check_recommendations(result, case, catalog, prefix)
    elif case["kind"] == "questions":
        found = question_numbers(prefix)
        # Some styles number questions as Q1 on its own line, others use Markdown titles.
        result.check("questions", found == set(case["expect_questions"]) if found else None,
                     f"읽은 질문 번호 {sorted(found)}")
        result.check("no_recommendations", not _PLAYMCP.search(prefix))
    elif case["kind"] == "detail":
        server_link = re.search(rf"\bmcp/{re.escape(case['expect_server_id'])}(?![\w/-])", text)
        result.check("detail", case["expect_name"] in text and bool(server_link))
    check_plan(result, case, text, heading, cards, complete, catalog)
    if result.status != "pass":
        # Keep both the response opening and the plan when the recommendation takes most of the reply.
        result.excerpt = (text.replace(key, "[가림]") if key else text)[:500]
        if heading and heading.start() >= 500:
            plan_excerpt = text[heading.start():]
            result.excerpt += "\n[…]\n" + (plan_excerpt.replace(key, "[가림]") if key else plan_excerpt)[:450]


def execute(endpoint: str, key: str, timeout: float, case: dict, attempt: int, catalog: Catalog) -> Attempt:
    start = time.monotonic()
    text = None
    error = ""
    excerpt = ""
    try:
        text = call(endpoint, key, case["input"], timeout)
    except HTTPError as exc:
        error = f"HTTP {exc.code}"
    except ResponseShapeError as exc:
        error = "message.text 형식 오류"
        excerpt = exc.body.replace(key, "[가림]")[:500]
    except (URLError, OSError, ValueError) as exc:
        error = type(exc).__name__
    elapsed = time.monotonic() - start
    result = Attempt(case["id"], attempt, elapsed)
    result.check("latency", False if elapsed > SECONDS_TARGET else True if text is not None else None)
    if text is None:
        result.check("response", None, f"응답 본문을 읽을 수 없음 ({error})")
        result.excerpt = excerpt
    else:
        judge(text, result, case, catalog, key=key)
    return result


def report_row(result: Attempt, key: str) -> None:
    issues = " / ".join(
        f"{name} {LABELS[check.status]}" + (f" ({check.detail})" if check.detail else "")
        for name, check in result.checks.items() if check.status != "pass"
    )
    # The endpoint could echo request metadata. Redact even in diagnostic fields.
    row = (f"{result.scenario:>2}  {result.attempt:>2}  {result.elapsed_seconds:>6.2f}초  "
           f"{str(result.response_length if result.response_length is not None else '-'):>5}  "
           f"{str(result.plan_length if result.plan_length is not None else '-'):>5}  "
           f"{LABELS[result.status]}  {result.profile_code or '-'}  {issues}")
    print(row.replace(key, "[가림]"), flush=True)
    if result.excerpt:
        # JSON escaping keeps untrusted line breaks and control characters off the terminal.
        print("    원문 일부 " + json.dumps(result.excerpt.replace(key, "[가림]"), ensure_ascii=False))


def redact(value, key: str):
    if isinstance(value, str):
        return value.replace(key, "[가림]")
    if isinstance(value, (list, tuple)):
        return [redact(item, key) for item in value]
    if isinstance(value, dict):
        return {field_name: redact(item, key) for field_name, item in value.items()}
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, epilog="호출 기록, 활동의 분야 순서와 기능 범위는 따로 대조하세요.",
    )
    parser.add_argument("endpoint", help="후보판의 /agent/v1/run 주소")
    parser.add_argument("--repeat", type=int, default=2, help="입력별 호출 횟수 (기본 2)")
    parser.add_argument("--only", nargs="+", metavar="번호", help="공백 또는 쉼표로 구분한 시나리오 번호")
    parser.add_argument("--json-out", type=Path, help="판정 결과 JSON을 저장할 경로")
    parser.add_argument("--timeout", type=float, default=120, help="HTTP 대기 상한 초 (15초 합격 기준과 별개)")
    args = parser.parse_args(argv)
    if args.repeat < 1 or not 0 < args.timeout < float("inf"):
        parser.error("--repeat는 양의 정수, --timeout은 유한한 양수여야 합니다.")
    cases = json.loads(SUITE.read_text(encoding="utf-8"))
    if args.only:
        requested = {item.strip() for group in args.only for item in group.split(",") if item.strip()}
        cases = [case for case in cases if case["id"] in requested]
        if not cases or requested != {case["id"] for case in cases}:
            parser.error("--only는 1~10 사이의 시나리오 번호를 입력하세요.")
    key = os.environ.get("AGENTFLOW_API_KEY")
    if not key:
        print("AGENTFLOW_API_KEY 환경 변수가 없습니다.", file=sys.stderr)
        return 1
    try:
        catalog = load_catalog(DATA)
    except (DataError, OSError) as exc:
        print(f"로컬 데이터 확인 불가 ({type(exc).__name__})", file=sys.stderr)
        return 1

    results = []
    code_variations = {}
    print("번호  회차  응답시간   전체자  준비표자  판정  정규 코드  상세", flush=True)
    for case in cases:
        codes = set()
        for number in range(1, args.repeat + 1):
            result = execute(args.endpoint, key, args.timeout, case, number, catalog)
            results.append(result)
            report_row(result, key)
            if result.profile_code is not None:
                codes.add(result.profile_code)
        if len(codes) > 1 and "expect_profile_code" not in case:
            code_variations[case["id"]] = sorted(codes)
            print(f"    {case['id']}번 회차별 추론 코드 차이 {', '.join(sorted(codes))}".replace(key, "[가림]"))
        if topics := case.get("expected_topics_for_review"):
            print(f"    {case['id']}번 수동 대조 분야 {' → '.join(topics)}")

    totals = Counter(result.status for result in results)
    checks = Counter(check.status for result in results for check in result.checks.values())
    elapsed = [result.elapsed_seconds for result in results]
    over_target = sum(seconds > SECONDS_TARGET for seconds in elapsed)
    print("회차 " + ", ".join(f"{label} {totals[status]}건" for status, label in LABELS.items()))
    print("항목 " + ", ".join(f"{label} {checks[status]}건" for status, label in LABELS.items()))
    print(f"15초 초과 {over_target}회, 최대 {max(elapsed):.3f}초")
    if args.json_out:
        payload = {
            "attempt_totals": {status: totals[status] for status in LABELS},
            "check_totals": {status: checks[status] for status in LABELS},
            "over_target": over_target, "max_seconds": max(elapsed),
            "code_variations": code_variations,
            "expected_topics_for_review": {
                case["id"]: case["expected_topics_for_review"] for case in cases if "expected_topics_for_review" in case
            },
            "attempts": [{**asdict(result), "status": result.status} for result in results],
        }
        try:
            args.json_out.write_text(json.dumps(redact(payload, key), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except OSError:
            print("판정 결과 JSON을 쓸 수 없습니다.", file=sys.stderr)
            return 1
    return int(totals["pass"] != len(results))


if __name__ == "__main__":
    sys.exit(main())
