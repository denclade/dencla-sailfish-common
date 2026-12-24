#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# Prints the Rust version an app's core is built with, nothing for an app
# without Rust: the channel of rust/rust-toolchain.toml, in a monorepo that of
# the shared crates. Runs from the app's root.
set -euo pipefail

for file in rust/rust-toolchain.toml ../../crates/rust-toolchain.toml; do
    if [[ -f $file ]]; then
        sed -n 's/^channel *= *"\(.*\)" *$/\1/p' "$file"
        exit
    fi
done
