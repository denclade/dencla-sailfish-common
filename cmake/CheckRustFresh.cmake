# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# Refuses to link a Rust core that is missing or older than its sources.
#
# A build step, not a configure check: Qt Creator configures a project before
# it runs any build step, so a configure-time failure would fire before the
# pre-build step (scripts/ide-prebuild.sh) that fixes it.
#
# For a custom target the app depends on:
#   cmake -DLIB=<the .a> -DSOURCE_LIST=<file of paths> -DSOURCE_ROOT=<dir>
#         -P ${DENCLA_COMMON_SOURCE_DIR}/cmake/CheckRustFresh.cmake

set(fix "  Build it:  mise run rust:build:release <this kit's Sailfish target>\n"
        "  or:        scripts/ide-prebuild.sh <this kit's Sailfish target>\n\n"
        "cargo cannot run inside sb2, where every step of an RPM build runs. For Qt Creator\n"
        "add scripts/ide-prebuild.sh as a build step of the kit (the app's docs/build.md).\n")

if(NOT EXISTS "${LIB}")
    message(FATAL_ERROR "\n${LIB}\nis missing: cargo has not built the Rust core for this target yet.\n\n" ${fix})
endif()

file(STRINGS "${SOURCE_LIST}" sources)
# An equal timestamp is fine: a fresh checkout stamps every file at once.
set(stale "")
foreach(source IN LISTS sources)
    if(NOT "${LIB}" IS_NEWER_THAN "${source}")
        list(APPEND stale "${source}")
    endif()
endforeach()
if(NOT stale)
    return()
endif()

list(LENGTH stale count)
list(GET stale 0 first)
file(RELATIVE_PATH first "${SOURCE_ROOT}" "${first}")
message(FATAL_ERROR "\n${LIB}\nis older than its sources: ${count} file(s) changed since it was built, "
                    "starting with ${first}.\n\n" ${fix})
