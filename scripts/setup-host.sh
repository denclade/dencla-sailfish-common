#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# Records the app's host path for the dev-sandbox VM: the build engine knows
# the tree by its host path, the VM by /workspace. mise exports the recorded
# path as HOST_WORKSPACE_FOLDER. Run it from the app's root on the SDK host,
# again after moving the checkout. Also creates .env from its template.
set -euo pipefail
if [[ ${IN_SAILFISH_SANDBOX:-} == true ]]; then
    echo "Run setup-host.sh on the SDK host, not inside the sandbox." >&2
    exit 1
fi
if [[ ! -s mise.toml ]]; then
    echo "setup-host.sh: run it from the app's root" >&2
    exit 2
fi
[[ -e .env || ! -e .env.template ]] || cp .env.template .env
mkdir -p .microvm-state
tmp=$(mktemp .microvm-state/host-workspace.XXXXXX)
trap 'rm -f "$tmp"' EXIT
pwd -P >"$tmp"
mv "$tmp" .microvm-state/host-workspace
