#!/bin/bash
# Builds the CIA with nothing installed but Git and Podman or Docker.
#   scripts/build-in-container.sh ROM ROM_PATCH [new|old|both|empty] [output folder]
# ROM: your own Smash Remix 2.0.1 .z64. ROM_PATCH: rom.patch, the data that is not in the ROM.
# new and old: for New and Old 3DS. empty: a CIA without data, which reads both files from /3ds/remix on the SD card.
# The CIA is for yourself: the licence of its graphics backend does not allow sharing it.
set -euo pipefail
R="$(cd "$(dirname "$0")/.." && pwd)"
stop() { echo "$*" >&2; exit 1; }
[ $# -ge 2 ] || { sed -n '2,7p' "$0"; exit 1; }
[ -f "$1" ] || stop "No ROM at $1"
[ -f "$2" ] || stop "No rom.patch at $2"
ROM="$(realpath "$1")"; PATCH="$(realpath "$2")"; WHAT="${3:-new}"
case "$WHAT" in new|old|both|empty) ;; *) stop "Choose new, old, both or empty, not $WHAT";; esac
OUT="${4:-$R/../smash-remix-build}"; mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
echo "7efec9e0983656bb0219a23c511cd1505a5f84d524e50ad4284dc1c7eb4d1403  $ROM" | sha256sum -c --status || stop "That is not an unchanged Smash Remix 2.0.1 ROM (.z64)."
ENGINE="${ENGINE:-$(command -v podman || command -v docker || true)}"
[ -n "$ENGINE" ] || stop "Install Podman or Docker first."
WHO=(); case "$ENGINE" in *docker*) WHO=(--user "$(id -u):$(id -g)");; esac

echo "Tools (about 2 GB, only the first time)"
$ENGINE build -t smash-remix-3ds-tools -f "$R/scripts/Containerfile" "$R/scripts"
$ENGINE run --rm --security-opt label=disable "${WHO[@]}" -e HOME=/tmp -e WHAT="$WHAT" \
    -v "$OUT:/work" -v "$R:/source:ro" -v "$ROM:/rom.z64:ro" -v "$PATCH:/rom.patch:ro" smash-remix-3ds-tools bash /source/scripts/build-inside.sh
echo "Done: $OUT"; ls -l "$OUT"/*.cia
