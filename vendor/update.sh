#!/bin/bash
# Download the third-party repos listed below into vendor/<name>
# and commit each one that changed, recording the upstream commit.
# usage: vendor/update.sh [name...]   (no names = all)
set -euo pipefail

# name  github-repo  ref
SOURCES="
mattpocock-skills  mattpocock/skills  main
playwright-cli  microsoft/playwright-cli  main
"

cd "$(dirname "$0")/.."

update() {
    local name=$1 repo=$2 ref=$3
    local url="https://github.com/$repo.git"
    local sha
    sha=$(git ls-remote "$url" "$ref" | head -n1 | cut -f1)
    if [[ -z $sha ]]; then
        echo "error: $ref not found in $url" >&2
        exit 1
    fi

    local tmp
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' RETURN
    curl -fsSL "https://github.com/$repo/archive/$sha.tar.gz" \
        | tar xz --strip-components=1 -C "$tmp"

    rm -rf "vendor/$name"
    mv "$tmp" "vendor/$name"
    chmod 755 "vendor/$name"

    git add -A "vendor/$name"
    if git diff --cached --quiet -- "vendor/$name"; then
        echo "$name: up to date ($repo@${sha:0:7})"
        return
    fi
    git commit -q -m "vendor: update $name to $repo@$sha" -- "vendor/$name"
    echo "$name: updated to $repo@${sha:0:7}"
}

found=0
while read -r name repo ref; do
    [[ -z $name || $name == \#* ]] && continue
    if (( $# > 0 )) && [[ ! " $* " == *" $name "* ]]; then
        continue
    fi
    found=1
    update "$name" "$repo" "$ref"
done <<< "$SOURCES"

if (( ! found )); then
    echo "error: no matching source in $0: $*" >&2
    exit 1
fi
