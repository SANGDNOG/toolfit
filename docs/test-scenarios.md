# 툴핏 심사위원 테스트 시나리오 (7종)

- **문서 생성 시각**: 2026-12-04 14:58 KST (2026-12-04 20:05 KST 운영 엔드포인트 실측 반영)
- **운영 엔드포인트**: `https://toolfit-3957fe.agent.be-myagent.ai/agent/v1/run` (릴리즈 주소 `https://toolfit-3957fe.agent.be-myagent.ai`, 에이전트 `'툴핏'` v1.1 → `'툴핏 서버'` v1.0)
- **심사용 API 키**: 심사용 API 키는 운영사무국 안내에 따라 별도 제출한다.
- **`data/questions.json` SHA-256**: `4ecc3d2cf092253170924ca349ca3614f2eebfcc4aea49272a4173168e928124`
- **질문 번호 표시 참고**: 5번 문항 제거 후 기존 ID를 유지해 질문 번호가 `1·2·3·4·6`으로 표시되며, 답 코드도 `6a`/`6b`를 사용한다.
- **로컬 검증 명령**: `uv run --locked python`으로 `toolfit.data.load_catalog("data")` 및 `toolfit.service.recommend_toolbox`·`find_tools` 직접 호출 결과 반영
- **라이브 엔드포인트 점검 요약 (`scripts/endpoint/check_endpoint.py --repeat 2`)**: 코드 시나리오 `s1`·`s2`·`s3`와 분야 탐색 `s6`을 2회씩 **총 8회** 호출한 결과 **모두 추천 서버 이름·순서 일치**, 응답 **6.5~9.6초**. 라이브 자연어 실측: 공채 4학년 문장 **8.6초**(`q1a.q2a.q3d.q4c.q6a`), `"추천해줘"` **6.7초**, `"사람인 자세히 알려줘"` **6.8초**, `"안녕"` **2.1초**. *(시연 영상 `demo/toolfit-demo.mp4`의 화면 실측 10.9·7.2·8.6·9.0초와는 별도 측정 회차 값이다.)*

### 심사위원 `curl` 호출 예시

```sh
curl -sS -X POST "https://toolfit-3957fe.agent.be-myagent.ai/agent/v1/run" \
  -H "x-api-key: $AGENTBUILDER_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"input_value":"1a 2ab 3d 4ad 6a"}'
```

- 응답 본문 텍스트 경로: `outputs[0].outputs[0].results.message.text`

---

## 시나리오 1 (코드 입력 — 하반기 공채 4학년, 로그인 제외)

- **입력 문장 그대로**:
  ```text
  1a 2ab 3d 4ad 6a
  ```
- **기대 도구 호출**:
  - `recommend_toolbox(profile_code="1a 2ab 3d 4ad 6a")`
- **기대 결과 (실제 `recommend_toolbox` 출력)**:
  - 정규 `profile_code`: `q1a.q2ab.q3d.q4ad.q6a`
  - 상위 필요 태그: `job_prep` (자소서·면접 준비, 5), `job_search` (채용·알바 찾기, 5), `company_research` (기업·직무 분석, 4)
  - 추천 목록 (6개, 모두 `auth=NONE`):
    1. `자연스러운 문장 mcp` (`102046438409746224`) — `https://playmcp.kakao.com/mcp/102046438409746224`
    2. `사람인` (`119`) — `https://playmcp.kakao.com/mcp/119`
    3. `OpenDART MCP Server` (`377`) — `https://playmcp.kakao.com/mcp/377`
    4. `한국 생활 법정 계산기 - Korea Life Calc` (`108886676805370139`) — `https://playmcp.kakao.com/mcp/108886676805370139`
    5. `카카오톡 나챗방` (`1`) — `https://playmcp.kakao.com/mcp/1`
    6. `kr-gov-job-mcp` (`68003269640796674`) — `https://playmcp.kakao.com/mcp/68003269640796674`
- **재실행 시 기준**:
  - **같아야 하는 것**: 정규 `profile_code`, 1~6위 서버 ID·이름·순서·링크, 각 서버가 `auth=NONE`인 점, 추천 이유의 핵심 근거.
  - **달라도 되는 것**: 인사말·줄바꿈·강조 기호 등 에이전트 모델의 자연어 포장 문장.

---

## 시나리오 2 (코드 입력 — 학기 중 자취 2학년, 로그인 허용)

- **입력 문장 그대로**:
  ```text
  1b 2bc 3a 4ab 6b
  ```
- **기대 도구 호출**:
  - `recommend_toolbox(profile_code="1b 2bc 3a 4ab 6b")`
- **기대 결과 (실제 `recommend_toolbox` 출력)**:
  - 정규 `profile_code`: `q1b.q2bc.q3a.q4ab.q6b`
  - 상위 필요 태그: `finance_saving` (생활비·금융·가성비, 5), `food_cooking` (식사·요리·맛집, 5), `schedule_memo` (일정·할 일·메모, 4)
  - 추천 목록 (6개):
    1. `금융상품 금리비교` (`64058767129501853`) — `https://playmcp.kakao.com/mcp/64058767129501853`
    2. `우리의식탁` (`94`) — `https://playmcp.kakao.com/mcp/94`
    3. `카카오톡 나챗방` (`1`) — `https://playmcp.kakao.com/mcp/1`
    4. `청년줍줍` (`63064751705477882`) — `https://playmcp.kakao.com/mcp/63064751705477882`
    5. `책잇슈` (`62555006481517220`) — `https://playmcp.kakao.com/mcp/62555006481517220`
    6. `카카오맵` (`3`) — `https://playmcp.kakao.com/mcp/3`
- **재실행 시 기준**:
  - **같아야 하는 것**: 정규 `profile_code`, 1~6위 서버 ID·이름·순서·링크, `starter_messages` 기반 예시 문구.
  - **달라도 되는 것**: 어조, 목록 앞뒤 안내 문장 표현.

---

## 시나리오 3 (코드 입력 — 자격증·어학 준비 취준생, OAuth 허용)

- **입력 문장 그대로**:
  ```text
  1c 2de 3a 4ad 6b
  ```
- **기대 도구 호출**:
  - `recommend_toolbox(profile_code="1c 2de 3a 4ad 6b")`
- **기대 결과 (실제 `recommend_toolbox` 출력)**:
  - 정규 `profile_code`: `q1c.q2de.q3a.q4ad.q6b`
  - 상위 필요 태그: `cert_exam` (자격증·취업 교육, 6), `language_study` (어학·번역, 6), `finance_saving` (생활비·금융·가성비, 4)
  - 추천 목록 (6개, `OAUTH` 서버 감점 없이 포함):
    1. `CerToday 자격증 일정·응시자격` (`105954676167523285`) — `https://playmcp.kakao.com/mcp/105954676167523285`
    2. `무디의 영어단어장` (`62862699968647462`, `OAUTH`) — `https://playmcp.kakao.com/mcp/62862699968647462`
    3. `금융상품 금리비교` (`64058767129501853`) — `https://playmcp.kakao.com/mcp/64058767129501853`
    4. `청년줍줍` (`63064751705477882`) — `https://playmcp.kakao.com/mcp/63064751705477882`
    5. `데일리 토익` (`68174837830467452`, `OAUTH`) — `https://playmcp.kakao.com/mcp/68174837830467452`
    6. `저메추 MCP - 음식 및 가공식품 영양성분` (`341`) — `https://playmcp.kakao.com/mcp/341`
- **재실행 시 기준**:
  - **같아야 하는 것**: 정규 `profile_code`, 1~6위 서버 ID·이름·순서·링크(`무디의 영어단어장`, `데일리 토익` 포함).
  - **달라도 되는 것**: 각 항목을 묶어 설명하는 연결 문구, 줄바꿈.

---

## 시나리오 4 (자연어 상황 설명 — 시험 인물 `p1` 상황)

- **입력 문장 그대로**:
  ```text
  이번 하반기 공채를 준비하는 4학년이에요. 이번 주에는 자소서랑 면접 준비하고 팀플 일정도 챙겨야 해요. 본가에서 통학하고 있고, 생활비 아끼는 거랑 건강 관리가 신경 쓰여요. 로그인이나 인증 없이 바로 쓸 수 있는 도구만 추천해 주세요.
  ```
- **기대 도구 호출**:
  1. `get_questions()`
  2. `recommend_toolbox(profile_code=...)`
- **기대 결과 (추론 기준)**:
  - 추론한 `profile_code`가 **`q1a.q2ab.q3d.q4ad.q6a`**이면 결과는 시나리오 1과 동일하게 `자연스러운 문장 mcp`, `사람인`, `OpenDART MCP Server`, `한국 생활 법정 계산기 - Korea Life Calc`, `카카오톡 나챗방`, `kr-gov-job-mcp` 순서로 나온다.
  - 상단에 모델이 추론한 선택지와 정규 `profile_code`가 표시되고, 다를 경우 코드를 수정해 다시 보내라는 안내가 포함된다.
- **재실행 시 기준 및 유의점**:
  - **같아야 하는 것**: `get_questions` 후 `recommend_toolbox(profile_code=...)`를 한 번에 호출하는 흐름, 결과에 `auth=NONE` 도구만 포함되는 점, 핵심 묶음(`자연스러운 문장 mcp`, `사람인`, `kr-gov-job-mcp` 등) 포함 여부.
  - **달라도 되는 것**: 자연어 해석 과정에서 모델이 `q4` 일부 선택지를 다르게 고를 경우 추론 `profile_code`와 하위 순위가 달라질 수 있으며, 추천 이유 문장은 모델이 `note` 위주로 다듬어 표현할 수 있다(동일한 재현성이 필요할 때는 출력된 `profile_code`로 시나리오 1처럼 재실행한다).

---

## 시나리오 5 (자연어 상황 설명 — 시험 인물 `p3` 상황)

- **입력 문장 그대로**:
  ```text
  요즘 자격증이랑 어학 시험 준비에 시간을 제일 많이 쓰고 있어요. 이번 주엔 영어 공부랑 자격증 접수 일정 챙기는 게 급해요. 원룸에서 자취 중이고 생활비 절약이랑 건강 챙기는 데 관심이 많아요. 유용하다면 로그인 연동이 필요한 도구도 괜찮아요.
  ```
- **기대 도구 호출**:
  1. `get_questions()`
  2. `recommend_toolbox(profile_code=...)`
- **기대 결과 (추론 기준 및 빌더 Playground 실측)**:
  - 2026-12-04 빌더 Playground 실측: **11.1초** 응답, 추론 `profile_code` **`q1c.q2de.q3a.q4ad.q6b`**, 추천 6개가 시나리오 3과 동일하게 `CerToday 자격증 일정·응시자격`, `무디의 영어단어장`, `금융상품 금리비교`, `청년줍줍`, `데일리 토익`, `저메추 MCP - 음식 및 가공식품 영양성분` 순서로 출력됨.
- **재실행 시 기준 및 유의점**:
  - **같아야 하는 것**: 자격증(`CerToday`, `청년줍줍`) 및 어학(`무디의 영어단어장`, `데일리 토익`) 도구가 포함되는 점, 상단에 추론된 선택지·정규 `profile_code` 표시.
  - **달라도 되는 것**: 자연어 문장의 뉘앙스에 따라 `q4`·`q6` 선택지가 미세하게 흔들릴 수 있으며, 모델의 문장 서술·추천 이유 다듬기 표현은 달라질 수 있다.

---

## 시나리오 6 (후속 요청 — 분야별 추가 탐색 `find_tools`)

- **입력 문장 그대로** *(시연 영상에서는 `"자취·주거 쪽 도구 더 보여줘"`로도 동일하게 `housing_living` 동작)*:
  ```text
  자취·주거·계약 관련 도구 더 보여줘
  ```
- **기대 도구 호출**:
  - `find_tools(tag="housing_living", limit=5)` (또는 기본값 `limit=5`)
- **기대 결과 (실제 `find_tools` 출력, 상위 5개 — `try_saying` 학생 상황 문구 우선 포함)**:
  1. `부동산 매물 검색` (`60991536191551193`) — `https://playmcp.kakao.com/mcp/60991536191551193`
     - `starter_messages`: `"신촌역 근처 보증금 1천만원 이하 원룸 시세 알려줘"`, `"강남과 홍대 중간 지점 자취 매물 추천해줘"`
  2. `청년줍줍` (`63064751705477882`) — `https://playmcp.kakao.com/mcp/63064751705477882`
     - `starter_messages`: `"26살 취준생인데 내일배움카드 데이터 분석 과정 찾아줘"`, `"서울 청년 임대주택 공고랑 지원금 같이 검색해줘"`
  3. `전월세 도우미 - Lease Helper` (`114668773008591837`) — `https://playmcp.kakao.com/mcp/114668773008591837`
     - `starter_messages`: `"보증금 1억 월세 50만원을 전세로 환산하면 얼마야?"`, `"계약 만료 전 월세 5% 인상 상한액 계산해줘"`
  4. `전세안심 체크` (`68848242833575588`) — `https://playmcp.kakao.com/mcp/68848242833575588`
     - `starter_messages`: `"관악구 봉천동 원룸 전세 2억 위험 신호 점검해줘"`, `"전세 계약 전에 등기부등본에서 꼭 볼 항목 정리해줘"`
  5. `집은 줍니까?` (`68319500214289899`) — `https://playmcp.kakao.com/mcp/68319500214289899`
     - `starter_messages`: `"현재 모집 중인 서울 청년 행복주택 공고 찾아줘"`, `"SH 청년 매입임대 최근 공고 상세 조건 요약해줘"`
- **재실행 시 기준**:
  - **같아야 하는 것**: `housing_living` 태그에 대한 1~5위 서버 ID·이름·순서·링크 및 `try_saying` 우선 기반의 `starter_messages` 문구.
  - **달라도 되는 것**: 요약 멘트 및 안내 문구 표현.

---

## 시나리오 7 (후속 요청 — 서버 이름 상세 설명 `explain_tool`)

- **입력 문장 그대로**:
  ```text
  사람인 자세히 알려줘
  ```
- **기대 도구 호출**:
  - `explain_tool(name="사람인")`
- **기대 결과 (빌더 Playground 실측)**:
  - 2026-12-04 빌더 Playground 실측: **7.7초** 응답, 이름 검색으로 `사람인`(`119`) 상세 반환.
  - 출력 항목: `id="119"`, `name="사람인"`, `url="https://playmcp.kakao.com/mcp/119"`, `auth="NONE"`, 월간 호출 `229`회 / 누적 `4,138`회, 제공 도구 8개(`search_saramin_jobs` 등), `starter_messages` 2개, 태그(`job_search`, `company_research`) 및 `note`.
- **재실행 시 기준**:
  - **같아야 하는 것**: `사람인`(`119`) 단일 매칭, 링크·인증·호출 수·제공 도구 목록·시작 문구.
  - **달라도 되는 것**: 설명 요약 및 안내 문장 표현.
