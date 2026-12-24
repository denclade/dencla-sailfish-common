#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# Sends a real tap, drag or keystroke to the emulator (720x1600) with vtouch,
# built on first use. Runs from the app's root through mise.
#
#   touch.sh tap <x> <y> | drag <x1> <y1> <x2> <y2> <hold_ms> | type <text>
set -euo pipefail

scripts="$(dirname "${BASH_SOURCE[0]}")"
if [ ! -x build/vtouch ] || [ "$scripts/vtouch.c" -nt build/vtouch ]; then
    mkdir -p build
    "$scripts/sb2-exec.sh" gcc -O1 -o build/vtouch "$scripts/vtouch.c"
fi
"$scripts/emulator.sh" scp build/vtouch :/tmp/vtouch
"$scripts/emulator.sh" ssh "chmod +x /tmp/vtouch && sudo /tmp/vtouch$(printf ' %q' "$@"); status=\$?; rm -f /tmp/vtouch; exit \$status"
