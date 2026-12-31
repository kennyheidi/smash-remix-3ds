"""Convert Shantae's N64-style model and her Melee mod's animations onto Captain Falcon's skeleton.

The unpacked downloads are in the workspace, shantae: n64/ is the model, melee/ the mod, tools/ the readers for its files, props.json what
her moves need besides her (sword, pillow, elephant, cannon, storm clouds). Falcon's 25 joints keep their places and meaning. Joints 25 to 29 are
her ponytail, 30 whatever she uses; all six hang on the root and are placed frame by frame. Everything built stays in the local cooked assets.
"""
import json
import struct
import sys

import numpy as np
from PIL import Image
from work_paths import WORKSPACE

WORK = str(WORKSPACE / 'shantae')
sys.path.append(WORK + '/tools')
import hsd
import melee
import mesh as melee_mesh
from objview import load as load_obj

from build_gex_model import GAME, HI_TREE, STATE, aim, euler, half, keep, near, parents, stream_end, world_tree      # noqa: F401
from install_pichu import write_chain
from robert_costumes import color, load_list

UNIT = 640.0                    # of the model's own
MELEE = 44.8                    # model units for one of Melee's: her body is as tall in both
FALCON, JOINTS = 25, 32
HOLD = JOINTS
TAIL, TAILS, PROP = 25, 5, 30
SEAM, SLOTS = 14, 64
PROPS = ('sword', 'elephant', 'cannon', 'pillow', 'clouds')     # FTSHANTAE_PROP_* in ftremixshantae.c, from 1
COSTUMES = 5
FACES = ('Face1', 'Face2', 'Face3', 'FaceDead')
# The file starts with offsets: her 32 joint lists, five props, then a texture load for each costume and face.
HEADER = JOINTS + len(PROPS) + COSTUMES * len(FACES)

# Pivots in the model's own space. It faces +z, so +x is her left.
P = {'hip': (0, .50, 0), 'neck': (0, .745, -.005), 'head': (0, .775, -.01),
     'shoulder': (.06, .726, -.012), 'elbow': (.207, .727, -.01), 'wrist': (.343, .727, -.007),
     'thigh': (.073, .462, -.008), 'knee': (.075, .285, -.012), 'ankle': (.085, .10, -.01)}
P = {k: np.array(v, float) for k, v in P.items()}
other = lambda v: v * (-1, 1, 1)
PIVOT = {1: P['hip'], 2: P['hip'], 3: P['shoulder'], 4: P['shoulder'], 5: P['elbow'], 6: P['wrist'], 7: P['neck'], 8: P['head'],
         9: other(P['shoulder']), 10: other(P['shoulder']), 11: other(P['elbow']), 12: other(P['wrist']),
         15: P['thigh'], 16: P['thigh'], 17: P['knee'], 18: P['ankle'], 19: P['ankle'],
         20: other(P['thigh']), 21: other(P['thigh']), 22: other(P['knee']), 23: other(P['ankle']), 24: other(P['ankle'])}
BONE = {1: 4, 2: 67, 4: 72, 5: 73, 6: 76, 7: 88, 8: 89, 10: 100, 11: 101, 12: 104, 16: 6, 17: 7, 19: 9, 21: 12, 22: 13, 24: 15}
MESH = {'Mesh1': 4, 'Mesh20': 5, 'Mesh2': 6, 'Mesh7': 10, 'Mesh11': 11, 'Mesh3': 12, 'Mesh5': 7, 'Mesh4': 2, 'Mesh6': 2, 'Mesh9': 1, 'Mesh12': 16, 'Mesh19': 17,
        'Mesh21': 19, 'Mesh8': 21, 'Mesh10': 22, 'Mesh18': 24, 'Mesh13': 8, 'Mesh14': 8, 'Mesh16': 8, 'Mesh17': 8, 'Mesh15': 'hair'}
HEAD_SCALE = 10.4               # Melee units for one of the model's, on her head, which is larger here


class Melee:
    dat, bones = melee.skeleton()
    fighter, root = hsd.fighter()
    actions = hsd.actions(fighter, root)
    rest = melee.world(bones)
    loaded = {}

    @classmethod
    def anim(cls, n):
        if n not in cls.loaded:
            _, at, size, _, _ = cls.actions[n]
            cls.loaded[n] = melee.Anim(at, size)
        return cls.loaded[n]


def _hair_vertices():
    """Melee's ponytail at rest: points and the bones that move them."""
    out = []
    for num, ji, _, tris in melee_mesh.parts(Melee.dat, Melee.bones):
        if num == 32:
            R, T = Melee.rest
            for t in tris:
                for pos, uv, w, env in t:
                    q = R[w[0][0]] @ pos + T[w[0][0]] if len(w) == 1 else pos
                    out.append((q, w))
    return out


class Rig:
    def __init__(self, model):
        self.base = world_tree(model)
        self.depth = [b[0] for b in self.base] + [1] * (JOINTS - FALCON)
        self.parent = parents(self.depth)
        off = [b[1].copy() for b in self.base] + [np.zeros(3)] * (JOINTS - FALCON)
        u = lambda a, b: (PIVOT[b] - PIVOT[a]) * UNIT
        length = lambda a, b: float(np.linalg.norm(u(a, b)))
        off[0] = np.array([0, PIVOT[1][1] * UNIT, 0])
        off[3], off[9] = u(2, 4), u(2, 10)
        off[7], off[8] = u(2, 7), np.array([0, length(7, 8), 0])
        off[15], off[20] = u(1, 16), u(1, 21)
        off[14] = off[15] * 0.6
        off[5], off[6] = np.array([length(4, 5), 0, 0]), np.array([length(5, 6), 0, 0])
        off[11], off[12] = np.array([length(10, 11), 0, 0]), np.array([length(11, 12), 0, 0])
        off[17], off[18] = np.array([length(16, 17), 0, 0]), np.array([length(17, 19), 0, 0])
        off[22], off[23] = np.array([length(21, 22), 0, 0]), np.array([length(22, 24), 0, 0])
        self.offset = off
        self.local = [b[2] for b in self.base] + [np.eye(3)] * (JOINTS - FALCON)
        self.R, self.T = self.place(self.local, off[0])
        turn = {j: np.eye(3) for j in range(JOINTS)}
        for j, to in ((4, 5), (5, 6), (10, 11), (11, 12), (16, 17), (17, 18), (21, 22), (22, 23)):
            turn[j] = aim(PIVOT[to] - PIVOT[j], self.T[to] - self.T[j])
        turn[6], turn[12] = turn[5], turn[11]
        self.turn = turn
        self.bind = {j: self.R[j].T @ turn[j] for j in range(FALCON)}
        self._read_model()
        self._cut_hair()

    def place(self, local, root, offset=None):
        R, T = [], []
        for j in range(JOINTS):
            p, o = self.parent[j], (offset or self.offset)[j]
            if p is None:
                R.append(local[j]); T.append(np.array(root, float))
            else:
                R.append(R[p] @ local[j]); T.append(R[p] @ o + T[p])
        return R, T

    def scales(self):
        out = [(1.0, float(self.offset[0][1] / 444.7), 1.0)]
        for j in range(1, JOINTS):
            out.append((1.0,) * 3 if j >= FALCON else tuple(float(a / b) if abs(b) > 1 else 1.0 for a, b in zip(self.offset[j], self.base[j][1])))
        return out

    # ---- the model ----

    def _read_model(self):
        V, T, F = load_obj()
        self.V = np.array(V, float)
        self.owner, self.tris = {}, []
        for material, group, corners in F:
            vs = tuple(c[0] for c in corners)
            for v in vs:
                self.owner[v] = MESH[group]
            if material == 'Earrings':
                continue
            uv = [(T[t][0] * 32, (1 - T[t][1]) * 32) for _, t in corners]
            uv = [(a, b) for a, b in uv]
            for k in (0, 1):
                low = np.floor(min(q[k] for q in uv) / 32) * 32
                uv = [tuple(q[i] - (low if i == k else 0) for i in (0, 1)) for q in uv]
            uv = [tuple(min(31.4, max(0.6, x)) for x in q) for q in uv]
            top = group == 'Mesh6' and uv[0][0] < 16 and 8 <= np.mean([q[1] for q in uv]) < 16 and np.mean([q[0] for q in uv]) < 8
            self.tris.append((vs, uv, 'face' if material == 'Face1' else 'top' if top else 'palette'))
        self._rings()

    def _rings(self):
        """Her earrings are pictures of rings on the model; here they are rings. And the jewel on her chest."""
        def add(points, tris, joint):
            base = len(self.V)
            self.V = np.vstack([self.V, points])
            for i in range(len(points)):
                self.owner[base + i] = joint
            self.tris += [(tuple(base + i for i in t), None, 'gold') for t in tris]
        n = 7
        for side in (1, -1):
            a = np.arange(n) * 2 * np.pi / n
            c = np.array([.130 * side, .801, -.063])
            ring = [c + (x * side, r * np.cos(t), r * np.sin(t)) for r, x in ((.056, 0), (.036, .012), (.036, -.012)) for t in a]
            out = []
            for i in range(n):
                k = (i + 1) % n
                for q in ((i, k, n + k, n + i), (k, i, 2 * n + i, 2 * n + k), (n + i, n + k, 2 * n + k, 2 * n + i)):
                    q = q if side == 1 else q[::-1]
                    out += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
            add(np.array(ring), out, 8)
        add(np.array([(0, .641, .1), (-.01, .631, .1), (0, .621, .1), (.01, .631, .1)]), [(0, 1, 2), (0, 2, 3)], 2)

    def _cut_hair(self):
        """Her ponytail in five pieces along its length, and which of Melee's bones carry each corner."""
        ids = sorted(v for v, o in self.owner.items() if o == 'hair')
        soft = _hair_vertices()
        q = np.array([s[0] for s in soft])
        lo, hi = q.min(0), q.max(0)
        p = self.V[ids]
        a, b = p.min(0), p.max(0)
        self.hair_ids, self.hair_rest = ids, p
        guess = np.stack([(p[:, 0]) * 11.5, lo[1] + (p[:, 1] - a[1]) / (b[1] - a[1]) * (hi[1] - lo[1]), lo[2] + (p[:, 2] - a[2]) / (b[2] - a[2]) * (np.percentile(q[:, 2], 80) - lo[2])], 1)
        self.hair_weights = []
        for g in guess:
            d = np.linalg.norm((q - g) * (.6, 1, .6), axis=1)
            total = {}
            for i in np.argsort(d)[:4]:
                for bone, w in soft[i][1]:
                    total[bone] = total.get(bone, 0) + w / (d[i] + .3)
            s = sum(total.values())
            self.hair_weights.append({k: v / s for k, v in total.items()})
        cuts = np.linspace(b[1], a[1], TAILS + 1)[1:-1]
        self.hair_piece = np.array([int(sum(v[1] < c - 1e-6 for c in cuts)) for v in p])
        # The triangles tie the pieces together; each piece moves as its own corners and their neighbours do.
        near_to = {i: {i} for i in range(TAILS)}
        self.hair_sets = []
        index = {v: i for i, v in enumerate(ids)}
        for k in range(TAILS):
            own = set(np.nonzero(self.hair_piece == k)[0])
            for vs, _, _ in self.tris:
                t = [index[v] for v in vs if v in index]
                if own & set(t):
                    own_more = own | set(t)
                    near_to[k] = near_to.get(k, set()) | own_more
            self.hair_sets.append(sorted(near_to[k] | own) if len(own) < 4 else sorted(own))
        self.hair_origin = [p[self.hair_piece == k].mean(0) if (self.hair_piece == k).any() else p.mean(0) for k in range(TAILS)]
        for i, v in enumerate(ids):
            self.owner[v] = TAIL + int(self.hair_piece[i])

    def corner(self, joint, v):
        """A corner of the model in a joint's space."""
        if joint >= TAIL:
            return (self.V[v] - self.hair_origin[joint - TAIL]) * UNIT
        return self.bind[joint] @ (self.V[v] - PIVOT[joint]) * UNIT

    def spin(self, joint):
        return np.eye(3) if joint >= TAIL else self.bind[joint]

    # ---- poses ----

    def pose(self, act, t, prop=None, travel=False, stretch=1.0):
        """Her joints at a frame of one of the mod's animations: world turns and places, and how far she has gone."""
        anim = Melee.anim(act)
        R, T = melee.world(Melee.bones, anim, t)
        R0, T0 = Melee.rest
        gone = T[1] * ((0, 1, 1) if travel == 'ledge' else (0, 0, 1))
        if travel:
            T = [x - gone for x in T]
        delta = {j: R[b] @ R0[b].T for j, b in BONE.items()}
        delta[2] = R[67] @ R0[67].T
        world = [None] * JOINTS
        for j in range(FALCON):
            p = self.parent[j]
            world[j] = (delta[j] @ self.turn[j].T @ self.R[j]) if j in delta else (np.eye(3) if p is None else world[p]) @ self.local[j]
        leg = (PIVOT[16][1] - PIVOT[19][1]) * UNIT / (T0[6][1] - T0[9][1])
        root = np.array([T[4][0] * MELEE, PIVOT[1][1] * UNIT + (T[4][1] - T0[4][1]) * (leg if T[4][1] < T0[4][1] else MELEE), (T[4][2] - T0[4][2]) * MELEE])
        local = [world[j] if self.parent[j] is None else world[self.parent[j]].T @ world[j] for j in range(FALCON)] + [np.eye(3)] * (JOINTS - FALCON)
        W, X = self.place(local, root)
        # Her feet touch the ground when Melee's do.
        sole = lambda ankle, turn, h, z: min((ankle + turn @ np.array([0, -h, k]))[1] for k in (-z * .6, z))
        low = min(sole(T[b], R[b] @ R0[b].T, .85, 1.3) for b in (9, 15))
        mine = min(sole(X[j], delta[j], PIVOT[19][1] * UNIT, .045 * UNIT) for j in (19, 24))
        want = low * MELEE - mine
        w = 0.0 if travel == 'ledge' and gone[1] < -0.05 else max(0.0, min(1.0, (5 - low) / 3))
        X = [x + (0, want * w, 0) for x in X]
        root = root + (0, want * w, 0)
        # The ponytail, on her own head.
        hr, ht, hr0, ht0 = R[89], T[89], R0[89], T0[89]
        head_r, head_t = delta[8], X[8]
        moved = []
        s = HEAD_SCALE
        moves = {b: (R[b] @ R0[b].T, T[b] - R[b] @ R0[b].T @ T0[b]) for w_ in self.hair_weights for b in w_}
        for v, ws in zip(self.hair_rest, self.hair_weights):
            q = (v - PIVOT[8]) * s + ht0
            q = sum(k * (moves[b][0] @ q + moves[b][1]) for b, k in ws.items())
            q = hr0 @ (hr.T @ (q - ht)) / s          # against her head
            if stretch != 1.0:
                knot = np.array([0, .24, -.19])
                q = knot + (q - knot) * stretch
            moved.append(head_r @ q * UNIT + head_t)
        moved = np.array(moved)
        for k in range(TAILS):
            ids = self.hair_sets[k]
            a, b = self.hair_rest[ids] * UNIT, moved[ids]
            ca, cb = a.mean(0), b.mean(0)
            u, _, vt = np.linalg.svd((a - ca).T @ (b - cb))
            d = np.diag([1, 1, np.sign(np.linalg.det(vt.T @ u.T)) or 1])
            r = vt.T @ d @ u.T
            W[TAIL + k], X[TAIL + k] = r, r @ (self.hair_origin[k] * UNIT - ca) + cb
        if prop:
            b = PROP_DATA[prop]['bone']
            W[PROP] = R[b]
            X[PROP] = X[12] + (T[b] - T[104]) * MELEE if b == 113 else T[b] * MELEE
        else:
            W[PROP], X[PROP] = np.eye(3), root.copy()
        throw = (T[116] - (T[1] * (0, 0, 1) if not travel else 0)) * MELEE
        return W, X, gone * MELEE, throw, R[116]


PROP_DATA = json.load(open(WORK + '/props.json'))


# ---- animations ----

def track(rows, times, flags, slack, end):
    words = [10 << 11 | 0b1110111 << 1, *rows[0]]
    start = len(words)
    pick = lambda r: [v for v, k in zip(r, (1, 2, 4, 16, 32, 64)) if flags & k]
    if all(r == rows[0] for r in rows):
        words += [1 << 11 | 1, times[-1]]
    else:
        last = 0
        for i in keep(rows, times, slack)[1:]:
            words += [2 << 11 | flags << 1 | 1, times[i] - times[last], *pick(rows[i])]
            last = i
    if end == 'loop':
        words.append(13 << 11)
        words.append(-(len(words) - start) * 2 & 0xFFFF)
    else:
        words.append(0)
    return struct.pack(f'>{len(words)}H', *(w & 0xFFFF for w in words))


def follow(rig, W, X):
    """The ponytail as it hangs when she stands, against the head of another pose of the first 25 joints."""
    A, B, *_ = rig.pose(38, 0)
    turn = W[8] @ A[8].T
    for j in range(TAIL, TAIL + TAILS):
        W[j], X[j] = turn @ A[j], turn @ (B[j] - B[8]) + X[8]
    W[PROP], X[PROP], W[31], X[31] = np.eye(3), X[0].copy(), np.eye(3), X[0].copy()


def write_animation(rig, poses, times, end, travel=None, hold=None):
    """`poses` are Rig.pose()s, `travel` her own way (x, y, z) for the joint the game moves her by. `hold` places whoever she has grabbed: rows of (turn matrix, place)."""
    scale, lead, streams = rig.scales(), int(travel is not None), []
    if travel is not None:
        rows = [(0, 0, 0, 0, half(y * 4), half(z * 4)) for _, y, z in travel]
        streams.append((0, track(rows, times, 0b1100000, (1, 1, 1, 1, 6, 6), 'end')))
    for j in range(JOINTS):
        p, rows, last = rig.parent[j], [], np.zeros(3)
        for W, X, *_ in poses:
            up = np.eye(3) if p is None else W[p]
            last = near(euler(up.T @ W[j]), last)
            place = X[0] if p is None else up.T @ (X[j] - X[p]) if j >= FALCON else rig.base[j][1]
            place = [place[k] / scale[0][k] for k in range(3)] if j == 0 else place
            rows.append([half(v * 512) for v in last] + [half(v * 4) for v in place])
        moves = j == 0 or j >= FALCON
        streams.append((j + lead, track(rows, times, 0b1110111 if moves else 0b111, (9, 9, 9, 14, 14, 14), end)))
    if hold is not None:
        rows, last = [], np.zeros(3)
        for (r, x), (W, X, *_) in zip(hold, poses):
            last = near(euler(W[0].T @ r), last)
            rows.append([half(v * 512) for v in last] + [half(v * 4) for v in W[0].T @ (x - X[0])])
        streams.append((HOLD + lead, track(rows, times, 0b1110111, (9, 9, 9, 14, 14, 14), 'end')))
    out, slots = bytearray((JOINTS + lead + int(hold is not None)) * 4), []
    for slot, stream in streams:
        slots.append((slot, len(out) // 4))
        out += stream + bytes(-len(stream) % 4)
    slots.sort()
    write_chain(out, slots)
    return bytes(out), slots[0][0], 0xFFFF, []


# ---- pictures and lists ----

SKIN, HAIR, RED, GOLD, DARK_GOLD, BLACK, CHOKER = (223, 184, 119), (147, 70, 181), (239, 1, 1), (255, 249, 16), (193, 173, 22), (0, 0, 7), (71, 39, 112)
# Hair, skin, trousers, top, metal, cloth and brows, ribbon: the mod's five, as bright as the first one is on this model.
LOOKS = (
    dict(hair=HAIR, skin=SKIN, legs=RED, top=RED, gold=GOLD, choker=CHOKER, black=BLACK),
    dict(hair=(246, 10, 41), skin=(205, 204, 226), legs=(82, 46, 118), top=(82, 46, 118), gold=(222, 220, 224), choker=(82, 46, 118), black=(4, 10, 8)),
    dict(hair=(255, 205, 16), skin=(246, 184, 128), legs=(240, 238, 246), top=(232, 44, 190), gold=(96, 220, 238), choker=(82, 46, 118), black=(168, 168, 176)),
    dict(hair=(58, 142, 62), skin=(140, 222, 166), legs=(82, 80, 118), top=(128, 50, 204), gold=(240, 228, 90), choker=(52, 50, 72), black=(8, 12, 8)),
    dict(hair=HAIR, skin=SKIN, legs=(250, 132, 8), top=(255, 150, 24), gold=GOLD, choker=CHOKER, black=(6, 2, 28)),
)


def recolour(c, look, top=False):
    """One of the model's colours in another costume."""
    if look is LOOKS[0]:
        return c
    c = np.array(c[:3], float)
    names = (('skin', SKIN), ('hair', HAIR), ('legs', RED), ('gold', GOLD), ('gold', DARK_GOLD), ('choker', CHOKER))
    name, ref = min(names, key=lambda n: np.linalg.norm(c / (c.max() + 1) - np.array(n[1]) / (max(n[1]) + 1)))
    if c.max() < 40:
        return look['black']
    if c.max() - c.min() < 26:
        return tuple(int(v) for v in c)
    new = look['top' if top else name]
    shade = c.max() / max(SKIN if name == 'skin' else GOLD if name == 'gold' else ref)
    return tuple(int(min(255, v * shade)) for v in new)


def flats():
    out = []
    for p in PROPS:
        for m in PROP_DATA[p]['meshes']:
            for c in m['c']:
                if tuple(c) not in out:
                    out.append(tuple(c))
    return out + [CLOUD_BLUE, EYE_BLUE]


CLOUD_BLUE, EYE_BLUE = (150, 226, 255), (30, 120, 200)
FLATS = flats()
TOP_CELL, GOLD_CELL = (2.0, 50.0), (10.0, 50.0)


def cell(c):
    i = FLATS.index(tuple(c))
    return (i % 16 * 4 + 2.0, 34 + i // 16 * 4.0)


def pictures():
    """Index pictures for the four faces and a palette for each costume: 64x64, her palette left, the face right, flat colours below."""
    palette = Image.open(WORK + '/n64/Palette.png').convert('RGB')
    faces = [Image.open(f'{WORK}/n64/{f}.png').convert('RGB') for f in FACES]
    strip = Image.new('RGB', (128, 32))
    for i, f in enumerate(faces):
        strip.paste(f, (i * 32, 0))
    strip = strip.quantize(190, dither=Image.Dither.NONE)
    keys, sheets = {}, []
    index = lambda *key: keys.setdefault(key, len(keys))
    pal = strip.getpalette()
    for f in range(len(faces)):
        out = np.zeros((64, 64), np.uint8)
        for y in range(32):
            for x in range(32):
                out[y, x] = index('her', palette.getpixel((x, y)))
                k = strip.getpixel((x + f * 32, y))
                out[y, x + 32] = index('her', tuple(pal[k * 3:k * 3 + 3]))
        for i, c in enumerate(FLATS):
            y, x = 32 + i // 16 * 4, i % 16 * 4
            out[y:y + 4, x:x + 4] = index('prop', c)
        out[48:52, 0:8] = index('top', RED)
        out[48:52, 8:16] = index('her', GOLD)
        sheets.append(out)
    if len(keys) > 256:
        raise SystemExit(f'{len(keys)} colours')
    tables = [[c if kind == 'prop' else recolour(c, look, kind == 'top') for kind, c in keys] for look in LOOKS]
    return sheets, tables


def sheet_image(sheets, tables, costume, face=0):
    t = np.array(tables[costume] + [(0, 0, 0)] * (256 - len(tables[costume])), np.uint8)
    return Image.fromarray(t[sheets[face]]).convert('RGBA')


def mapped(rig):
    """Her triangles with places in the picture."""
    out = []
    for vs, uv, kind in rig.tris:
        if kind == 'face':
            uv = [(u + 32, v) for u, v in uv]
        elif kind in ('top', 'gold'):
            uv = [TOP_CELL if kind == 'top' else GOLD_CELL] * 3
        out.append((vs, tuple(tuple(float(x) for x in q) for q in uv)))
    return out


def prop_tris(name):
    """A prop's corners and triangles, in model units around its joint."""
    points, tris = [], []
    for m in PROP_DATA[name]['meshes']:
        base = len(points)
        points += [np.array(v) * MELEE for v in m['v']]
        for f, c in zip(m['f'], m['c']):
            f = tuple(base + i for i in f[::-1])        # Melee winds its triangles the other way
            if name == 'clouds':
                n = np.cross(points[f[1]] - points[f[0]], points[f[2]] - points[f[0]])
                if n[1] < -0.25 * np.linalg.norm(n):
                    c = CLOUD_BLUE
            tris.append((f, cell(c)))
        if m['parts'] == [13]:      # the elephant's eyes: something to look with
            v = np.array(m['v']) * MELEE
            middle = (v[:, 0].min() + v[:, 0].max()) / 2
            eyes = [v[v[:, 0] > middle], v[v[:, 0] <= middle]]
            across = eyes[0].mean(0) - eyes[1].mean(0)
            across /= np.linalg.norm(across)
            for side, q in zip((1, -1), eyes):
                c = q.mean(0)
                out = np.cross(across, (0, 1, 0)) + across * side * .5
                out /= np.linalg.norm(out)
                right, up = np.cross((0, 1, 0), out), np.array([0, 1.0, 0])
                for size, colour, lift in ((26, EYE_BLUE, 20), (13, (20, 16, 24), 26)):
                    b = len(points)
                    points += [c + out * lift + (right * a + up * d * 1.4) * size for a, d in ((1, 0), (0, 1), (-1, 0), (0, -1))]
                    tris += [((b, b + 1, b + 2), cell(colour)), ((b, b + 2, b + 3), cell(colour))]
    return points, tris


def pack_vertex(p, n, c):
    n = n / (np.linalg.norm(n) or 1)
    return struct.pack('>hhhHhhbbbB', *(int(round(q)) for q in p), 0, round(c[0] * 32), round(c[1] * 32), *(int(round(127 * q)) for q in n), 255)


def triangles(words, rows):
    for i in range(0, len(rows), 2):
        a, *b = (t[0] * 2 << 16 | t[1] * 2 << 8 | t[2] * 2 for t in rows[i:i + 2])
        words.append((0x06000000 | a, b[0]) if b else (0x05000000 | a, 0))


def finish(data, words, pointers):
    words += [(0xE7000000, 0), (0xDF000000, 0)]
    data += bytes(-len(data) % 8)
    at = len(data)
    for w in words:
        data += struct.pack('>II', *w)
    return at, [((at + rel) // 4, target // 4) for rel, target in pointers]


def prop_list(data, name):
    points, tris = prop_tris(name)
    normal = {}
    for f, c in tris:
        n = np.cross(points[f[1]] - points[f[0]], points[f[2]] - points[f[0]])
        for v in f:
            normal[v, c] = normal.get((v, c), 0) + n
    words, pointers, todo = list(STATE), [], [[(v, c) for v in f] for f, c in tris]
    while todo:
        batch, rows = [], []
        while todo:
            need = [len({k for k in t if k not in batch}) for t in todo]
            i = int(np.argmin(need))
            if len(batch) + need[i] > 32:
                break
            t = todo.pop(i)
            batch += [k for k in dict.fromkeys(t) if k not in batch]
            rows.append([batch.index(k) for k in t])
        pointers.append((len(words) * 8 + 4, len(data)))
        words.append((0x01000000 | len(batch) << 12 | len(batch) << 1, 0))
        for v, c in batch:
            data += pack_vertex(points[v], normal[v, c], c)
        triangles(words, rows)
    return (*finish(data, words, pointers), len(tris))


def body_lists(data, rig, tris):
    """Her joints' lists. A triangle between two pieces of hair belongs to the later one; the earlier leaves its corners in the vertex buffer."""
    parts, normal, use = {}, {}, {}
    own = rig.owner
    for t in tris:
        parts.setdefault(max(own[v] for v in t[0]), []).append(t)
        n = np.cross(rig.V[t[0][1]] - rig.V[t[0][0]], rig.V[t[0][2]] - rig.V[t[0][0]])
        for v in t[0]:
            normal[v] = normal.get(v, 0) + n
    for j, ts in parts.items():
        for vs, uv in ts:
            for k in zip(vs, uv):
                if own[k[0]] != j:
                    use[k] = max(use.get(k, 0), j)
    leave, slot, free, busy = {}, {}, set(range(SEAM, SLOTS)), []
    for j in sorted({own[v] for v, _ in use}):
        for k, last in list(busy):
            if last < j:
                free.add(slot[k])
                busy.remove((k, last))
        for k in sorted(k for k in use if own[k[0]] == j):
            slot[k] = min(free)
            free.remove(slot[k])
            busy.append((k, use[k]))
            leave.setdefault(j, []).append(k)
    lists, slots = {}, []
    for j in sorted({*parts, *leave}):
        words, pointers = list(STATE), []

        def load(first, keys):
            pointers.append((len(words) * 8 + 4, len(data)))
            words.append((0x01000000 | len(keys) << 12 | first + len(keys) << 1, 0))
            for v, c in keys:
                data.extend(pack_vertex(rig.corner(j, v), rig.spin(j) @ normal[v], c))
        kept = sorted(leave.get(j, []), key=lambda k: slot[k])
        while kept:
            run = [kept.pop(0)]
            while kept and slot[kept[0]] == slot[run[-1]] + 1 and len(run) < 32:
                run.append(kept.pop(0))
            load(slot[run[0]], run)
        room, todo = (SEAM if slot and j >= TAIL else 32), list(parts.get(j, []))
        while todo:
            batch, rows = [], []
            while todo:
                need = [len({k for k in zip(*t) if k not in slot and k not in batch}) for t in todo]
                i = int(np.argmin(need))
                if len(batch) + need[i] > room:
                    break
                t = todo.pop(i)
                keys = list(zip(*t))
                batch += [k for k in dict.fromkeys(keys) if k not in slot and k not in batch]
                rows.append([slot[k] if k in slot else batch.index(k) for k in keys])
            if batch:
                load(0, batch)
            triangles(words, rows)
        lists[j], more = finish(data, words, pointers)
        slots += more
    return lists, slots


def build_geometry(rig):
    data, slots = bytearray(HEADER * 4), []
    data += bytes(-len(data) % 8)
    tris = mapped(rig)
    lists, slots = body_lists(data, rig, tris)
    header, count = [lists.get(j, 0) for j in range(JOINTS)], []
    for p in PROPS:
        at, more, n = prop_list(data, p)
        header.append(at)
        slots += more
        count.append(n)
    sheets, tables = pictures()
    pics, luts = [], []
    for s in sheets:
        data += bytes(-len(data) % 8)
        pics.append(len(data))
        data += s.tobytes()
    for t in tables:
        luts.append(len(data))
        data += struct.pack('>256H', *[color(c) for c in t], *([1] * (256 - len(t))))
    for lut in luts:
        for pic in pics:
            dl, pal_ptr, tex_ptr = load_list()
            header.append(len(data))
            slots += [((len(data) + pal_ptr) // 4, lut // 4), ((len(data) + tex_ptr) // 4, pic // 4)]
            data += dl
    struct.pack_into(f'>{HEADER}I', data, 0, *header)
    print(f'Shantae: {len(tris)} triangles, props {dict(zip(PROPS, count))}, file {len(data)}')
    if len(data) > 0x3FFFC:
        raise SystemExit(f'{len(data)} byte geometry file')
    slots.sort()
    write_chain(data, slots)
    return (bytes(data), slots[0][0], 0xFFFF, []), sheets, tables


def rest_places(rig):
    """The extra joints' places against the root, standing: for the tree, and for the shield poses, which do not move them."""
    W, X, *_ = rig.pose(38, 0)
    return [(euler(W[0].T @ W[j]), W[0].T @ (X[j] - X[0])) for j in range(FALCON, JOINTS)]


def build_tree(rig):
    out, extra = bytearray(), rest_places(rig)
    for j in range(JOINTS):
        rot, off = (rig.base[j][3], rig.offset[j]) if j < FALCON else extra[j - FALCON]
        out += struct.pack('>iI9f', rig.depth[j], 0, *map(float, off), *map(float, rot), 1, 1, 1)
    return bytes(out + struct.pack('>i', 18) + bytes(40))


# ---- a look at it all ----

def scene(rig, tris, W, X, prop=None):
    """Triangles for a render: points and picture places."""
    out = []
    if prop != 'elephant':
        at = {}
        for vs, uv in tris:
            q = []
            for v in vs:
                if v not in at:
                    j = rig.owner[v]
                    at[v] = W[j] @ rig.corner(j, v) + X[j]
                q.append(at[v])
            out.append((q, uv))
    if prop:
        points, ts = prop_tris(prop)
        out += [([W[PROP] @ points[v] + X[PROP] for v in f], (c,) * 3) for f, c in ts]
    return out


def draw(tris, sheet, size, yaw, centre, half_height, ss=2):
    import drawp
    img, w, h = np.asarray(sheet.convert('RGBA')), size[0], size[1]
    side = max(w, h)
    t = [((0, 0, 0), img, q, [(u / 64, v / 64) for u, v in uv]) for q, uv in tris if visible(q, yaw)]
    cx = centre[0] * np.cos(yaw) + centre[2] * np.sin(yaw)
    out = drawp.shade(t, side, h / 2 / half_height, centre[1], yaw, cx, ss)
    return out.crop(((side - w) // 2, (side - h) // 2, (side - w) // 2 + w, (side - h) // 2 + h))


def visible(q, yaw):
    n = np.cross(q[1] - q[0], q[2] - q[0])
    return -n[0] * np.sin(yaw) + n[2] * np.cos(yaw) > 0


def falcon_model():
    from pathlib import Path
    from install_pichu import payload
    pak = (Path(__file__).resolve().parents[1] / 'assets' / 'reloc.pak').read_bytes()
    return payload(pak, 0x14C)


if __name__ == '__main__':
    from multiprocessing import get_context
    rig = Rig(falcon_model()[0])
    _, sheets, tables = build_geometry(rig)
    tris = mapped(rig)
    print('height', max((rig.V[:, 1])) * UNIT, 'pieces of hair', [int((rig.hair_piece == k).sum()) for k in range(TAILS)])
    J = [(2, None, (0,)), (52, 'sword', (12, 60)), (55, 'pillow', (12, 30)), (67, 'elephant', (3,)), (72, 'sword', (10, 40)), (70, 'sword', (6,)), (303, 'cannon', (20, 45)), (308, 'clouds', (4,)), (248, 'pillow', (30, 45)),
         (46, None, (4, 6)), (69, None, (9, 13)), (59, None, (6,)), (295, None, (20, 25)), (239, None, (20, 70)), (38, None, (1,)), (58, None, (8,)), (62, None, (12,)), (66, None, (6, 12)), (68, None, (8,)), (13, None, (3, 9)), (31, None, (0,)), (205, None, (10,))]
    jobs = [(a, p, t) for a, p, ts in J for t in ts]

    def one(job):
        a, p, t = job
        W, X, *_ = rig.pose(a, t, p, travel=True, stretch=1.35 if a in (46, 69, 59) else 1)
        return draw(scene(rig, tris, W, X, p), sheet_image(sheets, tables, 0), (200, 200), 1.35, (0, 400, 0), 720)
    sheet = Image.new('RGB', (1600, 200 * -(-len(jobs) // 8)))
    with get_context('fork').Pool(6) as pool:
        for i, im in enumerate(pool.imap(one, jobs)):
            sheet.paste(im, (i % 8 * 200, i // 8 * 200))
    sheet.save(sys.argv[1])
    W, X, *_ = rig.pose(2, 0)
    sheet = Image.new('RGB', (5 * 240, 760))
    for c in range(COSTUMES):
        for r, (yaw, face) in enumerate(((.4, c % 4), (2.6, 0))):
            sheet.paste(draw(scene(rig, tris, W, X), sheet_image(sheets, tables, c, face), (240, 380), yaw, (0, 400, 0), 460), (c * 240, r * 380))
    sheet.save(sys.argv[2])
