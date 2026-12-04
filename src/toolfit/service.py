import re
from typing import Any

from .models import MAX_LOOKUP_LENGTH, Catalog, Choice, InputError, Server, Tag, validate_answers, validate_text_length
from .profile import decode_profile, encode_profile
from .ranking import rank_servers, top_needed_tags


_MISSING = object()
_GUIDE = "추천 목록의 링크에서 각 PlayMCP 서버를 열고 내 도구함에 추가하세요."


def _limit(value: object, name: str, minimum: int) -> int:
    if type(value) is not int or not minimum <= value <= 10:
        raise InputError(f"{name} 값은 {minimum}~10 범위의 정수로 입력하세요.")
    return value


def _server_link(server: Server) -> str:
    return f"https://playmcp.kakao.com/mcp/{server.id}"


def _ranked_server(
    rank: int, server: Server, matched_tags: list[str], reason: str, starter_messages: tuple[str, ...]
) -> dict[str, Any]:
    return {
        "rank": rank,
        "id": server.id,
        "name": server.name,
        "url": _server_link(server),
        "matched_tags": matched_tags,
        "reason": reason,
        "auth": server.auth,
        "monthly_tool_call_count": server.monthly,
        "starter_messages": list(starter_messages),
    }


def _tag(tag: Tag) -> dict[str, str]:
    return {"id": tag.id, "label": tag.label}


def get_questions(catalog: Catalog) -> dict[str, Any]:
    return {
        "instructions": (
            "질문 번호 뒤에 고른 선택지 문자를 붙여 한 줄로 답하세요. 예: 1a 2bc 3a. "
            "여러 개를 고른 질문은 2bc처럼 붙여 적고, 답하기 어려운 질문은 건너뛰세요."
        ),
        "questions": [
            {
                "id": question.id,
                "text": question.text,
                "type": question.type,
                "max_select": question.max_select,
                "choices": [{"id": choice.id, "label": choice.label} for choice in question.choices],
            }
            for question in catalog.questions.values()
        ],
    }


def _reason(choices: list[Choice], server: Server) -> str:
    contributions = [
        (sum(choice.weights.get(tag, 0) for tag in server.tags), choice.label)
        for choice in choices
    ]
    contributions.sort(key=lambda item: -item[0])
    supporting_answers = [f"‘{label}’" for weight, label in contributions[:2] if weight > 0]
    return f"{', '.join(supporting_answers)} 답변에 맞습니다. {server.note}"


def recommend_toolbox(
    catalog: Catalog,
    *,
    answers: object = _MISSING,
    profile_code: object = _MISSING,
    max_tools: object = 6,
) -> dict[str, Any]:
    limit = _limit(max_tools, "max_tools", 3)
    if (answers is _MISSING) == (profile_code is _MISSING):
        raise InputError("answers와 profile_code 중 하나만 입력하세요. 답을 건너뛸 때는 answers를 빈 객체로 입력하세요.")
    if profile_code is _MISSING:
        normalized = validate_answers(catalog.questions, answers)
    else:
        normalized = decode_profile(catalog.questions, profile_code)

    chosen = [
        choice
        for question_id, question in catalog.questions.items()
        for choice in question.choices
        if choice.id in normalized.get(question_id, ())
    ]
    need: dict[str, int] = {}
    for choice in chosen:
        for tag, weight in choice.weights.items():
            need[tag] = need.get(tag, 0) + weight
    top_tags = top_needed_tags(need, 3)
    login_preferences = {choice.allow_login for choice in chosen}
    matches = rank_servers(catalog, need, limit, allow_login=False not in login_preferences, login_ok=True in login_preferences)

    toolbox = []
    for rank, match in enumerate(matches, start=1):
        server = match.server
        matched_tags = [tag for tag in server.tags if tag in need]
        toolbox.append(_ranked_server(rank, server, matched_tags, _reason(chosen, server), server.suggested_messages))
    return {
        "profile_code": encode_profile(catalog.questions, normalized),
        "top_tags": [{**_tag(catalog.tags[tag]), "score": need[tag]} for tag in top_tags],
        "toolbox": toolbox,
        "guide": _GUIDE,
        "snapshot_fetched_at": catalog.fetched_at,
    }


def _first_sentence(description: str) -> str:
    return re.split(r"(?<=[.!?])\s+|(?<=[。！？])\s*|\n", description.strip(), maxsplit=1)[0].rstrip()


def _name_for_search(name: str) -> str:
    return "".join(name.split()).casefold()


def explain_tool(catalog: Catalog, *, server_id: object = _MISSING, name: object = _MISSING) -> dict[str, Any]:
    if (server_id is _MISSING) == (name is _MISSING):
        raise InputError("server_id와 name 중 하나만 입력하세요. 서버 ID가 없으면 name에 서버 이름을 넣으세요.")
    if name is _MISSING:
        validate_text_length(server_id, "server_id", MAX_LOOKUP_LENGTH)
        if not isinstance(server_id, str) or server_id not in catalog.servers:
            raise InputError(f"모르는 서버 ID {server_id!r}입니다. recommend_toolbox나 find_tools 결과의 id를 문자열로 입력하세요.")
        server = catalog.servers[server_id]
    else:
        validate_text_length(name, "name", MAX_LOOKUP_LENGTH)
        if not isinstance(name, str) or not (query := _name_for_search(name)):
            raise InputError("name에 서버 이름의 일부를 빈칸이 아닌 문자열로 입력하세요. 예: 사람인")
        matches = [server for server in catalog.servers.values() if query in _name_for_search(server.name)]
        if not matches:
            raise InputError(f"{name!r}을 포함하는 서버 이름이 없습니다. 이름의 일부로 다시 찾거나 서버 ID를 입력하세요.")
        if len(matches) > 1:
            matches.sort(key=lambda server: (-server.monthly, int(server.id), server.id))
            return {
                "candidates": [{"id": server.id, "name": server.name} for server in matches[:10]],
                "instructions": "후보에서 원하는 서버를 고른 뒤 그 서버의 id를 server_id에 입력하세요.",
            }
        server = matches[0]

    return {
        "id": server.id,
        "name": server.name,
        "description": server.description[:400],
        "tools": [{"name": tool.name, "description": _first_sentence(tool.description)} for tool in server.tools],
        "starter_messages": list(server.suggested_messages),
        "auth": server.auth,
        "url": _server_link(server),
        "monthly_tool_call_count": server.monthly,
        "total_tool_call_count": server.total,
        "tags": list(server.tags),
        "note": server.note,
    }


def find_tools(catalog: Catalog, *, tag: object, limit: object = 5) -> dict[str, Any]:
    count = _limit(limit, "limit", 1)
    validate_text_length(tag, "tag", MAX_LOOKUP_LENGTH)
    if not isinstance(tag, str) or tag not in catalog.tags:
        options = ", ".join(f"{entry.id} ({entry.label})" for entry in catalog.tags.values())
        raise InputError(f"모르는 태그 {tag!r}입니다. 다음 태그 ID 중 하나를 입력하세요. {options}")
    matches = rank_servers(catalog, {tag: 1}, count)
    return {
        "tag": _tag(catalog.tags[tag]),
        "tools": [
            _ranked_server(rank, match.server, [tag], match.server.note, match.server.suggested_messages)
            for rank, match in enumerate(matches, start=1)
        ],
    }
