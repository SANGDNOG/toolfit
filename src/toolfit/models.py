from dataclasses import dataclass


MAX_PROFILE_CODE_LENGTH = 200
MAX_LOOKUP_LENGTH = 100


class InputError(ValueError):
    """도구 호출자가 고칠 수 있는 오류."""


@dataclass(frozen=True)
class Tag:
    id: str
    label: str
    description: str


@dataclass(frozen=True)
class Choice:
    id: str
    label: str
    weights: dict[str, int]
    allow_login: bool | None


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    type: str
    max_select: int
    choices: tuple[Choice, ...]


@dataclass(frozen=True)
class ServerTool:
    name: str
    description: str


@dataclass(frozen=True)
class Server:
    id: str
    name: str
    description: str
    starter_messages: tuple[str, ...]
    tools: tuple[ServerTool, ...]
    monthly: int
    total: int
    auth: str
    fit: int
    tags: tuple[str, ...]
    note: str
    excluded_reason: str | None
    try_saying: tuple[str, ...] | None = None

    @property
    def suggested_messages(self) -> tuple[str, ...]:
        return self.try_saying if self.try_saying is not None else self.starter_messages[:2]


@dataclass(frozen=True)
class Persona:
    id: str
    answers: dict[str, tuple[str, ...]]
    expect_in_top6: tuple[tuple[str, ...], ...]
    expect_tags_top3: tuple[str, ...]


@dataclass(frozen=True)
class Catalog:
    fetched_at: str
    tags: dict[str, Tag]
    questions: dict[str, Question]
    servers: dict[str, Server]
    personas: tuple[Persona, ...]


def validate_text_length(value: object, field: str, maximum: int) -> None:
    if isinstance(value, str) and len(value) > maximum:
        raise InputError(f"{field} 값은 {maximum}자 이내로 줄여 입력하세요.")


def validate_answers(
    questions: dict[str, Question], answers: object
) -> dict[str, tuple[str, ...]]:
    if not isinstance(answers, dict):
        raise InputError("answers는 질문 ID별 선택지 ID 배열입니다. 예시와 같이 입력하세요. 예) {'q1': ['q1a']}")
    if len(answers) > len(questions):
        raise InputError(f"질문은 {len(questions)}개까지 입력하세요. get_questions로 현재 질문을 확인하세요.")

    normalized = {}
    login_preferences = set()
    for question_id, selected in answers.items():
        if question_id not in questions:
            raise InputError(f"모르는 질문 ID {question_id!r}입니다. get_questions로 질문 ID를 확인하세요.")
        question = questions[question_id]
        type_message = f"{question_id!r}의 답은 선택지 ID 문자열 배열로 입력하세요."
        if not isinstance(selected, (list, tuple)):
            raise InputError(type_message)
        if len(selected) > len(question.choices):
            raise InputError(f"{question_id!r}의 선택지 배열은 {len(question.choices)}개 이내로 줄이세요. get_questions로 선택지를 확인하세요.")
        if any(not isinstance(value, str) for value in selected):
            raise InputError(type_message)
        if len(set(selected)) != len(selected):
            raise InputError(f"{question_id!r}에 중복 선택지가 있습니다. 같은 선택지는 한 번만 입력하세요.")

        chosen = [choice for choice in question.choices if choice.id in selected]
        login_preferences.update(choice.allow_login for choice in chosen if choice.allow_login is not None)
        if len(login_preferences) > 1:
            raise InputError("로그인 허용과 제한을 함께 골랐습니다. 로그인 선택지 중 하나만 고르세요.")
        if len(selected) > question.max_select:
            raise InputError(f"{question_id!r}에 선택지가 너무 많습니다. {question.max_select}개까지 선택하세요.")

        choice_ids = [choice.id for choice in question.choices]
        for choice_id in selected:
            if choice_id not in choice_ids:
                raise InputError(
                    f"{question_id!r}에 모르는 선택지 ID {choice_id!r}가 있습니다. "
                    f"get_questions에서 {', '.join(choice_ids)} 중 골라 주세요."
                )
        normalized[question_id] = tuple(choice.id for choice in chosen)

    return {question_id: normalized[question_id] for question_id in questions if normalized.get(question_id)}
