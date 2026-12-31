"""Build Robert from the local Melee Steve costume and Bearman's skin.

The Steve mesh stays in this machine's cooked assets. The public package
must not include the extracted costume or the generated model.
"""
import math
import struct
from pathlib import Path

from build_robert_model import (
    BODY_SIZE,
    HI_TREE,
    JOINTS_WITH_DL,
    LO_TREE,
    build_joint_dl,
    captain_joints,
    combine_modulate,
    extern_slots,
    geometry_mode_lit,
    invert_row,
    quantize_ci4,
    reloc_slots,
    write_chain,
)
from work_paths import WORKSPACE

DAT = WORKSPACE / 'steve/PlSvNr.dat'
SKIN = WORKSPACE / 'steve/bearman_skin.png'
PREVIEW = WORKSPACE / 'steve/steve_bind_preview.png'
MODEL_OUT = WORKSPACE / 'robert-downscale/robert_model.bin'
GEOM_OUT = WORKSPACE / 'robert-downscale/robert_geom.bin'
SKIN_TEX = 0x48800
ROOT_JOINT = 0x4C800
# Feet on the ground, Minecraft proportions kept. Height matches the other fighters.
TARGET_HEIGHT = 620.0
TARGET_Z = -20.0

# Steve joint -> Falcon joint. Negative X is Falcon's joint-10 side.
JOINT_MAP = {
    0x4CB50: 8,   # head
    0x4CA00: 2,   # body
    0x4CD10: 4,   # arm on +X
    0x4D020: 10,  # arm on -X
    0x4D2C0: 16,  # leg on +X
    0x4D480: 21,  # leg on -X
}
ARM_JOINTS = {0x4CD10, 0x4D020}


def _dat():
    raw = DAT.read_bytes()
    base = 0x20
    data_size = struct.unpack_from('>I', raw, 4)[0]
    reloc_count = struct.unpack_from('>I', raw, 8)[0]
    relocs = set(struct.unpack_from('>' + 'I' * reloc_count, raw, base + data_size))
    return raw, base, relocs


def extract_body():
    """Return Steve body triangles as (position, uv, steve_joint)."""
    raw, base, relocs = _dat()

    def u32(off):
        return struct.unpack_from('>I', raw, base + off)[0]

    def u16(off):
        return struct.unpack_from('>H', raw, base + off)[0]

    def s16(off):
        return struct.unpack_from('>h', raw, base + off)[0]

    def f32(off):
        return struct.unpack_from('>f', raw, base + off)[0]

    def prel(off):
        return u32(off) if off in relocs else 0

    def mat_mul(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]

    def local_mtx(off):
        rx, ry, rz = f32(off + 0x14), f32(off + 0x18), f32(off + 0x1C)
        sx, sy, sz = f32(off + 0x20), f32(off + 0x24), f32(off + 0x28)
        tx, ty, tz = f32(off + 0x2C), f32(off + 0x30), f32(off + 0x34)
        cx, sxn = math.cos(rx), math.sin(rx)
        cy, syn = math.cos(ry), math.sin(ry)
        cz, szn = math.cos(rz), math.sin(rz)
        rxm = [[1, 0, 0, 0], [0, cx, -sxn, 0], [0, sxn, cx, 0], [0, 0, 0, 1]]
        rym = [[cy, 0, syn, 0], [0, 1, 0, 0], [-syn, 0, cy, 0], [0, 0, 0, 1]]
        rzm = [[cz, -szn, 0, 0], [szn, cz, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
        rot = mat_mul(rzm, mat_mul(rym, rxm))
        scale = [[sx, 0, 0, 0], [0, sy, 0, 0], [0, 0, sz, 0], [0, 0, 0, 1]]
        trans = [[1, 0, 0, tx], [0, 1, 0, ty], [0, 0, 1, tz], [0, 0, 0, 1]]
        return mat_mul(trans, mat_mul(rot, scale))

    parent = {}

    def walk(off, par):
        if not off or off in parent:
            return
        parent[off] = par
        walk(prel(off + 8), off)
        walk(prel(off + 0x0C), par)

    walk(ROOT_JOINT, 0)
    world = {}

    def world_of(off):
        if off in world:
            return world[off]
        loc = local_mtx(off)
        world[off] = loc if not parent[off] else mat_mul(world_of(parent[off]), loc)
        return world[off]

    for off in list(parent):
        world_of(off)

    def xform(m, p):
        x, y, z = p
        return (
            m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
            m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
            m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3],
        )

    def attrs(pobj):
        out = []
        attr = prel(pobj + 8)
        while attr and u32(attr) != 0xFF:
            out.append({
                'attr': u32(attr),
                'type': u32(attr + 4),
                'ctype': u32(attr + 12),
                'frac': raw[base + attr + 16],
                'stride': u16(attr + 18),
                'data': prel(attr + 0x14),
            })
            attr += 0x18
        return out

    def envelopes(pobj):
        lists = []
        arr = prel(pobj + 0x14)
        i = 0
        while (arr + i * 4) in relocs and i < 80:
            desc = prel(arr + i * 4)
            binds = []
            while desc and prel(desc):
                binds.append(prel(desc))
                desc += 8
            lists.append(binds)
            i += 1
        return lists

    def read_pos(attr, index):
        off = attr['data'] + index * attr['stride']
        if attr['ctype'] == 4:
            return (f32(off), f32(off + 4), f32(off + 8))
        scale = 1.0 / (1 << attr['frac']) if attr['frac'] else 1.0
        return (s16(off) * scale, s16(off + 2) * scale, s16(off + 4) * scale)

    def read_uv(attr, index):
        off = attr['data'] + index * attr['stride']
        scale = 1.0 / (1 << attr['frac']) if attr['frac'] else 1.0
        if attr['ctype'] == 4:
            return (f32(off), f32(off + 4))
        if attr['ctype'] == 3:
            return (s16(off) * scale, s16(off + 2) * scale)
        if attr['ctype'] == 0:
            return (raw[base + off] * scale, raw[base + off + 1] * scale)
        if attr['ctype'] == 1:
            return (
                struct.unpack_from('>b', raw, base + off)[0] * scale,
                struct.unpack_from('>b', raw, base + off + 1)[0] * scale,
            )
        raise SystemExit(f'unsupported Steve UV format {attr}')

    tris = []
    pivots = {}
    for joint in parent:
        pivots[joint] = (world[joint][0][3], world[joint][1][3], world[joint][2][3])
        dobj = prel(joint + 0x10)
        while dobj:
            mobj = prel(dobj + 8)
            image = prel(prel(mobj + 8) + 0x4C)
            pobj = prel(dobj + 0x0C)
            while pobj:
                if prel(image) == SKIN_TEX:
                    attr_list = attrs(pobj)
                    by_attr = {item['attr']: item for item in attr_list}
                    envs = envelopes(pobj)
                    dl = prel(pobj + 0x10)
                    blob = raw[base + dl:base + dl + u16(pobj + 0x0E) * 32]
                    i = 0
                    while i < len(blob):
                        op = blob[i]
                        if op == 0:
                            i += 1
                            continue
                        cmd = op & 0xF8
                        if cmd not in (0x80, 0x90, 0x98, 0xA0):
                            break
                        count = struct.unpack_from('>H', blob, i + 1)[0]
                        i += 3
                        verts = []
                        for _ in range(count):
                            rec = {}
                            for item in attr_list:
                                if item['type'] == 3:
                                    val = struct.unpack_from('>H', blob, i)[0]
                                    i += 2
                                else:
                                    val = blob[i]
                                    i += 1
                                rec[item['attr']] = val
                            pos = read_pos(by_attr[9], rec[9])
                            uv = read_uv(by_attr[13], rec[13])
                            steve_joint = envs[rec.get(0, 0) // 3][0]
                            pos = xform(world_of(steve_joint), pos)
                            verts.append((pos, uv, steve_joint))
                        if cmd == 0x90:
                            for k in range(0, count, 3):
                                tris.append(verts[k:k + 3])
                        elif cmd == 0x98:
                            for k in range(count - 2):
                                tri = (verts[k], verts[k + 1], verts[k + 2]) if k % 2 == 0 else (verts[k + 1], verts[k], verts[k + 2])
                                tris.append(list(tri))
                        elif cmd == 0xA0:
                            for k in range(1, count - 1):
                                tris.append([verts[0], verts[k], verts[k + 1]])
                        elif cmd == 0x80:
                            for k in range(0, count, 4):
                                tris.append(verts[k:k + 3])
                                tris.append([verts[k], verts[k + 2], verts[k + 3]])
                pobj = prel(pobj + 4)
            dobj = prel(dobj + 4)
    if len(tris) < 72:
        raise SystemExit(f'Steve body has {len(tris)} triangles')
    return tris, pivots


def _norm(v):
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / length, v[1] / length, v[2] / length)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def rotate_onto(point, origin, src, dst):
    src = _norm(src)
    dst = _norm(dst)
    axis = _cross(src, dst)
    cosine = max(-1.0, min(1.0, _dot(src, dst)))
    sine = math.sqrt(axis[0] ** 2 + axis[1] ** 2 + axis[2] ** 2)
    rel = (point[0] - origin[0], point[1] - origin[1], point[2] - origin[2])
    if sine < 1e-6:
        if cosine > 0:
            return point
        axis = _norm(_cross(src, (0.0, 1.0, 0.0) if abs(src[1]) < 0.9 else (1.0, 0.0, 0.0)))
        # 180 degree turn around axis
        proj = _dot(rel, axis)
        return (
            origin[0] + 2 * proj * axis[0] - rel[0],
            origin[1] + 2 * proj * axis[1] - rel[1],
            origin[2] + 2 * proj * axis[2] - rel[2],
        )
    axis = (axis[0] / sine, axis[1] / sine, axis[2] / sine)
    # Rodrigues
    cross = _cross(axis, rel)
    dot = _dot(axis, rel)
    out = (
        rel[0] * cosine + cross[0] * sine + axis[0] * dot * (1 - cosine),
        rel[1] * cosine + cross[1] * sine + axis[1] * dot * (1 - cosine),
        rel[2] * cosine + cross[2] * sine + axis[2] * dot * (1 - cosine),
    )
    return (origin[0] + out[0], origin[1] + out[1], origin[2] + out[2])


def joint_pos(joints, index):
    m = joints[index]
    return (m[3][0], m[3][1], m[3][2])


def _frame(origin, tip, up_hint=(0.0, 1.0, 0.0)):
    axis = _norm((tip[0] - origin[0], tip[1] - origin[1], tip[2] - origin[2]))
    side = _cross(up_hint, axis)
    if _dot(side, side) < 1e-6:
        side = _cross((1.0, 0.0, 0.0), axis)
    side = _norm(side)
    up = _norm(_cross(axis, side))
    return origin, axis, up, side


def _map_box(pos, src_origin, src_axis, src_up, src_side, src_len, src_up_half, src_side_half, frame, dst_len, dst_up_half, dst_side_half):
    rel = (pos[0] - src_origin[0], pos[1] - src_origin[1], pos[2] - src_origin[2])
    along = _dot(rel, src_axis) / src_len
    up = _dot(rel, src_up) / src_up_half
    side = _dot(rel, src_side) / src_side_half
    origin, axis, dst_up, dst_side = frame
    return (
        origin[0] + axis[0] * along * dst_len + dst_up[0] * up * dst_up_half + dst_side[0] * side * dst_side_half,
        origin[1] + axis[1] * along * dst_len + dst_up[1] * up * dst_up_half + dst_side[1] * side * dst_side_half,
        origin[2] + axis[2] * along * dst_len + dst_up[2] * up * dst_up_half + dst_side[2] * side * dst_side_half,
    )


def pose_body(tris, pivots, joints):
    """Fit each Steve box onto the Falcon joint it follows.

    The boxes keep Steve's block shape. Lengths follow Falcon so the parts
    stay attached when his joints move.
    """
    # Steve boxes, measured from the costume. Pivot is the end that meets the joint.
    specs = {
        0x4CB50: {  # head, pivot at the neck
            'origin': (0.0, 12.0, 0.0),
            'axis': (0.0, 1.0, 0.0),
            'up': (0.0, 0.0, 1.0),
            'side': (1.0, 0.0, 0.0),
            'len': 4.0,
            'up_half': 2.0,
            'side_half': 2.0,
            'frame': ((0.0, 528.0, -24.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
            'dst_len': 132.0,
            'dst_up': 66.0,
            'dst_side': 66.0,
        },
        0x4CA00: {  # body, pivot at the hips
            'origin': (0.0, 6.0, 0.0),
            'axis': (0.0, 1.0, 0.0),
            'up': (0.0, 0.0, 1.0),
            'side': (1.0, 0.0, 0.0),
            'len': 6.0,
            'up_half': 1.0,
            'side_half': 2.0,
            'frame': ((0.0, 348.0, -24.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
            'dst_len': 190.0,
            'dst_up': 36.0,
            'dst_side': 62.0,
        },
    }
    for steve, hip, foot, side_sign in (
        (0x4D2C0, 16, 19, 1.0),
        (0x4D480, 21, 24, -1.0),
    ):
        hip_p = joint_pos(joints, hip)
        foot_p = joint_pos(joints, foot)
        length = math.sqrt(sum((foot_p[i] - hip_p[i]) ** 2 for i in range(3)))
        specs[steve] = {
            'origin': (side_sign * 1.0, 6.0, 0.0),
            'axis': (0.0, -1.0, 0.0),
            'up': (0.0, 0.0, 1.0),
            'side': (side_sign, 0.0, 0.0),
            'len': 6.0,
            'up_half': 1.0,
            'side_half': 1.0,
            'frame': _frame(hip_p, foot_p),
            'dst_len': length,
            'dst_up': 34.0,
            'dst_side': 34.0,
        }
    for steve, shoulder, hand, side_sign in (
        (0x4CD10, 4, 6, 1.0),
        (0x4D020, 10, 12, -1.0),
    ):
        shoulder_p = joint_pos(joints, shoulder)
        hand_p = joint_pos(joints, hand)
        length = math.sqrt(sum((hand_p[i] - shoulder_p[i]) ** 2 for i in range(3)))
        specs[steve] = {
            'origin': (side_sign * 2.0, 11.0, 0.0),
            'axis': (side_sign, 0.0, 0.0),
            'up': (0.0, 1.0, 0.0),
            'side': (0.0, 0.0, side_sign),
            'len': 6.0,
            'up_half': 1.0,
            'side_half': 1.0,
            'frame': _frame(shoulder_p, hand_p),
            'dst_len': length,
            'dst_up': 32.0,
            'dst_side': 32.0,
        }

    verts = []
    out_tris = []
    index = {}
    from PIL import Image
    skin = Image.open(SKIN).convert('RGBA')

    def vert_id(pos, uv, steve_joint):
        key = (round(pos[0], 3), round(pos[1], 3), round(pos[2], 3), round(uv[0], 4), round(uv[1], 4), steve_joint)
        if key in index:
            return index[key]
        px = min(63, max(0, int(round(uv[0] * 63))))
        py = min(63, max(0, int(round(uv[1] * 63))))
        rgb = skin.getpixel((px, py))[:3]
        index[key] = len(verts)
        verts.append({
            'p': pos,
            'j': JOINT_MAP[steve_joint],
            'rgb': rgb,
            # pack_vtx treats V as bottom-up. Steve V is top-down.
            'uv': (uv[0], 1.0 - uv[1]),
        })
        return index[key]

    for tri in tris:
        ids = []
        uvs = []
        # Costume triangles face inward. Reverse them so back-face culling keeps the outside.
        for pos, uv, steve_joint in reversed(tri):
            spec = specs[steve_joint]
            posed = _map_box(
                pos,
                spec['origin'], spec['axis'], spec['up'], spec['side'],
                spec['len'], spec['up_half'], spec['side_half'],
                spec['frame'], spec['dst_len'], spec['dst_up'], spec['dst_side'],
            )
            ids.append(vert_id(posed, uv, steve_joint))
            uvs.append((uv[0], 1.0 - uv[1]))
        out_tris.append((tuple(ids), tuple(uvs), 'body'))
    # Keep every face pointing out of its box so the port's back-face cull leaves it visible.
    centers = {}
    counts = {}
    for vert in verts:
        acc = centers.setdefault(vert['j'], [0.0, 0.0, 0.0])
        acc[0] += vert['p'][0]
        acc[1] += vert['p'][1]
        acc[2] += vert['p'][2]
        counts[vert['j']] = counts.get(vert['j'], 0) + 1
    fixed = []
    for ids, uvs, name in out_tris:
        joint = verts[ids[0]]['j']
        center = tuple(c / counts[joint] for c in centers[joint])
        pts = [verts[i]['p'] for i in ids]
        ax, ay, az = pts[0]
        bx, by, bz = pts[1]
        cx, cy, cz = pts[2]
        normal = (
            (by - ay) * (cz - az) - (bz - az) * (cy - ay),
            (bz - az) * (cx - ax) - (bx - ax) * (cz - az),
            (bx - ax) * (cy - ay) - (by - ay) * (cx - ax),
        )
        mid = tuple(sum(p[k] for p in pts) / 3 - center[k] for k in range(3))
        if normal[0] * mid[0] + normal[1] * mid[1] + normal[2] * mid[2] < 0:
            ids = (ids[0], ids[2], ids[1])
            uvs = (uvs[0], uvs[2], uvs[1])
        fixed.append((ids, uvs, name))
    return verts, fixed, 1.0



def write_preview(verts, tris, path):
    from PIL import Image, ImageDraw
    width, height = 280, 420
    img = Image.new('RGB', (width, height), (32, 32, 38))
    draw = ImageDraw.Draw(img)
    pts = [v['p'] for v in verts]
    minx, maxx = min(p[0] for p in pts), max(p[0] for p in pts)
    miny, maxy = min(p[1] for p in pts), max(p[1] for p in pts)
    span = max(maxx - minx, maxy - miny) or 1
    scale = (min(width, height) - 24) / span

    def project(p):
        return (12 + (p[0] - minx) * scale, height - 12 - (p[1] - miny) * scale, p[2])

    ordered = sorted(tris, key=lambda tri: sum(verts[i]['p'][2] for i in tri[0]) / 3)
    for ids, _uvs, _name in ordered:
        poly = [project(verts[i]['p'])[:2] for i in ids]
        cols = [verts[i]['rgb'] for i in ids]
        col = tuple(sum(c[k] for c in cols) // 3 for k in range(3))
        draw.polygon(poly, fill=col)
    img.save(path)


def skin_image():
    from PIL import Image
    img = Image.open(SKIN).convert('RGBA')
    if img.size != (64, 64):
        img = img.resize((64, 64), Image.Resampling.NEAREST)
    # Transparent texels become black so the CI4 palette stays opaque.
    bg = Image.new('RGBA', img.size, (0, 0, 0, 255))
    bg.alpha_composite(img)
    return bg.convert('RGB')


def build_model(captain_model, intern, extern, deps):
    """Return model bytes and a companion geometry file."""
    joints = captain_joints(captain_model)
    raw_tris, pivots = extract_body()
    verts, tris, scale = pose_body(raw_tris, pivots, joints)
    write_preview(verts, tris, PREVIEW)
    inverses = [invert_row(joints[j]) if joints[j] is not None else None for j in range(26)]

    companion = bytearray()
    textures = {}
    image = skin_image()
    pal, pixels = quantize_ci4(image, BODY_SIZE, None)
    image.save(str(WORKSPACE / 'steve/steve_skin_src.png'))
    pal_off = len(companion)
    companion += pal
    if len(companion) % 8:
        companion += bytes(8 - len(companion) % 8)
    tex_off = len(companion)
    companion += pixels
    textures['body'] = {
        'size': BODY_SIZE,
        'pal_word': pal_off // 4,
        'tex_word': tex_off // 4,
    }
    textures['eye'] = textures['body']

    built = {}
    counts = {}
    companion_slots = []
    for joint in JOINTS_WITH_DL:
        dl_off, reloc = build_joint_dl(companion, joint, verts, tris, inverses, textures)
        built[joint] = dl_off
        companion_slots.extend(reloc)
        counts[joint] = sum(1 for tri in tris if verts[tri[0][0]]['j'] == joint)
    if companion_slots:
        write_chain(companion, companion_slots)
        companion_intern = companion_slots[0][0]
    else:
        companion_intern = 0xFFFF
    if len(companion) > 0x40000:
        raise SystemExit(f'Steve geometry is {len(companion)} bytes, past the 16-bit reloc limit')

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
                new_deps.append(0)
            else:
                data += struct.pack('>II', 0xDF000000, 0)
            slots[slot_at[word]][1] = stub // 4
    write_chain(data, slots)
    write_chain(data, ext)
    new_extern = ext[0][0] if ext else 0xFFFF
    if len(data) > 0x40000:
        raise SystemExit(f'Steve model is {len(data)} bytes, past the 16-bit reloc limit')
    MODEL_OUT.parent.mkdir(parents=True, exist_ok=True)
    MODEL_OUT.write_bytes(data)
    GEOM_OUT.write_bytes(companion)
    ys = [v['p'][1] for v in verts]
    print(
        f'Steve model {len(data)} bytes, geometry {len(companion)} bytes, '
        f'scale {scale:.2f}, y {min(ys):.1f}..{max(ys):.1f}, tris {len(tris)}, joints {counts}'
    )
    return bytes(data), intern, new_extern, new_deps, bytes(companion), companion_intern, dep_index


if __name__ == '__main__':
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from install_pichu import payload
    pak = (WORKSPACE / 'smashremix-3ds/3ds/assets/reloc.pak').read_bytes()
    model, intern, extern, deps = payload(pak, 0x14C)
    build_model(model, intern, extern, deps)
