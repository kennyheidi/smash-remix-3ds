# Changelog

## 1.0.3 (2026-12-31)

- Young Zelda was removed. Her author rudely requested it. She is gone from the game, from `rom.patch` and from the source; everyone else is as before.
- `rom.patch` is a new one: update it together with the game.

## Build page (2026-12-31)

- Choose your fighters: untick the ones you do not want on the build page, or give `scripts/build-in-container.sh` the option `--without tifa,gex`. See docs/BUILD-REMIX.md.
- Building again in a folder with an earlier version of the sources works.

## 1.0.2 (2026-12-31)

**Shantae**
- Neutral special: hold B to charge the fireball. It grows in front of her, up to 2.6 times its size, and hits harder: 9% for a tap, 22% fully charged, with more knockback. After one second of charging it goes off by itself. She shouts "Fireball!" when it flies.
- The fireball passes through walls.

**Gex**
- Fixed: the character select screen called him "GOOGLE" in 1.0.1.

**Gex and Shantae**
- Fixed: the shield sank into the floor when the stick was held, for example when shielding out of a run. It now tilts with the stick as everyone else's does.

**CPU opponents**
- The CPUs that play the added fighters (Pichu, Young Zelda, Gilbert, Cloud, Tifa, Gex, Brian and Shantae) know the real reach and timing of their moves. Before, they judged them by another fighter's.
- At level 10 they keep the up special for follow-ups and recoveries, short hop into aerials, fast fall, and use their projectiles from a distance.
- Level 10 Tifa puts out her orb first, on opponents who lie down, land or come near, and follows it with up smash, Dolphin Blow, up tilt or a dash attack. She uses the suplex against shields.

**PC and Android**
- After an update the app makes its file size cache anew. A cache from another version could crash a match while loading.
- Android crash reports have a call stack.

**Menu**
- *What's New* in the About page: the main changes of this version and all earlier ones.
- 3DS: a fidget spinner on the touch screen, in the options menu (SELECT). It turns while you play and counts the spins of the match and of all time.

## 1.0.1 (2026-12-31)

**Shantae**
- New forward smash: she winds up, leans far back and lashes her ponytail forward. The very tip is the sweet spot (20%), the rest of the ponytail hits for 15%.
- New up tilt: the pillow from her side tilt, swung over her head.
- Up special: invincible for the first 3 frames.
- Grab comes out on frame 6, as Sheik's does.
- The shield button cancels her dash attack.
- Neutral special in the air no longer holds her up. The fireball lasts 8 frames longer.
- Her portrait and bottom-screen icon are purple instead of blue.

**Gex**
- Down air: one voice line per use, not one for every bounce.
- His own victory music, from *Gex 3*.

**Tifa**
- Up special reaches further ahead.

**Gilbert**
- The Gex skin is replaced by a Google skin, with its own name and icons.

**New stage: KMART.** The platforms are shopping carts, and the two at the sides roll. "Movement" on the stage select screen turns that off.

**1P modes with a partner**
- All-Star with three opponents can be finished: the third waits and drops in when one of the others is knocked out.
- All-Star rest area: a computer partner stays where it is and leaves the heart containers to you.
- Out of stocks? START takes one from your partner, in 1P Game and All-Star.

**Settings (touch screen on 3DS, menu on PC and Android)**
- *Reset the match*: starts the current match or 1P stage again, for when something is stuck.
- *Cheat: KO everyone*: every character on screen loses a stock, in any mode.
- *Keep High Scores On*: scores count even with options that normally switch them off.

**Updates inside the app (3DS and Android)**
- The game looks for a newer version when it starts and installs it if you say so. [How it works](docs/UPDATES.md).
- Android: the app now makes its game data on the phone, from your own Smash Remix 2.0.1 ROM.

**Everywhere**
- The version number is on the title screen and the About page, and in the CIA's version number.

## 1.0

First release.
