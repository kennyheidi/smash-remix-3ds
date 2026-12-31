"""Tifa's own up tilt, posed by hand: a kick straight up past her head that carries her off the floor. On Captain Falcon's skeleton.

A pose is written as directions of the bones in the world, (left of ahead, up) in degrees, on top of her stance. The foot she
stands on stays where it is; everything else follows from it. tifa_suplex.py builds on this.
"""
import importlib.util
import struct

import numpy as np

from build_gex_model import about, aim, euler, half, keep, near, toward
from build_robert_model import HI_TREE
from install_pichu import write_chain
from work_paths import WORKSPACE

def tool(name):
    """One of the workspace's tifa folder: Gex has tools of the same names."""
    spec = importlib.util.spec_from_file_location(f'tifa_{name}', WORKSPACE / f'tifa/{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FALCON = 0x14C
JOINTS = 25
PELVIS, CHEST, HEAD = 1, 2, 7
ARMS = {'left': (3, 5, 6), 'right': (9, 11, 12)}
LEGS = {'left': (15, 17, 18), 'right': (20, 22, 23)}

# Lean and turns are (pitch forward, yaw left, roll); limbs are (upper bone, lower bone).
GUARD = dict(la=((35, -50), (-25, 45)), ra=((-60, -55), (15, 40)))
STAND = ((25, -84), (18, -88))


def pose(leg, pelvis=(0, 0, 0), chest=(0, 0, 0), turn=0, stand=STAND, mix=1.0, toe=0.35, **arms):
    """`toe`: how far the kicking foot is stretched out along the leg."""
    return dict(leg=leg, toe=toe, pelvis=pelvis, chest=chest, turn=turn, stand=stand, mix=mix, **{**GUARD, **arms})


REST = pose(((0, -70), (0, -100)), mix=0.0, toe=0.0)


def high(leg, lift=0, **how):
    """A pose of the up tilt: `lift` is how far she hops, and the kicking foot is kept off the floor."""
    return dict(pose(leg, **how), lift=lift)


THROWN = dict(la=((60, -70), (40, -40)), ra=((-130, -35), (-110, 10)))     # the arms: flung down by the kick, wound up, out, crossed
WOUND = dict(la=((20, -30), (-40, 40)), ra=((-95, -60), (-40, 20)))
WIDE = dict(la=((110, 10), (95, 30)), ra=((-100, 0), (-85, 25)))
CROSSED = dict(la=((70, 5), (20, 40)), ra=((-150, -30), (-110, 0)))
# Up tilt: down low, then a kick straight up past her head that carries her off the floor.
UPTILT = [
    (0, dict(REST, lift=0)),
    (2, high(((-15, -45), (-10, -125)), pelvis=(20, -18, 0), chest=(14, -22, 0), stand=((34, -56), (4, -122)), **WOUND)),
    (4, high(((-8, 30), (-5, -55)), pelvis=(4, 20, 0), chest=(4, 0, 0), stand=((26, -68), (8, -104)), **WOUND)),
    (6, high(((-4, 70), (-4, 72)), 70, pelvis=(-34, 48, 6), chest=(-14, -18, 0), stand=((12, -86), (-6, -98)), toe=1.0, **THROWN)),
    (8, high(((-2, 82), (0, 86)), 130, pelvis=(-46, 58, 8), chest=(-18, -24, 0), stand=((14, -84), (-14, -104)), toe=1.0, **THROWN)),
    (10, high(((0, 90), (4, 96)), 120, pelvis=(-44, 60, 8), chest=(-14, -24, 0), stand=((14, -84), (-10, -100)), toe=1.0, **WIDE)),
    (12, high(((-4, 70), (-2, 66)), 60, pelvis=(-32, 50, 8), chest=(-8, -20, 0), stand=((14, -84), (2, -92)), toe=0.9, **WIDE)),
    (14, high(((-12, 45), (-8, -50)), pelvis=(-8, 30, 4), chest=(0, -10, 0), stand=((26, -70), (10, -100)), **CROSSED)),
    (18, high(((-15, -40), (-5, -105)), pelvis=(12, 8, 0), chest=(8, -4, 0), stand=((32, -62), (6, -112)), mix=0.9)),
    (22, high(((-6, -62), (-3, -96)), pelvis=(2, 4, 0), stand=((24, -80), (14, -90)), mix=0.5)),
    (26, dict(REST, lift=0)),
]
STANCE, STANCE_MOTION = 0x51, 4


class Body:
    """Her skeleton with the scales of build_tifa_model, in the first frame of her stance."""

    def __init__(self, pak, blob, scales):
        anim = tool('anim')
        from install_pichu import payload
        from install_robert_moves import motion_rows
        from tifa_anims import FIXED, convert
        rest = anim.rest(payload(pak, FALCON)[0], HI_TREE)
        self.parent, stack = [], []
        for depth, *_ in rest[:JOINTS]:
            depth &= 0xFFF
            del stack[depth:]
            self.parent.append(stack[-1] if stack else None)
            stack.append(len(self.parent) - 1)
        row = motion_rows(blob, 0x3E)[0][STANCE_MOTION]
        data, slots = convert(pak, row[0], row[2], 'sheik')
        slots = dict(slots)
        self.offset, self.scale, self.local = [], [], []
        for j in range(JOINTS):
            track = anim.play(data, slots[j] * 4, 0) if j in slots else {}
            offset = [track.get(k + 4, FIXED.get(j, rest[j][1:4])[k]) for k in range(3)]
            turn = [track.get(k, rest[j][4 + k]) for k in range(3)]
            self.offset.append(offset)
            self.scale.append(scales.get(j, (1, 1, 1)))
            self.local.append(np.array(anim.rot_row(*turn))[:3, :3].T)
        self.root = np.array(self.offset[0]) * self.scale[0]
        # Her stance is Sheik's, and that is played enlarged: without the same here she would change size going back to it.
        self.grown = anim.play(data, slots[0] * 4, 0).get(7, 1.0)
        self.step = [np.array(o) * s * self.grown for o, s in zip(self.offset, self.scale)]
        self.below = {b: [j for j in range(JOINTS) if b in self.line(j)] for b in range(JOINTS)}
        turns, places = self.world(self.local, self.root)
        boot = LEGS['right'][2]
        self.toes = turns[boot].T @ turns[boot + 1] @ np.array([1.0, 0, 0])      # the boot hangs one joint further down
        self.foot = places[LEGS['left'][2]]

    def line(self, j):
        out = [j]
        while self.parent[j] is not None:
            j = self.parent[j]
            out.append(j)
        return out

    def world(self, local, root):
        turns, places = [], []
        for j in range(JOINTS):
            p = self.parent[j]
            turns.append(local[j] if p is None else turns[p] @ local[j])
            places.append(np.array(root) if p is None else places[p] + turns[p] @ self.step[j])
        return turns, places

    def posed(self, how):
        """Local turns and the root's place."""
        if 'lift' not in how:
            return self.planted(how)
        how, boot = dict(how), LEGS['right'][2]
        for _ in range(14):
            local, root = self.planted(how)
            turns, places = self.world(local, root)
            if how['mix'] < 0.6 or min(places[boot][1], (places[boot] + turns[boot] @ self.toes * 70)[1]) > self.foot[1] - 4:
                break
            (a, b), (c, d) = how['leg']
            how['leg'] = (a, b + 5), (c, d + 1.5)
        return local, root + (0, how['lift'], 0)

    def planted(self, how):
        turns, places = self.world(self.local, self.root)

        def swing(bone, by):
            for j in self.below[bone]:
                turns[j], places[j] = by @ turns[j], places[bone] + by @ (places[j] - places[bone])

        for bone, (pitch, yaw, roll) in ((PELVIS, how['pelvis']), (CHEST, how['chest'])):
            swing(bone, about((0, 1, 0), yaw) @ about((1, 0, 0), pitch) @ about((0, 0, 1), roll))
        ahead = sum(how[k][1] for k in ('pelvis', 'chest'))
        swing(HEAD, about((1, 0, 0), -0.6 * (how['pelvis'][0] + how['chest'][0])) @ about((0, 1, 0), -0.8 * ahead))
        for limb, ways in ((ARMS['left'], how['la']), (ARMS['right'], how['ra']), (LEGS['left'], how['stand']), (LEGS['right'], how['leg'])):
            for a, b, way in zip(limb, limb[1:], ways):
                swing(a, aim(places[b] - places[a], toward(*way)))
        a, b = LEGS['right'][1:]
        shin, toes = places[b] - places[a], turns[b] @ self.toes
        swing(b, aim(toes, toes * (1 - how['toe']) + shin / np.linalg.norm(shin) * how['toe']))
        # The sole of the standing foot lies on the ground as in her stance.
        foot = LEGS['left'][2]
        swing(foot, self.sole @ turns[foot].T)
        local = []
        for j in range(JOINTS):
            p = self.parent[j]
            want = turns[j] if p is None else turns[p].T @ turns[j]
            u, _, v = np.linalg.svd(self.local[j] * (1 - how['mix']) + want * how['mix'])
            local.append(u @ v)
        local[0] = about((0, 1, 0), how['turn']) @ local[0]
        _, places = self.world(local, self.root)
        return local, self.root + self.foot - places[foot]

    @property
    def sole(self):
        return self.world(self.local, self.root)[0][LEGS['left'][2]]


def between(keys, t):
    for (a, one), (b, two) in zip(keys, keys[1:]):
        if a <= t <= b:
            f = (t - a) / (b - a)
            blend = lambda x, y: tuple(blend(p, q) for p, q in zip(x, y)) if isinstance(x, tuple) else x + (y - x) * f
            return {k: blend(one[k], two[k]) for k in one}
    return keys[-1][1]


def animation(body, keys, held=None):
    """An animation file with a key wherever straight lines are not enough. Offsets are Falcon's: the attributes scale them.
    `held` gives turn and place of whoever she has at a moment; they hang on the joint after hers."""
    times = list(range(keys[-1][0] + 1))
    moments = [body.posed(between(keys, t)) for t in times]
    turns = [[euler(m) for m in local] for local, _ in moments]
    for i in range(1, len(turns)):
        for j in range(JOINTS):
            turns[i][j] = near(turns[i][j], turns[i - 1][j])
    out, slots = bytearray((JOINTS + (held is not None)) * 4), []
    for j in range(JOINTS):
        rows = [[half(v * 512) for v in t[j]] for t in turns]
        flags, slack = 0b111, (7, 7, 7)
        words = [10 << 11 | (0b1110111 if j else 0b1111110111) << 1]
        if j == 0:
            rows = [r + [half(place[k] / body.scale[0][k] * 4) for k in range(3)] for r, (_, place) in zip(rows, moments)]
            flags, slack = 0b1110111, (5, 5, 5, 8, 8, 8)
            words += rows[0] + [half(body.grown * 4096)] * 3
        else:
            words += rows[0] + [half(v * 4) for v in body.offset[j]]
        last = 0
        if all(r == rows[0] for r in rows):
            words += [1 << 11 | 1, times[-1]]
        else:
            for i in keep(rows, times, slack)[1:]:
                words += [2 << 11 | flags << 1 | 1, times[i] - times[last], *rows[i]]
                last = i
        words.append(0)
        slots.append((j, len(out) // 4))
        out += struct.pack(f'>{len(words)}H', *(w & 0xFFFF for w in words))
        out += bytes(-len(out) % 4)
    if held is not None:
        rows, last = [], np.zeros(3)
        for t, (local, root) in zip(times, moments):
            turn, place = held(t, (local, root), between(keys, t))
            last = near(euler(local[0].T @ turn), last)
            rows.append([half(v * 512) for v in last] + [half(v * 4) for v in local[0].T @ (place - root) / body.grown])
        words, at = [10 << 11 | 0b1110111 << 1, *rows[0]], 0
        for i in keep(rows, times, (9, 9, 9, 14, 14, 14))[1:]:
            words += [2 << 11 | 0b1110111 << 1 | 1, times[i] - times[at], *rows[i]]
            at = i
        words.append(0)
        slots.append((JOINTS, len(out) // 4))
        out += struct.pack(f'>{len(words)}H', *(w & 0xFFFF for w in words))
        out += bytes(-len(out) % 4)
    write_chain(out, slots)
    return bytes(out), slots


def animations(pak, blob, scales):
    body = Body(pak, blob, scales)
    return [animation(body, keys) for keys in (UPTILT,)]
