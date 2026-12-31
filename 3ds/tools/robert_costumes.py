"""Give Robert one costume per Minecraft skin in the robert/skins folder.

Runs after install_robert_moves, which restores a pack saved without costumes.
Costume 0 is Bearman's skin; the PNGs in SKINS follow in name order. Everything
written here stays in the local cooked assets.

The model's joint lists no longer load a texture. The geometry file carries one
load list per costume at LOADS + costume * LOAD_STRIDE, and the fighter display
code (ftDisplayMainRobertSkin) runs the right one before the joints are drawn.
"""
import re
import array
import struct
import wave
from pathlib import Path

from PIL import Image

from install_pichu import payload, reloc_slots, replace_file, sprite_buffer, write_chain, write_sprite
from work_paths import WORKSPACE, material

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
SYMBOLS = WORKSPACE / 'BattleShip-remix/port/remix/remix_symbols.h'
BASE_SKIN = WORKSPACE / 'steve/bearman_skin.png'
SKINS = material('robert_art', 'robert') / 'skins'
RAM_BASE = 0x80400000
GEOM, MODEL, MAIN = 5520, 5521, 5522
SHIELD_AT, SHIELD = 0x488 + 0x74, 335.0       # Falcon's 290 left the bigger head and feet outside
GEOM_SIZE, MODEL_SIZE = 5512, 51888
LOADS, LOAD_STRIDE = 0x1588, 0x100
MAX_COSTUMES = 6  # Falcon's stock icon list has six entries.
SMASH_LIST = LOADS + LOAD_STRIDE * MAX_COSTUMES     # FTROBERT_SMASH in ftdisplaymain.c
UP_SMASH_LIST = SMASH_LIST + 0x200                   # FTROBERT_UP_SMASH in ftdisplaymain.c
HOVER_LIST = UP_SMASH_LIST + 0x200                   # FTROBERT_HOVER in ftdisplaymain.c
HOVER_FADE_LIST = HOVER_LIST + 0x200                  # FTROBERT_HOVER_FADE in ftdisplaymain.c
LOADS_END = HOVER_FADE_LIST + 0x200
HOVER_HALF = 85
UP_SMASH_HALF = 200     # the hitbox is 400 across
SMASH_X, SMASH_Y, SMASH_HALF = 290, 190, 130  # the hitboxes in install_robert_moves sit on these
STOCK_LUTS = range(0x388, 0x3A0, 4)
STOCK_SPRITE = 0xC6A8
PICHU, YZELDA, ROBERT = 0x60, 0x61, 0x62

# Inner and outer layer boxes: (inner x, inner y, outer x, outer y, w, h, d).
BOXES = (
    (0, 0, 32, 0, 8, 8, 8),       # head
    (16, 16, 16, 32, 8, 12, 4),   # body
    (0, 16, 0, 32, 4, 12, 4),     # right leg
    (16, 48, 0, 48, 4, 12, 4),    # left leg
    (40, 16, 40, 32, 4, 12, 4),   # right arm
    (32, 48, 48, 48, 4, 12, 4),   # left arm
)
SMASH_PICTURE = SKINS.parent / 'down-smash.jpg'
HOVER_PICTURE = SKINS.parent / 'down-smash-hover.webp'
UP_SMASH_PICTURE = SKINS.parent / 'up-smash.webp'
SELECT = SKINS.parent / 'select.wav'     # played when he is picked
STAR_KO = SKINS.parent / 'microsoft-star-ko.wav'


def faces(w, h, d):
    """Skin layout of a box: right, front, left, back, top, bottom."""
    return ((0, d, d, h), (d, d, w, h), (d + w, d, d, h), (2 * d + w, d, w, h), (d, 0, w, d), (d + w, 0, w, d))


def widen_arm(img, x, y):
    """Stretch a slim (3 wide) arm to the 4 wide layout the model uses."""
    out = Image.new('RGBA', (16, 16), (0, 0, 0, 0))
    for (sx, sy, sw, sh), (dx, dy, dw, dh) in zip(faces(3, 12, 4), faces(4, 12, 4)):
        part = img.crop((x + sx, y + sy, x + sx + sw, y + sy + sh))
        out.paste(part.resize((dw, dh), Image.Resampling.NEAREST), (dx, dy))
    img.paste(out, (x, y))


def flat_skin(path):
    """64x64 skin with its outer layer painted onto the inner one."""
    img = Image.open(path).convert('RGBA')
    if img.width % 64 or img.height not in (img.width, img.width // 2):
        raise SystemExit(f'{path} is not a Minecraft skin ({img.width}x{img.height})')
    if img.width != 64:
        img = img.resize((64, img.height * 64 // img.width), Image.Resampling.NEAREST)
    if img.height == 32:
        # Old layout: the left limbs are the right ones mirrored.
        old, img = img, Image.new('RGBA', (64, 64), (0, 0, 0, 0))
        img.paste(old, (0, 0))
        for sx, sy, dx, dy in ((0, 16, 16, 48), (40, 16, 32, 48)):
            boxes = faces(4, 12, 4)
            for src, dst in zip((2, 1, 0, 3, 4, 5), boxes):
                bx, by, bw, bh = boxes[src]
                part = old.crop((sx + bx, sy + by, sx + bx + bw, sy + by + bh))
                img.paste(part.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (dx + dst[0], dy + dst[1]))
    elif all(img.getpixel((x, y))[3] == 0 for x in (54, 55) for y in range(20, 32)):
        for x, y in ((40, 16), (32, 48), (40, 32), (48, 48)):
            widen_arm(img, x, y)
    outer = img.crop((32, 0, 64, 16))
    # A fully opaque hat area is an unused one that was filled in, not a hat.
    hat = any(outer.getpixel((x, y))[3] < 128 for x in range(32) for y in range(8, 16))
    out = Image.new('RGBA', (64, 64), (0, 0, 0, 255))
    for ix, iy, ox, oy, w, h, d in BOXES:
        size = (2 * (w + d), h + d)
        inner = img.crop((ix, iy, ix + size[0], iy + size[1]))
        out.alpha_composite(inner, (ix, iy))
        if ix or iy or hat:
            over = img.crop((ox, oy, ox + size[0], oy + size[1]))
            out.alpha_composite(over, (ix, iy))
    return out.convert('RGB')


def color(rgb):
    r, g, b = rgb
    return ((r >> 3) << 11) | ((g >> 3) << 6) | ((b >> 3) << 1) | 1


def indexed(img):
    """CI8 texels and a 256-entry palette."""
    texels = [color(rgb) for rgb in img.getdata()]
    if len(set(texels)) > 256:
        img = img.quantize(256, method=Image.Quantize.MEDIANCUT).convert('RGB')
        texels = [color(rgb) for rgb in img.getdata()]
    colors = sorted(set(texels))
    pal = colors + [1] * (256 - len(colors))
    index = {c: i for i, c in enumerate(colors)}
    return struct.pack('>256H', *pal), bytes(index[t] for t in texels)


def load_list():
    """Load a 256-colour palette and a 64x64 CI8 texture. Returns the list and its two pointer offsets."""
    words = [
        (0xE7000000, 0), (0xE3001001, 0x8000),
        (0xFD100000, 0), (0xE8000000, 0), (0xF5000100, 0x07000000), (0xE6000000, 0),
        (0xF0000000, 0x073FC000), (0xE7000000, 0),
        (0xFD500000, 0), (0xF5500000, 0x07098260), (0xE6000000, 0),
        (0xF3000000, (7 << 24) | (2047 << 12) | 256), (0xE7000000, 0),
        (0xF5480000 | (8 << 9), 0x00098260), (0xF2000000, (63 << 14) | (63 << 2)),
        (0xDF000000, 0),
    ]
    return b''.join(struct.pack('>II', *w) for w in words), 2 * 8 + 4, 8 * 8 + 4


def two_cycles(data):
    """His parts were built for one-cycle drawing, which leaves out the environment colour: he never faded with a Cloaking Device."""
    one, two = bytes.fromhex('E3000A0100000000'), bytes.fromhex('E3000A0100100000')
    at = [o for o in range(0, len(data) - 7, 8) if data[o:o + 8] == one]
    if not at and data.find(two) < 0:
        raise SystemExit("Robert's drawing mode is not where it was")
    for o in at:
        data[o:o + 8] = two


def smash_pictures(data, slots):
    """The pictures over his smash attacks' hitboxes (ftDisplayMainRobertSmash draws them)."""
    down = Image.open(SMASH_PICTURE).convert('RGBA')
    picture_list(data, slots, SMASH_LIST, down, [(side * SMASH_X, SMASH_Y, 0) for side in (-1, 1)], SMASH_HALF)
    # In front of his head, which the hitbox sits on.
    picture_list(data, slots, UP_SMASH_LIST, Image.open(UP_SMASH_PICTURE).convert('RGBA'), [(0, 0, 120)], UP_SMASH_HALF)
    # Circles his foot in the forward smash.
    picture_list(data, slots, HOVER_LIST, Image.open(HOVER_PICTURE).convert('RGBA'), [(0, 0, 200)], HOVER_HALF)
    # The ones it leaves behind.
    picture_list(data, slots, HOVER_FADE_LIST, Image.open(HOVER_PICTURE).convert('RGBA'), [(0, 0, 180)], HOVER_HALF, True)


def picture_list(data, slots, place, picture, centres, half, fades=False):
    """A display list at `place` that draws the picture as an upright square at each centre.

    With `fades`, the primitive colour's alpha sets how solid it is."""
    picture = picture.resize((64, 64), Image.Resampling.LANCZOS)
    pal, texels = indexed(picture.convert('RGB'))
    clear = [a < 128 for a in picture.getchannel('A').getdata()]
    if any(clear):
        pal, texels = indexed(picture.convert('RGB').quantize(255, method=Image.Quantize.MEDIANCUT).convert('RGB'))
        if pal[510:512] != b'\0\1':
            raise SystemExit('the last palette entry is taken')
        pal, texels = pal[:510] + b'\0\0', bytes(255 if c else t for c, t in zip(clear, texels))
    load, pal_ptr, tex_ptr = load_list()
    vtx = len(data)
    for cx, cy, cz in centres:
        for x, y, s, t in ((-1, 1, 0, 0), (-1, -1, 0, 64), (1, -1, 64, 64), (1, 1, 64, 0)):
            data += struct.pack('>hhhHhhI', cx + x * half, cy + y * half, cz, 0, s * 32, t * 32, 0xFFFFFFFF)
    n = len(centres) * 4
    head = [
        (0xE7000000, 0), (0xE3000A01, 0x00100000), (0xD9DDFFFF, 0),
        (0xE2001E01, 0), (0xE200001C, 0x005049D8 if fades else 0x0C193078),      # blended, or cut out by alpha; depth tested
        (0xFCFF97FF, 0xFFFCFE38) if fades else (0xFCFFFFFF, 0xFFFCF238), (0xD7000002, 0xFFFFFFFF),
    ]
    tail = [
        (0x01000000 | n << 12 | n * 2, 0), (0x06000204, 0x00000406), *([(0x06080A0C, 0x00080C0E)] if n == 8 else []),
        (0xE7000000, 0), (0xE3001001, 0), (0xE200001C, 0x00552078), (0xD9FFFFFF, 0x00220000), (0xDF000000, 0),
    ]
    pack = lambda words: b''.join(struct.pack('>II', *w) for w in words)
    dl = pack(head) + load[:-8] + pack(tail)
    if len(dl) > UP_SMASH_LIST - SMASH_LIST:
        raise SystemExit('smash picture list is too long')
    data[place:place + len(dl)] = dl
    at = place + len(head) * 8
    slots.append(((at + pal_ptr) // 4, len(data) // 4))
    data += pal
    slots.append(((at + tex_ptr) // 4, len(data) // 4))
    data += texels
    slots.append(((at + len(load) - 8 + 4) // 4, vtx // 4))


def patch_geom(pak, skins):
    data, intern, extern, deps = payload(pak, GEOM)
    if len(data) != GEOM_SIZE:
        raise SystemExit(f'Robert geometry is {len(data)} bytes, expected {GEOM_SIZE}')
    data = bytearray(data)
    slots = reloc_slots(data, intern)
    dropped = set()
    images = [s for s, _t in slots if struct.unpack_from('>I', data, s * 4 - 4)[0] in (0xFD100000, 0xFD500000)]
    for slot in images:
        # Blank the load, from the palette mode up to the tile size, and the closing "palette off".
        off = slot * 4 - 4
        dropped.add(slot)
        if struct.unpack_from('>I', data, off)[0] != 0xFD100000:
            continue
        cur = off - 8
        while True:
            op = data[cur]
            struct.pack_into('>II', data, cur, 0xE7000000, 0)
            cur += 8
            if op == 0xF2:
                break
        while data[cur] != 0xDF:
            if struct.unpack_from('>II', data, cur) == (0xE3001001, 0):
                struct.pack_into('>II', data, cur, 0xE7000000, 0)
            cur += 8
    if len(images) != 12:
        raise SystemExit(f'expected 12 texture pointers in Robert geometry, found {len(images)}')
    slots = [s for s in slots if s[0] not in dropped]
    data += bytes(LOADS_END - len(data))
    for n, skin in enumerate(skins):
        pal, texels = indexed(skin)
        dl, pal_ptr, tex_ptr = load_list()
        at = LOADS + n * LOAD_STRIDE
        data[at:at + len(dl)] = dl
        slots.append(((at + pal_ptr) // 4, len(data) // 4))
        data += pal
        slots.append(((at + tex_ptr) // 4, len(data) // 4))
        data += texels
    two_cycles(data)
    smash_pictures(data, slots)
    write_chain(data, slots)
    return replace_file(pak, GEOM, bytes(data), slots[0][0], extern, deps)


def patch_stock(pak, skins):
    """Each palette entry is one pixel of the face, so every costume gets its own picture."""
    data, intern, extern, deps = payload(pak, MODEL)
    if len(data) != MODEL_SIZE:
        raise SystemExit(f'Robert model is {len(data)} bytes, expected {MODEL_SIZE}')
    data = bytearray(data)
    slots = [list(s) for s in reloc_slots(data, intern)]
    targets = {s[0]: s for s in slots}
    _sp, sprite, bitmap, _n = sprite_buffer(data, intern, STOCK_SPRITE)
    if (bitmap.width_img, bitmap.actualHeight, data[STOCK_SPRITE + 49]) != (16, 10, 0):
        raise SystemExit('Robert stock icon is not the 16x10 CI4 template')
    # The CI8 path takes its row length from the visible width, so store 8 wide rows.
    struct.pack_into('>H', data, sprite.bitmap_off + 2, 8)
    pixels = bytearray(80)
    for y in range(8):
        for x in range(8):
            pixels[(y + 1) * 8 + x] = 1 + y * 8 + x
    data += bytes(-len(data) % 8)
    targets[(sprite.bitmap_off + 8) // 4][1] = len(data) // 4
    data += bytes(80)
    luts = []
    for skin in skins:
        luts.append(len(data))
        face = [color(rgb) for rgb in skin.crop((8, 8, 16, 16)).getdata()]
        data += struct.pack('>72H', 0, *face, *([0] * 7))
    targets[(STOCK_SPRITE + 32) // 4][1] = luts[0] // 4
    struct.pack_into('>HH', data, STOCK_SPRITE + 28, 0, 72)
    data[STOCK_SPRITE + 49] = 1
    write_chain(data, slots)
    write_sprite(data, intern, STOCK_SPRITE, bytes(pixels))
    pak = replace_file(pak, MODEL, bytes(data), intern, extern, deps)

    main, m_intern, m_extern, m_deps = payload(pak, MAIN)
    main = bytearray(main)
    ext = [list(s) for s in reloc_slots(main, m_extern)]
    wanted = {off // 4: n for n, off in enumerate(STOCK_LUTS)}
    hit = 0
    for slot in ext:
        if slot[0] in wanted:
            n = wanted[slot[0]]
            slot[1] = luts[n if n < len(luts) else 0] // 4
            hit += 1
    if hit != 6:
        raise SystemExit(f'found {hit} of 6 stock palettes in Robert main')
    write_chain(main, ext)
    if struct.unpack_from('>f', main, SHIELD_AT)[0] not in (290.0, SHIELD):
        raise SystemExit("Robert's shield size is not where it was")
    struct.pack_into('>f', main, SHIELD_AT, SHIELD)
    return replace_file(pak, MAIN, bytes(main), m_intern, m_extern, m_deps)


def patch_tables(count):
    text = SYMBOLS.read_text()

    def at(name):
        return int(re.search(rf'REMIX_SYM_{name} (0x\w+)u', text).group(1), 16) - RAM_BASE

    path = ASSETS / 'remix' / 'ram_image.bin'
    ram = bytearray(path.read_bytes())
    last = count - 1
    ram[at('Costumes__select___num_costumes') + ROBERT] = last
    pick = [n % count for n in range(4)]
    row = at('Character__default_costume__table') + ROBERT * 8
    # C-button costumes, then red, blue and green team; Bearman's own skin is the blue one.
    ram[row:row + 8] = bytes(pick + [2 % count, 0, 1 % count, last])
    # The mod's tables stop before the added fighters: use the stages of the
    # fighter each one is based on (targets start at stage 17, platforms at 29).
    for fkind, owner in ((PICHU, 9), (YZELDA, 5), (ROBERT, 7)):
        for name, start in (('BTT', 17), ('BTP', 29), ('REMIX_BTT', 17), ('REMIX_BTP', 29)):
            ram[at(f'Character__{name}_TABLE') + fkind] = start + owner
    path.write_bytes(bytes(ram))


def write_clip(source, name):
    """16 kHz mono clip for src/extra_fgm.c, in the bank layout of install_pichu_extras."""
    with wave.open(str(source)) as clip:
        if (clip.getframerate(), clip.getnchannels(), clip.getsampwidth()) != (16000, 1, 2):
            raise SystemExit(f'{source.name} is not 16 kHz mono 16-bit')
        pcm = array.array('h', clip.readframes(clip.getnframes()))
    peak = max(max(pcm), -min(pcm))
    pcm = array.array('h', (v * 30000 // peak for v in pcm))
    (ASSETS / 'audio' / name).write_bytes(struct.pack('<3I', 1, 0, len(pcm)) + pcm.tobytes())


def main():
    write_clip(STAR_KO, 'microsoft_star_ko.bin')
    write_clip(SELECT, 'robert_select.bin')
    # The C side knows these two by number: remixSkin in remix_added_fighters.h (Google, 1)
    # and ROBERT_MICROSOFT_COSTUME in ftremixrobert.c (2).
    files = sorted(SKINS.glob('*.png'))
    for place, name in enumerate(('google', 'microsoft')):
        found = [f for f in files if f.stem.lower().endswith(name)]
        if not found:
            raise SystemExit(f'{SKINS} needs a skin named {name}')
        files.remove(found[0])
        files.insert(place, found[0])
    if len(files) > MAX_COSTUMES - 1:
        raise SystemExit(f'{SKINS} has {len(files)} skins; Robert has room for {MAX_COSTUMES - 1}')
    skins = [flat_skin(path) for path in [BASE_SKIN, *files]]
    path = ASSETS / 'reloc.pak'
    pak = patch_stock(patch_geom(path.read_bytes(), skins), skins)
    path.write_bytes(pak)
    patch_tables(len(skins))
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    print(f'Robert costumes: {", ".join(["bearman", *(f.stem for f in files)])}')


if __name__ == '__main__':
    main()
