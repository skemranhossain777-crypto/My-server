"""Smoke test for the running HTTP MCP server.

Usage (in a second terminal, after starting the server):
    uv run python smoke_test.py

The script expects the server at http://127.0.0.1:8000/mcp (the default
for `fastmcp run main.py --transport http`). Override with the MCP_URL
environment variable.
"""
from __future__ import annotations

import asyncio
import os
import sys

from fastmcp import Client


URL = os.environ.get("MCP_URL", "http://127.0.0.1:8000/mcp")


async def main() -> int:
    async with Client(URL) as client:
        await client.ping()

        tools = await client.list_tools()
        print(f"tools ({len(tools)}):")
        for t in tools:
            print(f"  - {t.name}: {t.description}")

        resources = await client.list_resources()
        print(f"resources ({len(resources)}):")
        for r in resources:
            print(f"  - {r.uri}")

        prompts = await client.list_prompts()
        print(f"prompts ({len(prompts)}):")
        for p in prompts:
            print(f"  - {p.name}")

        add = await client.call_tool("add", {"a": 2, "b": 40})
        print(f"add(2, 40) = {add.data}")

        echo = await client.call_tool("echo", {"message": "hello n8n"})
        print(f'echo("hello n8n") = {echo.data}')

        now = await client.call_tool("now_utc", {})
        print(f"now_utc() = {now.data}")

        info = await client.read_resource("info://server")
        print(f"info://server ->\n{info[0].text}")

        greeting = await client.get_prompt("greet", {"name": "n8n"})
        print(f"greet('n8n') -> {greeting.messages[0].content.text}")

    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
