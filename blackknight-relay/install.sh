#!/bin/sh
set -eu

cd "$(dirname "$0")"
mode=${1:-external}
action=${2:-install}
set -- -f compose.yaml
case "$mode" in
    external) ;;
    managed) set -- "$@" -f compose.managed.yaml ;;
    *) echo "Usage: sh install.sh [external|managed] [install|check|down|config]" >&2; exit 2 ;;
esac

case "$action" in
    config) exec docker compose "$@" config ;;
    down) exec docker compose "$@" down ;;
    install)
        docker compose "$@" config -q
        docker compose "$@" up -d --build --remove-orphans --wait --wait-timeout 300
        ;;
    check) ;;
    *) echo "Unknown action: $action" >&2; exit 2 ;;
esac

docker compose "$@" exec -T relay python router.py --smoke-test
docker compose "$@" port relay 18180
docker compose "$@" exec -T relay sh -c 'python router.py --zed-settings --port "$RELAY_PORT" --context "$RELAY_CONTEXT"'
