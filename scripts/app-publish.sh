#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Attaches the delivery of an app release to its Forgejo release, the last
# step of the app's app-release workflow (docs/releasing.md, "CI"):
#
#   app-publish.sh <tag>      (from the app's root)
#
# Exactly what release:deploy puts into dist/<app>-<tag>/: one RPM per
# architecture, the source archive and SHA256SUMS. RELEASE_TAG_PREFIX is what
# precedes the version in the tag (default v). Further environment and
# behaviour: forgejo-release.sh.
set -euo pipefail

die() {
    echo "app-publish: $*" >&2
    exit 1
}

[[ $# -eq 1 ]] || die "usage: $0 <tag>"
tag="$1"
prefix="${RELEASE_TAG_PREFIX:-v}"
version="${tag#"$prefix"}"
[[ $tag == "$prefix$version" && $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]] \
    || die "'$tag' is no app release tag ($prefix<version>)"
specs=(rpm/*.spec)
[[ ${#specs[@]} -eq 1 && -f ${specs[0]} ]] || die "expected exactly one rpm/*.spec; run it from the app's root"
app="$(basename "${specs[0]}" .spec)"
release="$(awk '$1 == "Release:" { print $2; exit }' "${specs[0]}")"
dist="dist/$app-$tag"
files=("$app-$version-$release".{aarch64,armv7hl,i486}.rpm "$app-$version-source.tar.bz2")
[[ -f $dist/SHA256SUMS ]] || die "$dist is missing; run release:deploy first"
(cd "$dist" && sha256sum -- "${files[@]/#/./}" | LC_ALL=C sort -k2 | cmp -s - SHA256SUMS) \
    || die "$dist is incomplete or does not match its SHA256SUMS"

# shellcheck source=scripts/forgejo-release.sh
source "$(dirname "${BASH_SOURCE[0]}")/forgejo-release.sh"
forgejo_release "$tag" "$version" "Sailfish OS: aarch64 for current phones, armv7hl for older ones, i486 for the emulator." \
    "${files[@]/#/$dist/}" "$dist/SHA256SUMS"
