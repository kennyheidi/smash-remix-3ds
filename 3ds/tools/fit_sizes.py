"""The sizes of the added fighters whose files come from elsewhere, next to the cast they belong to. Everything on their
bodies goes along: where they can be hit, their hitboxes and their shields. Gex, Tifa and Shantae have theirs in their installers.
"""
import struct

import install_tifa as tifa
from install_pichu import payload, replace_file

# Fighter -> the size he came with, the size he gets.
SIZES = {0x62: (1.05, 0.84),        # Robert, as tall as Falcon and Samus
         0x61: (1.078, 0.96),       # Young Zelda, as tall as Young Link
         0x53: (1.05, 1.187)}       # Brian, as tall as Ness


def main():
    path = tifa.ASSETS / 'reloc.pak'
    blob, pak = (tifa.ASSETS / 'remix' / 'fighters.bin').read_bytes(), path.read_bytes()
    for fighter, (old, new) in SIZES.items():
        record = struct.unpack_from('<13I', blob, 16 + fighter * 0x80)
        data, intern, extern, deps = payload(pak, record[1])
        data, at = bytearray(data), record[11]
        size = struct.unpack_from('>f', data, at)[0]
        if min(abs(size - old), abs(size - new)) > 0.002:
            raise SystemExit(f'fighter {fighter:#x} has the size {size}, not {old}')
        struct.pack_into('>f', data, at, new)
        pak = replace_file(pak, record[1], bytes(data), intern, extern, deps)
    path.write_bytes(pak)
    print('Sizes:', ', '.join(f'{f:#x} {new}' for f, (_, new) in SIZES.items()))


if __name__ == '__main__':
    main()
