"""Install Gex as fighter 0x52, in place of the unused Polygon Sonic.

His model, outfits, animations and voice come from the user's own Gex 3 disc (build_gex_model.py). He stands on Captain
Falcon's actions: his own animations where the disc has one that fits, Falcon's with a swaying tail for the rest. Runs right
after install_tifa. Everything written here stays in the local cooked assets.
"""
import struct
from pathlib import Path

from PIL import Image, ImageEnhance

import build_gex_model as body
import install_tifa as tifa
import robert_emblem
from install_cloud import add_sprite
from install_pichu import append_files, payload, reloc_slots, replace_file, rgba5551, sprite_buffer, write_chain, write_sprite
from install_robert import extern_chain
from install_robert_moves import FALCO_MAP, RAM_BASE, ScriptBank, command_size, motion_rows
from robert_costumes import STOCK_SPRITE, color
from tifa_anims import convert
from view import render
from work_paths import WORKSPACE, material

ASSETS = tifa.ASSETS
VOICES = material('gex_voices', 'gex/voices')
THEME = material('gex_theme', 'gex/music/victory.wav')
GEX, CAPTAIN, FOX = 0x52, 0x07, 0x01
MAIN, MODEL, SHIELD_POSES, MOVES, FOX_MOVES = 0xEC, 0x14C, 0x14E, 235, 208
ATTR = 0x488
OUTFITS = len(body.OUTFITS)     # REMIX_GEX_OUTFITS in remix_added_fighters.h
SIZE = 0.602        # as tall as Falco
SHIELD, SHIELD_REACH, SHIELD_BACK = 465.0, 1.25, -48.0   # as in install_tifa: 280 on the field

# The C side holds these offsets: remix_css_data.h and remix_added_fighters.h.
PORTRAIT = tifa.PORTRAIT + 2 * tifa.PORTRAIT_FLASH
LOGO_SPRITE, MODEL_DESC = 0x10B14, 0x10240

# Voice clips in FGM order: name, number on the disc. GEX_FGM_* in ftremixgex.c. A name with several has its first one asked
# for; src/extra_fgm.c plays any of them.
FIRST_FGM = 0x7E0
from gex_voices import CLIPS       # noqa: E402
FGM = {}
for _i, (_name, _) in enumerate(CLIPS):
    FGM.setdefault(_name, FIRST_FGM + _i)
VOICE_SWAP = {0x151: 'taunt', 0x152: 'usp', 0x154: 'light', 0x159: 'smash1', 0x15A: 'dsp', 0x15B: 'smash2', 0x15C: 'nsp', 0x15E: 'dizzy',
              0x15F: 'damage', 0x161: 'light', 0x164: 'asleep', 0x165: 'light'}
SOUND_SWAP = {0x49: 0x4A, 0x54: 0x55, 0x5F: 0x60, 0x6A: 0x6B, 0x75: 0x76}      # Fox's lighter steps, as Tifa's

# Motions -> arguments of build_gex_model.play: (disc animation, [(frame, key), ...]) pieces. The disc runs at 30 keys a second.
IDLE, IDLE_A, IDLE_B, SHRUG, BOW = range(5)
WALK, RUN, JUMP, WHIP, SKID, POGO, FALL, LAND, SLIDE, RUN_WHIP, DUCK, UNDUCK, DUCK_IDLE, DUCK_WHIP, SPRING, TEETER, LASH, FACE_PLANT, DIZZY, YES = (
    8, 9, 10, 11, 17, 18, 19, 20, 23, 26, 27, 28, 29, 30, 32, 33, 34, 37, 40, 52)
AIR = 126
STANCE = {
    (4,): dict(clips=[(IDLE, [(0, 0), (62, 31)]), (IDLE_A, [(63, 0), (118, 27)]), (IDLE, [(119, 0), (181, 31)]), (IDLE_B, [(182, 0), (237, 27)])],
               end='loop'),
    (5,): dict(clips=[(WALK, [(0, 0), (44, 13)])], end='loop'),
    (6,): dict(clips=[(WALK, [(0, 0), (34, 13)])], end='loop'),
    (7,): dict(clips=[(WALK, [(0, 0), (26, 13)])], end='loop'),
    (8,): dict(clips=[(IDLE, [(0, 0), (10, 5)])]),
    (9,): dict(clips=[(RUN, [(0, 2), (20, 17)]), (RUN, [(21, 0), (29, 7)])]),
    (10,): dict(clips=[(RUN, [(0, 0), (22, 17)])], end='loop'),
    (11,): dict(clips=[(SKID, [(0, 0), (18, 9), (30, 9)])]),
    (14, 15): dict(clips=[(DUCK, [(0, 1), (11, 6)])]),
    (16, 17): dict(clips=[(JUMP, [(0, 0), (20, 8), (35, 8)])]),
    (18,): dict(clips=[(JUMP, [(0, 6), (50, 8)])], pitch=((0, 0), (3, 0), (30, 360), (50, 360)), height=AIR),
    (19,): dict(clips=[(JUMP, [(0, 6), (50, 8)])], pitch=((0, 0), (3, 0), (30, -360), (50, -360)), height=AIR),
    (20, 21, 51): dict(clips=[(FALL, [(0, 0), (24, 11)])], end='loop'),
    (22,): dict(clips=[(DUCK, [(0, 0), (8, 7)])]),
    (23,): dict(clips=[(DUCK_IDLE, [(0, 0), (44, 11)])], end='loop'),
    (24,): dict(clips=[(UNDUCK, [(0, 0), (10, 6)])]),
    (25, 26, 52): dict(clips=[(LAND, [(0, 0), (11, 8)])]),
    (27, 28): dict(clips=[(FALL, [(0, 0), (30, 11)])]),
    (29,): dict(clips=[(TEETER, [(0, 0), (28, 13)])], end='loop'),
    (30,): dict(clips=[(TEETER, [(0, 0), (8, 4)])]),
    (144,): dict(clips=[(DIZZY, [(0, 0), (64, 31)])], end='loop'),
}
# Bones the authored moves bend (build_gex_model.act): spine, neck, head, upper arms, forearms and hands, thighs.
SPINE, CHEST, NECK, HEAD = 10, 11, 12, 13
LEFT, RIGHT = ((23, 24), (24, 26)), ((28, 29), (29, 31))      # on from the shoulders at 22 and 27
SHOULDER = {LEFT: 22, RIGHT: 27}


def turn(bone, *keys):
    """Keys are (frame, pitch) or (frame, pitch, yaw, roll)."""
    return 'turn', bone, [k if len(k) == 4 else (*k, 0, 0) for k in keys]


def arm(side, *keys):
    """An arm pointing somewhere: (frame, left of ahead, up) for all of it, or with two more for a forearm of its own."""
    upper, fore = side
    keys = [k if len(k) == 5 else (*k, *k[1:]) for k in keys]
    return ('aim', SHOULDER[side], upper[0], [k[:3] for k in keys]), ('aim', *upper, [k[:3] for k in keys]), ('aim', *fore, [(k[0], *k[3:]) for k in keys])


def tail(*keys):
    """(frame, way, up, more way each bone, more up each bone); 180 is behind him, 0 ahead."""
    return 'tail', list(keys)


# Behind him, tip up: where his tail starts and ends.
REST = 180, -14, 0, 11


def forward_tilt(up):
    return dict(clips=[(WHIP, [(0, 5), (6, 6), (12, 6), (30, 9)])], yaw=((0, 0), (4, 25), (7, -95), (13, -125), (30, 0)),
                acts=[turn(SPINE, (0, 0), (4, 10), (7, 12), (13, 10), (30, 0)), turn(NECK, (0, 0), (4, 0, 0, 0), (7, 0, 45, 0), (13, 0, 55, 0), (30, 0)),
                      tail((0, *REST), (4, 200, 0, 8, 2), (6, 135, up * 0.5, -8, 0), (8, 95, up, -2, 0), (12, 78, up, -6, 0), (17, 100, up * 0.5, 4, 3), (30, *REST))],
                stretch=((0, 1), (5, 1), (8, 1.35), (12, 1.35), (20, 1)))


SMASH_TILT = {177: 24, 179: 4, 181: -7}


def forward_smash(up):
    """A turn with all his weight, and the tail nearly twice as long at the end of it."""
    return dict(clips=[(WHIP, [(0, 6), (15, 6), (46, 9)])], yaw=((0, 0), (6, 55), (15, 65), (19, -170), (26, -190), (46, -360)),
                acts=[turn(SPINE, (0, 0), (6, 12), (15, 16), (19, 22), (26, 18), (46, 0)), turn(NECK, (0, 0), (6, 0, -30, 0), (15, 0, -40, 0), (19, 0, 40, 0), (26, 0, 40, 0), (46, 0)),
                      tail((0, *REST), (6, 195, 0, 12, 6), (15, 200, 5, 16, 6), (17, 215, up * 0.5, 14, 0), (19, 182, up, 1, 0), (26, 172, up, -4, 0), (33, 180, up * 0.5, 0, 6), (46, *REST))],
                stretch=((0, 1), (15, 0.9), (19, 1.75), (25, 1.75), (34, 1), (46, 1)))


ATTACKS = {
    (164,): dict(clips=[(SHRUG, [(0, 0), (64, 26)])]),
    # Throws, on the frames of Falcon's scripts, which let go at 20: batted away with the tail, and tossed over his head.
    (148,): dict(clips=[(WHIP, [(0, 6), (20, 6), (44, 9)])], yaw=((0, 0), (11, 45), (15, 50), (20, -165), (26, -195), (44, -360)),
                 hold=((0, 285, 320, 0), (9, 330, 350, 0), (15, 370, 360, -10), (19, 350, 360, -10), (44, 350, 360, -10)), acts=[
        turn(SPINE, (0, 6), (9, -8), (15, 8), (20, 24), (26, 18), (44, 0)), turn(NECK, (0, 0), (15, 0, -30, 0), (20, 0, 40, 0), (26, 0, 40, 0), (44, 0)),
        *arm(LEFT, (0, 10, -5), (9, 10, 12), (15, 20, 10), (20, 60, -20), (44, 60, -60)), *arm(RIGHT, (0, -10, -5), (9, -10, 12), (15, -20, 10), (20, -60, -20), (44, -60, -60)),
        tail((0, *REST), (11, 195, -4, 12, 5), (16, 205, 4, 14, 4), (20, 182, 16, 0, 0), (26, 172, 26, -4, 4), (44, *REST))],
        stretch=((0, 1), (16, 1), (20, 1.5), (26, 1.5), (34, 1))),
    (149,): dict(clips=[(WHIP, [(0, 6), (20, 6), (46, 9)])], hold=((0, 285, 320, 0), (7, 260, 330, 0), (12, 640, 240, -60), (15, 800, 0, -100), (20, 430, -330, -170), (46, 430, -330, -170)), acts=[
        turn(SPINE, (0, 6), (7, 26), (12, -10), (20, -48), (28, -34), (46, 0)), turn(NECK, (0, 0), (7, -20), (20, -20), (46, 0)),
        *arm(LEFT, (0, 10, -5), (7, 10, -30), (12, 5, 60), (15, 0, 92), (20, 180, 40), (28, 175, 20), (46, 60, -60)), *arm(RIGHT, (0, -10, -5), (7, -10, -30), (12, -5, 60), (15, 0, 92), (20, 180, 40), (28, -175, 20), (46, -60, -60)),
        tail((0, *REST), (7, 180, 0, 0, 10), (15, 180, -16, 0, 0), (20, 150, -16, -10, 2), (28, 150, -12, -8, 4), (46, *REST))]),
    # Two karate chops, straight down and then across, and the tail.
    (165,): dict(clips=[(WHIP, [(0, 6), (5, 7), (20, 9)])], acts=[
        turn(SPINE, (0, 0, 15, 0), (3, -12, 25, 0), (6, 20, -26, 0), (9, 22, -26, 0), (20, 0)), turn(NECK, (0, 0, -15, 0), (3, 4, -25, 0), (6, -14, 26, 0), (9, -14, 26, 0), (20, 0)),
        *arm(LEFT, (0, 20, 20, 5, 70), (3, 28, 82, 12, 94), (5, 4, 38, 0, 30), (6, 0, 4, 0, -8), (9, 0, -6, 0, -16), (13, 25, -35, 5, -10), (20, 60, -60)),
        *arm(RIGHT, (0, -40, -55, -10, 40), (5, -50, -50, -10, 40), (9, -50, -50, -10, 40), (20, -60, -60)), tail((0, *REST), (5, 180, -10, 6, 8), (20, *REST))]),
    (166,): dict(clips=[(WHIP, [(0, 6), (6, 7), (22, 9)])], acts=[
        turn(SPINE, (0, 10, -20, 0), (3, -6, -42, 0), (7, 20, 40, 0), (10, 22, 42, 0), (22, 0)), turn(NECK, (0, -4, 20, 0), (3, 0, 42, 0), (7, -14, -40, 0), (10, -14, -42, 0), (22, 0)),
        *arm(RIGHT, (0, -50, 0, 0, 60), (3, -75, 58, 20, 88), (6, -10, 24, 4, 16), (7, 4, 2, 10, -8), (10, 14, -8, 24, -14), (14, -25, -35, -5, -10), (22, -60, -60)),
        *arm(LEFT, (0, 20, -20, 0, 20), (6, 50, -50, 10, 40), (10, 50, -50, 10, 40), (22, 60, -60)), tail((0, *REST), (6, 180, -10, -6, 8), (22, *REST))]),
    (195,): dict(clips=[(WHIP, [(0, 6), (8, 6), (32, 9)])], yaw=((0, 0), (3, 30), (7, -165), (12, -200), (32, -360)), acts=[
        turn(SPINE, (0, 6), (3, 10), (7, 24), (12, 18), (32, 0)), turn(NECK, (0, 0), (7, 0, 40, 0), (12, 0, 40, 0), (32, 0)),
        tail((0, *REST), (3, 195, -4, 12, 4), (5, 215, -4, 12, 2), (7, 182, 2, 0, 2), (12, 172, 26, -4, 6), (20, 180, 10, 0, 8), (32, *REST))],
        stretch=((0, 1), (4, 1), (7, 1.4), (12, 1.4), (20, 1))),
    # A run into a slide on the root of his tail, feet first, the tail curled up behind him.
    (167,): dict(clips=[(RUN, [(0, 2), (5, 7)]), (SLIDE, [(6, 0), (24, 12)]), (LAND, [(25, 2), (38, 8)])], travel=((0, 0), (5, 190), (10, 470), (18, 780), (26, 950), (38, 990)),
                 height=((0, 128), (5, 100), (7, 50), (24, 50), (27, 95), (38, 126)), acts=[
        turn(SPINE, (0, 20), (5, 10), (7, -22), (24, -22), (26, 10), (38, 0)), ('aim', 2, 3, [(0, 0, -60), (5, 0, -40), (7, 6, 2), (24, 6, 2), (27, 8, -70), (38, 8, -84)]),
        ('aim', 3, 4, [(0, 180, -60), (5, 0, -50), (7, 4, 4), (24, 4, 4), (27, 0, -88), (38, 0, -88)]), ('aim', 6, 7, [(0, 0, -100), (5, 0, -70), (7, -8, 14), (24, -8, 14), (27, -8, -70), (38, -8, -84)]),
        ('aim', 7, 8, [(0, 180, -30), (5, 0, -60), (7, -5, -24), (24, -5, -24), (27, 0, -88), (38, 0, -88)]),
        tail((0, 180, 10, 0, 0), (5, 180, 0, 0, 6), (8, 180, -6, 0, 14), (16, 180, -6, 6, 16), (24, 180, -6, -6, 14), (38, *REST))]),
    (168,): forward_tilt(24), (170,): forward_tilt(3), (172,): forward_tilt(-9),
    # Coiled down, then a snap of the jaws straight overhead.
    (174,): dict(clips=[(WHIP, [(0, 9), (32, 9)])], height=((0, 126), (4, 96), (6, 98), (9, 146), (14, 140), (20, 126), (32, 126)), acts=[
        ('aim', 2, 3, [(0, 0, -86), (5, 40, -45), (9, 0, -88), (32, 0, -86)]), ('aim', 3, 4, [(0, 180, -88), (5, 200, -60), (9, 180, -88), (32, 180, -88)]),
        ('aim', 6, 7, [(0, 0, -86), (5, -40, -45), (9, 0, -88), (32, 0, -86)]), ('aim', 7, 8, [(0, 180, -88), (5, 160, -60), (9, 180, -88), (32, 180, -88)]),
        turn(SPINE, (0, 0), (5, 42), (9, -8), (14, -8), (32, 0)), turn(NECK, (0, 0), (5, 10), (8, -28), (14, -28), (32, 0)), turn(HEAD, (0, 0), (5, 5), (8, -44), (14, -40), (32, 0)),
        *arm(LEFT, (0, 60, -60), (5, 150, -10), (9, 90, -60), (32, 60, -60)), *arm(RIGHT, (0, -60, -60), (5, -150, -10), (9, -90, -60), (32, -60, -60)),
        tail((0, *REST), (5, 180, 0, 0, 14), (9, 180, -24, 0, -2), (14, 180, -24, 0, 2), (32, *REST))]),
    # Down on all fours, the tail across the floor in front of him: Mewtwo's.
    (176,): dict(clips=[(DUCK_WHIP, [(0, 0), (5, 9), (24, 9)])], yaw=((0, 0), (3, 25), (6, -120), (11, -150), (24, 0)), acts=[
        turn(NECK, (0, 0), (6, 0, 50, 0), (11, 0, 60, 0), (24, 0)),
        tail((0, 180, -4, 0, 3), (3, 195, -4, 10, 2), (5, 150, -9, -6, 2.5), (6, 122, -9, -2, 2.5), (11, 100, -9, -8, 2.5), (24, 180, -4, 0, 3))],
        stretch=((0, 1), (4, 1), (6, 1.35), (11, 1.35), (18, 1))),
    **{(m,): forward_smash(up) for m, up in SMASH_TILT.items()},
    (183,): dict(clips=[(DUCK_WHIP, [(0, 0), (6, 0.7), (12, 1.2), (24, 6), (44, 9)])], yaw=((0, 0), (12, 0), (28, -360), (44, -360))),
    (184,): dict(clips=[(RUN_WHIP, [(0, 0), (4, 1), (12, 5), (20, 8)]), (RUN_WHIP, [(21, 0.5), (30, 5), (38, 8)])], height=AIR),
    # Head back, then all of him behind it on the way down: Yoshi's, without the big head.
    (185,): dict(clips=[(JUMP, [(0, 6), (40, 8)])], height=AIR, pitch=((0, 0), (4, -28), (9, -34), (12, 42), (19, 50), (40, 0)), acts=[
        turn(SPINE, (0, 0), (4, -16), (9, -22), (12, 14), (19, 18), (40, 0)), turn(NECK, (0, 0), (4, -25), (9, -36), (12, 2), (19, 6), (40, 0)), turn(HEAD, (0, 0), (9, -12), (12, -12), (19, -8), (40, 0)),
        *arm(LEFT, (0, 60, -30), (9, 40, 60), (12, 150, 10), (19, 150, 0), (40, 60, -40)), *arm(RIGHT, (0, -60, -30), (9, -40, 60), (12, -150, 10), (19, -150, 0), (40, -60, -40)),
        tail((0, 180, -10, 0, 8), (9, 180, -40, 0, 0), (12, 180, 30, 0, 14), (19, 180, 20, 0, 12), (40, 180, -10, 0, 8))]),
    # Mewtwo's two: a flick straight out behind him, and an arc over his head from back to front.
    (186,): dict(clips=[(JUMP, [(0, 6), (34, 8)])], height=AIR, pitch=((0, 0), (6, -14), (9, 40), (14, 44), (34, 0)), acts=[
        turn(NECK, (0, 0), (6, 0, 20, 0), (9, -30, 50, 0), (14, -30, 50, 0), (34, 0)), *arm(LEFT, (0, 60, -30), (9, 40, -40), (34, 60, -40)), *arm(RIGHT, (0, -60, -30), (9, -40, -40), (34, -60, -40)),
        tail((0, 180, -10, 0, 8), (6, 180, -62, 0, -9), (8, 180, -46, 0, -2), (9, 180, -38, 0, 0), (13, 180, -24, 0, 3), (19, 180, 5, 0, 10), (34, 180, -10, 0, 8))],
        stretch=((0, 1), (6, 0.95), (9, 1.45), (13, 1.45), (19, 1))),
    (187,): dict(clips=[(JUMP, [(0, 6), (36, 8)])], height=AIR, pitch=((0, 0), (5, -16), (12, 16), (18, 20), (36, 0)), acts=[
        turn(SPINE, (0, 0), (5, -8), (12, 20), (18, 20), (36, 0)), turn(NECK, (0, 0), (5, 0), (12, -20), (18, -10), (36, 0)),
        *arm(LEFT, (0, 60, -30), (12, 90, 0), (36, 60, -40)), *arm(RIGHT, (0, -60, -30), (12, -90, 0), (36, -60, -40)),
        tail((0, 180, -10, 0, 8), (4, 180, -30, 0, 4), (6, 180, 30, 0, -4), (8, 180, 66, 0, -2), (10, 180, 88, 0, 0), (13, 180, 118, 0, 4), (17, 180, 126, 0, 5), (24, 180, 70, 0, 8), (36, 180, -10, 0, 8))],
        stretch=((0, 1), (4, 1), (7, 1.35), (15, 1.35), (22, 1))),
    (188,): dict(clips=[(POGO, [(0, 0), (4, 1.5), (10, 3), (58, 4), (68, 6)])], height=150),
    (199, 200): dict(clips=[(FALL, [(0, 0), (24, 11)])], end='loop'),
    (201, 202): dict(clips=[(FACE_PLANT, [(0, 0), (12, 5), (54, 22)])]),
    (205, 208): dict(clips=[(SHRUG, [(0, 0), (12, 6), (24, 9), (40, 26)])]),
    (210, 213): dict(clips=[(RUN_WHIP, [(0, 0), (5, 1)]), (RUN_WHIP, [(6, 1), (15, 8)]), (RUN_WHIP, [(16, 0.5), (24, 8)]),
                            (RUN_WHIP, [(25, 0.5), (33, 8)]), (FALL, [(34, 0), (50, 8)])], height=AIR),
}


def lick(clips, **how):
    """The tongue, on the ground and in the air: rear back, all of him behind it, and once it is home a spin with the tail for whoever
    came along. GEX_TONGUE_* in ftremixgex.c are its frames; a miss ends before the spin."""
    return dict(clips=clips, yaw=((0, 0), (33, 0), (36, 40), (40, -170), (45, -200), (60, -360)), acts=[
        turn(SPINE, (0, 0), (5, -26), (8, 26), (15, 30), (27, 6), (33, 0), (40, 20), (45, 16), (60, 0)), turn(NECK, (0, 0), (5, -14), (8, 6), (15, 6), (27, 0), (40, 0, 40, 0), (45, 0, 40, 0), (60, 0)),
        turn(HEAD, (0, 0), (5, -10), (8, -32), (15, -36), (27, -8), (33, 0), (60, 0)),
        *arm(LEFT, (0, 60, -60), (5, 60, 20, 20, 60), (8, 140, -30), (15, 140, -30), (33, 50, -40, 10, 10), (60, 60, -60)),
        *arm(RIGHT, (0, -60, -60), (5, -60, 20, -20, 60), (8, -140, -30), (15, -140, -30), (33, -50, -40, -10, 10), (60, -60, -60)),
        tail((0, *REST), (5, 180, -12, 0, 14), (8, 180, 4, 0, 2), (15, 180, 6, 0, 3), (33, *REST), (36, 200, 0, 12, 4), (38, 215, 0, 12, 2), (40, 182, 4, 0, 0), (45, 172, 12, -4, 4), (60, *REST))],
        stretch=((0, 1), (36, 1), (40, 1.5), (45, 1.5), (52, 1)), **how)


ATTACKS[203,] = lick([(WHIP, [(0, 9), (7, 6), (33, 6), (60, 9)])])
ATTACKS[204,] = lick([(JUMP, [(0, 6), (60, 8)])], height=AIR)
# Picked, and three ways to win.
POSES = {1: dict(clips=[(SHRUG, [(0, 0), (54, 26)])]), 2: dict(clips=[(YES, [(0, 0), (112, 56)])]),
         3: dict(clips=[(IDLE_B, [(0, 0), (54, 27)])]), 4: dict(clips=[(BOW, [(0, 0), (72, 36)])])}
TIP, FORE, MIDDLE, BUTT, SKULL, FIST, FIST_TWO, FOOT, BODY = 35, 34, 32, 30, 12, 10, 16, 22, 0        # joints for his hitboxes: down the tail, and where he stands
HOLD = body.HOLD + 4            # and where he holds things and people: Falcon's 29
ELECTRIC = 2
# His forward throw, in place of Falcon's slam: what becomes of them, damage, angle, scale, weight, base, element; then for a grip that is lost.
THROW, THROW_AT = (52, 11, 42, 70, 0, 75, 0, -1, 6, 361, 100, 0, 0, 0), 0xFFFFFFFE
HOLDS = 0x10000000              # and one behind, for whoever he has
HIDDEN = 0x1C                   # the joints the game adds when an animation asks for them
HOLD_MAP = [*range(29), HOLD, *range(30, 128)]
TRAVELS = 0x40000000            # the animation has a joint in front that moves him


def hit(number, joint, damage, size, angle, scale, power=0, hold=0, at=(0, 0, 0), level=1, element=0, kick=1):
    """A hitbox. `hold` is set knockback, for hits that lead into the next."""
    x, y, z = (v & 0xFFFF for v in at)
    return (3 << 26 | number << 23 | joint << 13 | damage << 5 | 1 << 4 | element, size << 16 | x, y << 16 | z,
            angle << 22 | scale << 12 | hold << 2 | 3, level << 21 | kick << 17 | power << 7)


def own_scripts():
    """Motion -> words. Times are animation frames."""
    at, after, clear = (lambda n: (2 << 26 | n,)), (lambda n: (1 << 26 | n,)), (6 << 26,)
    voice, sound, swing = (lambda v: (17 << 26 | FGM[v],)), (lambda v: (14 << 26 | v,)), (19 << 26 | 0x2B,)
    big, lag, flag = (19 << 26 | 0x29,), (lambda n: (22 << 26 | n,)), (21 << 26 | 1,)

    def tail(damage, angle, scale, power, size=230, level=1):
        return (*hit(0, TIP, damage, size, angle, scale, power, level=level), *hit(1, MIDDLE, damage, size, angle, scale, power, level=level),
                *hit(2, BUTT, damage, size - 20, angle, scale, power, level=level))

    def whip(begin, end, damage, angle, scale, power, size=230, level=1, cry='light'):
        return (*at(begin), *(voice(cry) if cry else ()), *tail(damage, angle, scale, power, size, level), *(big if level > 1 else swing), *at(end), *clear)

    def club(begin, end, damage, angle, scale, power, size=230, level=1, cry='light', element=0, clean=True):
        """The whole tail, for the moves that lay it out: four hitboxes down its length."""
        return (*(at(begin) if begin else ()), *(voice(cry) if cry else ()), *(w for n, j in enumerate((TIP, FORE, MIDDLE, BUTT)) for w in hit(n, j, damage, size, angle, scale, power, level=level, element=element)),
                *(big if level > 1 else swing), *(at(end) if end else ()), *(clear if clean else ()))

    def swipe(damage, angle, scale, power, size):
        return tuple(w for n, j in enumerate((TIP, FORE, MIDDLE, BUTT)) for w in hit(n, j, damage, size, angle, scale, power))

    tilt = (*club(6, 12, 11, 361, 100, 8), 0)
    smash = (*club(17, 25, 18, 361, 100, 30, 270, 2, 'smash1'), 0)
    follow = (22 << 26 | 1,)
    # The same push at any damage: the base does it. Without any growth the game drops the hit altogether, damage and all.
    punch = lambda begin, end, damage, joint, hold, cry: (*at(begin), *(voice(cry) if cry else ()), *hit(0, joint, damage, 200, 361, 10, hold - 2, 1, level=0, kick=0),
                                                          *hit(1, joint - 1, damage, 170, 361, 10, hold - 2, 1, level=0, kick=0), *swing, *at(end), *clear)
    air = {
        184: (*lag(14), *whip(4, 13, 10, 361, 95, 15), *whip(23, 31, 8, 361, 95, 15, cry=None), *lag(0), 0),
        # The slam: down, and hard from the head itself.
        185: (*lag(24), *at(10), *voice('smash2'), *big, *at(11), *hit(0, SKULL, 15, 270, -85 & 0x3FF, 100, at=(0, 30, 60), level=2), *hit(1, 7, 12, 230, 361, 95, 15, level=2),
              *at(19), *clear, *at(32), *lag(0), 0),
        186: (*lag(16), *club(8, 0, 13, 361, 100, 10, 240, 2, clean=False), *at(12), *swipe(8, 361, 100, 0, 220), *at(18), *clear, *at(26), *lag(0), 0),
        187: (*lag(14), *club(6, 16, 12, 80, 105, 22, 240), *at(26), *lag(0), 0),
        188: (*lag(24), *whip(5, 60, 9, 290, 60, 25, 260, cry=None), *lag(0), 0)      # the game says his line, once: ftRemixGexAttackAirLwUpdate,
    }
    spin = (*at(6), *voice('usp'), *big)
    for frame in (6, 13, 20, 27):
        spin += (*at(frame), *hit(0, BODY, 2, 460, 90, 100, hold=24, at=(0, 380, 190)), *hit(1, BODY, 2, 460, 90, 100, hold=24, at=(0, 380, -190)),
                 *swing, *after(4), *clear)
    spin += (*at(34), *hit(0, BODY, 6, 560, 70, 110, 55, at=(0, 420, 0), level=2), *big, *after(4), *clear, 0)
    click = (*at(8), *voice('dsp'), *at(14), *flag, *hit(0, BODY, 7, 620, 60, 85, 45, at=(0, 380, 0), level=2, element=ELECTRIC), *after(5), *clear, 0)
    # The hitbox rides on the tip of the tongue (ftRemixGexTongue). On the ground it is a grab instead.
    lash = (*at(5), *voice('nsp'), *at(8), *sound(0x2B), *hit(0, BODY, 5, 230, 80, 100, hold=34, at=(0, 400, 200)), *at(27), *clear,
            *club(38, 45, 12, 361, 100, 35, 270, 2, 'smash2'), 0)
    slide = (*at(4), *voice('light'), *at(6), *swing, *hit(0, FOOT, 11, 260, 60, 80, 45, level=1), *hit(1, BODY, 11, 300, 60, 80, 45, at=(0, 170, 40)), *at(12),
             *hit(0, FOOT, 7, 230, 70, 70, 40), *hit(1, BODY, 7, 260, 70, 70, 40, at=(0, 170, 40)), *at(24), *clear, 0)
    bite = (*at(7), *voice('uptilt'), *big, *hit(0, SKULL, 11, 300, 88, 105, 30, at=(0, 40, 70), level=2), *hit(1, 7, 9, 260, 85, 100, 25), *at(13), *clear, 0)
    swat = (12 << 26, THROW_AT, 20 << 26, *at(4), 29 << 26 | 2, *at(15), *voice('smash2'), *big, *at(20), *sound(0x1F), 23 << 26 | 1, 47 << 26 | 1, 29 << 26 | 1, 0)
    return {**air, 148: swat, 164: (*at(2), *voice('taunt'), 0),
            165: (*at(3), *voice('smash3'), *punch(5, 9, 3, FIST, 22, None), *at(10), *follow, 0), 166: (*punch(6, 10, 3, FIST_TWO, 22, None), *at(11), *follow, 0),
            195: (*club(6, 12, 6, 361, 100, 50, 240, 2, 'smash2'), 0), 167: slide,
            **{m: tilt for m in (168, 170, 172)}, 174: bite, 176: (*club(5, 11, 10, 75, 100, 15, 220), 0), **{m: smash for m in (177, 179, 181)},
            183: (*whip(13, 20, 14, 25, 95, 35, 260, 2, 'dsmash'), *whip(21, 27, 14, 25, 95, 35, 260, 2, None), 0),
            199: (0,), 200: (0,), 201: (*sound(0xD3), 0), 202: (*sound(0xD3), 0),
            203: lash, 204: lash, 205: click, 208: click, 210: spin, 213: spin}


# ---- files ----

def model_file(pak, rig, icons, logo, body=body):
    """Falcon's model file with his tree, stock icons and series logo behind it. Returns it, the tree's place and the palettes'."""
    data, intern, extern, deps = payload(pak, MODEL)
    data = bytearray(data)
    slots = [list(s) for s in reloc_slots(data, intern)]
    targets = {s[0]: s for s in slots}
    _, sprite, bitmap, _ = sprite_buffer(data, intern, STOCK_SPRITE)
    if (bitmap.width_img, bitmap.actualHeight, data[STOCK_SPRITE + 49]) != (16, 10, 0):
        raise SystemExit("Falcon's stock icon is not the 16x10 CI4 template")
    struct.pack_into('>H', data, sprite.bitmap_off + 2, 8)
    data += bytes(-len(data) % 8)
    targets[(sprite.bitmap_off + 8) // 4][1] = len(data) // 4
    data += bytes(80)
    luts = []
    for row in icons:
        luts.append(len(data))
        data += row
    targets[(STOCK_SPRITE + 32) // 4][1] = luts[0] // 4
    struct.pack_into('>HH', data, STOCK_SPRITE + 28, 0, 88)
    data[STOCK_SPRITE + 49] = 1
    # The logo behind his damage, as robert_emblem.add_hud makes Robert's.
    size, at = robert_emblem.HUD_SIZE, tifa.LOGO
    place = sprite_buffer(data, intern, at)[1].bitmap_off
    data += bytes(-len(data) % 8)
    targets[(place + 8) // 4][1] = len(data) // 4
    data += bytes(32 * size // 2)
    struct.pack_into('>hh', data, at + 4, size, size)
    struct.pack_into('>hh', data, at + 0x2C, size, size)
    struct.pack_into('>hh', data, place, size, 32)
    struct.pack_into('>h', data, place + 12, size)
    tree = len(data)
    data += body.build_tree(rig)
    write_chain(data, slots)
    write_sprite(data, intern, STOCK_SPRITE, bytes(range(1, 81)))
    write_sprite(data, intern, at, robert_emblem.picture(logo, 32, size, size / 2, size / 2, size / 2 - 0.3, 15))
    return (bytes(data), intern, extern, deps), tree, luts


def centre(data, stream):
    """Moves the shield of one of the leaning poses back over him: up and ahead are its only two numbers."""
    at = stream * 4
    while True:
        word = struct.unpack_from('>I', data, at)[0]
        op, which, at = word >> 25, word >> 15 & 0x3FF, at + 4
        if op == 0:
            return
        if op not in (3, 4, 11) or which not in (0x10, 0x60):
            raise SystemExit(f'a shield animation of another kind: {word:#x}')
        if which == 0x60:
            struct.pack_into('>f', data, at + 4, struct.unpack_from('>f', data, at + 4)[0] + SHIELD_BACK)
        at += 4 * bin(which).count('1')


def shield_poses(pak, rig, body=body):
    """Falcon's shield poses with room for the tail joints. Returns the file and where each table went."""
    data, intern, extern, deps = payload(pak, SHIELD_POSES)
    slots = [list(s) for s in reloc_slots(data, intern)]
    streams, data, moved = dict(map(tuple, slots)), bytearray(data), {}
    row, count = 0x2C, body.FALCON + 1      # the root and his joints; the one that leans the body comes last
    if struct.unpack_from('>i', data, (count + 1) * row)[0] != 18:
        raise SystemExit("the shield pose's joints are not where they were")
    main = payload(pak, MAIN)
    tables = [t * 4 for (_, t), d in zip(extern_chain(bytearray(main[0]), main[2]), main[3]) if d == SHIELD_POSES and t]
    moved[0] = len(data)
    data += data[:count * row]
    tail = body.build_tree(rig)[body.TAIL * row:body.JOINTS * row]
    for i in range(0, len(tail), row):
        data += struct.pack('>i', struct.unpack_from('>i', tail, i)[0] + 1) + tail[i + 4:i + row]
    data += data[count * row:(count + 2) * row]
    at = len(data) - 2 * row + 16
    struct.pack_into('>f', data, at, struct.unpack_from('>f', data, at)[0] + SHIELD_BACK)
    for table in sorted(set(tables)):
        moved[table] = len(data)
        shield = streams[table // 4 + count]
        centre(data, shield)
        for joint in range(count + 1):
            stream = streams.get(table // 4 + joint)
            if stream is not None:
                # the shield's own comes last, behind the tail's: with the stick held it goes where this one says
                slots.append([len(data) // 4 + joint + (len(tail) // row if joint == count else 0), stream])
        data += bytes((count + len(tail) // row + 1) * 4)
    slots.sort()
    write_chain(data, slots)
    return (bytes(data), slots[0][0], extern, deps), moved


def main_file(pak, links, model_id, shield_id, tree, luts, moved, rig, hold_reach=body.HOLD_REACH, attributes=None):
    data, intern, extern, deps = payload(pak, MAIN)
    data = bytearray(data)
    ext = [[slot, target, dep] for (slot, target), dep in zip(extern_chain(data, extern), deps)]
    # Falcon's materials and hands stay with him (install_robert.clone_main), and so do his six stock palettes.
    gone = {0x1BC, 0x1C0, 0x1CC, 0x1D0, *range(0x388, 0x3A0, 4)}
    for slot, _, _ in ext:
        if slot * 4 in gone:
            struct.pack_into('>I', data, slot * 4, 0)
    ext = [e for e in ext if e[0] * 4 not in gone]
    for e in ext:
        if e[2] == SHIELD_POSES:
            e[1], e[2] = moved[e[1] * 4] // 4, shield_id
        elif e[2] == MODEL:
            e[2] = model_id
            if e[0] * 4 in (0x1B8, 0x1C8):
                e[1] = tree // 4
    inner = []
    for slot, target in reloc_slots(data, intern):
        if slot * 4 in (0x14C + 24, 0x14C + 48):
            struct.pack_into('>I', data, slot * 4, 0)
            continue
        inner.append([slot, target])
    data += bytes(-len(data) % 8)
    lists = [s for s in inner if s[1] * 4 == 0x388]
    if len(lists) != 1:
        raise SystemExit('stock palette list not found')
    lists[0][1] = len(data) // 4
    for lut in luts:
        ext.append([len(data) // 4, lut // 4, model_id])
        data += bytes(4)
    # Nothing reads these words: a link makes the game load the file, his geometry for one, along with him.
    for link in links:
        ext.append([len(data) // 4, 0, link])
        data += bytes(4)
    inner.append([(ATTR + 0x324) // 4, len(data) // 4])
    scales = rig.scales()
    for joint in range(37):
        data += struct.pack('>3f', *((SHIELD_REACH,) * 3 if joint == 3 else scales[joint - 4] if 4 <= joint < HOLD else (1, 1, hold_reach) if joint == HOLD else (1, 1, 1)))
    # Which joints there are: one bit each. The list in the file is the hidden parts' too, so his is a new one.
    setup = next(s for s in inner if s[0] * 4 == ATTR + 0x29C)
    setup[1] = len(data) // 4
    data += struct.pack('>II', 0xFFFFFFFF, 0)
    (attributes or gex_attributes)(data)
    # Falcon holds people and crates at joint 29, which is Gex's tail.
    for at, old in ((HIDDEN + 3 * 16, 29), (ATTR + 0x334, 29)):
        if struct.unpack_from('>i', data, at)[0] != old:
            raise SystemExit('the joint for holding things is not where it was')
        struct.pack_into('>i', data, at, HOLD)
    inner.sort()
    ext.sort()
    write_chain(data, inner)
    write_chain(data, [e[:2] for e in ext])
    return bytes(data), inner[0][0], ext[0][0], [e[2] for e in ext]


def gex_attributes(data):
    def put(at, *values):
        struct.pack_into(f'>{len(values)}f', data, ATTR + at, *values)
    put(0x00, SIZE, 44.0, 34.0, 26.0)       # with the lengths of his three walks
    # Quick and light: walk, friction, dash, its slowing, run, crouch before a jump, jump, second jump, air.
    put(0x20, 0.36, 1.7, 72.0, 5.0, 64.0, 4.0, 0.33, 0.95, 26.0, 0.36, 0.95, 0.04, 31.0, 0.3, 3.0, 58.0, 90.0)
    put(0x68, 1.04)                 # takes a little more knockback than Falcon
    put(0x74, SHIELD)
    put(0x7C, 150.0, 90.0)          # shadow, pushing width
    put(0x8C, 185.0, 1650.0)        # camera
    put(0x9C, 290.0, 170.0, 0.0, 100.0)     # the box the ground touches
    old = struct.unpack_from('>7H', data, ATTR + 0xB4)
    if old != (0x163, 0x120, 0x15D, 0x15F, 0x155, 0x154, 0x161):
        raise SystemExit(f'voices are not where they were: {old}')
    struct.pack_into('>7H', data, ATTR + 0xB4, FGM['dead'], 0x121, *(FGM[n] for n in ('star', 'damage', 'smash1', 'smash2', 'smash2')))
    struct.pack_into('>H', data, ATTR + 0xE8, FGM['heavy'])
    # Where he can be hit: hips, chest up to the neck and head; arms and legs as Falcon's.
    for row, joint, box in ((0, 5, (0, -30, -20, 130, 90, 120)), (1, 6, (0, 60, 0, 165, 175, 140)), (2, 12, (0, 45, 45, 120, 110, 150))):
        at = ATTR + 0x104 + row * 36
        if struct.unpack_from('>i', data, at)[0] != joint:
            raise SystemExit('the hurtboxes are not where they were')
        struct.pack_into('>6f', data, at + 12, *box)


# ---- moves ----

JUMPS = 16, 17, 18, 19
UP_SMASH = 182


def shape_script(bank, begin, motion=None):
    """His voice and lighter steps, and hitboxes that make up for his size, in the script copied to `begin`."""
    off = begin
    while off < len(bank.ram):
        if off in bank.throws:
            off += 56
            continue
        words = list(struct.unpack_from(f'>{command_size(struct.unpack_from(">I", bank.ram, off)[0]) // 4}I', bank.ram, off))
        op, value = words[0] >> 26, words[0] & 0x3FFFFFF
        if words[0] >> 24 >= 0xD0:
            pass
        elif motion in JUMPS and op in (14, 17) or motion == UP_SMASH and op == 20:
            words[0] = 17 << 26 | FGM['jump' if motion in JUMPS else 'upsmash']
        elif op in (17, 18):
            words[0] = 17 << 26 | FGM[VOICE_SWAP.get(value, 'light')]
        elif op in (14, 15, 16) and value in SOUND_SWAP:
            words[0] = op << 26 | SOUND_SWAP[value]
        elif op == 3:
            words[1] = int((words[1] >> 16) * 1.2) << 16 | words[1] & 0xFFFF
        struct.pack_into(f'>{len(words)}I', bank.ram, off, *words)
        off += len(words) * 4


def add_moves(pak, ram, rig, base):
    blob = (ASSETS / 'remix' / 'fighters.bin').read_bytes()
    rows, record, region, _ = motion_rows(blob, CAPTAIN)
    fox = motion_rows(blob, FOX)[0]
    count, start = struct.unpack_from('<II', blob, record + 0x3C)
    menu = [list(struct.unpack_from('<III', blob, region + start + i * 12)) for i in range(count)]
    bank, files, made = ScriptBank(ram, pak), [], {}

    def add(key, build):
        if key not in made:
            made[key] = base + len(files)
            files.append(build())
        return made[key]

    def with_tail(anim, flags):
        """Falcon's own, for the motions the disc has nothing for."""
        if anim == 0:
            return 0
        if flags & 0x1F:
            raise SystemExit(f'animation {anim:#x} is in another format: {flags:#x}')
        lead = (flags >> 31 & 1) + (flags >> 30 & 1)
        data, intern, _, _ = payload(pak, anim)
        return add((anim, lead), lambda: body.extend(rig, data, reloc_slots(data, intern), lead, anim * 0.7))

    def script(moveset, addr, joints=None, motion=None):
        if addr in (0, 0x80000000):
            return addr
        bank.copied.clear()
        begin = len(bank.ram) + -len(bank.ram) % 4
        copy = bank.copy_script(moveset, addr, joints)
        shape_script(bank, begin, motion)
        return copy

    own = {m: spec for group in (STANCE, ATTACKS) for ms, spec in group.items() for m in ms}
    words, placed = own_scripts(), {}
    stance, out = {}, []
    clips = lambda spec: add(('own', id(spec)), lambda: body.play(rig, **spec))
    for ms, spec in STANCE.items():
        stance[rows[ms[0]][0]] = spec
    for motion, (anim, addr, flags) in enumerate(rows):
        spec = own.get(motion) or stance.get(anim if anim else None)
        if motion == 182:       # Fox's flip, tail and all
            anim, addr, flags = fox[182]
            data, slots = convert(pak, anim, flags, 'fox')
            anim = add(('fox', anim), lambda: body.extend(rig, bytes(data), slots, (flags >> 31 & 1) + (flags >> 30 & 1)))
            out.append([anim, script(FOX_MOVES, addr, FALCO_MAP, motion), flags])
            continue
        if spec:
            anim, flags = clips(spec), (TRAVELS if spec.get('travel') else 0) | (HOLDS if spec.get('hold') else 0)       # no joints in front, and the usual format: some of Falcon's have another
        else:
            anim = with_tail(anim, flags)
        if motion in words:
            key = words[motion]
            if key not in placed:
                if motion == 148:       # the throw itself is written down first
                    key_at = RAM_BASE + len(bank.ram)
                    bank.ram += struct.pack('>14i', *THROW)
                    placed[key] = RAM_BASE + len(bank.ram)
                    bank.ram += struct.pack(f'>{len(key)}I', *(key_at if w == THROW_AT else w for w in key))
                else:
                    placed[key] = RAM_BASE + len(bank.ram)
                    bank.ram += struct.pack(f'>{len(key)}I', *key)
            addr = placed[key]
        elif not 44 <= motion <= 48:    # launched: these point at damage data
            addr = script(MOVES, addr, HOLD_MAP, motion)
        out.append([anim, addr, flags])
    for k, r in enumerate(menu):
        if k in POSES:
            r[0], r[1], r[2] = clips(POSES[k]), 0x80000000, 0
        elif r[0] in stance:
            r[0], r[2] = clips(stance[r[0]]), 0
        else:
            r[0] = with_tail(r[0], r[2])
            if r[1] not in (0, 0x80000000):
                r[1] = 0x80000000       # Falcon's shouts
    return out, menu, files, bytes(bank.ram)


# ---- pictures ----

def standing(rig, picture, clip=IDLE, key=4):
    m, img, tris = picture
    R, T = body.pose_points(rig, *body.disc_pose(rig, clip, key))
    return body.picture_tris(rig, m, tris, R, T), {'face': img}, T


def head(rig, picture, size, half, yaw, up=60, ahead=60, ss=3):
    tris, faces, T = standing(rig, picture)
    x, y, z = T[8]
    return render(tris, size, yaw, (x, y + up, z + ahead), half, 0, faces, ss=ss)


def icons(rig, pictures):
    """The palette of the stock icon in every outfit: one entry for each pixel of a small picture of his head."""
    out = []
    for p in pictures:
        img = head(rig, p, (8, 8), 112, 0.9, 5, 58, 8)
        row = [0] * 80
        for y in range(8):
            for x in range(8):
                r, g, b, a = img.getpixel((x, y))
                if a > 110:
                    row[(y + 1) * 8 + x] = color(tuple(min(255, int(c * 1.15)) for c in (r, g, b)))
        out.append(struct.pack('>88H', 0, *row, *([0] * 7)))
    return out


def emblem(rig, picture):
    """His face as flat triangles, with the lines of the eye and the mouth left open, for robert_emblem's three pictures:
    a render of his head, cut into rows."""
    rows = 48
    img = head(rig, picture, (rows, rows), 108, 0.95, -2, 58, 6)
    def solid(x, y):
        r, g, b, a = img.getpixel((x, y))
        is_mouth, is_line = r > 120 and g < r * 0.62, max(r, g, b) < 105 or b > g * 1.25 and max(r, g, b) < 170
        return a > 127 and not is_mouth and not is_line
    runs = []
    for y in range(rows):
        x = 0
        while x < rows:
            begin = x
            while x < rows and solid(x, y):
                x += 1
            if x > begin:
                runs.append((begin, x, y))
            x += 1
    k, out = robert_emblem.OUTER * 2 / rows, []
    for a, b, y in runs:
        x0, x1, y0, y1 = ((v - rows / 2) * k for v in (a, b, rows - y - 1, rows - y))
        out += [((x0, y0), (x1, y0), (x1, y1)), ((x0, y0), (x1, y1), (x0, y1))]
    return out


def add_art(pak, rig, pictures, logo):
    back = Image.new('RGBA', (128, 128))
    for y in range(128):
        for x in range(128):
            t = y / 127
            back.putpixel((x, y), (int(70 - 40 * t), int(40 - 20 * t), int(120 - 60 * t), 255))
    back.alpha_composite(head(rig, pictures[0], (128, 128), 150, 0.75, 0, 50))
    portrait = back.resize((32, 32), Image.Resampling.LANCZOS)
    fid, flash_at = tifa.PORTRAITS, tifa.PORTRAIT_FLASH
    data, intern, extern, deps = payload(pak, fid)
    pak = replace_file(pak, fid, data + bytes(PORTRAIT - len(data)), intern, extern, deps)
    pak = add_sprite(pak, fid, PORTRAIT, tifa.PORTRAIT_SOURCE, False, rgba5551(portrait), (32, 32, 32))
    data, intern, extern, deps = payload(pak, fid)
    pak = replace_file(pak, fid, data + bytes(PORTRAIT + flash_at - len(data)), intern, extern, deps)
    flash = ImageEnhance.Brightness(portrait).enhance(1.45)
    pak = add_sprite(pak, fid, PORTRAIT + flash_at, tifa.PORTRAIT_SOURCE + flash_at, False, rgba5551(flash), (32, 32, 32))
    portrait.save(str(WORKSPACE / 'gex/portrait.png'))
    pak = robert_emblem.add_logo(pak, logo, LOGO_SPRITE)
    return robert_emblem.add_model(pak, logo, MODEL_DESC)


def write_voices():
    clips, first = [tifa.clip(VOICES / (f'{n}.wav' if isinstance(n, str) else f'{n:03d}.wav')) for _, n in CLIPS], 0
    clips[FGM['jump'] - FIRST_FGM] = tifa.array.array('h', (v * 2 // 5 for v in clips[FGM['jump'] - FIRST_FGM]))     # he jumps a lot
    words = [len(clips)]
    for c in clips:
        words += [first, len(c)]
        first += len(c)
    (ASSETS / 'audio' / 'gex_voices.bin').write_bytes(struct.pack(f'<{len(words)}I', *words) + b''.join(c.tobytes() for c in clips))
    # His victory music: the short song of the disc's bonus channel (gex/tools/music.py: render 063 3).
    theme = tifa.clip(THEME)
    (ASSETS / 'audio' / 'gex_theme.bin').write_bytes(struct.pack('<3I', 1, 0, len(theme)) + theme.tobytes())


def main():
    pak_path, ram_path = ASSETS / 'reloc.pak', ASSETS / 'remix' / 'ram_image.bin'
    pak = pak_path.read_bytes()
    base = struct.unpack_from('<I', pak, 12)[0]
    rig = body.Rig(payload(pak, MODEL)[0])
    geom, pictures = body.build_geometry(rig)
    logo = emblem(rig, pictures[0])
    model, tree, luts = model_file(pak, rig, icons(rig, pictures), logo)
    shield, moved = shield_poses(pak, rig)
    main_data = main_file(pak, [base], base + 1, base + 3, tree, luts, moved, rig)
    rows, menu, anims, ram = add_moves(pak, tifa.patch_ram(ram_path.read_bytes(), GEX, OUTFITS), rig, base + 4)
    files = [geom, model, main_data, shield, *anims]
    pak = append_files(pak, files)
    pak = add_art(pak, rig, pictures, logo)
    pak_path.write_bytes(pak)
    grown = len(ram) - ram_path.stat().st_size
    ram_path.write_bytes(ram)
    # main, moves, menu moves (his geometry: the display code finds the outfits there), model, shield poses, specials 1 to 4
    tifa.add_fighter(rows, menu, (base + 2, MOVES, base, base + 1, base + 3, 0, 0x15E, 0x14D, 0), len(main_data[0]), GEX)
    write_voices()
    tifa.register_files(base, len(files), 'reloc_gex')
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    sizes = [len(a[0]) for a in anims]
    print(f'Gex installed: files {base} to {base + len(files) - 1}, {len(anims)} animations ({sum(sizes)} bytes, largest {max(sizes)}), '
          f'scripts {grown} bytes, {len(CLIPS)} clips, emblem {len(logo)} triangles')


if __name__ == '__main__':
    main()
