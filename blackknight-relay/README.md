# BlackKnight Relay

Run local coding chat in stock Zed. Relay fits oversized conversations into a
llama.cpp model's context by summarizing transcript chunks and reserving room
for a streamed reply. Short prompts go straight through after a token count.

## Install with Docker Compose

Run these commands from this directory on a host with Docker Compose v2.
Choose either an existing llama.cpp server or the bundled CPU inference server.

**Use an existing llama.cpp server**

```sh
RELAY_BACKEND=http://192.168.1.15:8088 sh install.sh external
```

Use a private IP reachable from the container and set `RELAY_CONTEXT` to the
server's effective context size per slot. The backend needs the llama.cpp
`/apply-template`, `/tokenize`, and Chat Completions endpoints. A host's
loopback address is separate from the Relay container's loopback address.

**Run both services**

```sh
RELAY_MODEL_FILE=/absolute/path/to/model.gguf sh install.sh managed
```

Supply a GGUF already on the Docker host. Compose mounts it read-only. For a
repeatable install, set `RELAY_LLAMA_IMAGE` to a known llama.cpp image digest.
The initial build and image pulls require network access.

Either command starts one Compose project, checks a real model completion,
then prints the address and Zed provider snippet. Set `RELAY_PORT` if port
18180 is occupied. You can keep your settings in a local `.env` based on
`relay.env.example`. Use the same mode and settings for `sh install.sh MODE check`
or `sh install.sh MODE down`. Render without starting services with
`sh install.sh MODE config`.

Relay publishes to host loopback. The managed llama.cpp service stays on the
Compose network. For a remote Docker host, forward the Relay port with SSH
before configuring your editor. Keep the unauthenticated API on loopback.
The shell installer can also run as a single Ansible command on a Docker host
after copying this directory.

## Install with BKC

From an environment configured for the BKC controller and worker:

```sh
bkc-cli trigger-pipeline --pipeline-id blackknight-relay \
  --input target_host=relay-host.example \
  --input target_user=deployer \
  --input backend_url=http://192.168.1.15:8088
```

For managed mode, replace `backend_url` with `install_mode=managed` and
`model_file=/absolute/path/to/model.gguf`. The target user needs BKC SSH key
access and permission to run Docker Compose. BKC uploads the same bundle,
runs the installer on the target, and records the endpoint, model, and
deployment directory after a successful completion.

## Connect Zed

Apply the printed `language_models` snippet to your Zed settings and select
**BlackKnight Relay** in a built-in Agent thread. If needed, connect the
llama.cpp provider in Agent Settings. For an OpenAI Chat Completions client,
use `http://127.0.0.1:18180/v1` and model ID `r730-agent`. The ID stays
compatible with existing configs.

To run directly with Python, install `requirements.txt` in a virtual
environment and run `python router.py --backend http://192.168.1.15:8088`.
That invocation binds to loopback. Pass `--zed-settings` to print the
provider snippet or `--install-zed PATH` to update an existing Zed JSONC
configuration after checking that Relay is running.

## Context handling

Relay accepts text Chat Completions. It preserves active tool-call IDs and
arguments when compacting tool results. Compact summaries can lose detail,
so keep the original thread and reattach exact source when a task depends on
it. Full tool use depends on the llama.cpp chat template and model. Relay logs
counts rather than transcript contents and retains no prompt data on disk.
