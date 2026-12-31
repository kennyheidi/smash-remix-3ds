"""Fill assets/ from a release's rom.patch and your own Smash Remix 2.0.1 ROM, as the console does on first start.
Usage: unpack_rom_patch.py rom.patch smashremix-2.0.1.z64

Afterwards build_runtime.py uses this data as it is and leaves the installers of the added fighters alone.
"""
from pathlib import Path
import shutil
import subprocess
import sys

from build import OUT, ROOT


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    patch, rom = (Path(p).resolve() for p in sys.argv[1:])
    program = OUT / 'tmp/apply'
    subprocess.run(['cc', '-O2', '-I', ROOT / 'include', ROOT / 'tools/rompatch/apply.c', ROOT / 'src/rom_patch.c',
                    ROOT / 'src/vpk0.c', '-o', program], check=True)
    assets = ROOT / 'assets'
    assets.mkdir(exist_ok=True)
    subprocess.run([program, patch, rom, assets], check=True)
    shutil.copy2(patch, assets / 'rom.patch')
    print('Data is in', assets)


if __name__ == '__main__':
    main()
