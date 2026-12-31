"""Install Tifa as fighter 0x51, in place of the unused Polygon Dr. Mario.

Her model, faces and voices come from the user's Tifa folder and the two voice packs on the Desktop. Her moves borrow
animations and hitbox scripts of the game's own fighters. Runs after install_cloud and before append_extra_gfx;
install_robert_moves restores the pack, fighters.bin and the RAM image earlier in the same build. Everything written
here stays in the local cooked assets.
"""
import array
import re
import struct
import subprocess
from pathlib import Path

from PIL import Image, ImageEnhance

import build_tifa_model as body
from install_cloud import add_sprite, nibbles
from install_pichu import append_files, payload, reloc_slots, replace_file, rgba5551, sprite_buffer, write_chain, write_sprite
from install_pichu_extras import read_name
from install_robert import extern_chain
from install_robert_moves import FALCO_MAP, MARIO_MAP, RAM_BASE, RELOC_CPP, RELOC_H, ScriptBank, command_size, motion_rows, scale_half, scale_stream
from robert_costumes import STOCK_SPRITE, color
from robert_names import LETTERS, name_plate
import tifa_kicks
import tifa_suplex
from tifa_anims import convert, family
from view import render
from work_paths import WORKSPACE

ANIM = tifa_kicks.tool('anim')
ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
SYMBOLS = WORKSPACE / 'BattleShip-remix/port/remix/remix_symbols.h'
VOICES = WORKSPACE / 'tifa/voices'      # both packs, unpacked: en/ and jp/
TIFA, CAPTAIN, FOX, MARIO, SHEIK, DRAGON_KING = 0x51, 0x07, 0x01, 0x00, 0x3E, 0x47
MAIN, MODEL, KICK, MOVES, ORB, ORB_PICTURE, LINK_LIGHT = 0xEC, 0x14C, 350, 235, 218, 321, 0x161
ATTR = 0x488
CLOUD, CLOUD_ATTR, LOGO = 0x63, 0x754, 0xC848      # LOGO: the series logo behind the damage, in Falcon's model
OUTFITS = len(body.COSTUMES)        # TIFA_OUTFITS in remix_added_fighters.h; the same again with the Japanese voice
SIZE = 0.56         # a head shorter than Cloud, a little taller than Shantae
SHIELD = 510.0      # the game multiplies this by SIZE: 286, against Falcon's 304
HIPS = 444.73        # height of Falcon's hips in his skeleton
SHIELD_REACH = 1.5  # how far the shield stands from her feet: the shield poses are Falcon's, for a body of 1.05
# Her stock icon, in rows 1 to 8 as everyone's. Light, plain and dark hair, skin and its shade, eyes, mouth.
ICON = ('........', '..HHHH..', '.HLLHHH.', 'HHLHHHHH', 'HHSHSSHH', 'HDESSEDH', 'HDSSSSDH', 'HDTMMTDH', 'HD.TT.DH', '........')

# The C side holds these offsets: remix_css_data.h and remix_added_fighters.h.
PORTRAITS, PORTRAIT, PORTRAIT_SOURCE, PORTRAIT_FLASH = 0xA05, 0x34D78, 0x30AA8, 0x860
NAMES, NAME, NAME_SOURCE = 0x11, 0x2982C, 0x256A0
CARDS, CARD, CARD_SOURCE = 0xC, 0xE850, 0xCB50

# Voice clips in FGM order: name, English clip, number of the Japanese one. TIFA_FGM_* in ftremixtifa.c.
FIRST_FGM = 0x7A0       # the Japanese ones are 0x20 higher
CLIPS = (
    ('jump', 'bt003_001_005', 1), ('light', 'bt003_001_017', 16), ('smash1', 'bt003_008_003', 10), ('smash2', 'bt003_008_005', 8),
    ('smash3', 'bt003_001_020', 11), ('fsmash', 'bt003_009_016', 5), ('taunt', 'bt003_012_006', 49), ('nsp', 'bt003_004_006', 20),
    ('burst', 'bt003_008_009', 22), ('dsp', 'bt003_001_023', 9), ('usp', 'bt003_001_022', 18), ('damage', 'bt003_022_017', 27),
    ('dead', 'bt003_021_012', 33), ('star', 'damage_03_SI_003', 32), ('heavy', 'bt003_011_004', 7), ('dizzy', 'tifa_pullup_08', 34),
    ('asleep', 'tifa_pullup_02', 35), ('shieldbreak', 'bt003_022_026', 37), ('select', 'bt003_023_009', 40), ('win', 'victory_03_SI_005', 25),
)
FGM = {name: FIRST_FGM + i for i, (name, _, _) in enumerate(CLIPS)}
# Falcon's voices, by what they are for.
VOICE_SWAP = {0x151: 'taunt', 0x152: 'usp', 0x154: 'light', 0x159: 'fsmash', 0x15A: 'dsp', 0x15B: 'burst', 0x15C: 'nsp', 0x15E: 'dizzy', 0x15F: 'shieldbreak',
              0x161: 'jump', 0x164: 'asleep', 0x165: 'light', 0x40E: None}     # Sheik's jump: she jumps quietly
# Sounds: Fox's lighter steps, jumps and landings, water for the specials.
SPLASH, WATER_JET = 0x8C, 0x86
ENTRY_SOUND = 2 << 26 | 6, 14 << 26 | 0xD3
SOUND_SWAP = {0x49: 0x4A, 0x54: 0x55, 0x5F: 0x60, 0x6A: 0x6B, 0x75: 0x76, 0xB7: WATER_JET, 0xD9: SPLASH, 0x12B: SPLASH, 0x120: 0x120}

# Motion -> whose, scale of the hitboxes' offsets and sizes. Falcon's stay where nothing is named.
# Crouching, crouching to jump and landing are Fox's: Sheik's go too low for her legs.
STANCE = {**{k: (SHEIK, k) for k in (*range(3, 8), 12, 13, *range(16, 22))}, **{k: (FOX, k) for k in (14, 15, *range(22, 27))}}
ATTACKS = {167: (FOX, 167), 182: (FOX, 182), 184: (FOX, 184), 185: (FOX, 196), 186: (DRAGON_KING, 186), 188: (FOX, 188), 210: (MARIO, 200), 213: (MARIO, 200),
           195: (MARIO, 179), 203: (MARIO, 198), 204: (MARIO, 199),
           199: (FOX, 20), 200: (FOX, 20), 201: (SHEIK, 26), 202: (SHEIK, 26)}
REACH = {'falcon': (0.74, 0.77), 'sheik': (0.74, 0.77), 'fox': (1.2, 0.89), 'mario': (1.5, 0.81)}
# Forward throw: Falcon's damage with the knockback of Sheik's forward air (angle, scale, weight, base).
THROW_F, THROW_B, SHEIK_FAIR, THROW_B_DAMAGE = 148, 149, (35, 100, 0, 0), 9
# Her first two punches: a set knockback, the same at any damage, so that the next punch always finds them.
# Motion -> knockback, how much further it reaches, the frame that lets go of the hitboxes and starts the next.
JABS = {165: (19, 1.0, 8), 166: (27, 1.35, 8)}
FIRE = 1
HOLDS = 0x10000000      # a motion that carries somebody along
# What the suplex does: status, damage, angle, scale, weight, base, element; then what the game does when she loses her grip.
SUPLEX_THROW = 0x34, 14, 62, 80, 0, 75, 0, 0, -1, 6, 361, 100, 0, 0
DAMAGE = {186: {16: 14, 10: 9}, 188: {2: 4}, 205: {15: 13}, 208: {15: 13}, 210: {5: 4, 3: 4}, 213: {5: 4, 3: 4}, 179: {18: 17}}
ELEMENT = {167: FIRE, 205: 0, 206: 0, 207: 0, 208: 0, 210: 0, 213: 0}
# Effects that turn into cyan orbs: the green shockwave (22) and the fire (28) of Falcon's specials.
CYAN_ORBS = 21
ORBS = {m: (22, 28) for m in range(205, 210)}
DOLPHIN_BLOW = 210, 213
FINISHER = (8, 65, 120, 45)     # Dolphin Blow's last hit: damage, angle, scale, base
USP_RISE = 2.55      # how far Mario's jump carries her, against his own; her size comes on top


def model_files(pak):
    """Her model with stock icons, the geometry, and the icon palettes' places in the model."""
    (data, intern, extern, deps), geom, tris = body.build_model(*payload(pak, MODEL))
    data = bytearray(data)
    slots = [list(s) for s in reloc_slots(data, intern)]
    targets = {s[0]: s for s in slots}
    _sp, sprite, bitmap, _n = sprite_buffer(data, intern, STOCK_SPRITE)
    if (bitmap.width_img, bitmap.actualHeight, data[STOCK_SPRITE + 49]) != (16, 10, 0):
        raise SystemExit("Falcon's stock icon is not the 16x10 CI4 template")
    struct.pack_into('>H', data, sprite.bitmap_off + 2, 8)      # rows of 8, as robert_costumes does
    data += bytes(-len(data) % 8)
    targets[(sprite.bitmap_off + 8) // 4][1] = len(data) // 4
    data += bytes(80)
    luts = []
    for n in range(OUTFITS):
        luts.append(len(data))
        data += icon_colours(n)
    targets[(STOCK_SPRITE + 32) // 4][1] = luts[0] // 4
    struct.pack_into('>HH', data, STOCK_SPRITE + 28, 0, 88)
    data[STOCK_SPRITE + 49] = 1
    data = series_logo(pak, data, intern, targets)
    write_chain(data, slots)
    write_sprite(data, intern, STOCK_SPRITE, bytes(range(1, 81)))
    return (bytes(data), intern, extern, deps), geom, tris, luts


def icon_colours(n):
    """The palette of her stock icon in outfit n: one entry for each pixel."""
    outfit = {**body.COSTUMES[0], **body.COSTUMES[n]}
    def shade(rgb, by):
        return tuple(min(255, int(c * by)) for c in rgb)
    hair, skin = outfit['hair'], outfit['skin']
    dark = 1.3 if sum(hair) < 200 else 1.0      # the plain colour of dark hair is nearly black this small
    colours = {'H': shade(hair, dark), 'L': shade(hair, dark * (1.8 if dark > 1 else 1.2)), 'D': shade(hair, dark * 0.65), 'S': skin,
               'T': shade(skin, 0.8), 'E': (40, 8, 8), 'M': (200, 90, 90)}
    row = [0 if c == '.' else color(colours[c]) for c in ''.join(ICON)]
    return struct.pack('>88H', 0, *row, *([0] * 7))


def cloud_logo(pak):
    """Pixels, bitmap and sprite of the series logo behind Cloud's damage."""
    main_id = struct.unpack_from('<I', (ASSETS / 'remix' / 'fighters.bin').read_bytes(), 16 + CLOUD * 0x80 + 4)[0]
    data, intern, extern, deps = payload(pak, main_id)
    sprites = dict(map(tuple, reloc_slots(data, intern)))[(CLOUD_ATTR + 0x340) // 4]
    found = {slot: (target * 4, dep) for (slot, target), dep in zip(extern_chain(bytearray(data), extern), deps)}
    at, model = found[sprites + 2]
    data, intern, _, _ = payload(pak, model)
    data += bytes(4)        # his sprite ends the file, one unread word short
    _, sprite, bitmap, size = sprite_buffer(data, intern, at)
    return data[bitmap.buf_off:bitmap.buf_off + size], data[sprite.bitmap_off:sprite.bitmap_off + 16], data[at:at + 68]


def series_logo(pak, data, intern, targets):
    """Cloud's logo in place of Falcon's. Returns the grown file; the caller writes the pointers."""
    pixels, bitmap, header = cloud_logo(pak)
    place = sprite_buffer(data, intern, LOGO)[1].bitmap_off
    if struct.unpack_from('>h', header, 40) != struct.unpack_from('>h', data, LOGO + 40):
        raise SystemExit("Cloud's series logo has another number of bitmaps")
    data[LOGO:LOGO + 68], data[place:place + 16] = header, bitmap
    data += bytes(-len(data) % 8)
    targets[(place + 8) // 4][1] = len(data) // 4
    return data + pixels + bytes(-len(pixels) % 8)


def head(tris, n, face, size, half, height, yaw=0.0):
    ts, faces = body.picture_tris(tris, face, n)
    return render(ts, size, yaw, (0, height, 0), half, 0, faces, ss=3)


def water_kick(pak):
    """The flame around Falcon's kick, blue."""
    data, intern, extern, deps = payload(pak, KICK)
    data = bytearray(data)
    for i in range(16):
        v = struct.unpack_from('>H', data, 0x30 + i * 2)[0]
        r, g, b = (v >> 11) * 8, (v >> 6 & 31) * 8, (v >> 1 & 31) * 8
        light = (r + g * 2) / 3 / 255
        new = tuple(int(255 * min(1, max(0, c))) for c in (light * 2.2 - 1.2, light * 1.5 - 0.15, 0.3 + light))
        struct.pack_into('>H', data, 0x30 + i * 2, color(new) & ~1 | v & 1)
    if data[0x9D0:0x9D8] != bytes.fromhex('ffffff00ffff5900'):
        raise SystemExit('the kick material changed')
    data[0x9D4:0x9D7] = bytes((40, 130, 255))       # environment colour
    return bytes(data), intern, extern, deps


def lifestream(pak):
    """The light and rings of Link's entrance in the Lifestream's green, for hers."""
    data, intern, extern, deps = payload(pak, LINK_LIGHT)
    data = bytearray(data)
    for at in (0x08, 0x488):        # palettes of the rings and of the beam
        for i in range(16):
            v = struct.unpack_from('>H', data, at + i * 2)[0]
            if v >> 1 == 0:
                continue
            light = ((v >> 11) + (v >> 6 & 31) * 2 + (v >> 1 & 31)) / 124
            new = tuple(int(255 * min(1, max(0, c))) for c in (light * 1.9 - 1.0, 0.42 + light * 0.7, light * 1.45 - 0.35))
            struct.pack_into('>H', data, at + i * 2, color(new) & ~1 | v & 1)
    return bytes(data), intern, extern, deps


def materia_picture():
    """A green materia, 64x64: a glass ball, dark at the rim, lit from the upper left, with light gathered at the far side."""
    img = Image.new('RGBA', (256, 256))
    for y in range(256):
        for x in range(256):
            u, v = (x - 127.5) / 122, (y - 127.5) / 122
            r = (u * u + v * v) ** 0.5
            if r > 1:
                continue
            z = (1 - r * r) ** 0.5
            light = max(0.0, -0.45 * u - 0.6 * v + 0.66 * z)
            glow = max(0.0, 1 - ((u - 0.32) ** 2 + (v - 0.42) ** 2) ** 0.5 / 0.62)
            body_light = 0.16 + 0.5 * light ** 1.5 + 0.55 * glow ** 1.4
            c = [255 * min(1, k) for k in (body_light * 0.35 + 0.25 * glow ** 3, body_light * 1.12 + 0.08, body_light * 0.45 + 0.06)]
            shine = max(0.0, min(1.0, (1 - (((u + 0.36) / 0.27) ** 2 + ((v + 0.47) / 0.17) ** 2) ** 0.5) * 2.2))
            img.putpixel((x, y), (*(int(k + (255 - k) * shine) for k in c), 255))
    return img.resize((64, 64), Image.Resampling.LANCZOS)


def materia(pak, picture_id):
    """Samus's shot as a green materia, for Chi Trap: the graphics, and the weapon that points at them."""
    data, intern, extern, deps = payload(pak, ORB_PICTURE)
    data = bytearray(data)
    want = {0x2B0: 'f550000007014050', 0x2B8: 'f5400400000d4350', 0x2F0: 'fd50000000c7000c', 0x300: 'f3000000070ff400'}
    if any(data[at:at + 8].hex() != words for at, words in want.items()):
        raise SystemExit("Samus's shot is not drawn as it was")
    img = materia_picture()
    few = img.convert('RGB').quantize(14, dither=Image.Dither.NONE)
    # The last colour is the white of the shine.
    pal = (few.getpalette()[:42] + [0] * 42)[:42] + [255] * 3
    px = [0 if a < 128 else 15 if min(p) > 165 else i + 1 for i, (*p, a) in zip(few.getdata(), img.getdata())]
    colours = [0] + [color(tuple(pal[i:i + 3])) for i in range(0, len(pal), 3)]
    struct.pack_into('>16H', data, 8, *(colours + [1] * (16 - len(colours))))
    data += bytes(-len(data) % 8)
    slots = [list(s) for s in reloc_slots(data, intern)]
    next(s for s in slots if s[0] * 4 == 0x2F4)[1] = len(data) // 4
    data += bytes(px[i] << 4 | px[i + 1] for i in range(0, len(px), 2))
    # 64 across with its own four corners, where Samus's is one corner in mirrors.
    struct.pack_into('>I', data, 0x2B4, 0x07098260)
    struct.pack_into('>II', data, 0x2B8, 0xF5400800, 0x00098260)
    struct.pack_into('>I', data, 0x304, 0x073FF200)
    write_chain(data, slots)
    weapon, w_intern, w_extern, w_deps = payload(pak, ORB)
    if w_deps != [ORB_PICTURE]:
        raise SystemExit("Samus's shot has other files")
    return (bytes(data), intern, extern, deps), (weapon, w_intern, w_extern, [picture_id])


def main_file(pak, model_id, kick_id, light_id, orb_id, luts):
    data, intern, extern, deps = payload(pak, MAIN)
    data = bytearray(data)
    ext = [[slot, target, model_id if dep == MODEL else dep] for (slot, target), dep in zip(extern_chain(data, extern), deps)]
    # Falcon's materials and hands stay with him (install_robert.clone_main), and so do his six stock palettes.
    gone = {0x1BC, 0x1C0, 0x1CC, 0x1D0, *range(0x388, 0x3A0, 4)}
    for slot, _, _ in ext:
        if slot * 4 in gone:
            struct.pack_into('>I', data, slot * 4, 0)
    ext = [e for e in ext if e[0] * 4 not in gone]
    inner = []
    for slot, target in reloc_slots(data, intern):
        if slot * 4 in (0x14C + 24, 0x14C + 48):
            struct.pack_into('>I', data, slot * 4, 0)
            continue
        inner.append([slot, target])
    data += bytes(-len(data) % 8)
    # Stock palettes: her outfits, then the same ones again for the Japanese voice.
    lists = [s for s in inner if s[1] * 4 == 0x388]
    if len(lists) != 1:
        raise SystemExit('stock palette list not found')
    lists[0][1] = len(data) // 4
    for lut in luts * 2:
        ext.append([len(data) // 4, lut // 4, model_id])
        data += bytes(4)
    # Nothing reads this word: the link makes the game load her kick's water along with her.
    ext.append([len(data) // 4, 0, kick_id])
    data += bytes(4)
    ext.append([len(data) // 4, 0, orb_id])     # and the materia of Chi Trap
    data += bytes(4)
    ext.append([len(data) // 4, 0, light_id])   # and the light of her entrance
    data += bytes(4)
    # Offsets of the joints in every animation, by joint number.
    inner.append([(ATTR + 0x324) // 4, len(data) // 4])
    for joint in range(37):
        data += struct.pack('>3f', *((SHIELD_REACH,) * 3 if joint == 3 else body.SCALES.get(joint - 4, (1, 1, 1))))
    attributes(data)
    inner.sort()
    ext.sort()
    write_chain(data, inner)
    write_chain(data, [e[:2] for e in ext])
    return bytes(data), inner[0][0], ext[0][0], [e[2] for e in ext]


def attributes(data):
    def put(at, *values):
        struct.pack_into(f'>{len(values)}f', data, ATTR + at, *values)
    put(0x00, SIZE)
    put(0x20, 0.42, 1.6, 74.0, 4.5, 66.0, 4.0, 0.33, 0.92, 26.0, 0.36, 0.95, 0.038, 31.5, 0.3, 3.25, 62.0, 95.0)
    put(0x68, 1.05)                 # takes a little more knockback than Falcon
    put(0x74, SHIELD)
    put(0x7C, 145.0, 85.0)          # shadow, pushing width
    put(0x8C, 185.0, 1650.0)        # camera
    put(0x9C, 280.0, 165.0, 0.0, 96.0)     # the box the ground touches
    voices = [FGM['dead'], 0x121, FGM['star'], FGM['damage'], FGM['smash1'], FGM['smash2'], FGM['smash3']]
    old = struct.unpack_from('>7H', data, ATTR + 0xB4)
    if old != (0x163, 0x120, 0x15D, 0x15F, 0x155, 0x154, 0x161):
        raise SystemExit(f'voices are not where they were: {old}')
    struct.pack_into('>7H', data, ATTR + 0xB4, *voices)
    if struct.unpack_from('>H', data, ATTR + 0xE8)[0] != 0x162:
        raise SystemExit('the voice for heavy lifting is not where it was')
    struct.pack_into('>H', data, ATTR + 0xE8, FGM['heavy'])


def shape_script(bank, begin, kind, motion):
    """Her sounds, and hitboxes to her size, in the script copied to `begin`."""
    offset, size = REACH[kind]
    swaps, element = DAMAGE.get(motion, {}), ELEMENT.get(motion)
    signed = lambda v: v - 0x10000 if v & 0x8000 else v
    off = begin
    while off < len(bank.ram):
        if off in bank.throws:
            if motion == THROW_F:
                struct.pack_into('>4i', bank.ram, off + 8, *SHEIK_FAIR)
            elif motion == THROW_B:
                struct.pack_into('>i', bank.ram, off + 4, THROW_B_DAMAGE)
            off += 56
            continue
        words = list(struct.unpack_from(f'>{command_size(struct.unpack_from(">I", bank.ram, off)[0]) // 4}I', bank.ram, off))
        op, value = words[0] >> 26, words[0] & 0x3FFFFFF
        if words[0] >> 24 >= 0xD0:
            pass
        elif op in (17, 18):
            if value not in VOICE_SWAP:
                raise SystemExit(f'motion {motion}: voice {value:#x} has no clip')
            words[0] = 17 << 26 | FGM[VOICE_SWAP[value]] if VOICE_SWAP[value] else 1 << 26
        elif op in (14, 15, 16) and value in SOUND_SWAP:
            words[0] = op << 26 | SOUND_SWAP[value]
        elif op == 3:
            damage = words[0] >> 5 & 0xFF
            words[0] = words[0] & ~(0xFF << 5) | swaps.get(damage, damage) << 5
            if element is not None:
                words[0] = words[0] & ~0xF | element
            x, y, z = (int(signed(v) * offset) & 0xFFFF for v in (words[1] & 0xFFFF, words[2] >> 16, words[2] & 0xFFFF))
            words[1] = int((words[1] >> 16) * size) << 16 | x
            words[2] = y << 16 | z
            if motion in JABS:
                words[1] = words[1] & ~0xFFFF | int((words[1] & 0xFFFF) * JABS[motion][1]) if x < 0x8000 else words[1]
                words[3] = words[3] & ~0x3FFFFF | 10 << 12 | 1 << 2 | words[3] & 3      # set knockback: 2 + the base
                words[4] = words[4] & ~(0x3FF << 7) | JABS[motion][0] - 2 << 7
            if motion in (210, 213):
                words[4] &= ~(0xF << 17)        # not the sound of a coin
                if words[3] >> 2 & 0x3FF == 0:  # the hits before it hold on with set knockback
                    damage, angle, scale, power = FINISHER
                    words[0] = words[0] & ~(0xFF << 5) | damage << 5
                    words[1] = int((words[1] >> 16) * 1.3) << 16 | words[1] & 0xFFFF
                    words[3] = angle << 22 | scale << 12 | 3
                    words[4] = 2 << 21 | power << 7
        elif motion in JABS and op == 1 and value == 4:
            words[0] = 1 << 26 | 3
        elif motion in JABS and op == 2 and value > JABS[motion][2]:
            words[0] = 2 << 26 | JABS[motion][2]
        elif op == 38 and motion in ORBS and words[0] >> 10 & 0x1FF in ORBS[motion]:
            words[0] = words[0] & ~(0x1FF << 10) | CYAN_ORBS << 10
        elif op == 38 and motion in (210, 213) and words[1] == 0x500000:
            # Mario's trail gives way to the water around her fist (ftRemixTifaUSPProcUpdate) and her voice.
            words = [21 << 26 | 1, 17 << 26 | FGM['usp'], 1 << 26, 1 << 26]
        struct.pack_into(f'>{len(words)}I', bank.ram, off, *words)
        off += len(words) * 4


def hit(number, joint, damage, size, x, angle, scale, hold=0, power=0, level=1, kick=True):
    """A hitbox. `hold` is set knockback, for hits that lead into the next."""
    return (3 << 26 | number << 23 | joint << 13 | damage << 5 | 1 << 4, size << 16 | x & 0xFFFF, 0,
            angle << 22 | scale << 12 | hold << 2 | 3, level << 21 | kick << 17 | power << 7)


def own_scripts():
    """Moves that have nobody's script: motion -> words. Times are animation frames."""
    at, after, clear = (lambda n: (2 << 26 | n,)), (lambda n: (1 << 26 | n,)), (6 << 26,)
    voice, swing, lag, face = (lambda v: (17 << 26 | FGM[v],)), (lambda n: (19 << 26 | n,)), (lambda n: (22 << 26 | n,)), (lambda n: (47 << 26 | n,))
    foot, fist, arm = FALCO_MAP[19], MARIO_MAP[14], MARIO_MAP[15]
    # Forward air: Fox's rapid kicks, five of them.
    fair = lag(18) + voice('light')
    for frame in (2, 9, 16, 23):
        fair += (*at(frame), *hit(0, foot, 2, 170, 20, 60, 100, hold=22), *hit(1, foot, 2, 170, 200, 75, 100, hold=22), *swing(0x2B), *after(3), *clear)
    fair += (*at(30), *hit(0, foot, 6, 210, 20, 40, 105, power=35, level=2), *hit(1, foot, 6, 210, 200, 40, 105, power=35, level=2),
             *swing(0x29), *after(3), *clear, *lag(0), 0)
    # Third jab: Mario's straight, sped up on the C side.
    jab = (*face(3), *at(6), *voice('smash2'), *at(15), *hit(0, fist, 7, 190, 0, 50, 100, power=45, level=2, kick=False),
           *hit(1, arm, 7, 230, 50, 50, 100, power=45, level=2, kick=False), *swing(0x29), *after(5), *clear, 0)
    # Chi Trap: flag0 makes the orb.
    chi = (*face(3), *at(6), *voice('dsp'), *at(16), 21 << 26 | 1, 0)
    # Down special (tifa_suplex.py): she grabs all that is close before her, shield or not; then the suplex.
    shin, sole = 27, 28     # of the right leg: the ankle and the boot
    arms = ()
    for n, (up, ahead) in enumerate(((330, 380), (330, 190))):
        box = list(hit(n, 0, 1, 330, 0, 361, 100))
        box[2] = up << 16 | ahead
        arms += tuple(box)
    grab = (*face(3), *voice('light'), *at(tifa_suplex.CATCH), *arms, *swing(0x2A), *at(tifa_suplex.LET_GO), *clear, 0)
    suplex = (*face(3), 12 << 26, SUPLEX_THROW, 29 << 26 | 2, *at(8), *voice('smash1'), *at(12), *swing(0x29), *at(tifa_suplex.SLAM), 14 << 26 | 0x1,
              *at(tifa_suplex.RELEASE), 14 << 26 | 0x25, 23 << 26 | 2, *at(36), 29 << 26 | 1, 0)
    # Up tilt (tifa_kicks.py): her own high kick. It lifts whoever stands before her and hits hardest at the top.
    high = (*at(2), *voice('light'), *at(6), *hit(0, sole, 10, 330, 110, 86, 95, power=40), *hit(1, shin, 10, 280, -60, 86, 95, power=40), *hit(2, shin - 1, 8, 260, 60, 86, 95, power=40),
            *swing(0x29), *at(8), *hit(0, sole, 13, 350, 110, 88, 100, power=40, level=2), *hit(1, shin, 13, 290, -60, 88, 100, power=40, level=2), *at(12), *clear, 0)
    # Entrance: the sound of Link's light.
    appear = (*ENTRY_SOUND, 0)
    return {174: high, 185: fair, 195: jab, 199: appear, 200: appear, 203: chi, 204: chi, 205: grab, 206: suplex}


def stream_end(data, off):
    """Where the animation stream at `off` stops."""
    while True:
        cmd = struct.unpack_from('>H', data, off)[0]
        op, tracks, toggle = cmd >> 11, bin(cmd >> 1 & 0x3FF).count('1'), cmd & 1
        off += 2
        if op == 0:
            return off
        if op == 13:
            return off + 2
        if op == 12:
            off += 2
        elif op in (1, 14):
            off += 2 * toggle
        elif op == 11:
            off += 2 * toggle
        elif 2 <= op <= 10:
            off += 2 * toggle + 2 * tracks * (2 if op in (4, 5) else 1)
        else:
            raise SystemExit(f'unknown animation command {op}')


# Moves that hang from the edge: the way down to her grows as well, or her hands leave it. The shield is raised at the size
# of the shield poses, so that she fits in it.
LEDGE, SHIELD_UP = (72, 73, 74, 75, 77, 78, 82, 84, 86), 134


def enlarged(data, slots, flags, by, hangs=False):
    """The animation with all of her `by` times as big, about the spot she stands on: her stance is Sheik's, which is played
    enlarged, and without this she changed size with every move. How far a move carries her stays. None if it is that big already."""
    lead = (flags >> 31 & 1) + (flags >> 30 & 1)
    data, slots = bytearray(data), dict(slots)

    def sizes(slot):
        return [ANIM.play(data, slots[slot] * 4, t).get(7, 1.0) for t in (0, 10, 400)] if slot in slots else [1.0]

    if any(min(sizes(k)) > 1.2 for k in range(lead + 1)):
        return None
    for slot in range(lead + 1):
        if slot not in slots or (slot < lead and slot == (flags >> 31 & 1) and flags & 0x40000000 and not hangs):
            continue
        start = slots[slot] * 4
        stream = scale_stream(bytes(data[start:stream_end(data, start)]), by)
        if slot == lead:
            off = 0
            stream = bytearray(stream)
            while off < len(stream):        # what it does to her size itself, a squash, stays in proportion
                cmd = struct.unpack_from('>H', stream, off)[0]
                op, toggle = cmd >> 11, cmd & 1
                off += 2
                if op in (0, 13):
                    break
                off += 2 * toggle if op != 12 else 2
                if 2 <= op <= 10:
                    for track in (i for i in range(10) if cmd >> 1 >> i & 1):
                        for _ in range(2 if op in (4, 5) else 1):
                            if track >= 7:
                                scale_half(stream, off, by)
                            off += 2
            stream = struct.pack('>4H', 10 << 11 | 0b1110000000 << 1, *(round(by * 4096),) * 3) + stream
        data += bytes(-len(data) % 4)
        slots[slot] = len(data) // 4
        data += stream
    if lead not in slots:       # her hips stay where the skeleton has them
        data += bytes(-len(data) % 4)
        slots[lead] = len(data) // 4
        half = [0, 0, 0, 0, round(HIPS * by * 4), 0] + [round(by * 4096)] * 3
        data += struct.pack('>13H', 10 << 11 | 0b1111110111 << 1, *half, 1 << 11 | 1, 1, 0)
    data += bytes(-len(data) % 4)
    rows = sorted(slots.items())
    write_chain(data, rows)
    return bytes(data), rows[0][0], 0xFFFF, []


def add_moves(pak, ram, base):
    """Her motion rows, with the converted animations appended from file `base` on."""
    blob = (ASSETS / 'remix' / 'fighters.bin').read_bytes()
    rows, record, region, _ = motion_rows(blob, CAPTAIN)
    count, start = struct.unpack_from('<II', blob, record + 0x3C)
    menu = [struct.unpack_from('<III', blob, region + start + i * 12) for i in range(count)]
    others = {f: motion_rows(blob, f)[0] for f in (SHEIK, FOX, MARIO, DRAGON_KING)}
    moveset = {CAPTAIN: MOVES, SHEIK: MOVES, DRAGON_KING: MOVES, FOX: 208, MARIO: 202}
    joints = {'falcon': None, 'sheik': None, 'fox': FALCO_MAP, 'mario': MARIO_MAP}
    bank, files, made = ScriptBank(ram, pak), [], {}

    def animation(fighter, motion):
        anim, _, flags = others[fighter][motion]
        kind = 'sheik' if fighter == 'poses' else family(blob, fighter)
        rise = USP_RISE if kind == 'mario' else None
        key = (anim, flags >> 30)
        if key not in made:
            data, slots = convert(pak, anim, flags, kind, rise, stretch=fighter != MARIO or motion == 200)
            data = bytearray(data)
            write_chain(data, slots)
            made[key] = base + len(files)
            files.append((bytes(data), slots[0][0], 0xFFFF, []))
        return made[key], flags

    def script(fighter, motion, addr):
        kind = family(blob, fighter)
        if addr in (0, 0x80000000):
            return addr
        bank.copied.clear()
        begin = len(bank.ram) + -len(bank.ram) % 4
        copy = bank.copy_script(moveset[fighter], addr, joints[kind])
        shape_script(bank, begin, kind, motion)
        return copy

    out, swapped, own = [], {}, own_scripts()
    for motion, (anim, addr, flags) in enumerate(rows):
        fighter, source = STANCE.get(motion) or ATTACKS.get(motion) or (CAPTAIN, motion)
        if fighter != CAPTAIN:
            swapped[anim, flags >> 30] = fighter, source
            addr = others[fighter][source][1]
            anim, flags = animation(fighter, source)
        if motion in (201, 202):
            addr = 0x80000000
        elif motion in own:
            words = list(own[motion])
            for i, w in enumerate(words):
                if isinstance(w, tuple):        # throw data, and its address in the script
                    words[i] = RAM_BASE + len(bank.ram)
                    bank.ram += struct.pack('>14i', *w)
            addr = RAM_BASE + len(bank.ram)
            bank.ram += struct.pack(f'>{len(words)}I', *words)
        elif not 44 <= motion <= 48:    # launched: these point at damage data
            addr = script(fighter, motion, addr)
        out.append([anim, addr, flags])
    posed = tifa_suplex.animations(pak, blob, body.SCALES) + tifa_kicks.animations(pak, blob, body.SCALES)
    for motion, flags, (data, slots) in zip((205, 206, 174), (0, HOLDS, 0), posed):
        out[motion][0], out[motion][2] = base + len(files), flags
        files.append((data, slots[0][0], 0xFFFF, []))
    # The same stance where he is shown standing or running under another number.
    for r in out:
        found = swapped.get((r[0], r[2] >> 30))
        if found and found in STANCE.values() and r[0]:
            r[0], r[2] = animation(*found)
    menu = [list(r) for r in menu]
    for r in menu:
        if (r[0], r[2] >> 30) in swapped and swapped[r[0], r[2] >> 30][0] == SHEIK:
            r[0], r[2] = animation(*swapped[r[0], r[2] >> 30])
    # Picked and winning poses are Sheik's. Falcon's shouts go, hers come from the announcer's place.
    poses, record, region, _ = motion_rows(blob, SHEIK)
    start = struct.unpack_from('<I', blob, record + 0x40)[0]
    others['poses'] = [struct.unpack_from('<III', blob, region + start + i * 12) for i in range(5)]
    for k in range(1, 5):
        menu[k][0], menu[k][2] = animation('poses', k)
    cheer = len(bank.ram)
    bank.ram += struct.pack('>3I', 2 << 26 | 54, 17 << 26 | FGM['jump'], 0)
    for k in range(1, 5):
        menu[k][1] = 0x80000000 if k == 1 else RAM_BASE + cheer
    row = motion_rows(blob, SHEIK)[0][3]
    data, intern, _, _ = payload(pak, row[0])
    size, grown = ANIM.play(data, dict(reloc_slots(data, intern))[0] * 4, 0)[7], {}
    for motion, r in enumerate(out + menu):
        if r[0] == 0 or r[2] & 0x1F or motion == SHIELD_UP or motion - len(out) in (9, 10, 13):    # the last: ending and continue screen
            continue
        key = r[0], r[2] >> 30, motion in LEDGE
        if key not in grown:
            if r[0] >= base:
                data, intern = files[r[0] - base][:2]
            else:
                data, intern, _, _ = payload(pak, r[0])
            new = enlarged(data, reloc_slots(data, intern), r[2], size, motion in LEDGE)
            grown[key] = r[0] if new is None else base + len(files)
            if new:
                files.append(new)
        r[0] = grown[key]
    return out, menu, files, bytes(bank.ram)


def add_fighter(rows, menu, files, main_size, fighter=TIFA, source=CAPTAIN, attr=ATTR):
    path = ASSETS / 'remix' / 'fighters.bin'
    blob = bytearray(path.read_bytes())
    region = 16 + struct.unpack_from('<I', blob, 8)[0] * 0x80
    record = bytearray(blob[16 + source * 0x80:16 + (source + 1) * 0x80])
    struct.pack_into('<I', record, 0, fighter)
    struct.pack_into('<9I', record, 4, *files)
    struct.pack_into('<II', record, 0x28, main_size, attr)
    at = len(blob) - region
    struct.pack_into('<IIII', record, 0x34, len(rows), at, len(menu), at + len(rows) * 12)
    for row in rows + menu:
        blob += struct.pack('<III', *row)
    blob[16 + fighter * 0x80:16 + (fighter + 1) * 0x80] = record
    path.write_bytes(bytes(blob))


def patch_ram(ram, who=TIFA, costumes=OUTFITS * 2, source=CAPTAIN, defaults=(0, 6, 1, 5, 2, 3, 4, 0), plain=()):
    """The rows of the per-character tables are copied from the fighter `source`; those in `plain` are cleared instead."""
    text = SYMBOLS.read_text()
    ram = bytearray(ram)

    def at(name):
        return int(re.search(rf'REMIX_SYM_{name} (0x\w+)u', text).group(1), 16) - RAM_BASE

    tables = {4: ('jab_3', 'jab_3_action', 'jab_3_timer', 'rapid_jab_begin_action', 'rapid_jab_loop_action', 'rapid_jab_ending_action',
                  'rapid_jab_unknown', 'rapid_jab', 'ai_behaviour', 'ai_attack_prevent', 'ai_aerial_chase', 'ai_long_range', 'label_height',
                  'winner_bgm', 'falcon_dive_id', 'action_string', 'recovery_logic', 'cpu_post_process', 'cpu_attack_weight',
                  'lv10_ai_behaviour', 'nsp_shoot_custom_move', 'pipe_turn', 'fighter_DK_mode', 'magnifying_glass_zoom',
                  'costume_shield_color', 'singleplayer_vs_preview'),
              8: ('entry_action',), 12: ('kirby_inhale_struct',), 28: ('yoshi_egg',), 1: ('sound_type', 'ness_jump', 'fighter_reflect'),
              2: ('crowd_chant_fgm', 'remix_1p_end_bgm')}
    for size, names in tables.items():
        for name in names:
            table = at(f'Character__{name}__table')
            row = MARIO if name.startswith('rapid_jab') else source     # her jab ends with the third punch
            ram[table + who * size:table + (who + 1) * size] = bytes(size) if name in plain else ram[table + row * size:table + (row + 1) * size]
    chant = at('Character__crowd_chant_fgm__table') + who * 2
    ram[chant:chant + 2] = struct.pack('>H', 0x2B7)     # nobody recorded the crowd calling her
    for name in ('Costumes__extra_costumes_table', 'Costumes__stock_icon_palette_array_table'):
        ram[at(name) + who * 4:at(name) + who * 4 + 4] = bytes(4)
    ram[at('Costumes__select___num_costumes') + who] = costumes - 1
    row = at('Character__default_costume__table') + who * 8
    ram[row:row + 8] = bytes(defaults)      # C buttons, then red, blue and green team
    # She was a D-pad variant of Dr. Mario's; hers is only a voice (mnRemixVariantHasVoice).
    variants = at('Character__variants__table')
    for fighter in range(0x61):
        for k in range(variants + fighter * 4, variants + fighter * 4 + 4):
            if ram[k] == who or fighter == who:
                ram[k] = 0x1C
    for name, start in (('BTT', 17), ('BTP', 29), ('REMIX_BTT', 17), ('REMIX_BTP', 29)):
        ram[at(f'Character__{name}_TABLE') + who] = start + source
    return bytes(ram)


def add_art(pak, tris):
    back = Image.new('RGBA', (128, 128))
    for y in range(128):
        for x in range(128):
            t = y / 127
            back.putpixel((x, y), (int(120 - 70 * t), int(28 - 14 * t), int(44 - 20 * t), 255))
    face = head(tris, 0, body.NEUTRAL, (128, 128), 160, 770, 0.35)
    back.alpha_composite(face)
    portrait = back.resize((32, 32), Image.Resampling.LANCZOS)
    pak = add_sprite(pak, PORTRAITS, PORTRAIT, PORTRAIT_SOURCE, False, rgba5551(portrait), (32, 32, 32))
    data, intern, extern, deps = payload(pak, PORTRAITS)
    pad = PORTRAIT + PORTRAIT_FLASH - len(data)
    pak = replace_file(pak, PORTRAITS, data + bytes(pad), intern, extern, deps)
    flash = ImageEnhance.Brightness(portrait).enhance(1.45)
    pak = add_sprite(pak, PORTRAITS, PORTRAIT + PORTRAIT_FLASH, PORTRAIT_SOURCE + PORTRAIT_FLASH, False, rgba5551(flash), (32, 32, 32))

    names, n_intern, _, _ = payload(pak, NAMES)
    LETTERS['A'] = (0x1838, 14, 22)
    pak = add_sprite(pak, NAMES, NAME, NAME_SOURCE, False, name_plate(names, n_intern, 'TIFA'), (72, 72, 16))

    cards, c_intern, extern, deps = payload(pak, CARDS)
    marth, tiny, wolf = 0x6588, 0x9548, 0x5B38
    word, x = Image.new('L', (32, 12)), 1
    for off, first, last in ((tiny, 1, 7), (tiny, 8, 10), (wolf, 21, 25), (marth, 10, 17)):
        letter = read_name(cards, c_intern, off).crop((first, 0, last + 1, 12))
        word.paste(letter, (x, 0))
        x += last - first + 1
    word.save(str(WORKSPACE / 'tifa/card.png'))
    portrait.save(str(WORKSPACE / 'tifa/portrait.png'))
    slots, start = reloc_slots(cards, c_intern), len(cards)
    if start + 496 != CARD:
        raise SystemExit(f'title card names file is {start:#x} bytes')
    data = bytearray(cards) + bytes(480) + cards[CARD_SOURCE - 16:CARD_SOURCE + 68]
    data += bytes(start + 0x240 - len(data))
    struct.pack_into('>h', data, CARD + 4, x + 1)
    struct.pack_into('>hh', data, CARD - 16, x + 1, 32)
    slots += [((CARD + 52) // 4, (CARD - 16) // 4), ((CARD - 8) // 4, start // 4)]
    write_chain(data, slots)
    write_sprite(data, c_intern, CARD, nibbles(word))
    return replace_file(pak, CARDS, bytes(data), c_intern, extern, deps)


def clip(path):
    """16 kHz mono samples at one loudness, without the silence around them."""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '1', '-ar', '16000', '-f', 's16le', '-'],
                         check=True, capture_output=True).stdout
    pcm = array.array('h', raw)
    peak = max(max(pcm), -min(pcm))
    loud = [i for i, v in enumerate(pcm) if abs(v) > peak * 0.03]
    pcm = pcm[max(0, loud[0] - 80):loud[-1] + 800]
    rms = (sum(v * v for v in pcm) / len(pcm)) ** 0.5
    gain = min(30000 / peak, 6800 / rms)
    return array.array('h', (int(v * gain) for v in pcm))


def write_voices():
    for name, paths in (('tifa_english.bin', [VOICES / 'en' / f'{e}.wav' for _, e, _ in CLIPS]),
                        ('tifa_japanese.bin', [VOICES / 'jp' / f'{j}.wav' for _, _, j in CLIPS])):
        clips, first = [clip(p) for p in paths], 0
        head_words = [len(clips)]
        for c in clips:
            head_words += [first, len(c)]
            first += len(c)
        (ASSETS / 'audio' / name).write_bytes(struct.pack(f'<{len(head_words)}I', *head_words) + b''.join(c.tobytes() for c in clips))


def register_files(first, count, folder='reloc_tifa'):
    RELOC_H.write_text(re.sub(r'(#define RELOC_FILE_COUNT) \d+', rf'\1 {first + count}', RELOC_H.read_text()))
    order = ['reloc_tifa', 'reloc_gex', 'reloc_channels', 'reloc_brian', 'reloc_shantae', 'reloc_ikea', 'reloc_kmart']       # as they are installed
    later = order[order.index(folder):]
    lines = [line for line in RELOC_CPP.read_text().splitlines() if not any(f'{name}/' in line for name in later)]
    while lines[-1].strip() in ('};', ''):
        lines.pop()
    lines[-1] = re.sub(r'",? /\*', '", /*', lines[-1])
    lines += [f'\t"{folder}/file_{fid}", /* {fid} */' for fid in range(first, first + count)] + ['};']
    RELOC_CPP.write_text('\n'.join(lines) + '\n')


def main():
    pak_path, ram_path = ASSETS / 'reloc.pak', ASSETS / 'remix' / 'ram_image.bin'
    pak = pak_path.read_bytes()
    base = struct.unpack_from('<I', pak, 12)[0]
    model, geom, tris, luts = model_files(pak)
    model = (*model[:3], [base if d == 'geom' else d for d in model[3]])
    main_data = main_file(pak, base + 1, base + 3, base + 4, base + 6, luts)
    rows, menu, anims, ram = add_moves(pak, patch_ram(ram_path.read_bytes()), base + 7)
    files = [geom, model, main_data, water_kick(pak), lifestream(pak), *materia(pak, base + 5), *anims]
    pak = append_files(pak, files)
    pak = add_art(pak, tris)
    pak_path.write_bytes(pak)
    grown = len(ram) - ram_path.stat().st_size
    ram_path.write_bytes(ram)
    # main, moves, menu moves (her geometry: the display code finds the colours there), model, shield poses, specials 1 to 4
    add_fighter(rows, menu, (base + 2, MOVES, base, base + 1, 334, base + 6, base + 3, 333, base + 4), len(main_data[0]))
    write_voices()
    register_files(base, len(files))
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    print(f'Tifa installed: files {base} to {base + len(files) - 1}, scripts {grown} bytes, {len(CLIPS)} clips in two languages')


if __name__ == '__main__':
    main()
