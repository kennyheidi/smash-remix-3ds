"""Build Robert display lists on a Captain Falcon skeleton.

Vertices are posed from the downscaled Robert mesh into Falcon's bind
space, then stored in each joint's local coordinates. The public package
must not include the generated model file.
"""
import json
import math
import struct
from pathlib import Path
from work_paths import WORKSPACE

MESH = WORKSPACE / 'robert-downscale/robert_mesh.json'
MODEL_OUT = WORKSPACE / 'robert-downscale/robert_model.bin'
PREVIEW = WORKSPACE / 'robert-downscale/robert_bind_preview.ppm'
TEX = WORKSPACE / 'robert-gmod/textures'
BODY_SIZE = 64
# Colors sampled from the mesh UVs. Median cut kept the sweater shadows and
# dropped the bright blue, so the body uses this fixed palette.
BODY_PALETTE = (
    (0, 0, 0),
    (28, 28, 32),
    (52, 42, 41),
    (82, 84, 83),
    (28, 36, 92),
    (46, 58, 132),
    (8, 16, 72),
    (13, 24, 113),
    (30, 54, 176),
    (62, 92, 204),
    (168, 104, 64),
    (224, 154, 94),
    (242, 188, 132),
    (16, 16, 20),
    (36, 36, 40),
    (34, 42, 96),
)
EYE_SIZE = 32
# Eye mesh UVs land in two places: the red eye, and the highlight in the opposite corner.
EYE_BASE_UV = (0.1895, 0.3497, 0.6934, 0.8536)
EYE_HIGH_UV = (0.8545, 0.9933, 0.1485, 0.2862)

HI_TREE = 0x3BE0
LO_TREE = 0x7900
JOINTS_WITH_DL = (1, 2, 4, 5, 6, 7, 8, 10, 11, 12, 14, 16, 17, 19, 21, 22, 24)


def rot_row(rx, ry, rz):
    sr, cr = math.sin(rx), math.cos(rx)
    sp, cp = math.sin(ry), math.cos(ry)
    sy, cy = math.sin(rz), math.cos(rz)
    return [
        [cp * cy, cp * sy, -sp, 0.0],
        [sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, sr * cp, 0.0],
        [cr * sp * cy + sr * sy, cr * sp * sy - sr * cy, cr * cp, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def mul_row(parent, local):
    out = [[0.0] * 4 for _ in range(4)]
    for i in range(4):
        for j in range(4):
            out[i][j] = sum(local[i][k] * parent[k][j] for k in range(4))
    return out


def invert_row(m):
    """Invert a row-vector affine matrix."""
    r = [[m[i][j] for j in range(3)] for i in range(3)]
    det = (
        r[0][0] * (r[1][1] * r[2][2] - r[1][2] * r[2][1])
        - r[0][1] * (r[1][0] * r[2][2] - r[1][2] * r[2][0])
        + r[0][2] * (r[1][0] * r[2][1] - r[1][1] * r[2][0])
    )
    if abs(det) < 1e-8:
        raise SystemExit('singular joint matrix')
    inv = [[0.0] * 3 for _ in range(3)]
    inv[0][0] = (r[1][1] * r[2][2] - r[1][2] * r[2][1]) / det
    inv[0][1] = (r[0][2] * r[2][1] - r[0][1] * r[2][2]) / det
    inv[0][2] = (r[0][1] * r[1][2] - r[0][2] * r[1][1]) / det
    inv[1][0] = (r[1][2] * r[2][0] - r[1][0] * r[2][2]) / det
    inv[1][1] = (r[0][0] * r[2][2] - r[0][2] * r[2][0]) / det
    inv[1][2] = (r[0][2] * r[1][0] - r[0][0] * r[1][2]) / det
    inv[2][0] = (r[1][0] * r[2][1] - r[1][1] * r[2][0]) / det
    inv[2][1] = (r[0][1] * r[2][0] - r[0][0] * r[2][1]) / det
    inv[2][2] = (r[0][0] * r[1][1] - r[0][1] * r[1][0]) / det
    t = [m[3][0], m[3][1], m[3][2]]
    # local = (world - t) * inv(R), row-vector
    out = [[0.0] * 4 for _ in range(4)]
    for i in range(3):
        for j in range(3):
            out[i][j] = inv[i][j]
    for j in range(3):
        out[3][j] = -(t[0] * inv[0][j] + t[1] * inv[1][j] + t[2] * inv[2][j])
    out[3][3] = 1.0
    return out


def apply_row(p, m):
    x, y, z = p
    return (
        x * m[0][0] + y * m[1][0] + z * m[2][0] + m[3][0],
        x * m[0][1] + y * m[1][1] + z * m[2][1] + m[3][1],
        x * m[0][2] + y * m[1][2] + z * m[2][2] + m[3][2],
    )


def captain_joints(data):
    world = [None] * 28
    stack = []
    base = HI_TREE
    for j in range(26):
        off = base + j * 0x2C
        id_ = struct.unpack_from('>i', data, off)[0]
        tx, ty, tz = struct.unpack_from('>fff', data, off + 8)
        rx, ry, rz = struct.unpack_from('>fff', data, off + 0x14)
        local = rot_row(rx, ry, rz)
        local[3][0], local[3][1], local[3][2] = tx, ty, tz
        if id_ == 0:
            world[j] = local
            stack = [j]
        else:
            while stack:
                pid = struct.unpack_from('>i', data, base + stack[-1] * 0x2C)[0]
                if pid == id_ - 1:
                    break
                stack.pop()
            world[j] = mul_row(world[stack[-1]], local)
            stack.append(j)
    return world


def joint_for(bone):
    name = bone or ''
    if name.startswith('ValveBiped.') or name.startswith('palm.') or name.startswith('breast.') or name.startswith('pelvis.'):
        if 'Head1' in name:
            return 8
        if 'Neck' in name:
            return 7
        if name.endswith('_L_Clavicle') or name.endswith('_L_UpperArm'):
            return 4
        if name.endswith('_L_Forearm'):
            return 5
        if '_L_Hand' in name or '_L_Finger' in name or name.endswith('.L') or name.startswith('palm.') and name.endswith('.L'):
            return 6
        if name.endswith('_R_Clavicle') or name.endswith('_R_UpperArm'):
            return 10
        if name.endswith('_R_Forearm'):
            return 11
        if '_R_Hand' in name or '_R_Finger' in name or name.endswith('.R') or name.startswith('palm.') and name.endswith('.R'):
            return 12
        if name.endswith('_L_Thigh') or name == 'pelvis.L':
            return 16
        if name.endswith('_L_Calf'):
            return 17
        if name.endswith('_L_Foot') or name.endswith('_L_Toe0'):
            return 19
        if name.endswith('_R_Thigh') or name == 'pelvis.R':
            return 21
        if name.endswith('_R_Calf'):
            return 22
        if name.endswith('_R_Foot') or name.endswith('_R_Toe0'):
            return 24
        if name.endswith('_Spine1') or name.endswith('_Spine2') or name.endswith('_Spine4') or name.startswith('breast.'):
            return 2
        return 1
    left = name.endswith('.L') or '.L.' in name
    right = name.endswith('.R') or '.R.' in name
    if 'eye' in name or name.endswith('spine.006'):
        return 8
    if name.endswith('spine.005') or name.endswith('spine.004'):
        return 7
    if name.endswith('spine.003') or name.endswith('spine.002'):
        return 2
    if name.startswith('DEF-spine'):
        return 1
    if 'Backsport' in name:
        return 2
    if left:
        if any(k in name for k in ('shoulder', 'upper_arm.L')) and 'upper_arm.L.001' not in name:
            return 4
        if 'upper_arm.L.001' in name or name.endswith('forearm.L'):
            return 5
        if any(k in name for k in ('forearm.L.001', 'hand.L', 'thumb', 'f_')):
            return 6
        if name.endswith('thigh.L'):
            return 16
        if 'thigh.L.001' in name or name.endswith('shin.L'):
            return 17
        if any(k in name for k in ('shin.L.001', 'foot.L', 'toe.L')):
            return 19
    if right:
        if any(k in name for k in ('shoulder', 'upper_arm.R')) and 'upper_arm.R.001' not in name:
            return 10
        if 'upper_arm.R.001' in name or name.endswith('forearm.R'):
            return 11
        if any(k in name for k in ('forearm.R.001', 'hand.R', 'thumb', 'f_')):
            return 12
        if name.endswith('thigh.R'):
            return 21
        if 'thigh.R.001' in name or name.endswith('shin.R'):
            return 22
        if any(k in name for k in ('shin.R.001', 'foot.R', 'toe.R')):
            return 24
    return 2


def bone_head(bones, name):
    m = bones[name]
    return (m[0][3], m[1][3], m[2][3])


def to_captain(p, scale, zmin):
    x, y, z = p
    return (x * scale, (z - zmin) * scale + 8.0, -y * scale)


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    length = math.sqrt(dot(a, a)) or 1.0
    return (a[0] / length, a[1] / length, a[2] / length)


def rotate_onto(p, origin, src, dst):
    v = sub(p, origin)
    a = norm(src)
    b = norm(dst)
    axis = cross(a, b)
    axis_len = math.sqrt(dot(axis, axis))
    cosine = max(-1.0, min(1.0, dot(a, b)))
    if axis_len < 1e-6:
        if cosine > 0:
            return p
        # 180 degrees: pick a perpendicular axis
        axis = norm(cross(a, (0.0, 1.0, 0.0) if abs(a[1]) < 0.9 else (1.0, 0.0, 0.0)))
        axis_len = 1.0
        angle = math.pi
    else:
        axis = (axis[0] / axis_len, axis[1] / axis_len, axis[2] / axis_len)
        angle = math.acos(cosine)
    c, s = math.cos(angle), math.sin(angle)
    # Rodrigues
    term1 = (v[0] * c, v[1] * c, v[2] * c)
    kxv = cross(axis, v)
    term2 = (kxv[0] * s, kxv[1] * s, kxv[2] * s)
    term3_s = dot(axis, v) * (1.0 - c)
    term3 = (axis[0] * term3_s, axis[1] * term3_s, axis[2] * term3_s)
    return add(origin, add(term1, add(term2, term3)))


def length(a):
    return math.sqrt(dot(a, a))


def joint_pos(joints, index):
    joint = joints[index]
    return (joint[3][0], joint[3][1], joint[3][2])


def fit_segment(point, src_a, src_b, dst_a, dst_b, radius=1.0):
    """Move a point from one bone segment onto another, keeping its sideways offset."""
    src_dir = sub(src_b, src_a)
    dst_dir = sub(dst_b, dst_a)
    src_len = length(src_dir) or 1.0
    dst_len = length(dst_dir) or 1.0
    rotated = rotate_onto(point, src_a, src_dir, dst_dir)
    offset = sub(rotated, src_a)
    axis = norm(dst_dir)
    along = dot(offset, axis)
    radial = sub(offset, (axis[0] * along, axis[1] * along, axis[2] * along))
    along *= dst_len / src_len
    limit_lo, limit_hi = -0.2 * dst_len, 1.25 * dst_len
    along = max(limit_lo, min(limit_hi, along))
    radial = (radial[0] * radius, radial[1] * radius, radial[2] * radius)
    return add(dst_a, add((axis[0] * along, axis[1] * along, axis[2] * along), radial))


def norm_offset(start, end, distance):
    direction = norm(sub(end, start))
    return (direction[0] * distance, direction[1] * distance, direction[2] * distance)


def remap_y(y, src, dst):
    if y <= src[0]:
        return dst[0] + (y - src[0])
    for i in range(len(src) - 1):
        if y <= src[i + 1]:
            span = src[i + 1] - src[i] or 1.0
            t = (y - src[i]) / span
            return dst[i] + t * (dst[i + 1] - dst[i])
    return dst[-1] + (y - src[-1])



def rotate_around(p, origin, axis, angle):
    axis = norm(axis)
    v = sub(p, origin)
    c, s = math.cos(angle), math.sin(angle)
    term1 = (v[0] * c, v[1] * c, v[2] * c)
    kxv = cross(axis, v)
    term2 = (kxv[0] * s, kxv[1] * s, kxv[2] * s)
    along = dot(axis, v) * (1.0 - c)
    term3 = (axis[0] * along, axis[1] * along, axis[2] * along)
    return add(origin, add(term1, add(term2, term3)))


def palm_normal(points):
    """Palm facing is the thin axis of the hand."""
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    cz = sum(p[2] for p in points) / len(points)
    cov = [[0.0] * 3 for _ in range(3)]
    for p in points:
        d = (p[0] - cx, p[1] - cy, p[2] - cz)
        for i in range(3):
            for j in range(3):
                cov[i][j] += d[i] * d[j]

    def power(matrix, seed):
        vec = list(seed)
        for _ in range(24):
            nxt = [sum(matrix[i][j] * vec[j] for j in range(3)) for i in range(3)]
            length = math.sqrt(sum(x * x for x in nxt)) or 1.0
            vec = [x / length for x in nxt]
        lam = sum(vec[i] * sum(matrix[i][j] * vec[j] for j in range(3)) for i in range(3))
        return vec, lam

    long_axis, lam = power(cov, (0.2, 1.0, 0.1))
    deflated = [[cov[i][j] - lam * long_axis[i] * long_axis[j] for j in range(3)] for i in range(3)]
    mid_axis, _lam = power(deflated, (1.0, 0.1, 0.2))
    thin = cross(long_axis, mid_axis)
    return norm(thin)


def twist_palms(verts, joints):
    """Roll each arm until the palm faces forward instead of sideways."""
    for side, shoulder, hand in (('L', 4, 6), ('R', 10, 12)):
        origin = joint_pos(joints, shoulder)
        axis = norm(sub(joint_pos(joints, hand), origin))
        points = [v['p'] for v in verts if v.get('m') == 'Robert_Hands' and arm_side(v['b']) == side]
        if len(points) < 8:
            continue
        normal = palm_normal(points)
        # Drop the part of the normal that runs along the arm.
        along = dot(normal, axis)
        normal = norm(sub(normal, (axis[0] * along, axis[1] * along, axis[2] * along)))
        best = None
        for sign in (1.0, -1.0):
            desired = (0.0, 0.0, sign)
            along = dot(desired, axis)
            desired = sub(desired, (axis[0] * along, axis[1] * along, axis[2] * along))
            if math.sqrt(dot(desired, desired)) < 0.2:
                continue
            desired = norm(desired)
            cosine = max(-1.0, min(1.0, dot(normal, desired)))
            sine = dot(axis, cross(normal, desired))
            angle = math.atan2(sine, cosine)
            if best is None or abs(angle) < abs(best):
                best = angle
        if best is None or abs(best) < 0.05:
            continue
        for v in verts:
            if arm_side(v['b']) == side:
                v['p'] = rotate_around(v['p'], origin, axis, best)


def arm_side(bone):
    name = bone or ''
    if name.startswith('ValveBiped.') or name.startswith('palm.'):
        arm = any(k in name for k in ('Clavicle', 'UpperArm', 'Forearm', 'Hand', 'Finger')) or name.startswith('palm.')
        if not arm:
            return None
        if '_L_' in name or name.endswith('.L'):
            return 'L'
        if '_R_' in name or name.endswith('.R'):
            return 'R'
        return None
    left = name.endswith('.L') or '.L.' in name
    right = name.endswith('.R') or '.R.' in name
    arm = any(k in name for k in ('upper_arm', 'forearm', 'hand', 'thumb', 'f_middle', 'f_ring', 'f_pinky', 'f_index'))
    if left and arm:
        return 'L'
    if right and arm:
        return 'R'
    return None



BLACK_PARTS = {'Robert_Head', 'Robert_Neck', 'Robert_Shoes_L', 'Robert_Shoes_R', 'Robert_Steel', 'Robert_Outline'}


def close_armpits(verts):
    """Pull the inner sleeves in until they meet the sweater."""
    chest = [v for v in verts if v.get('m') == 'Robert_Sweater_Chest']
    if not chest:
        return
    for v in verts:
        if v.get('m') != 'Robert_Arms':
            continue
        x, y, z = v['p']
        if y < 300.0 or y > 458.0 or abs(x) > 96.0:
            continue
        nearest = min(chest, key=lambda c: math.dist(v['p'], c['p']))
        gap = math.dist(v['p'], nearest['p'])
        if gap < 2.5 or gap > 24.0:
            continue
        t = (gap - 1.5) / gap
        v['p'] = (
            x + (nearest['p'][0] - x) * t,
            y + (nearest['p'][1] - y) * t,
            z + (nearest['p'][2] - z) * t,
        )


def boundary_loops(part):
    base = part['base']
    adj = {}
    count = {}
    for tri in part['tris']:
        ids = [base + i for i in tri['i']]
        for a, c in ((ids[0], ids[1]), (ids[1], ids[2]), (ids[2], ids[0])):
            key = tuple(sorted((a, c)))
            count[key] = count.get(key, 0) + 1
    for (a, c), n in count.items():
        if n != 1:
            continue
        adj.setdefault(a, []).append(c)
        adj.setdefault(c, []).append(a)
    unused = set()
    for a, ns in adj.items():
        for c in ns:
            unused.add(tuple(sorted((a, c))))
    loops = []
    while unused:
        a, c = unused.pop()
        loop = [a, c]
        while loop[-1] != loop[0]:
            cur = loop[-1]
            prev = loop[-2]
            nxt = None
            for cand in adj.get(cur, []):
                if cand == prev:
                    continue
                edge = tuple(sorted((cur, cand)))
                if cand == loop[0] or edge in unused:
                    nxt = cand
                    break
            if nxt is None:
                break
            unused.discard(tuple(sorted((cur, nxt))))
            if nxt == loop[0]:
                break
            loop.append(nxt)
        if len(loop) >= 3:
            loops.append(loop)
    return loops



def orient_triangles(mesh, verts, tris):
    """Turn each triangle outward from its own part so back faces can be culled."""
    centroids = {}
    for part in mesh['meshes']:
        pts = [verts[i]['p'] for i in range(part['base'], part['base'] + len(part['verts']))]
        if not pts:
            continue
        centroids[part['name']] = tuple(sum(pnt[k] for pnt in pts) / len(pts) for k in range(3))
    for i, (ids, uvs, tex) in enumerate(tris):
        name = verts[ids[0]].get('m')
        center = centroids.get(name)
        if center is None:
            continue
        a, b, c = (verts[idx]['p'] for idx in ids)
        normal = cross(sub(b, a), sub(c, a))
        mid = tuple((a[k] + b[k] + c[k]) / 3.0 for k in range(3))
        outward = (mid[0] - center[0], mid[1] - center[1], mid[2] - center[2])
        if dot(normal, outward) < 0.0:
            tris[i] = ([ids[0], ids[2], ids[1]], [uvs[0], uvs[2], uvs[1]], tex)


def fill_openings(mesh, verts, tris):
    """Cap open sleeve, wrist, neck, collar, and shoe edges. Leave the eye alone."""
    uv_of = [(0.0, 0.0)] * len(verts)
    col_of = [(0.0, 0.0, 0.0)] * len(verts)
    for part in mesh['meshes']:
        base = part['base']
        for tri in part['tris']:
            for idx, uv, col in zip(tri['i'], tri.get('uv') or [], tri.get('c') or []):
                uv_of[base + idx] = tuple(uv)
                col_of[base + idx] = tuple(col)
    for part in mesh['meshes']:
        if part['name'] == 'Robert_Eye':
            continue
        pts = [verts[i]['p'] for i in range(part['base'], part['base'] + len(part['verts']))]
        if not pts:
            continue
        pc = tuple(sum(p[k] for p in pts) / len(pts) for k in range(3))
        for loop in boundary_loops(part):
            corners = [verts[i]['p'] for i in loop]
            center = tuple(sum(p[k] for p in corners) / len(corners) for k in range(3))
            nx = ny = nz = 0.0
            for i, pnt in enumerate(corners):
                q = corners[(i + 1) % len(corners)]
                nx += (pnt[1] - q[1]) * (pnt[2] + q[2])
                ny += (pnt[2] - q[2]) * (pnt[0] + q[0])
                nz += (pnt[0] - q[0]) * (pnt[1] + q[1])
            outward = (center[0] - pc[0], center[1] - pc[1], center[2] - pc[2])
            if nx * outward[0] + ny * outward[1] + nz * outward[2] < 0.0:
                loop = list(reversed(loop))
            col = tuple(sum(col_of[i][k] for i in loop) / len(loop) for k in range(3))
            uv = tuple(sum(uv_of[i][k] for i in loop) / len(loop) for k in range(2))
            joint = max({verts[i]['j'] for i in loop}, key=lambda j: sum(1 for i in loop if verts[i]['j'] == j))
            ci = len(verts)
            verts.append({
                'p': center,
                'b': None,
                'm': part['name'],
                'j': joint,
                'c': [col[0], col[1], col[2]],
                'n': 1,
            })
            uv_of.append(uv)
            col_of.append(col)
            for i in range(len(loop)):
                a = loop[i]
                d = loop[(i + 1) % len(loop)]
                tris.append(([ci, a, d], [uv, uv_of[a], uv_of[d]], 'body'))
                for idx, corner_col in ((ci, col), (a, col_of[a]), (d, col_of[d])):
                    verts[idx]['c'][0] += corner_col[0]
                    verts[idx]['c'][1] += corner_col[1]
                    verts[idx]['c'][2] += corner_col[2]
                    verts[idx]['n'] += 1


def bake_body_image(mesh):
    """Paint the 64x64 body texture from the UVs the mesh actually uses.

    The full atlas does not fit in TMEM, and shrinking it left black holes
    wherever a sample landed between islands.
    """
    from PIL import Image
    atlas = Image.open(TEX / 'Robert_Texture.png').convert('RGB')
    aw, ah = atlas.size
    size = BODY_SIZE
    img = Image.new('RGB', (size, size), (0, 0, 0))
    px = img.load()
    owner = [[None] * size for _ in range(size)]

    def sample(u, v):
        x = min(aw - 1, max(0, int(round(u * (aw - 1)))))
        y = min(ah - 1, max(0, int(round((1.0 - v) * (ah - 1)))))
        return atlas.getpixel((x, y))

    def edge(a, c, d):
        return (d[0] - a[0]) * (c[1] - a[1]) - (d[1] - a[1]) * (c[0] - a[0])

    for part in mesh['meshes']:
        if part['name'] == 'Robert_Eye':
            continue
        for tri in part['tris']:
            uvs = tri.get('uv') or []
            cols = tri.get('c') or []
            if len(uvs) < 3:
                continue
            vc = tuple(int(sum(c[k] for c in cols) / len(cols) * 255.0) for k in range(3)) if cols else (0, 0, 0)
            pts = [(u * (size - 1), (1.0 - v) * (size - 1)) for u, v in uvs]
            area = edge(pts[0], pts[1], pts[2])
            if abs(area) < 1e-6:
                continue
            minx = max(0, int(min(pnt[0] for pnt in pts)) - 1)
            maxx = min(size - 1, int(max(pnt[0] for pnt in pts)) + 1)
            miny = max(0, int(min(pnt[1] for pnt in pts)) - 1)
            maxy = min(size - 1, int(max(pnt[1] for pnt in pts)) + 1)
            for y in range(miny, maxy + 1):
                for x in range(minx, maxx + 1):
                    w0 = edge(pts[1], pts[2], (x, y))
                    w1 = edge(pts[2], pts[0], (x, y))
                    w2 = edge(pts[0], pts[1], (x, y))
                    aa = area
                    ww = (w0, w1, w2)
                    if aa < 0:
                        ww = tuple(-w for w in ww)
                        aa = -aa
                    if any(w < -0.65 for w in ww):
                        continue
                    u = sum(ww[k] * uvs[k][0] for k in range(3)) / aa
                    v = sum(ww[k] * uvs[k][1] for k in range(3)) / aa
                    col = sample(u, v)
                    dark = col[0] < 22 and col[1] < 22 and col[2] < 28
                    if part['name'] not in BLACK_PARTS and dark:
                        if sum(vc) > 40:
                            col = vc
                        elif part['name'] == 'Robert_Pants':
                            col = (34, 42, 96)
                        elif 'Hand' in part['name'] or part['name'] == 'Robert_Neck.002':
                            col = (224, 154, 94)
                        else:
                            col = (30, 54, 176)
                    px[x, y] = col
                    owner[y][x] = part['name']

    for _ in range(3):
        updates = []
        for y in range(size):
            for x in range(size):
                if owner[y][x] is not None:
                    continue
                cols = []
                names = []
                for oy in (-1, 0, 1):
                    for ox in (-1, 0, 1):
                        xx, yy = x + ox, y + oy
                        if 0 <= xx < size and 0 <= yy < size and owner[yy][xx] is not None:
                            cols.append(px[xx, yy])
                            names.append(owner[yy][xx])
                if not cols:
                    continue
                # Prefer a colored neighbor so black cloth does not bleed into the sweater.
                colored = [c for c in cols if not (c[0] < 22 and c[1] < 22 and c[2] < 28)]
                use = colored or cols
                updates.append((x, y, tuple(sum(c[k] for c in use) // len(use) for k in range(3)), names[0]))
        for x, y, col, name in updates:
            px[x, y] = col
            owner[y][x] = name
    for y in range(size):
        for x in range(size):
            name = owner[y][x]
            if name is None or name in BLACK_PARTS:
                continue
            col = px[x, y]
            if col[0] < 18 and col[1] < 18 and col[2] < 24:
                px[x, y] = (34, 42, 96) if name == 'Robert_Pants' else (30, 54, 176)
    return img


def simplify_pants(verts):
    """Smooth the pant legs into cleaner polygon tubes. Height and stance stay put."""
    pants = [v for v in verts if v.get('m') == 'Robert_Pants']
    if not pants:
        return
    top = max(v['p'][1] for v in pants)
    bottom = min(v['p'][1] for v in pants)
    waist = top - (top - bottom) * 0.16
    for sign in (-1.0, 1.0):
        leg = [v for v in pants if v['p'][0] * sign >= 0.0 and v['p'][1] < waist]
        if len(leg) < 8:
            continue
        bands = 7
        span = max(1.0, waist - bottom)
        groups = [[] for _ in range(bands)]
        for v in leg:
            t = (v['p'][1] - bottom) / span
            groups[min(bands - 1, max(0, int(t * bands)))].append(v)
        for group in groups:
            if len(group) < 3:
                continue
            cx = sum(v['p'][0] for v in group) / len(group)
            cz = sum(v['p'][2] for v in group) / len(group)
            radii = sorted(math.hypot(v['p'][0] - cx, v['p'][2] - cz) for v in group)
            target = radii[len(radii) // 2]
            # Keep a little of the original fold so the legs still read as cloth.
            for v in group:
                x, y, z = v['p']
                dx, dz = x - cx, z - cz
                radius = math.hypot(dx, dz)
                if radius < 1e-3:
                    continue
                new_r = radius + (target - radius) * 0.72
                scale = new_r / radius
                v['p'] = (cx + dx * scale, y, cz + dz * scale)


def load_posed(mesh, joints):
    bones = mesh['bones']
    zs = [v['p'][2] for part in mesh['meshes'] for v in part['verts']]
    zmin, zmax = min(zs), max(zs)
    scale = 590.0 / (zmax - zmin)
    verts = []
    for part in mesh['meshes']:
        base = len(verts)
        for v in part['verts']:
            verts.append({
                'p': to_captain(v['p'], scale, zmin),
                'b': v['b'],
                'm': part['name'],
                'j': joint_for(v['b']),
                'c': [0.0, 0.0, 0.0],
                'n': 0,
            })
        part['base'] = base
    # Keep Robert's own proportions and long neck. Only drop the arms from
    # the rest pose onto Falcon's bind direction so the sleeves follow the
    # shoulder joints. Do not squash the torso, head, or legs.
    shoulders = {
        'L': to_captain(bone_head(bones, 'ValveBiped.Bip01_L_UpperArm' if 'ValveBiped.Bip01_L_UpperArm' in bones else 'DEF-upper_arm.L'), scale, zmin),
        'R': to_captain(bone_head(bones, 'ValveBiped.Bip01_R_UpperArm' if 'ValveBiped.Bip01_R_UpperArm' in bones else 'DEF-upper_arm.R'), scale, zmin),
    }
    hands = {
        'L': to_captain(bone_head(bones, 'ValveBiped.Bip01_L_Hand' if 'ValveBiped.Bip01_L_Hand' in bones else 'DEF-hand.L'), scale, zmin),
        'R': to_captain(bone_head(bones, 'ValveBiped.Bip01_R_Hand' if 'ValveBiped.Bip01_R_Hand' in bones else 'DEF-hand.R'), scale, zmin),
    }
    targets = {
        'L': sub(joint_pos(joints, 6), joint_pos(joints, 4)),
        'R': sub(joint_pos(joints, 12), joint_pos(joints, 10)),
    }
    for v in verts:
        side = arm_side(v['b'])
        if side is None:
            continue
        v['p'] = rotate_onto(v['p'], shoulders[side], sub(hands[side], shoulders[side]), targets[side])
    # Arm swing keeps the fingers down, but the palms still face sideways.
    # Twist each arm so the palm faces forward and the side view is the thin edge.
    twist_palms(verts, joints)
    # GMod pants already read as simple cloth tubes.
    close_armpits(verts)
    # Keep the long neck, but give it enough width to read at match scale.
    neck = [v for v in verts if v.get('m') == 'Robert_Neck']
    if neck:
        cx = sum(v['p'][0] for v in neck) / len(neck)
        cz = sum(v['p'][2] for v in neck) / len(neck)
        for v in neck:
            x, y, z = v['p']
            v['p'] = (cx + (x - cx) * 1.38, y, cz + (z - cz) * 1.38)
    # Keep the neck as one piece on the neck joint so the wait pose cannot
    # pinch it between the chest and the head.
    for v in verts:
        if v.get('m') == 'Robert_Neck':
            v['j'] = 7
        elif v.get('m') in ('Robert_Head', 'Robert_Eye', 'Robert_Outline'):
            v['j'] = 8
        elif v.get('m') == 'Robert_Steel':
            x, y, _z = v['p']
            # Keep the long neck on the neck joint so the wait pose cannot pinch it.
            if abs(x) < 34.0 and 488.0 <= y <= 534.0:
                v['j'] = 7
            elif y > 528.0:
                v['j'] = 8
        elif v.get('m') == 'Robert_Hands':
            # Wrist vertices weighted to the forearm split the hand when the
            # wrist bends, and the loose piece reads as a third hand.
            side = arm_side(v['b'])
            if side == 'L':
                v['j'] = 6
            elif side == 'R':
                v['j'] = 12
    tris = []
    normals = [[0.0, 0.0, 0.0] for _ in verts]
    for part in mesh['meshes']:
        base = part['base']
        for tri in part['tris']:
            ids = [base + i for i in tri['i']]
            for idx, col in zip(ids, tri['c']):
                verts[idx]['c'][0] += col[0]
                verts[idx]['c'][1] += col[1]
                verts[idx]['c'][2] += col[2]
                verts[idx]['n'] += 1
            a, b, c = (verts[i]['p'] for i in ids)
            face = norm(cross(sub(b, a), sub(c, a)))
            for idx in ids:
                normals[idx][0] += face[0]
                normals[idx][1] += face[1]
                normals[idx][2] += face[2]
            uvs = tri.get('uv') or [[0.0, 0.0], [0.0, 0.0], [0.0, 0.0]]
            tex = tri.get('tex') or 'body'
            if tex == 'eye':
                uvs = [remap_eye_uv(uv) for uv in uvs]
            tris.append((ids, uvs, tex))
    fill_openings(mesh, verts, tris)
    orient_triangles(mesh, verts, tris)
    normals = [[0.0, 0.0, 0.0] for _ in verts]
    for ids, _uvs, _tex in tris:
        a, b, c = (verts[i]['p'] for i in ids)
        face = norm(cross(sub(b, a), sub(c, a)))
        for idx in ids:
            normals[idx][0] += face[0]
            normals[idx][1] += face[1]
            normals[idx][2] += face[2]
    for v, normal in zip(verts, normals):
        n = v['n'] or 1
        v['rgb'] = tuple(max(0, min(255, int(round(c / n * 255.0)))) for c in v['c'])
        v['nrm'] = norm(normal)
    return verts, tris, scale


def write_preview(verts, tris, path):
    width, height = 320, 400
    img = bytearray([168, 172, 180] * width * height)
    depth = [-1e9] * (width * height)
    # Front view: x right, y up, camera looks toward -Z after the face map? Face is +Z if z=-blender_y and face was -Y.
    def project(p):
        x, y, z = p
        sx = int(width * 0.5 + x * 0.42)
        sy = int(height - 16 - y * 0.58)
        return sx, sy, z

    def edge(a, b, c):
        return (c[0] - a[0]) * (b[1] - a[1]) - (c[1] - a[1]) * (b[0] - a[0])

    for tri in tris:
        ids = tri[0] if isinstance(tri, tuple) else tri
        pts = [project(verts[i]['p']) for i in ids]
        area = edge(pts[0], pts[1], pts[2])
        if abs(area) < 1e-3:
            continue
        minx = max(0, min(p[0] for p in pts))
        maxx = min(width - 1, max(p[0] for p in pts))
        miny = max(0, min(p[1] for p in pts))
        maxy = min(height - 1, max(p[1] for p in pts))
        cols = [verts[i]['rgb'] for i in ids]
        for y in range(miny, maxy + 1):
            for x in range(minx, maxx + 1):
                w0 = edge(pts[1], pts[2], (x, y, 0))
                w1 = edge(pts[2], pts[0], (x, y, 0))
                w2 = edge(pts[0], pts[1], (x, y, 0))
                if area < 0:
                    w0, w1, w2, area_s = -w0, -w1, -w2, -area
                else:
                    area_s = area
                if w0 < 0 or w1 < 0 or w2 < 0:
                    continue
                z = (w0 * pts[0][2] + w1 * pts[1][2] + w2 * pts[2][2]) / area_s
                at = y * width + x
                if z < depth[at]:
                    continue
                depth[at] = z
                r = int((w0 * cols[0][0] + w1 * cols[1][0] + w2 * cols[2][0]) / area_s)
                g = int((w0 * cols[0][1] + w1 * cols[1][1] + w2 * cols[2][1]) / area_s)
                b = int((w0 * cols[0][2] + w1 * cols[1][2] + w2 * cols[2][2]) / area_s)
                img[at * 3:at * 3 + 3] = bytes((r, g, b))
    path.write_bytes(f'P6\n{width} {height}\n255\n'.encode() + img)


def combine_shade():
    # G_CC_SHADE: 0, 0, 0, SHADE, 0, 0, 0, SHADE for both cycles.
    # Values match the libultra mux encoding used by this port.
    return 0xFCFFFFFF, 0xFFFE793C


def geometry_mode():
    clear = 0x00020000 | 0x00000600  # lighting and both cull faces
    sett = 0x00000001 | 0x00000004 | 0x00200000  # z, shade, smooth
    w0 = 0xD9000000 | ((~clear) & 0x00FFFFFF)
    return w0, sett


def pack_vtx(p, uv, normal, size):
    x, y, z = (int(round(v)) for v in p)
    for v in (x, y, z):
        if v < -32768 or v > 32767:
            raise SystemExit(f'vertex {p} is outside the N64 range')
    s = int(round(uv[0] * (size - 1) * 32.0))
    t = int(round((1.0 - uv[1]) * (size - 1) * 32.0))
    s = max(-32768, min(32767, s))
    t = max(-32768, min(32767, t))
    nx, ny, nz = normal
    return struct.pack('>hhhHhhbbbB', x, y, z, 0, s, t, nx, ny, nz, 255)


def build_joint_dl(data, joint, verts, tris, inverses, textures):
    """Append one joint display list. Returns (dl_offset, new_reloc_slots)."""
    groups = {'body': [], 'eye': []}
    for tri in tris:
        if tri_joint(tri, verts) != joint:
            continue
        groups[tri[2] if tri[2] in groups else 'body'].append(tri)
    if not any(groups.values()):
        off = len(data)
        data += struct.pack('>II', 0xDF000000, 0)
        return off, []

    slots = []
    dl = bytearray()
    gw0, gw1 = geometry_mode_lit()
    cw0, cw1 = combine_modulate()
    dl += struct.pack('>II', 0xE7000000, 0)
    # Same light words Captain Falcon's joint lists use.
    dl += struct.pack('>II', 0xDB0A0000, 0xFFFFFF00)
    dl += struct.pack('>II', 0xDB0A0004, 0xFFFFFF00)
    dl += struct.pack('>II', 0xDB0A0018, 0x8C8C8C00)
    dl += struct.pack('>II', 0xDB0A001C, 0x8C8C8C00)
    dl += struct.pack('>II', 0xE3000A01, 0x00100000)  # 2 cycles: the second one lights and fades with the environment colour
    dl += struct.pack('>II', gw0, gw1)
    dl += struct.pack('>II', cw0, cw1)

    for tex_name in ('body', 'eye'):
        used_tris = groups[tex_name]
        if not used_tris:
            continue
        tex = textures[tex_name]
        load_ci4(dl, slots, tex['pal_word'], tex['tex_word'], tex['size'], tex['size'])
        # Share corners that meet at the same vertex and UV. Smooth normals
        # keep the current silhouette and cut the per-triangle vertex loads
        # that were slowing the match down.
        smooth = {}
        for ids, _uvs, _tex in used_tris:
            a, b, c = (verts[i]['p'] for i in ids)
            face = norm(cross(sub(b, a), sub(c, a)))
            for idx in ids:
                acc = smooth.setdefault(idx, [0.0, 0.0, 0.0])
                acc[0] += face[0]
                acc[1] += face[1]
                acc[2] += face[2]
        local = []
        remap = {}
        used = []
        for ids, uvs, _tex in used_tris:
            corners = []
            for idx, uv in zip(ids, uvs):
                key = (idx, round(uv[0], 5), round(uv[1], 5))
                if key not in remap:
                    lp = apply_row(verts[idx]['p'], inverses[joint])
                    nn = local_normal(norm(smooth[idx]), inverses[joint])
                    remap[key] = len(local)
                    local.append((lp, uv, nn, tex['size']))
                corners.append(remap[key])
            used.append(corners)
        cache = []
        pending = []

        def flush():
            nonlocal cache, pending
            if not pending:
                return
            vtx_off = len(data)
            n = len(cache)
            for src in cache:
                data.extend(pack_vtx(*local[src]))
            w0 = 0x01000000 | (n << 12) | (n << 1)
            dl.extend(struct.pack('>II', w0, 0))
            slots.append(('vtx', len(dl) - 4, vtx_off))
            i = 0
            while i < len(pending):
                t0 = pending[i]
                if i + 1 < len(pending):
                    t1 = pending[i + 1]
                    tw0 = 0x06000000 | (t0[0] * 2 << 16) | (t0[1] * 2 << 8) | (t0[2] * 2)
                    tw1 = (t1[0] * 2 << 16) | (t1[1] * 2 << 8) | (t1[2] * 2)
                    dl.extend(struct.pack('>II', tw0, tw1))
                    i += 2
                else:
                    tw0 = 0x05000000 | (t0[0] * 2 << 16) | (t0[1] * 2 << 8) | (t0[2] * 2)
                    dl.extend(struct.pack('>II', tw0, 0))
                    i += 1
            cache = []
            pending = []

        for corners in used:
            missing = [c for c in corners if c not in cache]
            if pending and len(cache) + len(missing) > 30:
                flush()
            for c in corners:
                if c not in cache:
                    cache.append(c)
            pending.append(tuple(cache.index(c) for c in corners))
        flush()

    dl += struct.pack('>II', 0xE7000000, 0)
    dl += struct.pack('>II', 0xE3001001, 0)  # texture LUT off
    dl += struct.pack('>II', 0xDF000000, 0)
    dl_off = len(data)
    reloc = []
    for kind, rel, target in slots:
        word = target // 4 if kind == 'vtx' else target
        reloc.append(((dl_off + rel) // 4, word))
    data += dl
    if len(data) % 4:
        data += bytes(4 - len(data) % 4)
    return dl_off, reloc


def tri_ids(tri):
    return tri[0] if isinstance(tri, tuple) else tri


def tri_joint(tri, verts):
    counts = {}
    for idx in tri_ids(tri):
        j = verts[idx]['j']
        counts[j] = counts.get(j, 0) + 1
    return max(counts, key=counts.get)


def rgba5551(r, g, b, a=255):
    return ((r >> 3) << 11) | ((g >> 3) << 6) | ((b >> 3) << 1) | (1 if a >= 128 else 0)


def remap_eye_uv(uv):
    u, v = uv
    if u < 0.6:
        u0, u1, v0, v1 = EYE_BASE_UV
        return ((u - u0) / (u1 - u0) * 0.5, (v - v0) / (v1 - v0))
    u0, u1, v0, v1 = EYE_HIGH_UV
    return (0.5 + (u - u0) / (u1 - u0) * 0.5, (v - v0) / (v1 - v0))


def crop_uv(img, bounds):
    w, h = img.size
    u0, u1, v0, v1 = bounds
    left = max(0, int(u0 * (w - 1)) - 1)
    right = min(w, int(u1 * (w - 1)) + 2)
    top = max(0, int((1.0 - v1) * (h - 1)) - 1)
    bottom = min(h, int((1.0 - v0) * (h - 1)) + 2)
    return img.crop((left, top, right, bottom))


def build_body_image():
    from PIL import Image
    return Image.open(TEX / 'Robert_Texture.png').convert('RGBA')


def build_eye_image():
    from PIL import Image
    base = crop_uv(Image.open(TEX / 'Robert_Eye_Base.png').convert('RGBA'), EYE_BASE_UV)
    highlight = crop_uv(Image.open(TEX / 'Robert_Eye_Highlight.png').convert('RGBA'), EYE_HIGH_UV)
    canvas = Image.new('RGBA', (EYE_SIZE, EYE_SIZE), (0, 0, 0, 255))
    half = EYE_SIZE // 2
    canvas.paste(base.resize((half, EYE_SIZE), Image.Resampling.BOX), (0, 0), base.resize((half, EYE_SIZE), Image.Resampling.BOX))
    canvas.paste(
        highlight.resize((half, EYE_SIZE), Image.Resampling.BOX),
        (half, 0),
        highlight.resize((half, EYE_SIZE), Image.Resampling.BOX),
    )
    return canvas


def body_palette_samples(mesh):
    from PIL import Image
    atlas = Image.open(TEX / 'Robert_Texture.png').convert('RGB')
    w, h = atlas.size
    samples = []
    for part in mesh['meshes']:
        if part['name'] == 'Robert_Eye':
            continue
        for tri in part['tris']:
            for u, v in tri.get('uv') or []:
                x = min(w - 1, max(0, int(u * (w - 1))))
                y = min(h - 1, max(0, int((1.0 - v) * (h - 1))))
                samples.append(atlas.getpixel((x, y)))
    return samples


def quantize_ci4(img, size, samples=None):
    from PIL import Image
    img = img.convert('RGB').resize((size, size), Image.Resampling.BOX)
    if samples:
        palette = [c for rgb in BODY_PALETTE for c in rgb]
        palette += [0] * (48 - len(palette))
        pal_img = Image.new('P', img.size)
        pal_img.putpalette(palette)
        src = list(img.getdata())
        mapped = []
        for r, g, b in src:
            best = 0
            best_d = 1 << 30
            for i, (pr, pg, pb) in enumerate(BODY_PALETTE):
                d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
                if d < best_d:
                    best = i
                    best_d = d
            mapped.append(best)
        pal_img.putdata(mapped)
    else:
        pal_img = img.quantize(colors=16, method=Image.Quantize.MEDIANCUT)
        palette = list(pal_img.getpalette() or [])
        palette += [0] * (48 - len(palette))
    pal = bytearray()
    for i in range(16):
        r, g, b = palette[i * 3:i * 3 + 3]
        pal += struct.pack('>H', rgba5551(r, g, b))
    pixels = list(pal_img.getdata())
    packed = bytearray()
    for i in range(0, len(pixels), 2):
        packed.append(((pixels[i] & 15) << 4) | (pixels[i + 1] & 15))
    if len(packed) % 8:
        packed += bytes(8 - len(packed) % 8)
    return bytes(pal), bytes(packed)


def combine_modulate():
    # Same combiner Captain Falcon uses on his textured joint lists.
    return 0xFC127E05, 0xFF17F3FF


def geometry_mode_lit():
    # F3DEX2: keep back faces culled, and use smooth shading on the shared vertices.
    clear = 0x00000200  # G_CULL_FRONT
    sett = 0x00020000 | 0x00000400 | 0x00200000 | 0x00000001 | 0x00000004
    w0 = 0xD9000000 | ((~clear) & 0x00FFFFFF)
    return w0, sett


def load_ci4(dl, slots, pal_word, tex_word, width, height):
    """Append a CI4 palette and texture load. Pointers are filled by reloc slots."""
    # gsDPSetTextureLUT(G_TT_RGBA16)
    dl += struct.pack('>II', 0xE3001001, 0x00008000)
    # gsDPLoadTLUT_pal16(0, pal)
    dl += struct.pack('>II', 0xFD100000, 0)
    slots.append(('img', len(dl) - 4, pal_word))
    dl += struct.pack('>II', 0xE8000000, 0)
    dl += struct.pack('>II', 0xF5000100, 0x07000000)
    dl += struct.pack('>II', 0xE6000000, 0)
    dl += struct.pack('>II', 0xF0000000, 0x0703C000)
    dl += struct.pack('>II', 0xE7000000, 0)
    # gsDPLoadTextureBlock_4b
    dl += struct.pack('>II', 0xFD500000, 0)
    slots.append(('img', len(dl) - 4, tex_word))
    masks = max(0, width.bit_length() - 1)
    maskt = max(0, height.bit_length() - 1)
    dl += struct.pack('>II', 0xF5500000 | (2 << 19), 0x07000000 | (2 << 18) | (maskt << 14) | (2 << 8) | (masks << 4))
    dl += struct.pack('>II', 0xE6000000, 0)
    lrs = ((width * height + 3) >> 2) - 1
    words = max(1, width // 16)
    dxt = ((1 << 11) + words - 1) // words
    dl += struct.pack('>II', 0xF3000000, (7 << 24) | (lrs << 12) | dxt)
    dl += struct.pack('>II', 0xE7000000, 0)
    line = (((width >> 1) + 7) >> 3)
    dl += struct.pack('>II', 0xF5400000 | (line << 9), (2 << 18) | (maskt << 14) | (2 << 8) | (masks << 4))
    dl += struct.pack('>II', 0xF2000000, ((width - 1) << 14) | ((height - 1) << 2))
    # gsSPTexture(0xFFFF, 0xFFFF, 0, 0, 1) with the F3DEX2 enable bit used by fighter models.
    dl += struct.pack('>II', 0xD7000002, 0xFFFFFFFF)


def local_normal(normal, inverse):
    x, y, z = normal
    nx = x * inverse[0][0] + y * inverse[1][0] + z * inverse[2][0]
    ny = x * inverse[0][1] + y * inverse[1][1] + z * inverse[2][1]
    nz = x * inverse[0][2] + y * inverse[1][2] + z * inverse[2][2]
    length = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return (
        max(-128, min(127, int(round(nx / length * 127.0)))),
        max(-128, min(127, int(round(ny / length * 127.0)))),
        max(-128, min(127, int(round(nz / length * 127.0)))),
    )


def reloc_slots(data, intern):
    slots = []
    cur = intern
    seen = set()
    while cur != 0xFFFF and cur not in seen:
        seen.add(cur)
        word = struct.unpack_from('>I', data, cur * 4)[0]
        slots.append([cur, word & 0xFFFF])
        cur = (word >> 16) & 0xFFFF
    return slots


def write_chain(data, slots):
    for i, (slot, target) in enumerate(slots):
        nxt = slots[i + 1][0] if i + 1 < len(slots) else 0xFFFF
        struct.pack_into('>I', data, slot * 4, (nxt << 16) | (target & 0xFFFF))


def extern_slots(data, extern):
    slots = []
    cur = extern
    seen = set()
    while cur != 0xFFFF and cur not in seen:
        seen.add(cur)
        word = struct.unpack_from('>I', data, cur * 4)[0]
        slots.append([cur, word & 0xFFFF])
        cur = (word >> 16) & 0xFFFF
    return slots


def build_model(captain_model, intern, extern, deps):
    """Return model bytes and a companion geometry file.

    Joint display lists live in the companion so the skeleton file stays
    inside the 16-bit reloc range. The model jumps to those lists.
    """
    mesh = json.loads(MESH.read_text())
    joints = captain_joints(captain_model)
    verts, tris, scale = load_posed(mesh, joints)
    write_preview(verts, tris, PREVIEW)
    inverses = [invert_row(joints[j]) if joints[j] is not None else None for j in range(26)]

    companion = bytearray()
    textures = {}
    samples = body_palette_samples(mesh)
    for name, image, size in (
        ('body', bake_body_image(mesh), BODY_SIZE),
        ('eye', build_eye_image(), EYE_SIZE),
    ):
        pal, pixels = quantize_ci4(image, size, samples if name == 'body' else None)
        from PIL import Image
        image.convert('RGB').resize((size, size), Image.Resampling.BOX).save(
            (WORKSPACE / 'robert-downscale') / f'robert_{name}_src.png'
        )
        if len(companion) % 8:
            companion += bytes(8 - len(companion) % 8)
        pal_off = len(companion)
        companion += pal
        if len(companion) % 8:
            companion += bytes(8 - len(companion) % 8)
        tex_off = len(companion)
        companion += pixels
        textures[name] = {
            'size': size,
            'pal_word': pal_off // 4,
            'tex_word': tex_off // 4,
        }

    built = {}
    counts = {}
    companion_slots = []
    for joint in JOINTS_WITH_DL:
        dl_off, reloc = build_joint_dl(companion, joint, verts, tris, inverses, textures)
        built[joint] = dl_off
        companion_slots.extend(reloc)
        counts[joint] = sum(1 for tri in tris if tri_joint(tri, verts) == joint)
    if companion_slots:
        # Companion has no prior chain. intern points at the first vertex slot.
        write_chain(companion, companion_slots)
        companion_intern = companion_slots[0][0]
    else:
        companion_intern = 0xFFFF
    if len(companion) > 0x40000:
        raise SystemExit(f'Robert geometry is {len(companion)} bytes, past the 16-bit reloc limit')

    data = bytearray(captain_model)
    if len(data) % 4:
        data += bytes(4 - len(data) % 4)
    slots = reloc_slots(data, intern)
    slot_at = {slot: i for i, (slot, _t) in enumerate(slots)}
    ext = extern_slots(data, extern)
    dep_index = len(deps)
    new_deps = list(deps)
    for tree in (HI_TREE, LO_TREE):
        for joint in range(26):
            off = tree + joint * 0x2C + 4
            word = off // 4
            if word not in slot_at:
                continue
            stub = len(data)
            if joint in built:
                data += struct.pack('>II', 0xDE000000, 0)
                data += struct.pack('>II', 0xDF000000, 0)
                ext.append([(stub + 4) // 4, built[joint] // 4])
                new_deps.append(0)  # companion file id filled in by the installer
            else:
                data += struct.pack('>II', 0xDF000000, 0)
            slots[slot_at[word]][1] = stub // 4
    write_chain(data, slots)
    write_chain(data, ext)
    new_extern = ext[0][0] if ext else 0xFFFF
    if len(data) > 0x40000:
        raise SystemExit(f'Robert model is {len(data)} bytes, past the 16-bit reloc limit')
    MODEL_OUT.write_bytes(data)
    (WORKSPACE / 'robert-downscale/robert_geom.bin').write_bytes(companion)
    ys = [v['p'][1] for v in verts]
    print(
        f'Robert model {len(data)} bytes, geometry {len(companion)} bytes, '
        f'scale {scale:.2f}, y {min(ys):.1f}..{max(ys):.1f}, joints {counts}'
    )
    return bytes(data), intern, new_extern, new_deps, bytes(companion), companion_intern, dep_index


if __name__ == '__main__':
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from install_pichu import payload
    pak = (WORKSPACE / 'smashremix-3ds/3ds/assets/reloc.pak').read_bytes()
    model, intern, extern, deps = payload(pak, 0x14C)
    build_model(model, intern, extern, deps)
