# BlackKnightController Modules

Standalone companion modules and local AI tooling built alongside [BlackKnightController](https://github.com/auzieman/BlackKnightController-main).

## Modules

- **[`blackknight-relay/`](blackknight-relay/)** — A lightweight Python + LangGraph Chat Completions router for local `llama.cpp` servers and **Zed** (or any OpenAI-compatible client). Automatically counts prompt tokens against the backend's exact chat template, passes short turns straight through, and compacts oversized conversations + tool histories in chunks while preserving active tool-call IDs and reserving budget for the streamed reply.
- **[`port-monkey/`](port-monkey/)** — Example triage client that sends trimmed Debian cross-build failure logs to `blackknight-relay` and produces structured root-cause diagnoses and minimal packaging adaptation drafts.

## Quick Start (`blackknight-relay`)

```sh
cd blackknight-relay
RELAY_BACKEND=http://192.168.1.50:8088 RELAY_CONTEXT=16384 sh install.sh external
```

See [`blackknight-relay/README.md`](blackknight-relay/README.md) for architecture details, managed `llama.cpp` mode, LAN binding (`RELAY_BIND`), and Zed configuration.
