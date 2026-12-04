import argparse
import asyncio
import hashlib
from urllib.parse import urlsplit

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def smoke(endpoint: str, check_determinism: bool) -> None:
    async with asyncio.timeout(30), streamable_http_client(endpoint) as (receive, send, session_id):
        async with ClientSession(receive, send) as client:
            await client.initialize()
            print(f"연결 {endpoint} | 세션 ID {session_id() or '없음'}")

            async def call(name, arguments=None):
                result = await client.call_tool(name, arguments)
                text = result.content[0].text
                if result.isError:
                    raise RuntimeError(f"{name} 호출 실패: {text}")
                return result.structuredContent, text.encode("utf-8")

            result, _ = await call("get_questions")
            questions = result["questions"]
            print(f"get_questions | 질문 {len(questions)}개")

            arguments = {"answers": {question["id"]: [question["choices"][0]["id"]] for question in questions}}
            recommendation, first = await call("recommend_toolbox", arguments)
            toolbox = recommendation["toolbox"]
            tags = recommendation["top_tags"]
            print(f"recommend_toolbox | {recommendation['profile_code']} | 추천 {len(toolbox)}개")
            if not toolbox or not tags:
                raise RuntimeError("첫 선택지로 추천 결과를 만들 수 없어 서버와 태그를 확인할 수 없습니다.")

            details, _ = await call("explain_tool", {"server_id": toolbox[0]["id"]})
            print(f"explain_tool | {details['id']} {details['name']} | 제공 도구 {len(details['tools'])}개")

            found, _ = await call("find_tools", {"tag": tags[0]["id"]})
            print(f"find_tools | {found['tag']['id']} | 검색 결과 {len(found['tools'])}개")

            if check_determinism:
                _, second = await call("recommend_toolbox", arguments)
                print(f"recommend_toolbox SHA256 (1) {hashlib.sha256(first).hexdigest()}")
                print(f"recommend_toolbox SHA256 (2) {hashlib.sha256(second).hexdigest()}")
                if first != second:
                    raise RuntimeError("같은 입력의 추천 응답 바이트가 다릅니다.")
                print("recommend_toolbox 응답 바이트 일치")


def main() -> None:
    parser = argparse.ArgumentParser(description="실행 중인 툴핏 서버의 MCP 도구 네 개를 호출합니다.")
    parser.add_argument("url", help="서버 주소 또는 /mcp 엔드포인트")
    parser.add_argument("--check-determinism", action="store_true", help="같은 입력으로 추천을 다시 호출해 바이트와 SHA256을 비교합니다.")
    args = parser.parse_args()
    url = args.url.rstrip("/")
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.query or parsed.fragment:
        parser.error("http:// 또는 https://로 시작하는 서버 주소를 입력하세요.")
    endpoint = url if parsed.path.endswith("/mcp") else f"{url}/mcp"
    asyncio.run(smoke(endpoint, args.check_determinism))


if __name__ == "__main__":
    main()
