#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs a command inside the Sailfish SDK build engine's sb2 sandbox for
# $SAILFISH_SDK_TARGET (via sfdk on the host, or engine-exec.sh in the dev-sandbox VM).
set -euo pipefail

if [ "${IN_SAILFISH_SANDBOX:-}" = "true" ]; then
    exec "$(dirname "${BASH_SOURCE[0]}")/engine-exec.sh" sb2 -t "$SAILFISH_SDK_TARGET" "$@"
else
    exec "$SAILFISH_SDK_PATH/bin/sfdk" engine exec sb2 -t "$SAILFISH_SDK_TARGET" "$@"
fi
