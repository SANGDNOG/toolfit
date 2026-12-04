# 툴핏

툴핏은 대학생과 취업준비생의 상황을 묻고, 그 답에 맞는 PlayMCP 서버를 묶어 추천합니다. 고정 스냅숏과 가중치로 추천을 계산합니다. 같은 데이터와 답을 사용하면 추천 순서와 응답 JSON이 같습니다.

## 로컬 실행

프로젝트 폴더에서 `uv`로 서버를 실행하세요. Python은 3.12를 사용합니다.

```sh
uv sync --locked
uv run toolfit
```

MCP 클라이언트에서 `http://localhost:8000/mcp` 또는 `http://localhost:8000/`를 Streamable HTTP 주소로 설정하세요. 서버에 로그인할 필요는 없습니다. 정상 상태에서 `GET /healthz`는 HTTP 200과 `{"status":"ok"}`를 반환합니다.

| 환경 변수 | 기본값 | 용도 |
| --- | --- | --- |
| `DATA_DIR` | `data` | PlayMCP 스냅숏, 메타데이터, 태그, 질문, 인물 JSON을 읽는 폴더 |
| `TOOLFIT_HOST` | `0.0.0.0` | 로컬 시험에서 바인딩 주소를 바꿀 때 사용 |
| `TOOLFIT_PORT` | `8000` | 로컬 시험에서 포트를 바꿀 때 사용 |

서버는 시작 전에 데이터 파일과 스냅숏 SHA256을 검증합니다. 검증에 실패하면 파일명과 항목을 표준 오류에 출력하고 종료합니다. 고정 테스트 데이터로 먼저 실행하려면 `DATA_DIR=tests/fixtures uv run toolfit`을 사용하세요.

## 테스트와 연결 확인

```sh
uv run pytest -q
uv run scripts/server/smoke.py http://localhost:8000
uv run scripts/server/smoke.py http://localhost:8000 --check-determinism
```

`pytest`는 고정 데이터로 추천 계산과 실제 HTTP 연결을 검증합니다. `data/personas.json`이 있으면 인물별 기대 서버와 상위 태그를 확인합니다. `smoke.py`는 실행 중인 서버의 도구 네 개를 호출합니다. `--check-determinism`은 같은 답으로 추천을 다시 받아 응답 바이트와 SHA256을 비교합니다.

## Docker 실행

이미지에는 `data/`가 포함됩니다. 빌드 단계는 `vendor/wheels/`의 휠을 사용하고, 프로젝트는 현재 `src/`에서 설치합니다. Docker Hub의 고정 Python 베이스 이미지가 없다면 Docker가 먼저 가져옵니다. 패키지 설치에는 네트워크를 사용하지 않습니다.

```sh
docker build --platform linux/amd64 --network none -t toolfit .
docker run --rm -p 8000:8000 toolfit
curl http://localhost:8000/healthz
```

`uv.lock`이 바뀌면 `vendor/requirements.txt`를 다시 만들고, 기존 휠을 비운 폴더에 새 휠을 받으세요. `uv-build` 휠은 Docker 빌드 단계에서 프로젝트를 설치할 때 사용합니다.

```sh
uv export --frozen --no-dev --no-hashes --no-emit-project --output-file vendor/requirements.txt
uv run --no-project --with pip --python 3.12 python -m pip download \
    --platform manylinux2014_x86_64 --python-version 3.12 --implementation cp \
    --only-binary=:all: --dest vendor/wheels --requirement vendor/requirements.txt uv-build==0.13.7
```

### Be My Agent Builder 배포

빌더에서 **리소스 → MCP Server → Git 소스 빌드**를 선택하고 저장소 주소를 등록하세요. 루트의 `Dockerfile`을 사용하고 컨테이너 포트에 `8000`을 입력하세요. 서버 기본값으로 배포할 때 환경 변수 입력은 생략할 수 있습니다. [Be My Agent 공급자 가이드](https://docs.be-myagent.ai/provider-guide)

## MCP 도구

예시는 `tests/fixtures`에 들어 있는 데이터를 사용합니다. 서버 ID와 선택지 ID는 문자열입니다. 응답은 MCP의 `structuredContent`와 JSON 텍스트로 제공됩니다. 고칠 수 있는 입력 오류는 `isError: true`와 한국어 안내를 반환합니다.

MCP 요청 본문은 64 KiB까지 보낼 수 있습니다. `profile_code`는 200자, `name`, `tag`, `server_id`는 각각 100자까지 받습니다. `answers`에는 현재 질문 목록의 개수까지만 넣으세요. 질문별 선택 한도는 `get_questions`의 `max_select`에서 확인하세요.

### `get_questions`

인자 없이 호출합니다. 입력은 `{}`입니다. 응답에서 질문 순서, 선택지 ID, 질문별 선택 한도를 확인하세요. 다음은 첫 질문을 담은 응답 일부입니다.

```json
{
  "instructions": "질문 번호 뒤에 고른 선택지 문자를 붙여 한 줄로 답하세요. 예: 1a 2bc 3a. 여러 개를 고른 질문은 2bc처럼 붙여 적고, 답하기 어려운 질문은 건너뛰세요.",
  "questions": [
    {
      "id": "q1",
      "text": "요즘 무엇을 하고 있나요?",
      "type": "single",
      "max_select": 1,
      "choices": [
        {"id": "q1a", "label": "취업 준비"},
        {"id": "q1b", "label": "전공 과제"},
        {"id": "q1z", "label": "딱히 없어요"}
      ]
    }
  ]
}
```

### `recommend_toolbox`

한 줄 답변이나 이전 응답의 코드는 `profile_code`에 넣으세요. `answers`에는 고른 선택지 ID를 질문별로 넣으세요. 두 입력 중 하나만 사용합니다. `max_tools`는 3~10이고 기본값은 6입니다. 필요한 태그 점수가 없으면 추천 목록이 비어 있습니다.

한 줄 답변은 `1a 2bc 3a`처럼 적습니다. 공백, 쉼표, 마침표, 세미콜론 중 하나로 답을 나눌 수 있습니다. `q`는 생략할 수 있고 대소문자를 구분하지 않습니다. 답하기 어려운 질문은 생략하세요. 응답의 `profile_code`는 항상 질문 순서대로 정리한 정규형입니다.

필요도 상위 태그 최대 세 개에 대해 각 태그를 주 태그로 가진 서버를 먼저 고릅니다. 남은 자리는 충족되지 않은 필요도에 가장 많이 기여하는 서버로 채웁니다. 로그인을 허용하는 답을 고르면 인증에 따른 점수 감점이 사라집니다. 로그인 없이 쓰겠다고 답하면 로그인이 필요한 서버를 추천에서 뺍니다.

추천 이유는 서버와 맞는 태그의 가중치를 더해 기여도가 높은 답을 최대 두 개 인용합니다. 기여도가 같으면 질문 순서와 선택지 순서로 정합니다. 사용 문구는 카탈로그에 `try_saying`이 있으면 그 두 문장을 쓰고, 없으면 스냅숏의 `starterMessages` 중 앞에서 최대 두 개를 씁니다.

```json
{"answers": {"q1": ["q1a"]}, "max_tools": 3}
```

다음은 3순위 서버를 담은 응답 일부입니다. `{"profile_code":"q1a.q2-.q3-.q4-.q5-","max_tools":3}`을 보내면 같은 결과를 받습니다.

```json
{
  "profile_code": "q1a.q2-.q3-.q4-.q5-",
  "top_tags": [
    {"id": "job_search", "label": "채용 공고", "score": 3},
    {"id": "study", "label": "과제 공부", "score": 2}
  ],
  "toolbox": [
    {
      "rank": 3,
      "id": "21",
      "name": "공부와 채용",
      "url": "https://playmcp.kakao.com/mcp/21",
      "matched_tags": ["job_search", "study"],
      "reason": "‘취업 준비’ 답변에 맞습니다. 과제 자료와 채용 공고를 한곳에서 찾을 수 있어요.",
      "auth": "NONE",
      "monthly_tool_call_count": 9,
      "starter_messages": ["이번 달 신입 개발자 채용 공고를 찾아줘.", "데이터 분석 과제에 참고할 자료를 찾아줘."]
    }
  ],
  "guide": "추천 목록의 링크에서 각 PlayMCP 서버를 열고 내 도구함에 추가하세요.",
  "snapshot_fetched_at": "2026-12-04T09:31:04+09:00"
}
```

### `explain_tool`

서버 `id`를 알면 `server_id`에 넣으세요. 이름만 알면 `name`에 이름의 일부를 넣으세요. 두 입력 중 하나만 사용합니다. 이름을 검색할 때 공백과 대소문자는 무시합니다.

일치한 서버가 여러 개면 `candidates`에 이름과 ID가 최대 10개 나옵니다. 월간 호출 수가 큰 순으로 정렬하며 동점이면 ID 숫자가 작은 서버부터 표시합니다. 원하는 서버의 `id`로 다시 호출하세요. 하나만 일치하면 아래와 같은 상세 응답을 받습니다. 서버 설명은 최대 300자이고, 각 도구 설명은 첫 문장에서 최대 140자까지 표시합니다. 스냅숏에서 가져온 글은 HTML 주석과 보이지 않는 문자를 제거하고 길이를 제한합니다.

```json
{"server_id": "2"}
```

고정 데이터에서 `{"name":"채용공고찾기"}`를 보내도 같은 서버 상세 응답을 받습니다.

```json
{
  "id": "2",
  "name": "채용 공고 찾기",
  "description": "채용 공고 찾기에 관한 정보를 보여 줍니다.",
  "tools": [{"name": "lookup", "description": "자료를 찾습니다."}],
  "starter_messages": ["채용 공고 찾기 정보를 알려줘", "채용 공고 찾기의 최신 정보를 찾아줘"],
  "auth": "NONE",
  "url": "https://playmcp.kakao.com/mcp/2",
  "monthly_tool_call_count": 9,
  "total_tool_call_count": 30,
  "tags": ["job_search"],
  "note": "조건에 맞는 채용 공고를 찾을 수 있어요."
}
```

### `find_tools`

태그 ID 하나를 `tag`에 입력하세요. `limit`은 1~10이고 기본값은 5입니다. 모르는 태그를 입력하면 오류 안내에 선택 가능한 태그 ID와 이름이 나옵니다.

```json
{"tag": "job_search", "limit": 1}
```

```json
{
  "tag": {"id": "job_search", "label": "채용 공고"},
  "tools": [
    {
      "rank": 1,
      "id": "2",
      "name": "채용 공고 찾기",
      "url": "https://playmcp.kakao.com/mcp/2",
      "matched_tags": ["job_search"],
      "reason": "조건에 맞는 채용 공고를 찾을 수 있어요.",
      "auth": "NONE",
      "monthly_tool_call_count": 9,
      "starter_messages": ["채용 공고 찾기 정보를 알려줘", "채용 공고 찾기의 최신 정보를 찾아줘"]
    }
  ]
}
```
