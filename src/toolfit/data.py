import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .models import Catalog, Choice, InputError, Persona, Question, Server, ServerTool, Tag, validate_answers


class DataError(ValueError):
    """시작 전에 고쳐야 할 데이터 파일 오류."""


def _require(condition: bool, path: str, message: str) -> None:
    if not condition:
        raise DataError(f"{path}: {message}")


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        _require(key not in result, key, "같은 JSON 키가 두 번 나옵니다.")
        result[key] = value
    return result


def _read(directory: Path, filename: str) -> tuple[Any, bytes]:
    try:
        raw = (directory / filename).read_bytes()
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys), raw
    except (OSError, ValueError) as error:
        raise DataError(f"{directory / filename}: 파일을 읽을 수 없습니다. {error}") from error


def _object(value: Any, path: str) -> dict[str, Any]:
    _require(isinstance(value, dict), path, "JSON 객체를 입력하세요.")
    return value


def _array(value: Any, path: str, minimum: int = 0, maximum: int | None = None) -> list[Any]:
    _require(isinstance(value, list), path, "JSON 배열을 입력하세요.")
    if maximum is not None:
        _require(minimum <= len(value) <= maximum, path, f"{minimum}~{maximum}개를 입력하세요. 현재 {len(value)}개입니다.")
    else:
        _require(len(value) >= minimum, path, f"{minimum}개 이상 입력하세요.")
    return value


def _text(value: Any, path: str, *, allow_empty: bool = False) -> str:
    _require(isinstance(value, str), path, "문자열을 입력하세요.")
    _require(allow_empty or bool(value.strip()), path, "빈 문자열을 채워 주세요.")
    return value


def _korean(value: Any, path: str) -> str:
    result = _text(value, path)
    _require(bool(re.search(r"[가-힣]", result)), path, "한국어 문구를 입력하세요.")
    return result


def _korean_sentence(value: Any, path: str, max_length: int) -> str:
    sentence = _korean(value, path)
    _require(
        len(sentence) <= max_length and len(sentence.splitlines()) == 1 and not re.search(r"[.!?。！？]\s+\S", sentence),
        path,
        f"{max_length}자 이하의 한 문장을 입력하세요.",
    )
    return sentence


def _integer(value: Any, path: str, minimum: int, maximum: int) -> int:
    _require(type(value) is int and minimum <= value <= maximum, path, f"{minimum}~{maximum} 범위의 정수를 입력하세요.")
    return value


def _numeric_string(value: Any, path: str) -> str:
    result = _text(value, path)
    _require(bool(re.fullmatch(r"[0-9]+", result)), path, "0 이상의 정수를 숫자 문자열로 입력하세요.")
    try:
        int(result)
    except ValueError as error:
        raise DataError(f"{path}: 숫자 문자열이 너무 깁니다.") from error
    return result


def _references(value: Any, path: str, known: Any, minimum: int, maximum: int | None) -> tuple[str, ...]:
    result = []
    for index, item in enumerate(_array(value, path, minimum, maximum)):
        item_path = f"{path}[{index}]"
        identifier = _text(item, item_path)
        _require(identifier in known, item_path, f"등록되지 않은 ID {identifier!r}입니다.")
        _require(identifier not in result, item_path, f"ID {identifier!r}가 중복됩니다.")
        result.append(identifier)
    return tuple(result)


def _versioned(raw: Any, path: str) -> dict[str, Any]:
    result = _object(raw, path)
    _integer(result.get("version"), f"{path}.version", 1, 1)
    return result


def _metadata(raw: Any, snapshot: bytes, count: int) -> tuple[str, str]:
    path = "snapshot-meta.json"
    metadata = _object(raw, path)
    fetched_at = _text(metadata.get("fetched_at"), f"{path}.fetched_at")
    try:
        fetched_time = datetime.fromisoformat(fetched_at)
    except ValueError as error:
        raise DataError(f"{path}.fetched_at: ISO 8601 수집 시각을 입력하세요.") from error
    _require(fetched_time.tzinfo is not None, f"{path}.fetched_at", "수집 시각에 시간대를 입력하세요.")
    _integer(metadata.get("saved"), f"{path}.saved", count, count)
    sha256 = hashlib.sha256(snapshot).hexdigest()
    _require(metadata.get("sha256") == sha256, f"{path}.sha256", "playmcp-snapshot.json의 SHA256과 다릅니다.")
    return fetched_at, sha256


def _snapshot_tools(value: Any, path: str) -> tuple[ServerTool, ...]:
    result = []
    for index, raw in enumerate(_array(value, path)):
        tool_path = f"{path}[{index}]"
        row = _object(raw, tool_path)
        name = _text(row.get("name"), f"{tool_path}.name")
        description = row.get("description")
        _require("description" in row and (description is None or isinstance(description, str)),
                 f"{tool_path}.description", "문자열 또는 null을 입력하세요.")
        parameters_path = f"{tool_path}.parameters"
        for parameter_index, raw_parameter in enumerate(_array(row.get("parameters"), parameters_path)):
            parameter_path = f"{parameters_path}[{parameter_index}]"
            parameter = _object(raw_parameter, parameter_path)
            _text(parameter.get("name"), f"{parameter_path}.name")
            _text(parameter.get("type"), f"{parameter_path}.type", allow_empty=True)
            description_value = parameter.get("description")
            _require("description" in parameter and (description_value is None or isinstance(description_value, str)),
                     f"{parameter_path}.description", "문자열 또는 null을 입력하세요.")
            _require(type(parameter.get("required")) is bool, f"{parameter_path}.required", "true 또는 false를 입력하세요.")
        result.append(ServerTool(name, description or ""))
    return tuple(result)


def _catalog_tags(raw: Any, sha256: str) -> tuple[dict[str, Tag], list[Any]]:
    path = "catalog_tags.json"
    catalog = _versioned(raw, path)
    _require(catalog.get("snapshot_sha256") == sha256, f"{path}.snapshot_sha256", "snapshot-meta.json의 SHA256과 다릅니다.")
    tags = {}
    for index, raw_tag in enumerate(_array(catalog.get("tags"), f"{path}.tags", 8, 14)):
        tag_path = f"{path}.tags[{index}]"
        tag = _object(raw_tag, tag_path)
        tag_id = _text(tag.get("id"), f"{tag_path}.id")
        _require(bool(re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", tag_id)), f"{tag_path}.id", "영문 snake_case ID를 입력하세요.")
        _require(tag_id not in tags, f"{tag_path}.id", f"ID {tag_id!r}가 중복됩니다.")
        tags[tag_id] = Tag(tag_id, _korean(tag.get("label"), f"{tag_path}.label"), _text(tag.get("description"), f"{tag_path}.description"))
    return tags, _array(catalog.get("servers"), f"{path}.servers")


def _classifications(
    rows: list[Any], tags: dict[str, Tag], snapshot_ids: set[str]
) -> dict[str, tuple[int, tuple[str, ...], str, str | None, tuple[str, ...] | None]]:
    classifications = {}
    for index, raw in enumerate(rows):
        path = f"catalog_tags.json.servers[{index}]"
        row = _object(raw, path)
        server_id = _numeric_string(row.get("id"), f"{path}.id")
        _require(server_id in snapshot_ids, f"{path}.id", f"스냅숏에 ID {server_id!r}가 없습니다.")
        _require(server_id not in classifications, f"{path}.id", f"ID {server_id!r}가 중복됩니다.")
        fit = _integer(row.get("fit"), f"{path}.fit", 0, 3)
        server_tags = _references(row.get("tags"), f"{path}.tags", tags, 1 if fit else 0, 3 if fit else 0)
        if fit:
            note = _korean_sentence(row.get("note"), f"{path}.note", 60)
        else:
            note = _text(row.get("note"), f"{path}.note", allow_empty=True)
            _require(note == "", f"{path}.note", "fit이 0이면 빈 문자열을 입력하세요.")
        excluded_reason = row.get("excluded_reason")
        _require("excluded_reason" in row, f"{path}.excluded_reason", "한국어 사유 또는 null을 입력하세요.")
        if excluded_reason is not None:
            _korean(excluded_reason, f"{path}.excluded_reason")

        try_saying = None
        if "try_saying" in row:
            saying_path = f"{path}.try_saying"
            _require(fit >= 2 and excluded_reason is None, saying_path,
                     "fit이 2 이상이고 제외 사유가 없는 서버에만 사용 문구를 입력하세요.")
            try_saying = tuple(
                _korean_sentence(value, f"{saying_path}[{index}]", 50)
                for index, value in enumerate(_array(row["try_saying"], saying_path, 2, 2))
            )
        classifications[server_id] = fit, server_tags, note, excluded_reason, try_saying

    missing_ids = sorted(snapshot_ids - classifications.keys(), key=lambda server_id: (int(server_id), server_id))
    _require(not missing_ids, "catalog_tags.json.servers", f"스냅숏의 ID가 빠졌습니다. {', '.join(missing_ids)}")
    return classifications


def _servers(snapshot: list[Any], classification_rows: list[Any], tags: dict[str, Tag]) -> dict[str, Server]:
    snapshot_rows = {}
    for index, raw in enumerate(snapshot):
        path = f"playmcp-snapshot.json[{index}]"
        row = _object(raw, path)
        server_id = _numeric_string(row.get("id"), f"{path}.id")
        _require(server_id not in snapshot_rows, f"{path}.id", f"ID {server_id!r}가 중복됩니다.")
        snapshot_rows[server_id] = path, row
    classifications = _classifications(classification_rows, tags, set(snapshot_rows))

    servers = {}
    for server_id, (path, row) in snapshot_rows.items():
        _require(row.get("status") == "APPROVED", f"{path}.status", "APPROVED 서버만 포함하세요.")
        auth = _object(row.get("authConfigSummary"), f"{path}.authConfigSummary").get("type")
        _require(auth in ("NONE", "OAUTH", "TOKEN"), f"{path}.authConfigSummary.type", "NONE, OAUTH, TOKEN 중 하나를 입력하세요.")
        team = _object(row.get("teamProfile"), f"{path}.teamProfile")
        _text(team.get("name"), f"{path}.teamProfile.name", allow_empty=True)
        starters = _array(row.get("starterMessages"), f"{path}.starterMessages")
        messages = tuple(_text(item, f"{path}.starterMessages[{i}]", allow_empty=True) for i, item in enumerate(starters))
        fit, server_tags, note, excluded_reason, try_saying = classifications[server_id]
        servers[server_id] = Server(
            id=server_id,
            name=_text(row.get("name"), f"{path}.name"),
            description=_text(row.get("description"), f"{path}.description", allow_empty=True),
            starter_messages=messages,
            tools=_snapshot_tools(row.get("formattedTools"), f"{path}.formattedTools"),
            monthly=int(_numeric_string(row.get("monthlyToolCallCount"), f"{path}.monthlyToolCallCount")),
            total=int(_numeric_string(row.get("totalToolCallCount"), f"{path}.totalToolCallCount")),
            auth=auth,
            fit=fit,
            tags=server_tags,
            note=note,
            excluded_reason=excluded_reason,
            try_saying=try_saying,
        )
    return servers


def _questions(raw: Any, tags: dict[str, Tag]) -> dict[str, Question]:
    filename = "questions.json"
    document = _versioned(raw, filename)
    questions = {}
    used_choices = set()
    weighted_tags = set()
    login_question_id = None
    for index, raw_question in enumerate(_array(document.get("questions"), f"{filename}.questions", 5, 7)):
        path = f"{filename}.questions[{index}]"
        row = _object(raw_question, path)
        question_id = _text(row.get("id"), f"{path}.id")
        _require(question_id not in questions, f"{path}.id", f"ID {question_id!r}가 중복됩니다.")
        question_type = row.get("type")
        _require(question_type in ("single", "multi"), f"{path}.type", "single 또는 multi를 입력하세요.")
        minimum, maximum = (1, 1) if question_type == "single" else (2, 3)
        max_select = _integer(row.get("max_select"), f"{path}.max_select", minimum, maximum)

        choices = []
        for choice_index, raw_choice in enumerate(_array(row.get("choices"), f"{path}.choices", 3, 6)):
            choice_path = f"{path}.choices[{choice_index}]"
            choice = _object(raw_choice, choice_path)
            choice_id = _text(choice.get("id"), f"{choice_path}.id")
            _require(choice_id not in used_choices, f"{choice_path}.id", f"ID {choice_id!r}가 중복됩니다.")
            used_choices.add(choice_id)

            weights = _object(choice.get("weights"), f"{choice_path}.weights")
            for tag_id, weight in weights.items():
                weight_path = f"{choice_path}.weights.{tag_id}"
                _require(tag_id in tags, weight_path, "catalog_tags.json의 태그 ID를 입력하세요.")
                _integer(weight, weight_path, 1, 3)
            weighted_tags.update(weights)

            flags = _object(choice.get("flags", {}), f"{choice_path}.flags")
            _require(not flags.keys() - {"allow_login"}, f"{choice_path}.flags", "allow_login만 쓸 수 있습니다.")
            allow_login = flags.get("allow_login")
            if "allow_login" in flags:
                flag_path = f"{choice_path}.flags.allow_login"
                _require(type(allow_login) is bool, flag_path, "true 또는 false를 입력하세요.")
                _require(question_type == "single" and login_question_id in (None, question_id), flag_path,
                         "로그인 선택지는 하나의 single 질문에 넣으세요.")
                login_question_id = question_id
            choices.append(Choice(choice_id, _text(choice.get("label"), f"{choice_path}.label"), weights, allow_login))

        questions[question_id] = Question(question_id, _text(row.get("text"), f"{path}.text"), question_type, max_select, tuple(choices))

    missing_tags = sorted(tags.keys() - weighted_tags)
    _require(not missing_tags, f"{filename}.questions[].choices[].weights", f"다음 태그에 가중치가 필요합니다. {', '.join(missing_tags)}")
    return questions


def _personas(raw: Any, questions: dict[str, Question], servers: dict[str, Server], tags: dict[str, Tag]) -> tuple[Persona, ...]:
    filename = "personas.json"
    document = _versioned(raw, filename)
    personas = {}
    for index, raw_persona in enumerate(_array(document.get("personas"), f"{filename}.personas", 3, 4)):
        path = f"{filename}.personas[{index}]"
        row = _object(raw_persona, path)
        persona_id = _text(row.get("id"), f"{path}.id")
        _require(persona_id not in personas, f"{path}.id", f"ID {persona_id!r}가 중복됩니다.")
        _text(row.get("description"), f"{path}.description")
        try:
            answers = validate_answers(questions, row.get("answers"))
        except InputError as error:
            raise DataError(f"{path}.answers: {error}") from error
        groups_path = f"{path}.expect_in_top6"
        expected_servers = tuple(
            _references(group, f"{groups_path}[{index}]", servers, 1, None)
            for index, group in enumerate(_array(row.get("expect_in_top6"), groups_path, 1, 3))
        )
        expected_tags = _references(row.get("expect_tags_top3"), f"{path}.expect_tags_top3", tags, 0, 3)
        for tag in expected_tags[:2]:
            _require(
                any(all(servers[server_id].tags[:1] == (tag,) for server_id in group) for group in expected_servers),
                groups_path,
                f"{tag!r}를 주 태그로 가진 서버 묶음을 넣으세요.",
            )
        personas[persona_id] = Persona(persona_id, answers, expected_servers, expected_tags)
    return tuple(personas.values())


def load_catalog(directory: str | Path) -> Catalog:
    path = Path(directory)
    snapshot_raw, snapshot_bytes = _read(path, "playmcp-snapshot.json")
    snapshot = _array(snapshot_raw, "playmcp-snapshot.json", 1)
    metadata, _ = _read(path, "snapshot-meta.json")
    fetched_at, sha256 = _metadata(metadata, snapshot_bytes, len(snapshot))
    catalog_raw, _ = _read(path, "catalog_tags.json")
    tags, classifications = _catalog_tags(catalog_raw, sha256)
    servers = _servers(snapshot, classifications, tags)
    questions_raw, _ = _read(path, "questions.json")
    questions = _questions(questions_raw, tags)
    personas_raw, _ = _read(path, "personas.json")
    personas = _personas(personas_raw, questions, servers, tags)
    return Catalog(fetched_at, tags, questions, servers, personas)
