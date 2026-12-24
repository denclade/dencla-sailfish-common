#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs a command inside the SDK build engine as mersdk, outside sb2.
#
# On the host this uses `sfdk engine exec`. The dev-sandbox VM
# (IN_SAILFISH_SANDBOX=true) has no sfdk, as that needs the host's docker, so
# this logs into the engine over ssh, which is all sfdk does for a command.
# The VM sees the app under /workspace, the engine by its host path;
# HOST_WORKSPACE_FOLDER (written by setup-host.sh, exported by mise)
# translates the working directory.
set -euo pipefail

if [ "${IN_SAILFISH_SANDBOX:-}" = "true" ]; then
    if [ -z "${HOST_WORKSPACE_FOLDER:-}" ]; then
        echo "HOST_WORKSPACE_FOLDER is not set -- run setup-host.sh (dencla-sailfish-common/scripts) from the app's root on the SDK host, then run the task through mise." >&2
        exit 1
    fi
    # This file is <app>/3rdparty/dencla-sailfish-common/scripts/engine-exec.sh.
    app_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
    case "$PWD/" in
        "$app_dir"/*) ;;
        *) echo "engine-exec.sh: run it from within $app_dir, the engine does not see $PWD" >&2; exit 2 ;;
    esac
    engine_cwd="${HOST_WORKSPACE_FOLDER}${PWD#"$app_dir"}"
    remote="cd $(printf '%q' "$engine_cwd") && exec env SAILFISH_SDK_TARGET=$(printf '%q' "$SAILFISH_SDK_TARGET")"
    remote+="$(printf ' %q' "$@")"
    exec ssh -p "${SAILFISH_ENGINE_PORT:-2222}" \
        -i "${SAILFISH_SDK_SSH_KEY:-$SAILFISH_SDK_PATH/vmshare/ssh/private_keys/sdk}" \
        -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o BatchMode=yes \
        "mersdk@${SAILFISH_ENGINE_HOST:-10.0.2.2}" "$remote"
else
    exec "$SAILFISH_SDK_PATH/bin/sfdk" engine exec env "SAILFISH_SDK_TARGET=$SAILFISH_SDK_TARGET" "$@"
fi
