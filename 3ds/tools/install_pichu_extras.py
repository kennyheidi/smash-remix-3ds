"""Pichu's menu motion rows and voice bank, taken from the Pichu lazy patch.

Runs after install_robert_moves, whose restore rewrites fighters.bin. Idempotent.
"""
import struct
from pathlib import Path

from install_pichu import payload, reloc_slots, replace_file, sprite_buffer, write_chain, write_sprite
from work_paths import WORKSPACE

ROOT = Path(__file__).resolve().parents[1]
PATCH = WORKSPACE / 'pichu-patch/extra_characters/Pichu'
ASSETS = ROOT / 'assets'
PICHU = 0x60
# config.yaml sounds, FGM 0x609 onward.
VOICES = ['announcer', 'atck1', 'atck2', 'atck3', 'crowd', 'damage', 'death', 'neutralb',
          'sleep', 'starko', 'stun', 'taunt', 'thunder', 'upb', 'teeter']


def fix_menu_rows():
    """main.asm gives the victory poses (rows 2-4) an empty script and flags 0x80000000."""
    path = ASSETS / 'remix' / 'fighters.bin'
    blob = bytearray(path.read_bytes())
    count = struct.unpack_from('<I', blob, 8)[0]
    record = 16 + PICHU * 0x80
    if struct.unpack_from('<I', blob, record)[0] != PICHU:
        raise SystemExit('Pichu record is not in slot 0x60')
    menu = 16 + count * 0x80 + struct.unpack_from('<I', blob, record + 0x40)[0]
    for row in (2, 3, 4):
        struct.pack_into('<II', blob, menu + row * 12 + 4, 0x80000000, 0x80000000)
    path.write_bytes(blob)


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


def clamp(v):
    return max(-32768, min(32767, v))


def decode(path):
    """AIFC VADPCM to s16 samples."""
    data = path.read_bytes()
    pos, book, sound, frames = 12, None, None, 0
    # Chunks are walked by their own sizes; the FORM size in these files is wrong.
    while pos + 8 <= len(data) and sound is None:
        tag, size = data[pos:pos + 4], struct.unpack_from('>I', data, pos + 4)[0]
        body = pos + 8
        if tag == b'COMM':
            frames = struct.unpack_from('>I', data, body + 2)[0]
            if data[body + 8:body + 12] != bytes.fromhex('400cfa00'):
                raise SystemExit(f'{path.name} is not 16 kHz')
        elif tag == b'APPL' and data[body:body + 4] == b'stoc' and data[body + 5:body + 16] == b'VADPCMCODES':
            _, order, npred = struct.unpack_from('>3H', data, body + 16)
            raw = struct.unpack_from(f'>{order * npred * 8}h', data, body + 22)
            book = [[raw[(p * order + o) * 8:(p * order + o) * 8 + 8] for o in range(order)] for p in range(npred)]
        elif tag == b'SSND':
            sound = data[body + 8:body + size]
        pos = body + size + (size & 1)
    if not book or sound is None or len(book[0]) != 2:
        raise SystemExit(f'cannot read {path}')
    out, prev = [], [0, 0]
    for at in range(0, len(sound) - 8, 9):
        scale, pred = sound[at] >> 4, book[sound[at] & 15]
        nib = [n for b in sound[at + 1:at + 9] for n in (b >> 4, b & 15)]
        nib = [(n - 16 if n > 7 else n) << scale for n in nib]
        for half in (nib[:8], nib[8:]):
            block = []
            for i in range(8):
                acc = pred[0][i] * prev[0] + pred[1][i] * prev[1] + (half[i] << 11)
                acc += sum(pred[1][i - 1 - k] * half[k] for k in range(i))
                block.append(clamp(acc >> 11))
            out += block
            prev = block[6:]
    return out[:frames] if frames else out


def write_bank(name, paths):
    """Clips for src/extra_fgm.c, in FGM id order."""
    dest = ASSETS / 'audio' / name
    clips = [decode(path) for path in paths]
    head, first = [len(clips)], 0
    for clip in clips:
        head += [first, len(clip)]
        first += len(clip)
    dest.write_bytes(struct.pack(f'<{len(head)}I', *head) + b''.join(struct.pack(f'<{len(c)}h', *c) for c in clips))


# Script words of Pichu's moveset file that still name Pikachu's voice. The patch replaces
# these scripts; the port keeps Pikachu's timing, so only the voice changes.
VOICE_WORDS = {
    0x1A8: (0x44000225, 0x44000617),   # teeter start
    0xCCC: (0x44000219, 0x4400060B),   # forward throw (THROWF.bin)
    0xD60: (0x44000219, 0x4400060C),   # back throw (THROWB.bin)
    0x15B8: (0x4400021C, 0x44000610),  # neutral special (NEUTRALB.bin)
    0x15F8: (0x4400021C, 0x44000610),  # neutral special, air (NEUTRALBAIR.bin)
}
PICHU_MAIN, PICHU_MOVES = 5455, 5457
HEAVY_LIFT = 0x504


# Scripts that need a pointer or their own motion (main.asm RclXxx rows): motion row -> script,
# animation, flags. The mod swaps in new actions for these; the port keeps the action and gives
# its row the new action's values.
MOVES_SIZE = 7376
MOTION_ROWS = {
    0x94: ('THROWF', None, None),
    0x95: ('THROWB', 0x7CC, 0x10000000),
    0xB3: ('Fsmash', 0x7E7, 0),
    0xB9: (None, 0x7EB, 0x80000000),
    0xC5: ('NEUTRALB', 0x826, 0),
    0xC6: ('NEUTRALBAIR', 0x827, 0),
    0xC9: ('DOWNBHITG', 0x1558, 0),
    0xCD: ('DOWNBHITG', 0x1558, 0),
    0xD0: ('UBEGG', 0x828, 0x80000000),
    0xD2: ('UBEG', 0x828, 0x80000000),
}
# Script -> command word that goes in front of it with a pointer to this block.
LEADS = {'THROWF': (0x30000000, 'FTHROWDATA'), 'THROWB': (0x30000000, 'BTHROWDATA'),
         'Fsmash': (0xB8000000, 'FsmashConcurrent')}


def add_scripts(data, intern):
    """Append the scripts; returns the file and each script's offset."""
    slots = [s for s in reloc_slots(data, intern) if s[0] * 4 < MOVES_SIZE]
    data, at = bytearray(data[:MOVES_SIZE]), {}

    def add(name):
        at[name] = len(data)
        data.extend((PATCH / 'moveset' / f'{name}.bin').read_bytes())

    for name in dict.fromkeys(row[0] for row in MOTION_ROWS.values() if row[0]):
        if name in LEADS:
            command, block = LEADS[name]
            add(block)
            start = len(data)
            data.extend(struct.pack('>II', command, 0))
            slots.append((start // 4 + 1, at[block] // 4))
            add(name)
            at[name] = start
        else:
            add(name)
    write_chain(data, slots)
    return data, at


def fix_motion_rows(at):
    path = ASSETS / 'remix' / 'fighters.bin'
    blob = bytearray(path.read_bytes())
    count = struct.unpack_from('<I', blob, 8)[0]
    motions = 16 + count * 0x80 + struct.unpack_from('<I', blob, 16 + PICHU * 0x80 + 0x38)[0]
    for row, (script, anim, flags) in MOTION_ROWS.items():
        for field, value in enumerate((anim, at.get(script), flags)):
            if value is not None:
                struct.pack_into('<I', blob, motions + row * 12 + field * 4, value)
    path.write_bytes(blob)


def fix_voices(pak):
    data, intern, extern, deps = payload(pak, PICHU_MOVES)
    data, at = add_scripts(data, intern)
    fix_motion_rows(at)
    for off, (old, new) in VOICE_WORDS.items():
        word = struct.unpack_from('>I', data, off)[0]
        if word not in (old, new):
            raise SystemExit(f'Pichu script word {off:#x} is {word:#010x}')
        struct.pack_into('>I', data, off, new)
    pak = replace_file(pak, PICHU_MOVES, bytes(data), intern, extern, deps)
    data, intern, extern, deps = payload(pak, PICHU_MAIN)
    data = bytearray(data)
    if struct.unpack_from('>H', data, HEAVY_LIFT)[0] not in (0x224, 0x617):
        raise SystemExit('Pichu heavy lift voice is not where it should be')
    struct.pack_into('>H', data, HEAVY_LIFT, 0x617)
    return replace_file(pak, PICHU_MAIN, bytes(data), intern, extern, deps)


# 1P title card names, 4-bit intensity. remix_added_fighters.h holds the sprite offsets.
NAMES_FILE, NAMES_SIZE, NAME_SOURCE = 0xC, 0xD8E0, 0xCB50
NAME_W, NAME_H, NAME_BYTES = 80, 12, 480
NAME_STRIDE = 0x240
YZELDA = WORKSPACE / 'smash3ds/remix/upstream/extra_characters/YZelda'


def read_name(data, intern, off):
    from PIL import Image
    sp, sprite, bitmap, nbytes = sprite_buffer(data, intern, off)
    raw = data[bitmap.buf_off:bitmap.buf_off + nbytes]
    if sprite.attr & 0x200:
        raw = sp.apply_swizzle(raw, bitmap.width_img, bitmap.actualHeight, 4, 'port_current')
    img = Image.new('L', (bitmap.width_img, bitmap.actualHeight))
    img.putdata([v for b in raw for v in ((b >> 4) * 17, (b & 15) * 17)])
    return img


def robert_name(data, intern):
    """He is shown as Gilbert, spelled with the letters of names already in the file."""
    from PIL import Image
    img, x = Image.new('L', (NAME_W, NAME_H)), 1
    for off, first, last in ((0x96C8, 1, 8), (0x66F8, 22, 25), (0x5B38, 17, 20), (0xBB8, 19, 25),
                             (0x6078, 32, 37), (0x6078, 39, 43), (0x6588, 24, 28)):
        img.paste(read_name(data, intern, off).crop((first, 0, last + 1, NAME_H)), (x, 0))
        x += last - first + 1 + (off == 0xBB8)
    return img


def gex_name(data, intern):
    from PIL import Image
    img, x = Image.new('L', (NAME_W, NAME_H)), 1
    for off, first, last in ((0x96C8, 1, 8), (0x96C8, 16, 22), (0x258, 15, 22)):
        img.paste(read_name(data, intern, off).crop((first, 0, last + 1, NAME_H)), (x, 0))
        x += last - first + 1
    return img


def microsoft_name(data, intern):
    from PIL import Image
    marth, sonic, samus, wolf = 0x6588, 0x66F8, 0x4F8, 0x5B38
    img, x = Image.new('L', (NAME_W, NAME_H)), 1
    for off, first, last in ((marth, 1, 9), (sonic, 22, 25), (sonic, 26, 31), (marth, 18, 22), (sonic, 8, 14),
                             (samus, 34, 39), (sonic, 8, 14), (wolf, 21, 26), (marth, 23, 28)):
        img.paste(read_name(data, intern, off).crop((first, 0, last + 1, NAME_H)), (x, 0))
        x += last - first + 1
    return img


def png_name(path):
    from PIL import Image
    art = Image.open(path).convert('RGBA')
    back = Image.new('RGBA', (NAME_W, NAME_H), (0, 0, 0, 255))
    back.alpha_composite(art)
    return back.convert('L')


def add_names(pak):
    data, intern, extern, deps = payload(pak, NAMES_FILE)
    # Drop the names of an earlier install, then add them again.
    slots = [s for s in reloc_slots(data, intern) if s[0] * 4 < NAMES_SIZE]
    data = bytearray(data[:NAMES_SIZE])
    write_chain(data, slots)
    images = [png_name(PATCH / 'nameplate_singleplayer.png'),
              png_name(YZELDA / 'nameplate_singleplayer.png'), robert_name(data, intern), gex_name(data, intern),
              microsoft_name(data, intern)]
    for i, img in enumerate(images):
        pixels = NAMES_SIZE + i * NAME_STRIDE
        bitmap, sprite = pixels + NAME_BYTES, pixels + NAME_BYTES + 16
        data += bytes(NAME_STRIDE)
        data[bitmap:sprite + 68] = data[NAME_SOURCE - 16:NAME_SOURCE + 68]
        width = img.getbbox()[2] + 1
        struct.pack_into('>h', data, sprite + 4, width)
        # The game derives the row pitch from the drawn width, so the image must be no wider.
        stored = (width + 15) & ~15
        struct.pack_into('>hh', data, bitmap, width, stored)
        images[i] = img.crop((0, 0, stored, NAME_H))
        slots += [((sprite + 52) // 4, bitmap // 4), ((bitmap + 8) // 4, pixels // 4)]
    write_chain(data, slots)
    for i, img in enumerate(images):
        v = [p >> 4 for p in img.getdata()]
        write_sprite(data, intern, NAMES_SIZE + i * NAME_STRIDE + NAME_BYTES + 16,
                     bytes(a << 4 | b for a, b in zip(v[::2], v[1::2])))
    return replace_file(pak, NAMES_FILE, bytes(data), intern, extern, deps)


def main():
    pak_path = ASSETS / 'reloc.pak'
    pak_path.write_bytes(add_names(fix_voices(pak_path.read_bytes())))
    fix_menu_rows()
    write_bank('pichu_voice.bin', [PATCH / 'sounds' / f'{name}.aifc' for name in VOICES])
    # The build tool numbers a character's sounds by file name, ignoring case: FGM 0x76A onward.
    write_bank('yzelda_sounds.bin', sorted((YZELDA / 'sounds').glob('*.aifc'), key=lambda path: path.name.lower()))
    print('Pichu menu rows, Pichu voices and Young Zelda sounds installed')


if __name__ == '__main__':
    main()
