"""Make Mad Piano's black palette entries opaque.

The body, keys, and mouth store black as CI index 14. Those palettes leave
that entry at 0x0000, and the 3DS renderer discards the texels, so the piano
reads as gray and white. Opaque black is 0x0001.
"""
import struct
from pathlib import Path

from install_pichu import ASSETS, payload, replace_file

PIANO_CHARACTER = 2713
PALETTES = [
    0x3A00, 0x3A28, 0x3A50, 0x3A78, 0x3AA0, 0x3AC8,
    0x3AF0, 0x3B18, 0x3B40, 0x3B68, 0x3B90, 0x3BB8,
    0x3BE0, 0x3C08, 0x3C30, 0x3C58, 0x3C80, 0x3CA8,
    0x3CD0, 0x3CF8, 0x3D20, 0x3D48, 0x3D70, 0x3D98,
    0x43D8, 0x4810,
]
# Index 14 is the black body, keys, and mouth. Index 15 is unused on those
# palettes and is the black detail on the 0x4810 texture.
BLACK_INDEXES = (14, 15)


def fix_piano_black():
    pak_path = ASSETS / 'reloc.pak'
    pak = pak_path.read_bytes()
    data, intern, extern, deps = payload(pak, PIANO_CHARACTER)
    blob = bytearray(data)
    fixed = 0
    for off in PALETTES:
        if off + 32 > len(blob):
            raise SystemExit(f'piano palette {off:#x} is outside the character file')
        for index in BLACK_INDEXES:
            entry = off + index * 2
            if struct.unpack_from('>H', blob, entry)[0] == 0:
                struct.pack_into('>H', blob, entry, 0x0001)
                fixed += 1
    if not fixed:
        print('Mad Piano black palettes already opaque')
        return
    pak = replace_file(pak, PIANO_CHARACTER, bytes(blob), intern, extern, deps)
    pak_path.write_bytes(pak)
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    print('Mad Piano black palettes fixed:', fixed)


if __name__ == '__main__':
    fix_piano_black()
