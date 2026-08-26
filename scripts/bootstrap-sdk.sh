#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
source "$ROOT/scripts/common.sh"
SDK="$ROOT/.deps/rexglue-sdk"

recvx_require_command git
recvx_require_command python3
mkdir -p "$ROOT/.deps"

if [[ ! -d "$SDK/.git" ]]; then
  recvx_run git clone --recursive "$RECVX_REXGLUE_REPOSITORY" "$SDK"
fi

head="$(git -C "$SDK" rev-parse HEAD 2>/dev/null || true)"
if [[ "$head" != "$RECVX_REXGLUE_COMMIT" && "$head" != "$RECVX_REXGLUE_COMMIT"* ]]; then
  recvx_run git -C "$SDK" fetch --all --tags
  recvx_run git -C "$SDK" checkout --detach "$RECVX_REXGLUE_COMMIT"
fi
recvx_run git -C "$SDK" submodule update --init --recursive
recvx_run python3 "$ROOT/scripts/ensure-rexglue-binary-patches.py" "$SDK"
recvx_run python3 "$ROOT/scripts/ensure-rexglue-timerqueue-blocking-wait.py" "$SDK"
recvx_run python3 "$ROOT/scripts/ensure-disruptorplus-blocking-wait-fix.py" "$SDK"
recvx_run python3 "$ROOT/scripts/ensure-rexglue-db16cyc-noop.py" "$SDK"
recvx_info "ReXGlue source ready: $SDK"
recvx_info "run ./build.sh to configure/build/install it"
