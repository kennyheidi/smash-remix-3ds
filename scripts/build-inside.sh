#!/bin/bash
# What build-in-container.sh runs in the container.
set -euo pipefail
git config --global --add safe.directory '*'
python3 /source/3ds/tools/choose_fighters.py --check --without "${WITHOUT:-}"
cd /work
HAVE=smash-remix-3ds
[ -d $HAVE ] || git clone -q /source $HAVE
git -C $HAVE fetch -q /source HEAD && git -C $HAVE reset -q --hard FETCH_HEAD
git -C $HAVE submodule sync -q || true
RESET_SOURCES=1 $HAVE/scripts/setup-sources.sh /work      # the folder can be from an earlier version
cd $HAVE/3ds
cat > build-config.json <<J
{"devkitpro": "/opt/devkitpro", "llvm_bin": "/opt/llvm", "gcc_version": "$(/opt/devkitpro/devkitARM/bin/arm-none-eabi-gcc -dumpversion)",
 "picasso": "/opt/devkitpro/tools/bin/picasso", "3dsxtool": "/opt/devkitpro/tools/bin/3dsxtool", "bannertool": "/opt/cia/bannertool", "makerom": "/opt/cia/makerom",
 "rom": "/rom.z64", "battleship": "../../BattleShip-remix", "decomp": "../../BattleShip-remix/decomp"}
J
step() { echo "== $1"; shift; "$@" > /work/build.log 2>&1 || { tail -30 /work/build.log; echo "Failed. The whole log: build.log"; exit 1; }; }
step "Game data" python3 tools/unpack_rom_patch.py /rom.patch /rom.z64
step "Fighters" python3 tools/choose_fighters.py --without "${WITHOUT:-}"
step "Game code (some minutes)" python3 tools/build.py --prepare
step "Support code" python3 tools/build_support.py
step "Program" python3 tools/build_runtime.py --release
pack() { # profile, name, options
    local profile=$1 name=$2; shift 2
    step "$name" python3 tools/package.py --variant release --profile "$profile" "$@"
    step "Check $name" python3 tools/verify_package.py --profile "$profile" "$@"
    cp build/package/"$profile"*/smashremix*.cia "/work/$name"
}
case "$WHAT" in new|both) pack fresh SmashRemix-New3DS.cia --ask-rom;; esac
case "$WHAT" in old|both) pack old3ds SmashRemix-Old3DS.cia --ask-rom;; esac
case "$WHAT" in empty) pack empty SmashRemix-Empty.cia;; esac
