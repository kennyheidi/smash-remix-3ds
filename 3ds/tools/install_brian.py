"""Install Brian (Quest 64) as fighter 0x53, in place of the unused Polygon Sheik.

He comes from adv1100's Brian mod of Smash Remix EXTRA: the user's own ROM with that patch applied is ROM_FILE. His files,
moves, effects, sounds and art are copied out of it; his special moves are ftremixbrian.c. Runs after the Channel Surfing
stage and before append_extra_gfx, which puts the address of the effect table made here into its footer. Everything written
here stays in the local cooked assets.
"""
import struct
from pathlib import Path

from PIL import Image, ImageEnhance

import install_cloud as cloud
import install_tifa as tifa
from install_cloud import add_sprite
from install_pichu import append_files, payload, reloc_slots, replace_file, rgba5551, sprite_buffer, write_chain
from install_yzelda import RELOC_TABLE, ExtraRom, motion_rows, reloc_extract, relocate_scripts, remap_row
from work_paths import WORKSPACE

ASSETS = tifa.ASSETS
WORK = WORKSPACE / 'brian'
ROM_FILE = WORK / 'out' / 'brian.z64'
BRIAN, NESS, COSTUMES = 0x53, 0x0B, 5       # REMIX_BRIAN in remix_added_fighters.h

# His ROM: files, and tables in its RAM image.
ROM_FILES = 7624
MAIN, MODEL, TEXTURES = 0x1D5D, 0x1D5E, 0x1D5F
MOVES, SHIELD_POSES, SPECIAL1, SPECIAL2, ENTRANCE = 0xEE, 0x151, 0xF0, 0x160, 0xDA7
ATTR = 0x5BC
MAIN_MOTIONS, MAIN_COUNT = 0x804F3550, 220
MENU_MOTIONS, MENU_COUNT = 0x804F4220, 15
RAM_BASE = 0x80400000
ROCK, ROCK_END = 0x80614590, 0x80614B18     # one empty word, the three sizes' attributes, the display list, its vertices
EFFECT_SCRIPTS, EFFECT_TEXTURES = 0x804A1040 + 33 * 4, 0x804A1130 + 10 * 4
EFFECTS, FIRST_EFFECT, EFFECT_MOVE = 27, 0x7D, 2      # numbers 0x7D on are two higher here: LBREMIXGFX_BRIAN_FIRST in lbremixgfx.c
EFFECT_MAGIC = b'BRIANFX!'
SOUNDS = {0x784: 0x800, 0x785: 0x801}       # src/extra_fgm.c

# The C side holds these offsets: remix_css_data.h and remix_added_fighters.h.
PORTRAIT, NAME, LOGO, CARD = 0x36F00, 0x29D00, 0x11168, 0xEA90
EMBLEM = (0x19798, 0x18E50, 0x18EA8)        # model, material and colour animation in the ROM's file
EMBLEM_BLOCK, EMBLEM_HERE = (0x18DD0, 0x19820), 0x124B0
NAME_ROM, CARD_ROM = 0x2E620, 0x11798     # art/logo.png is his logo of file 0x14, 0x16770


def open_rom():
    rom = ExtraRom.__new__(ExtraRom)
    rom.rom, rom.extract, rom.count = ROM_FILE.read_bytes(), reloc_extract(), ROM_FILES
    rom.data_start = RELOC_TABLE + (ROM_FILES + 1) * 12
    if rom.rom[rom.data_start:rom.data_start + 4] != b'vpk0':
        raise SystemExit(f'{ROM_FILE} is not the expected ROM')
    return rom


def add_files(pak, rom, rows):
    """His own files, and the EXTRA ones his moves use that the pack does not have. Returns the pack and ROM number -> pack number."""
    base, mapping, order = struct.unpack_from('<I', pak, 12)[0], {}, []
    pending = [MAIN, MODEL, SPECIAL1, SPECIAL2, ENTRANCE, SHIELD_POSES, MOVES] + [r[0] for r in rows if r[0]]
    while pending:
        fid = pending.pop(0)
        if fid in mapping:
            continue
        data, _, _, deps = rom.file(fid)
        if fid < base and payload(pak, fid)[0] == data:
            mapping[fid] = fid
            continue
        mapping[fid] = base + len(order)
        order.append(fid)
        pending += [d for d in deps if d not in (0x1D5C, TEXTURES)]
    files = []
    for fid in order:
        data, intern, extern, deps = rom.file(fid)
        files.append((data, intern, extern, [mapping.get(d, d) for d in deps]))
    return files, mapping, order


def main_deps(files, order, rom, rock):
    """His main file also names the ROM's streamed effect pictures, which are in the RAM image here: those words go."""
    k = order.index(MAIN)
    data, intern, extern, deps = files[k]
    data, slot, chain = bytearray(data), extern, []
    for d in rom.file(MAIN)[3]:
        word = struct.unpack_from('>I', data, slot * 4)[0]
        chain.append((slot, word & 0xFFFF, d))
        slot = word >> 16
    keep = [c for c in chain if c[2] not in (0x1D5C, TEXTURES)]
    for slot, _, d in chain:
        if d in (0x1D5C, TEXTURES):
            struct.pack_into('>I', data, slot * 4, 0)
    old = dict(zip([c[0] for c in chain], deps))
    # Nothing reads this word: the link makes the game load his rock along with him.
    data += bytes(-len(data) % 4)
    keep.append((len(data) // 4, 0, rock))
    old[len(data) // 4] = rock
    data += bytes(4)
    write_chain(data, [c[:2] for c in keep])
    files[k] = bytes(data), intern, keep[0][0], [old[c[0]] for c in keep]


def rock_file(rom):
    """The rock of his neutral special, small, middle and large. Its shape sits in the ROM's code; here it is a file."""
    data = bytearray(rom.bytes_at(ROCK, ROCK_END - ROCK))
    data[:4] = bytes(4)
    slots = []
    for at in range(0, len(data), 4):
        word = struct.unpack_from('>I', data, at)[0]
        if ROCK <= word < ROCK_END:
            slots.append((at // 4, (word - ROCK) // 4))
    if len(slots) != 6:
        raise SystemExit(f'the rock has {len(slots)} pointers')
    write_chain(data, slots)
    return bytes(data), slots[0][0], 0xFFFF, []


def add_moves(ram, rom, rows, mapping):
    blob, scripts = relocate_scripts(rom, ram, sorted({r[1] for r in rows if r[1] >= RAM_BASE and r[1] != 0x80000000}))
    words = list(struct.unpack(f'>{len(blob) // 4}I', blob))
    renumber_scripts(words, sorted(a - RAM_BASE - len(ram) for a in scripts.values()), len(ram))
    out = []
    for row in rows:
        anim, cmd, flags = remap_row(row, mapping, scripts)
        out.append((anim, cmd, flags))
    return ram + struct.pack(f'>{len(words)}I', *words), out


def renumber_scripts(words, starts, size):
    """His effect and sound numbers, in place, command by command."""
    from install_yzelda import REMIX_SIZE, VANILLA_SIZE
    seen, pending = set(), [s // 4 for s in starts]
    count = {'effects': 0, 'sounds': 0}
    while pending:
        at = pending.pop()
        while at not in seen:
            seen.add(at)
            word = words[at]
            if word >> 24 >= 0xD0:
                if word >> 24 == 0xDB:
                    break
                at += REMIX_SIZE.get(word >> 24, 1)
                continue
            op = word >> 26
            if op in (38, 39):                                      # make an effect: joint 7, effect 9
                effect = word >> 10 & 0x1FF
                if effect >= FIRST_EFFECT:
                    words[at] = word & ~(0x1FF << 10) | effect + EFFECT_MOVE << 10
                    count['effects'] += 1
            elif 14 <= op <= 21 and word & 0x3FFFFFF in SOUNDS:
                words[at] = op << 26 | SOUNDS[word & 0x3FFFFFF]
                count['sounds'] += 1
            elif op in (12, 13, 34, 36, 46):
                if op > 13:
                    pending.append((words[at + 1] - RAM_BASE - size) // 4)
            if op in (0, 35, 36):
                break
            at += VANILLA_SIZE[op]
    print('Brian scripts:', count)


def add_effects(ram, rom):
    """A table of 27 scripts and 27 picture blocks for lbremixgfx.c, behind EFFECT_MAGIC."""
    out = bytearray(ram)
    out += bytes(-len(out) % 16)

    def place(data):
        out.extend(bytes(-len(out) % 16))
        at = RAM_BASE + len(out)
        out.extend(data)
        return at

    pictures = rom.file(TEXTURES)[0]
    # The ROM streams the pictures of each block from the file: a list of (block, file, count, offsets).
    at, offsets = 0x8049E524, {}
    for _ in range(EFFECTS):
        block, fid, count = struct.unpack('>3I', rom.bytes_at(at, 12))
        if fid != TEXTURES:
            raise SystemExit(f'effect pictures at {at:#x} name file {fid:#x}')
        offsets[block] = struct.unpack(f'>{count}I', rom.bytes_at(at + 12, count * 4))
        at += 12 + count * 4
    scripts, blocks = [], []
    for i in range(EFFECTS):
        script = bytearray(rom.bytes_at(rom.word(EFFECT_SCRIPTS + i * 4), 0x80))
        struct.pack_into('>H', script, 2, struct.unpack_from('>H', script, 2)[0] + EFFECT_MOVE)
        scripts.append(place(script))
        address = rom.word(EFFECT_TEXTURES + i * 4)
        head = rom.bytes_at(address, 24)
        size = {2: 2048, 3: 4096}[struct.unpack_from('>I', head, 8)[0]]
        images = [place(pictures[o:o + size]) for o in offsets[address]]
        blocks.append(place(head + struct.pack(f'>{len(images)}I', *images)))
    place(EFFECT_MAGIC + struct.pack(f'>{EFFECTS * 2}I', *scripts, *blocks))
    return bytes(out)


def patch_ram(ram):
    """His rows of the per-character tables: Ness's, without the double jump and the reflecting bat."""
    return tifa.patch_ram(ram, BRIAN, COSTUMES, source=NESS, defaults=(0, 1, 2, 3, 1, 2, 3, 3), plain=('ness_jump', 'fighter_reflect'))


def art(rom, fid, at):
    data, intern, _, _ = rom.file(fid)
    sp, sprite, bitmap, size = sprite_buffer(data, intern, at)
    pixels = bytes(data[bitmap.buf_off:bitmap.buf_off + size])
    if sprite.attr & 0x200:
        pixels = sp.apply_swizzle(pixels, bitmap.width_img, bitmap.actualHeight, sprite.bpp(), 'port_current')
    return bytes(pixels), (struct.unpack_from('>h', data, at + 4)[0], bitmap.width_img, bitmap.actualHeight)


def add_art(pak, rom):
    portrait = Image.open(WORK / 'portrait.png').convert('RGBA')
    flash = ImageEnhance.Brightness(portrait).enhance(1.45)
    for k, picture in enumerate((portrait, flash)):
        at = PORTRAIT + k * tifa.PORTRAIT_FLASH
        data, intern, extern, deps = payload(pak, tifa.PORTRAITS)
        pak = replace_file(pak, tifa.PORTRAITS, data + bytes(at - len(data)), intern, extern, deps)
        pak = add_sprite(pak, tifa.PORTRAITS, at, tifa.PORTRAIT_SOURCE + k * tifa.PORTRAIT_FLASH, False, rgba5551(picture), (32, 32, 32))
    pak = add_sprite(pak, tifa.NAMES, NAME, tifa.NAME_SOURCE, False, *art(rom, tifa.NAMES, NAME_ROM))
    pak = add_sprite(pak, cloud.LOGOS, LOGO, cloud.LOGO_SOURCE, True, cloud.nibbles(Image.open(WORK / 'art/logo.png')), (64, 64, 48))
    pixels, (width, stored, height) = art(rom, tifa.CARDS, CARD_ROM)
    if height != 12:
        raise SystemExit(f'his 1P card is {height} high')
    before, cloud.CARD = cloud.CARD, CARD
    # 8 bits a pixel there, 4 here, and the game takes the row pitch from the drawn width.
    canvas = Image.new('L', (width + 15 & ~15, height))
    canvas.paste(Image.frombytes('L', (stored, height), pixels), (0, 0))
    pak = cloud.add_card(pak, cloud.nibbles(canvas).ljust(480, b'\0'), width, canvas.width)
    cloud.CARD = before
    return pak


def add_emblem(pak, rom):
    source, s_intern, _, _ = rom.file(cloud.MODELS)
    first, end = EMBLEM_BLOCK
    data, intern, extern, deps = payload(pak, cloud.MODELS)
    if len(data) != EMBLEM_HERE:
        raise SystemExit(f'emblem models file is {len(data):#x} bytes')
    move, slots = len(data) - first, reloc_slots(data, intern)
    for s, t in reloc_slots(source, s_intern):
        if first <= s * 4 < end:
            if not first <= t * 4 < end:
                raise SystemExit(f'emblem pointer at {s * 4:#x} leaves the block')
            slots.append((s + move // 4, t + move // 4))
    data = bytearray(data) + source[first:end]
    write_chain(data, slots)
    return replace_file(pak, cloud.MODELS, bytes(data), intern, extern, deps), [at + move for at in EMBLEM]


def write_sounds():
    import wave
    clips = []
    for number in (1194, 1195):     # brian/tools/snd2.py: the last two samples of his ROM
        with wave.open(str(WORK / 'art' / f'snd{number}.wav')) as f:
            clips.append(f.readframes(f.getnframes()))
    words, first = [len(clips)], 0
    for c in clips:
        words += [first, len(c) // 2]
        first += len(c) // 2
    (ASSETS / 'audio' / 'brian_sounds.bin').write_bytes(struct.pack(f'<{len(words)}I', *words) + b''.join(clips))


def main():
    rom = open_rom()
    pak_path, ram_path = ASSETS / 'reloc.pak', ASSETS / 'remix' / 'ram_image.bin'
    pak = pak_path.read_bytes()
    base = struct.unpack_from('<I', pak, 12)[0]
    rows = motion_rows(rom, MAIN_MOTIONS, MAIN_COUNT) + motion_rows(rom, MENU_MOTIONS, MENU_COUNT)
    files, mapping, order = add_files(pak, rom, rows)
    main_deps(files, order, rom, base + len(files))
    files.append(rock_file(rom))
    pak = append_files(pak, files)
    pak = add_art(pak, rom)
    pak, emblem = add_emblem(pak, rom)
    pak_path.write_bytes(pak)
    before = ram_path.stat().st_size
    ram, moves = add_moves(patch_ram(ram_path.read_bytes()), rom, rows, mapping)
    ram = add_effects(ram, rom)
    ram_path.write_bytes(ram)
    main_size = len(files[order.index(MAIN)][0])
    # main, moves, menu moves, model, shield poses, specials 1 to 4 (4: the rock)
    tifa.add_fighter(moves[:MAIN_COUNT], moves[MAIN_COUNT:],
                     (mapping[MAIN], MOVES, 0, mapping[MODEL], mapping[SHIELD_POSES], mapping[SPECIAL1], mapping[SPECIAL2], mapping[ENTRANCE],
                      base + len(files) - 1), main_size, BRIAN, source=NESS, attr=ATTR)
    write_sounds()
    tifa.register_files(base, len(files), 'reloc_brian')
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    print(f'Brian installed: files {base} to {base + len(files) - 1}, scripts and effects {len(ram) - before} bytes, emblem', *map(hex, emblem))


if __name__ == '__main__':
    main()
