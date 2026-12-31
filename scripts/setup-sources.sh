#!/bin/bash
# Fetches the sources this port is built from, at the exact commits it was made with, and applies our patches.
#   scripts/setup-sources.sh [workspace]      default: the folder this repository is in
set -euo pipefail
R="$(cd "$(dirname "$0")/.." && pwd)"
W="$(mkdir -p "${1:-$R/..}" && cd "${1:-$R/..}" && pwd)"

fetch() { # folder, address, commit
    if [ ! -e "$1/.git" ]; then
        git init -q "$1"
        git -C "$1" remote add origin "$2"
        git -C "$1" fetch -q --depth 1 origin "$3"
        git -C "$1" checkout -q --detach FETCH_HEAD
    fi
    [ "$(git -C "$1" rev-parse HEAD)" = "$3" ] || { echo "$1 is not at $3" >&2; exit 1; }
}
apply() { # folder, patch
    if git -C "$1" apply --reverse --check "$R/patches/$2" 2>/dev/null; then echo "$2: already applied"; return; fi
    if [ "${RESET_SOURCES:-}" = 1 ]; then git -C "$1" checkout -q -- . && git -C "$1" clean -fdq; fi     # throws away what an earlier version patched
    git -C "$1" apply --whitespace=nowarn "$R/patches/$2"
    echo "$2: applied"
}
B="$W/BattleShip-remix"
fetch "$B" https://github.com/lucasliet/BattleShip-remix.git 16ca10e5cc6eeb6c6139e2c508ac1373fcdc3954
fetch "$B/decomp" https://github.com/lucasliet/ssb-decomp-re-remix.git 083c1410886b629206121b9a5c8a5098271d659e
fetch "$B/libultraship" https://github.com/lucasliet/libultraship-remix.git 9bafea38db79545f7c98fd212ef2339432d6108e
apply "$B" battleship-remix.patch
apply "$B/decomp" decomp.patch
apply "$B/libultraship" libultraship.patch
git -C "$R" submodule update --init --depth 1 3ds/vendor/BattleShip 3ds/vendor/sm64-3ds
git -C "$R/3ds/vendor/BattleShip" submodule update --init --depth 1 decomp libultraship

# Readers for the material of the added fighters. Only needed to rebuild those from their sources.
(cd "$R/workspace" && find . -name '*.py') | while read -r f; do
    [ -e "$W/$f" ] && continue
    mkdir -p "$W/$(dirname "$f")"
    sed "s#@WORKSPACE@#$W#g; s#@REPOSITORY@#$R#g" "$R/workspace/$f" > "$W/$f"
done
mkdir -p "$W/ikea" && cp -n "$R/workspace/ikea/"* "$W/ikea/"         # the photo behind the IKEA stage
mkdir -p "$W/kmart" && cp -n "$R/workspace/kmart/"* "$W/kmart/"      # and the one behind the KMART stage
echo "Ready. Next: 3ds/build-config.json, see docs/BUILD-REMIX.md"
