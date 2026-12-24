#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# Builds the app's Rust core for the target Qt Creator is about to build for,
# as a build step before CMake: cargo cannot run where CMake runs (sb2,
# engine-cargo.sh), so the library has to exist before. Without this step
# cmake/CheckRustFresh.cmake stops a build with an outdated core.
#
# An app that links a Rust core keeps scripts/ide-prebuild.sh, which only calls
# this one, so the build step survives a move of the submodule:
#
#     Projects -> Build & Run -> <kit> -> Build -> Add Build Step
#                                      -> Custom Process Step
#     Command:           %{sourceDir}/scripts/ide-prebuild.sh
#     Arguments:         <the kit's target, e.g. SailfishOS-5.1.0.11-aarch64>
#     Working directory: %{sourceDir}
#
# placed after the step that starts the build engine. Without an argument the
# target comes from .env. On the command line this is `mise run rust:build`.
set -euo pipefail

scripts="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$scripts/../../.."

# A setting from .env, else from its template. Qt Creator does not go through
# mise, so nothing has loaded them; read, not sourced: a config file is no
# script. No match and a missing .env are fine.
setting() {
    local file
    for file in .env.template .env; do
        if [ -f "$file" ]; then
            grep -hE "^$1=" "$file" || true
        fi
    done \
        | tail -1 | cut -d= -f2- | tr -d '"'"'"' ' \
        | sed "s|\\\$HOME|$HOME|g; s|\\\${HOME}|$HOME|g"
}

target="${1:-$(setting SAILFISH_SDK_TARGET)}"
if [ -z "$target" ]; then
    echo "ide-prebuild: no target given and none in .env -- pass one, e.g. SailfishOS-5.1.0.11-aarch64" >&2
    exit 1
fi
case "$target" in
    *-aarch64) triple=aarch64-unknown-linux-gnu ;;
    *-armv7hl) triple=armv7-unknown-linux-gnueabihf ;;
    *-i486)    triple=i686-unknown-linux-gnu ;;
    *)
        echo "ide-prebuild: no Rust triple known for target '$target'" >&2
        exit 1
        ;;
esac

# sfdk, for engine-exec.sh outside the dev-sandbox VM: the environment, .env,
# the one on PATH, else where the SDK installer puts it.
if [ -z "${SAILFISH_SDK_PATH:-}" ]; then
    SAILFISH_SDK_PATH="$(setting SAILFISH_SDK_PATH)"
fi
if [ -z "$SAILFISH_SDK_PATH" ] && command -v sfdk >/dev/null 2>&1; then
    SAILFISH_SDK_PATH="$(dirname "$(dirname "$(command -v sfdk)")")"
fi
SAILFISH_SDK_PATH="${SAILFISH_SDK_PATH:-$HOME/SailfishOS}"
if [ "${IN_SAILFISH_SANDBOX:-}" != "true" ] && [ ! -x "$SAILFISH_SDK_PATH/bin/sfdk" ]; then
    echo "ide-prebuild: no sfdk at $SAILFISH_SDK_PATH/bin/sfdk -- set SAILFISH_SDK_PATH in .env" >&2
    exit 1
fi

echo "ide-prebuild: $target -> $triple (sfdk in $SAILFISH_SDK_PATH)"
export SAILFISH_SDK_TARGET="$target" SAILFISH_SDK_PATH
exec "$scripts/engine-cargo.sh" rust build --release --target "$triple"
