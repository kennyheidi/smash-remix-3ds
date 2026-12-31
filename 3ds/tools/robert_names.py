"""Robert's select screen names in the game's own lettering: his (he is shown as Gilbert), and one for each named skin.

Runs after install_robert_moves, whose restore brings back install_robert's first
name. remixSkin in remix_added_fighters.h holds the skins' sprite offsets.
"""
import struct
from pathlib import Path

from install_pichu import payload, reloc_slots, replace_file, sprite_buffer, write_chain, write_sprite

PAK = Path(__file__).resolve().parents[1] / 'assets' / 'reloc.pak'
NAMES, NAME = 0x11, 0x284DC
# Letters of names already on the select screen: sprite, first and last column.
LETTERS = {'R': (0x1838, 22, 29), 'O': (0x1838, 35, 44), 'B': (0x28E8, 24, 31), 'E': (0x35B0, 13, 19),
           'T': (0x1A428, 30, 35), 'G': (0x1F228, 2, 11), 'X': (0x25B8, 20, 28), 'M': (0x1838, 3, 13),
           'L': (0x1B18, 3, 8), 'I': (0x1B2C8, 32, 35), 'C': (0x1B2C8, 36, 42), 'S': (0x1B2C8, 3, 11), 'F': (0x25B8, 3, 10)}
# GEX is the fighter Gex's own plate (remix_css_data.h). The Google skin's is added by install_shantae.py, behind all others.
WORDS = ('GILBERT', 'GEX', 'MICROSOFT')
NAME_BLOCK = 68 + 16 + 72 * 16      # sprite, bitmap, pixels


def name_plate(names, intern, word):
    """72x16 IA8 pixels of `word` in the game's own lettering."""
    out, x = bytearray(72 * 16), 2
    for i, ch in enumerate(word):
        if ch == 'G' and i and word[i - 1] == 'O':
            x -= 2      # both are round: their shadows may overlap
        off, first, last = LETTERS[ch]
        sp, sprite, bitmap, nbytes = sprite_buffer(names, intern, off)
        raw, w = bytes(names[bitmap.buf_off:bitmap.buf_off + nbytes]), bitmap.width_img
        if sprite.attr & 0x200:
            raw = sp.apply_swizzle(raw, w, bitmap.actualHeight, 8, 'port_current')
        for y in range(12):
            for c in range(first, last + 1):
                at = y * 72 + x + c - first
                out[at] = max(out[at], raw[y * w + c])
        x += last - first + (len(word) < 8)     # long names share their edge columns
    return bytes(out)


def main():
    pak = PAK.read_bytes()
    names, intern, extern, deps = payload(pak, NAMES)
    if len(names) != NAME + NAME_BLOCK:
        raise SystemExit(f'name file length {len(names):#x} is not {NAME + NAME_BLOCK:#x}')
    data, slots = bytearray(names), reloc_slots(names, intern)
    places = [NAME + n * NAME_BLOCK for n in range(len(WORDS))]
    for dst in places[1:]:
        data += names[NAME:NAME + NAME_BLOCK]
        slots += [((dst + 52) // 4, (dst + 68) // 4), ((dst + 68 + 8) // 4, (dst + 84) // 4)]
    write_chain(data, slots)
    for word, at in zip(WORDS, places):
        write_sprite(data, intern, at, name_plate(names, intern, word))
        struct.pack_into('>h', data, at + 4, 72)
        struct.pack_into('>h', data, at + 68, 72)     # the bitmap too, or its last column smears
    PAK.write_bytes(replace_file(pak, NAMES, bytes(data), intern, extern, deps))
    print('Robert names:', ', '.join(WORDS))


if __name__ == '__main__':
    main()
