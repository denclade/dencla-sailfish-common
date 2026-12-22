#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Runs a mise task of the app on the release runner, which has Docker but
# neither mise nor Python (docs/releasing.md, "CI"):
#
#   cloud-runner.sh <task> [arguments]      (from the checkout's root)
#
# The image is the runner's node:24-trixie (git, curl, Python 3) plus zstd
# for the bundle and mise, which installs the app's [tools]. The task runs as
# the caller, so deploy/ and dist/ belong to the runner, not to root. HOME
# lies beside the checkout: it keeps the tools between the steps without
# dirtying the work tree.
set -euo pipefail

BASE="docker.io/library/node:24-trixie"
IMAGE="localhost/dencla-cloud-runner:24-trixie"

[[ $# -gt 0 ]] || { echo "usage: $0 <task> [arguments]" >&2; exit 2; }
[[ -f mise.toml ]] || { echo "cloud-runner: run it from the app's root" >&2; exit 1; }
command -v docker >/dev/null || { echo "cloud-runner: docker not found; this script is for the release runner" >&2; exit 1; }

docker build -q -t "$IMAGE" - >/dev/null <<EOF
FROM $BASE
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends zstd && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://mise.run | MISE_INSTALL_PATH=/usr/local/bin/mise sh
EOF

home="$(dirname "$PWD")/release-home"
mkdir -p "$home"
exec docker run --rm --init --user "$(id -u):$(id -g)" -v "$PWD:/src" -w /src -v "$home:/home/release" \
    -e HOME=/home/release -e CI=true -e MISE_YES=1 -e MISE_TRUSTED_CONFIG_PATHS=/src \
    "$IMAGE" mise run "$@"
