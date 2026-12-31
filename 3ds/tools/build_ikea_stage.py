"""The IKEA stage: a furniture store on a piece of its car park, afloat. Model, collision and backdrop, all made here but for the
photo behind it (workspace/ikea/SOURCES.md). It borrows the file writer of the Channel Surfing stage."""
import struct

import numpy as np
from PIL import Image, ImageDraw

from build_channel_stage import Model, WALLPAPER, quad, strip, wallpaper     # noqa: F401
from install_pichu import write_chain
from work_paths import WORKSPACE

PHOTO = WORKSPACE / 'ikea/backdrop.jpg'
HALF, TALL = 2300, 1000                     # the store
BACK, FRONT = -760, 330
LOT, LOT_FRONT = TALL + 70, 960             # the car park under it
ROCK_HALF, ROCK = 1450, 1620
SIDE_X, SIDE_Y, SIDE_HALF = 1330, 830, 500
TOP_Y, TOP_HALF = 1600, 480
PARTS = 'root', 'floor', 'left', 'right', 'top'
BLUE, YELLOW = (0, 88, 163), (255, 219, 0)
SUN = np.array([-0.35, 0.72, 0.6])


def lit(points, colour, bright=1.0):
    p = np.array(points, float)
    n = np.cross(p[1] - p[0], p[2] - p[0])
    n /= np.linalg.norm(n) or 1
    k = bright * (0.55 + 0.45 * max(0.0, n @ SUN))
    return tuple(min(255, c * k) for c in colour)


def flat(points, colour, key=None, uv=None, bright=1.0):
    """A face, its corners against the clock from bottom left."""
    return quad(points, uv or [(4, 4)] * 4, key, lit(points, colour, bright))


def tiles(points, colour, key, size, bright=1.0):
    """A face covered with a repeated picture, 32 texels to every `size` units. Cut up, or the texels run out of range."""
    p = np.array(points, float)
    w, h = np.linalg.norm(p[1] - p[0]), np.linalg.norm(p[3] - p[0])
    n = max(1, int(np.ceil(w * 32 / size / 512)))
    out, c = [], lit(points, colour, bright)
    for i in range(n):
        a, b = i / n, (i + 1) / n
        at = lambda s, t: (p[0] * (1 - s) + p[1] * s) * (1 - t) + (p[3] * (1 - s) + p[2] * s) * t
        u, v = w / n * 32 / size, h * 32 / size
        out += quad([at(a, 0), at(b, 0), at(b, 1), at(a, 1)], [(0, v), (u, v), (u, 0), (0, 0)], key, c)
    return out


def box(x0, x1, y0, y1, z0, z1, colour, skip='', key=None, size=0, bright=1.0):
    """Faces: f front, t top, u under, l left, r right, b back."""
    faces = {'f': [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], 't': [(x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)],
             'u': [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], 'l': [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)],
             'r': [(x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)], 'b': [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)]}
    out = []
    for k, p in faces.items():
        if k not in skip:
            out += tiles(p, colour, key, size, bright) if key is not None and size else flat(p, colour, key, bright=bright)
    return out


# ---- letters, as quads on a grid 10 high ----

LETTERS = {
    'I': (5.2, [((0, 0), (5.2, 0), (5.2, 2.1), (0, 2.1)), ((1.1, 2.1), (4.1, 2.1), (4.1, 7.9), (1.1, 7.9)), ((0, 7.9), (5.2, 7.9), (5.2, 10), (0, 10))]),
    'K': (9.6, [((0, 0), (4.9, 0), (4.9, 2.1), (0, 2.1)), ((1, 2.1), (4, 2.1), (4, 7.9), (1, 7.9)), ((0, 7.9), (4.9, 7.9), (4.9, 10), (0, 10)),
                ((4, 3.7), (6.3, 5.4), (9.4, 10), (5.9, 10)), ((6.1, 0), (9.8, 0), (6.5, 6), (4.5, 4.4))]),
    'E': (7.6, [((0, 0), (7.6, 0), (7.6, 2.3), (0, 2.3)), ((1, 2.3), (4, 2.3), (4, 7.7), (1, 7.7)), ((4, 4), (6.3, 4), (6.3, 6), (4, 6)), ((0, 7.7), (7.4, 7.7), (7.4, 10), (0, 10))]),
    'A': (9.8, [((0, 0), (3.4, 0), (5.7, 10), (3.3, 10)), ((6.2, 0), (9.8, 0), (6.6, 10), (4.4, 10)), ((3, 2.1), (6.9, 2.1), (6.3, 4), (3.4, 4))]),
}


def word(text, x, y, height, z, depth, colour, turn=False):
    """Raised letters on a wall that faces the viewer, or with `turn` on the store's left side."""
    k, out, at = height / 10, [], 0.0
    place = (lambda u, v, d: (-HALF - d, y + v * k, x + u * k)) if turn else (lambda u, v, d: (x + u * k, y + v * k, z + d))
    for c in text:
        wide, parts = LETTERS[c]
        for p in parts:
            p = [(u + at, v) for u, v in p]
            out += flat([place(u, v, depth) for u, v in p], colour, bright=1.25)
            for i in range(4):
                a, b = p[i], p[(i + 1) % 4]
                if abs(a[1] - b[1]) < 0.1 and a[0] > b[0] or b[1] > a[1] and a[0] >= b[0] - 0.8:      # tops and right sides: the ones that show
                    out += flat([place(*a, depth), place(*a, 0), place(*b, 0), place(*b, depth)], colour, bright=0.8)
        at += wide + 1.3
    return out


def width(text, height):
    return (sum(LETTERS[c][0] + 1.3 for c in text) - 1.3) * height / 10


# ---- pictures ----

def grain(size, colour, spread, seed):
    a = np.random.default_rng(seed).normal(0, spread, (size[1], size[0], 1))
    return Image.fromarray(np.clip(np.array(colour) + a, 0, 255).astype('u1'))


def pictures(m):
    ribs = Image.new('RGB', (32, 32))
    ImageDraw.Draw(ribs).rectangle((0, 0, 31, 31), fill=(236, 240, 246))
    for x in range(0, 32, 8):
        d = ImageDraw.Draw(ribs)
        d.rectangle((x, 0, x + 1, 31), fill=(255, 255, 255))
        d.rectangle((x + 5, 0, x + 7, 31), fill=(196, 204, 216))
    glass = Image.new('RGB', (32, 32), (40, 62, 84))
    d = ImageDraw.Draw(glass)
    for i in range(20):
        d.line((0, 31 - i, 31, 12 - i * 0.6), fill=(70 + i * 5, 110 + i * 5, 140 + i * 5))
    d.rectangle((0, 0, 31, 1), fill=(225, 228, 230))
    d.rectangle((0, 0, 1, 31), fill=(225, 228, 230))
    card = grain((64, 32), (205, 164, 112), 5, 2)
    d = ImageDraw.Draw(card)
    d.rectangle((0, 14, 63, 17), fill=(224, 196, 150))              # the tape
    d.rectangle((5, 4, 30, 27), fill=(245, 243, 236))
    d.rectangle((7, 6, 28, 14), fill=BLUE)
    d.ellipse((8, 6, 27, 14), fill=YELLOW)
    for i, c in enumerate(LETTERS_SMALL):
        for y, row in enumerate(c):
            for x, v in enumerate(row):
                if v == '#':
                    card.putpixel((11 + i * 4 + x - (i == 0), 8 + y), BLUE)
    for y in (17, 19, 21, 23):
        d.line((8, y, 26 if y % 4 else 20, y), fill=(120, 120, 124))
    d.line((42, 22, 42, 7), fill=(110, 78, 46)); d.line((39, 10, 42, 6), fill=(110, 78, 46)); d.line((45, 10, 42, 6), fill=(110, 78, 46))
    d.line((52, 22, 52, 7), fill=(110, 78, 46)); d.line((49, 10, 52, 6), fill=(110, 78, 46)); d.line((55, 10, 52, 6), fill=(110, 78, 46))
    birch = grain((64, 32), (226, 194, 146), 3, 3)
    d = ImageDraw.Draw(birch)
    for y in (3, 8, 12, 19, 23, 28):
        d.line((0, y, 63, y + (y % 3 - 1)), fill=(208, 172, 122))
    return {'ribs': m.picture(ribs, True), 'glass': m.picture(glass, True), 'roof': m.picture(grain((32, 32), (206, 208, 212), 9, 1), True),
            'road': m.picture(grain((32, 32), (104, 106, 112), 8, 4), True), 'rock': m.picture(rock(), True), 'card': m.picture(card), 'birch': m.picture(birch, True)}


LETTERS_SMALL = [['###', '.#.', '.#.', '.#.', '###'], ['#.#', '##.', '#..', '##.', '#.#'], ['###', '#..', '##.', '#..', '###'], ['.#.', '#.#', '###', '#.#', '#.#']]


def rock():
    a = np.random.default_rng(7).random((8, 8))
    a = np.asarray(Image.fromarray((np.tile(a, (3, 3)) * 255).astype('u1')).resize((96, 96), Image.Resampling.BICUBIC).crop((32, 32, 64, 64))).astype(float)[..., None] / 255
    return Image.fromarray(np.clip(np.array((112, 88, 66)) * (0.6 + 0.8 * a), 0, 255).astype('u1'))


# ---- the parts ----

def car(x, z, colour):
    y = -LOT + 6
    out = box(x - 170, x + 170, y + 30, y + 95, z - 72, z + 72, colour, 'ub')
    lo = [(x - 105, y + 95, z + 66), (x + 95, y + 95, z + 66), (x + 95, y + 95, z - 66), (x - 105, y + 95, z - 66)]
    hi = [(x - 65, y + 150, z + 56), (x + 50, y + 150, z + 56), (x + 50, y + 150, z - 56), (x - 65, y + 150, z - 56)]
    for i, j in ((0, 1), (1, 2), (3, 0)):
        out += flat([lo[i], lo[j], hi[j], hi[i]], (52, 66, 82))
    out += flat(hi, colour)
    for wx in (-105, 105):
        out += flat([(x + wx - 34, y, z + 74), (x + wx + 34, y, z + 74), (x + wx + 34, y + 58, z + 74), (x + wx - 34, y + 58, z + 74)], (30, 30, 34))
    return out


def store(p):
    F, white = HALF, (255, 255, 255)
    out = tiles([(-F, 0, FRONT), (F, 0, FRONT), (F, 0, BACK), (-F, 0, BACK)], white, p['roof'], 420)
    out += flat([(-F, 0, FRONT + 14), (F, 0, FRONT + 14), (F, 0, FRONT), (-F, 0, FRONT)], YELLOW)
    # a yellow edge along the roof, then the blue walls
    out += box(-F, F, -46, 0, BACK, FRONT + 14, YELLOW, 'tub', bright=1.15)
    out += box(-F, F, -TALL, -46, BACK, FRONT, tuple(min(255, v * 1.28 + 8) for v in BLUE), 'tub', p['ribs'], 210)
    # the entrance: a yellow block with glass, doors and a sign over them
    x0, x1, z = 760, 1900, FRONT + 170
    out += box(x0, x1, -TALL, -120, FRONT, z, YELLOW, 'ub', p['ribs'], 210, bright=1.12)
    out += tiles([(x0 + 90, -620, z + 4), (x1 - 90, -620, z + 4), (x1 - 90, -250, z + 4), (x0 + 90, -250, z + 4)], (255, 255, 255), p['glass'], 190)
    out += tiles([(x0 + 330, -TALL, z + 4), (x1 - 330, -TALL, z + 4), (x1 - 330, -715, z + 4), (x0 + 330, -715, z + 4)], (255, 250, 225), p['glass'], 160, 1.2)
    out += box(x0 + 270, x1 - 270, -715, -680, z, z + 130, BLUE, 'b')
    # windows low on the left, and the name
    out += tiles([(-F + 160, -TALL + 60, FRONT + 4), (260, -TALL + 60, FRONT + 4), (260, -TALL + 230, FRONT + 4), (-F + 160, -TALL + 230, FRONT + 4)], (235, 240, 245), p['glass'], 170)
    tall = 440
    out += word('IKEA', -F / 2 + 90 - width('IKEA', tall) / 2, -640, tall, FRONT, 46, YELLOW)
    tall = 250
    out += word('IKEA', (BACK + FRONT) / 2 - width('IKEA', tall) / 2, -520, tall, 0, 30, YELLOW, True)
    # air conditioning at the back of the roof
    for x, w, h in ((-1700, 210, 130), (-250, 150, 100), (1250, 240, 150)):
        out += box(x - w, x + w, 0, h, BACK + 60, BACK + 260, (196, 200, 206), 'ub')
        out += flat([(x - w + 30, 25, BACK + 262), (x + w - 30, 25, BACK + 262), (x + w - 30, h - 25, BACK + 262), (x - w + 30, h - 25, BACK + 262)], (90, 96, 104))
    return out + ground(p)


def ground(p):
    F, y = HALF, -LOT
    out = tiles([(-F, -TALL, LOT_FRONT), (F, -TALL, LOT_FRONT), (F, -TALL, FRONT), (-F, -TALL, FRONT)], (255, 255, 255), p['road'], 300)
    out += box(-F, F, y, -TALL, BACK, LOT_FRONT, (176, 176, 178), 'tub')
    for i in range(9):
        x = -F + 260 + i * 300
        if x < 700 or x > 2000:
            out += flat([(x - 9, -TALL + 5, LOT_FRONT - 60), (x + 9, -TALL + 5, LOT_FRONT - 60), (x + 9, -TALL + 5, 560), (x - 9, -TALL + 5, 560)], (250, 250, 245), bright=1.2)
    for i in range(7):      # a crossing before the doors
        x = 1000 + i * 100
        out += flat([(x, -TALL + 5, 820), (x + 52, -TALL + 5, 820), (x + 52, -TALL + 5, FRONT + 200), (x, -TALL + 5, FRONT + 200)], (250, 250, 245), bright=1.2)
    for x, z, c in ((-1730, 760, (186, 40, 36)), (-1130, 730, (214, 216, 220)), (-240, 770, (60, 110, 74)), (330, 740, (44, 48, 60))):
        out += [(q + (0, LOT - TALL, 0), *rest) for q, *rest in car(x, z, c)]
    # flags along the edge
    for x, c, dot in ((-2130, BLUE, YELLOW), (-2010, YELLOW, BLUE), (-1890, BLUE, YELLOW)):
        out += box(x - 7, x + 7, -TALL, -575, 900, 914, (225, 228, 232), 'utb')
        out += flat([(x + 7, -820, 908), (x + 92, -835, 908), (x + 92, -590, 908), (x + 7, -585, 908)], c, bright=1.2)
        out += flat([(x + 32, -765, 911), (x + 68, -770, 911), (x + 68, -650, 911), (x + 32, -646, 911)], dot, bright=1.2)
    # and the ground it was torn out of
    top = [(-F, y, LOT_FRONT), (F, y, LOT_FRONT), (F, y, BACK), (-F, y, BACK)]
    mid = [(-1950, -1330, 700), (1980, -1300, 720), (1950, -1320, -600), (-1950, -1300, -600)]
    low = [(-ROCK_HALF, -1560, 380), (ROCK_HALF, -1530, 400), (ROCK_HALF, -1540, -380), (-ROCK_HALF, -1540, -380)]
    tip = [(-560, -1980, 120), (420, -2060, 120), (420, -2050, -120), (-560, -1980, -120)]
    for a, b in ((top, mid), (mid, low), (low, tip)):
        for i, j in ((0, 1), (1, 2), (3, 0)):
            out += tiles([b[i], b[j], a[j], a[i]], (255, 255, 255), p['rock'], 520, 1.1)
    return out


def flat_pack(p, x, y, half):
    """A side platform: a flat pack, label up."""
    x0, x1, h, z0, z1 = x - half, x + half, 120, -230, 230
    face = lambda pts, uv, k=1.0: flat(pts, (255, 255, 255), p['card'], uv, k)
    out = face([(x0, y, z1), (x1, y, z1), (x1, y, z0), (x0, y, z0)], [(0, 31), (63, 31), (63, 0), (0, 0)])
    out += face([(x0, y - h, z1), (x1, y - h, z1), (x1, y, z1), (x0, y, z1)], [(0, 31), (63, 31), (63, 2), (0, 2)], 1.15)
    out += face([(x0, y - h, z0), (x0, y - h, z1), (x0, y, z1), (x0, y, z0)], [(33, 30), (39, 30), (39, 24), (33, 24)])
    out += face([(x1, y - h, z1), (x1, y - h, z0), (x1, y, z0), (x1, y, z1)], [(33, 30), (39, 30), (39, 24), (33, 24)])
    return out + face([(x0, y - h, z0), (x1, y - h, z0), (x1, y - h, z1), (x0, y - h, z1)], [(33, 30), (39, 30), (39, 24), (33, 24)])


def table(p, x, y, half):
    """The top platform: a small square table."""
    out = box(x - half, x + half, y - 90, y, -230, 230, (255, 255, 255), 'b', p['birch'], 260, 1.1)
    for lx in (-half + 45, half - 45):
        for z in (-185, 185):
            out += box(x + lx - 45, x + lx + 45, y - 420, y - 90, z - 45, z + 45, (250, 248, 240), 'tb', p['birch'], 260)
    return out


def collision(m):
    """As the Channel Surfing stage's: lines are numbered part by part, in each part floor, ceiling, right wall, left wall."""
    pts, ids, links, info = [], [], [], []
    def line(*corners):
        links.append((len(ids), len(corners)))
        for c in corners:
            if c not in pts:
                pts.append(c)
            ids.append(pts.index(c))
        return len(links) - 1
    F, D, ledge, through = HALF, -LOT, 0x8000, 0x4000
    a, b, c, d = (-F, 0, ledge), (F, 0, ledge), (F, D, 0), (-F, D, 0)
    e, f = (ROCK_HALF, -1540, 0), (-ROCK_HALF, -1540, 0)
    whole = line(a, b), line(c, e, f, d), line(c, b), line(a, d)
    info.append((1, whole[0], 1, whole[1], 1, whole[2], 1, whole[3], 1))
    for n, (x, y, half) in enumerate(((-SIDE_X, SIDE_Y, SIDE_HALF), (SIDE_X, SIDE_Y, SIDE_HALF), (0, TOP_Y, TOP_HALF))):
        k = line((x - half, y, through), (x + half, y, through))
        info.append((2 + n, k, 1, k + 1, 0, k + 1, 0, k + 1, 0))
    side, top = SIDE_Y + 35, TOP_Y + 40
    places = [(0, -SIDE_X, side), (1, -1300, 35), (2, SIDE_X, side), (3, 1300, 35), (32, 0, 2550), (4, 0, 3000), (4, -1400, 3000), (4, 1400, 3000), (4, -1400, 1000),
              (4, 1400, 1000), (4, -700, 700), (4, 700, 700), (33, -700, 35), (34, -1500, 35), (35, -2000, 35), (37, 1300, 35), (38, 0, top), (39, -SIDE_X, side), (21, 700, 35),
              (24, -SIDE_X, side), (25, SIDE_X, side), (26, 2000, 35), (27, -500, 35), (28, 700, 35), (29, 0, top), (30, -900, 35), (31, -2000, 35),
              *((43, x, 2800) for x in (-2200, -1100, 0, 1100, 2200))]
    def put(fmt, rows):
        at = m.align(4)
        for r in rows:
            m.data += struct.pack(fmt, *r)
        m.align(4)
        return at
    at = [put('>2hH', pts), put('>H', [(v,) for v in ids]), put('>2H', links), put('>9H', info), put('>H2h', places)]
    head = m.align(4)
    m.data += struct.pack('>HHIIIIHHI', len(info), 0, 0, 0, 0, 0, len(places), 0, 0)
    for k, target in zip((4, 8, 12, 16, 24), at):
        m.point(head + k, target)
    return head


def shapes(p):
    return {'floor': store(p), 'left': flat_pack(p, -SIDE_X, SIDE_Y, SIDE_HALF), 'right': flat_pack(p, SIDE_X, SIDE_Y, SIDE_HALF), 'top': table(p, 0, TOP_Y, TOP_HALF)}


def backdrop():
    """The photo, a little hazy so that blue fighters stand out before it."""
    photo = Image.open(PHOTO).convert('RGB').resize((300, 220), Image.Resampling.LANCZOS)
    return Image.blend(photo, Image.new('RGB', photo.size, (205, 218, 235)), 0.2)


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
        raise SystemExit(f'IKEA: {len(m.data)} byte model file')
    slots = sorted(m.slots)
    write_chain(m.data, slots)
    print(f'IKEA: model {len(m.data)} bytes, triangles', {k: len(v) for k, v in made.items()})
    return (bytes(m.data), slots[0][0], 0xFFFF, []), {'tree': tree, 'geometry': geometry}, wallpaper(pak, backdrop())
