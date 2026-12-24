#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# C compiler and linker for i686, the build engine's own architecture: the
# i486 target of the same SDK release as SAILFISH_SDK_TARGET. cargo needs it
# for whatever runs in the engine (build scripts, proc macros), even when it
# builds for a phone; the phone's cross compiler rejects -m32.
exec sb2 -t "${SAILFISH_SDK_TARGET%-*}-i486" gcc "$@"
