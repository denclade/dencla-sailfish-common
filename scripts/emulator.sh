#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# ssh and scp to the Sailfish OS Emulator, as defaultuser with the SDK's key:
# 127.0.0.1:2223 on the host, 10.0.2.2:2223 from inside the dev-sandbox VM
# (its sailfish profile sets SAILFISH_EMULATOR_HOST/-PORT and
# SAILFISH_SDK_SSH_KEY there).
#
#   emulator.sh ssh [-t] [<command>]
#   emulator.sh scp <src>... <dest>    remote paths start with ':'
set -euo pipefail

host="${SAILFISH_EMULATOR_HOST:-127.0.0.1}"
port="${SAILFISH_EMULATOR_PORT:-2223}"
opts=(
    -i "${SAILFISH_SDK_SSH_KEY:-$SAILFISH_SDK_PATH/vmshare/ssh/private_keys/sdk}"
    -o StrictHostKeyChecking=no
    -o UserKnownHostsFile=/dev/null
    -o LogLevel=ERROR
)

case "${1:-}" in
    ssh)
        shift
        tty=()
        if [ "${1:-}" = "-t" ]; then
            tty=(-t)
            shift
        fi
        exec ssh -p "$port" "${opts[@]}" "${tty[@]}" "defaultuser@$host" "$@"
        ;;
    scp)
        shift
        args=()
        for arg in "$@"; do
            case "$arg" in
                :*) args+=("defaultuser@$host$arg") ;;
                *) args+=("$arg") ;;
            esac
        done
        exec scp -P "$port" "${opts[@]}" "${args[@]}"
        ;;
    *)
        echo "usage: $0 ssh [-t] [<command>] | scp <src>... <dest>" >&2
        exit 2
        ;;
esac
