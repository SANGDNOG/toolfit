# 툴핏(가칭) 공동 계약서

이 문서는 루트(조정자)가 관리한다. 작업자는 읽기만 하고 고치지 않는다. 계약을 바꿔야 하면 조정자에게 묻는다.

## 1. 무엇을 만드나

대학생·취업준비생에게 몇 가지 상황 질문을 하고, 카카오 PlayMCP에 등록된 MCP 서버 가운데 그 사람에게 맞는 묶음(PlayMCP 도구함에 담을 3~10개)을 이유와 사용 문구와 함께 추천하는 원격 MCP 서버.

- 대회: 2026 비 마이 에이전트 공모전. 제출 마감 2026-12-11 15:00 KST.
- 심사위원이 빌더에 배포된 주소로 직접 실행한다. 로그인 없이 동작해야 한다.
- 배점 절반이 "기획서대로 동작하는가"와 "같은 시나리오를 다시 실행하면 같은 결과가 나오는가"다. 그래서 추천은 LLM 판단이 아니라 이 문서의 결정적 계산으로 만든다.
- 이미 PlayMCP에 'Find-MCP'(한 줄 의도 → MCP 검색)가 있다. 우리는 검색이 아니라 "무엇을 물어야 할지 모르는 사람에게 상황 질문으로 도구함 한 세트를 짜 주는 것"으로 구별한다.
- 마감 이후 결과 발표(12-21)까지 수정 금지이므로 데이터는 고정 스냅숏을 쓴다.

## 2. 데이터 파일 (`data/`)

| 파일 | 만든 쪽 | 내용 |
|---|---|---|
| `playmcp-snapshot.json` | 루트 (2026-12-04 09:31 KST 수집, 516개) | PlayMCP 공개 목록 API 응답의 `content` 배열을 그대로 이어 붙인 것 |
| `snapshot-meta.json` | 루트 | 수집 시각, 개수, SHA256 |
| `catalog_tags.json` | 데이터 작업자 | 모든 서버의 태그·적합도 분류 |
| `questions.json` | 데이터 작업자 | 질문과 선택지, 선택지별 태그 가중치 |
| `personas.json` | 데이터 작업자 | 시험용 인물 3~4명과 기대 결과 |

### 2.1 스냅숏 항목에서 쓰는 필드

`id`(문자열 숫자), `name`, `description`, `status`(모두 `APPROVED`), `starterMessages`(문자열 배열), `formattedTools`(배열: `name`, `description`, `parameters`[`name`,`type`,`description`,`required`]), `monthlyToolCallCount`·`totalToolCallCount`(문자열 숫자), `authConfigSummary.type`(`NONE`|`OAUTH`|`TOKEN`), `teamProfile.name`.

PlayMCP 상세 페이지 주소는 `https://playmcp.kakao.com/mcp/{id}` 이다(2026-12-04 확인).

### 2.2 `catalog_tags.json`

```json
{
  "version": 1,
  "snapshot_sha256": "<snapshot-meta.json의 sha256>",
  "tags": [
    {"id": "job_search", "label": "채용 공고 찾기", "description": "공고 검색, 마감 확인"}
  ],
  "servers": [
    {"id": "94", "fit": 0, "tags": [], "note": "", "excluded_reason": null}
  ]
}
```

- `tags`: 8~14개. `id`는 snake_case 영문, `label`은 짧은 한국어.
- `servers`: 스냅숏의 모든 `id`가 정확히 한 번씩 나온다. 스냅숏에 없는 id는 없다.
- `fit`: 정수 0~3. 3 = 대학생·취준생의 핵심 필요를 직접 해결, 2 = 이 집단에 일반적으로 유용, 1 = 가끔 쓸모, 0 = 무관.
- `tags`: `fit`≥1이면 1~3개, `fit`=0이면 빈 배열. 위 `tags[].id`만 쓴다. 순서는 중요도 순이고 첫 번째가 그 서버의 주 태그다(2026-12-04 추가, 3장 5번이 쓴다).
- `note`: `fit`≥1이면 이 대상에게 왜 유용한지 한국어 한 문장(60자 이내). 아니면 빈 문자열.
- `excluded_reason`: 관련은 있어도 추천하면 안 되는 경우(유료 구독 필수, 시험용으로 보임, 성인·도박 등) 한국어 사유, 아니면 `null`.
- `try_saying` (2026-12-04 추가, 선택): `fit`≥2이고 제외되지 않은 서버에 둔다. 대학생·취준생이 그 서버에 실제로 말할 법한 한국어 문장 정확히 2개, 각 50자 이내. 서버의 실제 도구로 처리할 수 있는 요청이어야 한다. 없으면 서버의 `starterMessages` 앞 2개를 쓴다.

### 2.3 `questions.json`

```json
{
  "version": 1,
  "questions": [
    {
      "id": "q1",
      "text": "요즘 가장 많은 시간을 쓰는 일은?",
      "type": "single",
      "max_select": 1,
      "choices": [
        {"id": "q1a", "label": "취업 준비", "weights": {"job_search": 3, "job_docs": 2}},
        {"id": "q1z", "label": "딱히 없어요", "weights": {}}
      ]
    }
  ]
}
```

- 질문 5~7개. `type`은 `single`(max_select 1) 또는 `multi`(max_select 2~3). 선택지 3~6개.
- `weights` 값은 정수 1~3, 키는 태그 id. 빈 객체 허용.
- 선택지에 `"flags": {"allow_login": false}` 또는 `{"allow_login": true}`를 둘 수 있다. false를 고르면 OAUTH·TOKEN 서버를 후보에서 뺀다. true를 고르면 인증 계수를 1.0으로 둔다(사용자가 로그인을 괜찮다고 했으므로 감점하지 않는다, 2026-12-04 추가). 둘 다 고를 수는 없다(같은 질문의 single 선택지에 둔다). 다른 flag는 없다.
- 선택지 id는 전체에서 유일하다. 모든 태그는 적어도 한 선택지에서 가중치를 받는다.

### 2.4 `personas.json`

```json
{
  "version": 1,
  "personas": [
    {
      "id": "p1",
      "description": "하반기 공채를 준비하는 4학년",
      "answers": {"q1": ["q1a"]},
      "expect_in_top6": [["<server id>", "<같은 필요를 채우는 대체 server id>"], ["<server id>"]],
      "expect_tags_top3": ["job_search"]
    }
  ]
}
```

`expect_in_top6`는 묶음 1~3개의 배열이다(2026-12-04 변경). 묶음 하나는 같은 필요를 채우는 서로 바꿀 수 있는 서버 id 목록이고, 상위 6개에 묶음 안의 서버가 하나라도 있으면 그 묶음은 통과다. 각 인물은 `expect_tags_top3`의 앞 두 태그마다 그 태그를 주 태그로 가진 서버 묶음을 하나 이상 가진다. 계산 결과가 기대와 다를 때 기대를 지워서 맞추지 않는다. 조정자가 원인을 보고 분류·가중치·계산을 고친다.

## 3. 추천 계산 (결정적)

입력: 답 `answers`(질문 id → 선택지 id 배열), `max_tools`(정수 3~10, 기본 6).

1. 답 검증: 모르는 질문·선택지 id, `max_select` 초과, 같은 선택지 중복은 오류. 답하지 않은 질문은 허용(가중치 0).
2. 필요도 `need[t]` = 고른 선택지들의 `weights[t]` 합. 고른 선택지 중 하나라도 `allow_login: false`면 `allow_login = false`, `allow_login: true`면 `login_ok = true`.
3. 후보: `fit`≥1, `excluded_reason`이 null, `allow_login`이 false면 `auth == NONE`만.
4. 서버 s의 계수: `act(s) = log10(1 + monthly)`, `q(s) = (1 + fit) × (1 + 0.3 × act(s))`, 인증 계수 `NONE` 1.0 · 그 외 0.7(단 `login_ok`이면 1.0), 휴면 계수 `monthly == 0 이고 total < 10`이면 0.5 아니면 1.0. `m(s) = q × 인증 × 휴면`.
5. 선택은 두 단계다(2026-12-04 변경). `rem = need` 복사.
   - 5a 핵심 채우기: `need`가 양수인 태그를 need 큰 순(동률이면 태그 id 오름차순)으로 최대 `min(3, max_tools)`개 고른다. 이 순서대로 태그 t마다, 아직 안 고른 후보 가운데 주 태그(`tags[0]`)가 t인 서버 중 `m(s)`가 가장 큰 것을 고른다(동률이면 monthly 큰 순, 그다음 id 정수 오름차순). 그런 서버가 없으면 건너뛴다. 고를 때마다 그 서버의 `t∈s.tags`마다 `rem[t] = rem[t] / 2`.
   - 5b 나머지 채우기: 매 단계 각 후보의 `gain(s) = round(Σ_{t∈s.tags} rem[t] × m(s), 4)`. 가장 큰 gain을 고른다. 동률이면 monthly 큰 순, 그다음 id를 정수로 본 오름차순. 고른 뒤 `t∈s.tags`마다 `rem[t] = rem[t] / 2`. `max_tools`개를 채우거나 최대 gain이 0이면 멈춘다.
6. 결과 순서 = 고른 순서. 같은 입력이면 출력 JSON이 바이트 단위로 같아야 한다(시각 등 변하는 값 금지).

7. 추천 이유(2026-12-04 추가): 고른 서버 s에 대해 고른 선택지 c마다 `기여(c) = Σ_{t∈s.tags} weights_c[t]`를 구한다. 기여가 0보다 큰 선택지 가운데 큰 순(동률이면 질문 순서, 같은 질문이면 선택지 순서)으로 최대 2개만 이유에 인용하고, 그 뒤에 서버의 `note`를 붙인다.

`profile_code`: 고른 선택지 id를 질문 순서대로 이어 붙인 짧은 문자열(예: `q1a.q2bc.q3-`, 답 없음은 `-`). `recommend_toolbox`는 `answers` 대신 `profile_code`도 받는다. 둘 다 오면 오류.

`profile_code` 입력 완화(2026-12-04 추가): 빌더의 마켓플레이스 웹 화면은 앞 대화를 기억하지 않아, 사용자가 질문 목록을 보고 한 줄로 답을 보내는 경우가 많다. 그래서 `recommend_toolbox`의 `profile_code`는 정규형(`q1a.q2bc.q3-`) 말고도 `1a 2bc 3a`, `1a,2bc,3a`, `Q1A Q2BC` 같은 형태를 받는다. 구분자는 공백·쉼표·마침표·세미콜론, `q`/`Q` 접두사는 선택, 대소문자 무시, 빠진 질문은 답 없음. 같은 질문이 두 번 나오면 오류. 응답의 `profile_code`는 항상 정규형으로 돌려준다.

## 4. MCP 도구 (응답 문구는 한국어)

| 도구 | 입력 | 출력 요지 |
|---|---|---|
| `get_questions` | 없음 | 질문·선택지(id, label, type, max_select). 가중치와 flags는 숨김. 대화 진행 안내 한 줄 |
| `recommend_toolbox` | `answers` 또는 `profile_code`, `max_tools?` | `profile_code`, 필요도 상위 태그(id, label, 점수), 도구함 목록[순위, id, 이름, 링크, 맞은 태그, 이유(어느 답 때문인지), 인증 방식, 월간 호출 수, 이렇게 말해 보세요(starterMessages 최대 2개)], PlayMCP 도구함에 담는 방법 안내, 스냅숏 수집 시각 |
| `explain_tool` | `server_id` 또는 `name`(둘 중 하나, 2026-12-04 추가) | 이름, 설명(400자 이내로 자름), 도구 목록(이름+설명 첫 문장), 시작 문구, 인증, 링크, 호출 수, 태그·note |
| `find_tools` | `tag`, `limit?`(1~10, 기본 5) | `need={tag:1}`로 3장의 계산을 돌린 목록. 모르는 태그면 가능한 태그 목록과 함께 오류 |

`explain_tool`의 `name`(2026-12-04 추가): 웹 화면은 앞 대화를 기억하지 않아 사용자가 "사람인 자세히"처럼 이름으로만 묻는다. `name`은 공백·대소문자를 무시하고 서버 이름에 포함되는지로 찾는다. 하나면 그 서버를 설명하고, 여럿이면 오류 대신 후보 목록(id, 이름, 최대 10개, monthly 큰 순 → id 오름차순)을 돌려주고 고르라고 안내한다. 없으면 한국어 오류. `server_id`와 `name`이 함께 오면 오류.

오류는 MCP 도구 오류로 돌려주고, 무엇이 틀렸는지와 고칠 방법을 한국어로 적는다.

## 5. 서버

- Python, 공식 `mcp` SDK, Streamable HTTP, stateless, 경로 `/mcp`. 상태 확인 `GET /healthz`.
- 빌더(Be My Agent Builder)의 MCP Server 리소스로 'Git 소스 빌드' 배포한다. 저장소의 `Dockerfile`로 빌드하고 컨테이너 포트를 등록한다. 빌더가 붙는 경로를 아직 모르므로 MCP 엔드포인트를 `/mcp`와 `/` 둘 다에서 받는다(2026-12-04 추가).
- 도구 설명과 입력 필드 설명은 빌더의 에이전트 모델이 도구를 고를 때 읽는다. 언제 어떤 도구를 부르는지 한국어로 분명하게 쓴다.
- `DATA_DIR`(기본 `data/`)에서 파일을 읽고 시작 시 2장의 규칙을 모두 검사한다. 어기면 시작하지 않고 무엇이 틀렸는지 출력한다.
- 환경 변수 `HOST`(기본 0.0.0.0), `PORT`(기본 8000). Docker로도 실행 가능.
- 외부 네트워크 호출 없음. 비밀 값 없음.
- Origin 검사(2026-12-04 추가): `MCP_ALLOWED_ORIGINS`가 비어 있거나 없으면 Origin 헤더를 검사하지 않는다(공개 원격 서버이고 빌더가 어떤 헤더를 보낼지 모르기 때문). 값이 있으면 그 목록만 허용한다.

## 6. 파일 소유

| 경로 | 소유 |
|---|---|
| `docs/contract.md`, `data/playmcp-snapshot.json`, `data/snapshot-meta.json` | 루트 |
| `data/catalog_tags.json`, `data/questions.json`, `data/personas.json`, `docs/question-design.md`, `scripts/data/` | 데이터 작업자 |
| `pyproject.toml`, `uv.lock`, `src/`, `tests/`, `scripts/server/`, `Dockerfile`, `.dockerignore`, `README.md`, `.gitignore` | 서버 작업자 |

남의 파일은 고치지 않는다. git 커밋·브랜치·push는 하지 않는다(조정자가 한다).
