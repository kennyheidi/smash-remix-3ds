# Building Smash Remix for 3DS

> **You need `rom.patch`**, the data of the added fighters and stages that is not in the ROM: [download it from the release](https://github.com/kennyheidi/smash-remix-3ds/releases/download/v1.0.2/rom.patch). SHA-256 `a0fc1ee7438d7e88a46c2329382112b1f787f6bac2683334ea8f6b2ec8e7dc93`.

## The short way

The [build page](https://kennyheidi.github.io/smash-remix-3ds/) checks your files and writes the command for you. With Git and Podman or Docker installed:

```bash
scripts/build-in-container.sh /path/to/smashremix-2.0.1.z64 download new
```

`download` fetches `rom.patch` from the release and checks it; a path to your own copy works too. Then `new`, `old`, `both`, or `empty` (a CIA without any data, which reads the ROM and `rom.patch` from `/3ds/remix/` on the SD card). Tested on Linux with Podman. The rest of this page does the same by hand.

### Without some fighters

```bash
scripts/build-in-container.sh --without tifa,gex /path/to/smashremix-2.0.1.z64 download new
```

The [build page](https://kennyheidi.github.io/smash-remix-3ds/) writes this line for you. By hand it is `python3 tools/choose_fighters.py --without tifa,gex` in `3ds/`, before `tools/build.py`; without `--without`, everybody is back. The names:

`marina dr-mario luigi mario donkey-kong link samus captain-falcon ganondorf sonic dedede young-link ness yoshi kirby fox pikachu jigglypuff falco sheik goemon crash wario peach bowser wolf conker mewtwo marth banjo`, and from the "+" list `dark-samus lucas peppy slippy roy dr-luigi lanky-kong dragon-king ebisumaru mad-piano pichu young-zelda gilbert cloud tifa gex brian shantae`.

These fighters, with their Japanese, European and polygon versions, are gone from the select screens, Random, the title screen's demos, Remix 1P and All-Star. If too few are left for a mode, some opponents come more than once. Fixed line-ups stay as they are: the classic 1P Game, bosses, the Kirby team, the "how to play" film, the 12 Character Battle presets and the Characters screen. The CIA does not get smaller, because fighters share data. At least four have to stay, one of them from the grid.

Built on 64-bit Linux. You need Python 3.10+ with `3ds/requirements.txt`, a C compiler, Git, the tools listed in [BUILD-3DS.md](BUILD-3DS.md) (devkitARM with libctru and citro3d, LLVM, picasso, 3dsxtool, bannertool, makerom) and your own Smash Remix 2.0.1 ROM.

The scripts call the LLVM programs by their Windows names (`clang.exe`, `clang++.exe`, `ld.lld.exe`, `llvm-ar.exe`, `llvm-nm.exe`, `llvm-objcopy.exe`, `llvm-ranlib.exe`). On Linux, put small shell scripts with those names in one folder that start the real programs, and set `llvm_bin` to it.

## 1. Sources

```bash
git clone YOUR_COPY_OF_THIS_REPOSITORY smash-remix-3ds
cd smash-remix-3ds
scripts/setup-sources.sh
```

This puts BattleShip Remix, its decompilation and libultraship next to the repository, at fixed commits, and applies `patches/`. The game code of the added fighters and stages is in those patches.

## 2. Configuration

Copy `3ds/build-config.example.json` to `3ds/build-config.json`, set the tool paths, and add:

```json
"battleship": "../../BattleShip-remix",
"decomp": "../../BattleShip-remix/decomp",
"rom": "/path/to/smashremix-2.0.1.z64"
```

Relative paths count from `3ds/`, where the commands below are run.

## 3. Data

The quickest way is `rom.patch` (see above). It holds only what is not in the ROM:

```bash
cd 3ds
python3 tools/unpack_rom_patch.py /path/to/rom.patch /path/to/smashremix-2.0.1.z64
```

The other way starts from the original material: Torch's `.o2r` of the ROM (`remix_o2r`, made by BattleShip Remix's own build), then `tools/assets_remix.py`, and each fighter's own files in the workspace folder. `tools/install_*.py` say what they read. Those files are not provided.

## 4. Build

```bash
python3 tools/build.py --prepare     # --prepare only the first time
python3 tools/build_support.py
python3 tools/build_runtime.py --release
python3 tools/package.py --variant release --ask-rom                   # New 3DS
python3 tools/package.py --variant release --ask-rom --profile old3ds  # Old 3DS
```

The CIAs are in `build/package/fresh-ask/` and `build/package/old3ds-ask/`. Without `--ask-rom` the CIA contains the finished data, ROM data included: for yourself only, never share it.

`tools/verify_package.py` takes the same `--ask-rom` and `--profile` and checks the result.

## How the first start works

`tools/make_rom_patch.py` compares the finished data with the ROM. Whatever is in the ROM, as stored, unpacked, or with its words turned round, becomes a "copy from here" command; the rest is stored. `src/rom_setup.c` looks for the ROM on the SD card and `src/rom_patch.c` follows the commands, so the console ends up with byte-identical files. Every file is checked at the end.
