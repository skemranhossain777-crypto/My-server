# my-mcp-server

A small [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server built with [FastMCP](https://github.com/jlowin/fastmcp), intended to be consumed by **n8n** via the **MCP Client** node.

The server is intentionally trivial so the wiring can be verified end-to-end before plugging in real business logic.

## What's exposed

| Kind | Name | Description |
|------|------|-------------|
| Tool | `add(a, b)` | Sum two integers |
| Tool | `echo(message)` | Returns the input unchanged |
| Tool | `now_utc()` | Current UTC time, ISO-8601 |
| Tool | `env(name)` | Read a server-side env var |
| Resource | `info://server` | Plain-text server metadata |
| Prompt | `greet(name)` | Greeting prompt template |

## Install

This project uses [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

This installs the `mymcp` console script into `.venv/Scripts/` (or `.venv/bin/` on Unix).

## Run

### Option A — `mymcp` CLI (recommended)

The project ships a `mymcp` CLI that wraps the FastMCP runner:

```bash
uv run mymcp serve --transport http --host 127.0.0.1 --port 8000
# or stdio:
uv run mymcp serve
# or SSE (legacy):
uv run mymcp serve --transport sse --port 8000
```

The HTTP endpoint is at `http://127.0.0.1:8000/mcp`.

### Option B — direct `fastmcp run`

```bash
uv run fastmcp run main.py --transport http --host 127.0.0.1 --port 8000
```

Either form does the same thing; `mymcp serve` is preferred because the CLI is the single source of truth for transport/host/port defaults.

## Using it from n8n

**n8n speaks MCP natively — use the MCP Client node, not Execute Command + CLI.** The CLI is for operators and scripts; the MCP Client node is the right tool inside workflows.

### 1. Start the server

```bash
uv run mymcp serve --transport http --port 8000
```

Leave that terminal open. Quick health check:

```bash
uv run mymcp doctor
# OK http://127.0.0.1:8000/mcp
#   tools:     4
#   resources: 1
#   prompts:   1
```

### 2. Add the MCP Client node to your workflow

1. In n8n (tested with 2.26.4), create or open a workflow.
2. Add an **AI Agent** node (or use the **MCP Client** node standalone).
3. In the agent's **Tools** section, click **+ Add Tool** → search for **MCP Client**.
4. Configure:
   - **Transport:** `HTTP Streamable` (not SSE)
   - **URL:** `http://127.0.0.1:8000/mcp`
   - **Authentication:** `None`
   - **Tools to include:** leave empty to expose all four, or pick specific ones.
5. The node will fetch the tool list. You should see `add`, `echo`, `now_utc`, `env`.

If you want to call a tool directly (no agent), use the **MCP Client** node alone and set **Tool** in the node parameters.

### 3. If n8n is in Docker

The URL depends on where n8n runs:

| n8n host | MCP server URL |
|----------|---------------|
| Same machine, native install | `http://127.0.0.1:8000/mcp` |
| Same machine, Docker | `http://host.docker.internal:8000/mcp` |
| Different host, both native | `http://<server-lan-ip>:8000/mcp` |
| Different host, n8n in Docker | `http://<server-lan-ip>:8000/mcp` (Docker on the client can still reach the LAN IP) |

When binding the server on Docker, use `--host 0.0.0.0` instead of `127.0.0.1` so it's reachable from outside the container.

### 4. Why not Execute Command + `mymcp call`?

It's tempting (you already have the CLI), but:

- The MCP Client node sends structured args and gets structured output back — no JSON quoting, no file round-trips.
- Errors and tool schemas are validated by n8n at design time.
- It works for **all** transports without shell involvement.
- Inside an AI Agent, the LLM can decide when to call which tool automatically.

Use the CLI for: starting/stopping the server, smoke-tests, CI, scripted calls in pipelines.

## Smoke test (CLI)

In one terminal, start the server. In another:

```bash
uv run python smoke_test.py
```

You should see the listed tools/resources/prompts and the result of each call.

## Running the server as a background service

`mymcp serve` blocks the terminal. For long-running use:

### Windows Task Scheduler

- Trigger: **At logon**
- Action: **Start a program**
  - Program: `cmd.exe`
  - Arguments: `/c cd /d C:\Users\LE\n8n\my-mcp-server && mymcp serve --transport http --port 8000`

### Windows service via nssm

```cmd
nssm install mymcp "C:\Users\LE\n8n\my-mcp-server\.venv\Scripts\mymcp.exe" "serve --transport http --port 8000"
nssm set mymcp AppDirectory "C:\Users\LE\n8n\my-mcp-server"
nssm set mymcp AppEnvironmentExtra "PATH=C:\Users\LE\n8n\my-mcp-server\.venv\Scripts;%PATH%"
nssm start mymcp
```

### systemd (Linux)

See `deploy/mymcp.service` (not provided; one-line Unit file pointing at the venv's `mymcp`).

## Project layout

```
.
├── .env.example        # Sample env vars
├── .gitignore
├── .python-version     # Pinned to 3.11
├── cli.py              # mymcp CLI (cyclopts): operator + client commands
├── main.py             # FastMCP server definition
├── pyproject.toml      # Project metadata + dependencies + console_scripts
├── README.md
├── smoke_test.py       # Round-trip test using fastmcp.Client
└── uv.lock
```

## The `mymcp` CLI

`cli.py` is a single-file [cyclopts](https://github.com/BrianPugh/cyclopts) CLI registered as the `mymcp` console script. Two command groups:

### Server operator (in-process — imports `main.py`)

| Command | What it does |
|---|---|
| `mymcp serve [--transport stdio\|http\|sse] [--host …] [--port …]` | Run the server (wraps `mcp.run`) |
| `mymcp tools` | List registered tools as a table |
| `mymcp resources` | List registered resources as a table |
| `mymcp prompts` | List registered prompts as a table |
| `mymcp doctor [URL]` | Connect to a running server, ping it, report its catalog |

### MCP client (talks to a *running* server)

| Command | What it does |
|---|---|
| `mymcp call <tool> [--args-json '{…}' \| --args-file file.json] [--url …]` | Invoke a tool, print the result as JSON |
| `mymcp read <resource-uri> [--url …]` | Read a resource |
| `mymcp render <prompt> [--args-json '{…}' \| --args-file file.json] [--url …]` | Render a prompt template |

Default `--url` for every client command is `http://127.0.0.1:8000/mcp`.

### Examples

```bash
# Start the server in HTTP mode
mymcp serve --transport http --port 8000

# In another terminal:
mymcp tools                          # in-process catalog
mymcp doctor                         # health-check the running server
mymcp call add --args-json '{"a":2,"b":40}'
mymcp call add --args-file args.json # bulletproof on Windows / n8n Execute Command
mymcp read info://server
mymcp render greet --args-json '{"name":"n8n"}'
```

## Extending

Add tools with the `@mcp.tool` decorator, resources with `@mcp.resource("scheme://path")`, and prompts with `@mcp.prompt`. FastMCP generates the JSON schema for tool arguments from type hints, so prefer concrete types over `dict` whenever possible.

