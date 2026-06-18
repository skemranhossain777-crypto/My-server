"""mymcp — operator + client CLI for the my-mcp-server project.

Two halves:

* **Server operator commands** (`serve`, `tools`, `resources`, `prompts`,
  `doctor`) — used to manage the server itself, usually against an
  in-process import of `main.mcp`.
* **Client commands** (`call`, `read`, `render`) — used to talk to a
  *running* MCP server over HTTP/SSE/stdio, useful for scripting and CI.

The scriptable entry point is `mymcp` (see `project.scripts` in
pyproject.toml). Run `mymcp --help` for the full command tree.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any, Literal

from cyclopts import App, Group, run  # noqa: F401  (run kept for API parity)
from rich.console import Console
from rich.table import Table

# Importing main registers the FastMCP server in this process. We only do
# this for the *operator* subcommands; client subcommands never need it.
import main as _main  # noqa: E402  (intentional: after cyclopts imports)

console = Console()

# ---------------------------------------------------------------------------
# Subcommand groups
# ---------------------------------------------------------------------------

# Operator group: works against the in-process server (no network).
operator_group = Group("Server operator", sort_key=0)

# Client group: works against a *running* server over MCP transport.
client_group = Group("MCP client", sort_key=1)


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = App(
    name="mymcp",
    help="Operator + client CLI for my-mcp-server.",
    version="0.1.0",
    help_epilogue=(
        "Examples:\n"
        "  mymcp serve --transport http --port 8000\n"
        "  mymcp tools\n"
        "  mymcp call add --args-json '{\"a\": 2, \"b\": 40}'\n"
        "  mymcp call add --args-file args.json\n"
        "  mymcp read info://server\n"
        "  mymcp doctor http://127.0.0.1:8000/mcp\n"
    ),
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _print_json(data: Any) -> None:
    console.print_json(json.dumps(data, indent=2, default=str))


async def _connect(url: str):
    """Lazy import so client subcommands don't pay the FastMCP import cost
    when the user just wants the server's --help."""
    from fastmcp import Client

    return Client(url)


def _parse_tool_args(
    args_json: str | None,
    args_file: str | None,
) -> dict[str, Any]:
    """Parse tool/prompt arguments from one of three input forms:

    * ``--args-json '{...}'``  — strict JSON object
    * ``--args-file path.json`` — load JSON from a file (no shell quoting)
    * else                       — empty dict (caller decides what to do)

    On parse failure, prints the *received* string so the user can spot
    shell-quoting bugs immediately, then exits 2.
    """
    if args_json is not None and args_file is not None:
        console.print("[red]use only one of --args-json or --args-file[/red]")
        sys.exit(2)
    if args_file is not None:
        try:
            with open(args_file, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            console.print(f"[red]failed to load {args_file}:[/red] {exc}")
            sys.exit(2)
    if args_json is None:
        return {}
    try:
        return json.loads(args_json)
    except json.JSONDecodeError as exc:
        # Truncate long payloads so the error stays readable.
        shown = args_json if len(args_json) < 200 else args_json[:200] + "…"
        console.print(f"[red]invalid --args-json:[/red] {exc}")
        console.print(f"[dim]received: {shown!r}[/dim]")
        console.print(
            "[dim]hint: on Windows PowerShell/cmd wrap the JSON in single quotes,\n"
            "or save it to a file and pass --args-file path.json[/dim]"
        )
        sys.exit(2)


# ---------------------------------------------------------------------------
# Operator commands (in-process, no network)
# ---------------------------------------------------------------------------


@app.command(group=operator_group)
def serve(
    transport: Literal["stdio", "http", "sse"] = "stdio",
    host: str = "127.0.0.1",
    port: int = 8000,
) -> None:
    """Run the FastMCP server (wraps `mcp.run`)."""
    if transport == "stdio":
        _main.mcp.run()
        return
    # http / sse: set the env var the FastMCP runner reads, then delegate.
    os.environ["FASTMCP_TRANSPORT"] = transport
    os.environ.setdefault("HOST", host)
    os.environ.setdefault("PORT", str(port))
    _main.mcp.run(transport=transport, host=host, port=port)


@app.command(group=operator_group)
def tools() -> None:
    """List tools registered on the in-process server."""
    items = asyncio.run(_main.mcp.list_tools())
    table = Table(title=f"Tools ({len(items)})")
    table.add_column("name", style="bold")
    table.add_column("description")
    for t in items:
        table.add_row(t.name, (t.description or "").splitlines()[0])
    console.print(table)


@app.command(group=operator_group)
def resources() -> None:
    """List resources registered on the in-process server."""
    items = asyncio.run(_main.mcp.list_resources())
    table = Table(title=f"Resources ({len(items)})")
    table.add_column("uri", style="bold")
    table.add_column("description")
    for r in items:
        table.add_row(str(r.uri), (getattr(r, "description", "") or "").splitlines()[0])
    console.print(table)


@app.command(group=operator_group)
def prompts() -> None:
    """List prompts registered on the in-process server."""
    items = asyncio.run(_main.mcp.list_prompts())
    table = Table(title=f"Prompts ({len(items)})")
    table.add_column("name", style="bold")
    table.add_column("description")
    for p in items:
        table.add_row(p.name, (p.description or "").splitlines()[0])
    console.print(table)


@app.command(group=operator_group)
async def doctor(url: str = "http://127.0.0.1:8000/mcp") -> None:
    """Connect to a running server, ping, and report its catalog.

    Exits non-zero on any failure.
    """
    try:
        async with await _connect(url) as client:
            await client.ping()
            tools = await client.list_tools()
            resources = await client.list_resources()
            prompts = await client.list_prompts()
    except Exception as exc:  # noqa: BLE001 — surface any MCP/transport error
        console.print(f"[red]FAIL[/red] {url}: {exc}")
        sys.exit(1)

    console.print(f"[green]OK[/green] {url}")
    console.print(f"  tools:     {len(tools)}")
    console.print(f"  resources: {len(resources)}")
    console.print(f"  prompts:   {len(prompts)}")


# ---------------------------------------------------------------------------
# Client commands (talk to a running server)
# ---------------------------------------------------------------------------


@app.command(group=client_group)
async def call(
    tool: str,
    url: str = "http://127.0.0.1:8000/mcp",
    args_json: str | None = None,
    args_file: str | None = None,
) -> None:
    """Call a tool on a running server.

    Pass arguments as JSON via --args-json '{...}' or --args-file path.json.
    The --args-file form is recommended on Windows to avoid shell-quoting issues.
    """
    tool_args = _parse_tool_args(args_json, args_file)

    async with await _connect(url) as client:
        result = await client.call_tool(tool, tool_args)
        if getattr(result, "is_error", False):
            console.print(f"[red]tool error:[/red] {result.data}")
            sys.exit(1)
        _print_json(result.data)


@app.command(group=client_group)
async def read(
    uri: str,
    url: str = "http://127.0.0.1:8000/mcp",
) -> None:
    """Read a resource by URI from a running server."""
    async with await _connect(url) as client:
        contents = await client.read_resource(uri)
    for c in contents:
        text = getattr(c, "text", None)
        if text is not None:
            console.print(text)
        else:
            _print_json(c)


@app.command(group=client_group)
async def render(
    prompt: str,
    url: str = "http://127.0.0.1:8000/mcp",
    args_json: str | None = None,
    args_file: str | None = None,
) -> None:
    """Render a prompt from a running server.

    Pass arguments as JSON via --args-json '{...}' or --args-file path.json.
    """
    prompt_args = _parse_tool_args(args_json, args_file)
    async with await _connect(url) as client:
        rendered = await client.get_prompt(prompt, prompt_args)
    for msg in rendered.messages:
        console.print(f"[dim]--- {msg.role} ---[/dim]")
        content = getattr(msg, "content", None)
        text = getattr(content, "text", None) if content is not None else None
        if text is not None:
            console.print(text)
        else:
            _print_json(content)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    # In cyclopts 5.0.0a, `run(app)` tries to register the App as the
    # default command, which is rejected. The canonical way to invoke
    # the CLI from a script is `app()` -- with no args it prints help
    # and exits 0.
    app()


if __name__ == "__main__":
    main()
