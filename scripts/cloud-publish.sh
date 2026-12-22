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
# cloud:release:deploy. Creates the release unless it exists, with the
# changes from the tag's message as its text. Repeatable: a
# complete release stays as it is; if a broken run left one of the two files,
# both are replaced, because a new build has another checksum.
#
# FORGEJO_TOKEN       the workflow's job token
# FORGEJO_API         e.g. https://git.dencla.de/api/v1 (github.api_url)
# FORGEJO_REPOSITORY  <owner>/<repository> (github.repository)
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
: "${FORGEJO_TOKEN:?}" "${FORGEJO_API:?}" "${FORGEJO_REPOSITORY:?}"
archive="$service-$tag.tar.zst"
files=("$archive" "$archive.sha256")
[[ -f dist/$archive && -f dist/$archive.sha256 ]] || die "dist/$archive (+ .sha256) is missing; run cloud:release:deploy first"
(cd dist && sha256sum --quiet -c "$archive.sha256") || die "dist/$archive does not match its .sha256"

work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
# The token reaches curl through a private file, never through its command line.
(umask 077 && printf 'Authorization: token %s\n' "$FORGEJO_TOKEN" >"$work/auth")

# request METHOD URL [curl arguments]: the body lands in $work/body, the HTTP status in $status.
request() {
    local method="$1" url="$2"
    shift 2
    status="$(curl -sS -H "@$work/auth" -o "$work/body" -w '%{http_code}' -X "$method" "$url" "$@")" \
        || die "$method $url failed: no answer"
}

# Turns the text on stdin into the inside of a JSON string.
json_text() {
    tr -d '\000-\010\013-\037' | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/\t/ /g' | awk '{ printf "%s\\n", $0 }'
}

releases="$FORGEJO_API/repos/$FORGEJO_REPOSITORY/releases"
request GET "$releases/tags/$tag"
if [[ $status == 404 ]]; then
    prerelease=false
    [[ $tag != *-v*-* ]] || prerelease=true
    body="$(git tag --list --format='%(contents:body)' "$tag")"
    body="$(printf '%s\n' "${body:+$body$'\n'}" "Server bundle for d0b: app deploy $service $tag" | sed '/./,$!d' | json_text)"
    request POST "$releases" -H 'Content-Type: application/json' \
        --data "{\"tag_name\":\"$tag\",\"name\":\"$service ${tag#cloud-v}\",\"body\":\"$body\",\"prerelease\":$prerelease}"
    [[ $status == 201 ]] || die "creating the release $tag failed (HTTP $status): $(cat "$work/body")"
elif [[ $status != 200 ]]; then
    die "looking up the release $tag failed (HTTP $status): $(cat "$work/body")"
fi
# A release starts with its own id, nested objects follow.
id="$(grep -o '"id":[0-9]*' "$work/body" | head -n1 | cut -d: -f2)"
[[ -n $id ]] || die "the answer for release $tag carries no id"

request GET "$releases/$id/assets"
[[ $status == 200 ]] || die "listing the files of $tag failed (HTTP $status)"
# One line per asset "<id> <name>"; "id" comes first in each, "name" follows.
# A new release has none, then grep finds nothing.
present="$({ grep -oE '"(id|name)":("[^"]*"|[0-9]+)' "$work/body" || true; } | sed -E 's/^"id":/id /; s/^"name":"(.*)"$/name \1/' \
    | awk '$1 == "id" { id = $2 } $1 == "name" { print id, $2 }')"
stale=()
for file in "${files[@]}"; do
    asset="$(awk -v name="$file" '$2 == name { print $1 }' <<<"$present")"
    [[ -z $asset ]] || stale+=("$asset")
done
if [[ ${#stale[@]} -eq ${#files[@]} ]]; then
    echo "release $tag is complete, nothing changed"
    exit 0
fi
for asset in "${stale[@]}"; do
    request DELETE "$releases/$id/assets/$asset"
    [[ $status == 204 ]] || die "removing the incomplete upload failed (HTTP $status)"
done
for file in "${files[@]}"; do
    request POST "$releases/$id/assets?name=$file" -F "attachment=@dist/$file"
    [[ $status == 201 ]] || die "attaching $file failed (HTTP $status): $(cat "$work/body")"
    echo "attached $file"
done
