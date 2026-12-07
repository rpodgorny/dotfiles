#!/bin/bash
# Link every skill in this directory into the agents' skill directories,
# and drop links to skills that no longer exist here.
# Re-run after adding, removing or renaming a skill.
set -euo pipefail
cd "$(dirname "$0")"
src=$(pwd)

for dest in ~/.claude/skills ~/.agents/skills; do
    mkdir -p "$dest"
    find "$dest" -maxdepth 1 -xtype l -lname "$src/*" -printf "removed %p\n" -delete
    for skill_md in */SKILL.md; do
        name=${skill_md%/SKILL.md}
        if [[ -e $dest/$name && ! -L $dest/$name ]]; then
            echo "error: $dest/$name exists and is not a symlink" >&2
            exit 1
        fi
        ln -sfnv "$src/$name" "$dest/$name"
    done
done
