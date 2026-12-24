#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs a cargo command in the SDK build engine and waits for it, outside sb2:
# rustc from rustup hangs there. C compiler and linker still go through sb2,
# sb2-cc.sh for the phone triples and sb2-host-cc.sh for i686, which is also
# what build scripts and proc macros run as.
#
# cargo is started detached and polled for, as in sb2-long.sh: a docker or ssh
# exec that runs for minutes gets torn down before the command is finished.
#
# The toolchain is the i686 one of the version rust-version.sh names; the
# engine has to have it installed.
#
# Usage: engine-cargo.sh <manifest directory, from the app's root> <cargo args...>
set -euo pipefail

scripts="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# This file is <app>/3rdparty/dencla-sailfish-common/scripts/engine-cargo.sh.
cd "$scripts/../../.."
[ $# -ge 2 ] || { echo "usage: $0 <manifest directory> <cargo args...>" >&2; exit 2; }
manifest_dir="$1"
shift

# The engine sees the app at its host path.
app="${HOST_WORKSPACE_FOLDER:-$PWD}"
wrappers="$app/3rdparty/dencla-sailfish-common/scripts"
version="$("$scripts/rust-version.sh")"
[ -n "$version" ] || { echo "engine-cargo.sh: no rust-toolchain.toml names the Rust version (see rust-version.sh)" >&2; exit 1; }
toolchain="$version-i686-unknown-linux-gnu"
log="/tmp/dencla-cargo-$$.log"
finished="/tmp/dencla-cargo-$$.done"

if ! "$scripts/engine-exec.sh" sh -c "test -x \$HOME/.rustup/toolchains/$toolchain/bin/cargo"; then
    echo "engine-cargo.sh: the build engine does not answer or has no Rust toolchain $toolchain (the app's docs/build.md)." >&2
    exit 1
fi

"$scripts/engine-exec.sh" sh -c "
  export PATH=\$HOME/.rustup/toolchains/$toolchain/bin:\$PATH
  export CARGO_TARGET_DIR='$app/rust/target'
  export CARGO_TARGET_I686_UNKNOWN_LINUX_GNU_LINKER='$wrappers/sb2-host-cc.sh'
  export CC_i686_unknown_linux_gnu='$wrappers/sb2-host-cc.sh'
  export CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_LINKER='$wrappers/sb2-cc.sh'
  export CC_aarch64_unknown_linux_gnu='$wrappers/sb2-cc.sh'
  export CARGO_TARGET_ARMV7_UNKNOWN_LINUX_GNUEABIHF_LINKER='$wrappers/sb2-cc.sh'
  export CC_armv7_unknown_linux_gnueabihf='$wrappers/sb2-cc.sh'
  cd '$app/$manifest_dir'
  nohup sh -c 'cargo$(printf ' %q' "$@") > $log 2>&1; echo \$? > $finished' >/dev/null 2>&1 &
  echo started
" >/dev/null

while ! "$scripts/engine-exec.sh" test -f "$finished" 2>/dev/null; do
    sleep 1
done
"$scripts/engine-exec.sh" cat "$log"
status="$("$scripts/engine-exec.sh" cat "$finished")"
"$scripts/engine-exec.sh" rm -f "$log" "$finished" || true
exit "$status"
