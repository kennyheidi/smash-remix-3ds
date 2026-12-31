"""Robert's series symbol: the coin of his bomb as a flat Smash 64 emblem.

One set of triangles, traced from the 40x40 coin picture, makes the results
screen model, the select screen logo and the symbol behind the damage number.
Runs after robert_costumes. The C side holds LOGO_SPRITE (remix_css_data.h) and
MODEL_DESC (remix_added_fighters.h).
"""
import math
import struct
from pathlib import Path

from PIL import Image, ImageDraw

from install_pichu import payload, reloc_slots, replace_file, sprite_buffer, write_chain, write_sprite

PAK = Path(__file__).resolve().parents[1] / 'assets' / 'reloc.pak'
LOGOS, LOGO_SOURCE, LOGO_SPRITE = 20, 0x32B8, 0xFE68
MODELS, DESC_SOURCE, DESC_SIZE, MODEL_DESC = 35, 0x3828, 0x84, 0xDD30
HUD, HUD_SPRITE, HUD_SIZE = 5521, 0xC848, 28
OUTER, INNER = 19.6, 13.3       # rim, in picture pixels from the coin's centre


def polar(radius, degrees, cx=0.0, cy=0.0):
    a = math.radians(degrees)
    return cx + radius * math.cos(a), cy + radius * math.sin(a)


def strip(outside, inside):
    out, n = [], len(outside)
    for i in range(n):
        j = (i + 1) % n
        out += [(outside[i], outside[j], inside[j]), (outside[i], inside[j], inside[i])]
    return out


def coin():
    """Triangles, y up, centred on the coin."""
    turn = [i * 360 / 32 for i in range(32)]
    tris = strip([polar(OUTER, a) for a in turn], [polar(INNER, a) for a in turn])
    # Eye: a round lid with a point on each side, and a hole for the pupil.
    ex, ey = 0.0, 4.4
    right = [(10.0, -0.9), (7.2, 1.9)] + [polar(6.6, a) for a in (45, 60, 75, 90)]
    top = right + [(-x, y) for x, y in right[-2::-1]]
    low = [polar(6.6, a) for a in (-135, -120, -105, -90, -75, -60, -45)]
    lid = top + [(-7.2, -2.9)] + low + [(7.2, -2.9)]
    pupil = [polar(3.5, math.degrees(math.atan2(y, x))) for x, y in lid]
    tris += [tuple((x + ex, y + ey) for x, y in t) for t in strip(lid, pupil)]
    # Pillar down to the rim, and the mound at its foot.
    w, neck = 2.6, -3.0
    foot = -math.sqrt(INNER ** 2 - w ** 2)
    tris += [((-w, neck), (-w, foot), (w, foot)), ((-w, neck), (w, foot), (w, neck)), ((-w, foot), (0.0, -INNER), (w, foot))]
    end = math.degrees(math.atan2(foot, w))
    arc = [polar(INNER, -52 + (end + 52) * i / 3) for i in range(4)]
    for side in (1, -1):
        for a, b in zip(arc, arc[1:]):
            tris.append(((side * w, -10.3), (side * a[0], a[1]), (side * b[0], b[1])))
    out = []
    for a, b, c in tris:
        area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        out.append((a, b, c) if area > 0 else (a, c, b))
    return out


def picture(tris, w, h, cx, cy, radius, level):
    """4-bit intensity pixels."""
    big, k = 8, 8 * radius / OUTER
    img = Image.new('L', (w * big, h * big), 0)
    draw = ImageDraw.Draw(img)
    for t in tris:
        draw.polygon([(cx * big + x * k, cy * big - y * k) for x, y in t], fill=255)
    px = [round(v * level / 255) for v in img.resize((w, h), Image.Resampling.BOX).getdata()]
    return bytes(px[i] << 4 | px[i + 1] for i in range(0, len(px), 2))


def add_logo(pak, tris, at=LOGO_SPRITE):
    data, intern, extern, deps = payload(pak, LOGOS)
    slots, pixels = reloc_slots(data, intern), len(data)
    if pixels + 0x610 != at:
        raise SystemExit(f'emblem sprites file is {pixels:#x} bytes')
    data = bytearray(data) + bytes(0x600) + data[LOGO_SOURCE - 16:LOGO_SOURCE + 68]
    data += bytes(-len(data) % 8)
    slots += [((at - 8) // 4, pixels // 4), ((at + 52) // 4, (at - 16) // 4)]
    write_chain(data, slots)
    write_sprite(data, intern, at, picture(tris, 64, 48, 42, 24, 20, 9))
    return replace_file(pak, LOGOS, bytes(data), intern, extern, deps)


def add_model(pak, tris, at=MODEL_DESC):
    data, intern, extern, deps = payload(pak, MODELS)
    slots = reloc_slots(data, intern)
    if len(data) != at:
        raise SystemExit(f'emblem models file is {len(data):#x} bytes')
    data = bytearray(data) + data[DESC_SOURCE:DESC_SOURCE + DESC_SIZE]
    data += bytes(-len(data) % 8)
    k = 135 / OUTER
    words = [(0xE7000000, 0), (0xFCFFFFFF, 0xFFFE7D3E), (0xDE000000, 0x0E000000), (0xD7000000, 0)]
    for i in range(0, len(tris), 10):
        batch = tris[i:i + 10]
        start = len(data)
        for x, y in (p for t in batch for p in t):
            data += struct.pack('>hhhHhhI', round(x * k), round(y * k) + 14, 0, 0, 0, 0, 0x7F00)
        n = len(batch) * 3
        words.append((0x01000000 | n << 12 | n << 1, start))
        for i in range(0, n, 3):
            words.append((0x05000000 | i * 2 << 16 | (i + 1) * 2 << 8 | (i + 2) * 2, 0))
    words.append((0xDF000000, 0))
    dl = len(data)
    for i, (w0, w1) in enumerate(words):
        if w0 >> 24 == 1:
            slots.append(((dl + i * 8 + 4) // 4, w1 // 4))
        data += struct.pack('>II', w0, w1)
    slots.append(((at + 0x30) // 4, dl // 4))
    write_chain(data, slots)
    return replace_file(pak, MODELS, bytes(data), intern, extern, deps)


def add_hud(pak, tris):
    data, intern, extern, deps = payload(pak, HUD)
    _, sprite, bitmap, _ = sprite_buffer(data, intern, HUD_SPRITE)
    data, size = bytearray(data), HUD_SIZE
    data += bytes(-len(data) % 8)
    slots = [list(s) for s in reloc_slots(data, intern)]
    next(s for s in slots if s[0] == (sprite.bitmap_off + 8) // 4)[1] = len(data) // 4
    data += bytes(32 * size // 2)
    write_chain(data, slots)
    struct.pack_into('>hh', data, HUD_SPRITE + 4, size, size)
    struct.pack_into('>hh', data, HUD_SPRITE + 0x2C, size, size)
    struct.pack_into('>hh', data, sprite.bitmap_off, size, 32)
    struct.pack_into('>h', data, sprite.bitmap_off + 12, size)
    write_sprite(data, intern, HUD_SPRITE, picture(tris, 32, size, size / 2, size / 2, size / 2 - 0.3, 15))
    return replace_file(pak, HUD, bytes(data), intern, extern, deps)


def main():
    tris = coin()
    pak = PAK.read_bytes()
    for step in (add_logo, add_model, add_hud):
        pak = step(pak, tris)
    PAK.write_bytes(pak)
    print(f'Robert emblem: {len(tris)} triangles')


if __name__ == '__main__':
    main()
