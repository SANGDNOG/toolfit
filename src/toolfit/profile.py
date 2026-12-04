import re
from urllib.parse import quote, unquote

from .models import MAX_PROFILE_CODE_LENGTH, InputError, Question, validate_answers, validate_text_length


def encode_profile(questions: dict[str, Question], answers: dict[str, tuple[str, ...]]) -> str:
    parts = []
    for question_id in questions:
        choices = answers.get(question_id, ())
        can_compact = bool(re.fullmatch(r"q[0-9]+", question_id))
        if not choices:
            parts.append(f"{question_id}-" if can_compact else "-")
        elif can_compact and all(
            re.fullmatch(re.escape(question_id) + r"[a-z]", choice_id) for choice_id in choices
        ):
            parts.append(question_id + "".join(choice_id[-1] for choice_id in choices))
        else:
            parts.append("~" + "+".join(quote(choice_id, safe="").replace(".", "%2E") for choice_id in choices))
    return ".".join(parts)


def decode_profile(questions: dict[str, Question], code: object) -> dict[str, tuple[str, ...]]:
    message = "profile_code 형식이 잘못됐습니다. 1a 2bc 3a처럼 입력하거나 이전 응답의 profile_code를 그대로 입력하세요."
    if not isinstance(code, str):
        raise InputError(message)
    validate_text_length(code, "profile_code", MAX_PROFILE_CODE_LENGTH)
    parts = re.findall(r"[^\s,.;]+", code)
    if not parts:
        raise InputError(message)

    answers: dict[str, list[str]] = {}
    question_ids = tuple(questions)
    for index, part in enumerate(parts):
        compact = re.fullmatch(r"[qQ]?([0-9]+)([a-zA-Z]+|-)", part)
        if compact is not None:
            question_id = f"q{compact[1]}"
            suffixes = compact[2].lower()
            choices = [] if suffixes == "-" else [question_id + suffix for suffix in suffixes]
        elif len(parts) == len(question_ids) and (part == "-" or part.startswith("~")):
            question_id = question_ids[index]
            choices = []
            if part.startswith("~"):
                encoded_choices = part[1:].split("+")
                if any(not re.fullmatch(r"(?:[a-zA-Z0-9_~\-]|%[0-9a-fA-F]{2})+", value) for value in encoded_choices):
                    raise InputError(message)
                try:
                    choices = [unquote(value, errors="strict") for value in encoded_choices]
                except UnicodeDecodeError as error:
                    raise InputError(message) from error
        else:
            raise InputError(message)

        if question_id in answers:
            raise InputError(f"프로필 코드에 질문 ID {question_id!r}가 두 번 나옵니다. 질문마다 2bc처럼 답을 한곳에 적으세요.")
        answers[question_id] = choices
    return validate_answers(questions, answers)
