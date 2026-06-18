"""my-mcp-server — an MCP server consumable by n8n (and any MCP client).

Run with one of:
    python main.py                              # stdio (default)
    fastmcp run main.py --transport http        # Streamable HTTP
    fastmcp run main.py --transport sse         # SSE (legacy)

The default HTTP port for `fastmcp run` is 8000; the Streamable HTTP
endpoint is served at http://127.0.0.1:8000/mcp.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from fastmcp import FastMCP

mcp = FastMCP(
    name="my-mcp-server",
    instructions=(
        "A small starter MCP server. Tools are intentionally trivial so the "
        "n8n MCP Client node can be wired up and round-tripped end-to-end."
    ),
)


# ---------------------------------------------------------------------------
# Tools — what an agent (or n8n workflow) can *call*
# ---------------------------------------------------------------------------


@mcp.tool
def add(a: int, b: int) -> int:
    """Return the sum of two integers."""
    return a + b


@mcp.tool
def echo(message: str) -> str:
    """Return the input string unchanged. Useful for sanity-checking the wiring."""
    return message


@mcp.tool
def now_utc() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@mcp.tool
def env(name: str) -> str | None:
    """Return the value of an environment variable, or null if unset.

    Reads from the *server* process environment, not the caller's.
    """
    return os.environ.get(name)


# ---------------------------------------------------------------------------
# Resources — read-only data the client can fetch by URI
# ---------------------------------------------------------------------------


@mcp.resource("info://server")
def server_info() -> str:
    """Plain-text description of this server."""
    return f"name: {mcp.name}\n"


# ---------------------------------------------------------------------------
# Prompt — reusable prompt template
# ---------------------------------------------------------------------------


@mcp.prompt
def greet(name: str) -> str:
    """A trivial greeting prompt template."""
    return f"Say hello to {name} in one short sentence."


if __name__ == "__main__":
    mcp.run()
