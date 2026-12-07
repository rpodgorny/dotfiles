#!/bin/bash
# Link the vendored skills listed below into the agents' skill directories,
# and drop links to vendored skills that no longer exist.
# Re-run after changing the list or after update.sh.
set -euo pipefail
cd "$(dirname "$0")"
src=$(pwd)

skills=(
    mattpocock-skills/skills/engineering/ask-matt
    mattpocock-skills/skills/engineering/code-review
    mattpocock-skills/skills/engineering/codebase-design
    mattpocock-skills/skills/engineering/diagnosing-bugs
    mattpocock-skills/skills/engineering/domain-modeling
    mattpocock-skills/skills/engineering/grill-with-docs
    mattpocock-skills/skills/engineering/implement
    mattpocock-skills/skills/engineering/improve-codebase-architecture
    mattpocock-skills/skills/engineering/pr
    mattpocock-skills/skills/engineering/prototype
    mattpocock-skills/skills/engineering/retro
    mattpocock-skills/skills/engineering/setup-matt-pocock-skills
    mattpocock-skills/skills/engineering/tdd
    mattpocock-skills/skills/engineering/to-tickets
    mattpocock-skills/skills/engineering/triage
    mattpocock-skills/skills/engineering/wayfinder
    mattpocock-skills/skills/productivity/grill-me
    mattpocock-skills/skills/productivity/grilling
    mattpocock-skills/skills/productivity/handoff
    mattpocock-skills/skills/productivity/teach
    mattpocock-skills/skills/productivity/to-questionnaire
    mattpocock-skills/skills/productivity/wait-what
    mattpocock-skills/skills/productivity/writing-for-agents
    playwright-cli/skills/playwright-cli
)

for dest in ~/.claude/skills ~/.agents/skills; do
    mkdir -p "$dest"
    find "$dest" -maxdepth 1 -xtype l -lname "$src/*" -printf "removed %p\n" -delete
    for skill in "${skills[@]}"; do
        name=$(basename "$skill")
        if [[ ! -f $skill/SKILL.md ]]; then
            echo "error: $src/$skill has no SKILL.md" >&2
            exit 1
        fi
        if [[ -e $dest/$name && ! -L $dest/$name ]]; then
            echo "error: $dest/$name exists and is not a symlink" >&2
            exit 1
        fi
        ln -sfnv "$src/$skill" "$dest/$name"
    done
done
