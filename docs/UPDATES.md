# Updates inside the app

The 3DS and the Android version look for a newer version when they start, and install it if you say so.

| | 3DS | Android |
| --- | --- | --- |
| When | once a day, before the game starts, if Wi-Fi is on | at every start |
| Skip it | B; X leaves that version out | "Later" |
| Turn it off | touch-screen menu, 3DS Settings, *Look for updates* | - |
| Look now | *Look at next start* in the same place | start the app again |

Only the **empty** 3DS build can update itself, because it reads its data from the SD card. A build that carries the game data was made on your computer with your ROM; it only tells you that there is something newer.

On Android the system asks once whether this app may install updates.

## What it does

It reads one small text file, [`update.txt`](https://kennyheidi.github.io/smash-remix-3ds/update.txt), from this project's page. No name, number or setting is sent. Both the page and the downloads come over HTTPS with checked certificates, and a download is installed only if its size and SHA-256 are the ones on the page. Your ROM never leaves the device.

## For whoever publishes a version

1. Raise the version in `port/remix/remix_port_version.h` (3DS and PC) and give Android the same name and a higher version code.
2. Put the files into a GitHub release.
3. `python3 scripts/make-update-page.py 1.0.3 update.txt --news "What is new" --file cia-empty SmashRemix-Empty.cia URL --file rom.patch rom.patch URL --file apk SmashRemixPlus.apk URL`
4. Publish `update.txt` last, on the `gh-pages` branch. Whatever is not listed is not offered.

APKs must always be signed with the same key, or Android refuses the update.
