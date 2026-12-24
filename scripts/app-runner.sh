#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Builds an app release on the release runner, which has Docker but neither
# the Sailfish SDK nor mise (docs/releasing.md, "CI"):
#
#   app-runner.sh v<version>     release:deploy of the tagged HEAD
#   app-runner.sh --snapshot     the same for any HEAD, as a trial
#
# From the app's root in a clean checkout with its submodules; the app may be
# a directory of a monorepo, which is then built as a whole. The delivery
# lands in the app's dist/<app>-<tag>/ as with release:deploy.
#
# SAILFISH_PROVIDER_JSON  the publisher's details, the content of
#                         legal/provider.local.json
# RELEASE_TAG_PREFIX      what precedes the version in the tag (default v)
set -euo pipefail

die() {
    echo "app-runner: $*" >&2
    exit 1
}

[[ $# -eq 1 ]] || die "usage: $0 <tag> | --snapshot"
command -v docker >/dev/null || die "docker not found; this script is for the release runner"
[[ -n ${SAILFISH_PROVIDER_JSON:-} ]] \
    || die "SAILFISH_PROVIDER_JSON is not set; add it as an Actions secret of the organisation (docs/releasing.md, CI)"
export SAILFISH_PROVIDER_JSON
specs=(rpm/*.spec)
[[ ${#specs[@]} -eq 1 && -f ${specs[0]} ]] || die "expected exactly one rpm/*.spec; run it from the app's root"
[[ -z $(git status --porcelain --ignore-submodules=none) ]] || die "the working tree is not clean; the build uses HEAD only"
app="$(basename "${specs[0]}" .spec)"
snapshot=0
tag="$1"
if [[ $tag == --snapshot ]]; then
    snapshot=1
    tag="${RELEASE_TAG_PREFIX:-v}$(awk '$1 == "Version:" { print $2; exit }' "${specs[0]}")"
fi

common="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
repository="$(git rev-parse --show-toplevel)"
app_dir="$(git rev-parse --show-prefix)" # empty, or with a slash at its end
image="localhost/$app-release-builder"
# Without the versions: zypper takes the newest of the target anyway.
requires="$(awk '$1 == "BuildRequires:" { print $2 }' "${specs[0]}" | sort -u | tr '\n' ' ')"
# Empty for an app without a Rust core; the image then has no toolchain.
rust="$("$common/scripts/rust-version.sh")"
echo "app-runner: preparing $image (the first run on a runner loads about 5 GB)" >&2
docker build -q -t "$image" --build-arg "BUILD_REQUIRES=$requires" --build-arg "RUST_VERSION=$rust" \
    "$common/release" >/dev/null \
    || die "building the image $image failed, see above"

# The build works on a copy inside the container, as the SDK's own user; only
# the finished delivery comes back.
container="$(docker create -e SAILFISH_PROVIDER_JSON -v "$repository:/checkout:ro" -v "$common/scripts:/runner:ro" "$image" \
    bash /runner/app-runner-build.sh /checkout "$tag" "$snapshot" "$app_dir")"
trap 'docker rm -f "$container" >/dev/null' EXIT
docker start -a "$container" || die "the build failed, see above"

out="dist/$app-$tag"
rm -rf -- "$out"
mkdir -p dist
docker cp -q "$container:/home/mersdk/src/$app_dir$out" dist/
(cd "$out" && sha256sum --quiet -c SHA256SUMS) || die "the delivery in $out is damaged"
echo "app-runner: ready in $out"
