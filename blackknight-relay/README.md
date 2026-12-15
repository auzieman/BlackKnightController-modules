# BlackKnight Relay

Run local coding chat in stock **Zed** (or any OpenAI Chat Completions client) against a local `llama.cpp` server without blowing past the model's context window.

Relay counts exact prompt tokens via `llama.cpp`'s `/apply-template` and `/tokenize` endpoints:
- **Fits in budget:** normalizes model and generation settings, skips compaction and streams the reply untouched.
- **Exceeds budget:** runs a deterministic **LangGraph** chunking pass (`router.py`) that preserves the active user turn and tool-call IDs, ranks and trims oversized tool schema sets, summarizes older conversation slices into a compact carry-forward evidence record, and reserves room for the streamed completion.


## Experimental model chooser and blind arena

From this directory, use two already running llama.cpp servers. Replace the ports and contexts with your effective per-slot values. Both servers must be reachable at startup. This example uses host Python, so the existing Compose deployment can stay on 18180.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python router.py --port 18181 --backend http://127.0.0.1:8088 --context 8192 \
  --route reviewer http://127.0.0.1:8089 16384
```

In a second terminal in this directory, run

```sh
curl -s http://127.0.0.1:18181/v1/models
python arena.py --port 18181 r730-agent reviewer
```

For ordinary chat, point an OpenAI Chat Completions client at http://127.0.0.1:18181/v1 and set the model field to r730-agent or reviewer. Omission selects r730-agent. Multi-route mode rejects unknown aliases. Single-route mode retains legacy string alias handling. Each route uses the first model advertised by its server. The discovery list shows aliases while completion responses retain backend IDs. The /props endpoint and Zed settings helper still describe the primary route. No editor changes are required for the terminal arena.

Arena sends the same single-line prompt to both configured endpoints sequentially in randomized order. Use a short prompt that fits both windows. Vote A, B, tie or skip to reveal aliases and wall times. Outputs can identify their author. The terminal prints the selection without saving votes, executing tools or changing defaults. Distinct aliases can point to the same model, so check the servers first. The global lock remains in place to limit GPU contention.

Try the [sample rounds and scoring key](.agents/skills/relay-review/prompts.md). See [review workflow](.agents/skills/relay-review/SKILL.md) and [engineering rules](AGENTS.md). Stop the experimental process with Ctrl-C.

Protected system, developer and active user messages remain verbatim. Oversized active tool results are considered largest first. If the assembled request cannot fit, Relay returns HTTP 400.

## Architecture Overview

```mermaid
flowchart LR
    Zed["Zed / OpenAI Client (llama.cpp provider)"] -->|"/v1/models, /props, /v1/chat/completions"| Relay["BlackKnight Relay router.py (:18180)"]
    CLI["CLI Tools (e.g. port-monkey)"] -->|"/v1/chat/completions"| Relay
    Relay -->|"/apply-template and /tokenize"| Llama["llama-server (:8080, -c 32768 -np 2 = 16K/slot)"]
    Relay -->|"Chunk summaries and final prompt"| Llama
    Llama -->|"SSE token stream"| Relay
    Relay -->|"SSE token stream"| Zed
```

## How `router.py` Fits Oversized Prompts

```mermaid
flowchart TD
    In["Incoming /v1/chat/completions"] --> Count["Count exact tokens via /apply-template + /tokenize"]
    Count --> Check{"prompt_tokens <= context - max_tokens - margin?"}
    Check -- "Yes (fast path)" --> Forward["Forward normalized request and stream reply directly"]
    Check -- "No (oversized)" --> Split["Split into fixed system, older history, and active turn"]
    Split --> Tools{"Tools push over budget?"}
    Tools -- "Yes" --> Rank["Rank tools by tool_choice, task overlap, and read helpers (keep up to 4)"]
    Tools -- "No" --> Active
    Rank --> Active{"Need to shrink active tool results?"}
    Active -- "Yes" --> CompAct["Summarize large outputs via LangGraph chunk loop (preserve tool_call_id)"]
    Active -- "No" --> Older
    CompAct --> Older{"Older turns present?"}
    Older -- "Yes" --> CompOld["LangGraph chunk loop (binary-fit slices into carry-forward record)"]
    Older -- "No" --> Reverify
    CompOld --> Reverify["Re-count assembled prompt against slot budget"]
    Reverify --> Stream["Forward compact prompt and stream reply to client"]
```

1. **Exact token budgeting:** Calls `llama-server`'s `/apply-template` + `/tokenize` rather than guessing character ratios.
2. **Smart tool trimming:** When tool schemas alone blow the budget, ranks tools by `tool_choice`, relevance to the current user prompt, and core read-only file-discovery helpers (`read_file`, `grep`, `find_path`, `list_directory`).
3. **Chunked carry-forward memory:** Uses a LangGraph `StateGraph` loop (`chunk_graph`) with binary-shrinking chunk windows to compress older turns (and oversized tool outputs while keeping `tool_call_id` / arguments intact) into a concise evidence record (`enable_thinking: false` during summarization).
4. **Native `llama.cpp` metadata pass-through:** Serves `/v1/models`, `/props`, and `/v1/chat/completions` so stock Zed's built-in `llama.cpp` provider auto-discovers the model with no API key or keyring required.

> **Setting up `llama-server`?** See [`docs/llama-cpp-setup.md`](docs/llama-cpp-setup.md) for our `systemd` unit, `-c` vs. `-np` per-slot context math, `--n-gpu-layers auto`, and endpoint smoke checks.

## Install with Docker Compose

Run from this directory on a host with Docker Compose v2. Choose either an existing `llama.cpp` server or the bundled CPU inference server.

**Use an existing `llama.cpp` server:**

```sh
RELAY_BACKEND=http://192.168.1.50:8088 RELAY_CONTEXT=16384 sh install.sh external
```

Use a private LAN IP reachable from the container and set `RELAY_CONTEXT` to your `llama-server`'s effective context size **per slot** (for example, `16384` when running `llama-server -c 32768 -np 2`). The backend needs `llama.cpp`'s `/apply-template`, `/tokenize`, `/props`, and `/v1/chat/completions` endpoints.

**Run both Relay and a bundled `llama.cpp` server:**

```sh
RELAY_MODEL_FILE=/absolute/path/to/model.gguf sh install.sh managed
```

Supply a GGUF already on the Docker host (mounted read-only). For a repeatable install, pin `RELAY_LLAMA_IMAGE` to a known `llama.cpp` image digest.

Settings can be kept in a local `.env` based on `relay.env.example`. Use `sh install.sh MODE check`, `down`, or `config` to test, stop, or render the Compose stack.

### Loopback vs. Trusted LAN Binding

By default, Relay binds to **`127.0.0.1:18180`** (`RELAY_BIND=127.0.0.1`). For remote machines, either forward port `18180` over SSH or, on a trusted private LAN (for example, serving a laptop or Linux workstation on your home network), set `RELAY_BIND=0.0.0.0` in `.env`. Never expose the unauthenticated Relay API to the public Internet.

## Connect Zed (Native `llama.cpp` Provider)

Add the `llama.cpp` provider block to Zed's `settings.json` (no API key needed):

```json
{
  "language_models": {
    "llama.cpp": {
      "api_url": "http://127.0.0.1:18180",
      "auto_discover": true,
      "available_models": [
        {
          "name": "r730-agent",
          "display_name": "BlackKnight Relay",
          "max_tokens": 16384
        }
      ]
    }
  }
}
```

*(Replace `127.0.0.1` with your LAN host IP if using `RELAY_BIND=0.0.0.0`.)*

Or run directly with Python in a virtual environment:

```sh
python router.py --backend http://192.168.1.50:8088 --context 16384
python router.py --zed-settings --context 16384
python router.py --install-zed ~/.config/zed/settings.json --context 16384
```

## Install with BlackKnightController (BKC)

```sh
bkc-cli trigger-pipeline --pipeline-id blackknight-relay \
  --input target_host=relay-host.example \
  --input target_user=deployer \
  --input backend_url=http://192.168.1.50:8088
```

For managed mode, pass `install_mode=managed` and `model_file=/absolute/path/to/model.gguf`.

## Security & Context Notes

- `Backend` enforces plain HTTP private LAN/loopback origins only (no redirects, no proxies, no public internet SSRF targets).
- Logs token/chunk counts only — retains zero prompt or transcript data on disk.
- Compacted summaries can lose fine-grained detail across very long threads; reattach exact source files when making precision edits.
