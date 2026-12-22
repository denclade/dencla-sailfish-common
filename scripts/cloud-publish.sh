#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Attaches the bundle of a server release to its Forgejo release, the last
# step of the app's release workflow (docs/releasing.md, "CI"):
#
#   cloud-publish.sh <service> cloud-v<version>      (from the app's root)
#
# Only dist/<service>-<tag>.tar.zst and its .sha256, both from
# cloud:release:deploy. Environment and behaviour: forgejo-release.sh.
set -euo pipefail

die() {
    echo "cloud-publish: $*" >&2
    exit 1
}

[[ $# -eq 2 ]] || die "usage: $0 <service> cloud-v<version>"
service="$1"
tag="$2"
[[ $tag =~ ^cloud-v[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]] \
    || die "'$tag' is no server release tag (cloud-v<version>); probe bundles are never published"
archive="$service-$tag.tar.zst"
[[ -f dist/$archive && -f dist/$archive.sha256 ]] || die "dist/$archive (+ .sha256) is missing; run cloud:release:deploy first"
(cd dist && sha256sum --quiet -c "$archive.sha256") || die "dist/$archive does not match its .sha256"

# shellcheck source=scripts/forgejo-release.sh
source "$(dirname "${BASH_SOURCE[0]}")/forgejo-release.sh"
forgejo_release "$tag" "${tag#cloud-v}" "Server bundle for d0b: app deploy $service $tag" "dist/$archive" "dist/$archive.sha256"
