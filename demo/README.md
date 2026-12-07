# 툴핏 시연 영상 초안

`toolfit-demo.mp4`는 4:42.433 길이의 1920×1080 영상입니다. H.264, yuv420p, 30 fps와 AAC 음성을 사용합니다. 파일 크기는 7,468,020바이트입니다. 내레이션은 Google Gemini API `gemini-3.1-flash-tts-preview` 모델의 **Charon** 목소리로 만들었고, 속도는 바꾸지 않았습니다.

## 다시 만들기

macOS에서 `uv`, `ffmpeg`, `ffprobe`를 설치하고 `~/Library/Fonts`에 나눔고딕 Regular, Bold, ExtraBold를 두세요. 저장소 루트에서 실행하세요.

```sh
uv run --no-project --with pillow python demo/build_video.py --tts gemini --voice-id Charon --model gemini-3.1-flash-tts-preview
```

클라우드 음성은 문장별로 `demo/tts-cache/`에 저장되어 있어, 대본을 바꾸지 않으면 키 없이 다시 만들 수 있습니다. 바뀐 문장만 새로 받으며, 이때 키는 `~/.config/toolfit/gemini_api_key`(Gemini), `~/.config/toolfit/google_tts_key`(Google Cloud) 또는 `~/.config/toolfit/elevenlabs_key`(ElevenLabs)에서 읽습니다.

스크립트는 `demo/captures`의 PNG와 결과 텍스트를 읽고 `slides/`, `audio/`, `check/`, SRT와 MP4를 다시 만듭니다. 화면에 표시한 실측값은 자연어 추천 10.9초, 코드 재실행 7.2초, 준비표 25.8초, 사람인 상세 8.6초, 주거 탐색 9.0초입니다. 시작 시각과 길이는 실제 음성에 맞춰 계산합니다.

## 장면 시작 시각

| 장면 | 내용 | 시작 | 길이 | 검수 프레임 |
| --- | --- | --- | --- | --- |
| 01 | PlayMCP 탐색 문제 | 0:00.000 | 0:36.333 | [PNG](check/scene-01.png) |
| 02 | 자연어 한 번으로 추천 | 0:36.333 | 0:41.600 | [PNG](check/scene-02.png) |
| 03 | 한 줄 코드 재실행 | 1:17.933 | 0:46.967 | [PNG](check/scene-03.png) |
| 04 | v1.2 준비표 | 2:04.900 | 0:36.900 | [PNG](check/scene-04.png) |
| 05 | 후속 요청 · 이름으로 상세 | 2:41.800 | 0:29.167 | [PNG](check/scene-05.png) |
| 06 | 후속 요청 · 분야 탐색 | 3:10.967 | 0:25.800 | [PNG](check/scene-06.png) |
| 07 | PlayMCP 상세 페이지 확인 | 3:36.767 | 0:15.000 | [PNG](check/scene-07.png) |
| 08 | 시스템 구성과 빌더 화면 | 3:51.767 | 0:35.667 | [PNG](check/scene-08.png) |
| 09 | 재현 안내와 마무리 | 4:27.433 | 0:15.000 | [PNG](check/scene-09.png) |

기존 v1.1 캡처로 자연어 추천과 코드 재실행을 보여 줍니다. 준비표는 v1.2 Playground 캡처입니다. 준비표 실행의 대기 구간은 편집으로 줄였으며 실측 시간은 화면에 표시합니다.

## 업로드 전 확인

- 영상 전체를 재생하고 음량과 자막을 확인하세요. 작은 화면에서도 프로필 코드와 결과 목록이 읽히는지 확인하세요.
- 캡처에 계정 이메일, 키, 토큰이 보이는지 프레임별로 한 번 더 확인하세요.
- 엔딩의 운영 주소와 `docs/test-scenarios.md` 안내가 최종 제출물과 일치하는지 확인하세요.
- 링크 공개로 올린 뒤 로그인 없이 시청되는지 확인하세요.
