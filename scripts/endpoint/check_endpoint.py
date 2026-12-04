"""배포한 툴핏 에이전트의 운영 엔드포인트를 시험 시나리오로 점검한다.

사용법:
    export AGENTFLOW_API_KEY='<빌더에서 만든 API 키>'
    python3 scripts/endpoint/check_endpoint.py https://<slug>-<hash>.<domain>/agent/v1/run [--repeat 2]

키는 환경 변수로만 받고 출력하지 않는다. 각 시나리오의 응답 본문
(outputs[0].outputs[0].results.message.text)에 기대한 서버 이름이 기대한 순서로
나오는지 확인한다. --repeat로 같은 입력을 여러 번 보내 이름 순서가 같은지도 본다.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SCENARIOS = Path(__file__).with_name("scenarios.json")


def call(url: str, key: str, text: str, timeout: float) -> str:
    body = json.dumps({"input_value": text, "input_type": "chat", "output_type": "chat"}).encode()
    request = urllib.request.Request(
        url, data=body, method="POST",
        headers={"x-api-key": key, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.load(response)
    return payload["outputs"][0]["outputs"][0]["results"]["message"]["text"]


def found_order(text: str, names: list[str]) -> list[str]:
    positions = [(text.find(name), name) for name in names if name in text]
    return [name for _, name in sorted(positions)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--only", help="쉼표로 구분한 시나리오 id")
    args = parser.parse_args()
    key = os.environ.get("AGENTFLOW_API_KEY")
    if not key:
        print("AGENTFLOW_API_KEY 환경 변수가 없습니다.", file=sys.stderr)
        return 2
    scenarios = json.loads(SCENARIOS.read_text(encoding="utf-8"))
    if args.only:
        wanted = set(args.only.split(","))
        scenarios = [s for s in scenarios if s["id"] in wanted]
    failures = 0
    for scenario in scenarios:
        expected = scenario["expect_names_in_order"]
        orders = []
        for attempt in range(1, args.repeat + 1):
            started = time.monotonic()
            try:
                text = call(args.url, key, scenario["input"], args.timeout)
            except (urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError) as error:
                print(f"[{scenario['id']}#{attempt}] 호출 실패: {error}")
                failures += 1
                continue
            elapsed = time.monotonic() - started
            order = found_order(text, expected)
            orders.append(order)
            ok = order == expected
            code_ok = scenario.get("expect_profile_code", "") in text
            print(f"[{scenario['id']}#{attempt}] {elapsed:.1f}s 이름 {len(order)}/{len(expected)} 순서 {'일치' if ok else '불일치'}"
                  + (f" 코드 {'있음' if code_ok else '없음'}" if "expect_profile_code" in scenario else ""))
            if not ok:
                print(f"    기대: {expected}\n    실제: {order}")
                failures += 1
        if len(orders) > 1 and any(o != orders[0] for o in orders):
            print(f"[{scenario['id']}] 반복 실행 결과가 다릅니다.")
            failures += 1
    print("결과:", "통과" if failures == 0 else f"실패 {failures}건")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
