# `llama.cpp` Server Setup Notes for BlackKnight Relay

Everyone runs `llama.cpp` a little differently depending on their GPU, VRAM, and model of choice, so here are the practical setup notes and gotchas we hit getting **stock Zed + BlackKnight Relay** running smoothly against a dedicated `llama-server` host.

## 1. The #1 Gotcha: `-c` (Total Context) vs. `-np` (Parallel Slots)

`llama-server` divides its total KV cache (`-c`) evenly across `--parallel` (`-np`) slots:

```text
effective_context_per_slot = (-c) / (-np)
```

For example, with **`-c 32768 -np 2`**, each concurrent request slot gets **16,384 tokens** (`32768 / 2`).

Set **`RELAY_CONTEXT`** (and Zed's `max_tokens`) to the **per-slot** value (`16384`), *not* the combined `-c` value (`32768`). If `RELAY_CONTEXT` is higher than the slot size, `llama-server` will reject prompts right before Relay thinks it needs to chunk!

> **Tip:** You can verify your server's actual per-slot context at any time via `/props`:
> ```sh
> curl -s http://192.168.1.50:8080/props | python3 -m json.tool | grep -E 'n_ctx|total_slots'
> ```

## 2. Example `systemd` Unit (`llama-server.service`)

We run a Mixture-of-Experts model (`Qwen3-30B-A3B-Q4_K_M.gguf`, fast even with partial GPU offload + server RAM) under a dedicated `llama` user:

```ini
# /etc/systemd/system/llama-server.service
[Unit]
Description=llama.cpp OpenAI-Compatible API Server
After=network.target

[Service]
Type=simple
User=llama
Group=llama
WorkingDirectory=/opt/llama.cpp

ExecStart=/opt/llama.cpp/build/bin/llama-server \
  -m /opt/models/Qwen3-30B-A3B/Qwen3-30B-A3B-Q4_K_M.gguf \
  --host 0.0.0.0 --port 8080 \
  -c 32768 -np 2 --n-gpu-layers auto

Restart=on-failure
RestartSec=5
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
```

### Overriding flags cleanly with a drop-in

If you want to tune context size or switch models without editing the base unit:

```sh
sudo systemctl edit llama-server.service
```

```ini
# /etc/systemd/system/llama-server.service.d/10-auto-gpu.conf
[Service]
ExecStart=
ExecStart=/opt/llama.cpp/build/bin/llama-server \
  -m /opt/models/Qwen3-30B-A3B/Qwen3-30B-A3B-Q4_K_M.gguf \
  --host 0.0.0.0 --port 8080 \
  -c 32768 -np 2 --n-gpu-layers auto
```

```sh
sudo systemctl daemon-reload
sudo systemctl restart llama-server.service
```

- **`--n-gpu-layers auto`** is much safer than hardcoding `-ngl 99` on hybrid GPU + system-RAM boxes, especially after raising `-c` (larger KV cache eats extra VRAM).
- **`-np 2`** gives two slots so a second workstation (or a background triage script like `port-monkey`) doesn't starve your interactive Zed session.

## 3. Verifying Required Endpoints

BlackKnight Relay relies on four endpoints from `llama-server`:

| Endpoint | Used by Relay for |
| --- | --- |
| `GET /v1/models` | Discovering the loaded backend model ID |
| `GET /props` | Forwarding server metadata to Zed's `llama.cpp` provider |
| `POST /apply-template` + `POST /tokenize` | Counting exact prompt + tool-schema tokens before forwarding |
| `POST /v1/chat/completions` | Chunk summarization (`stream: false`) and final streamed replies |

Quick smoke check from your Relay host:

```sh
curl -fsS http://192.168.1.50:8080/v1/models
curl -fsS http://192.168.1.50:8080/props | head -c 300; echo
```

## 4. Zed Client Tip: Use the Native `llama.cpp` Provider

In Zed, prefer the built-in **`llama.cpp`** provider over `openai_compatible`:

- `openai_compatible` expects an API key stored in the desktop keyring (`gnome-keyring` / Secret Service), which fails on lightweight Linux window managers (like Enlightenment/EFL without a `logind` keyring unlock).
- The native **`llama.cpp`** provider talks directly to Relay's `/v1/models`, `/props`, and `/v1/chat/completions` with **zero API key required** and auto-discovers `r730-agent`.
- If Zed doesn't pick up an edited `settings.json` live, fully quit and relaunch Zed once.
