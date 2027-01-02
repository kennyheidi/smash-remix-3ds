# Smash Remix for Nintendo 3DS

An unofficial, free fan port of **[Smash Remix](https://github.com/JSsixtyfour/smashremix) 2.0.1**, the Super Smash Bros. (N64) mod, to homebrewed Nintendo 3DS systems. It runs natively, with stereoscopic 3D and a touch-screen menu, and adds eight fighters and two stages. The release page has a [video](../../releases).

DISCORD  https://discord.gg/NStJspR3Qg
YOUTUBE https://www.youtube.com/channel/UCi-I4z3oxasB7mNmiXij8kQ
It builds on [2gifts' Smash 64 port for the New 3DS](https://github.com/2gifts/smash64-3ds), whose history this repository keeps, and on [lucasliet's BattleShip Remix](https://github.com/lucasliet/BattleShip-remix). See [CREDITS.md](CREDITS.md).

> **AI disclaimer:** much of the code, moves, animations and model conversion added here was made with the help of AI (Claude by Anthropic), directed and play-tested by a person. The people and teams credited did not make or approve this version. Please do not send them bug reports about it.

> **Not affiliated** with or endorsed by Nintendo, HAL Laboratory, the Smash Remix team or any other company or project named here. Never for sale.

## You need your own ROM

[Release 1.0.3](https://github.com/kennyheidi/smash-remix-3ds/releases/tag/v1.0.3) has an empty CIA for New 3DS (copy `rom.patch` to `/3ds/remix/` as well) and an Android APK. You can also build it yourself with [docs/BUILD-REMIX.md](docs/BUILD-REMIX.md). No ROM is included. On first start the game asks for your **Smash Remix 2.0.1** ROM, checks it, and builds its data from it.

1. Make the ROM with the official [Smash Remix patcher](https://smashremix.net/patcher/) from your own copy of Super Smash Bros.
2. Copy it to the SD card as `/3ds/remix/<any name>.z64`. It must be exactly 65,536,000 bytes (SHA-256 `7efec9e0983656bb0219a23c511cd1505a5f84d524e50ad4284dc1c7eb4d1403`).
3. Install the CIA with FBI and start it. Building the data needs about 150 MB of free space and is done once. An update may do it again, so keep the ROM there.

Sound needs the DSP firmware of your own console (`/3ds/dspfirm.cdc`): Luma3DS, Rosalina menu, *Miscellaneous options*, *Dump DSP firmware*.

Data, saves and settings are in `/3ds/smashremix/`.

## What is added

- **Fighters:** Pichu, Cloud, Tifa, Gex, Brian (Quest 64), Shantae and Gilbert.
- **Stages:** Channel Surfing, after Gex 3's TV worlds, a floating IKEA, and KMART with shopping-cart platforms.
- **What changed:** [CHANGELOG.md](CHANGELOG.md). From 1.0.1 on, the 3DS and Android versions can look for updates themselves: [docs/UPDATES.md](docs/UPDATES.md).
- **3DS:** stereoscopic 3D with the percentages, stocks and series logos in front of the stage; Remix options, player panel and training menu on the touch screen; optional widescreen view; C-stick for smash attacks, tilts or jumping; tap jump on or off.
- **1P Game co-op** with a CPU partner.
- **Old 3DS / 2DS:** an experimental build of its own. It lags and is not fast.

There is no wireless or online play.

## Building

Use the [build page](https://kennyheidi.github.io/smash-remix-3ds/) or see [docs/BUILD-REMIX.md](docs/BUILD-REMIX.md). You need your ROM; the build script downloads [`rom.patch`](https://github.com/kennyheidi/smash-remix-3ds/releases/download/v1.0.3/rom.patch), the data of the added fighters and stages, by itself.

## Is your work in here?

If you made something that is used in this project and you don't want it included, it will be removed, even if it was shared publicly.

Email helenparker579@gmail.com or [open an issue](../../issues) with:

- what it is and where it is used
- something that shows it is yours, such as a link to the original post or project

If you are happy for it to stay but want the credit changed, write to the same address.

## Credits

| Who | What |
| --- | --- |
| izzitron | Main ideas person / Prompter |
| Justinbug | Social media poster / Port helper |
| Matheus | Old 3DS / Android tester |
| LinkTheQuagMaster | Funder of the project |
| Gilbert | His own fighter: idea, voice and skins |

Built on the work of the [Smash Remix team](https://github.com/JSsixtyfour/smashremix), [joaorb64](https://github.com/joaorb64/smashremix-plus-extra) (Smash Remix +EXTRA), [2gifts](https://github.com/2gifts/smash64-3ds) (Smash 64 for New 3DS), [lucasliet](https://github.com/lucasliet/BattleShip-remix) (BattleShip Remix), [JRickey](https://github.com/JRickey/BattleShip) (BattleShip), [VetriTheRetri](https://github.com/VetriTheRetri/ssb-decomp-re) (decompilation), [adv1100](https://github.com/adv1100/Brian-Quest64-Smash-Remix) (Brian), the SM64 3DS port, Harbour Masters and devkitPro. *Super Smash Bros.* is by HAL Laboratory and Nintendo. Everybody, with every fighter and stage: [CREDITS.md](CREDITS.md).

## Licences

This repository gives no blanket licence. Each part keeps its own: see [3ds/licenses](3ds/licenses) and [CREDITS.md](CREDITS.md). BattleShip's port code is MIT; the decompilation has no licence; the SM64 3DS graphics backend, which this port adapts, allows source redistribution but **not binary redistribution**. Characters, names, music and artwork belong to their owners.
