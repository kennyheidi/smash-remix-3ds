#!/usr/bin/env python3
"""Writes update.txt, the page the updaters read (docs/UPDATES.md).

make-update-page.py VERSION OUT --news "One line" ... --file KIND PATH URL ...
KIND: cia-empty (the 3DS build that reads everything from the SD card), rom.patch, apk."""
import argparse
import hashlib
from pathlib import Path

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('version')
ap.add_argument('out', type=Path)
ap.add_argument('--news', action='append', default=[], help='at most 44 characters, 8 lines')
ap.add_argument('--file', action='append', nargs=3, default=[], metavar=('KIND', 'PATH', 'URL'))
a = ap.parse_args()
if len(a.version.split('.')) != 3 or not all(x.isdigit() for x in a.version.split('.')):
    raise SystemExit('the version has to look like 1.0.1')
if len(a.news) > 8 or any(len(n) > 44 for n in a.news):
    raise SystemExit('the news do not fit on the 3DS screen')
lines = ['smash-remix-update 1', f'version {a.version}', *(f'news {n}' for n in a.news)]
for kind, path, url in a.file:
    if kind not in ('cia-empty', 'rom.patch', 'apk') or not url.startswith('https://github.com/') or len(url) > 250 or ' ' in url:
        raise SystemExit(f'not a file the updaters take: {kind} {url}')
    data = Path(path).read_bytes()
    lines.append(f'file {kind} {len(data)} {hashlib.sha256(data).hexdigest()} {url}')
a.out.write_text('\n'.join(lines) + '\n')
print(a.out.read_text(), end='')
