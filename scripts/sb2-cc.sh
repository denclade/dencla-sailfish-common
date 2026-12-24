#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# The target's C compiler and linker for cargo, which runs outside sb2
# (engine-cargo.sh): sb2 maps gcc to the target's cross compiler with its
# sysroot. Runs inside the build engine.
exec sb2 -t "$SAILFISH_SDK_TARGET" gcc "$@"
