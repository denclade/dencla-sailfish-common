#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# Loads every shipped QML file of the app on the emulator via qmlscene and
# reports parse errors. Checks what is installed, so dev:deploy comes first.
# Runs from the app's root through mise.
set -euo pipefail

EMULATOR="$(dirname "${BASH_SOURCE[0]}")/emulator.sh"
APP="$(sed -n 's/^Name:[[:space:]]*//p' rpm/harbour-*.spec | head -1)"
SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT

if [ -z "$APP" ] || [ ! -d qml ]; then
    echo "qml-parse-check: run it from the app's root (rpm/harbour-*.spec, qml/)" >&2
    exit 1
fi

FILES="$(cd qml && find . -name '*.qml' | sort \
    | sed 's|^\./|"file:///usr/share/'"$APP"'/qml/|; s|$|",|' | tr -d '\n' | sed 's/,$//')"

if [ -z "$FILES" ]; then
    echo "qml-parse-check: no .qml files found under qml/" >&2
    exit 1
fi

cat > "$SCRATCH/check.qml" <<QML
import QtQuick 2.0
import Sailfish.Silica 1.0

Item {
    width: 100
    height: 100
    Component.onCompleted: {
        var files = [$FILES]
        var bad = 0
        for (var i = 0; i < files.length; i++) {
            var component = Qt.createComponent(files[i])
            if (component.status === Component.Ready) {
                continue
            }
            // qmlscene cannot load a module the app registers in C++, and
            // components importing it then report "Type X unavailable".
            // Every component file is checked on its own, so only other
            // errors count.
            var lines = component.errorString().split("\\n")
            var real = lines.filter(function (line) {
                return line.trim() !== ""
                    && !/module "harbour\\.[^"]*" is not installed/.test(line)
                    && !/Type \\w+ unavailable/.test(line)
            })
            if (real.length > 0) {
                console.warn("FAIL " + files[i] + ": " + real.join(" | "))
                bad++
            } else {
                console.warn("SKIP " + files[i] + ": needs the app's C++ module")
            }
        }
        console.warn("checked " + files.length + " files, " + bad + " broken")
        quitTimer.start()
    }
    // Qt.quit() is ignored before qmlscene's event loop runs, so quit from it.
    Timer {
        id: quitTimer
        interval: 0
        onTriggered: Qt.quit()
    }
}
QML

remote="/tmp/$APP-${SCRATCH##*/}.qml"
"$EMULATOR" scp "$SCRATCH/check.qml" ":$remote" >/dev/null

# Only the output of this qmlscene counts. A timeout or a missing summary line
# is a failure even if single files have been loaded.
output=$("$EMULATOR" ssh "trap 'rm -f $remote' EXIT
    export XDG_RUNTIME_DIR=/run/user/100000 WAYLAND_DISPLAY=../../display/wayland-0
    export QT_LOGGING_TO_CONSOLE=1 QT_FORCE_STDERR_LOGGING=1
    timeout 120 qmlscene '$remote' 2>&1") || {
    printf '%s\n' "$output" >&2
    exit 1
}
printf '%s\n' "$output"
grep -Eq 'checked [1-9][0-9]* files, 0 broken$' <<< "$output"
