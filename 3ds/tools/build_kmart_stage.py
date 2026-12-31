"""The KMART stage: a discount store on a piece of its car park, afloat, with shopping carts for platforms. Everything is made here but
for the photo behind it (workspace/kmart/SOURCES.md). The parts of the IKEA stage that fit are used again."""
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import build_ikea_stage as ikea
from build_channel_stage import Model, wallpaper
from build_ikea_stage import BACK, FRONT, LOT, LOT_FRONT, TALL, box, car, flat, grain, lit, tiles
from install_pichu import write_chain
from work_paths import WORKSPACE

PHOTO = WORKSPACE / 'kmart/photo.jpg'
HALF = ikea.HALF
SIDE_X, SIDE_Y, SIDE_HALF = 1300, 850, 470      # the carts at the sides roll: grremixkmart.c
TOP_Y, TOP_HALF = 1640, 470
PARTS = 'root', 'floor', 'left', 'right', 'top'
RED, TEAL, WHITE, CREAM, TAN = (206, 22, 38), (0, 140, 150), (255, 255, 255), (246, 242, 232), (204, 178, 138)

# The K on a grid 10 high, and the letters after it.
K = [((0, 0), (3.1, 0), (3.1, 10), (0, 10)), ((3.1, 3.6), (4.6, 5.3), (9.6, 10), (5.6, 10), (3.1, 7.4)), ((4.4, 5.1), (6.5, 0), (10.4, 0), (6.4, 7.0))]
MART = {
    'm': (7.4, [((0, 0), (1.8, 0), (1.8, 6), (0, 6)), ((1.8, 4.3), (5.6, 4.3), (7.4, 4.3), (6.4, 6), (1.8, 6)), ((2.8, 0), (4.6, 0), (4.6, 4.3), (2.8, 4.3)), ((5.6, 0), (7.4, 0), (7.4, 4.3), (5.6, 4.3))]),
    'a': (5.2, [((0, 0), (1.8, 0), (1.8, 3.6), (0, 3.6)), ((3.4, 0), (5.2, 0), (5.2, 6), (3.4, 6)), ((1.8, 0), (3.4, 0), (3.4, 1.3), (1.8, 1.3)), ((1.8, 2.4), (3.4, 2.4), (3.4, 3.6), (1.8, 3.6)), ((.3, 4.7), (3.4, 4.7), (3.4, 6), (.3, 6))]),
    'r': (4.2, [((0, 0), (1.8, 0), (1.8, 6), (0, 6)), ((1.8, 4.2), (4.2, 4.2), (4.2, 6), (1.8, 6))]),
    't': (4.4, [((1.2, 0), (3, 0), (3, 8), (1.2, 8)), ((0, 4.6), (1.2, 4.6), (1.2, 6), (0, 6)), ((3, 4.6), (4.4, 4.6), (4.4, 6), (3, 6)), ((3, 0), (4.4, 0), (4.4, 1.4), (3, 1.4))]),
}


def raised(shape, place, depth, colour):
    """One convex shape as a raised letter: its face, and the sides that show."""
    out = []
    for i in range(1, len(shape) - 1):
        pts = [place(*shape[0], depth), place(*shape[i], depth), place(*shape[i + 1], depth)]
        out.append((np.array(pts, float), None, [(*lit(pts, colour, 1.25),)] * 3, None))
    for i in range(len(shape)):
        a, b = shape[i], shape[(i + 1) % len(shape)]
        if b[1] > a[1] + .1 or b[0] < a[0] - .1:
            out += flat([place(*a, depth), place(*a, 0), place(*b, 0), place(*b, depth)], colour, bright=0.75)
    return out


def sign(x, y, height, z, turn=False):
    """K in red, mart in teal, as it hung over the doors. Returns the triangles and how wide it is."""
    k, out = height / 10, []
    place = (lambda u, v, d: (-HALF - d, y + v * k, x + u * k)) if turn else (lambda u, v, d: (x + u * k, y + v * k, z + d))
    for s in K:
        out += raised(s, place, 46, RED)
    at = 11.6
    for c in 'mart':
        wide, parts = MART[c]
        for s in parts:
            out += raised([(u + at, v) for u, v in s], place, 40, TEAL)
        at += wide + 1.2
    return out, (at - 1.2) * k


def pictures(m):
    ribs = Image.new('RGB', (32, 32), (240, 238, 232))
    d = ImageDraw.Draw(ribs)
    for x in range(0, 32, 8):
        d.rectangle((x, 0, x + 1, 31), fill=WHITE)
        d.rectangle((x + 6, 0, x + 7, 31), fill=(198, 194, 186))
    brick = grain((32, 32), (232, 214, 184), 6, 11)
    d = ImageDraw.Draw(brick)
    for y in range(0, 32, 8):
        d.line((0, y, 31, y), fill=(176, 154, 122))
        for x in range(0, 32, 16):
            d.line((x + (y // 8 % 2) * 8, y, x + (y // 8 % 2) * 8, y + 8), fill=(176, 154, 122))
    glass = Image.new('RGB', (32, 32), (62, 70, 74))
    d = ImageDraw.Draw(glass)
    for y in range(32):         # the lights inside
        d.line((0, y, 31, y), fill=(250, 240, 200) if y in (6, 7, 13, 14) else (110 + y * 2, 116 + y, 104))
    d.rectangle((0, 0, 31, 1), fill=(206, 208, 210))
    d.rectangle((0, 0, 1, 31), fill=(206, 208, 210))
    # A basket full of shopping seen through its wires, and from above.
    rng = np.random.default_rng(5)
    bright = [(226, 48, 48), (250, 206, 50), (60, 130, 206), (80, 172, 88), (240, 240, 236), (238, 130, 40), (146, 92, 176)]
    def goods(w, h, n, wires):
        img = Image.new('RGB', (w, h), (70, 74, 84))
        d = ImageDraw.Draw(img)
        for i in range(n):
            x, y, a, b = int(rng.integers(-4, w - 4)), int(rng.integers(-3, h - 3)), int(rng.integers(8, 17)), int(rng.integers(6, 13))
            c = bright[i % len(bright)]
            d.rectangle((x, y, x + a, y + b), fill=c, outline=tuple(v * 2 // 3 for v in c))
            d.line((x + 2, y + b // 2, x + a - 2, y + b // 2), fill=tuple(min(255, v + 70) for v in c))
        for x in range(0, w, wires):
            d.line((x, 0, x, h), fill=(226, 230, 236))
        for y in range(0, h, wires * 2):
            d.line((0, y, w, y), fill=(196, 202, 212))
        return img
    blue = Image.new('RGB', (64, 32), (24, 60, 190))
    d = ImageDraw.Draw(blue)
    font = ImageFont.truetype('/usr/share/fonts/liberation-sans-fonts/LiberationSans-Bold.ttf', 11)
    for y, t in ((3, 'BLUE LIGHT'), (16, 'SPECIAL')):
        w = d.textlength(t, font=font)
        d.text(((64 - w) / 2, y), t, font=font, fill=(255, 240, 90))
    return {'ribs': m.picture(ribs, True), 'brick': m.picture(brick, True), 'glass': m.picture(glass, True), 'roof': m.picture(grain((32, 32), (198, 196, 192), 9, 1), True),
            'road': m.picture(grain((32, 32), (112, 108, 106), 8, 4), True), 'rock': m.picture(ikea.rock(), True), 'goods': m.picture(goods(64, 32, 34, 5), True),
            'above': m.picture(goods(64, 32, 34, 8), True), 'blue': m.picture(blue)}


def store(p):
    F = HALF
    out = tiles([(-F, 0, FRONT), (F, 0, FRONT), (F, 0, BACK), (-F, 0, BACK)], WHITE, p['roof'], 420)
    out += flat([(-F, 0, FRONT + 14), (F, 0, FRONT + 14), (F, 0, FRONT), (-F, 0, FRONT)], RED)
    out += box(-F, F, -50, 0, BACK, FRONT + 14, RED, 'tub', bright=1.15)
    # white ribs above, bricks below, a canopy on posts between them
    out += box(-F, F, -560, -50, BACK, FRONT, CREAM, 'tub', p['ribs'], 230, 1.1)
    out += box(-F, F, -TALL, -560, BACK, FRONT, TAN, 'tub', p['brick'], 260, 1.15)
    z = FRONT + 230
    out += box(-F, F, -625, -560, FRONT, z, CREAM, 'b', bright=1.05)
    out += flat([(-F, -640, z + 3), (F, -640, z + 3), (F, -608, z + 3), (-F, -608, z + 3)], RED, bright=1.2)
    for i in range(9):
        x = -F + 90 + i * (2 * F - 180) / 8
        out += box(x - 28, x + 28, -TALL, -625, z - 70, z - 14, TAN, 'tub', bright=1.15)
    # doors and windows behind it
    out += tiles([(-520, -TALL, FRONT + 4), (620, -TALL, FRONT + 4), (620, -660, FRONT + 4), (-520, -660, FRONT + 4)], (255, 252, 235), p['glass'], 190, 1.2)
    for x0, x1 in ((-2050, -1050), (1080, 2060)):
        out += tiles([(x0, -TALL + 90, FRONT + 4), (x1, -TALL + 90, FRONT + 4), (x1, -690, FRONT + 4), (x0, -690, FRONT + 4)], (240, 240, 232), p['glass'], 200)
    tall = 440
    _, wide = sign(0, 0, tall, 0)
    out += sign(-wide / 2, -525, tall, FRONT)[0]
    tall = 270
    _, wide = sign(0, 0, tall, 0)
    out += sign((BACK + FRONT) / 2 - wide / 2, -450, tall, 0, True)[0]
    # on the roof: air conditioning, and the lamp for whatever is cheap this minute
    for x, w, h in ((-1750, 200, 130), (1500, 230, 150)):
        out += box(x - w, x + w, 0, h, BACK + 60, BACK + 260, (196, 200, 206), 'ub')
        out += flat([(x - w + 30, 25, BACK + 262), (x + w - 30, 25, BACK + 262), (x + w - 30, h - 25, BACK + 262), (x - w + 30, h - 25, BACK + 262)], (90, 96, 104))
    z = BACK + 170
    out += box(-22, 22, 0, 560, z - 22, z + 22, (214, 218, 224), 'tub')
    out += flat([(-250, 250, z + 26), (250, 250, z + 26), (250, 490, z + 26), (-250, 490, z + 26)], WHITE, p['blue'], [(0, 31), (63, 31), (63, 0), (0, 0)], 1.3)
    out += box(-75, 75, 560, 590, z - 75, z + 75, (60, 64, 74), 'ub')
    out += box(-58, 58, 590, 700, z - 58, z + 58, (70, 130, 255), 'ub', bright=1.7)
    return out + ground(p)


def ground(p):
    F, y = HALF, -LOT
    out = tiles([(-F, -TALL, LOT_FRONT), (F, -TALL, LOT_FRONT), (F, -TALL, FRONT), (-F, -TALL, FRONT)], WHITE, p['road'], 300)
    out += box(-F, F, y, -TALL, BACK, LOT_FRONT, (170, 168, 166), 'tub')
    for i in range(14):
        x = -F + 200 + i * 310
        if abs(x) > 640:
            out += flat([(x - 9, -TALL + 5, LOT_FRONT - 40), (x + 9, -TALL + 5, LOT_FRONT - 40), (x + 9, -TALL + 5, 640), (x - 9, -TALL + 5, 640)], (250, 224, 96), bright=1.2)
    out += flat([(-F, -TALL + 5, 610), (F, -TALL + 5, 610), (F, -TALL + 5, 580), (-F, -TALL + 5, 580)], RED, bright=1.1)
    for x, c in ((-1790, (44, 78, 130)), (-1170, (236, 232, 220)), (900, (120, 30, 40)), (1520, (88, 116, 96))):
        out += [(q + (0, LOT - TALL, 0), *rest) for q, *rest in car(x, 790, c)]
    # carts nobody took back, by the doors
    for i in range(3):
        out += [(q * .34 + (-150 + i * 110, -TALL + 215, 800), *rest) for q, *rest in cart(p, 0, 0, 470)]
    top = [(-F, y, LOT_FRONT), (F, y, LOT_FRONT), (F, y, BACK), (-F, y, BACK)]
    mid = [(-1950, -1330, 700), (1980, -1300, 720), (1950, -1320, -600), (-1950, -1300, -600)]
    low = [(-1450, -1560, 380), (1450, -1530, 400), (1450, -1540, -380), (-1450, -1540, -380)]
    tip = [(-300, -2060, 120), (640, -1960, 120), (640, -1950, -120), (-300, -2060, -120)]
    for a, b in ((top, mid), (mid, low), (low, tip)):
        for i, j in ((0, 1), (1, 2), (3, 0)):
            out += tiles([b[i], b[j], a[j], a[i]], WHITE, p['rock'], 520, 1.1)
    return out


def cart(p, x, y, half, way=1):
    """A shopping cart, full to the rim: the rim is the platform. `way` is the end its handle is at."""
    steel, out = (206, 212, 222), []
    at = lambda u, v, z: (x + u * way * half / 470, y + v, z)
    def face(pts, colour, key=None, uv=None, bright=1.0):
        pts = pts if way > 0 else [pts[1], pts[0], pts[3], pts[2]]
        uv = uv and (uv if way > 0 else [uv[1], uv[0], uv[3], uv[2]])
        return flat(pts, colour, key, uv, bright)
    full = [(0, 32), (96, 32), (96, 0), (0, 0)]
    # the basket: narrower at the bottom and in front
    f, b = 215, 215
    lo = [at(-370, -330, 165), at(390, -300, 175), at(390, -300, -175), at(-370, -330, -165)]
    hi = [at(-470, -26, f), at(470, -26, b), at(470, -26, -b), at(-470, -26, -f)]
    out += face([lo[0], lo[1], hi[1], hi[0]], WHITE, p['goods'], full, 1.25)
    for i, j in ((1, 2), (3, 0)):
        out += face([lo[i], lo[j], hi[j], hi[i]], WHITE, p['goods'], [(0, 32), (40, 32), (40, 0), (0, 0)], 1.1)
    out += face([lo[3], lo[2], lo[1], lo[0]], (150, 156, 168))
    top = [(q[0], y, q[2]) for q in hi]
    out += face([(q[0], q[1] - 0, q[2]) for q in top], WHITE, p['above'], full, 1.1)
    for i, j in ((0, 1), (1, 2), (3, 0)):       # the rim, red
        out += face([hi[i], hi[j], top[j], top[i]], RED, bright=1.25)
    def bar(a, c, w, colour, bright=1.0):       # a rod across the picture, seen from in front and from above
        a, c = np.array(a, float), np.array(c, float)
        n = np.array([-(c - a)[1], (c - a)[0], 0.0]) / (np.hypot(*(c - a)[:2]) or 1) * w / 2
        z = np.array([0, 0, w / 2])
        ends = (a, c) if way > 0 else (c, a)
        n = n if way > 0 else -n
        a, c = ends
        r = flat([a - n + z, c - n + z, c + n + z, a + n + z], colour, bright=bright)
        return r + flat([a + n + z, c + n + z, c + n - z, a + n - z], colour, bright=bright)
    for z in (-185, 185):
        out += bar(at(430, -26, z), at(350, -520, z), 30, steel)
        out += bar(at(350, -505, z), at(-390, -470, z), 30, steel)
        out += bar(at(-330, -330, z), at(-380, -500, z), 26, steel)
        out += bar(at(450, -20, z), at(560, 60, z), 30, steel)
        for wx in (-370, 340):                  # wheels
            c = at(wx, -545, z)
            ring = [(c[0] + 50 * np.cos(a), c[1] + 50 * np.sin(a), z + 16) for a in np.arange(8) * np.pi / 4]
            for i in range(1, 7):
                out.append((np.array([ring[0], ring[i], ring[i + 1]]), None, [(52, 52, 58)] * 3, None))
            hub = [(c[0] + 20 * np.cos(a), c[1] + 20 * np.sin(a), z + 19) for a in np.arange(4) * np.pi / 2]
            out += flat(hub, (200, 204, 212))
    # the handle, and the child's seat before it
    a, c = at(560, 60, 0), at(560, 60, 0)
    out += box(a[0] - 26, a[0] + 26, y + 40, y + 88, -215, 215, RED, 'b', bright=1.25)
    out += face([at(250, -300, 222), at(400, -300, 222), at(410, -90, 222), at(240, -90, 222)], RED, bright=1.1)
    return out


def collision(m):
    """As the IKEA stage's: lines are numbered part by part, in each part floor, ceiling, right wall, left wall."""
    old = ikea.SIDE_X, ikea.SIDE_Y, ikea.SIDE_HALF, ikea.TOP_Y, ikea.TOP_HALF
    ikea.SIDE_X, ikea.SIDE_Y, ikea.SIDE_HALF, ikea.TOP_Y, ikea.TOP_HALF = SIDE_X, SIDE_Y, SIDE_HALF, TOP_Y, TOP_HALF
    try:
        return ikea.collision(m)
    finally:
        ikea.SIDE_X, ikea.SIDE_Y, ikea.SIDE_HALF, ikea.TOP_Y, ikea.TOP_HALF = old


def shapes(p):
    return {'floor': store(p), 'left': cart(p, -SIDE_X, SIDE_Y, SIDE_HALF, -1), 'right': cart(p, SIDE_X, SIDE_Y, SIDE_HALF), 'top': cart(p, 0, TOP_Y, TOP_HALF)}


def backdrop():
    photo = Image.open(PHOTO).convert('RGB')
    w, h = photo.size
    wide = int(h * 300 / 220)
    photo = photo.crop((w - wide, 0, w, h)).resize((300, 220), Image.Resampling.LANCZOS)
    return Image.blend(photo, Image.new('RGB', photo.size, (214, 220, 232)), 0.22)


def build(pak):
    """Returns the model file, {name: place} and the backdrop file."""
    m = Model()
    made = shapes(pictures(m))
    lists = {k: m.draw(v) for k, v in made.items()}
    tree = m.align()
    for i, name in enumerate(PARTS):
        m.data += struct.pack('>II9f', 1 if i else 0, 0, *([0.0] * 6), 1.0, 1.0, 1.0)
        if name in lists:
            m.point(tree + i * 44 + 4, lists[name])
    m.data += struct.pack('>I', 18) + bytes(40)
    geometry = collision(m)
    m.align()
    if len(m.data) > 0x3FFFC:
        raise SystemExit(f'KMART: {len(m.data)} byte model file')
    slots = sorted(m.slots)
    write_chain(m.data, slots)
    print(f'KMART: model {len(m.data)} bytes, triangles', {k: len(v) for k, v in made.items()})
    return (bytes(m.data), slots[0][0], 0xFFFF, []), {'tree': tree, 'geometry': geometry}, wallpaper(pak, backdrop())
