#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Attaches the delivery of an app release to its Forgejo release, the last
# step of the app's app-release workflow (docs/releasing.md, "CI"):
#
#   app-publish.sh v<version>      (from the app's root)
#
# Exactly what release:deploy puts into dist/<app>-<tag>/: one RPM per
# architecture, the source archive and SHA256SUMS. Environment and behaviour:
# forgejo-release.sh.
set -euo pipefail

die() {
    echo "app-publish: $*" >&2
    exit 1
}

[[ $# -eq 1 ]] || die "usage: $0 v<version>"
tag="$1"
[[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]] || die "'$tag' is no app release tag (v<version>)"
specs=(rpm/*.spec)
[[ ${#specs[@]} -eq 1 && -f ${specs[0]} ]] || die "expected exactly one rpm/*.spec; run it from the app's root"
app="$(basename "${specs[0]}" .spec)"
version="${tag#v}"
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
