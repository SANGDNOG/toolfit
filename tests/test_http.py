import asyncio
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import LATEST_PROTOCOL_VERSION


@pytest.mark.parametrize("endpoint", ["/mcp", "/"])
def test_streamable_http_tools_and_health(server_url, endpoint):
    with urlopen(f"{server_url}/healthz", timeout=3) as response:
        assert response.status == 200
        assert json.load(response) == {"status": "ok"}

    async def run():
        async with asyncio.timeout(10):
            async with streamable_http_client(f"{server_url}{endpoint}") as (receive, send, session_id):
                async with ClientSession(receive, send) as client:
                    await client.initialize()
                    assert session_id() is None
                    tools = (await client.list_tools()).tools
                    assert [tool.name for tool in tools] == ["get_questions", "recommend_toolbox", "explain_tool", "find_tools"]
                    assert all(0 < len(tool.description or "") <= 600 for tool in tools)
                    assert all(field.get("description") for tool in tools for field in tool.inputSchema["properties"].values())
                    assert all(tool.annotations.title and tool.annotations.readOnlyHint is True for tool in tools)
                    assert all(
                        "default" in field or field.get("examples")
                        for tool in tools for field in tool.inputSchema["properties"].values()
                    )

                    questions = await client.call_tool("get_questions")
                    assert not questions.isError
                    assert questions.structuredContent["questions"][0]["id"] == "q1"
                    assert "1a 2bc 3a" in questions.structuredContent["instructions"]

                    arguments = {"answers": {"q1": ["q1a"]}}
                    recommendation = await client.call_tool("recommend_toolbox", arguments)
                    assert not recommendation.isError
                    assert [tool["id"] for tool in recommendation.structuredContent["toolbox"][:3]] == ["2", "30", "21"]
                    repeat = await client.call_tool("recommend_toolbox", arguments)
                    assert recommendation.content[0].text.encode("utf-8") == repeat.content[0].text.encode("utf-8")
                    assert recommendation.structuredContent == json.loads(recommendation.content[0].text)
                    short_answer = await client.call_tool("recommend_toolbox", {"profile_code": " 1A "})
                    assert not short_answer.isError
                    assert short_answer.structuredContent == recommendation.structuredContent

                    details = await client.call_tool("explain_tool", {"server_id": "21"})
                    assert not details.isError
                    assert details.structuredContent["name"] == "공부와 채용"
                    assert details.structuredContent["starter_messages"] == recommendation.structuredContent["toolbox"][2]["starter_messages"]
                    named_details = await client.call_tool("explain_tool", {"name": "공부 와 채용"})
                    assert not named_details.isError
                    assert named_details.structuredContent == details.structuredContent
                    candidates = await client.call_tool("explain_tool", {"name": "채용"})
                    assert not candidates.isError
                    assert len(candidates.structuredContent["candidates"]) > 1

                    found = await client.call_tool("find_tools", {"tag": "job_search"})
                    assert not found.isError
                    assert found.structuredContent["tools"][0]["id"] == "2"
                    assert found.structuredContent["tools"][2]["starter_messages"] == details.structuredContent["starter_messages"]

                    for name, args, expected in [
                        ("recommend_toolbox", {"answers": {"q10": []}}, "질문 ID를 확인하세요"),
                        ("recommend_toolbox", {"answers": {"q1": ["q9z"]}}, "중 골라 주세요"),
                        ("recommend_toolbox", {"answers": {"q1": ["q1a", "q1b"]}}, "1개까지 선택하세요"),
                        ("recommend_toolbox", {"answers": {"q4": ["q4a", "q4b"]}}, "로그인 선택지 중 하나만 고르세요"),
                        ("recommend_toolbox", {"answers": {}, "profile_code": "-.-.-.-.-"}, "하나만 입력하세요"),
                        ("recommend_toolbox", {"answers": {}, "max_tools": "6"}, "정수로 입력하세요"),
                        ("recommend_toolbox", {"profile_code": "1a".ljust(201)}, "profile_code 값은 200자 이내"),
                        ("recommend_toolbox", {"answers": {"q1": ["q1a"] * 4}}, "선택지 배열은 3개 이내"),
                        ("explain_tool", {"server_id": "missing"}, "id를 문자열로 입력하세요"),
                        ("explain_tool", {"name": "일치하지 않는 이름"}, "이름의 일부로 다시 찾거나"),
                        ("explain_tool", {"server_id": "21", "name": "채용"}, "server_id와 name 중 하나만 입력하세요"),
                        ("find_tools", {"tag": "missing"}, "다음 태그 ID 중 하나를 입력하세요"),
                        ("find_tools", {}, "필수 입력 tag"),
                    ]:
                        error = await client.call_tool(name, args)
                        assert error.isError
                        assert expected in error.content[0].text

    asyncio.run(run())


def initialize_request(server_url, host):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": LATEST_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "builder-host-test", "version": "1"},
        },
    }
    headers = {
        "Accept": "application/json, text/event-stream", "Content-Type": "application/json",
        "Host": host, "Origin": "https://builder.example",
    }
    return Request(f"{server_url}/mcp", data=json.dumps(body).encode("utf-8"), headers=headers)


@pytest.mark.parametrize("host", ["127.0.0.1:8000", "10.12.34.56:8000", "random.example"])
def test_builder_hosts_are_allowed(server_url, host):
    with urlopen(initialize_request(server_url, host), timeout=3) as response:
        assert response.status == 200
        assert json.load(response)["result"]["serverInfo"]["name"] == "toolfit"


@pytest.mark.parametrize(("endpoint", "chunked"), [("/mcp", False), ("/", True)])
def test_http_body_limit_allows_64_kib_and_rejects_one_more_byte(server_url, endpoint, chunked):
    body = b'{"jsonrpc":"2.0","method":"tools/list","id":1}'.ljust(64 * 1024)

    def request(payload):
        data = iter((payload[:32 * 1024], payload[32 * 1024:])) if chunked else payload
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        return Request(f"{server_url}{endpoint}", data=data, headers=headers)

    with urlopen(request(body), timeout=3) as response:
        assert response.status == 200
        assert len(json.load(response)["result"]["tools"]) == 4
    with pytest.raises(HTTPError) as error:
        urlopen(request(body + b" "), timeout=3)
    assert error.value.code == 413
