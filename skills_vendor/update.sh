#!/bin/bash
# Replace the vendored repos with their latest upstream version
# (release tag where upstream tags releases, otherwise main).
# Review with git diff, then commit; put the printed versions in the message.
set -euo pipefail
cd "$(dirname "$0")"

# latest release tag
tag=$(git ls-remote --tags --refs --sort=-v:refname https://github.com/mattpocock/skills 'v*' | sed -n '1s|.*refs/tags/||p')
rm -rf mattpocock-skills
mkdir mattpocock-skills
curl -fsSL https://github.com/mattpocock/skills/archive/refs/tags/$tag.tar.gz | tar xz --strip-components=1 -C mattpocock-skills
echo "mattpocock/skills $tag"

rm -rf playwright-cli
mkdir playwright-cli
curl -fsSL https://github.com/microsoft/playwright-cli/archive/main.tar.gz | tar xz --strip-components=1 -C playwright-cli
git ls-remote https://github.com/microsoft/playwright-cli refs/heads/main
