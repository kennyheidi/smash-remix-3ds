"""Install Shantae as fighter 0x54, in place of the unused Polygon Marina.

Her model is the user's N64-style one; her animations, moves, numbers and voice are those of the Melee mod that puts her over Zelda
(build_shantae_model.py reads both). She stands on Captain Falcon's actions. Left out is what the game has no room for: her side
special, the up and down throws, the pummel and the air dodge. Runs right after install_brian. Everything written here stays in
the local cooked assets.
"""
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance

import build_shantae_model as body
import install_cloud as cloud
import install_gex as gex
import install_tifa as tifa
import robert_emblem
import shantae_moves
from build_gex_model import stream_end
from build_robert_model import rot_row
from install_cloud import add_sprite
from install_gex import SOUND_SWAP, hit
from install_pichu import append_files, payload, reloc_slots, replace_file, rgba5551, sprite_buffer, write_chain
from install_pichu_extras import read_name
from install_robert_moves import RAM_BASE, ScriptBank, command_size, motion_rows
from robert_costumes import color
from robert_names import LETTERS, name_plate

ASSETS = tifa.ASSETS
WORK = Path(body.WORK)
SHANTAE, CAPTAIN = 0x54, 0x07
MAIN, MODEL, SHIELD_POSES, MOVES, ATTR = gex.MAIN, gex.MODEL, gex.SHIELD_POSES, gex.MOVES, gex.ATTR
SIZE = 0.706
FLAME, DUST = 6, 13      # effects of the game
UNIT, FIELD = body.MELEE, 34 / SIZE     # one of Melee's units: on her body, and in the size of a hitbox

# The C side holds these offsets: remix_css_data.h and remix_added_fighters.h.
PORTRAIT, NAME, CARD, LOGO_SPRITE, MODEL_DESC = 0x37FB8, 0x2A1D4, 0xECD0, 0x117BC, 0x12F00
GOOGLE_CARD = 0xEF10
GOOGLE_NAME = 0x2A6A8

# The mod's clips in FGM order: what for, number of the file. SHANTAE_FGM_* in ftremixshantae.c.
FIRST_FGM = 0x802
CLIPS = (('taunt', 22), ('fire', 10), ('counter', 9), ('spin', 17), ('smash1', 2), ('smash2', 3), ('smash3', 4), ('light', 5), ('jump', 6),
         ('dead', 13), ('fly', 14), ('star', 11), ('dizzy', 12), ('heavy', 15), ('asleep', 16), ('teeter', 19), ('fall', 20), ('damage', 21), ('select', 18))
FGM = {name: FIRST_FGM + i for i, (name, _) in enumerate(CLIPS)}
FGM['fireball'] = 0x816     # her own line for the neutral special, a bank of its own: Gex's music follows hers
VOICE_SWAP = {0x151: 'taunt', 0x152: 'light', 0x154: 'light', 0x159: 'smash1', 0x15A: 'spin', 0x15B: 'smash2', 0x15C: 'fire', 0x15E: 'dizzy',
              0x15F: 'damage', 0x161: 'light', 0x164: 'asleep', 0x165: 'light'}

HOLD = body.HOLD + 4
HOLD_MAP = [*range(29), HOLD, *range(30, 128)]
TRAVELS, HOLDS = 0x40000000, 0x10000000
FIRE, ELECTRIC, SLASH = 1, 2, 3
# Joints her hitboxes ride on.
STAND, HIPS, CHEST, SKULL, HAND, ELBOW, HAND_TWO, ELBOW_TWO, THIGH, KNEE, FOOT, KNEE_TWO, FOOT_TWO, TOOL = 0, 5, 6, 12, 10, 9, 16, 15, 20, 21, 23, 26, 28, 34

# Falcon's motion -> the mod's action. The numbers in between run along.
def runs(*pairs):
    return {a + i: b + i for a, b, n in pairs for i in range(n)}


ACTION = {**{m: 2 for m in range(1, 5)}, **runs((5, 7, 3), (16, 16, 5), (31, 165, 12), (44, 177, 5), (82 + 14, 96, 4), (112, 108, 16), (128, 138, 4), (132, 132, 2)),
          8: 2, 9: 12, 10: 13, 11: 14, 12: 10, 13: 11, 14: 15, 15: 15, 21: 23, 22: 30, 23: 31, 24: 34, 25: 35, 26: 36, 27: 209, 28: 209, 29: 211, 30: 210,
          43: 170, 49: 0, 50: 29, 51: 26, 52: 36, 53: 29, 54: 30, 55: 34, 56: 8, 57: 214, 58: 191, 59: 183, 60: 194, 61: 186, 62: 200, 63: 201,
          64: 196, 65: 188, 66: 197, 67: 189, 68: 195, 69: 187, 70: 199, 71: 45, 88: 78, 89: 89, 90: 84, 91: 83, 92: 79, 93: 79, 94: 81, 95: 82, 97: 96,
          100: 85, 101: 85, 102: 87, 103: 88, 104: 100, 105: 100, 106: 102, 107: 103, 108: 92, 109: 92, 110: 104, 111: 104,
          136: 42, 137: 43, 138: 180, 139: 29, 140: 191, 141: 183, 142: 194, 143: 186, 144: 205, 145: 207, 150: 251, 151: 252, 152: 252, 153: 252, 154: 252, 155: 252, 156: 252, 157: 252,
          158: 252, 159: 252, 160: 252, 161: 252, 162: 252, 163: 252, 190: 74, 191: 75, 194: 35, 199: 20, 200: 20, 201: 36, 202: 36}
# Falcon's walk runs at one speed for each of the three; hers takes the length that keeps her feet from sliding at it.
LENGTH = {5: 48, 6: 32, 7: 20, 10: 17}


def attack(act, last, iasa, end=None, **how):
    """A move of the mod's on its own frames; from where she may act again, the rest of it is left out: the pose eases there."""
    end = iasa if end is None else end
    return dict(act=act, keys=((0, 0), (last, last), (end, min(body.Melee.anim(act).frames, iasa + 10))), **how)


def ledge(act, first, last, length):
    return dict(act=act, keys=((0, first), (length, last)), travel='ledge')


WHIP = lambda begin, end: ((0, 1), (begin - 1, 1), (begin + 1, 1.35), (end, 1.35), (end + 4, 1))
# Where whoever she grabbed is: 'own' is where the mod has them.
MOVE = {
    (165, 166, 195, 196, 197, 198): attack(46, 9, 12, 14, stretch=WHIP(4, 8)),
    (167,): dict(act=52, keys=((0, 0), (56, 56), (68, 80)), prop='sword', travel=True),
    **{(m,): attack(55, 24, 35, prop='pillow') for m in (168, 169, 170, 171, 172)},
    # Not the mod's: her pillow over her head, and the lash of her ponytail (shantae_moves.py).
    (173, 174, 175): dict(act=2, keys=((0, 0), (28, 28)), prop='pillow', mod='swing'),
    (176,): attack(59, 9, 13, 16, stretch=WHIP(5, 8)),
    (177, 178, 179, 180, 181): dict(act=46, keys=((0, 0), (9, .8), (16, .8), (20, 4.5), (24, 6), (34, 9), (44, 12)), mod='lash', step=1),
    (182,): attack(66, 12, 39),
    (183,): attack(67, 38, 40, 44, prop='elephant'),     # four frames longer than the mod's
    (184,): attack(68, 22, 30, 34),
    (185,): attack(69, 16, 26, 30, stretch=WHIP(8, 15)),
    (186,): attack(70, 11, 26, 30, prop='sword'),
    (187,): attack(71, 26, 35, 39),
    (188,): attack(72, 30, 43, 48, prop='sword'),
    (146,): dict(act=242, keys=((0, 0), (10, 10), (30, 30)), hold='front'),
    (147,): dict(act=244, keys=((0, 0), (8, 16)), hold='front'),
    (148,): dict(act=247, keys=((0, 0), (35, 35), (44, 35)), prop='elephant', travel=True, hold=((0, None), (14, None), (20, (0, 9.4, 9.0)), (44, (0, 9.4, 9.0)))),
    (149,): dict(act=248, keys=((0, 0), (46, 46), (55, 57)), prop='pillow', hold=((0, None), (13, None), (28, (0, 7.0, -8.5)), (55, (0, 7.0, -8.5)))),
    (89,): dict(act=89, hold='hands'), (108, 109): dict(act=92, hold='hands'), (110, 111): dict(act=104, hold='hands'),
    (203,): attack(295, 40, 40), (204,): attack(296, 40, 40),
    (205, 206, 208, 209): attack(307, 46, 46), (207,): attack(308, 11, 11, 14, prop='clouds'),
    (210, 211, 212, 213): attack(305, 60, 60, prop='cannon'),
    # The ledge: first the way up to the edge, and from there on her feet. The game has the hang's end as a move of its own.
    (72,): ledge(216, 0, 8, 8), (73,): dict(act=217, keys=((0, 0), (160, 160)), travel='ledge', end='loop'),
    (74,): ledge(220, 0, 3, 3), (75,): ledge(220, 3, 15, 12), (76,): ledge(220, 15, 33, 18),
    (77,): ledge(219, 0, 10, 10), (78,): ledge(219, 10, 40, 30), (79,): ledge(219, 40, 60, 20),
    (80,): ledge(222, 3, 17, 14), (81,): ledge(222, 17, 54, 37), (82,): ledge(221, 10, 28, 18), (83,): ledge(221, 28, 70, 42),
    (84,): ledge(224, 3, 20, 17), (85,): ledge(224, 20, 51, 31), (86,): ledge(223, 10, 35, 25), (87,): ledge(223, 35, 80, 45),
    (164,): dict(act=239, keys=((0, 0), (130, 130))),
}
# Falcon's menu motions: standing, picked and three wins, losing, running, falling and getting up, the 1P card.
MENU = {0: (2, 'loop'), 1: ('Selected', 'end'), 2: ('Win1', 'end'), 3: ('Win2', 'end'), 4: ('Win3', 'end'), 5: ('Lose', 'loop'), 6: (13, 'loop'), 9: (191, 'end'), 10: (194, 'end'), 13: ('SelectedWait', 'loop')}

# In the ending and on the continue screen she drops in from above, lies there, and gets up. These scenes move her by the joint in front:
# without one the game crashes. Frame, up, ahead: Falcon's way down.
DROP = (0, 1955, -86), (5, 958, -62), (10, 520, -35), (15, 182, -12), (20, 0, 0), (80, 0, 0)


# ---- moves ----

def own_scripts():
    """Motion -> words; ('throw', ...) stands for the address of throw data. Times, damage, angles and knockback are the mod's."""
    at, after, clear = (lambda n: (2 << 26 | n,)), (lambda n: (1 << 26 | n,)), (6 << 26,)
    voice, sound, swing = (lambda v: (17 << 26 | FGM[v],)), (lambda v: (14 << 26 | v,)), (19 << 26 | 0x2B,)
    big, lag, smash = (19 << 26 | 0x29,), (lambda n: (22 << 26 | n,)), (20 << 26,)
    ghost, solid = (29 << 26 | 3,), (29 << 26 | 1,)

    def box(n, joint, damage, radius, angle, scale, base, where=(0, 0, 0), **how):
        """Radius and place in Melee's units; the place as (across, up, ahead)."""
        return hit(n, joint, damage, int(2 * radius * FIELD), angle, scale, base, at=[int(v * UNIT) for v in where], **how)

    def effect(kind, joint=STAND, where=(0, 0, 0), spread=0):
        x, y, z = (int(v * UNIT) & 0xFFFF for v in where)
        return 38 << 26 | joint << 19 | kind << 10, x << 16 | y, z << 16 | spread, spread << 16 | spread

    flames = tuple(w for spread in (60, 110, 160) for w in effect(FLAME, HAND, (4.69, 0, 0), spread))
    dust = effect(DUST)
    tune = dict(level=1, kick=0)
    slash = dict(element=SLASH, kick=5)
    jab = (*at(4), *swing, *box(0, STAND, 3, 5.47, 361, 100, 10, (0, 12.1, 12.9), **tune), *box(1, STAND, 3, 4.69, 361, 100, 10, (0, 12.1, 6.05), **tune), *after(4), *clear, 0)
    # Unlike the mod's, whose hits threw them out behind her: each cut pushes at the speed she runs at, and the last one sends them up.
    # Whoever falls behind is pushed harder.
    ahead = lambda damage, angle, scale, bases, **how: tuple(w for n, (r, z, base) in enumerate(((5, -3, bases[0]), (6.2, 10, bases[1]))) for w in box(n, STAND, damage, r, angle, scale, base, (0, 8, z), **slash, **how))
    dash = ()
    for start in range(6, 47, 5):
        dash += (*at(start), *swing, *ahead(1, 12, 1, (84, 62), hold=1, level=0), *after(2), *clear)
    dash += (*at(51), *smash, *big, *ahead(6, 78, 90, (85, 85), level=2), *box(2, STAND, 6, 6.6, 78, 90, 85, (0, 18, 9), level=2, **slash), *after(4), *clear)
    pillow = lambda damage, scale, base: tuple(w for n, (r, y) in enumerate(((3.5, 6.5), (3.1, 2.7), (2.34, 0))) for w in box(n, TOOL, damage, r, 60, scale, base, (0, y, 0)))
    ftilt = (*at(13), *swing, *pillow(9, 80, 55), *after(10), *clear, 0)
    # The pillow comes up in front of her on frame 6, is overhead on 9, and hits until it is behind her.
    utilt = (*at(6), *swing, *(w for n, (r, y) in enumerate(((3.7, 6.5), (3.3, 2.7), (2.6, 0))) for w in box(n, TOOL, 10, r, 84, 110, 32, (0, y, 0))), *at(13), *clear, 0)
    dtilt = (*at(5), *swing, *(w for n, (y, z) in enumerate(((1.16, 17.1), (2.54, 11.2), (5.23, 6.06))) for w in box(n, STAND, 6, 3.1, 90, 60, 40, (0, y, z), level=0)), *at(8), *clear, 0)
    # The lash lands on frame 20. The tip is the first hitbox: where it and the next one both reach, the tip counts.
    tip = lambda n, damage, r, scale, base, up, ahead, **how: box(n, STAND, damage, r, 361, scale, base, (0, up, ahead), level=2, **how)
    fsmash = (*at(6), *smash, *at(18), *big, *at(20), *tip(0, 20, 2.9, 112, 24, 8.6, 29.6, kick=5), *tip(1, 15, 3.5, 100, 20, 8.4, 23.5), *tip(2, 15, 3.7, 100, 20, 8.2, 17), *tip(3, 15, 3.9, 100, 20, 8, 10),
              *after(4), *clear, 0)
    usmash = (*at(3), *smash, *at(5), *big, *box(0, FOOT, 12, 3.9, 80, 110, 50, level=2), *box(1, KNEE, 12, 3.1, 80, 110, 50, level=2), *at(9), *clear, 0)
    ring = lambda damage, y, *rows: tuple(w for n, (z, angle, scale, base) in enumerate(rows) for w in box(n, STAND, damage, 2.93, angle, scale, base, (0, y, z), level=2 if damage > 9 else 0))
    dsmash = (*at(4), *smash, *at(5), *dust, *swing, *ring(3, 3.1, *((z, 150, 10, 10) for z in (-7.8, -1.95, 1.95, 7.8))), *after(4), *clear, *ghost, *at(13), *swing, *at(30), *solid,
              *dust, *big, *sound(0x1), *ring(17, 3.1, (-9.8, 270, 130, 50), (-3.9, 270, 10, 70), (3.9, 270, 10, 70), (9.8, 270, 130, 50)), *at(35), *clear, 0)
    air = {
        184: (*at(3), *lag(18), *voice('spin'), *swing, *box(0, HAND, 8, 2.34, 10, 70, 30, kick=0), *box(1, HAND_TWO, 8, 2.34, 10, 70, 30, kick=0), *box(2, HIPS, 8, 3.9, 10, 70, 30, kick=0),
              *box(3, SKULL, 8, 3.9, 10, 70, 30, kick=0), *after(18), *clear, *at(25), *lag(0), 0),
        185: (*at(8), *lag(18), *swing, *box(0, STAND, 7, 5.47, 361, 90, 30, (0, 7.2, 12.9)), *box(1, STAND, 7, 4.69, 361, 90, 30, (0, 7.2, 6.05)), *after(7), *clear, *at(20), *lag(0), 0),
        186: (*at(5), *lag(18), *big, *box(0, STAND, 11, 3.9, 361, 110, 10, (0, 4.2, -4.8), level=2, **slash), *box(1, STAND, 11, 3.9, 361, 110, 10, (0, 4.2, -8.8), level=2, **slash), *after(4), *clear, *at(26), *lag(0), 0),
        187: (*at(10), *lag(25), *sound(0x2), *box(0, HAND, 13, 4.69, 90, 60, 50, (4.69, 0, 0), level=2, element=FIRE, kick=3), *((*flames, *after(2)) * 7), *at(25), *clear, *at(35), *lag(0), 0),
        188: (*lag(24), *at(10), *big, *box(0, STAND, 12, 3.9, 255, 100, 20, (0, -1.27, 0), level=2, **slash), *box(1, STAND, 12, 3.1, 255, 100, 20, (0, 2.5, 0), level=2, **slash), *at(29), *clear, *at(40), *lag(0), 0),
    }
    lost = (0, -1, 6, 361, 100, 0, 0, 0)
    forward = (12 << 26, ('throw', 0x34, 12, 55, 100, 0, 60, *lost), *smash, *at(14), 29 << 26 | 2, *sound(0x1), *at(20), *big, *sound(0x1F), 23 << 26 | 1, *at(35), *solid, 0)
    back = (12 << 26, ('throw', 0x34, 7, 60, 100, 0, 50, *lost), 29 << 26 | 2, *at(20), *smash, *at(28), *big, *sound(0x20), 23 << 26 | 2, *at(34), *solid, 0)
    down = lambda one, two, *rows: (*ghost, *at(17), *swing, *(w for n, (j, r) in enumerate(rows[0]) for w in box(n, j, one, r, 361, 50, 70)), *after(3), *clear,
                                    *at(25), *swing, *(w for n, (j, r) in enumerate(rows[1]) for w in box(n, j, two, r, 361, 50, 70)), *after(3), *clear, *solid, 0)
    climb = lambda start, count, *rows: (*ghost, *at(start), *solid, *swing, *(w for n, (j, d, r) in enumerate(rows) for w in hit(n, j, d, int(2 * r * FIELD), 361, 100, hold=90)), *after(count), *clear, 0)
    shot = sound(0x119)
    cannon = (*at(10), *shot, *at(25), *shot, *at(40), *shot, 0)
    storm = (*ghost, *voice('counter'), *sound(0xE1), *box(0, STAND, 13, 7.8, 361, 60, 80, (0, 7.8, -9), level=2, element=ELECTRIC, kick=4), *box(1, STAND, 13, 7.8, 361, 60, 80, (0, 7.8, 9), level=2, element=ELECTRIC, kick=4), *at(11), *clear, *solid, 0)
    return {**air, **{m: jab for m in (165, 166, 195, 196, 197, 198)}, 167: (*dash, 0), **{m: ftilt for m in range(168, 173)}, **{m: utilt for m in (173, 174, 175)}, 176: dtilt,
            **{m: fsmash for m in range(177, 182)}, 182: usmash, 183: dsmash, 148: forward, 149: back, 164: (*voice('taunt'), 0),
            68: down(6, 8, ((KNEE, 4.7), (CHEST, 3.9)), ((KNEE_TWO, 4.7), (CHEST, 3.9))), 69: down(6, 6, ((FOOT_TWO, 4.7), (KNEE_TWO, 3.9), (CHEST, 3.9)), ((FOOT_TWO, 4.7), (KNEE_TWO, 3.9), (CHEST, 3.9))),
            81: climb(10, 4, (FOOT, 6, 4.7), (KNEE, 6, 3.9), (HIPS, 6, 3.1), (CHEST, 6, 3.9)), 83: climb(6, 6, (HAND, 10, 5.1), (15, 8, 3.1), (8, 8, 3.1)),
            199: (0,), 200: (0,), 201: (0,), 202: (0,), 203: (*at(15), *voice('fireball'), 0), 204: (*at(15), *voice('fireball'), 0),
            **{m: (*voice('spin'), 0) for m in (205, 206, 208, 209)}, 207: storm, **{m: cannon for m in range(210, 214)}}


def shape_script(bank, begin, motion=None):
    """Her voice and lighter steps in the script of Falcon's copied to `begin`, and her reach in his grab."""
    off = begin
    while off < len(bank.ram):
        if off in bank.throws:
            off += 56
            continue
        words = list(struct.unpack_from(f'>{command_size(struct.unpack_from(">I", bank.ram, off)[0]) // 4}I', bank.ram, off))
        op, value = words[0] >> 26, words[0] & 0x3FFFFFF
        if words[0] >> 24 >= 0xD0:
            pass
        elif op == 17 and motion in (16, 17, 18, 19):
            words[0] = 14 << 26 | 0x2B      # she jumps without a word
        elif op in (17, 18):
            words[0] = 17 << 26 | FGM[VOICE_SWAP.get(value, 'light')]
        elif op in (14, 15, 16) and value in SOUND_SWAP:
            words[0] = op << 26 | SOUND_SWAP[value]
        elif motion == 146 and op == 2:
            words[0] = 2 << 26 | 6      # as early as Sheik's
        elif motion == 146 and op == 1:
            words[0] = 1 << 26 | 3
        elif motion == 146 and op == 3:
            words[0] &= ~(0x7F << 13)
            words[1:3] = int(2 * 4.2 * FIELD) << 16, int(9.4 * UNIT) << 16 | int(6.2 * UNIT)
        struct.pack_into(f'>{len(words)}I', bank.ram, off, *words)
        off += len(words) * 4


# ---- animations ----

RIG = None
AROUND = np.diag([-1.0, 1.0, -1.0])


def held(spec, t, pose):
    """Turn and place of whoever she has, facing her."""
    W, X, gone, throw, _ = pose
    how = spec['hold']
    if how == 'hands':
        turn = W[0] @ RIG.place(RIG.local, RIG.offset[0])[0][0].T
        flat = np.array([turn[0, 2], 0, turn[2, 2]])
        a = np.arctan2(*(flat[[0, 2]] / (np.linalg.norm(flat) or 1)))
        c, s = np.cos(a), np.sin(a)
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]) @ AROUND, (X[6] + X[12]) / 2 + (0, 70, 0)
    if how == 'front':
        return AROUND, np.array([0, 9.0, 7.4]) * UNIT
    times = [k[0] for k in how]
    i = max(k for k, at in enumerate(times) if at <= t)
    place = lambda k: throw if how[k][1] is None else np.array(how[k][1], float) * UNIT
    if i + 1 < len(how):
        f = (t - times[i]) / (times[i + 1] - times[i])
        f = 0 if how[i + 1][1] is None else f
        return AROUND, place(i) * (1 - f) + place(i + 1) * f
    return AROUND, place(i)


def build(spec):
    """An animation file for one entry of MOVE."""
    act, keys, end = spec['act'], spec.get('keys'), spec.get('end', 'end')
    last = int(keys[-1][0])
    step = spec.get('step') or (1 if last < 24 or spec.get('mod') else 2)
    times = sorted({*range(0, last, step), last})
    stretch = spec.get('stretch', ((0, 1), (1, 1)))
    poses = [RIG.pose(act, float(np.interp(t, *zip(*keys))), spec.get('prop'), spec.get('travel') or True, float(np.interp(t, *zip(*stretch)))) for t in times]
    if spec.get('mod'):
        poses = [shantae_moves.shape(spec['mod'], t, p) for t, p in zip(times, poses)]
    if spec.get('yaw'):
        c, s = np.cos(spec['yaw']), np.sin(spec['yaw'])
        turn = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
        poses = [([turn @ w for w in p[0]], [turn @ x for x in p[1]], *p[2:]) for p in poses]
    travel = None
    if spec.get('path'):
        way = list(zip(*spec['path']))
        travel = [(0, float(np.interp(t, way[0], way[1])), float(np.interp(t, way[0], way[2]))) for t in times]
    elif spec.get('travel'):
        start = poses[0][2] if spec['travel'] != 'ledge' or poses[0][2][1] > -1 else np.zeros(3)
        travel = [p[2] - start for p in poses]
    hold = [held(spec, t, p) for t, p in zip(times, poses)] if spec.get('hold') else None
    return body.write_animation(RIG, poses, times, end, travel, hold)


def falcon(job):
    """One of Falcon's own (the shield's, which work with the poses in the shield file), with her ponytail behind her head."""
    data, slots, lead = job
    head = (body.JOINTS + 1 + lead) * 4
    out = bytearray(head) + data + bytes(-len(data) % 4)
    slots = [(body.HOLD + lead if s == body.FALCON + lead else s, t + head // 4) for s, t in slots]
    slots.sort()
    write_chain(out, slots)
    return bytes(out), slots[0][0], 0xFFFF, []


def length_of(pak, anim, lead):
    data, intern, _, _ = payload(pak, anim)
    ends = [stream_end(data, t * 4) for _, t in reloc_slots(data, intern)]
    return max(e[0] for e in ends), 'loop' if any(e[1] == 'loop' for e in ends) else 'end'


def add_moves(pak, ram, base):
    blob = (ASSETS / 'remix' / 'fighters.bin').read_bytes()
    rows, record, region, _ = motion_rows(blob, CAPTAIN)
    count, start = struct.unpack_from('<II', blob, record + 0x3C)
    menu = [list(struct.unpack_from('<III', blob, region + start + i * 12)) for i in range(count)]
    bank, jobs, made = ScriptBank(ram, pak), [], {}

    def add(kind, spec):
        key = repr((kind, sorted(spec.items()) if kind == 'own' else spec))
        if key not in made:
            made[key] = base + len(jobs)
            jobs.append((kind, spec))
        return made[key]

    own = {m: spec for ms, spec in MOVE.items() for m in ms}
    words, placed, out = own_scripts(), {}, []
    for motion, (anim, addr, flags) in enumerate(rows):
        spec, lead = own.get(motion), (flags >> 31 & 1) + (flags >> 30 & 1)
        if motion in (134, 135):
            data, intern, _, _ = payload(pak, anim)
            anim = add('falcon', (bytes(data), tuple(map(tuple, reloc_slots(data, intern))), lead))
        elif anim == 0 and spec is None or motion == 0:
            anim = add('own', dict(act=2, keys=((0, 0), (130, 130)), end='loop')) if anim else 0
        else:
            if spec is None or 'keys' not in spec:
                act = spec['act'] if spec else ACTION[motion]
                n, end = (0, 'end') if flags & 0x1F else length_of(pak, anim, lead)
                frames = body.Melee.anim(act).frames
                n = LENGTH.get(motion, n if n > 1 else int(frames))
                n = 130 if act == 2 and motion > 1 and end == 'loop' else n
                if end == 'loop' and act in (205, 207, 252):
                    n = int(frames)
                travel = {'travel': True} if flags & TRAVELS and not flags & 0x1F and motion < 199 else {}
                spec = {**(spec or {}), 'act': act, 'keys': ((0, 0), (n, frames)), 'end': end, **travel}
            anim = add('own', spec)
            flags = (TRAVELS if spec.get('travel') else 0) | (HOLDS if spec.get('hold') else 0)
        if motion in words:
            key = words[motion]
            if key not in placed:
                line = []
                for w in key:
                    if isinstance(w, tuple):
                        line.append(RAM_BASE + len(bank.ram))
                        bank.ram += struct.pack('>14i', *w[1:])
                    else:
                        line.append(w)
                placed[key] = RAM_BASE + len(bank.ram)
                bank.ram += struct.pack(f'>{len(line)}I', *line)
            addr = placed[key]
        elif not 44 <= motion <= 48 and addr not in (0, 0x80000000):    # launched: those point at damage data
            bank.copied.clear()
            begin = len(bank.ram) + -len(bank.ram) % 4
            addr = bank.copy_script(MOVES, addr, HOLD_MAP)
            shape_script(bank, begin, motion)
        out.append([anim, addr, flags])
    for k, r in enumerate(menu):
        if r[0]:
            act, end = MENU[k]
            frames = body.Melee.anim(act).frames
            turned = dict(yaw=-1.85) if k == 13 else {}      # the card's camera looks at her back otherwise
            keys, more = ((0, 0), (int(frames), frames)), {}
            if k == 9:
                keys, more = ((0, 0), (20, 0), (min(80, 20 + int(frames)), frames), (81, frames)), dict(path=DROP)
            elif k == 10:
                keys, more = ((0, 0), (int(frames), frames), (180, frames)), dict(path=((0, 0, 0), (180, 0, 0)))
            r[:] = add('own', dict(act=act, keys=keys, end=end, **turned, **more)), 0x80000000, TRAVELS if more else 0
    from multiprocessing import get_context
    with get_context('fork').Pool(4) as pool:
        files = pool.map(work, jobs, chunksize=2)
    return out, menu, files, bytes(bank.ram)


def work(job):
    return build(job[1]) if job[0] == 'own' else falcon(job[1])


# ---- files ----

def attributes(data):
    def put(at, *values):
        struct.pack_into(f'>{len(values)}f', data, ATTR + at, *values)
    put(0x00, SIZE, *(float(LENGTH[m]) for m in (5, 6, 7)))
    # The mod's numbers against Melee Mario's, times what Mario has here: walk, friction, dash, its slowing, run, crouch before a
    # jump, jump, second jump, air.
    put(0x20, 0.327, 2.0, 54.0, 3.3, 44.0, 4.0, 0.28, 0.7, 29.6, 0.35, 0.855, 0.035, 31.4, 0.1, 2.53, 46.6, 61.0)
    put(0x68, 1.105)
    put(0x74, 304.0 / SIZE)
    put(0x7C, 170.0, 95.0)          # shadow, pushing width
    put(0x8C, 220.0, 1750.0)        # camera
    put(0x9C, 380.0, 220.0, 0.0, 110.0)     # the box the ground touches
    old = struct.unpack_from('>7H', data, ATTR + 0xB4)
    if old != (0x163, 0x120, 0x15D, 0x15F, 0x155, 0x154, 0x161):
        raise SystemExit(f'voices are not where they were: {old}')
    struct.pack_into('>7H', data, ATTR + 0xB4, FGM['dead'], 0x120, *(FGM[n] for n in ('star', 'damage', 'smash1', 'smash2', 'smash3')))
    struct.pack_into('>H', data, ATTR + 0xE8, FGM['heavy'])
    # Where she can be hit: her head is larger than Falcon's and her limbs thinner.
    boxes = {0: (5, (0, -10, 0, 120, 110, 115)), 1: (6, (0, 60, 0, 130, 150, 115)), 2: (12, (0, 75, 5, 170, 170, 165))}
    for row, joint, a, b in ((3, 14, 10, 11), (4, 8, 4, 5), (5, 15, 11, 12), (6, 9, 5, 6), (7, 25, 21, 22), (8, 20, 16, 17), (9, 26, 22, 23), (10, 21, 17, 18)):
        n = float(np.linalg.norm(RIG.offset[b]))
        wide = 50 if row < 7 else 66
        boxes[row] = joint, (n / 2, 0, 0, n + 30, wide, wide)
    for row, (joint, box) in boxes.items():
        at = ATTR + 0x104 + row * 36
        if struct.unpack_from('>i', data, at)[0] != joint:
            raise SystemExit('the hurtboxes are not where they were')
        struct.pack_into('>6f', data, at + 12, *box)


def shield_poses(pak):
    """As Gex's, with the ponytail behind the head the way the shield pose holds it."""
    (data, first, extern, deps), moved = gex.shield_poses(pak, RIG, body)
    data, row = bytearray(data), 0x2C
    at = moved[0] + row             # after the root's
    local = [np.array(rot_row(*struct.unpack_from('>3f', data, at + j * row + 20)), float)[:3, :3].T for j in range(body.FALCON)] + [np.eye(3)] * (body.JOINTS - body.FALCON)
    W, X = RIG.place(local, struct.unpack_from('>3f', data, at + 8))
    body.follow(RIG, W, X)
    for j in range(body.FALCON, body.JOINTS):
        struct.pack_into('>6f', data, at + j * row + 8, *(W[0].T @ (X[j] - X[0])), *body.euler(W[0].T @ W[j]))
    return (bytes(data), first, extern, deps), moved


def ball(radius, paint, stretch=0.0):
    """Corners and triangles of a round thing, seven by ten, `stretch` drawing out its back."""
    points, tris, rows, cols = [], [], 7, 10
    for i in range(rows):
        a = np.pi * i / (rows - 1)
        for k in range(cols):
            b = 2 * np.pi * k / cols
            p = np.array([np.cos(a), np.sin(a) * np.cos(b), np.sin(a) * np.sin(b)])
            q = p * radius
            if p[0] < 0:
                q = q * (1 + stretch * -p[0], 1 + p[0] * 0.35 * (stretch > 0), 1 + p[0] * 0.35 * (stretch > 0))
            points.append((q, paint(p)))
    for i in range(rows - 1):
        for k in range(cols):
            a, b, c, d = i * cols + k, i * cols + (k + 1) % cols, (i + 1) * cols + k, (i + 1) * cols + (k + 1) % cols
            tris += [t for t, skip in (((a, b, d), i == 0), ((a, d, c), i == rows - 2)) if not skip]
    return points, tris


def shots_file():
    """What she shoots: the fireball and the cannonball, each its attributes and a display list. SHANTAE_SHOT_* in ftremixshantae.c."""
    mix = lambda a, b, t: tuple(int(x + (y - x) * max(0, min(1, t))) for x, y in zip(a, b))
    flame = lambda p: mix((226, 44, 6), (255, 226, 96), (p[0] + 0.75) / 1.5)
    iron = lambda p: mix((26, 26, 34), (176, 178, 196), max(0.0, p @ np.array([.35, .8, .5])) ** 2 + .12)
    shots = ((ball(72, flame, 1.1), dict(size=160, box=60, damage=9, angle=361, scale=70, base=30, element=FIRE, sfx=0x1B, flags=0x1C)),
             (ball(84, iron), dict(size=186, box=70, damage=5, angle=270, scale=120, base=50, element=0, sfx=0x25, flags=0x14)))
    data, slots = bytearray(4 + 0x34 * len(shots)), []
    data += bytes(-len(data) % 8)
    for i, ((points, tris), a) in enumerate(shots):
        words, pointers, todo = [(0xE7000000, 0), (0xD7000000, 0xFFFFFFFF), (0xD9FDF9FF, 0x00000005), (0xFCFFFFFF, 0xFFFE793C)], [], list(tris)
        while todo:
            batch, rows = [], []
            while todo:
                need = [len(set(t) - set(batch)) for t in todo]
                k = int(np.argmin(need))
                if len(batch) + need[k] > 32:
                    break
                t = todo.pop(k)
                batch += [v for v in t if v not in batch]
                rows.append([batch.index(v) for v in t])
            pointers.append((len(words) * 8 + 4, len(data)))
            words.append((0x01000000 | len(batch) << 12 | len(batch) << 1, 0))
            for v in batch:
                (x, y, z), c = points[v]
                data += struct.pack('>hhhHhhBBBB', round(x), round(y), round(z), 0, 0, 0, *c, 255)
            body.triangles(words, rows)
        words += [(0xE7000000, 0), (0xD9FFFFFF, 0x00020404), (0xDF000000, 0)]
        at = len(data)
        for w in words:
            data += struct.pack('>II', *w)
        slots += [((at + rel) // 4, target // 4) for rel, target in pointers]
        head = 4 + i * 0x34
        slots.append((head // 4, at // 4))
        struct.pack_into('>hhhhHH', data, head + 0x1C, a['box'], 0, -a['box'], a['box'], a['size'], a['angle'] << 6)
        struct.pack_into('>III', data, head + 0x28, a['scale'] << 22 | a['damage'] << 14 | a['element'] << 10, 1 << 24 | 1 << 22 | 1 << 21 | a['sfx'] << 11 | 1 << 8 | a['flags'], a['base'] << 22)
    slots.sort()
    write_chain(data, slots)
    return bytes(data), slots[0][0], 0xFFFF, []


# ---- pictures ----

class Look:
    """Her standing in one of her costumes, for a picture."""

    def __init__(self, sheets, tables):
        self.tris, self.sheets, self.tables = body.mapped(RIG), sheets, tables
        W, X, *_ = RIG.pose(2, 0)
        self.scene, self.head = body.scene(RIG, self.tris, W, X), X[8]

    def draw(self, costume, size, half, yaw, up, across=0.0, ss=2):
        return body.draw(self.scene, body.sheet_image(self.sheets, self.tables, costume), size, yaw, self.head + (across, up, 0), half, ss)


def icons(look):
    out = []
    for c in range(body.COSTUMES):
        img = look.draw(c, (64, 64), 125, 0.35, 62, ss=1).convert('RGBA').resize((8, 8), Image.Resampling.BOX)
        row = [0] * 80
        for y in range(8):
            for x in range(8):
                r, g, b, a = img.getpixel((x, y))
                if a > 110:
                    row[(y + 1) * 8 + x] = color(tuple(min(255, int(v * 255 / a * 1.1)) for v in (r, g, b)))
        out.append(struct.pack('>88H', 0, *row, *([0] * 7)))
    return out


def emblem():
    """The mod's lamp as flat triangles: its rows, each as deep as the same run goes on."""
    img = Image.open(WORK / 'melee/emblem.png').convert('RGBA')
    x0, y0, x1, y1 = img.getchannel('A').getbbox()
    img = img.crop((x0, y0, x1, y1))
    n = 48
    big = Image.new('L', (max(img.size),) * 2)
    big.paste(img.getchannel('A'), ((big.width - img.width) // 2, (big.height - img.height) // 2))
    big = big.resize((n * 3, n), Image.Resampling.LANCZOS)
    k, out, open_runs = robert_emblem.OUTER * 2 / n, [], {}

    def close(run, y):
        a, b, top = *run, open_runs.pop(run)
        x = [(v / 3 - n / 2) * k for v in (a, b)]
        lo, hi = (n / 2 - y) * k, (n / 2 - top) * k
        out.extend((((x[0], lo), (x[1], lo), (x[1], hi)), ((x[0], lo), (x[1], hi), (x[0], hi))))
    for y in range(n + 1):
        runs, x = set(), 0
        while y < n and x < n * 3:
            a = x
            while x < n * 3 and big.getpixel((x, y)) > 127:
                x += 1
            if x > a:
                runs.add((a, x))
            x += 1
        for r in [r for r in open_runs if r not in runs]:
            close(r, y)
        for r in runs:
            open_runs.setdefault(r, y)
    return out


def add_art(pak, look, logo):
    back = Image.new('RGBA', (128, 128))
    for y in range(128):
        for x in range(128):
            t = y / 127
            back.putpixel((x, y), (int(104 - 50 * t), int(46 - 26 * t), int(158 - 62 * t), 255))
    back.alpha_composite(look.draw(0, (128, 128), 165, 0.45, 40, ss=3).convert('RGBA'))
    portrait = back.resize((32, 32), Image.Resampling.LANCZOS)
    portrait.save(WORK / 'portrait.png')
    fid = tifa.PORTRAITS
    for k, picture in enumerate((portrait, ImageEnhance.Brightness(portrait).enhance(1.45))):
        at = PORTRAIT + k * tifa.PORTRAIT_FLASH
        data, intern, extern, deps = payload(pak, fid)
        pak = replace_file(pak, fid, data + bytes(at - len(data)), intern, extern, deps)
        pak = add_sprite(pak, fid, at, tifa.PORTRAIT_SOURCE + k * tifa.PORTRAIT_FLASH, False, rgba5551(picture), (32, 32, 32))
    names, intern, _, _ = payload(pak, tifa.NAMES)
    keep = dict(LETTERS)
    LETTERS.update(A=(0x1838, 14, 22), H=(0x1BC88, 13, 20), N=(0x35B0, 5, 12), E=(0x35B0, 14, 20))
    pak = add_sprite(pak, tifa.NAMES, NAME, tifa.NAME_SOURCE, False, name_plate(names, intern, 'SHANTAE'), (72, 72, 16))
    pak = add_sprite(pak, tifa.NAMES, GOOGLE_NAME, tifa.NAME_SOURCE, False, name_plate(names, intern, 'GOOGLE'), (72, 72, 16))
    LETTERS.clear()
    LETTERS.update(keep)
    cards, intern, _, _ = payload(pak, tifa.CARDS)
    sheik, giant = 0x6A48, 0x5CB8
    word, x = Image.new('L', (48, 12)), 0
    for off, first, last in ((sheik, 1, 8), (sheik, 9, 14), (giant, 13, 19), (giant, 20, 26), (giant, 27, 32), (giant, 13, 19), (sheik, 15, 20)):
        word.paste(read_name(cards, intern, off).crop((first, 0, last + 1, 12)), (x, 0))
        x += last - first + 1
    before, cloud.CARD = cloud.CARD, CARD
    pak = cloud.add_card(pak, cloud.nibbles(word), 48, 48)       # drawn as wide as stored: the game takes one from the other
    pak = google_card(pak)
    cloud.CARD = before
    pak = robert_emblem.add_logo(pak, logo, LOGO_SPRITE)
    return robert_emblem.add_model(pak, logo, MODEL_DESC)


def google_card(pak):
    """The title card name of Gilbert's Google skin (remixSkin in remix_added_fighters.h), behind hers in the file."""
    cards, intern, _, _ = payload(pak, tifa.CARDS)
    goemon, sonic, giga, wolf = 0x96C8, 0x66F8, 0x5838, 0x5B38
    word, x = Image.new('L', (48, 12)), 1
    for off, first, last in ((goemon, 1, 8), (sonic, 8, 14), (sonic, 8, 14), (giga, 13, 18), (wolf, 17, 20), (goemon, 16, 22)):
        word.paste(read_name(cards, intern, off).crop((first, 0, last + 1, 12)), (x, 0))
        x += last - first + 1
    word.save(WORK / 'google_card.png')
    cloud.CARD = GOOGLE_CARD
    return cloud.add_card(pak, cloud.nibbles(word), 48, 48)


def write_voices():
    write_bank('shantae_voices.bin', [tifa.clip(next((WORK / 'sounds').glob(f'{n:02d}_*.wav'))) for _, n in CLIPS])
    write_bank('shantae_fireball.bin', [tifa.clip(WORK / 'sounds' / 'vo_Fireball.wav')])


def write_bank(name, clips):
    first = 0
    words = [len(clips)]
    for c in clips:
        words += [first, len(c)]
        first += len(c)
    (ASSETS / 'audio' / name).write_bytes(struct.pack(f'<{len(words)}I', *words) + b''.join(c.tobytes() for c in clips))


def main():
    global RIG
    import sys
    sys.path.append(body.WORK + '/tools')
    from demo import load as load_demo
    for name, anim in load_demo():
        body.Melee.loaded[name.split('_ACTION_')[-1].replace('_figatree', '')] = anim
    pak_path, ram_path = ASSETS / 'reloc.pak', ASSETS / 'remix' / 'ram_image.bin'
    pak = pak_path.read_bytes()
    base = struct.unpack_from('<I', pak, 12)[0]
    RIG = body.Rig(payload(pak, MODEL)[0])
    geom, sheets, tables = body.build_geometry(RIG)
    look, logo = Look(sheets, tables), emblem()
    model, tree, luts = gex.model_file(pak, RIG, icons(look), logo, body)
    shield, moved = shield_poses(pak)
    main_data = gex.main_file(pak, [base, base + 4], base + 1, base + 3, tree, luts, moved, RIG, 1.0, attributes)
    rows, menu, anims, ram = add_moves(pak, tifa.patch_ram(ram_path.read_bytes(), SHANTAE, body.COSTUMES, defaults=(0, 1, 2, 3, 1, 2, 3, 4)), base + 5)
    files = [geom, model, main_data, shield, shots_file(), *anims]
    pak = add_art(append_files(pak, files), look, logo)
    pak_path.write_bytes(pak)
    grown = len(ram) - ram_path.stat().st_size
    ram_path.write_bytes(ram)
    # main, moves, menu moves (her geometry: the display code finds the lists there), model, shield poses, specials 1 to 4 (4: what she shoots)
    tifa.add_fighter(rows, menu, (base + 2, MOVES, base, base + 1, base + 3, 0, 0x15E, 0x14D, base + 4), len(main_data[0]), SHANTAE)
    write_voices()
    tifa.register_files(base, len(files), 'reloc_shantae')
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    sizes = [len(a[0]) for a in anims]
    print(f'Shantae installed: files {base} to {base + len(files) - 1}, {len(anims)} animations ({sum(sizes)} bytes, largest {max(sizes)}), '
          f'scripts {grown} bytes, {len(CLIPS)} clips, emblem {len(logo)} triangles')


if __name__ == '__main__':
    main()
