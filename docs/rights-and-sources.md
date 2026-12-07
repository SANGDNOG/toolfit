# 권리·출처 및 이용 조건 정리

> **문서 목적**: 2026 비 마이 에이전트 공모전 제출 시 외부 데이터·오픈소스·플랫폼의 출처와 권리 관계를 명확히 밝히기 위한 참고 자료.

---

## 1. 독창성 및 타 공모전 출품 여부

- **작품 독창성**: 툴핏(ToolFit)은 본 공모전을 위해 새롭게 설계·구현한 작품으로(참가 규정 3번 기준 기존 부분·개선 부분 구분 해당 없음), 다른 공모전에 출품하거나 수상한 이력이 없습니다(참가자 확인, 2026-12-07).

---

## 2. PlayMCP 공개 목록 데이터

- **수집 출처 및 방법**: 카카오 PlayMCP 공개 목록 API(`https://playmcp.kakao.com/api/v1/mcps?page={page}&sortBy=FEATURED_LEVEL&pageSize=12`)를 통해 로그인 없이 공개 응답되는 데이터를 수집했다(`data/snapshot-meta.json` 기록).
- **수집 시각 및 규모**: **2026-12-04T09:31:04+09:00**, 총 **516개**(`APPROVED` 상태) 서버, 현재 축약본 SHA-256 `6f88f2799b9a1ab61f738f2869c966ea29d27f4c285cae1e65cc6a603b0413b9` (수집 원본 `original_sha256`: `ce603e0686d69dedfe14da74edb0074ec4c93aa98bf27c2a72f747ad44f0da6c`).
- **사용 범위**: 수집 원본에서 `teamProfile.classification`의 사업자 정보·이미지 등 서버가 쓰지 않는 필드를 제거한 축약 스냅숏을 사용하며, 공개 메타데이터(`id`, `name`, `description`, `status`, `starterMessages`, `formattedTools`, `monthlyToolCallCount`, `totalToolCallCount`, `authConfigSummary`, `teamProfile.name`)만 로컬에 저장해 **분류·점수 계산·추천 안내**에 활용하고 실제 도구 실행은 하지 않는다.
- **원 서비스 연결**: 추천 결과마다 PlayMCP 공식 상세 페이지 링크(`https://playmcp.kakao.com/mcp/{id}`)를 제공해 사용자가 원 서비스로 직접 이동해 도구함에 담도록 안내한다.
- **각 MCP 서버의 권리**: 각 서버의 이름·설명·예문 등은 해당 제공자 또는 원 권리자에게 권리가 있다.
- **데이터 재표시 권리 확인 현황**: PlayMCP 목록 데이터를 저장해 다시 보여 주는 것에 대한 별도 허락이나 약관상 근거는 2026-12-07 현재 확인하지 못했다. 툴핏은 추천에서 서버 이름·추천 이유·예문·링크를, 상세 조회에서 제공 도구 목록·인증 방식·호출 수 등을 보여 주고 PlayMCP 원 상세 페이지로 연결한다. 축약 스냅숏(`data/playmcp-snapshot.json`)은 서버가 고정 입력으로 읽으며, 공개 GitHub 저장소(`SANGDNOG/toolfit`, 브랜치 `toolfit-v1`)에도 같은 파일이 올라가 있어 누구나 내려받을 수 있다.
- **공개 API 문서 부재와 사용 방식**: 해당 목록 API는 PlayMCP 사이트가 쓰는 내부 목록 API로, 별도의 공식 개발자 문서가 공개되어 있지 않다. 툴핏은 로그인 없이 받을 수 있는 공개 응답을 2026-12-04에 한 번(43쪽, 516개) 수집해 고정 스냅숏으로만 쓴다. 운영 중인 MCP 서버는 PlayMCP에 요청을 보내지 않는다(서버 의존성은 `mcp`·`starlette`·`uvicorn`이며 외부 HTTP 호출 코드가 없다).

---

## 3. 오픈소스 라이브러리 (`pyproject.toml` · `uv.lock` 기준)

`pyproject.toml`에 명시된 직접 의존성과 `uv.lock`·설치된 패키지 메타데이터에서 확인한 버전 및 라이선스는 다음과 같다. (런타임: Python 3.12)

| 패키지명 | 설치 버전 (`uv.lock`) | 라이선스 | 용도 |
|---|---|---|---|
| `mcp` | `1.30.0` | MIT | 공식 Python MCP SDK (Streamable HTTP 서버 및 도구 정의) |
| `starlette` | `1.10.0` | BSD-3-Clause | ASGI 웹 프레임워크 (`/mcp`, `/`, `/healthz` 라우팅) |
| `uvicorn` | `0.55.0` | BSD-3-Clause | ASGI HTTP 서버 실행 |

*(개발·테스트 도구로 `pytest>=8,<10` 사용, 프로덕션 런타임 이미지에는 직접 의존성 중심 실행 구성)*

---

## 4. AI 모델 및 실행 플랫폼

- **에이전트 빌더 플랫폼**: Be My Agent Builder (Agent `'툴핏'`/`toolfit` v1.2 운영 엔드포인트 `https://toolfit-b1d58e.agent.be-myagent.ai/agent/v1/run`, 지시문 `docs/agent-instructions.v1.2-candidate.txt` + 원격 MCP 서버 `'툴핏 서버'`/`toolfit-server` v1.0 · 커밋 `49ab76a` · Git 소스 빌드·1 vCPU·2GB·포트 8000 연결)
- **에이전트 모델**: `claude-sonnet-5-5` (빌더 운영자 제공 Anthropic Claude)
- **역할 분리**: 에이전트 모델은 자연어 이해·도구 호출·한국어 응답 정리만 담당하며, 추천 순위와 점수는 툴핏 MCP 서버의 결정적 알고리즘이 계산한다.

---

## 5. 시연 영상과 문서에 쓴 외부 재료

- **글꼴**: 나눔고딕·D2Coding(네이버), Noto Sans KR(Google) — 모두 SIL Open Font License 1.1. 시연 영상 슬라이드·자막과 두 PDF에 이 글꼴만 쓴다.
- **화면 캡처**: 카카오 PlayMCP 공개 페이지와 Be My Agent 빌더 화면을 사용했으며, 빌더 화면의 계정 이메일은 가렸다.
- **내레이션 음성**: Google Gemini API `gemini-3.1-flash-tts-preview` 모델의 `Charon` 목소리로 만들었다(2026-12-07, 무료 등급 API 키). Gemini API 추가 약관상 구글은 생성한 결과물에 대한 소유권을 주장하지 않으며, 무료 등급에 보낸 입력(영상 대본)은 구글의 서비스 개선에 쓰일 수 있다. 이전 판 영상은 macOS 시스템 음성(Yuna)을 썼으나, Apple 소프트웨어 사용권 계약이 시스템 음성을 공개·상업적 맥락에서 녹음·게시하는 것을 허용하지 않아 교체했다.
