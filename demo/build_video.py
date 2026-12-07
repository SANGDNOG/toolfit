#!/usr/bin/env python3
"""Build the Korean ToolFit demo from the supplied still captures."""

import argparse
import base64
import hashlib
import io
import json
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import wave
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


DEMO = Path(__file__).resolve().parent
CAPTURES = DEMO / "captures"
SLIDES = DEMO / "slides"
AUDIO = DEMO / "audio"
CHECK = DEMO / "check"
FONT_DIR = Path.home() / "Library/Fonts"
WIDTH, HEIGHT = 1920, 1080
FPS, SAMPLE_RATE = 30, 48_000
PCM_BYTES_PER_FRAME = SAMPLE_RATE // FPS * 2
BG = "#14191e"
PANEL, OUTLINE = "#202b33", "#364852"
WHITE, MUTED, MINT = "#f1f6f7", "#b5c9cd", "#6df1d4"
ENDPOINT = "https://toolfit-b1d58e.agent.be-myagent.ai/agent/v1/run"
CAPTURE_CSS_SIZE = (1500, 860)
TTS_CACHE = DEMO / "tts-cache"
ELEVEN_KEY_FILE = Path.home() / ".config/toolfit/elevenlabs_key"
SPED_UP: list[str] = []  # shots whose narration had to be sped up to fit
GOOGLE_KEY_FILE = Path.home() / ".config/toolfit/google_tts_key"
GEMINI_KEY_FILE = Path.home() / ".config/toolfit/gemini_api_key"


@dataclass(frozen=True)
class Cue:
    text: str
    read_as: str | None = None


@dataclass(frozen=True)
class Shot:
    path: Path
    hold: float
    cues: tuple[Cue, ...]
    max_seconds: float | None = None
    crop: tuple[int, int, int, int] | None = None
    badge: str | None = None


@dataclass(frozen=True)
class Scene:
    title: str
    shots: tuple[Shot, ...]
    check_stem: str


def run(*args: str, data: bytes | None = None, capture: bool = False) -> bytes:
    result = subprocess.run(args, input=data, stdout=subprocess.PIPE if capture else None, check=True)
    return result.stdout if capture else b""


def font(size: int, weight: str = "Regular") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / f"NanumGothic-{weight}.ttf"), size)


def title(draw: ImageDraw.ImageDraw, label: str, heading: str) -> None:
    draw.rectangle((108, 98, 174, 104), fill=MINT)
    draw.text((196, 84), label, font=font(36, "Bold"), fill=MINT)
    draw.text((108, 188), heading, font=font(85, "ExtraBold"), fill=WHITE)


def panel(draw: ImageDraw.ImageDraw, bounds: tuple[int, int, int, int]) -> None:
    draw.rounded_rectangle(bounds, 22, fill=PANEL, outline=OUTLINE, width=2)


def slide_canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    canvas = Image.new("RGB", (WIDTH, HEIGHT), BG)
    return canvas, ImageDraw.Draw(canvas)


def build_slides() -> None:
    canvas, draw = slide_canvas()
    title(draw, "2026 비 마이 에이전트 공모전", "툴핏 ToolFit")
    draw.text((110, 337), "대학생·취업준비생을 위한 PlayMCP 도구함 추천", font=font(50, "Bold"), fill=WHITE)
    draw.text((110, 420), "상황 문장 한 번으로, 지금 쓸 도구와 사용 예시까지", font=font(41), fill=MUTED)
    panel(draw, (110, 558, 1320, 791))
    draw.text((154, 596), "5가지 상황 질문", font=font(53, "ExtraBold"), fill=MINT)
    draw.text((154, 687), "상황에 맞는 PlayMCP 서버 최대 10개(기본 6개)와 추천 이유", font=font(39), fill=WHITE)
    canvas.save(SLIDES / "s1-title.png")

    canvas, draw = slide_canvas()
    title(draw, "PlayMCP 공개 목록", "내 상황에는 어떤 도구가 맞을까?")
    for bounds, number, label in (
        ((108, 338, 896, 711), "516개", "등록·승인된 MCP 서버"),
        ((928, 338, 1812, 711), "347개 · 67.2%", "최근 한 달 호출 0회"),
    ):
        panel(draw, bounds)
        x, y = bounds[:2]
        draw.text((x + 43, y + 76), number, font=font(91, "ExtraBold"), fill=MINT)
        draw.text((x + 46, y + 240), label, font=font(43, "Bold"), fill=WHITE)
    draw.text((110, 777), "출처  2026년 12월 4일 PlayMCP 공개 목록 스냅숏", font=font(31), fill=MUTED)
    canvas.save(SLIDES / "s1-problem.png")

    canvas, draw = slide_canvas()
    title(draw, "재현성 확인", "같은 코드·개수, 같은 추천 순서")
    panel(draw, (108, 343, 1812, 546))
    draw.text((150, 382), "한 줄 코드", font=font(34, "Bold"), fill=MUTED)
    draw.text((150, 447), "1a 2ab 3d 4ad 6a", font=font(52, "ExtraBold"), fill=WHITE)
    draw.text((820, 382), "응답의 정규 프로필 코드", font=font(34, "Bold"), fill=MUTED)
    draw.text((820, 447), "q1a.q2ab.q3d.q4ad.q6a", font=font(47, "Bold"), fill=WHITE)
    draw.text((113, 628), "v1.1 운영 점검 8회 / 8회 일치", font=font(70, "ExtraBold"), fill=MINT)
    draw.text((118, 755), "코드 시나리오와 분야 탐색에서 서버 이름과 순서 대조", font=font(38), fill=MUTED)
    canvas.save(SLIDES / "s3-repeat.png")

    canvas, draw = slide_canvas()
    title(draw, "시스템 구성 · v1.2", "상황 해석에서 도구함 추천까지")
    blocks = [
        ("사용자", "상황 문장\n또는 한 줄 코드"),
        ("빌더 에이전트", "Sonnet 5.5\n선택지 해석"),
        ("툴핏 MCP 서버", "도구 4개\n두 단계 추천 계산"),
        ("고정 데이터", "서버 516개 고정 목록\n5문항 · 14태그"),
    ]
    for index, (label, body) in enumerate(blocks):
        x = 108 + index * 442
        panel(draw, (x, 357, x + 378, 640))
        draw.text((x + 28, 402), label, font=font(41, "ExtraBold"), fill=MINT)
        draw.multiline_text((x + 28, 493), body, font=font(36), spacing=14, fill=WHITE)
        if index < len(blocks) - 1:
            draw.line((x + 385, 498, x + 429, 498), fill=MINT, width=4)
            draw.line((x + 416, 485, x + 430, 498, x + 416, 511), fill=MINT, width=4)
    draw.text((110, 708), "get_questions   ·   recommend_toolbox   ·   explain_tool   ·   find_tools",
              font=font(32, "Bold"), fill=MUTED)
    draw.text((110, 795), "준비표  ·  에이전트가 추천 목록의 예문으로 두 단계 정리",
              font=font(39, "Bold"), fill=MINT)
    canvas.save(SLIDES / "s6-architecture.png")

    canvas, draw = slide_canvas()
    title(draw, "직접 재현하기", "툴핏 ToolFit")
    draw.text((110, 315), "대학생·취업준비생을 위한 PlayMCP 도구함 추천", font=font(46, "Bold"), fill=WHITE)
    panel(draw, (108, 437, 1812, 795))
    draw.text((151, 485), "운영 엔드포인트 · v1.2", font=font(38, "Bold"), fill=MINT)
    draw.text((151, 566), ENDPOINT, font=font(39, "Bold"), fill=WHITE)
    draw.text((151, 688), "호출 방법과 시나리오   기획서 · 재생 페이지", font=font(35), fill=MUTED)
    canvas.save(SLIDES / "s7-closing.png")


def elapsed(prefix: str) -> str:
    result = (CAPTURES / f"{prefix}_result.txt").read_text(encoding="utf-8")
    match = re.search(r"완료\s*·\s*([0-9]+(?:\.[0-9]+)?)초 소요", result)
    if match is None:
        raise ValueError(f"소요 시간 누락: {prefix}_result.txt")
    return match[1]


def shot(
    name: str,
    hold: float,
    *cues: str | Cue,
    crop: tuple[int, int, int, int] | None = None,
    badge: str | None = None,
) -> Shot:
    path = SLIDES / name[1:] if name.startswith("+") else CAPTURES / name
    return Shot(path, hold, tuple(cue if isinstance(cue, Cue) else Cue(cue) for cue in cues), crop=crop, badge=badge)


def result_shots(prefix: str, hold: float, *texts: str | Cue, first_badge: str | None = None) -> tuple[Shot, ...]:
    paths = sorted(CAPTURES.glob(f"{prefix}_3_result_*.png"))
    return tuple(
        Shot(path, hold, (text if isinstance(text, Cue) else Cue(text),), 5, badge=first_badge if index == 0 else None)
        for index, (path, text) in enumerate(zip(paths, texts, strict=True))
    )


def ko_seconds(value: str) -> str:
    """Read a short decimal such as '10.9' the Korean way: '십 점 구'."""
    digits = "영일이삼사오육칠팔구"
    whole, _, fraction = value.partition(".")
    tens, ones = divmod(int(whole), 10)
    spoken = ("" if tens == 0 else ("" if tens == 1 else digits[tens]) + "십") + ("" if ones == 0 else digits[ones])
    spoken = spoken or "영"
    if fraction and fraction.strip("0"):
        spoken += " 점 " + " ".join(digits[int(d)] for d in fraction.rstrip("0"))
    return spoken


def timed(text: str, value: str) -> Cue:
    """Subtitle with the measured seconds; speech reads the number in Korean."""
    return Cue(text.format(t=f"{value}초"), text.format(t=f"{ko_seconds(value)} 초"))


def timeline() -> tuple[Scene, ...]:
    nl, code, saramin, housing = map(elapsed, ("s2_nl", "s3_code", "s4a_saramin", "s4b_housing"))
    plan = elapsed("s7_plan")
    return (
        Scene("PlayMCP 탐색 문제", (
            shot("+s1-title.png", 7.5, "툴핏입니다. 대학생과 취업준비생의 상황을 듣고 PlayMCP 도구함을 추천합니다."),
            shot("s1_playmcp_home.png", 8.0, "카카오 PlayMCP에 공개된 서버는 공부와 취업, 생활에 필요한 다양한 일을 돕습니다."),
            shot("s1_playmcp_list.png", 8.0, "목록에는 이름과 설명이 보입니다. 처음 접한 사람은 무엇부터 찾아야 할지 막막할 수 있습니다."),
            shot("+s1-problem.png", 11.5, Cue("공개된 516개 중 최근 한 달 동안 호출이 없었던 서버는 347개, 67.2퍼센트였습니다.",
                 "공개된 오백십육 개 중 최근 한 달 동안 호출이 없었던 서버는 삼백사십칠 개, 육십칠 점 이 퍼센트였습니다."),
                 "툴핏은 다섯 가지 상황 질문으로 내 상황에 맞는 도구를 추천합니다."),
        ), "s1-problem"),
        Scene("자연어 한 번으로 추천", (
            shot("s2_nl_1_input.png", 8.5,
                 Cue("v1.1 화면에서 4학년 학생이 자소서와 면접, 팀플에 쓸 도구를 요청합니다.",
                     "버전 일 점 일 화면에서 사 학년 학생이 자소서와 면접, 팀플에 쓸 도구를 요청합니다.")),
            shot("s2_nl_2_running.png", float(nl), "다섯 질문의 답을 추론해 추천 도구를 호출합니다.",
                 timed("이 화면에서는 {t}가 걸렸습니다.", nl)),
            *result_shots("s2_nl", 3.6,
                 "응답 상단에 추론한 답과 정규 프로필 코드가 나옵니다.",
                 "첫 추천은 자기소개서 문장을 다듬는 도구입니다.",
                 "사람인 채용 검색과 기업 분석 도구가 이어집니다.",
                 "생활 계산과 할 일 관리 도구도 포함합니다.",
                 "항목마다 추천 이유와 따라 쓸 문구가 나옵니다.",
                 "여섯 도구 모두 별도 연동 인증이 없습니다."),
        ), "s2_nl_3_result_01"),
        Scene("한 줄 코드 재실행", (
            shot("s3_code_1_input.png", 9.5, "추론한 코드를 다시 보냅니다. 개수를 정했다면 함께 적습니다.",
                 Cue("이번에는 1a 2ab 3d 4ad 6a, 이 한 줄만 입력합니다.",
                     "이번에는 일 에이, 이 에이비, 삼 디, 사 에이디, 육 에이. 이 한 줄만 입력합니다.")),
            shot("s3_code_2_running.png", float(code), timed("코드 실행에 {t}가 걸렸습니다.", code)),
            *result_shots("s3_code", 3.6,
                 "자연어 입력 때와 같은 정규 코드가 표시됩니다.",
                 "상위 목록에 문장 다듬기와 사람인이 다시 나옵니다.",
                 "기업 분석, 생활 계산, 할 일 도구 순서도 같습니다.",
                 "여섯 번째 공공기관 채용 도구까지 순서가 같습니다."),
            shot("+s3-repeat.png", 10.0, "이름과 순서, 링크가 앞선 결과와 같습니다.",
                 Cue("v1.1에서도 네 사례를 두 번씩 실행해 이름과 순서가 같았습니다.",
                     "버전 일 점 일에서도 네 사례를 두 번씩 실행해 이름과 순서가 같았습니다.")),
        ), "s3-repeat"),
        Scene("v1.2 준비표", (
            shot("s7_plan_1_input.png", 6.0, "금요일까지 서울 신입 공고를 찾고 상장기업 공시도 보고 싶다고 입력합니다."),
            shot("s7_plan_2_running.png", 4.5, timed("플레이그라운드에서는 {t}가 걸렸습니다.", plan),
                 badge=f"Playground 실측 {plan}초 · 대기 구간 단축"),
            shot("s7_plan_3_result_01.png", 3.2, Cue("제출판 v1.2의 준비표입니다.", "제출판 버전 일 점 이의 준비표입니다.")),
            shot("s7_plan_3_result_02.png", 3.2, "먼저 추천 목록과 사용 예문을 보여 줍니다."),
            shot("s7_plan_3_result_03.png", 3.2, "각 목표에 맞는 예문을 하나씩 고릅니다."),
            shot("s7_plan_3_result_04.png", 3.8, "두 목표에 맞는 예문이 있으면 준비표를 붙입니다."),
            shot("s7_plan_3_result_05.png", 13.0,
                 "사람인은 채용 공고, 오픈다트는 재무 추이 예시입니다. 직무와 회사는 바꿔 말할 수 있습니다.",
                 "기한은 사용자가 말한 ‘금요일까지’ 그대로입니다.",
                 crop=(906, 542, 1422, 746), badge=f"Playground 실측 {plan}초"),
        ), "s7_plan_3_result_05"),
        Scene("후속 요청 · 이름으로 상세", (
            shot("s4a_saramin_1_input.png", 5.7, "추천 목록에서 궁금한 도구가 있으면 이름으로 묻습니다."),
            shot("s4a_saramin_2_running.png", float(saramin), Cue(f"‘사람인 자세히 알려줘’에 {saramin}초 만에 응답했습니다.",
                 f"사람인 자세히 알려줘. {ko_seconds(saramin)} 초 만에 응답했습니다.")),
            *result_shots("s4a_saramin", 3.7,
                 "서버 아이디와 링크, 인증 방식을 확인할 수 있습니다.",
                 "직무와 지역에 맞는 채용 공고를 찾습니다.",
                 "제공 도구는 여덟 가지입니다.",
                 "바로 써 볼 수 있는 질문 예시도 있습니다.",
                 first_badge="별도 MCP 인증 없음 · 도구함 담기는 카카오 로그인 필요"),
        ), "s4a_saramin_3_result_01"),
        Scene("후속 요청 · 분야 탐색", (
            shot("s4b_housing_1_input.png", 5.7, Cue("이번에는 ‘자취·주거 쪽 도구 더 보여줘’라고 입력합니다.",
                 "이번에는 자취, 주거 쪽 도구 더 보여 줘, 라고 입력합니다.")),
            shot("s4b_housing_2_running.png", float(housing), timed("이 화면에서는 {t}가 걸렸습니다.", housing)),
            *result_shots("s4b_housing", 3.7,
                 "매물 검색과 청년 지원 정보가 나옵니다.",
                 "계약 계산과 전세 안심 확인 도구도 보입니다.",
                 "이번 실행에서는 다섯 개가 나왔습니다."),
        ), "s4b_housing_3_result_01"),
        Scene("PlayMCP 상세 페이지 확인", (
            shot("s5_playmcp_119.png", 15.0,
                 "추천에서 제공한 사람인 링크를 열면 PlayMCP의 실제 서버 상세 페이지로 연결됩니다.",
                 Cue("도구함에 담고 AI 채팅에서 쓰려면 카카오 계정으로 로그인합니다.",
                     "도구함에 담고 에이아이 채팅에서 쓰려면 카카오 계정으로 로그인합니다.")),
        ), "s5_playmcp_119"),
        Scene("시스템 구성과 빌더 화면", (
            shot("+s6-architecture.png", 14.5,
                 Cue("빌더의 소넷 5.5가 요청을 해석하고 툴핏 서버를 호출합니다.",
                     "빌더의 소넷 오 점 오가 요청을 해석하고 툴핏 서버를 호출합니다."),
                 Cue("서버 516개와 질문 5개, 태그 14개로 추천 순서를 정합니다.",
                     "서버 오백십육 개와 질문 다섯 개, 태그 열네 개로 추천 순서를 정합니다.")),
            shot("s6_builder_flow.png", 7.5, "빌더 흐름에는 채팅 입력, 에이전트, 채팅 출력이 있고 에이전트에 툴핏 도구를 연결합니다."),
            shot("s6_mcp_server.png", 7.5, "원격 MCP 서버의 네 도구가 질문 조회와 추천, 상세 조회, 분야 탐색을 맡습니다."),
            shot("s6_releases.png", 6.0, Cue("빌더에서 제출판 v1.2가 운영 중입니다.", "빌더에서 제출판 버전 일 점 이가 운영 중입니다.")),
        ), "s6-architecture"),
        Scene("재현 안내와 마무리", (
            shot("+s7-closing.png", 15.0,
                 "화면의 운영 주소에 기획서의 호출 방법대로 입력을 보냅니다.",
                 "대학생과 취업준비생을 위한 도구함 추천, 툴핏이었습니다."),
        ), "s7-closing"),
    )


@dataclass(frozen=True)
class Voice:
    engine: str  # "say", "elevenlabs", "google" or "gemini"
    name: str  # macOS voice name, ElevenLabs voice id, or Google voice name
    model: str = ""
    label: str = ""


def choose_voice() -> Voice:
    voices = run("say", "-v", "?", capture=True).decode()
    korean = [line.split("ko_KR", 1)[0].strip() for line in voices.splitlines() if "ko_KR" in line]
    if not korean:
        raise RuntimeError("macOS 설정에서 한국어 음성을 추가하세요.")
    if any(name.startswith("Yuna") for name in korean):
        return Voice("say", "Yuna", label="Yuna")
    name = next((name for name in korean if name.startswith("Flo")), korean[0])
    return Voice("say", name, label=name)


def spoken_text(cue: Cue) -> str:
    return cue.read_as or cue.text.replace("PlayMCP", "플레이 엠씨피").replace("MCP", "엠씨피")


def eleven_audio(text: str, voice: Voice) -> Path:
    """Return the cached ElevenLabs MP3 for this text, fetching it once if missing."""
    settings = {"stability": 0.5, "similarity_boost": 0.75}
    digest = hashlib.sha256(json.dumps([voice.model, voice.name, settings, text], ensure_ascii=False).encode()).hexdigest()
    path = TTS_CACHE / f"{digest[:24]}.mp3"
    if path.exists():
        return path
    key = ELEVEN_KEY_FILE.read_text().strip()
    request = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice.name}?output_format=mp3_44100_128",
        data=json.dumps({"text": text, "model_id": voice.model, "voice_settings": settings}).encode(),
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        audio = response.read()
    TTS_CACHE.mkdir(exist_ok=True)
    path.write_bytes(audio)
    return path


def google_audio(text: str, voice: Voice) -> Path:
    """Return the cached Google Cloud TTS WAV for this text, fetching it once if missing."""
    body = {"input": {"text": text}, "voice": {"languageCode": "ko-KR", "name": voice.name},
            "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": SAMPLE_RATE}}
    digest = hashlib.sha256(json.dumps(["google", body], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    path = TTS_CACHE / f"g-{digest[:24]}.wav"
    if path.exists():
        return path
    key = GOOGLE_KEY_FILE.read_text().strip()
    request = urllib.request.Request(
        "https://texttospeech.googleapis.com/v1/text:synthesize",
        data=json.dumps(body).encode(),
        headers={"X-Goog-Api-Key": key, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        audio = base64.b64decode(json.loads(response.read())["audioContent"])
    TTS_CACHE.mkdir(exist_ok=True)
    path.write_bytes(audio)
    return path


def gemini_body(text: str, voice: Voice) -> dict:
    return {"contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice.name}}}}}


def gemini_cache_path(text: str, voice: Voice) -> Path:
    digest = hashlib.sha256(json.dumps(["gemini", voice.model, gemini_body(text, voice)], ensure_ascii=False,
                                       sort_keys=True).encode()).hexdigest()
    return TTS_CACHE / f"m-{digest[:24]}.wav"


def gemini_audio(text: str, voice: Voice) -> Path:
    """Return the cached Gemini TTS WAV for this text, fetching it once if missing."""
    path = gemini_cache_path(text, voice)
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(gemini_request(text, voice))
    return path


def gemini_request(text: str, voice: Voice) -> bytes:
    """One Gemini TTS call; returns WAV bytes (24 kHz, 16-bit, mono)."""
    body = gemini_body(text, voice)
    key = GEMINI_KEY_FILE.read_text().strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{voice.model}:generateContent"
    for attempt in range(8):
        request = urllib.request.Request(url, data=json.dumps(body).encode(),
                                         headers={"x-goog-api-key": key, "Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                part = json.loads(response.read())["candidates"][0]["content"]["parts"][0]["inlineData"]
            break
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")
            if error.code not in (429, 500, 503) or attempt == 7 or "per day" in detail:
                raise RuntimeError(f"Gemini TTS HTTP {error.code}: {detail[:400]}") from None
            wait = 20 * (attempt + 1)
            print(f"  Gemini TTS {error.code}, {wait}초 뒤 다시 시도", flush=True)
            time.sleep(wait)
    audio = base64.b64decode(part["data"])
    if audio[:4] != b"RIFF":  # raw 24 kHz 16-bit mono PCM
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as out:
            out.setparams((1, 2, 24_000, 0, "NONE", "not compressed"))
            out.writeframes(audio)
        audio = buffer.getvalue()
    return audio


def silences(path: Path) -> list[tuple[float, float]]:
    log = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "silencedetect=noise=-38dB:d=0.12",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", log)]
    return list(zip(starts, ends))


def split_scene_audio(audio: bytes, texts: list[str], scratch: Path) -> list[bytes]:
    """Cut one scene recording into one WAV per sentence at the longest pauses, then sanity-check the lengths."""
    source = scratch / "scene.wav"
    source.write_bytes(audio)
    with wave.open(str(source)) as reader:
        rate, frames = reader.getframerate(), reader.readframes(reader.getnframes())
    total = len(frames) / 2 / rate
    gaps = silences(source)
    inner = [(a, b) for a, b in gaps if a > 0.05 and b < total - 0.05]
    cuts = sorted(sorted(inner, key=lambda gap: gap[1] - gap[0], reverse=True)[:len(texts) - 1])
    if len(cuts) != len(texts) - 1:
        raise ValueError(f"문장 사이 쉼을 {len(texts) - 1}개 찾지 못했습니다(찾은 쉼 {len(inner)}개).")
    head = next((b for a, b in gaps if a <= 0.05), 0.0)
    tail = next((a for a, b in gaps if b >= total - 0.05), total)
    bounds = [max(0.0, head - 0.05)] + [x for a, b in cuts for x in (a + 0.08, b - 0.05)] + [min(total, tail + 0.08)]
    pieces = [(bounds[2 * i], bounds[2 * i + 1]) for i in range(len(texts))]
    spoken = [end - start for start, end in pieces]
    for text, seconds in zip(texts, spoken, strict=True):
        share, expected = seconds / sum(spoken), len(text) / sum(map(len, texts))
        if not 0.5 <= share / expected <= 2.0:
            raise ValueError(f"잘린 길이가 문장 길이와 맞지 않습니다: {text[:20]}… ({seconds:.1f}초)")
    out = []
    for start, end in pieces:
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as writer:
            writer.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            writer.writeframes(frames[int(start * rate) * 2:int(end * rate) * 2])
        out.append(buffer.getvalue())
    return out


def prefetch_gemini(scenes: tuple[Scene, ...], voice: Voice, scratch: Path) -> None:
    """Fetch narration one scene per request (free tier allows few requests a day) and cache each sentence."""
    for scene in scenes:
        texts = [spoken_text(cue) for item in scene.shots for cue in item.cues]
        if all(gemini_cache_path(text, voice).exists() for text in texts):
            continue
        audio = gemini_request("\n\n".join(texts), voice)
        (scratch / f"scene-{scene.check_stem}.wav").write_bytes(audio)
        TTS_CACHE.mkdir(exist_ok=True)
        for text, piece in zip(texts, split_scene_audio(audio, texts, scratch), strict=True):
            gemini_cache_path(text, voice).write_bytes(piece)
        print(f"  음성 받음: {scene.title} ({len(texts)}문장)", flush=True)


def speech(cue: Cue, voice: Voice, level: int, scratch: Path) -> bytes:
    """PCM for one cue. Higher levels speak faster so the cue fits its shot."""
    text = spoken_text(cue)
    if voice.engine == "say":
        source = scratch / "cue.aiff"
        run("say", "-v", voice.name, "-r", str(155 + 12 * level), "-o", str(source), text)
        tempo = []
    else:
        source = {"elevenlabs": eleven_audio, "google": google_audio, "gemini": gemini_audio}[voice.engine](text, voice)
        tempo = ["-af", f"atempo={1 + 0.05 * level:.2f}"] if level else []
    return run("ffmpeg", "-v", "error", "-i", str(source), *tempo, "-ar", str(SAMPLE_RATE), "-ac", "1", "-f", "s16le", "-",
               capture=True)


def lines_for(text: str, typeface: ImageFont.FreeTypeFont) -> list[str]:
    lines: list[str] = []
    line = ""
    for word in text.split():
        merged = f"{line} {word}" if line else word
        if line and typeface.getlength(merged) > 1560:
            lines.append(line)
            line = word
        else:
            line = merged
    lines.append(line)
    if len(lines) > 2 or any(typeface.getlength(line) > 1560 for line in lines):
        raise ValueError(f"자막 길이 초과: {text}")
    return lines


def composite(item: Shot, lines: list[str], destination: Path) -> None:
    with Image.open(item.path) as source:
        if item.path.parent == SLIDES:
            frame = source.convert("RGBA")
        else:
            picture = source.convert("RGB")
            if item.crop:
                scale_x = picture.width / CAPTURE_CSS_SIZE[0]
                scale_y = picture.height / CAPTURE_CSS_SIZE[1]
                left, top, right, bottom = item.crop
                picture = picture.crop((round(left * scale_x), round(top * scale_y),
                                        round(right * scale_x), round(bottom * scale_y)))
            bounds = (1760, 760) if item.crop else (1888, 936)
            resized = ImageOps.contain(picture, bounds, Image.Resampling.LANCZOS)
            frame = Image.new("RGBA", (WIDTH, HEIGHT), BG)
            frame.paste(resized, ((WIDTH - resized.width) // 2, (952 - resized.height) // 2))
    if item.badge:
        draw = ImageDraw.Draw(frame)
        badge_font = font(33, "Bold")
        width = round(badge_font.getlength(item.badge))
        left = 80 if item.crop else 155
        draw.rounded_rectangle((left, 49, left + width + 48, 109), 12, fill=BG, outline=OUTLINE, width=2)
        draw.text((left + 24, 63), item.badge, font=badge_font, fill=MINT)
    subtitle = Image.new("RGBA", frame.size)
    draw = ImageDraw.Draw(subtitle)
    caption_font = font(44, "Bold")
    widths = [caption_font.getlength(line) for line in lines]
    box_width = round(max(widths)) + 80
    top = 1031 - 53 * len(lines)
    draw.rounded_rectangle(((WIDTH - box_width) // 2, top - 10, (WIDTH + box_width) // 2, 1044), 13, fill=(0, 0, 0, 210))
    for index, line in enumerate(lines):
        draw.text((WIDTH / 2, top + 53 * index), line, font=caption_font, fill="white", anchor="mt")
    Image.alpha_composite(frame, subtitle).convert("RGB").save(destination)


def stamp(frames: int, srt: bool = False) -> str:
    milliseconds = round(frames * 1000 / FPS)
    minutes, rest = divmod(milliseconds, 60_000)
    seconds, millis = divmod(rest, 1000)
    if srt:
        return f"{minutes // 60:02d}:{minutes % 60:02d}:{seconds:02d},{millis:03d}"
    return f"{minutes}:{seconds:02d}.{millis:03d}"


def narrate_shot(item: Shot, voice: Voice, scratch: Path) -> tuple[list[bytes], list[int]]:
    level = 0
    while True:
        spoken = [speech(cue, voice, level, scratch) for cue in item.cues]
        required = [(len(pcm) + PCM_BYTES_PER_FRAME - 1) // PCM_BYTES_PER_FRAME + 7 for pcm in spoken]
        frames = max(round(item.hold * FPS), sum(required))
        if item.max_seconds is None or frames <= round(item.max_seconds * FPS):
            break
        level += 1
        SPED_UP.append(item.path.name)
        if level > 5:
            raise ValueError(f"결과 캡처에 내레이션이 맞지 않습니다: {item.path.name}")
    idle = frames - sum(required)
    quotient, remainder = divmod(idle, len(required))
    durations = [count + quotient + (index < remainder) for index, count in enumerate(required)]
    return spoken, durations


def ffprobe(path: Path) -> dict:
    return json.loads(run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path), capture=True))


def write_readme(voice: Voice, starts: list[tuple[str, int, int, str]], frames: int, video: Path) -> None:
    rows = "\n".join(
        f"| {index:02d} | {title_} | {stamp(start)} | {stamp(end - start)} | [PNG](check/scene-{index:02d}.png) |"
        for index, (title_, start, end, _) in enumerate(starts, 1)
    )
    times = ", ".join(f"{name} {elapsed(prefix)}초" for name, prefix in (
        ("자연어 추천", "s2_nl"), ("코드 재실행", "s3_code"), ("준비표", "s7_plan"),
        ("사람인 상세", "s4a_saramin"), ("주거 탐색", "s4b_housing"),
    ))
    (DEMO / "README.md").write_text(f"""# 툴핏 시연 영상 초안

`toolfit-demo.mp4`는 {stamp(frames)} 길이의 1920×1080 영상입니다. H.264, yuv420p, 30 fps와 AAC 음성을 사용합니다. 파일 크기는 {video.stat().st_size:,}바이트입니다. {narration_note(voice)}

## 다시 만들기

macOS에서 `uv`, `ffmpeg`, `ffprobe`를 설치하고 `~/Library/Fonts`에 나눔고딕 Regular, Bold, ExtraBold를 두세요. 저장소 루트에서 실행하세요.

```sh
uv run --no-project --with pillow python demo/build_video.py {build_args(voice)}
```

클라우드 음성은 문장별로 `demo/tts-cache/`에 저장되어 있어, 대본을 바꾸지 않으면 키 없이 다시 만들 수 있습니다. 바뀐 문장만 새로 받으며, 이때 키는 `~/.config/toolfit/gemini_api_key`(Gemini), `~/.config/toolfit/google_tts_key`(Google Cloud) 또는 `~/.config/toolfit/elevenlabs_key`(ElevenLabs)에서 읽습니다.

스크립트는 `demo/captures`의 PNG와 결과 텍스트를 읽고 `slides/`, `audio/`, `check/`, SRT와 MP4를 다시 만듭니다. 화면에 표시한 실측값은 {times}입니다. 시작 시각과 길이는 실제 음성에 맞춰 계산합니다.

## 장면 시작 시각

| 장면 | 내용 | 시작 | 길이 | 검수 프레임 |
| --- | --- | --- | --- | --- |
{rows}

기존 v1.1 캡처로 자연어 추천과 코드 재실행을 보여 줍니다. 준비표는 v1.2 Playground 캡처입니다. 준비표 실행의 대기 구간은 편집으로 줄였으며 실측 시간은 화면에 표시합니다.

## 업로드 전 확인

- 영상 전체를 재생하고 음량과 자막을 확인하세요. 작은 화면에서도 프로필 코드와 결과 목록이 읽히는지 확인하세요.
- 캡처에 계정 이메일, 키, 토큰이 보이는지 프레임별로 한 번 더 확인하세요.
- 엔딩의 운영 주소와 `docs/test-scenarios.md` 안내가 최종 제출물과 일치하는지 확인하세요.
- 링크 공개로 올린 뒤 로그인 없이 시청되는지 확인하세요.
""", encoding="utf-8")


def narration_note(voice: Voice) -> str:
    if voice.engine == "say":
        return f"macOS `say`의 **{voice.label}** 목소리로 내레이션을 만들었습니다."
    source = {
        "elevenlabs": f"ElevenLabs `{voice.model}` 모델의 **{voice.label}** 목소리(voice id `{voice.name}`)",
        "google": f"Google Cloud Text-to-Speech의 **{voice.name}** 목소리",
        "gemini": f"Google Gemini API `{voice.model}` 모델의 **{voice.name}** 목소리",
    }[voice.engine]
    if voice.engine != "say" and SPED_UP:
        return f"내레이션은 {source}로 만들었습니다. 장면에 맞추려고 {len(set(SPED_UP))}개 화면의 문장을 ffmpeg `atempo`로 빠르게 했습니다."
    return f"내레이션은 {source}로 만들었고, 속도는 바꾸지 않았습니다."


def build_args(voice: Voice) -> str:
    if voice.engine == "say":
        return ""
    if voice.engine == "google":
        return f"--tts google --voice-id {voice.name}"
    if voice.engine == "gemini":
        return f"--tts gemini --voice-id {voice.name} --model {voice.model}"
    return f"--tts elevenlabs --voice-id {voice.name} --model {voice.model} --voice-label '{voice.label}'"


def parse_voice() -> Voice:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tts", choices=("say", "elevenlabs", "google", "gemini"), default="say")
    parser.add_argument("--voice-id")
    parser.add_argument("--model", default="eleven_multilingual_v2")
    parser.add_argument("--voice-label", default="")
    args = parser.parse_args()
    if args.tts == "say":
        return choose_voice()
    if not args.voice_id:
        parser.error(f"--tts {args.tts}에는 --voice-id가 필요합니다.")
    if args.tts == "google":
        return Voice("google", args.voice_id, label=args.voice_label or args.voice_id)
    if args.tts == "gemini":
        model = args.model if args.model != "eleven_multilingual_v2" else "gemini-3.8-flash-tts"
        return Voice("gemini", args.voice_id, model, args.voice_label or args.voice_id)
    return Voice("elevenlabs", args.voice_id, args.model, args.voice_label or args.voice_id)


def build() -> None:
    voice = parse_voice()
    for directory in (SLIDES, AUDIO, CHECK):
        directory.mkdir(exist_ok=True)
    build_slides()
    current = 0
    cues: list[str] = []
    concat = ["ffconcat version 1.0"]
    starts = []
    all_pcm = bytearray()
    typeface = font(44, "Bold")
    with tempfile.TemporaryDirectory(prefix="render-", dir=DEMO) as temp:
        scratch = Path(temp)
        if voice.engine == "gemini":
            prefetch_gemini(timeline(), voice, scratch)
        for index, scene in enumerate(timeline(), 1):
            show_from = current
            check_at = None
            scene_pcm = bytearray()
            for item in scene.shots:
                spoken, durations = narrate_shot(item, voice, scratch)
                if item.path.stem == scene.check_stem:
                    check_at = current + min(FPS, durations[0] // 2)
                for cue, pcm, duration in zip(item.cues, spoken, durations, strict=True):
                    name = f"cue-{len(cues):03d}.png"
                    text = lines_for(cue.text, typeface)
                    composite(item, text, scratch / name)
                    concat.extend((f"file {name}", "option framerate 30", f"duration {duration / FPS:.9f}"))
                    end = current + duration
                    cues.append(f"{len(cues)+1}\n{stamp(current, True)} --> {stamp(end, True)}\n" + "\n".join(text))
                    scene_pcm.extend(pcm.ljust(duration * PCM_BYTES_PER_FRAME, b"\0"))
                    current = end
            assert check_at is not None
            starts.append((scene.title, show_from, current, str(check_at / FPS)))
            all_pcm.extend(scene_pcm)
            run("ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", "-",
                "-c:a", "pcm_s16be", str(AUDIO / f"scene-{index:02d}.aiff"), data=scene_pcm)
            print(f"{index:02d} {stamp(show_from)} ~ {stamp(current)} {scene.title}", flush=True)

        if not 4 * 60 * FPS <= current < 5 * 60 * FPS:
            raise ValueError(f"영상 길이가 목표 범위를 벗어났습니다: {stamp(current)}")
        concat.extend((f"file {name}", "option framerate 30"))
        playlist = scratch / "frames.ffconcat"
        playlist.write_text("\n".join(concat) + "\n", encoding="utf-8")
        sound = scratch / "narration.wav"
        with wave.open(str(sound), "wb") as audio:
            audio.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            audio.writeframes(all_pcm)

        video = DEMO / "toolfit-demo.mp4"
        run("ffmpeg", "-hide_banner", "-loglevel", "warning", "-y", "-f", "concat", "-safe", "0", "-i", str(playlist),
            "-i", str(sound), "-map", "0:v:0", "-map", "1:a:0", "-frames:v", str(current), "-vf", "fps=30",
            "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "18", "-pix_fmt", "yuv420p",
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "128k", "-ar", str(SAMPLE_RATE),
            "-movflags", "+faststart", str(video))
        (DEMO / "toolfit-demo.srt").write_text("\n\n".join(cues) + "\n", encoding="utf-8")
        for index, (_, _, _, position) in enumerate(starts, 1):
            run("ffmpeg", "-v", "error", "-y", "-ss", position, "-i", str(video), "-frames:v", "1",
                str(CHECK / f"scene-{index:02d}.png"))

    probe = ffprobe(video)
    picture, sound = probe["streams"]
    assert (picture["codec_name"], picture["pix_fmt"], picture["width"], picture["height"], picture["r_frame_rate"]) == (
        "h264", "yuv420p", WIDTH, HEIGHT, "30/1"
    )
    assert sound["codec_name"] == "aac" and float(probe["format"]["duration"]) < 300
    write_readme(voice, starts, current, video)
    print(f"{video.name} | {probe['format']['duration']}초 | {video.stat().st_size:,} bytes | {voice.label}")


if __name__ == "__main__":
    build()
