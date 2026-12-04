# 툴핏 MCP 서버 독립 검토 보고서

- **검토 대상**: `src/toolfit/` (`__main__.py`, `data.py`, `models.py`, `profile.py`, `ranking.py`, `server.py`, `service.py`), `Dockerfile`, `.dockerignore`, `pyproject.toml`
- **검토 제외**: `explain_tool`의 `name` 검색 기능 (작업 중으로 제외)
- **검토 기준**: `docs/contract.md`
- **검증 환경**: macOS `aarch64-apple-darwin`, `uv 0.13.7`, Python `3.12` (`uv run --locked pytest -q` → **141 passed in 1.88s**)
- **구분 기준**:
  - **확인됨**: `uv run --locked pytest -q` 또는 `uv run --locked python`으로 직접 실행해 재현·관찰한 사실
  - **의심**: Docker 미설치(`linux/amd64` 빌드 미실행) 또는 극단적 운영 조건으로 인해 코드 읽기로만 추정한 잠재 위험

---

## 요약

- **확인됨**: **2건** (계약/일관성 1건, 원격 운영 입력 크기 제한 부재 1건)
- **의심**: **4건** (빌드 네트워크 의존 1건, 비루트 권한 `umask` 의존 1건, `linux/amd64` 부동소수점·CORS `OPTIONS 405` 2건)
- **전반 평가**: 핵심 추천 수식(`ranking.py`), `profile_code` 파싱(`profile.py`), 바이트 단위 결정성, 잘못된 타입/JSON/Origin 처리, 외부 네트워크·비밀값 부재는 매우 견고함. 다만 `find_tools`의 예시 문구 불일치와 `Dockerfile` 비루트 권한 명시, 초대형 입력 상한은 배포 전 확인·보완이 바람직함.

### 가장 심각한 3가지
1. **[확인됨] `find_tools`가 `try_saying` 대신 원본 `starter_messages`만 반환함** (`src/toolfit/service.py:168`, 237개 서버 영향)
2. **[의심] `Dockerfile`의 비루트(`USER 65532:65532`) 파일 권한이 호스트 `umask`에 의존하며 빌드 시 외부 네트워크(GHCR/PyPI)가 필수임** (`Dockerfile:2, 7, 9, 13-14, 21`)
3. **[확인됨] `profile_code`·`answers` 입력 길이/개수 상한이 없어 초대형 요청 시 메모리·이벤트루프를 점유할 수 있음** (`src/toolfit/profile.py:38`, `src/toolfit/models.py:88-93`, `src/toolfit/server.py:145`)

---

## 1. 계약 위반 검토 (`docs/contract.md` 기준)

### [확인됨] C-1. `find_tools`가 `try_saying` 대신 `starter_messages[:2]`를 직접 사용함
- **위치**: `src/toolfit/service.py:168` (비교: `src/toolfit/service.py:105`, `src/toolfit/service.py:149`, `src/toolfit/models.py:55-56`)
- **재현 명령**:
  ```sh
  uv run --locked python -c '
  from toolfit.data import load_catalog
  from toolfit.service import find_tools, recommend_toolbox
  cat = load_catalog("data")
  r_find = find_tools(cat, tag="housing_living", limit=5)
  r_rec = recommend_toolbox(cat, profile_code="1b 2bc 3a 4ab 6b")
  print("find_tools:", [t["starter_messages"] for t in r_find["tools"] if t["id"] == "63064751705477882"])
  print("recommend:", [t["starter_messages"] for t in r_rec["toolbox"] if t["id"] == "63064751705477882"])
  '
  ```
- **실제 결과**:
  - `find_tools`: `[['28살 서울 사는데 받을 수 있는 지원금 있어?', '내일배움카드로 들 수 있는 코딩 과정 알려줘']]`
  - `recommend_toolbox`: `[['26살 취준생인데 내일배움카드 데이터 분석 과정 찾아줘', '서울 청년 임대주택 공고랑 지원금 같이 검색해줘']]`
  - `catalog_tags.json`에 `try_saying`이 작성된 **237개** 서버 전부에서 `try_saying != starter_messages[:2]`임.
- **기대 결과**: `recommend_toolbox`·`explain_tool`과 동일하게 `match.server.suggested_messages`를 사용하여 `try_saying`이 있으면 우선 반환해야 함.

### 정상 확인된 계약 항목 (실행 확인)
- **3장 추천 계산** (`src/toolfit/ranking.py:13-64`, `src/toolfit/service.py:87-100`): `5a` 핵심 채우기(`min(3, limit)`, `tags[0] == tag`, `rem /= 2`), `5b` 나머지 채우기(`round(..., 4)`), 동률 처리(`-monthly, int(id), id`), `allow_login=False` 필터링, `login_ok` 인증 계수 `1.0`/미허용 `0.7`, 휴면 계수 `0.5` 모두 `docs/contract.md` 3장과 일치하며 `pytest` 141개 통과.
- **7번 추천 이유** (`src/toolfit/service.py:62-69`): 질문·선택지 순서(`chosen`)를 유지한 채 기여도 내림차순 안정 정렬로 최대 2개 인용 후 `server.note` 부착. 추천된 서버는 수학적으로 `need[t] > 0`인 태그를 최소 1개 가지므로 `supporting_answers`가 비는 경우는 발생하지 않음.
- **`profile_code` 정규형·완화 입력** (`src/toolfit/profile.py:7-56`, `src/toolfit/models.py:76-109`): 공백·쉼표·마침표·세미콜론 구분, `q`/`Q` 생략, 대소문자 무시, 선택지 정의 순서 정규화, 중복 질문 ID 오류, `answers`와 동시 입력 오류 모두 계약대로 동작.
- **`find_tools` 계산 및 오류 문구** (`src/toolfit/service.py:159-170`): `need={tag: 1}`로 `rank_servers` 호출, 모르는 태그 시 가능한 태그 ID·라벨 목록을 한국어로 안내.

---

## 2. 결정성 검토

### 정상 확인된 항목
- **JSON 직렬화 및 순서** (`src/toolfit/server.py:150`, `src/toolfit/service.py:106-112`): `json.dumps(result, ensure_ascii=False, separators=(",", ":"))` 사용. `top_tags`, `toolbox`, `matched_tags`, `profile_code` 모두 정렬/고정 순서이며 가변 시각 필드 없음(`snapshot_fetched_at`만 고정).
- **재현 명령**:
  ```sh
  uv run --locked python -c '
  import hashlib, json
  from toolfit.data import load_catalog
  from toolfit.service import recommend_toolbox
  cat = load_catalog("data")
  for code in ["1a 2ab 3d 4ad 6a", "1b 2bc 3a 4ab 6b", "1c 2de 3a 4ad 6b", "1- 2- 3- 4- 6-"]:
      b1 = json.dumps(recommend_toolbox(cat, profile_code=code), ensure_ascii=False, separators=(",", ":")).encode()
      b2 = json.dumps(recommend_toolbox(cat, profile_code=code), ensure_ascii=False, separators=(",", ":")).encode()
      assert b1 == b2
      print(code, hashlib.sha256(b1).hexdigest()[:12], len(b1))
  '
  ```
- **실제 결과**: 4개 코드 모두 2회 호출 바이트 길이(`3873`, `3837`, `3983`, `218`) 및 SHA-256(`ca402b179283`, `067783ec23ea`, `01969be7753d`, `41bf2a6b1ace`) 100% 일치.

### [의심] D-1. `round(..., 4)` 경계값에서의 아키텍처 간 1 ULP 차이 가능성
- **위치**: `src/toolfit/ranking.py:14-18, 42`
- **내용**: `math.log10` 및 부동소수점 곱셈 결과가 `xxx.xxxx5` 경계에 걸리는 서버가 있을 경우, 서로 다른 C `libm`(macOS vs `linux/amd64` glibc)에서 반올림 방향이 0.0001 달라질 가능성이 이론적으로 존재함. (현재 데이터셋에서는 미관찰)

---

## 3. 원격 운영 위험 검토

### [확인됨] O-1. 입력 길이/배열 크기 상한 부재로 인한 메모리·CPU 점유 가능성
- **위치**: `src/toolfit/profile.py:38`, `src/toolfit/models.py:88-93`, `src/toolfit/server.py:134-145`
- **재현 명령**:
  ```sh
  uv run --locked python -c '
  import time
  from toolfit.data import load_catalog
  from toolfit.service import recommend_toolbox
  cat = load_catalog("data")
  t0 = time.perf_counter()
  try:
      recommend_toolbox(cat, profile_code="1" + "a" * 200000)
  except Exception as e:
      print(f"{(time.perf_counter()-t0)*1000:.2f}ms", type(e).__name__, e)
  '
  ```
- **실제 결과**: `13.64ms InputError: 'q1'에 중복 선택지가 있습니다. 같은 선택지는 한 번만 입력하세요.` — 20만 글자 입력 시 리스트 20만 개를 먼저 생성한 뒤 `validate_answers`에서 거부함. HTTP 요청 본문 크기 제한도 별도로 없어, 수십 MB 단위 요청이 동시에 들어오면 단일 `uvicorn` 이벤트루프 블로킹 및 메모리 급증 가능.
- **기대 결과**: `profile_code` 길이 상한(예: 1,024자) 또는 `suffixes`/`selected` 길이 상한 사전 검사 적용.

### [의심] O-2. `OPTIONS /mcp` 405 응답
- **위치**: `src/toolfit/server.py:162-168, 184`
- **재현 명령**: `TestClient(app).options("/mcp", headers={"Origin": "https://allowed.example"})`
- **실제 결과**: `405 Method Not Allowed` (`StreamableHTTPSessionManager`가 `OPTIONS` 미지원).
- **영향**: 빌더 서버 간 `POST` 호출에서는 정상(`200`)이나, 브라우저에서 직접 CORS preflight를 보내는 클라이언트는 차단됨.

### 정상 확인된 원격 방어 항목 (실행 확인)
- `arguments` 생략, `arguments: null`, `arguments: [1,2,3]`, 잘못된 타입(`find_tools(tag=123)`, `max_tools=True`), 깨진 JSON(`{bad json`), `GET /mcp`(406), `POST /mcp` plain text(400), 원격 `Host` 헤더(`remote-builder.example.com`) 모두 **HTTP 500이나 스택 트레이스 노출 없이** 정상 JSON-RPC 오류 또는 `InputError`(`isError=True`)로 처리됨.

---

## 4. 빌드 위험 검토 (`Dockerfile`, `.dockerignore`, `pyproject.toml` 읽기 기준)

### [의심] B-1. 빌드 중 외부 이미지·PyPI 네트워크 필수 의존
- **위치**: `Dockerfile:1-2, 7, 9`
- **내용**: `python:3.12-slim`, `ghcr.io/astral-sh/uv:0.13.7` pull 및 `uv sync --locked` 시 PyPI(`uv_build`, `mcp`, `starlette`, `uvicorn`) 다운로드가 필요함. (`uv 0.13.7` 존재는 로컬 `uv --version`으로 확인). 폐쇄망 빌드 환경이면 실패.

### [의심] B-2. 비루트 실행(`USER 65532:65532`) 시 파일 읽기 권한(`umask`) 의존
- **위치**: `Dockerfile:13-14, 21`
- **내용**: `COPY --from=build /app/.venv /app/.venv`와 `COPY data/ ./data/`에 `--chown=65532:65532` 또는 `--chmod`가 없음. 빌드 호스트의 `umask`가 `022`면 문제없으나, 제한적 `umask`(예: `027`/`077`) 환경에서 체크아웃·빌드하면 비루트(`65532`) 프로세스가 `/app/data/*.json` 또는 `.venv`를 읽지 못해 시작 실패할 수 있음.

### 정상 확인된 빌드 설계 (읽기 기준)
- `FROM python:3.12-slim` 동일 베이스 스테이지 간 `/app/.venv` 복사 및 `--no-editable` 설치로 `toolfit` 엔트리포인트 shebang(`#!/app/.venv/bin/python3`) 경로 일치.
- `.dockerignore`는 `docs/`, `tests/`, `scripts/`, `.git/`, `.venv/`만 제외하며 `pyproject.toml`, `uv.lock`, `src/`, `data/`는 모두 포함됨.
- `HOST=0.0.0.0`, `PORT=8000`, `EXPOSE 8000` 및 `os.environ.get("PORT", "8000")` 동적 바인딩으로 플랫폼 포트 주입 대응 가능.

---

## 5. 보안 검수 관점

### 정상 확인된 보안 항목
- **외부 네트워크 호출 없음**: `src/toolfit/` 내 HTTP 클라이언트/소켓 호출 없음(`profile.py`는 문자열 `urllib.parse.quote`/`unquote`만 사용).
- **비밀 값·디버그 엔드포인트 없음**: 환경변수는 `DATA_DIR`, `HOST`, `PORT`, `MCP_ALLOWED_ORIGINS`뿐이며 Starlette `debug=False`(기본값), 라우트는 `/mcp`, `/`, `/healthz`(`GET`)만 등록.
- **요청 내용 미로깅**: 사용자 입력이나 답변 내용을 로그로 출력하지 않음.

### [의심] S-1. `MCP_ALLOWED_ORIGINS` 미설정 시 Origin 검사 비활성 및 기본 access log
- **위치**: `src/toolfit/server.py:163-168, 203-204`
- **내용**: 계약 5장(`docs/contract.md:138`)에 따라 `MCP_ALLOWED_ORIGINS`가 비어 있으면 모든 `Origin`을 허용함. 공개 원격 MCP 서버로서 의도된 동작이나, 보안 검수에서 `Origin` 미제한 사유(공개 엔드포인트·빌더 연동)를 소명해야 할 수 있음. 또한 `uvicorn.run` 기본 `access_log=True`로 `/healthz` 폴링 로그가 stdout에 누적될 수 있음.
