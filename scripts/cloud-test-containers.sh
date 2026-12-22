#!/bin/sh
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
#
# The cloud:test:containers task (docs/releasing.md):
#
#   cloud-test-containers.sh <service>
#
# Builds every role from deploy/ (cloud:build or cloud:release:deploy
# first) and starts it as locked down as on d0b: read-only, no
# capabilities, no new privileges, UID 1000; volumes become throwaway
# tmpfs, the environment comes from Environment= only, never real secrets.
# Then the quadlet's HealthCmd must pass and the process must run as 1000.
# Runs from the app's root; uses Podman >= 5 like d0b or, where that is
# missing (the release runner), Docker. CONTAINER_TOOL picks one.

set -eu
[ $# -eq 1 ] || { echo "usage: $0 <service>" >&2; exit 2; }
service=$1
[ -f deploy/MANIFEST ] || { echo "no deploy/ - run cloud:build or cloud:release:deploy first" >&2; exit 1; }

if [ -n "${CONTAINER_TOOL:-}" ]; then tool=$CONTAINER_TOOL
elif command -v podman >/dev/null; then tool=podman
elif command -v docker >/dev/null; then tool=docker
else echo "neither podman nor docker found" >&2; exit 1; fi
case $tool in
    podman) pull=--pull=always; userns=--userns=keep-id:uid=1000,gid=1000 ;;
    # Without a user namespace the image's USER 1000:1000 counts; the UID check proves it.
    docker) pull=--pull; userns= ;;
    *) echo "CONTAINER_TOOL=$tool: podman or docker" >&2; exit 2 ;;
esac

set --
if [ -s deploy/containers/build.env ]; then
    while IFS= read -r l; do case $l in ''|'#'*) ;; *) set -- "$@" --build-arg "$l" ;; esac; done <deploy/containers/build.env
fi
rc=0
for q in deploy/containers/quadlets/"$service"-*.container; do
    r=${q##*/"$service"-}; r=${r%.container}
    name="t-$service-$r"
    "$tool" build -q "$pull" "$@" -f "deploy/containers/$r.Containerfile" -t "localhost/$service-$r:test" deploy >/dev/null
    opts="--read-only --cap-drop=all --security-opt=no-new-privileges $userns --tmpfs /tmp"
    for v in $(sed -n 's/^Volume=//p' "$q"); do opts="$opts --tmpfs $(echo "$v" | cut -d: -f2):mode=1777"; done
    grep -qx 'RunInit=true' "$q" && opts="$opts --init"
    for e in $(sed -n 's/^Environment=//p' "$q"); do opts="$opts --env $e"; done
    "$tool" rm -f "$name" >/dev/null 2>&1 || true
    # shellcheck disable=SC2086
    "$tool" run -d --name "$name" $opts "localhost/$service-$r:test" >/dev/null
    hc=$(sed -n 's/^HealthCmd=//p' "$q")
    # Up to 60 s for the health check, like a slow first start on d0b.
    ok=
    for _ in $(seq 1 30); do
        # shellcheck disable=SC2086
        if "$tool" exec "$name" $hc >/dev/null 2>&1; then ok=1; break; fi
        sleep 2
    done
    if [ -n "$ok" ] && [ "$("$tool" exec "$name" id -u)" = 1000 ]; then
        echo "ok     $r"
    else
        echo "FAILED $r"; "$tool" logs --tail 20 "$name"; rc=1
    fi
    "$tool" rm -f "$name" >/dev/null
done
exit $rc
