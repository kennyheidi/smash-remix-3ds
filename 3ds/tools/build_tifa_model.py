"""Build Tifa's display lists on Captain Falcon's 26 joints, with her own proportions.

The mesh and faces come from the user's Tifa folder. Falcon's animations place her joints through the fighter
attributes' translate scales (SCALES here), so his files are shared. Everything built stays in the local cooked assets.

Joint lists load no texture: the geometry file holds one load list per costume and face at
LOADS + (costume * FACES + face) * LOAD_STRIDE, which ftDisplayMainTifaSkin runs before the joints are drawn.
"""
import math
import struct
import sys

from PIL import Image
from work_paths import WORKSPACE

sys.path.insert(0, str(WORKSPACE / 'tifa'))
from dae import SRC, load

from build_robert_model import (HI_TREE, LO_TREE, apply_row, combine_modulate, cross, extern_slots, geometry_mode_lit, invert_row,
                                local_normal, mul_row, norm, reloc_slots, rot_row, rotate_onto, sub, write_chain)
from robert_costumes import color, load_list

UNIT = 33.1             # model units per dae unit: her hips land on Falcon's
DEPTH = -12.0
JOINTS = 26
# Scale of each joint's offset against Falcon's (tree index; the attributes count four higher).
SCALES = {3: (1.264, 2.056, 0.72), 9: (1.264, 2.056, 0.72), 5: (0.827, 1, 1), 11: (0.827, 1, 1), 6: (1.376, 1, 1), 12: (1.376, 1, 1),
          7: (1, 1.93, 0.45), 15: (1.42, 1, 0.9), 20: (1.42, 1, 0.9)}
PART_JOINT = {
    'aagdMesh': 1, 'aagfMesh': 2, 'aahbMesh': 8, 'aaiaMesh': 8,
    'aaicMesh': 4, 'aaieMesh': 5, 'aajaMesh': 5, 'aajcMesh': 6, 'aajeMesh': 10, 'abaaMesh': 11, 'abacMesh': 12,
    'abaeMesh': 16, 'abbaMesh': 17, 'abbcMesh': 19, 'abbeMesh': 21, 'abcaMesh': 22, 'abccMesh': 24,
}
# Her straight limbs, turned onto Falcon's resting ones: dae x and height of the two ends, joints they belong to.
ARM = {4: ((3.79, 19.0), (3.82, 15.95), 4, 5), 5: ((3.82, 15.95), (3.86, 11.54), 5, 6), 6: ((3.82, 15.95), (3.86, 11.54), 5, 6)}
HIP_Y, KNEE_Y = 11.1345, 7.2194

# Costume colours by role: the dae colour and part give the role.
ROLES = ('skin', 'skin2', 'hair', 'tie', 'top', 'strap', 'belt', 'skirt', 'sleeve', 'glove', 'sock', 'boot', 'guard',
         'waist', 'cuff', 'neck', 'charm', 'hole', 'instep', 'earring')     # these only differ on the dress
# The first 16 have a block of their own in the texture; charm, hole, instep and earring are in pattern().
COSTUMES = (
    # her own colours
    dict(skin=(248, 190, 167), skin2=(248, 167, 135), hair=(64, 40, 26), tie=(96, 0, 0), top=(224, 224, 224), strap=(51, 51, 51),
         belt=(84, 84, 84), skirt=(34, 34, 38), sleeve=(40, 32, 30), glove=(112, 8, 8), sock=(20, 20, 24), boot=(112, 8, 8), guard=(80, 80, 88)),
    # Advent Children: all black
    dict(hair=(38, 28, 24), tie=(190, 60, 90), top=(38, 38, 44), strap=(60, 60, 66), belt=(70, 66, 66), skirt=(24, 24, 28),
         sleeve=(28, 28, 32), glove=(30, 30, 34), sock=(30, 30, 34), boot=(46, 42, 42)),
    # red team
    dict(hair=(52, 26, 20), tie=(240, 240, 240), top=(200, 34, 34), strap=(60, 16, 16), belt=(90, 30, 30), skirt=(52, 14, 16),
         sleeve=(36, 24, 24), glove=(230, 226, 220), sock=(30, 20, 20), boot=(190, 186, 180)),
    # blue team: Cloud's uniform
    dict(hair=(214, 178, 84), tie=(60, 80, 150), top=(58, 70, 140), strap=(30, 34, 60), belt=(110, 80, 50), skirt=(34, 40, 84),
         sleeve=(36, 40, 70), glove=(98, 66, 40), sock=(24, 26, 44), boot=(84, 60, 42)),
    # green team: Yuffie
    dict(hair=(34, 28, 30), tie=(226, 120, 40), top=(74, 142, 76), strap=(52, 80, 48), belt=(150, 110, 60), skirt=(206, 190, 144),
         sleeve=(62, 74, 58), glove=(214, 108, 36), sock=(60, 60, 52), boot=(214, 108, 36)),
    # pink: Aerith
    dict(hair=(128, 78, 44), tie=(232, 110, 150), top=(240, 164, 190), strap=(176, 60, 74), belt=(168, 40, 52), skirt=(222, 110, 146),
         sleeve=(168, 40, 52), glove=(168, 40, 52), sock=(120, 70, 50), boot=(116, 66, 42)),
    # the blue dress from Wall Market: bare arms and legs, gold belt, blue shoes
    dict(skin2=(248, 180, 155), tie=(64, 40, 26), top=(66, 50, 222), strap=(66, 50, 222), waist=(66, 50, 222), skirt=(66, 50, 222), belt=(66, 50, 222),
         neck=(66, 50, 222), hole=(248, 190, 167), charm=(232, 180, 40), earring=(240, 196, 48), instep=(248, 190, 167),
         sleeve=(248, 190, 167), glove=(248, 190, 167), guard=(248, 190, 167), sock=(248, 190, 167), cuff=(248, 190, 167),
         boot=(66, 50, 222)),
)
FACES = (('eye1', 'mouth1'), ('eye2', 'mouth1'), ('eye3', 'mouth1'), ('eye4', 'mouth1'), ('eye5', 'mouth2'), ('eye2', 'mouth2'), ('eye4', 'mouth2'))
NEUTRAL, BLINK, HAPPY, ANGRY, HURT, OUT, SHOUT = range(len(FACES))      # FTTIFA_FACE in ftdisplaymain.c
LOADS, LOAD_STRIDE = 0, 0x80


def costume(n):
    c = {**COSTUMES[0], **COSTUMES[n]}
    return {'waist': c['skin'], 'cuff': c['boot'], 'neck': c['skin'], 'charm': c['skirt'], 'hole': c['top'], 'instep': c['boot'],
            'earring': (204, 204, 210), **c}


def pattern():
    """Roles of the texture's bottom 16 rows: the skirt (32 wide), the front of the top (24), the shoe and the earring (8x8 each)."""
    rows = [['skirt'] * 32 + ['top'] * 24 + [('instep' if y < 5 else 'boot') if y < 8 else 'earring'] * 8 for y in range(16)]
    for x in range(32):
        rows[0][x] = 'charm'
        for y in range(1, 6):       # diamonds hanging from the belt
            if abs(x % 6 - 2) + abs(y - 3) <= 2 and x % 6 != 5:
                rows[y][x] = 'charm'
    for y in range(4):              # the cut-out under the collar
        for x in range(12 - 4 + y, 12 + 4 - y):
            rows[5 + y][32 + x] = 'hole'
    return rows


def patterned(name, r, tr):
    """Texel corners of a triangle that shows part of the pattern, or None."""
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = (v[0] for v in tr)
    n = cross((bx - ax, by - ay, bz - az), (cx - ax, cy - ay, cz - az))
    size = math.hypot(*n) or 1
    nx, ny, nz = (v / size for v in n)
    clip = lambda v, top: min(top - 0.6, max(0.6, v))
    if r == 'skirt' and abs(nz) < 0.9:
        side = abs(nx) > abs(ny) * 1.2
        return tuple((clip(((v[0][1] + 3.2) if side else (v[0][0] + 3.3)) * 4.85, 32), 48 + clip((14.23 - v[0][2]) * 5.0, 16)) for v in tr)
    if r == 'top' and ny < -0.25:
        return tuple((32 + clip((v[0][0] + 3.43) * 3.5, 24), 48 + clip((20.5 - v[0][2]) * 2.8, 16)) for v in tr)
    if name in ('abbcMesh', 'abccMesh') and nz > 0.99 and ay < 0.2 and min(v[0][1] for v in tr) < -5:
        return tuple((60, 48 + clip((0.1 - v[0][1]) * 1.45, 8)) for v in tr)
    return None


def earring():
    """A crescent under her left ear, seen from both sides: corners in dae space."""
    ring = []
    for i in range(5):
        turn = math.radians(75 + i * 57.5)
        inner = (0.8, 0.5, 0.36, 0.5, 0.8)[i]
        ring.append([(3.35 + math.cos(turn) * d, 0.3, 21.75 + math.sin(turn) * d) for d in (0.8, inner)])
    out = []
    for (a, b), (c, d) in zip(ring, ring[1:]):
        out += [(a, b, d), (a, d, c), (a, d, b), (a, c, d)]
    return [t for t in out if len(set(t)) == 3]


def role(part, rgb):
    if rgb == (248, 190, 167):
        return 'skin'
    if rgb == (248, 167, 135):
        return 'skin2'
    if rgb == (47, 30, 18):
        return 'hair'
    if rgb == (64, 0, 0):
        return 'tie' if part == 'aaiaMesh' else 'boot' if part[:3] == 'abb' or part[:3] == 'abc' else 'glove'
    return {(76, 76, 76): 'belt', (25, 25, 25): 'skirt', (204, 204, 204): 'top', (34, 27, 25): 'sleeve', (15, 15, 18): 'sock',
            (51, 51, 51): 'guard' if part == 'aaieMesh' else 'strap'}[rgb]


def triangles():
    """(joint, ((x, y, z), ...) in game space at rest as modelled, role or None, texel corners), without the skin under the face pictures."""
    parts, _ = load()
    key = lambda v: tuple(round(c, 2) for c in v[0])
    face = {frozenset(key(v) for v in tr) for _, _, t in parts for tr, ma in t if 'vertex' not in ma}
    out = []
    for name, _, t in parts:
        for tr, ma in t:
            flat = 'vertex' in ma
            if flat and frozenset(key(v) for v in tr) in face:
                continue
            pos = tuple((v[0][0], v[0][2], -v[0][1]) for v in tr)
            if flat:
                r = role(name, tuple(round(c * 255) for c in tr[0][2][:3]))
                if r == 'skin' and name == 'aagfMesh' and max(p[1] for p in pos) < 16.5:
                    r = 'waist'
                if r == 'boot' and name in ('abbaMesh', 'abcaMesh'):
                    r = 'cuff'
                if r == 'skin' and name == 'aagfMesh' and min(p[1] for p in pos) > 18.5 and max(abs(p[0]) for p in pos) < 2:
                    r = 'neck'
                uv = patterned(name, r, tr)
                if uv:
                    r = None
                else:
                    n = ROLES.index(r)
                    uv = ((n % 8 * 8 + 4, 36 + n // 8 * 8),) * 3
            else:
                x0 = 32 if 'aahe' in ma else 0
                uv = tuple((x0 + min(31.4, max(0.6, v[1][0] * 32)), min(31.4, max(0.6, (1 - v[1][1]) * 32))) for v in tr)
                r = None
            out.append((PART_JOINT[name], pos, r, uv))
    for tr in earring():
        out.append((8, tuple((x, z, -y) for x, y, z in tr), None, ((60, 60),) * 3))
    return out


def tree(data, base=HI_TREE):
    """Her joints' rest offsets, and world matrices, in Falcon's order."""
    offsets, world, stack = [], [None] * JOINTS, []
    for j in range(JOINTS):
        off = base + j * 0x2C
        depth = struct.unpack_from('>i', data, off)[0]
        t = struct.unpack_from('>3f', data, off + 8)
        s = SCALES.get(j, (1, 1, 1))
        t = tuple(a * b for a, b in zip(t, s))
        offsets.append(t)
        local = rot_row(*struct.unpack_from('>3f', data, off + 0x14))
        local[3][:3] = t
        while stack and stack[-1][0] >= depth:
            stack.pop()
        world[j] = mul_row(world[stack[-1][1]], local) if stack else local
        stack.append((depth, j))
    return offsets, world


def posed(world):
    """Triangles moved onto the resting joints."""
    at = lambda j: tuple(world[j][3][:3])
    game = lambda p: (p[0] * UNIT, p[1] * UNIT, p[2] * UNIT + DEPTH)
    head = (0.0, 19.6013 * UNIT, DEPTH)
    out = []
    for joint, pos, r, uv in triangles():
        P = []
        for p in pos:
            side = 1 if joint in (4, 5, 6, 16, 17, 19) else -1
            base = joint if joint < 10 else joint - 6
            q = game(p)
            if joint in (4, 5, 6, 10, 11, 12):
                (ax, ay), (bx, by), ja, jb = ARM[base]
                a, b = game((side * ax, ay, -0.1)), game((side * bx, by, 0.1))
                ja, jb = (ja, jb) if side > 0 else (ja + 6, jb + 6)
                q = rotate_onto(q, a, sub(b, a), sub(at(jb), at(ja)))
                q = tuple(q[i] - a[i] + at(ja)[i] for i in range(3))
            elif joint in (16, 17, 19, 21, 22, 24):
                hip, knee, ankle = (at(j) for j in ((16, 17, 19) if side > 0 else (21, 22, 24)))
                y = q[1]
                # Shorter shins and longer thighs than the model's, so that the bends match Falcon's.
                if joint in (16, 21):
                    y = hip[1] + (y - HIP_Y * UNIT) * (hip[1] - knee[1]) / ((HIP_Y - KNEE_Y) * UNIT)
                elif joint in (17, 22):
                    low = 1.45 * UNIT
                    y = low + (y - low) * (knee[1] - low) / (KNEE_Y * UNIT - low)
                f = (y - knee[1]) / ((hip if y > knee[1] else ankle)[1] - knee[1])
                end = hip if y > knee[1] else ankle
                f = min(1.0, max(0.0, f))
                x, z = (knee[i] + (end[i] - knee[i]) * f for i in (0, 2))
                q = (q[0] - side * 1.4322 * UNIT + x, y, q[2] - DEPTH + z + (6 if joint in (19, 24) else 0))
            elif joint == 8:
                q = tuple(q[i] - head[i] + at(7)[i] for i in range(3))
            P.append(q)
        out.append((joint, P, r, uv))
    return out


def joint_list(data, joint, tris, inverse):
    """Append one joint's display list and vertices. Returns the list's offset and its pointers."""
    tris = [t for t in tris if t[0] == joint]
    key = lambda p, r: (tuple(round(c, 1) for c in p), r)
    smooth = {}
    for _, P, r, _ in tris:
        face = cross(sub(P[1], P[0]), sub(P[2], P[0]))
        for p in P:
            acc = smooth.setdefault(key(p, r), [0.0, 0.0, 0.0])
            for i in range(3):
                acc[i] += face[i]
    local, index, corners = [], {}, []
    for _, P, r, uv in tris:
        ids = []
        for p, c in zip(P, uv):
            k = (key(p, r), c)
            if k not in index:
                index[k] = len(local)
                x, y, z = (round(v) for v in apply_row(p, inverse))
                n = local_normal(norm(smooth[key(p, r)]), inverse)
                local.append(struct.pack('>hhhHhhbbbB', x, y, z, 0, round(c[0] * 32), round(c[1] * 32), *n, 255))
            ids.append(index[k])
        corners.append(ids)
    words = [(0xE7000000, 0), (0xDB0A0000, 0xFFFFFF00), (0xDB0A0004, 0xFFFFFF00), (0xDB0A0018, 0x8C8C8C00), (0xDB0A001C, 0x8C8C8C00),
             (0xE3000A01, 0x00100000), geometry_mode_lit(), combine_modulate(), (0xD7000002, 0xFFFFFFFF)]
    pointers, batch = [], [[], []]

    def flush():
        cache, pending = batch
        if not pending:
            return
        pointers.append((len(words) * 8 + 4, len(data)))
        words.append((0x01000000 | len(cache) << 12 | len(cache) << 1, 0))
        for v in cache:
            data.extend(local[v])
        for i in range(0, len(pending), 2):
            a, *b = (t[0] * 2 << 16 | t[1] * 2 << 8 | t[2] * 2 for t in pending[i:i + 2])
            words.append((0x06000000 | a, b[0]) if b else (0x05000000 | a, 0))
        batch[:] = [], []

    for ids in corners:
        if len(set(batch[0]) | set(ids)) > 30:
            flush()
        cache, pending = batch
        for v in ids:
            if v not in cache:
                cache.append(v)
        pending.append([cache.index(v) for v in ids])
    flush()
    words += [(0xE7000000, 0), (0xDF000000, 0)]
    at = len(data)
    for w in words:
        data.extend(struct.pack('>II', *w))
    return at, [((at + rel) // 4, target // 4) for rel, target in pointers]


def atlas(face, c):
    """64x64: the eye at the top left and the mouth beside it, on her skin; then one 8x8 block per colour role, and the pattern."""
    out = Image.new('RGBA', (64, 64), c['skin'] + (255,))
    for y, row in enumerate(pattern()):
        for x, r in enumerate(row):
            out.putpixel((x, 48 + y), c[r] + (255,))
    for x, name in zip((0, 32), FACES[face]):
        path = SRC / 'Faces' / f'{name}.png'
        out.alpha_composite(Image.open(path).convert('RGBA'), (x, 0))
    return out.convert('RGB')


def textures(data, slots):
    """The load lists at LOADS, one 64x64 texture per face, and a palette per costume."""
    pictures = [[color(c) for c in atlas(f, costume(0)).crop((0, 0, 64, 32)).getdata()] for f in range(len(FACES))]
    skin = color(costume(0)['skin'])
    colours = sorted({c for p in pictures for c in p} - {skin})
    first = len(ROLES)
    index = {skin: 0, **{c: first + i for i, c in enumerate(colours)}}
    if first + len(colours) > 256:
        raise SystemExit('too many face colours')
    data += bytes(-len(data) % 8)
    tex = []
    for p in pictures:
        tex.append(len(data))
        data += bytes(index[c] for c in p)
        data += bytes(y // 8 * 8 + x // 8 for y in range(16) for x in range(64)) + bytes(ROLES.index(r) for row in pattern() for r in row)
    pal = []
    for n in range(len(COSTUMES)):
        pal.append(len(data))
        c = costume(n)
        row = [color(c[r]) for r in ROLES] + colours
        data += struct.pack('>256H', *row, *([1] * (256 - len(row))))
    dl, pal_ptr, tex_ptr = load_list()
    for n in range(len(COSTUMES)):
        for f in range(len(FACES)):
            at = LOADS + (n * len(FACES) + f) * LOAD_STRIDE
            data[at:at + len(dl)] = dl
            slots += [((at + pal_ptr) // 4, pal[n] // 4), ((at + tex_ptr) // 4, tex[f] // 4)]


def build_model(model, intern, extern, deps):
    """Falcon's model file with her joints, and the geometry file it points to (dependency number len(deps))."""
    _, world = tree(model)
    tris = posed(world)
    geom, slots, lists = bytearray(len(COSTUMES) * len(FACES) * LOAD_STRIDE), [], {}
    textures(geom, slots)
    for joint in sorted({t[0] for t in tris}):
        lists[joint], pointers = joint_list(geom, joint, tris, invert_row(world[joint]))
        slots += pointers
    slots.sort()
    write_chain(geom, slots)
    data = bytearray(model) + bytes(-len(model) % 8)
    chain = reloc_slots(data, intern)
    place = {s: i for i, (s, _) in enumerate(chain)}
    ext, new_deps = extern_slots(data, extern), list(deps)
    for base in (HI_TREE, LO_TREE):
        offsets, _ = tree(model, base)
        for joint in range(JOINTS):
            off = base + joint * 0x2C
            struct.pack_into('>3f', data, off + 8, *offsets[joint])
            word = (off + 4) // 4
            if word not in place:
                if joint in lists:
                    raise SystemExit(f'joint {joint} has no list to replace')
                continue
            stub = len(data)
            if joint in lists:
                data += struct.pack('>4I', 0xDE000000, 0, 0xDF000000, 0)
                ext.append([(stub + 4) // 4, lists[joint] // 4])
                new_deps.append('geom')
            else:
                data += struct.pack('>II', 0xDF000000, 0)
            chain[place[word]][1] = stub // 4
    write_chain(data, chain)
    write_chain(data, ext)
    for f in (data, geom):
        if len(f) > 0x3FFFC:
            raise SystemExit(f'{len(f)} byte file is past the pointer limit')
    return (bytes(data), intern, ext[0][0] if ext else 0xFFFF, new_deps), (bytes(geom), slots[0][0], 0xFFFF, []), tris


def picture_tris(tris, face=NEUTRAL, n=0):
    """Posed triangles as view.render takes them."""
    c = costume(n)
    out = []
    for joint, P, r, uv in tris:
        out.append((P, [(u / 64, 1 - v / 64) for u, v in uv], c[r] if r else 'face', joint))
    return out, {'face': atlas(face, c).convert('RGBA')}


if __name__ == '__main__':
    from install_pichu import payload
    from pathlib import Path
    from view import render
    pak = (Path(__file__).resolve().parents[1] / 'assets' / 'reloc.pak').read_bytes()
    built, geom, tris = build_model(*payload(pak, 0x14C))
    print('model', len(built[0]), 'geometry', len(geom[0]), 'triangles', len(tris), 'y',
          *(round(f(p[1] for t in tris for p in t[1])) for f in (min, max)))
    sheet = Image.new('RGB', (240 * len(COSTUMES), 800), (96, 116, 146))
    for n in range(len(COSTUMES)):
        for row, (yaw, pitch) in enumerate(((0.0, 0), (0.9, 0.05))):
            ts, faces = picture_tris(tris, n % len(FACES), n)
            img = render(ts, (240, 400), yaw if row == 0 else yaw + (2.4 if n % 2 else 0), (0, 470, 0), 510, pitch, faces, ss=2)
            sheet.paste(img, (n * 240, row * 400), img)
    sheet.save(sys.argv[1])
