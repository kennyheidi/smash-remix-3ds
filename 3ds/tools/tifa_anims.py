"""Animations of other fighters on Captain Falcon's skeleton, for Tifa. Her own proportions come from the translate scales."""
import re
import struct
from pathlib import Path

from install_pichu import payload, reloc_slots
from install_robert_moves import scale_stream
from work_paths import WORKSPACE

ROSTER = WORKSPACE / 'BattleShip-remix/port/remix/remix_roster_data.h'
# Falcon's rest offsets: only the root moves, everything else just turns.
FIXED = {
    3: (99.0, 89.5, -24.9), 4: (0, 0, 0), 5: (122.2, 0, 0), 6: (106.1, 0, 0), 7: (0, 90, -27), 8: (0, 30, 0),
    9: (-99.0, 89.5, -24.9), 10: (0, 0, 0), 11: (122.2, 0, 0), 12: (106.1, 0, 0), 13: (21, 12, 10),
    15: (33.0, -75.8, -16.2), 16: (0, 0, 0), 17: (160.2, 0, 0), 18: (191.4, 0, 0), 19: (0, 0, 0),
    20: (-33.2, -75.8, -16.2), 21: (0, 0, 0), 22: (160.2, 0, 0), 23: (191.4, 0, 0), 24: (0, 0, 0),
}
SAME = {s: s for s in range(25)}
FOX = {**{s: s for s in range(14)}, **{s: s + 1 for s in range(14, 24)}}
# family: (their joint slot -> Falcon's, scale of the root's moves, lift in units)
FAMILIES = {
    'falcon': None,
    'sheik': (SAME, 351.6 / 243, -196),
    'fox': (FOX, 351.6 / 203.8, 15),
    'mario': (FOX, 351.6 / 105, -46),
}
SHEIK = 0x3E


def family(blob, fighter):
    parents = {int(a, 16): int(b, 16) for a, b in re.findall(r'\{(0x\w+), "[^"]+", (0x\w+)', ROSTER.read_text())}
    base = parents.get(fighter, 0xFF)
    base = fighter if base == 0xFF else base
    if fighter == SHEIK:
        return 'sheik'
    return {7: 'falcon', 1: 'fox', 0: 'mario', 4: 'mario'}[base]


def convert(pak, anim, flags, kind, lead_scale=None, stretch=True):
    """(animation data, its (slot, target word) pairs). The top two flag bits each put one more joint in front;
    `lead_scale` is for the moves of those. Without `stretch` no part of her grows, as Mario's fist does."""
    data, intern, _, _ = payload(pak, anim)
    rows = reloc_slots(data, intern)
    if FAMILIES[kind] is None:
        return data, rows
    slot_map, scale, lift = FAMILIES[kind]
    lead = (flags >> 31 & 1) + (flags >> 30 & 1)
    starts = sorted({t for _, t in rows})
    out, slots = bytearray((25 + lead) * 4), []
    for slot, target in sorted(rows):
        joint = slot - lead
        if joint >= 0 and joint not in slot_map:
            continue
        later = [s for s in starts if s > target]
        stream = data[target * 4:later[0] * 4 if later else len(data)]
        place = slot if joint < 0 else slot_map[joint] + lead
        if joint < 0:
            stream = scale_stream(stream, lead_scale or (scale if kind != 'sheik' else 1.1))
        elif place - lead in FIXED:
            stream = scale_stream(stream, 0, 0, FIXED[place - lead], stretch)
        else:
            stream = scale_stream(stream, scale, round(lift * 4) if joint == 0 else 0, None, stretch)
        slots.append((place, len(out) // 4))
        out += stream + bytes(-len(stream) % 4)
    return bytes(out), slots
