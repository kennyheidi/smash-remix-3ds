"""Tifa's down special, posed by hand like her up tilt (tifa_kicks.py): a lunge that grabs whoever is before her, and a suplex:
she leaps up and back with them, slams them down head first behind her, and springs over onto her feet.

GRAB and SUPLEX are lists of (frame, pose); VICTIM says where whoever she has is, seen from her hips and turning over with her.
"""
import numpy as np

import tifa_kicks as kicks
from build_gex_model import about, aim, toward
from tifa_kicks import ARMS, CHEST, HEAD, JOINTS, LEGS, PELVIS

CATCH, LET_GO, SLAM, RELEASE = 9, 15, 23, 25      # frames of the grab, and of the suplex


def pose(right, left, pelvis=(0, 0, 0), chest=(0, 0, 0), flip=0, lift=0, ahead=0, on=0.0, air=0.0, mix=1.0, toe=0.3, la=((35, -50), (-25, 45)), ra=((-60, -55), (15, 40))):
    """`on`: 0 stands on the left foot, 1 on the right. `air`: 1 is carried by no foot. `flip` turns all of her over backwards."""
    return dict(right=right, left=left, pelvis=pelvis, chest=chest, flip=flip, lift=lift, ahead=ahead, on=on, air=air, mix=mix, toe=toe, la=la, ra=ra)


def rest(flip=0):
    return pose(((0, -70), (0, -100)), ((25, -84), (18, -88)), flip=flip, mix=0.0)


DRAWN = dict(la=((70, -50), (20, 10)), ra=((-80, -50), (-20, 10)))
REACH = dict(la=((22, -2), (-4, 2)), ra=((-22, -2), (4, 2)))
HUG = dict(la=((30, -18), (-38, -8)), ra=((-30, -18), (38, -8)))
FLUNG = dict(la=((100, 40), (100, 60)), ra=((-100, 40), (-100, 60)))
FISTS = dict(la=((40, -25), (-35, 50)), ra=((-45, -40), (25, 50)))

GRAB = [
    (0, rest()),
    (4, pose(((-10, -58), (-4, -122)), ((30, -62), (6, -116)), pelvis=(16, -8, 0), chest=(6, -10, 0), mix=0.95, **DRAWN)),
    (8, pose(((-10, -22), (-6, -78)), ((14, -98), (8, -132)), pelvis=(24, 4, 0), chest=(8, 0, 0), on=0.5, **REACH)),
    (11, pose(((-10, -18), (-6, -84)), ((14, -108), (8, -138)), pelvis=(30, 4, 0), chest=(8, 0, 0), on=0.5, **REACH)),
    (15, pose(((-10, -18), (-6, -88)), ((14, -106), (8, -138)), pelvis=(34, 2, 0), chest=(10, 0, 0), on=0.5, **HUG)),
    (24, pose(((-10, -40), (-4, -104)), ((22, -84), (8, -120)), pelvis=(20, 2, 0), chest=(8, 0, 0), on=0.5, mix=0.9, **HUG)),
    (38, rest()),
]
SUPLEX = [
    (0, pose(((-10, -20), (-6, -86)), ((14, -106), (8, -138)), pelvis=(28, 2, 0), chest=(6, 0, 0), on=0.5, **HUG)),
    (6, pose(((-16, -36), (-8, -116)), ((18, -44), (8, -124)), pelvis=(22, 0, 0), chest=(4, 0, 0), on=0.5, **HUG)),
    (9, pose(((-8, -72), (-4, -92)), ((8, -76), (4, -94)), pelvis=(-8, 0, 0), chest=(-10, 0, 0), flip=-14, lift=30, on=0.5, toe=0.6, **HUG)),
    (13, pose(((-8, -88), (-4, -112)), ((8, -96), (4, -128)), pelvis=(-14, 0, 0), chest=(-16, 0, 0), flip=-52, lift=330, ahead=-40, air=1, toe=0.9, **HUG)),
    (17, pose(((-8, -70), (-4, -120)), ((8, -84), (4, -136)), pelvis=(-14, 0, 0), chest=(-16, 0, 0), flip=-98, lift=380, ahead=-90, air=1, toe=0.9, **HUG)),
    (21, pose(((-10, -150), (-6, -200)), ((10, -154), (6, -206)), pelvis=(-16, 0, 0), chest=(-22, 0, 0), flip=-112, lift=60, ahead=-60, air=0.5, **HUG)),
    (23, pose(((-14, -172), (-8, -212)), ((14, -176), (8, -216)), pelvis=(-14, 0, 0), chest=(-26, 0, 0), flip=-116, ahead=-40, on=0.5, **HUG)),
    (30, pose(((-14, -168), (-8, -214)), ((14, -172), (8, -218)), pelvis=(-12, 0, 0), chest=(-22, 0, 0), flip=-118, ahead=-40, on=0.5, **HUG)),
    (32, pose(((-10, -110), (-6, -150)), ((10, -100), (6, -140)), pelvis=(-4, 0, 0), chest=(-8, 0, 0), flip=-150, lift=130, ahead=-50, air=1, toe=0.8, **FLUNG)),
    (35, pose(((-8, -40), (-4, -80)), ((8, -30), (4, -70)), pelvis=(8, 0, 0), chest=(8, 0, 0), flip=-205, lift=230, ahead=-60, air=1, toe=0.8, **FLUNG)),
    (40, pose(((-8, -30), (-4, -90)), ((8, -20), (4, -80)), pelvis=(14, 0, 0), chest=(12, 0, 0), flip=-300, lift=250, ahead=-30, air=1, **FLUNG)),
    (44, pose(((-24, -52), (-8, -122)), ((28, -50), (6, -126)), pelvis=(24, 6, 0), chest=(12, -4, 0), flip=-360, on=0.5, **FLUNG)),
    (49, pose(((-18, -62), (-6, -108)), ((28, -64), (8, -110)), pelvis=(12, 6, 0), chest=(8, -4, 0), flip=-360, on=0.3, mix=0.85, **FISTS)),
    (58, rest(-360)),
]
# Frame, how far ahead of her hips and above them their hips are, and how much further than her they have turned over.
VICTIM = [(0, 330, -10, 0), (6, 235, 20, 0), (9, 215, 90, -4), (13, 210, 130, -10), (17, 220, 150, -34), (21, 240, 140, -58), (23, 225, 140, -64), (58, 225, 140, -64)]


class Body(kicks.Body):
    def __init__(self, *files):
        super().__init__(*files)
        self.rest_turns, self.rest_places = self.world(self.local, self.root)
        self.toe = {k: self.rest_turns[j[2]].T @ self.rest_turns[j[2] + 1] @ np.array([1.0, 0, 0]) for k, j in LEGS.items()}

    def posed(self, how):
        if 'flip' not in how:
            return super().posed(how)
        turns, places = self.world(self.local, self.root)

        def swing(bone, by):
            for j in self.below[bone]:
                turns[j], places[j] = by @ turns[j], places[bone] + by @ (places[j] - places[bone])

        for bone, (pitch, yaw, roll) in ((PELVIS, how['pelvis']), (CHEST, how['chest'])):
            swing(bone, about((0, 1, 0), yaw) @ about((1, 0, 0), pitch) @ about((0, 0, 1), roll))
        swing(HEAD, about((1, 0, 0), -0.6 * (how['pelvis'][0] + how['chest'][0])) @ about((0, 1, 0), -0.8 * (how['pelvis'][1] + how['chest'][1])))
        for limb, ways in ((ARMS['left'], how['la']), (ARMS['right'], how['ra']), (LEGS['left'], how['left']), (LEGS['right'], how['right'])):
            for a, b, way in zip(limb, limb[1:], ways):
                swing(a, aim(places[b] - places[a], toward(*way)))
        over = about((1, 0, 0), how['flip'])
        for k, weight in (('left', 1 - how['on']), ('right', how['on'])):
            a, b = LEGS[k][1:]
            if weight * (1 - how['air']) >= 0.4:        # flat on the floor
                swing(b, over.T @ self.rest_turns[b] @ turns[b].T)
            else:
                shin, toes = places[b] - places[a], turns[b] @ self.toe[k]
                swing(b, aim(toes, toes * (1 - how['toe']) + shin / np.linalg.norm(shin) * how['toe']))
        local = []
        for j in range(JOINTS):
            p = self.parent[j]
            want = turns[j] if p is None else turns[p].T @ turns[j]
            u, _, v = np.linalg.svd(self.local[j] * (1 - how['mix']) + want * how['mix'])
            local.append(u @ v)
        local[0] = over @ local[0]
        _, places = self.world(local, self.root)
        feet = [LEGS[k][2] for k in ('left', 'right')]
        down = [self.rest_places[f][1] - places[f][1] for f in feet]
        height = (down[0] * (1 - how['on']) + down[1] * how['on']) * (1 - how['air'])
        if how['air'] < 1:
            height = max(height, *down)         # no foot goes through the floor
        return local, self.root + (0, height + how['lift'], how['ahead'])


def held(t, moment, how):
    """Turn and place of whoever she has."""
    at = [np.interp(t, [k[0] for k in VICTIM], [k[i] for k in VICTIM]) for i in (1, 2, 3)]
    over = about((1, 0, 0), how['flip'])
    return about((1, 0, 0), how['flip'] + at[2]) @ np.diag([-1.0, 1.0, -1.0]), moment[1] + over @ (0, at[1], at[0])


def animations(pak, blob, scales):
    body = Body(pak, blob, scales)
    return [kicks.animation(body, GRAB), kicks.animation(body, SUPLEX, held)]
