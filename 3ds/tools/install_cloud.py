"""Install Cloud from the local EXTRA ROM as fighter 0x63.

Runs after install_pichu_extras and before append_extra_gfx. install_robert_moves restores
the pack, fighters.bin and the RAM image earlier in the same build, so this always starts
from a set without Cloud. Everything written here stays in the local cooked assets.
"""
import re
import struct
from pathlib import Path

from PIL import Image

from install_pichu import (append_files, ia8_image, payload, reloc_slots, replace_file, rgba5551, sprite_buffer,
                           write_chain, write_sprite)
from install_pichu_extras import write_bank
from install_robert_moves import RELOC_CPP, RELOC_H
from install_yzelda import RAM_BASE, ROM, ExtraRom, motion_rows, relocate_scripts, remap_row
from work_paths import WORKSPACE

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
ART = WORKSPACE / 'smash3ds/remix/upstream/extra_characters/Cloud'
SYMBOLS = WORKSPACE / 'BattleShip-remix/port/remix/remix_symbols.h'
CLOUD, LINK = 0x63, 0x05
THEME = 375     # the first free song
BASE_FIGHTERS = 99

# EXTRA ROM: files, and tables in its RAM image.
MAIN, CHARACTER, BEAM_HIT, BEAM_GRAPHIC, LAST_ANIM = 0x165B, 0x165C, 0x165D, 0x165E, 0x16CB
MAIN_MOTIONS, MAIN_COUNT = 0x804E5A90, 220
MENU_MOTIONS, MENU_COUNT = 0x804E66E0, 14
EXTRA_ID = 0x50
EXTRA_DEFAULT_COSTUMES = 0x804AC830
ATTR = 0x754

# Appended sprites. The C side holds the offsets: remix_css_data.h and remix_added_fighters.h.
PORTRAITS, PORTRAIT, PORTRAIT_SOURCE, PORTRAIT_FLASH = 0xA05, 0x33CC4, 0x30AA8, 0x860
NAMES, NAME, NAME_SOURCE = 0x11, 0x29358, 0x256A0
LOGOS, LOGO, LOGO_SOURCE = 0x14, 0x104C0, 0x32B8
MODELS, MODELS_SIZE = 0x23, 0xF6F8
EMBLEM = (0xF598, 0xF6A0, 0xF6F8)       # model, material and colour animation in the ROM's file
CARDS, CARD, CARD_SOURCE = 0xC, 0xE610, 0xCB50


def add_sprite(pak, fid, at, source, pixels_first, linear, size):
    """Append a copy of the sprite at `source` with new pixels, so that its header lands on `at`."""
    data, intern, extern, deps = payload(pak, fid)
    _, sprite, _, _ = sprite_buffer(data, intern, source)
    header, bitmap = data[source:source + 68], data[sprite.bitmap_off:sprite.bitmap_off + 16]
    slots, start = reloc_slots(data, intern), len(data)
    pixels = bytes(len(linear) + (-len(linear)) % 4)
    if pixels_first:
        block, bitmap_at, sprite_at, pixels_at = pixels + bitmap + header, start + len(pixels), start + len(pixels) + 16, start
    else:
        block, bitmap_at, sprite_at, pixels_at = header + bitmap + pixels, start + 68, start, start + 84
    if sprite_at != at:
        raise SystemExit(f'file {fid:#x}: the sprite lands on {sprite_at:#x}, not {at:#x}')
    data = bytearray(data) + block
    slots += [((sprite_at + 52) // 4, bitmap_at // 4), ((bitmap_at + 8) // 4, pixels_at // 4)]
    width, stored, height = size
    struct.pack_into('>hh', data, sprite_at + 4, width, height)
    struct.pack_into('>hh', data, bitmap_at, width, stored)
    write_chain(data, slots)
    write_sprite(data, intern, sprite_at, linear)
    return replace_file(pak, fid, bytes(data), intern, extern, deps)


def nibbles(img):
    v = [p >> 4 for p in img.convert('L').getdata()]
    return bytes(a << 4 | b for a, b in zip(v[::2], v[1::2]))


def add_art(pak):
    portrait = rgba5551(Image.open(ART / 'portrait.png'))
    pak = add_sprite(pak, PORTRAITS, PORTRAIT, PORTRAIT_SOURCE, False, portrait, (32, 32, 32))
    # The flash sits at a fixed distance from the portrait.
    data, intern, extern, deps = payload(pak, PORTRAITS)
    pad = PORTRAIT + PORTRAIT_FLASH - len(data)
    pak = replace_file(pak, PORTRAITS, data + bytes(pad), intern, extern, deps)
    flash = rgba5551(Image.open(ART / 'portrait_flash.png'))
    pak = add_sprite(pak, PORTRAITS, PORTRAIT + PORTRAIT_FLASH, PORTRAIT_SOURCE + PORTRAIT_FLASH, False, flash, (32, 32, 32))
    pak = add_sprite(pak, NAMES, NAME, NAME_SOURCE, False, ia8_image(Image.open(ART / 'nameplate.png'), 72, 16), (72, 72, 16))
    pak = add_sprite(pak, LOGOS, LOGO, LOGO_SOURCE, True, nibbles(Image.open(ART / 'series_logo.png')), (64, 64, 48))
    card = Image.open(ART / 'nameplate_singleplayer.png').convert('L')
    width = card.getbbox()[2] + 1
    stored = (width + 15) & ~15     # the game takes the row pitch from the drawn width
    canvas = Image.new('L', (stored, 12))
    canvas.paste(card, (0, 0))
    pixels = nibbles(canvas).ljust(480, b'\0')
    return add_card(pak, pixels, width, stored)


def add_card(pak, pixels, width, stored):
    """1P title card name: fixed 480 byte pixel block, whatever the width."""
    data, intern, extern, deps = payload(pak, CARDS)
    slots, start = reloc_slots(data, intern), len(data)
    if start + 496 != CARD:
        raise SystemExit(f'title card names file is {start:#x} bytes')
    data = bytearray(data) + bytes(480) + data[CARD_SOURCE - 16:CARD_SOURCE + 68]
    data += bytes(start + 0x240 - len(data))
    struct.pack_into('>h', data, CARD + 4, width)
    struct.pack_into('>hh', data, CARD - 16, width, stored)
    slots += [((CARD + 52) // 4, (CARD - 16) // 4), ((CARD - 8) // 4, start // 4)]
    write_chain(data, slots)
    write_sprite(data, intern, CARD, pixels[:stored * 12 // 2])
    return replace_file(pak, CARDS, bytes(data), intern, extern, deps)


def add_emblem(pak, rom):
    """Copy the emblem's part of the ROM's model file. Returns the pack and the three new offsets."""
    source, s_intern, _, _ = rom.file(MODELS)
    s_slots = dict(reloc_slots(source, s_intern))
    # Mods add their emblems one after another, so its block ends where the next one's data starts.
    end = EMBLEM[2] + 8
    first = EMBLEM[0]
    grown = True
    while grown:
        inside = [t * 4 for s, t in s_slots.items() if first <= s * 4 < end]
        low, high = min(inside + [first]), max(inside + [end - 8])
        grown = low < first or high >= end
        first, end = min(first, low), max(end, high + 8)
    data, intern, extern, deps = payload(pak, MODELS)
    if len(data) != MODELS_SIZE + 0:
        raise SystemExit(f'emblem models file is {len(data):#x} bytes')
    first &= ~7
    move = len(data) - first
    slots = reloc_slots(data, intern)
    slots += [(s + move // 4, t + move // 4) for s, t in s_slots.items() if first <= s * 4 < end]
    data = bytearray(data) + source[first:end]
    data += bytes(-len(data) % 8)
    write_chain(data, slots)
    print(f'Cloud emblem: {first:#x}-{end:#x} of the ROM file')
    return replace_file(pak, MODELS, bytes(data), intern, extern, deps), [at + move for at in EMBLEM]


def add_files(pak, rom):
    """Returns the pack and EXTRA file id -> pack file id."""
    ids = range(MAIN, LAST_ANIM + 1)
    base = struct.unpack_from('<I', pak, 12)[0]
    mapping = {fid: base + i for i, fid in enumerate(ids)}
    files = []
    for fid in ids:
        data, intern, extern, deps = rom.file(fid)
        for dep in deps:
            if dep not in mapping and payload(pak, dep)[0] != rom.file(dep)[0]:
                raise SystemExit(f'file {dep:#x} differs between the ROMs')
        files.append((data, intern, extern, [mapping.get(dep, dep) for dep in deps]))
    return append_files(pak, files), mapping


def add_fighter(rows, mapping, scripts, main_size):
    path = ASSETS / 'remix' / 'fighters.bin'
    blob = path.read_bytes()
    count = struct.unpack_from('<I', blob, 8)[0]
    if count != BASE_FIGHTERS:
        raise SystemExit(f'fighters.bin has {count} fighters, not {BASE_FIGHTERS}')
    region = 16 + count * 0x80
    motions = bytearray(blob[region:])
    record = bytearray(blob[16 + LINK * 0x80:16 + (LINK + 1) * 0x80])
    struct.pack_into('<I', record, 0, CLOUD)
    # main, moves, menu moves, model, shield pose, then special files 1 to 4
    struct.pack_into('<9I', record, 4, mapping[MAIN], 0xE0, 0, mapping[CHARACTER], 0x147, mapping[BEAM_HIT], 0x161, 0x145,
                     mapping[BEAM_GRAPHIC])
    struct.pack_into('<II', record, 0x28, main_size, ATTR)
    at = len(motions)
    struct.pack_into('<IIII', record, 0x34, MAIN_COUNT, at, MENU_COUNT, at + MAIN_COUNT * 12)
    for row in rows:
        motions += struct.pack('<III', *remap_row(row, mapping, scripts))
    head = bytearray(blob[:16])
    struct.pack_into('<I', head, 8, count + 1)
    path.write_bytes(bytes(head) + blob[16:region] + bytes(record) + bytes(motions))


def patch_ram(ram, rom):
    text = SYMBOLS.read_text()
    ram = bytearray(ram)

    def at(name):
        return int(re.search(rf'REMIX_SYM_{name} (0x\w+)u', text).group(1), 16) - RAM_BASE

    ram[at('Costumes__select___num_costumes') + CLOUD] = 5      # the last one
    row = at('Character__default_costume__table') + CLOUD * 8
    ram[row:row + 8] = rom.bytes_at(EXTRA_DEFAULT_COSTUMES + EXTRA_ID * 8, 8)
    # A third jab like Link's, and no rapid jab.
    for name in ('jab_3', 'jab_3_action', 'jab_3_timer'):
        table = at(f'Character__{name}__table')
        ram[table + CLOUD * 4:table + CLOUD * 4 + 4] = ram[table + LINK * 4:table + LINK * 4 + 4]
    for name, start in (('BTT', 17), ('BTP', 29), ('REMIX_BTT', 17), ('REMIX_BTP', 29)):
        ram[at(f'Character__{name}_TABLE') + CLOUD] = start + LINK
    return bytes(ram)


def register_files(files):
    """Names for the new files in the C file table; rebuilt from scratch by install_robert_moves each time."""
    RELOC_H.write_text(re.sub(r'(#define RELOC_FILE_COUNT) \d+', rf'\1 {files[-1] + 1}', RELOC_H.read_text()))
    lines = [line for line in RELOC_CPP.read_text().splitlines() if 'reloc_cloud/' not in line]
    while lines[-1].strip() in ('};', ''):
        lines.pop()
    lines[-1] = re.sub(r'",? /\*', '", /*', lines[-1])
    lines += [f'\t"reloc_cloud/file_{fid}", /* {fid} */' for fid in files] + ['};']
    RELOC_CPP.write_text('\n'.join(lines) + '\n')


def add_theme():
    """His victory theme (Tifa's too) as one more song: MNREMIX_WINBGM_FINAL_FANTASY in mnremixwinbgm.c."""
    path = ASSETS / 'audio' / 'S1_music_sbk.bin'
    songs, theme = bytearray(path.read_bytes()), (ART / 'victory_theme.bin').read_bytes()
    count = struct.unpack_from('>H', songs, 2)[0]
    slot = 4 + THEME * 8
    if count == THEME + 1:
        offset, size = struct.unpack_from('>II', songs, slot)
        if songs[offset:offset + size] == theme:
            return
    if count != THEME or any(songs[slot:slot + 8]):
        raise SystemExit(f'the music bank has {count} songs')
    songs += bytes(-len(songs) % 16)
    struct.pack_into('>II', songs, slot, len(songs), len(theme))
    struct.pack_into('>H', songs, 2, count + 1)
    path.write_bytes(bytes(songs) + theme)


def main():
    rom = ExtraRom(ROM)
    pak_path, ram_path = ASSETS / 'reloc.pak', ASSETS / 'remix' / 'ram_image.bin'
    pak = pak_path.read_bytes()
    pak, mapping = add_files(pak, rom)
    pak = add_art(pak)
    pak, emblem = add_emblem(pak, rom)
    pak_path.write_bytes(pak)

    rows = motion_rows(rom, MAIN_MOTIONS, MAIN_COUNT) + motion_rows(rom, MENU_MOTIONS, MENU_COUNT)
    ram = patch_ram(ram_path.read_bytes(), rom)
    scripts_blob, scripts = relocate_scripts(rom, ram, sorted({r[1] for r in rows if r[1] >= RAM_BASE}))
    ram_path.write_bytes(ram + scripts_blob)
    add_fighter(rows, mapping, scripts, len(rom.file(MAIN)[0]))

    # The mod's build tool numbers the sounds by file name, ignoring case: FGM 0x63A onward.
    add_theme()
    write_bank('cloud_sounds.bin', sorted((ART / 'sounds').glob('*.aifc'), key=lambda path: path.name.lower()))
    register_files(list(mapping.values()))
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    print(f'Cloud installed: {len(mapping)} files, scripts {len(scripts_blob)} bytes, emblem', *map(hex, emblem))


if __name__ == '__main__':
    main()
