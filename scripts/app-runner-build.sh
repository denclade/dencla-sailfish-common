#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
#
# The part of app-runner.sh inside its container: copies the checkout to
# ~/src and runs the app's own release:deploy there.
#
#   app-runner-build.sh <checkout> <tag> <snapshot: 0|1> [<the app's directory in it>]
set -euo pipefail

checkout="$1"
tag="$2"
snapshot="$3"
app_dir="${4:-}"
src="$HOME/src"

# Not with -a: the copy belongs to the SDK's user, or git and mise refuse it.
cp -r --preserve=mode,timestamps,links "$checkout" "$src"
cd "$src/$app_dir"
# A trial goes the whole way of a release; the tag moves only in this copy.
if [[ $snapshot == 1 ]]; then
    git tag --no-sign -f "$tag" >/dev/null
fi

(umask 077 && printf '%s\n' "$SAILFISH_PROVIDER_JSON" >legal/provider.local.json)
unset SAILFISH_PROVIDER_JSON

mise run release:deploy "$tag"
