# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Files for a Forgejo release, sourced by cloud-publish.sh and app-publish.sh.
# The caller defines die(). From the workflow:
#
# FORGEJO_TOKEN       the workflow's job token
# FORGEJO_API         e.g. https://git.dencla.de/api/v1 (github.api_url)
# FORGEJO_REPOSITORY  <owner>/<repository> (github.repository)
: "${FORGEJO_TOKEN:?}" "${FORGEJO_API:?}" "${FORGEJO_REPOSITORY:?}"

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

# forgejo_release TAG VERSION NOTE FILE...: creates the release unless it
# exists and attaches the files. Its title is the tag: app and server of one
# repository may have the same version. Its text is the changes from the tag's
# message, then NOTE. Repeatable: a complete release stays as it is; if a
# broken run left only some of the files, all are replaced, because a new
# build has other checksums.
forgejo_release() {
    local tag="$1" version="$2" note="$3"
    shift 3
    local releases prerelease body id present stale asset file name
    releases="$FORGEJO_API/repos/$FORGEJO_REPOSITORY/releases"
    request GET "$releases/tags/$tag"
    if [[ $status == 404 ]]; then
        prerelease=false
        [[ $version != *-* ]] || prerelease=true
        body="$(git tag --list --format='%(contents:body)' "$tag")"
        body="$(printf '%s\n' "${body:+$body$'\n'}" "$note" | sed '/./,$!d' | json_text)"
        request POST "$releases" -H 'Content-Type: application/json' \
            --data "{\"tag_name\":\"$tag\",\"name\":\"$tag\",\"body\":\"$body\",\"prerelease\":$prerelease}"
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
    for file in "$@"; do
        asset="$(awk -v name="${file##*/}" '$2 == name { print $1 }' <<<"$present")"
        [[ -z $asset ]] || stale+=("$asset")
    done
    if [[ ${#stale[@]} -eq $# ]]; then
        echo "release $tag is complete, nothing changed"
        return 0
    fi
    for asset in "${stale[@]}"; do
        request DELETE "$releases/$id/assets/$asset"
        [[ $status == 204 ]] || die "removing the incomplete upload failed (HTTP $status)"
    done
    for file in "$@"; do
        name="${file##*/}"
        request POST "$releases/$id/assets?name=$name" -F "attachment=@$file"
        [[ $status == 201 ]] || die "attaching $name failed (HTTP $status): $(cat "$work/body")"
        echo "attached $name"
    done
}
