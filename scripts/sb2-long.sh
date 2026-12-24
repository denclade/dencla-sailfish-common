#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs a long-running command inside sb2 detached inside the build engine and
# polls for completion. Avoids long docker/ssh exec sessions being torn down
# mid-build, and stores logs in the engine's /tmp (sb2 gives every call a
# private /tmp).
#
# Usage: sb2-long.sh <command...>   (keeps the working directory)
set -euo pipefail

ENGINE_EXEC="$(dirname "${BASH_SOURCE[0]}")/engine-exec.sh"
LOG="/tmp/dencla-sb2-$$.log"
DONE="/tmp/dencla-sb2-$$.done"
CMD_ESCAPED="$(printf ' %q' "$@")"
TARGET_ESCAPED="$(printf '%q' "$SAILFISH_SDK_TARGET")"

"$ENGINE_EXEC" sh -c "
  nohup sh -c 'sb2 -t ${TARGET_ESCAPED}${CMD_ESCAPED} > ${LOG} 2>&1; echo \$? > ${DONE}' >/dev/null 2>&1 &
  echo started
" >/dev/null

while ! "$ENGINE_EXEC" test -f "$DONE" 2>/dev/null; do
    sleep 1
done
"$ENGINE_EXEC" cat "$LOG"
STATUS="$("$ENGINE_EXEC" cat "$DONE")"
"$ENGINE_EXEC" rm -f "$LOG" "$DONE" || true
exit "$STATUS"
