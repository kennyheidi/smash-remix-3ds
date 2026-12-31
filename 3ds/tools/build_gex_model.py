"""Convert Gex's model, outfits and animations from the user's Gex 3 disc onto Captain Falcon's skeleton.

The disc is unpacked in the workspace, gex. Falcon's 25 joints keep their places and meaning, so that his animations
work; joints 25 to 31 are new: seven tail bones, on the hips. The one after them is where he holds whoever he has grabbed. Triangles between two
bones are drawn as on the disc: the first joint leaves its corners in the vertex buffer for the second.
Everything built stays in the local cooked assets.
"""
import glob
import struct
import sys

import numpy as np
from PIL import Image
from work_paths import WORKSPACE

sys.path[:0] = [str(WORKSPACE / 'gex/tools'), str(WORKSPACE / 'tifa')]
import anim
import gex3
from look import texture

from build_robert_model import HI_TREE, combine_modulate, extern_slots, geometry_mode_lit, reloc_slots, rot_row, write_chain
from robert_costumes import color, load_list

UNIT = 3.0
FALCON, JOINTS = 25, 32
HOLD_REACH = 1.45               # how much further from him than Falcon has it: his snout is in the way
HOLD = JOINTS                   # Falcon's 25: only there while he carries something
TAIL = 25
TAIL_BONES = (32, 33, 34, 35, 36, 37, 38, 39)
BONES = {1: (0, 1), 2: (10, 11), 4: (22,), 5: (23,), 6: (24, 25, 26), 7: (12, 13), 8: (20, 21, 14, 15), 10: (27,), 11: (28,), 12: (29, 30, 31),
         16: (2,), 17: (3,), 19: (4, 5), 21: (6,), 22: (7,), 24: (8, 9), **{25 + i: (32 + i,) for i in range(6)}, 31: (38, 39)}
TONGUE = (16, 17, 18, 19)       # its own list: drawn stretched by the display code
JOINT = {b: j for j, bs in BONES.items() for b in bs}
TONGUE_JOINT = 8
TONGUE_COLOR, TONGUE_LENGTH = (236, 84, 112), 54        # FTGEX_TONGUE_LENGTH in ftdisplaymain.c
JAW_OPEN = 34
STATE = ((0xE7000000, 0), (0xDB0A0000, 0xFFFFFF00), (0xDB0A0004, 0xFFFFFF00), (0xDB0A0018, 0x8C8C8C00), (0xDB0A001C, 0x8C8C8C00),
         (0xE3000A01, 0x00100000), geometry_mode_lit(), combine_modulate(), (0xD7000002, 0xFFFFFFFF))
# Level file, video memory file and model name of each outfit; the plain one takes its eyes from the small model's.
OUTFITS = ((None, None, 'gex'), (43, 48, 'gexdrac'), (53, 58, 'gexsupe'), (53, 58, 'gexvolt'), (27, 31, 'gexarmy'),
           (121, 125, 'gexpir'), (129, 134, 'gexphar'), (106, 115, 'gexcboy'), (45, 50, 'gexrobo'))
EYES = (107, 116, 'gexsml')
SEAM, SLOTS = 14, 64            # the vertex buffer: up to SEAM for the joint's own, the rest for corners left for later joints
GAME = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)      # disc axes to the game's


def world_tree(model):
    """Falcon's joints at rest: depth, offset, column rotation."""
    out = []
    for j in range(FALCON):
        at = HI_TREE + j * 0x2C
        r = np.array(rot_row(*struct.unpack_from('>3f', model, at + 0x14)), float)[:3, :3].T
        out.append((struct.unpack_from('>i', model, at)[0], np.array(struct.unpack_from('>3f', model, at + 8)), r,
                    struct.unpack_from('>3f', model, at + 0x14)))
    return out


def parents(depths):
    last, out = {}, []
    for j, d in enumerate(depths):
        out.append(last.get(d - 1))
        last[d] = j
    return out


def aim(src, dst):
    """The rotation that turns direction src to dst the short way."""
    a, b = src / np.linalg.norm(src), dst / np.linalg.norm(dst)
    v, c = np.cross(a, b), float(a @ b)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


class Rig:
    """Where his bones sit on Falcon's joints."""

    def __init__(self, model):
        self.base = world_tree(model)
        rest = [GAME @ np.array(w, float) * UNIT for w in anim.M['world']]
        self.rest = rest
        self.pivot = rest[10]
        depth = [b[0] for b in self.base] + [*range(2, 9)]
        self.depth, self.parent = depth, parents(depth)
        main = {j: bs[0] for j, bs in BONES.items()}
        main[1] = 1
        self.main = main
        off = [b[1].copy() for b in self.base] + [np.zeros(3)] * 7
        off[0] = np.array([0, 471.0, 0])
        off[3], off[9] = rest[22] - self.pivot, rest[27] - self.pivot
        off[15], off[20] = rest[2] - self.pivot, rest[6] - self.pivot
        off[7] = rest[12] - self.pivot
        length = lambda a, b: float(np.linalg.norm(rest[b] - rest[a]))
        off[8] = np.array([0, length(12, 20), 0])
        off[5] = np.array([length(22, 23), 0, 0])
        off[6] = np.array([length(23, 24), 0, 0])
        off[11] = np.array([length(27, 28), 0, 0])
        off[12] = np.array([length(28, 29), 0, 0])
        off[17], off[18] = np.array([length(2, 3), 0, 0]), np.array([length(3, 4), 0, 0])
        off[22], off[23] = np.array([length(6, 7), 0, 0]), np.array([length(7, 8), 0, 0])
        off[25] = rest[32] - self.pivot
        for i in range(26, 32):
            off[i] = rest[i + 7] - rest[i + 6]
        self.offset = off
        rot = [b[2] for b in self.base] + [np.eye(3)] * 7
        self.local, self.R, self.T = rot, [], []
        for j in range(JOINTS):
            p = self.parent[j]
            if p is None:
                self.R.append(rot[j]); self.T.append(off[j])
            else:
                self.R.append(self.R[p] @ rot[j]); self.T.append(self.R[p] @ off[j] + self.T[p])
        # Turn of each part from the disc's rest pose to Falcon's.
        turn = {j: np.eye(3) for j in range(JOINTS)}
        for j, a, b, to in ((4, 22, 23, 5), (5, 23, 24, 6), (10, 27, 28, 11), (11, 28, 29, 12), (16, 2, 3, 17), (17, 3, 4, 18), (21, 6, 7, 22),
                            (22, 7, 8, 23), (7, 12, 20, 8)):
            turn[j] = aim(rest[b] - rest[a], self.T[to] - self.T[j])
        turn[6], turn[12] = turn[5], turn[11]
        self.turn = turn
        self.bind = {j: self.R[j].T @ turn[j] for j in range(JOINTS)}       # part space to joint space
        self.origin = {j: (rest[b] if j not in (1, 2) else self.pivot) for j, b in main.items()}

    def local_point(self, joint, p):
        """A point of the disc's rest pose (game axes, scaled) in a joint's space."""
        return self.bind[joint] @ (p - self.origin[joint])

    def scales(self):
        """Offsets against Falcon's, for the fighter attributes: index 0 is the root."""
        out = []
        for j in range(JOINTS):
            if j >= FALCON:
                out.append((1.0, 1.0, 1.0))
                continue
            out.append(tuple(float(a / b) if abs(b) > 1 else 1.0 for a, b in zip(self.offset[j], self.base[j][1])))
        out[0] = (1.0, self.offset[0][1] / 444.7, 1.0)
        return out


# ---- outfits ----

def eye_corners():
    x, names = gex3.objects(EYES[0])
    m = gex3.model(x, names[EYES[2]])
    return [(np.mean([m['pos'][v] for v in p[0]], axis=0), [(np.array(m['pos'][v], float), p[2 + i]) for i, v in enumerate(p[0])], p[5], p[6])
            for p in m['P'] if p[1] & 2 and p[5] not in (0x47E5, 0x47E9)]


def outfit(n):
    """Rest positions, owners and triangles (corner ids, flat colour or None, texel corners, texture key), and the textures."""
    level, memory, name = OUTFITS[n]
    if level is None:
        x, _ = gex3.drm(3)
        m, vram, eyes = gex3.model(x, 0), gex3.vram(EYES[1]), eye_corners()
    else:
        x, names = gex3.objects(level)
        m, vram, eyes = gex3.model(x, names[name]), gex3.vram(memory), None
    tris = []
    for p in m['P']:
        if any(m['owner'][v] in TONGUE for v in p[0]):
            continue        # his own is made below
        if not p[1] & 2:
            c = p[7]
            tris.append((p[0], (c & 255, c >> 8 & 255, c >> 16 & 255), None, None))
            continue
        uv, key = p[2:5], (p[5], p[6])
        if eyes:
            centre = np.mean([m['pos'][v] for v in p[0]], axis=0)
            _, corners, *key = min(eyes, key=lambda e: np.linalg.norm(e[0] - centre))
            key = tuple(key)
            uv = [min(corners, key=lambda c: np.linalg.norm(c[0] - np.array(m['pos'][v])))[1] for v in p[0]]
        tris.append((p[0], None, uv, key))
    pages = {k: texture(vram, *k) for k in {t[3] for t in tris if t[3]}}
    return m, tris, pages


def pack(tris, pages):
    """One 64x64 picture for an outfit: textures in the top 48 rows, 4x4 blocks of its flat colours below. Returns it and the texel mapping."""
    flats = sorted({t[1] for t in tris if t[1]})
    boxes = {}
    for _, _, uv, key in tris:
        if key:
            b = boxes.setdefault(key, [255, 255, 0, 0])
            for u, v in uv:
                b[0], b[1], b[2], b[3] = min(b[0], u), min(b[1], v), max(b[2], u), max(b[3], v)
    def crop(key):
        a, b, c, d = boxes[key]
        return pages[key].crop((a, b, c + 1, d + 1))
    # A texture of one or two texels is a colour.
    tiny = {k for k, b in boxes.items() if len(set(crop(k).convert('RGB').getdata())) == 1}
    shrink = {k: 1 for k in boxes if k not in tiny}
    while True:
        place, x, y, row, ok = {}, 0, 0, 0, True
        for k in sorted(shrink, key=lambda k: -((boxes[k][3] - boxes[k][1] + 1) // shrink[k])):
            a, b, c, d = boxes[k]
            w, h = max(1, (c - a + 1) // shrink[k]), max(1, (d - b + 1) // shrink[k])
            if x + w > 64:
                x, y, row = 0, y + row, 0
            if y + h > 48:
                ok = False
                break
            place[k] = x, y, w, h
            x, row = x + w, max(row, h)
        if ok:
            break
        k = max(shrink, key=lambda k: (boxes[k][2] - boxes[k][0] + 1) * (boxes[k][3] - boxes[k][1] + 1) / shrink[k] ** 2)
        shrink[k] *= 2
    img = Image.new('RGBA', (64, 64))
    for k, (x, y, w, h) in place.items():
        img.paste(crop(k).resize((w, h), Image.Resampling.BOX) if shrink[k] > 1 else crop(k), (x, y))
    for k in tiny:
        flats.append(crop(k).convert('RGB').getpixel((0, 0)))
    flats = sorted(set(flats))
    flats = sorted({*flats, TONGUE_COLOR})
    if len(flats) > 64:
        raise SystemExit(f'{len(flats)} flat colours')
    for i, c in enumerate(flats):
        img.paste(c + (255,), (i % 16 * 4, 48 + i // 16 * 4, i % 16 * 4 + 4, 52 + i // 16 * 4))
    def flat(c):
        i = flats.index(c)
        return ((i % 16 * 4 + 2, 50 + i // 16 * 4),) * 3
    out = []
    for vs, c, uv, key in tris:
        if key in tiny:
            c = crop(key).convert('RGB').getpixel((0, 0))
        if c:
            out.append((vs, flat(c)))
            continue
        x, y, w, h = place[key]
        a, b, cc, d = boxes[key]
        fx, fy = (w - 0.9) / max(1, cc - a), (h - 0.9) / max(1, d - b)
        out.append((vs, tuple((x + 0.45 + (u - a) * fx, y + 0.45 + (v - b) * fy) for u, v in uv)))
    return img, out, flat(TONGUE_COLOR)[0]


def tongue_shapes(texel):
    """The tongue as (point, normal, texel) corners and triangles: a tapered tube along z from 0 to TONGUE_LENGTH, which the
    display code stretches, and the sticky blob at its end, which it does not."""
    sides, out = 8, []
    for rings in (((0, 19, 13), (14, 16, 11), (34, 12, 9), (54, 11, 8)),
                  ((-26, 11, 8), (-16, 22, 15), (2, 31, 20), (18, 27, 17), (28, 14, 9), (31, 0, 0))):
        points, tris = [], []
        for k, (z, w, h) in enumerate(rings):
            a, b = rings[max(k - 1, 0)], rings[min(k + 1, len(rings) - 1)]
            slope = (a[1] - b[1]) / max(1, b[0] - a[0])
            for i in range(sides):
                c, d = np.cos(2 * np.pi * i / sides), np.sin(2 * np.pi * i / sides)
                n = np.array([c * h, d * w, slope * 14 if w else 100.0])
                points.append((np.array([c * w, d * h, z], float), n / np.linalg.norm(n), texel))
        for k in range(len(rings) - 1):
            for i in range(sides):
                p, q, u, v = k * sides + i, k * sides + (i + 1) % sides, (k + 1) * sides + i, (k + 1) * sides + (i + 1) % sides
                tris += [(p, q, v), (p, v, u)]
        out.append((points, tris))
    return out


def shape_list(data, points, tris):
    """A display list of its own for a shape: at most 32 corners at a time."""
    words, pointers, todo = list(STATE), [], list(tris)
    while todo:
        batch, rows = [], []
        for t in list(todo):
            new = [v for v in t if v not in batch]
            if len(batch) + len(new) <= 32:
                batch += new
                rows.append([batch.index(v) for v in t])
                todo.remove(t)
        pointers.append((len(words) * 8 + 4, len(data)))
        words.append((0x01000000 | len(batch) << 12 | len(batch) << 1, 0))
        for v in batch:
            p, n, c = points[v]
            data += struct.pack('>hhhHhhbbbB', *(int(round(q)) for q in p), 0, round(c[0] * 32), round(c[1] * 32), *(int(round(127 * q)) for q in n), 255)
        for i in range(0, len(rows), 2):
            a, *b = (t[0] * 2 << 16 | t[1] * 2 << 8 | t[2] * 2 for t in rows[i:i + 2])
            words.append((0x06000000 | a, b[0]) if b else (0x05000000 | a, 0))
    words += [(0xE7000000, 0), (0xDF000000, 0)]
    data += bytes(-len(data) % 8)
    at = len(data)
    for w in words:
        data += struct.pack('>II', *w)
    return at, [((at + rel) // 4, target // 4) for rel, target in pointers]


def open_mouth(m):
    """The model with its lower jaw dropped."""
    hinge, angle = np.array(anim.M['world'][14], float), np.radians(JAW_OPEN)
    c, s = np.cos(angle), np.sin(angle)
    turn = GAME.T @ np.array([[1, 0, 0], [0, c, -s], [0, s, c]]) @ GAME
    return {**m, 'pos': [turn @ (np.array(p, float) - hinge) + hinge if b in (14, 15) else p for p, b in zip(m['pos'], m['owner'])]}


def build_lists(data, rig, m, tris, only=None):
    """Append an outfit's joint lists. Returns {joint: offset} (the tongue is 'tongue'), pointers, and how many corners had to stay with one joint."""
    owner = [JOINT.get(b, None) for b in m['owner']]
    tongue = {i for i, b in enumerate(m['owner']) if b in TONGUE}
    pos = [GAME @ np.array(p, float) * UNIT for p in m['pos']]
    own = lambda v: TONGUE_JOINT if v in tongue else owner[v]
    parts = {}
    for t in tris:
        if any(v in tongue for v in t[0]):
            parts.setdefault('tongue', []).append(t)
        else:
            parts.setdefault(max(own(v) for v in t[0]), []).append(t)
    normal = {}
    for vs, uv in tris:
        n = np.cross(pos[vs[1]] - pos[vs[0]], pos[vs[2]] - pos[vs[0]])
        for v, c in zip(vs, uv):
            normal[v, c if c[1] >= 48 else None] = normal.get((v, c if c[1] >= 48 else None), 0) + n
    # Corners each joint leaves for later ones, each in a slot until its last use.
    use = {}
    for j, ts in parts.items():
        if j == 'tongue':
            continue
        for vs, uv in ts:
            for v, c in zip(vs, uv):
                if own(v) != j:
                    use[v, c] = max(use.get((v, c), 0), j)
    leave, slot, free, busy, fallback = {}, {}, set(range(SEAM, SLOTS)), [], 0
    for j in sorted({own(v) for v, _ in use}):
        for k, last in list(busy):
            if last < j:
                free.add(slot[k])
                busy.remove((k, last))
        for k in sorted((k for k in use if own(k[0]) == j), key=lambda k: use[k]):
            if not free:
                fallback += 1
                continue
            slot[k] = min(free)
            free.remove(slot[k])
            busy.append((k, use[k]))
            leave.setdefault(j, []).append(k)
    def vertex(k, joint):
        v, c = k
        n = normal[v, c if c[1] >= 48 else None]
        n = rig.bind[joint] @ (n / (np.linalg.norm(n) or 1))
        p = rig.local_point(joint, pos[v])
        if v in tongue:     # from its root, forwards along z: the display code puts it in the world
            p = pos[v] - rig.rest[TONGUE[0]]
            n = normal[v, c if c[1] >= 48 else None] / (np.linalg.norm(normal[v, c if c[1] >= 48 else None]) or 1)
        return struct.pack('>hhhHhhbbbB', *(int(round(q)) for q in p), 0, round(c[0] * 32), round(c[1] * 32), *(int(round(127 * q)) for q in n), 255)
    lists, slots = {}, []
    for j in sorted({*(k for k in parts if k != 'tongue'), *leave}) + (['tongue'] if 'tongue' in parts else []):
        if only is not None and j != only:
            continue
        at = TONGUE_JOINT if j == 'tongue' else j
        words = list(STATE)
        pointers = []
        def load(first, keys):
            pointers.append((len(words) * 8 + 4, len(data)))
            words.append((0x01000000 | len(keys) << 12 | first + len(keys) << 1, 0))
            for k in keys:
                data.extend(vertex(k, at))
        kept = sorted(leave.get(j, []), key=lambda k: slot[k])
        while kept:
            run = [kept.pop(0)]
            while kept and slot[kept[0]] == slot[run[-1]] + 1:
                run.append(kept.pop(0))
            load(slot[run[0]], run)
        batch, pending = [], []
        def flush():
            if not pending:
                return
            if batch:
                load(0, batch)
            for i in range(0, len(pending), 2):
                a, *b = (t[0] * 2 << 16 | t[1] * 2 << 8 | t[2] * 2 for t in pending[i:i + 2])
                words.append((0x06000000 | a, b[0]) if b else (0x05000000 | a, 0))
            batch.clear()
            pending.clear()
        room = 32 if j == 'tongue' or not slot else SEAM
        todo = list(parts.get(j, []))
        while todo:
            # The triangle that needs the fewest new corners next.
            need = lambda t: len({k for k in zip(t[0], t[1]) if not (k in slot and j != 'tongue') and k not in batch})
            best = min(range(len(todo)), key=lambda i: need(todo[i]))
            if len(batch) + need(todo[best]) > room:
                flush()
                best = 0
            vs, uv = todo.pop(best)
            ids = []
            for k in zip(vs, uv):
                if k in slot and j != 'tongue':
                    ids.append(slot[k])
                    continue
                if k not in batch:
                    batch.append(k)
                ids.append(batch.index(k))
            pending.append(ids)
        flush()
        words += [(0xE7000000, 0), (0xDF000000, 0)]
        data += bytes(-len(data) % 8)
        lists[j] = len(data)
        for w in words:
            data.extend(struct.pack('>II', *w))
        slots += [((lists[j] + rel) // 4, target // 4) for rel, target in pointers]
    return lists, slots, fallback


TABLE_ROW = JOINTS + 4      # per outfit: 32 joint lists, the head's with its mouth open, the tongue's two, the texture load. FTGEX_ROW in ftdisplaymain.c


def build_geometry(rig):
    """The geometry file: a table of list offsets, then textures and lists. Returns it and the picture of every outfit."""
    geom, slots, pictures = bytearray(len(OUTFITS) * TABLE_ROW * 4), [], []
    geom += bytes(-len(geom) % 8)
    for n in range(len(OUTFITS)):
        m, tris, pages = outfit(n)
        img, mapped, texel = pack(tris, pages)
        pictures.append((m, img, mapped))
        solid = img.convert('RGB').quantize(255, dither=Image.Dither.NONE)
        pal = solid.getpalette()[:765]
        geom += bytes(-len(geom) % 8)
        tex = len(geom)
        geom += bytes(solid.getdata())
        lut = len(geom)
        row = [color(tuple(pal[i * 3:i * 3 + 3])) for i in range(len(pal) // 3)]
        geom += struct.pack('>256H', *row, *([1] * (256 - len(row))))
        dl, pal_ptr, tex_ptr = load_list()
        load = len(geom)
        geom += dl
        slots += [((load + pal_ptr) // 4, lut // 4), ((load + tex_ptr) // 4, tex // 4)]
        lists, more, fallback = build_lists(geom, rig, m, mapped)
        slots += more
        gape, more, _ = build_lists(geom, rig, open_mouth(m), mapped, TONGUE_JOINT)
        slots += more
        extra = [gape[TONGUE_JOINT]]
        for shape in tongue_shapes(texel):
            at, more = shape_list(geom, *shape)
            extra.append(at)
            slots += more
        table = [lists.get(j, 0) for j in range(JOINTS)] + extra + [load]
        struct.pack_into(f'>{TABLE_ROW}I', geom, n * TABLE_ROW * 4, *table)
        print(f'Gex outfit {n} {OUTFITS[n][2]}: {len(mapped)} triangles, file {len(geom)}, corners kept in one joint {fallback}')
    if len(geom) > 0x3FFFC:
        raise SystemExit(f'{len(geom)} byte geometry file')
    slots.sort()
    write_chain(geom, slots)
    return (bytes(geom), slots[0][0], 0xFFFF, []), pictures


def build_tree(rig):
    """The joint tree for the fighter's model file. Its lists are only stand-ins: the display code puts the outfit's there."""
    out = bytearray()
    for j in range(JOINTS):
        rot = rig.base[j][3] if j < FALCON else (0, 0, 0)
        out += struct.pack('>iI9f', rig.depth[j], 0, *map(float, rig.offset[j]), *rot, 1, 1, 1)
    return bytes(out + struct.pack('>i', 18) + bytes(40))


# ---- animations ----

def euler(r):
    """x, y, z of Rz @ Ry @ Rx."""
    y = np.arcsin(max(-1, min(1, -r[2, 0])))
    if abs(r[2, 0]) > 0.99999:
        return np.array([np.arctan2(-r[1, 2], r[1, 1]), y, 0.0])
    return np.array([np.arctan2(r[2, 1], r[2, 2]), y, np.arctan2(r[1, 0], r[0, 0])])


def near(e, last):
    """The same turn, written as close to the last one as can be."""
    best = None
    for c in (e, np.array([e[0] + np.pi, np.pi - e[1], e[2] + np.pi])):
        c = c + np.round((last - c) / (2 * np.pi)) * 2 * np.pi
        if best is None or np.abs(c - last).sum() < np.abs(best - last).sum():
            best = c
    return best


def disc_world(rot, trans):
    out = []
    for b, bone in enumerate(anim.BONES):
        r = (rot[b][k] * np.pi / 2048 for k in range(3))
        x, y, z = r
        cx, sx, cy, sy, cz, sz = np.cos(x), np.sin(x), np.cos(y), np.sin(y), np.cos(z), np.sin(z)
        local = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
        t, p = np.array(trans[b], float), bone[3]
        out.append((local, t) if p in (0xFFFF, b) else (out[p][0] @ local, out[p][0] @ t + out[p][1]))
    return out


KEYS = {}


def children(bone):
    out = [bone]
    for b, row in enumerate(anim.BONES):
        if b not in out and row[3] in out:
            out.append(b)
    return out


BELOW = {b: children(b) for b in range(len(anim.BONES))}


def toward(az, el):
    """The way that is `az` degrees to his left of ahead, `el` degrees up."""
    a, e = np.radians(az), np.radians(el)
    return np.array([np.sin(a) * np.cos(e), np.sin(e), np.cos(a) * np.cos(e)])


def about(axis, degrees):
    x, y, z = np.array(axis, float) / np.linalg.norm(axis)
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + s * k + (1 - c) * k @ k


def swing(mats, bone, turn):
    """Turn a bone and all that hangs on it around its own place."""
    c = mats[bone][1]
    for b in BELOW[bone]:
        r, t = mats[b]
        mats[b] = turn @ r, turn @ (t - c) + c


def act(rig, mats, acts):
    """Changes to a pose, in his own directions: ('turn', bone, pitch, yaw, roll), ('aim', bone, next bone, az, el),
    ('move', up, ahead) and ('tail', az, el, more az each bone, more el each bone). Pitch leans forward."""
    for what, *a in acts:
        if what == 'turn':
            swing(mats, a[0], about((0, 1, 0), a[2]) @ about((1, 0, 0), a[1]) @ about((0, 0, 1), a[3]))
        elif what == 'aim':
            swing(mats, a[0], aim(mats[a[1]][1] - mats[a[0]][1], toward(a[2], a[3])))
        elif what == 'move':
            mats[:] = [(r, t + np.array([0, a[0], a[1]])) for r, t in mats]
        elif what == 'tail':
            for i, b in enumerate(TAIL_BONES[:-1]):
                rest = aim(rig.rest[TAIL_BONES[i + 1]] - rig.rest[b], np.array([0, 0, -1.0]))
                want = about((0, 1, 0), a[0] - 180 + i * a[2]) @ about((1, 0, 0), a[1] + i * a[3]) @ rest
                swing(mats, b, want @ mats[b][0].T)
    return mats


def disc_pose(rig, index, frame, spin=None, height=None, acts=()):
    """Joint turns (33x3) and the root's place for a moment, in key frames, of one of his animations.
    `spin` turns all of him around his hips; `height` holds those at a height over the ground, in the disc's units."""
    if index not in KEYS:
        KEYS[index] = anim.keys(index)
    _, rots, trans = KEYS[index]
    frame = max(0.0, min(len(rots) - 1.0, frame))
    a = int(frame)
    b, f = min(a + 1, len(rots) - 1), frame - a
    mats = []
    wa, wb = disc_world(rots[a], trans[a]), disc_world(rots[b], trans[b])
    for (ra, ta), (rb, tb) in zip(wa, wb):
        r = ra * (1 - f) + rb * f
        u, _, v = np.linalg.svd(r)
        mats.append((GAME @ (u @ v) @ GAME.T, GAME @ (ta * (1 - f) + tb * f) * UNIT))
    if acts:
        mats = act(rig, mats, acts)
    if height is not None:
        up = np.array([0, height * UNIT - mats[1][1][1], 0])
        mats = [(r, t + up) for r, t in mats]
    if spin is not None:
        c = mats[1][1]
        mats = [(spin @ r, spin @ (t - c) + c) for r, t in mats]
    turn = {j: mats[rig.main[j]][0] for j in rig.main}
    turn[2] = mats[11][0]
    aimed = lambda j, a, b: aim(mats[rig.main[j]][0] @ (rig.rest[b] - rig.rest[a]), mats[b][1] - mats[a][1]) @ mats[rig.main[j]][0]
    turn[2] = aim(turn[2] @ (rig.rest[12] - rig.rest[10]), mats[12][1] - mats[10][1]) @ turn[2]
    turn[7] = aimed(7, 12, 20)
    root = mats[1][1] + mats[1][0] @ (rig.pivot - rig.rest[1])
    world, out = [None] * JOINTS, np.zeros((JOINTS, 3))
    for j in range(JOINTS):
        p = rig.parent[j]
        up = np.eye(3) if p is None else world[p]
        if j in turn:
            world[j] = turn[j] @ rig.turn[j].T @ rig.R[j]
        else:
            world[j] = up @ rig.local[j]
        out[j] = euler(up.T @ world[j])
    return out, root


def half(v):
    return max(-32767, min(32767, int(round(v))))


def keep(rows, times, slack):
    """Which keys a joint needs for straight lines between them to stay within `slack` of all."""
    out, todo = {0, len(rows) - 1}, [(0, len(rows) - 1)]
    while todo:
        a, b = todo.pop()
        worst, at = 1.0, None
        for i in range(a + 1, b):
            f = (times[i] - times[a]) / (times[b] - times[a])
            off = max(abs(x + (y - x) * f - v) / s for x, y, v, s in zip(rows[a], rows[b], rows[i], slack))
            if off > worst:
                worst, at = off, i
        if at is not None:
            out.add(at)
            todo += [(a, at), (at, b)]
    return sorted(out)


def write_animation(rig, poses, times, end, stretch=None, travel=None, hold=None):
    """An animation file from poses (turns, root) at whole game frames. Offsets are written in Falcon's numbers: the attributes scale them."""
    scale = rig.scales()
    lead = int(travel is not None)
    out, slots = bytearray((JOINTS + lead + int(hold is not None)) * 4), []
    if travel is not None:      # his own way over the ground, for the joint the game moves him by
        words = [10 << 11 | 0b1110111 << 1, 0, 0, 0, 0, 0, half(travel[0] * 4)]
        for a, b, x in zip(times, times[1:], travel[1:]):
            words += [2 << 11 | 0b1000000 << 1 | 1, b - a, half(x * 4)]
        slots.append((0, len(out) // 4))
        out += struct.pack(f'>{len(words) + 1}H', *(w & 0xFFFF for w in words), 0)
        out += bytes(-len(out) % 4)
    if hold is not None:        # where he holds someone, from his hips; they face him
        rows = [[half(np.radians(tip) * 512), half(np.pi * 512), 0, 0, half((up - p[1][1]) * 4), half((ahead - p[1][2]) / HOLD_REACH * 4)] for (up, ahead, tip), p in zip(hold, poses)]
        words = [10 << 11 | 0b1110111 << 1, *rows[0]]
        for a, b, row in zip(times, times[1:], rows[1:]):
            words += [2 << 11 | 0b1110111 << 1 | 1, b - a, *row]
        slots.append((HOLD + lead, len(out) // 4))
        out += struct.pack(f'>{len(words) + 1}H', *(w & 0xFFFF for w in words), 0)
        out += bytes(-len(out) % 4)
    turns = [p[0].copy() for p in poses]
    for i in range(1, len(turns)):
        for j in range(JOINTS):
            turns[i][j] = near(turns[i][j], turns[i - 1][j])
    for j in range(JOINTS):
        base = rig.base[j][1] if j < FALCON else rig.offset[j]
        rows = [[half(v * 512) for v in t[j]] for t in turns]
        if j == 0:
            rows = [r + [half(p[1][k] / scale[0][k] * 4) for k in range(3)] for r, p in zip(rows, poses)]
            flags, slack = 0b1110111, (7, 7, 7, 14, 14, 14)
        elif stretch is not None and j > TAIL:
            rows = [q + [half(v * k * 4) for v in base] for q, k in zip(rows, stretch)]
            flags, slack = 0b1110111, (9, 9, 9, 10, 10, 10)
        else:
            flags, slack = 0b111, (9, 9, 9)
        words = [10 << 11 | 0b1110111 << 1, *rows[0]]
        if len(rows[0]) == 3:
            words += [half(v * 4) for v in base]
        start = len(words)
        if all(r == rows[0] for r in rows):
            words += [1 << 11 | 1, times[-1]]
        else:
            last = 0
            for i in keep(rows, times, slack)[1:]:
                words += [2 << 11 | flags << 1 | 1, times[i] - times[last], *rows[i]]
                last = i
        if end == 'loop':       # back to the first key: the last one is the same pose
            words.append(13 << 11)
            words.append(-(len(words) - start) * 2 & 0xFFFF)
        else:
            words.append(0)
        slots.append((j + lead, len(out) // 4))
        out += struct.pack(f'>{len(words)}H', *(w & 0xFFFF for w in words))
        out += bytes(-len(out) % 4)
    slots.sort()
    write_chain(out, slots)
    return bytes(out), slots[0][0], 0xFFFF, []


def stream_end(data, at):
    """Length in frames of a joint's animation, and whether it goes round."""
    frames = 0
    while True:
        code = struct.unpack_from('>H', data, at)[0]
        op, count, long = code >> 11, bin(code >> 1 & 0x3FF).count('1'), code & 1
        at += 2
        if op == 0:
            return frames, 'end'
        if op == 13:
            return frames, 'loop'
        if op in (12, 14, 1) or op <= 11 and long:
            wait = struct.unpack_from('>h', data, at)[0] if op != 14 or long else 0
            at += 2 if op != 14 or long else 0
            if op != 12 and op in (1, 2, 4, 7, 9, 11, 14):
                frames += wait
        if 2 <= op <= 10:
            at += count * (4 if op in (4, 5) else 2)


def extend(rig, data, slots, lead, seed=0.0):
    """Another fighter's animation (already on Falcon's joints) with his tail."""
    ends = [stream_end(data, t * 4) for _, t in slots]
    length, end = max(e[0] for e in ends), 'loop' if any(e[1] == 'loop' for e in ends) else 'end'
    head = (JOINTS + 1 + lead) * 4
    out = bytearray(head) + data
    out += bytes(-len(out) % 4)
    slots = [(HOLD + lead if s == FALCON + lead else s, t + head // 4) for s, t in slots]
    for b, stream in enumerate(tail_streams(rig, length, end, seed)):
        slots.append((TAIL + b + lead, len(out) // 4))
        out += stream + bytes(-len(stream) % 4)
    slots.sort()
    write_chain(out, slots)
    return bytes(out), slots[0][0], 0xFFFF, []


def tail_streams(rig, length, end, seed):
    """The tail for another fighter's animation: the bones sway."""
    n = max(1, round(length / 90)) if end == 'loop' else max(0.5, length / 90)
    count = max(2, min(25, int(length // 8) + 1))
    times = sorted({round(length * i / (count - 1)) for i in range(count)})
    streams = []
    for b in range(7):
        words, last, start = [], None, 0
        for t in times:
            phase = 2 * np.pi * n * t / max(1, length) - b * 0.55 + seed
            turn = (0.03 * np.sin(phase * (1 if end == 'end' else 2)) - 0.02, 0.075 * np.sin(phase), 0.0)
            v = [half(q * 512) for q in turn]
            if last is None:
                words += [10 << 11 | 0b1110111 << 1, *v, *(half(q * 4) for q in rig.offset[TAIL + b])]
                start = len(words)
            elif t > last:
                words += [2 << 11 | 0b111 << 1 | 1, t - last, *v]
            last = t
        if last == 0:
            words += [1 << 11 | 1, 1]
        if end == 'loop':
            words.append(13 << 11)
            words.append(-(len(words) - start) * 2 & 0xFFFF)
        else:
            words.append(0)
        streams.append(struct.pack(f'>{len(words)}H', *(w & 0xFFFF for w in words)))
    return streams


def turning(yaw, pitch):
    """Turned to the side, then head over heels, in degrees."""
    y, x = np.radians(yaw), np.radians(pitch)
    return (np.array([[1, 0, 0], [0, np.cos(x), -np.sin(x)], [0, np.sin(x), np.cos(x)]])
            @ np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]]))


def poses(rig, clips, yaw=((0, 0),), pitch=((0, 0),), height=None, acts=(), stretch=((0, 1),)):
    """The moments of an animation, for play and the previews: whole frames, their poses, how long his tail is."""
    def along(points, t):
        at = [p[0] for p in points]
        out = [float(np.interp(t, at, [p[k] for p in points])) for k in range(1, len(points[0]))]
        return out[0] if len(out) == 1 else out
    length = clips[-1][1][-1][0]
    times = sorted({*range(0, length + 1, 2 if length > 60 else 1), length})
    out = []
    for t in times:
        index, points = next((c for c in clips if t <= c[1][-1][0]))
        now = []
        for what, *a in acts:
            fixed, keys = a[:-1], a[-1]
            v = along(keys, t)
            now.append((what, *fixed, *(v if isinstance(v, list) else [v])))
        tall = height if height is None or not isinstance(height, tuple) else along(height, t)
        out.append(disc_pose(rig, index, along(points, t), turning(along(yaw, t), along(pitch, t)), tall, now))
    return times, out, [along(stretch, t) for t in times]


def play(rig, clips, end='end', travel=None, hold=None, **how):
    """An animation file from pieces of his: clips is a list of (disc animation, [(game frame, key), ...]); `acts` are those
    of act(), each with [(game frame, values ...), ...] last. `stretch` is his tail's length, `travel` his way ahead, `hold`
    where he has someone: (frame, up, ahead, how far tipped over)."""
    times, moments, stretch = poses(rig, clips, **how)
    way = None if travel is None else [float(np.interp(t, *zip(*travel))) for t in times]
    if hold is not None:
        at = [k[0] for k in hold]
        hold = [[float(np.interp(t, at, [k[i] for k in hold])) for i in (1, 2, 3)] for t in times]
    return write_animation(rig, moments, times, end, stretch if how.get('stretch') else None, way, hold)


def pose_points(rig, turns, root, stretch=1.0):
    """World rotation and place of the joints for a pose, with his own offsets."""
    from build_robert_model import rot_row as rr
    R, T = [], []
    for j in range(JOINTS):
        r = np.array(rr(*turns[j]), float)[:3, :3].T
        p = rig.parent[j]
        if p is None:
            R.append(r); T.append(np.array(root, float))
        else:
            R.append(R[p] @ r); T.append(R[p] @ (rig.offset[j] * (stretch if j > TAIL else 1)) + T[p])
    return R, T


def picture_tris(rig, m, tris, R, T, tongue=1.0):
    """Posed triangles as view.render takes them, all from the outfit's picture."""
    owner = [TONGUE_JOINT if b in TONGUE else JOINT[b] if b is not None else 1 for b in m['owner']]
    pts = []
    for v, p in enumerate(m['pos']):
        j = owner[v]
        pts.append(tuple(R[j] @ rig.local_point(j, GAME @ np.array(p, float) * UNIT) + T[j]))
    return [([pts[v] for v in vs], [(u / 64, 1 - w / 64) for u, w in uv], 'face', 0) for vs, uv in tris]


def falcon_model():
    from pathlib import Path
    from install_pichu import payload
    pak = (Path(__file__).resolve().parents[1] / 'assets' / 'reloc.pak').read_bytes()
    return payload(pak, 0x14C)


if __name__ == '__main__':
    from multiprocessing import get_context
    from view import render
    rig = Rig(falcon_model()[0])
    geom, pictures = build_geometry(rig)
    print('scales', [tuple(round(v, 2) for v in s) for s in rig.scales()[:25]])
    print('feet', rig.T[18], rig.T[23], 'head', rig.T[8])
    W = Image.new('RGB', (200 * len(OUTFITS), 1200), (96, 116, 146))
    jobs = []
    rest = [np.array(b[3]) for b in rig.base] + [np.zeros(3)] * 7
    for n in range(len(OUTFITS)):
        m, img, tris = pictures[n]
        for row, (turns, root) in enumerate((( rest, rig.offset[0]), disc_pose(rig, (0, 9, 11, 31, 18, 34, 10, 26, 30)[n], (0, 5, 3, 4, 4, 9, 3, 4, 4)[n]),
                                            disc_pose(rig, (8, 9, 11, 40, 18, 34, 52, 27, 36)[n], (4, 12, 6, 9, 7, 6, 20, 6, 6)[n]))):
            R, T = pose_points(rig, turns, root)
            jobs.append((n, row, picture_tris(rig, m, tris, R, T), img))
    def draw(job):
        n, row, ts, img = job
        return n, row, render(ts, (200, 400), 0.7 if row == 0 else 1.2, (0, 430, 0), 520, 0, {'face': img}, ss=1)
    with get_context('fork').Pool(4) as pool:
        for n, row, im in pool.map(draw, jobs):
            W.paste(im, (n * 200, row * 400), im)
    W.save(sys.argv[1])
