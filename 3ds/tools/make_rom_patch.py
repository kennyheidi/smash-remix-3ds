"""Write rom.patch: everything the game needs besides the player's own Smash Remix 2.0.1 ROM.

The cooked files are compared with the ROM; what comes from it is stored as "copy from here", so the patch
holds none of it. The console rebuilds the files on first start (src/rom_patch.c, src/rom_setup.c).
Usage: make_rom_patch.py OUT.patch [--check]
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from build import OUT, ROOT, UPSTREAM

ROM_SHA256 = '7efec9e0983656bb0219a23c511cd1505a5f84d524e50ad4284dc1c7eb4d1403'
LAST = 'bottom-ui.bin'   # drawn from the finished pack


def packed_files():
    rows = set()
    for path in sorted((UPSTREAM / 'yamls/remix').glob('reloc*.yml')):
        for m in re.finditer(r'offset: (0x\w+)\n  size: (0x\w+)\n(?:  .*\n)*?  # compressed: True\n'
                             r'  # decompressed_size: (0x\w+)', path.read_text()):
            rows.add(tuple(int(v, 16) for v in m.groups()))
    return sorted(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out', type=Path)
    ap.add_argument('--check', action='store_true', help='rebuild the files on this computer and compare them')
    args = ap.parse_args()
    rom = Path(json.loads((ROOT / 'build-config.json').read_text())['rom'])
    if hashlib.sha256(rom.read_bytes()).hexdigest() != ROM_SHA256:
        raise SystemExit(f'{rom} is not Smash Remix 2.0.1')
    data = OUT / 'romfs'
    files = sorted(p.relative_to(data).as_posix() for p in data.rglob('*') if p.is_file())
    files.remove(LAST)
    files.append(LAST)
    flags = ['-O2', '-I', ROOT / 'include']
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tmp = Path(tmp)
        run = lambda *a: subprocess.run([str(v) for v in a], check=True)
        (tmp / 'packed.txt').write_text(''.join('%x %x %x\n' % row for row in packed_files()))
        run('gcc', '-c', *flags, ROOT / 'src/vpk0.c', '-o', tmp / 'vpk0.o')
        run('g++', *flags, ROOT / 'tools/rompatch/make_patch.cpp', tmp / 'vpk0.o', '-o', tmp / 'make')
        run(tmp / 'make', rom, tmp / 'packed.txt', args.out, data, OUT / 'bottom-ui.recipe', *files)
        if args.check:
            run('gcc', *flags, '-Wall', ROOT / 'tools/rompatch/apply.c', ROOT / 'src/rom_patch.c', tmp / 'vpk0.o', '-o', tmp / 'apply')
            run(tmp / 'apply', args.out, rom, tmp / 'made')
            run('diff', '-r', data, tmp / 'made')
            print('Rebuilt files are identical')


if __name__ == '__main__':
    main()
