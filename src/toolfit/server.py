import json
import os
import sys
from contextlib import asynccontextmanager
from functools import partial
from typing import Any

import uvicorn
from mcp.server import Server as MCPServer
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult, TextContent, Tool, ToolAnnotations
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.types import Receive, Scope, Send

from . import service
from .data import DataError, load_catalog
from .models import MAX_LOOKUP_LENGTH, MAX_PROFILE_CODE_LENGTH, Catalog, InputError


TOOLS = (
    Tool(
        name="get_questions",
        annotations=ToolAnnotations(title="상황 질문", readOnlyHint=True, idempotentHint=True, openWorldHint=False),
        description=(
            "도구함 추천을 받고 싶은 사용자가 아직 상황 답변이나 프로필 코드를 주지 않았을 때 호출합니다. "
            "입력은 없습니다. 질문 전체와 선택지 문자, 질문별 선택 한도를 한 번에 보여 주세요. "
            "instructions의 한 줄 답변 예시를 함께 안내하고, 답하기 어려운 질문은 건너뛸 수 있다고 알려 주세요."
        ),
        inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    Tool(
        name="recommend_toolbox",
        annotations=ToolAnnotations(title="도구함 추천", readOnlyHint=True, idempotentHint=True, openWorldHint=False),
        description=(
            "사용자가 한 줄 답변, 이전 프로필 코드 또는 정리된 선택지를 주고 PlayMCP 도구함 추천을 원할 때 호출합니다. "
            "한 줄 답변이나 프로필 코드는 profile_code에 그대로 넣고, 선택지 ID별 답은 answers에 넣습니다. "
            "사용자가 정한 개수가 있으면 max_tools도 넣으세요. 결과 순서대로 서버 이름과 링크, 추천 이유, 인증 방식, "
            "사용 문구를 보여 주세요. 도구함에 담는 방법과 다음에 다시 쓸 수 있는 프로필 코드도 함께 알려 주세요."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "answers": {
                    "type": "object",
                    "examples": [{"q1": ["q1a"]}],
                    "description": (
                        '질문 ID를 키로, 고른 선택지 ID 배열을 값으로 보냅니다. 예: {"q1": ["q1a"], "q2": ["q2b", "q2c"]}. '
                        "답하지 않은 질문은 생략하세요. profile_code와 함께 보낼 수 없습니다."
                    ),
                    "additionalProperties": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
                },
                "profile_code": {
                    "type": "string",
                    "maxLength": MAX_PROFILE_CODE_LENGTH,
                    "examples": ["1a 2bc 3a"],
                    "description": (
                        "사용자가 입력한 한 줄 답변(예: 1a 2bc 3a)이나 이전 응답의 프로필 코드를 그대로 보냅니다. "
                        "공백, 쉼표, 마침표, 세미콜론으로 나눌 수 있습니다. answers와 함께 보낼 수 없습니다."
                    ),
                },
                "max_tools": {
                    "type": "integer", "minimum": 3, "maximum": 10, "default": 6,
                    "description": "추천할 서버 수의 상한입니다. 사용자가 개수를 정하면 3~10 사이의 정수로 보냅니다. 기본값은 6입니다.",
                },
            },
            "oneOf": [{"required": ["answers"]}, {"required": ["profile_code"]}],
            "examples": [{"profile_code": "1a 2bc 3a"}],
            "additionalProperties": False,
        },
    ),
    Tool(
        name="explain_tool",
        annotations=ToolAnnotations(title="서버 상세", readOnlyHint=True, idempotentHint=True, openWorldHint=False),
        description=(
            "사용자가 PlayMCP 서버 하나의 기능, 인증 또는 사용 예시를 더 알고 싶을 때 호출합니다. "
            "서버 ID를 알면 server_id에 문자열로 넘기고, 이름만 알면 name에 서버 이름의 일부를 넣으세요. 두 입력 중 하나만 사용합니다. "
            "응답에 candidates가 있으면 이름과 ID를 보여 주고 어떤 서버를 원하는지 물어보세요. 선택한 ID로 다시 호출하세요. "
            "서버가 하는 일과 제공 도구를 간단히 소개하고 상세 링크, 인증 방식과 바로 쓸 수 있는 문구를 보여 주세요."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "server_id": {
                    "type": "string",
                    "maxLength": MAX_LOOKUP_LENGTH,
                    "examples": ["119"],
                    "description": "추천, 태그 검색 또는 이름 검색 후보에서 받은 서버 id를 그대로 문자열로 보냅니다. name과 함께 보낼 수 없습니다.",
                },
                "name": {
                    "type": "string",
                    "maxLength": MAX_LOOKUP_LENGTH,
                    "examples": ["사람인"],
                    "description": "서버 이름이나 이름의 일부를 보냅니다. 예: 사람인. 공백과 대소문자는 무시합니다. server_id와 함께 보낼 수 없습니다.",
                },
            },
            "oneOf": [{"required": ["server_id"]}, {"required": ["name"]}],
            "examples": [{"server_id": "119"}],
            "additionalProperties": False,
        },
    ),
    Tool(
        name="find_tools",
        annotations=ToolAnnotations(title="태그 검색", readOnlyHint=True, idempotentHint=True, openWorldHint=False),
        description=(
            "사용자가 채용이나 일정 관리처럼 한 가지 주제의 PlayMCP 서버를 바로 찾을 때 호출합니다. "
            "해당 태그 ID를 tag에 넘기고, 원하는 결과 개수가 있으면 limit을 넣으세요. "
            "태그가 맞지 않으면 오류에 나온 목록에서 해당하는 태그를 확인하세요. "
            "검색 결과의 순서를 유지하면서 서버 이름, 링크, 어떤 일을 도와주는지 간단히 보여 주세요."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "tag": {
                    "type": "string",
                    "maxLength": MAX_LOOKUP_LENGTH,
                    "examples": ["job_search"],
                    "description": "찾으려는 주제에 해당하는 태그 ID 하나입니다. 예: job_search. 추천 결과의 top_tags에서 id를 사용할 수 있습니다.",
                },
                "limit": {
                    "type": "integer", "minimum": 1, "maximum": 10, "default": 5,
                    "description": "검색 결과로 보여 줄 서버 수의 상한입니다. 1~10 사이의 정수로 보내며 기본값은 5입니다.",
                },
            },
            "required": ["tag"],
            "additionalProperties": False,
        },
    ),
)


def create_mcp_server(catalog: Catalog) -> MCPServer:
    server = MCPServer("toolfit", version="0.1.0")
    tools = {tool.name: tool for tool in TOOLS}
    handlers = {
        "get_questions": partial(service.get_questions, catalog),
        "recommend_toolbox": partial(service.recommend_toolbox, catalog),
        "explain_tool": partial(service.explain_tool, catalog),
        "find_tools": partial(service.find_tools, catalog),
    }

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        return list(tools.values())

    @server.call_tool(validate_input=False)
    async def call_tool(name: str, arguments: dict[str, Any]) -> CallToolResult:
        try:
            if name not in tools:
                raise InputError(f"모르는 도구 {name!r}입니다. {', '.join(tools)} 중 하나를 호출하세요.")
            schema = tools[name].inputSchema
            extra = sorted(arguments.keys() - schema["properties"].keys())
            if extra:
                raise InputError(f"지원하지 않는 입력 {', '.join(extra)}입니다. 도구의 입력 예시에 맞춰 빼 주세요.")
            missing = [field for field in schema.get("required", []) if field not in arguments]
            if missing:
                raise InputError(f"필수 입력 {', '.join(missing)}을 문자열로 넣어 주세요.")
            result = handlers[name](**arguments)
        except InputError as error:
            return CallToolResult(isError=True, content=[TextContent(type="text", text=str(error))])

        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(result, ensure_ascii=False, separators=(",", ":")))],
            structuredContent=result,
        )

    return server


class StreamableEndpoint:
    def __init__(self, manager: StreamableHTTPSessionManager):
        self.manager = manager

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.manager.handle_request(scope, receive, send)


def create_app(catalog: Catalog) -> Starlette:
    manager = StreamableHTTPSessionManager(
        app=create_mcp_server(catalog), stateless=True, json_response=True, max_request_body_size=64 * 1024,
        security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    mcp_endpoint = StreamableEndpoint(manager)

    @asynccontextmanager
    async def lifespan(app: Starlette):
        async with manager.run():
            yield

    async def healthz(request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    return Starlette(
        routes=[Route("/mcp", mcp_endpoint), Route("/", mcp_endpoint), Route("/healthz", healthz, methods=["GET"])],
        lifespan=lifespan,
    )


def main() -> int:
    try:
        catalog = load_catalog(os.environ.get("DATA_DIR", "data"))
    except DataError as error:
        print(f"데이터 검증 실패: {error}", file=sys.stderr)
        return 1
    try:
        port = int(os.environ.get("TOOLFIT_PORT", "8000"))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        print("TOOLFIT_PORT는 1~65535 범위의 정수로 설정하세요.", file=sys.stderr)
        return 1

    uvicorn.run(create_app(catalog), host=os.environ.get("TOOLFIT_HOST", "0.0.0.0"), port=port)
    return 0
