"""Channel Surfing, the Gex stage: model, collision and backdrops, from the user's own Gex 3 disc.

The floor is a row of the game's television sets. Every part that moves or changes with the channel is a part of its own in
model layer 1, whose parts the game pairs with groups of floor lines. gr/grremix/grremixchannels.c runs it."""
import random
import struct
import sys

import numpy as np
from PIL import Image
from work_paths import WORKSPACE

sys.dont_write_bytecode = True
sys.path[:0] = [str(WORKSPACE / 'gex/tools')]
import gex3                     # noqa: E402
import channels                 # noqa: E402
from draw import object_tris, page, render as disc_render     # noqa: E402

from install_pichu import payload, reloc_slots, sprite_tool, write_chain     # noqa: E402

CHANNELS = 'horror', 'pirate', 'egypt', 'western'
FLOOR, SETS = 2350, 5                       # half the floor, and the televisions it is made of
SIDE_X, SIDE_Y, SIDE_HALF = 1400, 860, 520
TOP_Y, TOP_HALF = 1640, 500
SLAB_HALF, SLAB_HEIGHT = 300, 660
PARTS = 'root', 'floor', 'left', 'right', 'top', 'slab', 'cart', 'rails', 'screens', 'wall', 'wallscreens'
STATICS = 3
STATE = ((0xE7000000, 0), (0xD9FDFFFF, 0x00000400), (0xE3001001, 0x8000), (0xFC121824, 0xFF33FFFF), (0xD7000002, 0xFFFFFFFF))
WALLPAPER, WALLPAPER_AT = 0x61, 0x26C88     # Duel Zone's: 44 strips of 300x6 that share a row


def rgba16(c):
    r, g, b = (int(min(255, max(0, v))) for v in c)
    return (r >> 3) << 11 | (g >> 3) << 6 | (b >> 3) << 1 | 1


# ---- shapes: lists of (three points, three texels or None, three colours, picture key), y up, in the game's units ----

def shape(level, vram, name, box, axes='xzy', turn=0, bright=1.0, relief=False):
    """A model off the disc, fitted into box (x0, x1, y0, y1, z0, z1). `axes`: which of its own (z up) become the game's x, y, z."""
    tris = object_tris(level, name)
    pick = ['xyz'.index(a) for a in axes]
    pts = np.array([[[p[k] for k in pick] for p in t[0]] for t in tris], float)
    if axes == 'xzy':
        pts[..., 2] *= -1
    if turn:
        pts[..., (0, 2)] = pts[..., (2, 0)]
    lo, hi = pts.min((0, 1)), pts.max((0, 1))
    b = np.array(box, float).reshape(3, 2)
    pts = (pts - lo) / np.where(hi > lo, hi - lo, 1) * (b[:, 1] - b[:, 0]) + b[:, 0]
    mid, votes = pts.mean((0, 1)), 0
    for p in pts:       # one way round for the whole model
        n = np.cross(p[1] - p[0], p[2] - p[0])
        votes += n[2] if relief else n @ (p.mean(0) - mid)      # a relief has no back
    out = []
    for p, t in zip(pts, tris):
        o = (0, 1, 2) if votes > 0 else (0, 2, 1)
        q = p[list(o)]
        n = np.cross(q[1] - q[0], q[2] - q[0])
        n = n / (np.linalg.norm(n) or 1)
        light = bright * (0.62 + 0.38 * max(0.0, n @ np.array([-0.3, 0.75, 0.59])))
        col = [min(255, 2 * v * light) if t[1] else min(255, v * light * 1.3) for v in t[2][0]]
        out.append((q, [t[1][i] for i in o] if t[1] else None, [col] * 3, (level, vram, *t[3]) if t[1] else None))
    return out


def quad(points, texels, key, colour=(255, 255, 255)):
    p, c = np.array(points, float), [colour] * 3
    return [(p[[0, 1, 2]], [texels[i] for i in (0, 1, 2)], c, key), (p[[0, 2, 3]], [texels[i] for i in (0, 2, 3)], c, key)]


class Model:
    """The file: display lists, corners and pictures, with the pointers between them."""

    def __init__(self):
        self.data, self.slots, self.pictures = bytearray(8), [], {}

    def align(self, n=8):
        self.data += bytes(-len(self.data) % n)
        return len(self.data)

    def point(self, at, target):
        self.slots.append((at // 4, target // 4))

    def picture(self, img, wrap=False):
        """A CI8 picture and the list that loads it. Returns the list's place."""
        w, h = img.size
        solid = img.convert('RGB').quantize(255, dither=Image.Dither.NONE)
        pal = solid.getpalette()
        pal = [rgba16(pal[i * 3:i * 3 + 3]) for i in range(len(pal) // 3)][:256]
        tex = self.align()
        self.data += bytes(solid.getdata())
        lut = self.align()
        self.data += struct.pack('>256H', *pal, *([1] * (256 - len(pal))))
        bits = lambda n: n.bit_length() - 1
        tile = (0 if wrap else 2) << 18 | bits(h) << 14 | (0 if wrap else 2) << 8 | bits(w) << 4
        words = [(0xE7000000, 0), (0xFD100000, lut), (0xE8000000, 0), (0xF5000100, 0x07000000), (0xE6000000, 0), (0xF0000000, 0x073FC000), (0xE7000000, 0),
                 (0xFD500000, tex), (0xF5500000, 0x07000000 | tile), (0xE6000000, 0), (0xF3000000, 7 << 24 | w * h // 2 - 1 << 12 | 2048 * 8 // w), (0xE7000000, 0),
                 (0xF5480000 | w // 8 << 9, tile), (0xF2000000, (w - 1) << 14 | (h - 1) << 2), (0xDF000000, 0)]
        at = self.align()
        for i, (a, b) in enumerate(words):
            self.data += struct.pack('>II', a, b)
            if a >> 24 == 0xFD:
                self.point(at + i * 8 + 4, b)
        return at

    def disc_picture(self, key, boxes):
        """The part of a disc texture page that the shapes use. Returns (list, x, y, scale x, scale y)."""
        if key not in self.pictures:
            level, vram, cl, tp = key
            a, b, c, d = boxes[key]
            img = Image.fromarray(page(gex3.vram(vram), cl, tp)).convert('RGB').crop((a, b, c + 1, d + 1))
            size = tuple(min(64, max(8, 1 << (n - 1).bit_length())) for n in img.size)
            self.pictures[key] = (self.picture(img.resize(size, Image.Resampling.BOX if size[0] <= img.width else Image.Resampling.NEAREST)),
                                  a, b, size[0] / img.width, size[1] / img.height)
        return self.pictures[key]

    def draw(self, tris):
        """A display list for the triangles, picture by picture."""
        words, groups = list(STATE), {}
        for t in tris:
            groups.setdefault(t[3], []).append(t)
        links = []
        for key, group in sorted(groups.items(), key=lambda g: str(g[0])):
            if isinstance(key, int):            # a list of ours
                load, x, y, sx, sy = key, 0, 0, 1, 1
            elif key is None:
                load, x, y, sx, sy = self.plain(), 4, 4, 0, 0
            else:
                load, x, y, sx, sy = self.disc_picture(key, self.boxes)
            links.append((len(words), load))
            words.append((0xDE000000, 0))
            batch, rows = {}, []

            def flush():
                if not rows:
                    return
                at = self.align()
                for k in batch:
                    self.data += struct.pack('>3hHhh4B', *k[:3], 0, *k[3:])
                links.append((len(words), at))
                words.append((0x01000000 | len(batch) << 12 | len(batch) << 1, 0))
                for i in range(0, len(rows), 2):
                    a, *b = (r[0] * 2 << 16 | r[1] * 2 << 8 | r[2] * 2 for r in rows[i:i + 2])
                    words.append((0x06000000 | a, b[0]) if b else (0x05000000 | a, 0))
                batch.clear()
                rows.clear()

            for p, uv, col, _ in group:
                ks = []
                for i in range(3):
                    u, v = ((uv[i][0] - x + 0.5) * sx, (uv[i][1] - y + 0.5) * sy) if uv and not isinstance(key, int) else uv[i] if uv else (4, 4)
                    ks.append((*(int(round(q)) for q in p[i]), int(max(-32768, min(32767, round(u * 32)))), int(max(-32768, min(32767, round(v * 32)))), *(int(q) for q in col[i]), 255))
                if len(batch) + len({k for k in ks if k not in batch}) > 32:
                    flush()
                rows.append([batch.setdefault(k, len(batch)) for k in ks])
            flush()
        words += [(0xE7000000, 0), (0xDF000000, 0)]
        at = self.align()
        for a, b in words:
            self.data += struct.pack('>II', a, b)
        for i, target in links:
            self.point(at + i * 8 + 4, target)
        return at

    def plain(self):
        if None not in self.pictures:
            self.pictures[None] = self.picture(Image.new('RGB', (8, 8), 'white'))
        return self.pictures[None]

    def measure(self, shapes):
        self.boxes = {}
        for tris in shapes:
            for _, uv, _, key in tris:
                if isinstance(key, tuple):
                    b = self.boxes.setdefault(key, [255, 255, 0, 0])
                    for u, v in uv:
                        b[0], b[1], b[2], b[3] = min(b[0], u), min(b[1], v), max(b[2], u), max(b[3], v)


def screens_of(tris):
    """The triangles of a television's glass: the only black picture on its front."""
    glass, rest, dark = [], [], {}
    for t in tris:
        key = t[3]
        if key and key not in dark:
            uv = [u for q in tris if q[3] == key for u in q[1]]
            a = page(gex3.vram(key[1]), *key[2:])[min(v for _, v in uv):max(v for _, v in uv) + 1, min(u for u, _ in uv):max(u for u, _ in uv) + 1, :3]
            dark[key] = a.mean() < 12
        n = np.cross(t[0][1] - t[0][0], t[0][2] - t[0][0])
        (glass if key and dark[key] and n[2] > 0 else rest).append(t)
    return glass, rest


def glass(tris, depth):
    """The corners of a set's screen, bottom left first and round: it leans. Just in front of the bezel, whose middle is see-through
    on the disc."""
    p = np.array([v for t in tris for v in t[0]])
    low, high = (p[abs(p[:, 1] - y) < 1] for y in (p[:, 1].min(), p[:, 1].max()))
    out = np.array([low[low[:, 0].argmin()], low[low[:, 0].argmax()], high[high[:, 0].argmax()], high[high[:, 0].argmin()]])
    return out + (0, 0, depth * 0.05)


def show(corners, key, size=64, at=(0, 0), span=None):
    s = span or size
    u, v = at
    return quad(corners, [(u, v + s), (u + s, v + s), (u + s, v), (u, v)], key)


# What is on: (level, video memory, model, seen from, colour gain) for the five sets of each channel.
ON_AIR = {
    'horror': (('S', (300, 0, 0)), (43, 48, 'clglobe'), (43, 48, 'cdoora'), (43, 48, 'carmore'), (43, 48, 'chairp')),
    'pirate': (('S', (0, 0, 0)), (136, 139, 'pirpic'), (136, 139, 'skullg'), (136, 139, 'shippic'), (136, 139, 'schest')),
    'egypt': (('S', (0, 0, 0)), (129, 134, 'egpanel'), (129, 134, 'egarck'), (129, 134, 'egcolm'), (129, 134, 'egstep')),
    'western': (('S', (0, 0, 0)), (107, 116, 'cactusa'), (107, 116, 'billbrd'), (107, 116, 'shackb'), (107, 116, 'minecar')),
}


def on_air(channel, n):
    """One screen's picture, 64x64."""
    what = ON_AIR[channel][n]
    if what[0] == 'S':
        return Image.open(f'{channels.OUT}{channel}.png').convert('RGB').crop((40, 0, 260, 220)).resize((64, 64), Image.Resampling.LANCZOS)
    level, vram, name = what
    tris = object_tris(level, name)
    pts = np.array([t[0] for t in tris], float)
    lo, hi = pts.min((0, 1)), pts.max((0, 1))
    mid, half = (lo + hi) / 2, (hi - lo).max() / 2
    back = channels.sky(channel)
    img = np.asarray(disc_render(tris, gex3.vram(vram), (256, 256), mid + np.array((-half * 1.0, -half * 3, half * 0.9)), mid, ortho=half * 1.12, bg=(255, 0, 255))).astype(float)
    hole = (img == (255, 0, 255)).all(2)
    sky = np.asarray(Image.fromarray(np.clip(back, 0, 255).astype('u1')).resize((256, 256)))
    out = np.clip(img * 1.35, 0, 255)
    out[hole] = sky[hole]
    return Image.fromarray(out.astype('u1')).resize((64, 64), Image.Resampling.LANCZOS)


def noise(seed, w=64, h=64, grain=1):
    rnd = np.random.default_rng(seed)
    a = rnd.integers(0, 256, (h // grain, w // grain))
    a = np.where(a > 128, 160 + a // 3, a // 2)
    a = np.repeat(np.repeat(a, grain, 0), grain, 1)
    return Image.fromarray(np.dstack([a * 0.92, a * 0.94, a]).astype('u1'))


def floor_sets():
    wide, tall = 2 * FLOOR / SETS, 840
    front, back, glasses = [], [], []
    for n in range(SETS):
        x = -FLOOR + n * wide
        tris = shape(43, 48, 'endtvcl', (x, x + wide, -tall, 0, -430, 330))
        dark, rest = screens_of(tris)
        glasses.append(glass(dark, 760))
        for t in rest:
            nx = np.cross(t[0][1] - t[0][0], t[0][2] - t[0][0])
            nx = nx / (np.linalg.norm(nx) or 1)
            if nx[2] < -0.9 or nx[0] < -0.9 and n > 0 or nx[0] > 0.9 and n < SETS - 1:      # nobody sees these
                continue
            front.append(t)
    return front, glasses


WALL = ((-3350, 700, 1.15, -1900), (-1900, 2250, 1.05, -2300), (1900, 2250, 1.05, -2300), (3350, 700, 1.15, -1900))


def wall_sets():
    tris, glasses = [], []
    for x, y, k, z in WALL:
        w, h, d = 1289 * k, 1110 * k, 549 * k
        dark, rest = screens_of(shape(43, 48, 'endtvcl', (x - w / 2, x + w / 2, y, y + h, z - d, z), bright=0.8))
        glasses.append(glass(dark, d))
        tris += [t for t in rest if np.cross(t[0][1] - t[0][0], t[0][2] - t[0][0])[2] > -1]
    return tris, glasses


def platform(channel, x0, x1, y):
    if channel == 'horror':
        return shape(43, 48, 'cdoora', (x0, x1, y - 80, y, -260, 220), axes='zyx', bright=1.25)
    if channel == 'pirate':
        return shape(136, 139, 'jplank', (x0, x1, y - 70, y, -260, 220))
    if channel == 'egypt':
        half = (x0 + x1) / 2
        return shape(129, 134, 'egstep', (x0, half, y - 110, y, -260, 220)) + shape(129, 134, 'egstep', (half, x1, y - 110, y, -260, 220))
    return shape(106, 115, 'gtbench', (x0, x1, y - 230, y, -220, 190), bright=1.4)


def slab():
    x, h = SLAB_HALF, SLAB_HEIGHT
    block = shape(129, 134, 'egdorc', (-x, x, -h, 0, -230, 200), axes='xyz')
    panel = shape(129, 134, 'egpanel', (-x * 0.62, x * 0.62, -h + 30, -30, 210, 210), relief=True)
    # the disc has nothing on its top
    block = [t if t[0][:, 1].min() < -1 else (t[0], [(4, 4)] * 3, [(176, 132, 84)] * 3, None) for t in block]
    return block + panel


def rails():
    bed = []
    wood, iron = (120, 74, 44), (190, 190, 200)
    def flat(x0, x1, z0, z1, y, c):
        return quad([(x0, y, z1), (x1, y, z1), (x1, y, z0), (x0, y, z0)], None or [(4, 4)] * 4, None, c)
    for x in range(-FLOOR + 90, FLOOR - 60, 235):
        bed += flat(x, x + 80, -150, 150, 3, wood)
    for z in (-105, 85):
        bed += flat(-FLOOR, FLOOR, z, z + 22, 6, iron)
    return bed


def collision(m):
    """The game numbers the lines part by part, and in each part floor, ceiling, right wall, left wall. Returns the header's place."""
    F, D = FLOOR, -840
    pts, ids, links, info = [], [], [], []
    def line(*corners):
        links.append((len(ids), len(corners)))
        for c in corners:
            if c not in pts:
                pts.append(c)
            ids.append(pts.index(c))
        return len(links) - 1
    ledge, through = 0x8000, 0x4000
    a, b, c, d = (-F, 0, ledge), (F, 0, ledge), (F, D, 0), (-F, D, 0)
    s, h = SLAB_HALF, SLAB_HEIGHT
    e, f, g, i = (-s, 0, 0), (s, 0, 0), (s, -h, 0), (-s, -h, 0)
    whole = line(a, b), line(c, d), line(c, b), line(a, d)
    info.append((1, whole[0], 1, whole[1], 1, whole[2], 1, whole[3], 1))
    for n, (x, y, half) in enumerate(((-SIDE_X, SIDE_Y, SIDE_HALF), (SIDE_X, SIDE_Y, SIDE_HALF), (0, TOP_Y, TOP_HALF))):
        k = line((x - half, y, through), (x + half, y, through))
        info.append((2 + n, k, 1, k + 1, 0, k + 1, 0, k + 1, 0))
    block = line(e, f), line(g, f), line(e, i)
    info.append((5, block[0], 1, block[1], 0, block[1], 1, block[2], 1))
    places = [(0, -1400, 895), (1, -1300, 35), (2, 1400, 895), (3, 1300, 35), (32, 0, 2550), (4, 0, 3000), (4, -1400, 3000), (4, 1400, 3000), (4, -1400, 1000),
              (4, 1400, 1000), (4, -700, 700), (4, 700, 700), (33, -700, 35), (34, -1500, 35), (35, -2000, 35), (37, 1300, 35), (38, 0, 1680), (39, -1400, 895), (21, 700, 35),
              (24, -1400, 895), (25, 1400, 895), (26, 2100, 35), (27, -500, 35), (28, 700, 35), (29, 0, 1680), (30, -900, 35), (31, -2000, 35),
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


def wallpaper(pak, img):
    data, intern, extern, deps = payload(pak, WALLPAPER)
    data, sp = bytearray(data), sprite_tool()
    slots = sp.walk_reloc_chain(data, intern)
    s = sp.Sprite(data, WALLPAPER_AT, slots)
    px = np.asarray(img.convert('RGB')).astype(int)
    for k in range(struct.unpack_from('>h', data, WALLPAPER_AT + 0x28)[0]):
        b = sp.Bitmap(data, s.bitmap_off + k * 16, slots)
        raw = strip(px, k * 5, b.width_img, b.actualHeight)
        data[b.buf_off:b.buf_off + len(raw)] = sp.apply_swizzle(raw, b.width_img, b.actualHeight, 16, 'port_current') if s.attr & 0x200 else raw
    return bytes(data), intern, extern, deps


def strip(px, y0, w, h):
    raw = bytearray()
    for y in range(h):
        for x in range(w):
            k = ((x & 1) * 2 + ((y0 + y) & 1) * 3) % 4 * 2 - 3      # a small ordered dither
            raw += struct.pack('>H', rgba16(px[min(y0 + y, len(px) - 1), min(x, px.shape[1] - 1)] + k * 0.9))
    return bytes(raw)


def static_wallpapers(m, pak):
    """Two backdrops of static, 44 strips each, that share six strips of noise."""
    data, intern, _, _ = payload(pak, WALLPAPER)
    sp = sprite_tool()
    slots = sp.walk_reloc_chain(data, intern)
    s = sp.Sprite(data, WALLPAPER_AT, slots)
    bitmap = data[s.bitmap_off:s.bitmap_off + 16]
    b = sp.Bitmap(data, s.bitmap_off, slots)
    rnd, strips, out = random.Random(5), [], []
    for k in range(6):
        px = np.asarray(noise(50 + k, 300, 6, 2)).astype(int) // 2 + 24     # softer than on the sets: it fills the screen
        at = m.align()
        raw = strip(px, 0, b.width_img, b.actualHeight)
        m.data += sp.apply_swizzle(raw, b.width_img, b.actualHeight, 16, 'port_current') if s.attr & 0x200 else raw
        strips.append(at)
    count = struct.unpack_from('>h', data, WALLPAPER_AT + 0x28)[0]
    for _ in range(2):
        first = m.align()
        for k in range(count):
            m.point(len(m.data) + 8, rnd.choice(strips))
            m.data += bitmap[:8] + bytes(4) + bitmap[12:]
        head = m.align()
        m.data += data[WALLPAPER_AT:WALLPAPER_AT + 68]
        m.point(head + 0x34, first)
        out.append(head)
    return out


def build(pak):
    """Returns the model file, {name: place} for the header and the table, and the four backdrop files."""
    m = Model()
    front, glasses = floor_sets()
    wall, wall_glasses = wall_sets()
    spots = (-SIDE_X, SIDE_Y, SIDE_HALF), (SIDE_X, SIDE_Y, SIDE_HALF), (0, TOP_Y, TOP_HALF)
    skins = [[platform(c, x - h, x + h, y) for c in CHANNELS] for x, y, h in spots]
    cart = shape(107, 116, 'minecar', (-300, 300, 0, 400, -170, 170), axes='yzx', bright=1.3)
    block = slab()
    m.measure([front, wall, cart, block, *(s for row in skins for s in row)])
    pictures = [[m.picture(on_air(c, n)) for n in range(SETS)] for c in CHANNELS]
    snow = m.picture(noise(1), True)
    rnd = random.Random(3)
    def lists(boxes, order):
        out = [m.draw([t for k, b in enumerate(boxes) for t in show(b, pictures[c][order[k]])]) for c in range(4)]
        return out + [m.draw([t for b in boxes for t in show(b, snow, at=(rnd.randrange(64), rnd.randrange(64)), span=48)]) for _ in range(STATICS)]
    table = [m.draw(s) for row in skins for s in row]
    table += [m.draw(block), m.draw(cart), m.draw(rails())]
    table += lists(glasses, range(SETS)) + lists(wall_glasses, (0, 2, 4, 1))
    first = {'floor': m.draw(front), 'left': table[0], 'right': table[4], 'top': table[8], 'screens': table[15], 'wall': m.draw(wall), 'wallscreens': table[22]}
    table += static_wallpapers(m, pak)
    at = m.align()
    m.data += bytes(4 * len(table))
    for i, t in enumerate(table):
        m.point(at + i * 4, t)
    tree = m.align()
    for i, name in enumerate(PARTS):
        m.data += struct.pack('>II9f', 1 if i else 0, 0, *([0.0] * 6), 1.0, 1.0, 1.0)
        if name in first:
            m.point(tree + i * 44 + 4, first[name])
    m.data += struct.pack('>I', 18) + bytes(40)
    geometry = collision(m)
    m.align()
    if len(m.data) > 0x3FFFC:
        raise SystemExit(f'Channel Surfing: {len(m.data)} byte model file')
    slots = sorted(m.slots)
    write_chain(m.data, slots)
    count = {'floor': len(front), 'wall': len(wall), 'skins': [[len(s) for s in r] for r in skins], 'cart': len(cart), 'slab': len(block)}
    print(f'Channel Surfing: model {len(m.data)} bytes, {len(m.pictures) + 21} pictures, triangles {count}')
    papers = [wallpaper(pak, Image.open(f'{channels.OUT}{c}.png')) for c in CHANNELS]
    return (bytes(m.data), slots[0][0], 0xFFFF, []), {'tree': tree, 'geometry': geometry, 'table': at}, papers
