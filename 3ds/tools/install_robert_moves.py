"""Copy Robert's assigned attacks onto his Captain Falcon skeleton.

Runs after Robert is installed. Scripts are stored in the local RAM image and
retargeted animations are appended to reloc.pak. The public package must not
include those cooked files.
"""
import shutil
import struct
from pathlib import Path

from install_pichu import append_files, payload, reloc_slots, write_chain
from robert_bomb import attributes as bomb_attributes, coin_model
from work_paths import WORKSPACE

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
BACKUP = WORKSPACE / 'robert-moves-backup'
MARKER = ASSETS / 'robert-moves.installed'
RELOC_H = WORKSPACE / 'BattleShip-remix/port/resource/RelocFileTable.remix.h'
RELOC_CPP = WORKSPACE / 'BattleShip-remix/port/resource/RelocFileTable.remix.cpp'
BASE_COUNT = 5523
ROBERT = 0x62
RAM_BASE = 0x80400000
NO_SCRIPT = 0x80000000

# Source joint -> Falcon joint. Falcon has 26 joints.
MARIO_MAP = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25]
# Samus's animations (Robert's dash attack) have 23 joint slots and Falcon's 25. Same skeleton, but her gun arm has no hand and she has no scarf.
# 0: her item holder and the two still slots by the head, which Falcon has nothing for.
SAMUS_SLOTS = [0, 1, 2, 3, 4, 5, 6, 7, 0, 9, 0, 10, 11, 12, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25]
SAMUS_HEAD, SAMUS_HEAD_DROP = 9, -90 * 4   # hers hangs from the chest, Falcon's from a neck 90 up; moves are stored in quarters
# A fighter's joint numbers run three ahead of the slots (the scripts name joints).
SAMUS_MAP = [0, 1, 2, 3] + [(slot or 9) + 3 for slot in SAMUS_SLOTS[1:]]
# Falco has Fox's skeleton: the same joints up to the item hand, no scarf, and two tail joints Falcon has nothing for.
FALCO_SLOTS = {**{slot: slot for slot in range(14)}, **{slot: slot + 1 for slot in range(14, 24)}}
# His leg is 203.8 long and Falcon's 351.6; the hip and ankle do not grow with it, hence the lift (moves are in quarters).
FALCO_SCALE, FALCO_LIFT = 351.6 / 203.8, 15 * 4
FALCO_LEDGE_MOTIONS, FALCO_LEDGE_SCALE = range(70, 80), 714 / 450     # how far below the ledge they hang
# The arms, neck, head and item hand only turn, so these stay at Falcon's own lengths.
FALCON_JOINTS = {
    3: (99.0, 89.5, -24.9), 4: (0, 0, 0), 5: (122.2, 0, 0), 6: (106.1, 0, 0), 7: (0, 90, -27), 8: (0, 30, 0),
    9: (-99.0, 89.5, -24.9), 10: (0, 0, 0), 11: (122.2, 0, 0), 12: (106.1, 0, 0), 13: (21, 12, 10),
}
# The scripts number joints four ahead of the slots.
FALCO_MAP = [0, 1, 2, 3] + [FALCO_SLOTS.get(slot, 0) + 4 for slot in range(26)]
LINK_MAP = [
    0, 1, 2, 3, 4, 5, 6, 6, 9, 10, 11, 12, 12, 13, 13, 12, 7, 14, 7, 8, 8,
    15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 12,
]
# Ness has 27 joints. Back air animates joint 26 and puts its hitboxes there.
# Falcon has that same leg joint, and Captain's own aerials already use it.
# Joints 1 and 2 are the hidden translation and rotation nodes, which back air
# does not create, so mapping the kick onto them leaves a null hitbox joint.
NESS_MAP = [
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13,
    15, 16, 17, 18, 19, 14,
    20, 21, 22, 23, 24, 25, 26,
]

MODELS = {
    'luigi': (323, MARIO_MAP, 150.0),
    'link': (324, LINK_MAP, 249.0),
    'ness': (335, NESS_MAP, 150.0),
    'drm': (2229, MARIO_MAP, 150.0),
    'samus': (320, SAMUS_MAP, 444.7),
    'wario': (2297, MARIO_MAP, 150.0),
    'slippy': (4358, MARIO_MAP, 249.0),
    'peppy': (4355, MARIO_MAP, 249.0),
}
FALCON_HEIGHT = 444.7

# motion index, source fighter, source moveset file, model key, anim is retargeted
COPIES = [
    # Ganondorf jab and down special already use Falcon's skeleton.
    # Down special starts at motion 205. Motions 203 and 204 are neutral special.
    (165, 0x1E, 235, None),
    (205, 0x1E, 235, None),
    (206, 0x1E, 235, None),
    (207, 0x1E, 235, None),
    (208, 0x1E, 235, None),
    (168, 0x21, 202, 'wario'),
    (169, 0x21, 202, 'wario'),
    (170, 0x21, 202, 'wario'),
    (171, 0x21, 202, 'wario'),
    (172, 0x21, 202, 'wario'),
    (182, 0x04, 220, 'luigi'),
    (184, 0x20, 202, 'drm'),     # Dr. Mario's neutral air
    (186, 0x0B, 238, 'ness'),
    (188, 0x20, 202, 'drm'),
    (185, 0x1E, 235, None),  # Ganondorf's forward air
    (167, 0x03, 216, 'samus'),
]

# Wario has no angled side-tilt rows. Reuse his high and low tilts there.
TILT_FALLBACK = {169: 168, 171: 172}

NEW_MOTIONS = [
    (200, 0x43, 208, 'slippy'),
    (201, 0x43, 208, 'slippy'),
    (200, 0x21, 202, 'wario'),
    # Dragon King's aerial up special: grab, pull, landing throw. He shares Falcon's skeleton.
    (216, 0x47, 235, None),
    (217, 0x47, 235, None),
    (218, 0x47, 235, None),
    # Peppy's stun bomb: throw and set off, on the ground and in the air.
    (211, 0x42, 208, 'peppy'),
    (212, 0x42, 208, 'peppy'),
    (215, 0x42, 208, 'peppy'),
    (216, 0x42, 208, 'peppy'),
]


# Falco's idle and general movement. Left as Falcon's: every attack, throw and item swing, the shield poses (134, 135),
# and the rolls (84 to 87, 136, 137).
FALCO, FALCO_MOVESET = 0x1D, 208
FALCO_MOTIONS = [*range(0, 68), *range(70, 80), 132, 133, *range(138, 146), 150, 151, 152, 153, 154, 155, 156, 157, 159, 160, 161]
# Robert's own sounds in place of his, as (command, sound) pairs. 14 is an effect, 17 and 18 are voices; None is silence.
FALCO_SOUNDS = {
    (14, 118): (14, 117), (14, 107): (14, 106), (14, 96): (14, 95), (14, 85): (14, 84), (14, 74): (14, 73),
    (14, 632): (14, 631), (17, 713): (17, 357), (17, 714): (17, 351), (17, 716): None, (17, 719): (17, 353),
    (17, 722): (17, 350), (18, 723): (18, 356),
}
FLY_MOTIONS = range(44, 49)     # launched: these keep Robert's scripts, which point at damage data
WALK_LENGTHS = 4, 12    # offset and size in the fighter attributes: slow, middle and fast walk cycles


def falco_script(bank, addr):
    """His script with Robert's sounds, copied so that Falco's own stays as it is."""
    if addr in (0, NO_SCRIPT):
        return addr
    bank.copied.pop((FALCO_MOVESET, addr, tuple(FALCO_MAP)), None)
    off = len(bank.ram) + -len(bank.ram) % 4
    copy = bank.copy_script(FALCO_MOVESET, addr, FALCO_MAP)
    while off < len(bank.ram):
        word = struct.unpack_from('>I', bank.ram, off)[0]
        key = (word >> 26, word & 0x3FFFFFF)
        if key in FALCO_SOUNDS:
            swap = FALCO_SOUNDS[key]
            struct.pack_into('>I', bank.ram, off, swap[0] << 26 | swap[1] if swap else 1 << 26)     # 1 << 26: wait 0 frames
        elif key[0] in (17, 18):
            raise SystemExit(f'Falco voice {key} has no sound of Robert\'s')
        off += command_size(word)
    return copy


DOWN_SMASH = 183
LINK, LINK_FORWARD_SMASH = 0x05, 179


def down_smash_script(bank):
    """Link's overhead swing, with one big hitbox on each side under the picture that pops up there."""
    def hitbox(slot, side):
        damage, size, angle, growth, base = 17, 360, 45, 90, 35
        return [3 << 26 | slot << 23 | damage << 5 | 1 << 4, size << 16, 190 << 16 | (side * 290 & 0xFFFF),
                angle << 22 | growth << 12 | 3, 2 << 21 | 1 << 17 | base << 7]
    words = [
        0x50000000,             # smash shout
        0xBC000003,
        0x08000010, 0x4C000102, # frame 16: swing sound
        0x08000012, *hitbox(0, 1), *hitbox(1, -1),
        0x04000006, 0x18000000, # six frames later: hitboxes off
        0,
    ]
    bank.ram += bytes(-len(bank.ram) % 4)
    addr = RAM_BASE + len(bank.ram)
    bank.ram += struct.pack(f'>{len(words)}I', *words)
    return addr


JAB_2, DOWN_TILT, NEUTRAL_AIR, DOWN_AIR = 166, 176, 184, 188
# Edits to scripts he shares with someone: (command, old value, new value). 3 is a hitbox and its damage. 22 on an aerial is the
# speed of the landing in percent: 11 frames at full speed, so 92 lands in 12 and 29 in 38.
SCRIPT_EDITS = {JAB_2: (3, 3, 4), DOWN_TILT: (3, 11, 9), NEUTRAL_AIR: (22, 50, 92), DOWN_AIR: (22, 20, 29)}


def edited_script(bank, addr, edit):
    command, old, new = edit
    shift, mask = (5, 0xFF) if command == 3 else (0, 0x3FFFFFF)
    bank.copied.pop((235, addr, None), None)
    off = len(bank.ram) + -len(bank.ram) % 4
    copy = bank.copy_script(235, addr, None)
    changed = 0
    while off < len(bank.ram):
        word = struct.unpack_from('>I', bank.ram, off)[0]
        if word >> 24 < 0xD0 and word >> 26 == command and (word >> shift & mask) == old:
            struct.pack_into('>I', bank.ram, off, word & ~(mask << shift) | new << shift)
            changed += 1
        off += command_size(word)
    if not changed:
        raise SystemExit(f'nothing to change from {old} to {new}')
    return copy


UP_SMASH, UP_SMASH_RISE = 182, (100, -80)     # the hitbox over his head joint, before and after; FTROBERT_UP_SMASH_RISE


def lower_up_smash(bank, addr):
    old, new = (struct.pack('>II', 400 << 16, (rise & 0xFFFF) << 16) for rise in UP_SMASH_RISE)
    at = bank.ram.find(old, addr - RAM_BASE, addr - RAM_BASE + 0x40)
    if at < 0:
        raise SystemExit('up smash hitbox not found')
    bank.ram[at:at + 8] = new


UP_SPECIAL = 216      # on the ground
UP_SPECIAL_BURST = [(65, 60), (90, 75)]     # knockback growth and base of the three hitboxes that end it, before and after


def harder_up_special(bank, addr):
    old, new = (struct.pack('>II', 361 << 22 | growth << 12 | 3, 2 << 21 | base << 7) for growth, base in UP_SPECIAL_BURST)
    begin, end = addr - RAM_BASE, addr - RAM_BASE + 0x160
    script = bytes(bank.ram[begin:end])
    if script.count(old) != 3:
        raise SystemExit(f'up special burst: {script.count(old)} hitboxes, not 3')
    bank.ram[begin:end] = script.replace(old, new)


FORWARD_AIR = 185


def forward_air_script(bank):
    """Ganondorf's forward air, plus a small spike under his hand once the swing is in front of him.

    The spike has the lowest id, so it wins on anyone it touches at the same time as the arm."""
    def arm(slot, joint):
        return [3 << 26 | slot << 23 | joint << 13 | 18 << 5 | 1 << 4, 312 << 16 | 170, 0, 0x5A464003, 0x00420FF0]
    damage, size, forward, up, angle, growth, base = 14, 200, 300, 0, -80, 100, 20
    spike = [3 << 26 | damage << 5 | 1 << 4, size << 16, (up & 0xFFFF) << 16 | forward,
             (angle & 0x3FF) << 22 | growth << 12 | 3, 2 << 21 | 1 << 17 | base << 7]
    words = [
        0xD0003FC0, 0x0800000C, 0xD0003F80, 0x58000032,
        *arm(1, 15), *arm(2, 14), 0x4C000029,
        0x08000010, *spike,     # frame 16
        0x04000008, 0x18000000, # frame 24: hitboxes off
        0x04000005, 0x58000000, 0,
    ]
    bank.ram += bytes(-len(bank.ram) % 4)
    addr = RAM_BASE + len(bank.ram)
    bank.ram += struct.pack(f'>{len(words)}I', *words)
    return addr


def snapshot():
    BACKUP.mkdir(parents=True, exist_ok=True)
    for rel in ('reloc.pak', 'remix/fighters.bin', 'remix/ram_image.bin'):
        src = ASSETS / rel
        dst = BACKUP / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def restore():
    for rel in ('reloc.pak', 'remix/fighters.bin', 'remix/ram_image.bin'):
        src = BACKUP / rel
        if not src.exists():
            raise SystemExit(f'missing Robert moves backup {src}')
        shutil.copy2(src, ASSETS / rel)


def be32(data, off):
    return struct.unpack_from('>I', data, off)[0]


def ram_word(ram, addr):
    return be32(ram, addr - RAM_BASE)


def command_size(word):
    if (word >> 24) >= 0xD0:
        kind = word >> 24
        if kind in (0xD6, 0xD9, 0xDC):
            return 8
        return 4
    op = word >> 26
    if op in (3, 4):
        return 20
    if op in (7, 12, 13, 34, 36, 46):
        return 8
    if op in (31, 38, 39):
        return 16
    return 4


def joint_field(word):
    op = word >> 26
    if op in (3, 4):
        return (word >> 13) & 0x7F, 13
    if op in (28, 31, 38, 39, 40):
        return (word >> 19) & 0x7F, 19
    return None, None


def remap_joint(word, joint_map):
    joint, shift = joint_field(word)
    if joint is None or joint_map is None or joint >= len(joint_map) or joint >= 0x7F:
        return word
    return (word & ~(0x7F << shift)) | ((joint_map[joint] & 0x7F) << shift)


def read_script_word(source, off):
    if off + 4 > len(source):
        raise SystemExit(f'script read past end at {off:#x}')
    return be32(source, off)


def extern_targets(data, extern, deps):
    targets = {}
    current = extern
    index = 0
    seen = set()
    while current != 0xFFFF and current not in seen:
        if current * 4 + 4 > len(data) or index >= len(deps):
            raise SystemExit('extern reloc chain left the moveset')
        seen.add(current)
        descriptor = be32(data, current * 4)
        targets[current] = (deps[index], (descriptor & 0xFFFF) * 4)
        current = descriptor >> 16
        index += 1
    return targets


class ScriptBank:
    def __init__(self, ram, pak):
        self.ram = bytearray(ram)
        self.pak = pak
        self.copied = {}
        self.files = {}

    def file_info(self, fid):
        if fid not in self.files:
            data, intern, extern, deps = payload(self.pak, fid)
            intern_map = {slot: target * 4 for slot, target in reloc_slots(data, intern)}
            self.files[fid] = (data, intern_map, extern_targets(data, extern, deps))
        return self.files[fid]

    def start_loc(self, moveset, addr):
        if addr >= RAM_BASE:
            return ('ram', addr - RAM_BASE)
        return ('file', moveset, addr)

    def read_word(self, loc):
        kind = loc[0]
        if kind == 'ram':
            return ram_word(self.ram, RAM_BASE + loc[1])
        data = self.file_info(loc[1])[0]
        return read_script_word(data, loc[2])

    def pointer_loc(self, loc, ptr_off, word):
        if loc[0] == 'ram':
            if word < RAM_BASE:
                raise SystemExit(f'RAM script pointer {word:#x} is not a RAM address')
            return ('ram', word - RAM_BASE)
        data, intern_map, extern_map = self.file_info(loc[1])
        slot = ptr_off // 4
        if slot in intern_map:
            return ('file', loc[1], intern_map[slot])
        if slot in extern_map:
            target_file, target_off = extern_map[slot]
            return ('file', target_file, target_off)
        if word < len(data):
            return ('file', loc[1], word)
        raise SystemExit(f'unresolved script pointer {word:#x} in file {loc[1]} at {ptr_off:#x}')

    def _walk(self, loc, joint_map, pieces, seen):
        if loc in seen:
            return
        seen.add(loc)
        words = []
        pointers = []
        off = loc[1] if loc[0] == 'ram' else loc[2]
        guard = 0
        while guard < 4000:
            guard += 1
            here = ('ram', off) if loc[0] == 'ram' else ('file', loc[1], off)
            word = self.read_word(here)
            size = command_size(word)
            chunk = []
            for i in range(0, size, 4):
                step = ('ram', off + i) if loc[0] == 'ram' else ('file', loc[1], off + i)
                chunk.append(self.read_word(step))
            remix = (word >> 24) >= 0xD0
            if not remix:
                chunk[0] = remap_joint(chunk[0], joint_map)
            words.extend(chunk)
            if remix and (word >> 24) == 0xDB:
                raise SystemExit(f'script at {loc} jumps into a moveset file')
            op = None if remix else word >> 26
            if op in (12, 13, 34, 36, 46):
                ptr_off = off + 4
                target = self.pointer_loc(here, ptr_off, chunk[1])
                pointers.append((len(words) - 1, target))
                if op == 12:
                    # A throw's data, not a script: two FTThrowHitDesc of seven words, zeros included.
                    if target not in seen:
                        seen.add(target)
                        at = target[-1]
                        pieces.append((target, [self.read_word((*target[:-1], at + i * 4)) for i in range(14)], []))
                        self.throws.append(target)
                else:
                    self._walk(target, joint_map, pieces, seen)
            off += size
            if word == 0 or op in (35, 36):
                break
        else:
            raise SystemExit(f'script walk did not end at {loc}')
        pieces.append((loc, words, pointers))

    def copy_script(self, moveset, addr, joint_map):
        if addr in (0, NO_SCRIPT):
            return NO_SCRIPT
        key = (moveset, addr, tuple(joint_map) if joint_map else None)
        if key in self.copied:
            return self.copied[key]
        start = self.start_loc(moveset, addr)
        pieces = []
        self.throws = []
        self._walk(start, joint_map, pieces, set())
        if len(self.ram) % 4:
            self.ram += bytes(4 - len(self.ram) % 4)
        base = len(self.ram)
        local = {}
        blob = bytearray()
        for piece_loc, words, _pointers in pieces:
            local[piece_loc] = len(blob)
            for word in words:
                blob += struct.pack('>I', word)
        for piece_loc, words, pointers in pieces:
            for index, target in pointers:
                if target not in local:
                    raise SystemExit(f'missing copied target {target}')
                word_off = local[piece_loc] + index * 4
                struct.pack_into('>I', blob, word_off, RAM_BASE + base + local[target])
        # Where the throw data went: anything that reads the copy from end to end has to step over it.
        self.throws = [base + local[t] for t in self.throws]
        self.ram += blob
        new_addr = RAM_BASE + base + local[start]     # what it calls comes before it
        self.copied[key] = new_addr
        return new_addr


def fig_half(data, off):
    return struct.unpack_from('>H', data, off)[0]


def scale_half(data, off, scale):
    value = struct.unpack_from('>h', data, off)[0]
    scaled = int(round(value * scale))
    scaled = max(-32767, min(32767, scaled))
    struct.pack_into('>h', data, off, scaled)


def scale_stream(stream, scale, rise=0, fixed=None, stretch=True):
    """Scale an animation stream's moves. `fixed` holds the joint at that offset instead. Without `stretch` it keeps its size."""
    if fixed:
        scale = 0
    data = bytearray(stream)
    off = 0
    guard = 0
    while off + 2 <= len(data) and guard < 8000:
        guard += 1
        cmd = fig_half(data, off)
        opcode = cmd >> 11
        flags = (cmd >> 1) & 0x3FF
        toggle = cmd & 1
        off += 2
        if opcode == 0:
            break
        tracks = []
        bit = flags
        index = 0
        while bit and index < 10:
            if bit & 1:
                tracks.append(index)
            bit >>= 1
            index += 1
        value_ops = (2, 3, 7, 8, 9, 10)
        rate_ops = (4, 5)
        if opcode in value_ops or opcode in rate_ops or opcode in (6, 11):
            if toggle:
                off += 2
            if opcode != 11:
                for track in tracks:
                    if opcode in value_ops or opcode in rate_ops:
                        if track in (4, 5, 6) and off + 2 <= len(data):
                            scale_half(data, off, scale)
                            if fixed:
                                struct.pack_into('>h', data, off, round(fixed[track - 4] * 4))
                            if track == 5 and rise:
                                struct.pack_into('>h', data, off, struct.unpack_from('>h', data, off)[0] + rise)
                        if track in (7, 8, 9) and not stretch and off + 2 <= len(data):
                            struct.pack_into('>h', data, off, 4096)
                        off += 2
                    if opcode in rate_ops or opcode == 6:
                        if track in (4, 5, 6) and off + 2 <= len(data):
                            scale_half(data, off, scale)
                        if track in (7, 8, 9) and not stretch and off + 2 <= len(data):
                            struct.pack_into('>h', data, off, 0)
                        off += 2
        elif opcode in (1, 12, 13):
            if opcode == 1 and not toggle:
                continue
            off += 2
        elif opcode == 14:
            if toggle:
                off += 2
        else:
            break
    return bytes(data)


def retarget_samus(pak, anim_id, flags):
    """One of Samus's animations on Falcon's skeleton. The top two flag bits each put one more joint in front."""
    data, intern, extern, deps = payload(pak, anim_id)
    lead = (flags >> 31 & 1) + (flags >> 30 & 1)
    targets = {slot: target for slot, target in reloc_slots(data, intern)}
    starts = sorted(set(targets.values()))
    out = bytearray((25 + lead) * 4)
    slots = []
    for slot, target in sorted(targets.items()):
        if slot < lead:
            place = slot
        elif slot - lead + 1 < len(SAMUS_SLOTS) and SAMUS_SLOTS[slot - lead + 1]:
            place = SAMUS_SLOTS[slot - lead + 1] - 1 + lead
        else:
            continue
        later = [s for s in starts if s > target]
        stream = data[target * 4:later[0] * 4 if later else len(data)]
        rise = SAMUS_HEAD_DROP if slot - lead + 1 == SAMUS_HEAD else 0
        struct.pack_into('>I', out, place * 4, len(out) // 4)
        slots.append((place, len(out) // 4))
        out += scale_stream(stream, 1.0, rise)
        out += bytes(-len(out) % 4)
    slots.sort()
    write_chain(out, slots)
    return bytes(out), slots[0][0], 0xFFFF, []


def retarget_falco(pak, anim_id, flags, ledge):
    """One of Falco's animations on Falcon's skeleton. The top two flag bits each put one more joint in front."""
    data, intern, extern, deps = payload(pak, anim_id)
    lead = (flags >> 31 & 1) + (flags >> 30 & 1)
    targets = dict(reloc_slots(data, intern))
    starts = sorted(set(targets.values()))
    out = bytearray((25 + lead) * 4)
    slots = []
    for slot, target in sorted(targets.items()):
        later = [s for s in starts if s > target]
        stream = data[target * 4:later[0] * 4 if later else len(data)]
        joint = slot - lead
        if joint < 0:       # moves the whole fighter: getting up covers the same ground for both
            place, stream = slot, scale_stream(stream, FALCO_LEDGE_SCALE if ledge else 1.0)
        elif joint in FALCO_SLOTS:
            place = FALCO_SLOTS[joint] + lead
            stream = scale_stream(stream, FALCO_SCALE, FALCO_LIFT if joint == 0 else 0, FALCON_JOINTS.get(joint))
        else:
            continue
        struct.pack_into('>I', out, place * 4, len(out) // 4)
        slots.append((place, len(out) // 4))
        out += stream
        out += bytes(-len(out) % 4)
    slots.sort()
    write_chain(out, slots)
    return bytes(out), slots[0][0], 0xFFFF, []


def retarget_anim(pak, anim_id, joint_map, source_height, flags=0):
    """The top two flag bits each put one more joint in front, which moves the whole fighter."""
    lead = (flags >> 31 & 1) + (flags >> 30 & 1)
    data, intern, extern, deps = payload(pak, anim_id)
    src_joints = len(joint_map)
    table_words = src_joints - 1 + lead
    targets = {slot: target for slot, target in reloc_slots(data, intern)}
    starts = sorted(set(targets.values()))
    streams = [None] * table_words
    for i in range(table_words):
        target = targets.get(i)
        if not target:
            continue
        later = [s for s in starts if s > target]
        end = (later[0] * 4) if later else len(data)
        streams[i] = data[target * 4:end]
    falcon_streams = [None] * (25 + lead)
    scale = FALCON_HEIGHT / source_height
    for slot in range(lead):
        if streams[slot]:
            falcon_streams[slot] = scale_stream(streams[slot], scale)
    for src_joint in range(1, src_joints):
        stream = streams[src_joint - 1 + lead]
        if stream is None:
            continue
        dst = joint_map[src_joint]
        if dst <= 0 or dst > 25:
            continue
        falcon_streams[dst - 1 + lead] = scale_stream(stream, scale)
    out = bytearray(len(falcon_streams) * 4)
    slots = []
    for i, stream in enumerate(falcon_streams):
        if not stream:
            continue
        if len(out) % 4:
            out += bytes(4 - len(out) % 4)
        target = len(out) // 4
        struct.pack_into('>I', out, i * 4, target)
        slots.append((i, target))
        out += stream
    if len(out) % 4:
        out += bytes(4 - len(out) % 4)
    if len(out) > 262144:
        raise SystemExit(f'retargeted anim {anim_id} is {len(out)} bytes')
    write_chain(out, slots)
    intern_out = slots[0][0] if slots else 0xFFFF
    return bytes(out), intern_out, 0xFFFF, []


def motion_rows(blob, fid):
    count = struct.unpack_from('<I', blob, 8)[0]
    region = 16 + count * 0x80
    rec = 16 + fid * 0x80
    main_count, main_off = struct.unpack_from('<II', blob, rec + 0x34)
    rows = []
    for i in range(main_count):
        rows.append(list(struct.unpack_from('<III', blob, region + main_off + i * 12)))
    return rows, rec, region, main_off


def update_reloc_table(count):
    lines = []
    for line in RELOC_H.read_text(encoding='utf-8').splitlines():
        if line.startswith('#define RELOC_FILE_COUNT'):
            lines.append(f'#define RELOC_FILE_COUNT {count}')
        else:
            lines.append(line)
    RELOC_H.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    cpp = RELOC_CPP.read_text(encoding='utf-8').splitlines()
    out = []
    for line in cpp:
        if 'reloc_robert_moves/' in line:
            continue
        out.append(line)
    # Drop the closing lines, then append new files and close again.
    # Table commas sit before the file-id comment.
    while out and out[-1].strip() in ('};', ''):
        out.pop()
    if out:
        tail = out[-1].rstrip()
        if tail.endswith('*/,'):
            tail = tail[:-1]
        if not tail.split('/*')[0].rstrip().endswith(','):
            if '/*' in tail:
                head, comment = tail.split('/*', 1)
                tail = head.rstrip() + ', /*' + comment
            else:
                tail = tail + ','
        out[-1] = tail
    for fid in range(BASE_COUNT, count):
        comma = ',' if fid + 1 < count else ''
        out.append(f'\t"reloc_robert_moves/file_{fid}"{comma} /* {fid} */')
    out.append('};')
    RELOC_CPP.write_text('\n'.join(out) + '\n', encoding='utf-8')


def main():
    pak_path = ASSETS / 'reloc.pak'
    count = struct.unpack_from('<I', pak_path.read_bytes(), 12)[0]
    if MARKER.exists() or count != BASE_COUNT:
        if not MARKER.exists():
            raise SystemExit(f'reloc pack has {count} files and no Robert moves marker')
        restore()
    else:
        snapshot()

    from install_pichu import repair_shared_motions
    repair_shared_motions()

    pak = pak_path.read_bytes()
    blob = bytearray((ASSETS / 'remix' / 'fighters.bin').read_bytes())
    ram = (ASSETS / 'remix' / 'ram_image.bin').read_bytes()
    bank = ScriptBank(ram, pak)
    robert_rows, rec, region, main_off = motion_rows(blob, ROBERT)
    anim_ids = {}
    new_files = []

    def converted(anim, model, flags=0, ledge=False):
        key = (anim, model, ledge)
        if key not in anim_ids:
            anim_ids[key] = BASE_COUNT + len(new_files)
            new_files.append(retarget_falco(pak, anim, flags, ledge) if model == 'falco' else retarget_samus(pak, anim, flags) if model == 'samus' else retarget_anim(pak, anim, *MODELS[model][1:], flags))
        return anim_ids[key]

    def copied_row(src_id, motion, moveset, model):
        rows, _, _, _ = motion_rows(blob, src_id)
        if motion >= len(rows) or rows[motion][0] == 0:
            if motion in TILT_FALLBACK:
                return copied_row(src_id, TILT_FALLBACK[motion], moveset, model)
            raise SystemExit(f'fighter {src_id:#x} has no motion {motion}')
        anim, cmd, flags = rows[motion]
        joint_map = None
        if model is not None:
            joint_map = MODELS[model][1]
            anim = converted(anim, model, flags)
            cmd = bank.copy_script(moveset, cmd, joint_map)
        elif cmd < RAM_BASE and cmd != NO_SCRIPT:
            cmd = bank.copy_script(moveset, cmd, None)
        return [anim, cmd, flags]

    falco_rows = motion_rows(blob, FALCO)[0]
    for motion in FALCO_MOTIONS:
        anim, script, flags = falco_rows[motion]
        script = robert_rows[motion][1] if motion in FLY_MOTIONS else falco_script(bank, script)
        robert_rows[motion] = [converted(anim, 'falco', flags, motion in FALCO_LEDGE_MOTIONS), script, flags]
    for motion, src, moveset, model in COPIES:
        robert_rows[motion] = copied_row(src, motion, moveset, model)
    robert_rows[DOWN_SMASH] = copied_row(LINK, LINK_FORWARD_SMASH, 224, 'link')
    robert_rows[DOWN_SMASH][1] = down_smash_script(bank)
    lower_up_smash(bank, robert_rows[UP_SMASH][1])
    robert_rows[FORWARD_AIR][1] = forward_air_script(bank)
    for motion, edit in SCRIPT_EDITS.items():
        robert_rows[motion][1] = edited_script(bank, robert_rows[motion][1], edit)
    for motion, src, moveset, model in NEW_MOTIONS:
        robert_rows.append(copied_row(src, motion, moveset, model))
    harder_up_special(bank, robert_rows[UP_SPECIAL][1])

    # The bomb rides in Robert's file 9, which Falcon leaves empty.
    coin_id = BASE_COUNT + len(new_files)
    new_files.append(coin_model(pak))
    new_files.append(bomb_attributes(pak, coin_id))
    bomb_id = coin_id + 1
    if struct.unpack_from('<I', blob, rec + 0x24)[0] != 0:
        raise SystemExit('Robert already has a file 9')

    # Falco's walk cycles have their own lengths, which set how fast the walk plays at a given speed.
    pak = bytearray(pak)
    lengths = []
    for fighter in (FALCO, ROBERT):
        main_file, attributes = (struct.unpack_from('<I', blob, 16 + fighter * 0x80 + field)[0] for field in (4, 0x2C))
        lengths.append(struct.unpack_from('<I', pak, 16 + main_file * 20)[0] + attributes + WALK_LENGTHS[0])
    pak[lengths[1]:lengths[1] + WALK_LENGTHS[1]] = pak[lengths[0]:lengths[0] + WALK_LENGTHS[1]]
    pak = bytes(pak)
    if new_files:
        pak = append_files(pak, new_files)
    pak_path.write_bytes(pak)
    (ASSETS / 'remix' / 'ram_image.bin').write_bytes(bytes(bank.ram))

    count = struct.unpack_from('<I', blob, 8)[0]
    region = 16 + count * 0x80
    menu_count, menu_off = struct.unpack_from('<II', blob, rec + 0x3C)
    menu = bytearray(blob[region + menu_off:region + menu_off + menu_count * 12])
    for row in range(1, 5):     # chosen on a select screen, and winning: only Falcon's voice clips in these scripts
        struct.pack_into('<I', menu, row * 12 + 4, 0x80000000)
    # Keep every existing motion array. Robert's rows grow, and later fighters
    # such as Pichu store their arrays after his.
    motions = bytearray(blob[region:])
    new_main_off = len(motions)
    for row in robert_rows:
        motions += struct.pack('<III', *row)
    new_menu_off = len(motions)
    motions += menu
    struct.pack_into('<I', blob, rec + 0x18, 4359)
    struct.pack_into('<I', blob, rec + 0x24, bomb_id)
    struct.pack_into('<IIII', blob, rec + 0x34, len(robert_rows), new_main_off, menu_count, new_menu_off)
    out = bytearray(blob[:region])
    out += motions
    (ASSETS / 'remix' / 'fighters.bin').write_bytes(out)

    pak_count = struct.unpack_from('<I', pak, 12)[0]
    update_reloc_table(pak_count)
    MARKER.write_text(f'anims {len(new_files)}\nmotions {len(robert_rows)}\npak {pak_count}\n', encoding='utf-8')
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    print(f'Robert moves installed: {len(new_files)} animations, {len(robert_rows)} motions, pak {pak_count}')


if __name__ == '__main__':
    main()
