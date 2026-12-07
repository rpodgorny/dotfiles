#!/bin/bash
# Replace the vendored repos with their latest upstream version.
# Review with git diff, then commit; the printed SHAs go in the message.
set -euo pipefail
cd "$(dirname "$0")"

rm -rf mattpocock-skills
mkdir mattpocock-skills
curl -fsSL https://github.com/mattpocock/skills/archive/main.tar.gz | tar xz --strip-components=1 -C mattpocock-skills
git ls-remote https://github.com/mattpocock/skills refs/heads/main

rm -rf playwright-cli
mkdir playwright-cli
curl -fsSL https://github.com/microsoft/playwright-cli/archive/main.tar.gz | tar xz --strip-components=1 -C playwright-cli
git ls-remote https://github.com/microsoft/playwright-cli refs/heads/main
