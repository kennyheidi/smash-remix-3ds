"""Install the Pichu lazy-patch character over polygon Crash (id 0x60).

Idempotent. Original reloc.pak, fighters blob, RAM image, and CSS images are
backed up once under assets/pichu-backup/.
"""
import shutil
import struct
from pathlib import Path
from work_paths import WORKSPACE

ROOT = Path(__file__).resolve().parents[1]
PATCH = WORKSPACE / 'pichu-patch/extra_characters/Pichu'
ASSETS = ROOT / 'assets'
BACKUP = WORKSPACE / 'pichu-backup'
MARKER = ASSETS / 'pichu.installed'
BASE_COUNT = 5455
PICHU = 0x60
PIKA = 9

ANIMS = [
    'idle.bin', 'taunt.bin', 'fair.bin', 'bair.bin', 'nair.bin',
    'downbstart.bin', 'downbmain.bin', 'downbend.bin', 'downbairmain.bin',
    'DBairEND.bin', 'thunderedair.bin', 'select.bin', 'clap.bin',
]


def backup(path: Path):
    BACKUP.mkdir(parents=True, exist_ok=True)
    dest = BACKUP / path.relative_to(ASSETS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        shutil.copy2(path, dest)


def payload(pak, fid):
    off, size, deps, intern, extern, _ = struct.unpack_from('<IIIHHI', pak, 16 + fid * 20)
    data = pak[off:off + size]
    depids = list(struct.unpack_from('<%dH' % deps, pak, off + size)) if deps else []
    return data, intern, extern, depids


def rgba5551(img):
    img = img.convert('RGBA').resize((32, 32))
    out = bytearray()
    for r, g, b, a in img.getdata():
        pix = ((r >> 3) << 11) | ((g >> 3) << 6) | ((b >> 3) << 1) | (1 if a >= 128 else 0)
        out += struct.pack('>H', pix)
    return bytes(out)


def ia8_name(text, w, h):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new('L', (w, h), 0)
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((w - tw) / 2, (h - th) / 2 - 1), text, fill=255, font=font)
    out = bytearray()
    for v in img.getdata():
        out.append((0xF0 if v > 40 else 0) | (0x0F if v > 40 else 0))
    return bytes(out)


def sprite_tool():
    import importlib.util
    path = WORKSPACE / 'BattleShip-remix/debug_tools/sprite_deswizzle/sprite_deswizzle.py'
    spec = importlib.util.spec_from_file_location('sprite_deswizzle', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sprite_buffer(data, intern, sprite_off):
    """Return the sprite reader, sprite, and the bitmap that owns its pixels.

    Sprite and bitmap pointers are reloc-chain words, so the pixel address
    comes from the chain rather than from the bytes beside the display list.
    """
    sp = sprite_tool()
    slots = sp.walk_reloc_chain(data, intern)
    sprite = sp.Sprite(data, sprite_off, slots)
    bitmap = sp.Bitmap(data, sprite.bitmap_off, slots)
    nbytes = (bitmap.width_img * bitmap.actualHeight * sprite.bpp() + 7) // 8
    if bitmap.buf_off + nbytes > len(data):
        raise SystemExit(f'sprite {sprite_off:#x} pixels run past the file')
    return sp, sprite, bitmap, nbytes


def write_sprite(data, intern, sprite_off, linear):
    sp, sprite, bitmap, nbytes = sprite_buffer(data, intern, sprite_off)
    if len(linear) != nbytes:
        raise SystemExit(f'sprite {sprite_off:#x} wants {nbytes} bytes, got {len(linear)}')
    stored = linear
    if sprite.attr & 0x200:
        stored = sp.apply_swizzle(linear, bitmap.width_img, bitmap.actualHeight, sprite.bpp(), 'port_current')
    data[bitmap.buf_off:bitmap.buf_off + nbytes] = stored


def ia8_image(img, width, height):
    from PIL import Image
    img = img.convert('RGBA')
    if img.size != (width, height):
        canvas = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        canvas.paste(img, ((width - img.size[0]) // 2, (height - img.size[1]) // 2), img)
        img = canvas
    out = bytearray()
    for r, g, b, a in img.getdata():
        lum = (r + g + b) // 3
        out.append(((lum >> 4) << 4) | (a >> 4))
    return bytes(out)


def restore_css_files(pak):
    """Put the Crash name and portrait files back before rewriting them.

    An earlier install wrote Pichu pixels to the wrong sprite buffers and
    overwrote Peach's name and Crash's flash portrait.
    """
    backup_pak = BACKUP / 'reloc.pak'
    if not backup_pak.exists():
        return pak
    source = backup_pak.read_bytes()
    for fid in (0x11, 0xA05):
        data, intern, extern, deps = payload(source, fid)
        pak = replace_file(pak, fid, data, intern, extern, deps)
    return pak


PICHU_PORTRAIT = 0x30AA8
CRASH_PORTRAIT = 0x2AE68
PORTRAIT_FLASH = 0x860


def reloc_slots(data, intern):
    slots = []
    cur = intern
    seen = set()
    while cur != 0xFFFF and cur not in seen:
        if cur * 4 + 4 > len(data):
            raise SystemExit('portrait reloc chain runs past the file')
        seen.add(cur)
        word = struct.unpack_from('>I', data, cur * 4)[0]
        slots.append((cur, word & 0xFFFF))
        cur = (word >> 16) & 0xFFFF
    return slots


def write_chain(data, slots):
    for i, (slot, target) in enumerate(slots):
        nxt = slots[i + 1][0] if i + 1 < len(slots) else 0xFFFF
        struct.pack_into('>I', data, slot * 4, (nxt << 16) | (target & 0xFFFF))


def append_pichu_portraits(data, intern):
    """Clone Crash's portrait layout into a new sprite pair and leave Crash alone.

    Crash and polygon Crash shared sprite 0x2AE68. Pichu needs his own
    normal and flash sprites, with the flash sprite 0x860 bytes later.
    """
    if len(data) != PICHU_PORTRAIT:
        raise SystemExit(f'portrait file length {len(data):#x} is not {PICHU_PORTRAIT:#x}')
    data = bytearray(data)
    sprite_bytes = 68
    bitmap_bytes = 16
    pixel_bytes = 32 * 32 * 2
    block = PORTRAIT_FLASH + sprite_bytes + bitmap_bytes + pixel_bytes
    if block % 4:
        block += 4 - block % 4
    data.extend(bytes(block))
    slots = reloc_slots(data, intern)
    for flash in (0, PORTRAIT_FLASH):
        src = CRASH_PORTRAIT + flash
        dst = PICHU_PORTRAIT + flash
        src_bitmap = src - bitmap_bytes
        dst_bitmap = dst + sprite_bytes
        dst_pixels = dst_bitmap + bitmap_bytes
        data[dst:dst + sprite_bytes] = data[src:src + sprite_bytes]
        data[dst_bitmap:dst_bitmap + bitmap_bytes] = data[src_bitmap:src_bitmap + bitmap_bytes]
        slots.append(((dst + 52) // 4, dst_bitmap // 4))
        slots.append(((dst_bitmap + 8) // 4, dst_pixels // 4))
    write_chain(data, slots)
    return data, intern


def install_css(pak):
    from PIL import Image
    pak = restore_css_files(pak)
    portraits, intern, extern, deps = payload(pak, 0xA05)
    portraits, intern = append_pichu_portraits(portraits, intern)
    _, sprite, bitmap, _ = sprite_buffer(portraits, intern, PICHU_PORTRAIT)
    normal = rgba5551(Image.open(PATCH / 'portrait.png'))
    flash = rgba5551(Image.open(PATCH / 'portrait_flash.png'))
    if bitmap.width_img != 32 or bitmap.actualHeight != 32 or sprite.bpp() != 16:
        raise SystemExit('Pichu portrait slot is not a 32x32 RGBA16 sprite')
    write_sprite(portraits, intern, PICHU_PORTRAIT, normal)
    write_sprite(portraits, intern, PICHU_PORTRAIT + PORTRAIT_FLASH, flash)
    pak = replace_file(pak, 0xA05, bytes(portraits), intern, extern, deps)

    names, intern, extern, deps = payload(pak, 0x11)
    names = bytearray(names)
    _, sprite, bitmap, nbytes = sprite_buffer(names, intern, 0x256A0)
    if sprite.bpp() != 8:
        raise SystemExit('Crash name is not an IA8 sprite')
    plate = ia8_image(Image.open(PATCH / 'nameplate.png'), bitmap.width_img, bitmap.actualHeight)
    if len(plate) != nbytes:
        raise SystemExit('Pichu nameplate does not fit the Crash name sprite')
    write_sprite(names, intern, 0x256A0, plate)
    return replace_file(pak, 0x11, bytes(names), intern, extern, deps)


def append_files(pak: bytes, files):
    """files: list of (data, intern, extern, deps). Returns new pak."""
    version, count = struct.unpack_from('<II', pak, 8)
    if version != 1:
        raise SystemExit('bad pak')
    entries = []
    blobs = []
    for i in range(count):
        off, size, deps, intern, extern, res = struct.unpack_from('<IIIHHI', pak, 16 + i * 20)
        entries.append([size, deps, intern, extern])
        blobs.append(pak[off:off + size + deps * 2])
    for data, intern, extern, deps in files:
        if len(data) % 4:
            data = data + bytes(4 - len(data) % 4)
        entries.append([len(data), len(deps), intern, extern])
        blobs.append(data + struct.pack('<%dH' % len(deps), *deps))
    new_count = len(entries)
    offset = 16 + new_count * 20
    out_entries = bytearray()
    out_blobs = bytearray()
    for (size, deps, intern, extern), blob in zip(entries, blobs):
        out_entries += struct.pack('<IIIHHI', offset, size, deps, intern, extern, 0)
        out_blobs += blob
        offset += len(blob)
    return b'SSB3DPAK' + struct.pack('<II', 1, new_count) + bytes(out_entries) + bytes(out_blobs)


def replace_file(pak: bytes, fid, data, intern, extern, deps):
    version, count = struct.unpack_from('<II', pak, 8)
    entries = []
    blobs = []
    for i in range(count):
        off, size, ndeps, nintern, nextern, _ = struct.unpack_from('<IIIHHI', pak, 16 + i * 20)
        if i == fid:
            if len(data) % 4:
                data += bytes(4 - len(data) % 4)
            entries.append((len(data), len(deps), intern, extern))
            blobs.append(data + struct.pack('<%dH' % len(deps), *deps))
        else:
            entries.append((size, ndeps, nintern, nextern))
            blobs.append(pak[off:off + size + ndeps * 2])
    offset = 16 + count * 20
    out_entries = bytearray()
    out_blobs = bytearray()
    for (size, deps, intern, extern), blob in zip(entries, blobs):
        out_entries += struct.pack('<IIIHHI', offset, size, deps, intern, extern, 0)
        out_blobs += blob
        offset += len(blob)
    return b'SSB3DPAK' + struct.pack('<II', 1, count) + bytes(out_entries) + bytes(out_blobs)


def motion_ids():
    # Action id -> motion index, from the status tables' script ids.
    # Values below are the decomp motion enums for the actions Pichu edits.
    return {
        0x0A: 4,    # Idle -> Wait
        0xBD: 164,  # Taunt
        0xC0: 167,  # Dash attack
        0x9C: 136,  # Roll F
        0x9D: 137,  # Roll B
        0xD2: 185,  # Fair
        0xD5: 188,  # Dair
        0xD1: 184,  # Nair
        0xD3: 186,  # Bair
        0x9E: 138,  # Shield break fly
        0xA4: 144,  # Stun
        0xA5: 145,  # Sleep
        0x51: 70,   # Tech
        0x49: 62,   # Tech F
        0x4A: 63,   # Tech B
        0x23: 30,   # Teeter
        0xAA: 149,  # Throw B
        0xA9: 148,  # Throw F
        0xE0: 199,  # Thunder start
        0xE4: 203,  # Thunder start air
        0xE1: 200,  # Thunder
        0xE5: 204,  # Thunder air
        0xE2: 201,  # Thunder hit
        0xE6: 205,  # Thunder hit air
        0xE3: 202,  # Thunder end
        0xE7: 206,  # Thunder end air
        0xE9: 207,  # Quick attack
        0xEC: 209,  # Quick attack air
        0xCC: 179,  # F smash
    }


def pointer_opcode(word):
    op = word >> 26
    # SetThrow, SetDamageThrown, Subroutine, Goto
    return op in (12, 13, 34, 36)


def script_ok(data):
    if len(data) % 4:
        return False
    words = list(struct.unpack('>%dI' % (len(data) // 4), data))
    i = 0
    while i < len(words):
        if pointer_opcode(words[i]):
            return False
        i += 1
    return True


def build_moveset(base: bytes):
    moves = PATCH / 'moveset'
    placed = {}

    def add(name, blob):
        nonlocal base
        while len(base) % 4:
            base += b'\0'
        placed[name] = len(base)
        base += blob
        return placed[name]

    # Self-contained scripts only. Throws and f-smash keep Pikachu's relocated scripts.
    mapping = {
        0xC0: 'DashAtck.bin',
        0x9C: 'RollF.bin',
        0x9D: 'RollB.bin',
        0xD2: 'Fair.bin',
        0xD5: 'Dair.bin',
        0xD1: 'Nair.bin',
        0xD3: 'Bair.bin',
        0x9E: 'SHIELDBREAK.bin',
        0xA4: 'STUN.bin',
        0xA5: 'SLEEP.bin',
        0x51: 'TECH.bin',
        0x49: 'TECHF.bin',
        0x4A: 'TECHF.bin',
        0x23: 'TEETER.bin',
        0xE0: 'DOWNBSTART.bin',
        0xE4: 'DOWNBSTART.bin',
        0xE9: 'UPBSTARTG.bin',
        0xEC: 'UPBSTARTG.bin',
        0xBD: 'taunt.bin',
    }
    offsets = {}
    for action, name in mapping.items():
        blob = (moves / name).read_bytes()
        if not script_ok(blob):
            print('keeping Pikachu script for', hex(action), name, 'because it needs a relocated pointer')
            continue
        offsets[action] = add(name, blob)
    return base, offsets


def patch_record(blob: bytearray, index, **fields):
    base = 16 + index * 0x80
    if 'files' in fields:
        struct.pack_into('<9I', blob, base + 4, *fields['files'])
    if 'attr' in fields:
        struct.pack_into('<I', blob, base + 0x2C, fields['attr'])
    if 'motions' in fields:
        mm_off = struct.unpack_from('<I', blob, base + 0x38)[0]
        region = 16 + 97 * 0x80
        for motion, anim, cmd in fields['motions']:
            struct.pack_into('<II', blob, region + mm_off + motion * 12, anim, cmd)
    if 'menu' in fields:
        menu_off = struct.unpack_from('<I', blob, base + 0x40)[0]
        region = 16 + 97 * 0x80
        for slot, anim in fields['menu']:
            struct.pack_into('<I', blob, region + menu_off + slot * 12, anim)


def opaque_black_palettes(data: bytes, intern_head: int) -> bytes:
    """Pichu stores black line art as palette index 0 with alpha clear.

    The 3DS renderer discards those texels, so ear tips and outlines vanish.
    Pikachu keeps the same index opaque (0x0001). Make every referenced
    Pichu palette do the same.
    """
    blob = bytearray(data)
    words = len(blob) // 4
    cur = intern_head
    seen = set()
    targets = set()
    while cur != 0xFFFF and cur < words and cur not in seen:
        seen.add(cur)
        word = struct.unpack_from('>I', blob, cur * 4)[0]
        targets.add((word & 0xFFFF) * 4)
        cur = (word >> 16) & 0xFFFF
    fixed = 0
    for off in sorted(targets):
        if off + 32 > len(blob):
            continue
        colors = [struct.unpack_from('>H', blob, off + k * 2)[0] for k in range(16)]
        opaque = sum(1 for c in colors[1:] if c & 1)
        # CI index runs are bytes 0..15, not RGBA5551. A real palette has
        # the alpha bit set on its opaque colours.
        palette_like = all((c & 1) or c == 0 for c in colors[:8])
        # 0xb890 is a cutout sprite palette. Its index 0 is the transparent
        # background, and the match loads it as a wide TLUT.
        if off == 0xB890:
            continue
        if colors[0] == 0 and opaque >= 4 and palette_like:
            struct.pack_into('>H', blob, off, 0x0001)
            fixed += 1
    if fixed:
        print('Pichu palettes set opaque black:', fixed)
    return bytes(blob)


def extern_chain(data, extern):
    """Return (slot byte offset, target byte offset) for each extern reloc."""
    words = len(data) // 4
    current = extern
    chain = []
    while current != 0xFFFF and len(chain) <= words:
        if current >= words:
            raise SystemExit('Pichu main extern chain left the file')
        descriptor = struct.unpack_from('>I', data, current * 4)[0]
        chain.append((current * 4, (descriptor & 0xFFFF) * 4))
        current = descriptor >> 16
    return chain


def pichu_main_deps(main, extern, pika_deps, fid_char, fid_moves):
    """Place Pichu's dependency ids on Pichu main's own extern chain.

    Pichu has one more skeleton display list than Pikachu. That reloc sits
    between the model pointers and the shield-pose pointers, so the new model
    id has to be inserted there. Appending it leaves the extra pointer on
    Pikachu's shorter shield-pose file.
    """
    deps = []
    for dep in pika_deps:
        if dep == 341:
            deps.append(fid_char)
        elif dep == 242:
            deps.append(fid_moves)
        else:
            deps.append(dep)
    chain = extern_chain(main, extern)
    if len(chain) == len(deps) + 1:
        # The extra reloc is the first chain slot whose target is past the
        # shield-pose file and inside the Pichu model.
        insert_at = None
        for index, (_slot, target) in enumerate(chain):
            if index < len(deps) and deps[index] == 343 and target >= 0x3740:
                insert_at = index
                break
        if insert_at is None:
            raise SystemExit('Pichu main extra skeleton reloc was not found')
        deps.insert(insert_at, fid_char)
    if len(chain) != len(deps):
        raise SystemExit(f'Pichu main has {len(chain)} externs and {len(deps)} dependencies')
    return deps


def repair_skeleton_dep(pak):
    """Point Pichu's extra skeleton display list at the Pichu model."""
    fid = BASE_COUNT
    data, intern, extern, deps = payload(pak, fid)
    pika_main = payload(pak, 243)
    fixed = pichu_main_deps(data, extern, pika_main[3], BASE_COUNT + 1, BASE_COUNT + 2)
    if fixed != deps:
        pak = replace_file(pak, fid, data, intern, extern, fixed)
        print('Pichu skeleton display list now uses the Pichu model')
    return pak


def repair_shared_motions():
    """Pichu was cloned onto Pikachu's motion arrays, so Pichu edits landed on Pikachu.

    Give Pichu his own arrays and restore Pikachu's rows from the pre-install backup.
    """
    fighters_path = ASSETS / 'remix' / 'fighters.bin'
    backup_path = BACKUP / 'remix' / 'fighters.bin'
    if not fighters_path.is_file() or not backup_path.is_file():
        return
    blob = bytearray(fighters_path.read_bytes())
    backup = backup_path.read_bytes()
    count = struct.unpack_from('<I', blob, 8)[0]
    backup_count = struct.unpack_from('<I', backup, 8)[0]
    if count <= PICHU or backup_count <= PIKA:
        return
    region = 16 + count * 0x80
    backup_region = 16 + backup_count * 0x80
    pika = 16 + PIKA * 0x80
    pichu = 16 + PICHU * 0x80
    pika_mm = struct.unpack_from('<IIII', blob, pika + 0x34)
    pichu_mm = struct.unpack_from('<IIII', blob, pichu + 0x34)
    changed = False
    if pika_mm[1] == pichu_mm[1] and pika_mm[3] == pichu_mm[3]:
        motions = bytearray(blob[region:])
        new_mm = len(motions)
        motions += blob[region + pichu_mm[1]:region + pichu_mm[1] + pichu_mm[0] * 12]
        new_menu = len(motions)
        motions += blob[region + pichu_mm[3]:region + pichu_mm[3] + pichu_mm[2] * 12]
        struct.pack_into('<IIII', blob, pichu + 0x34, pichu_mm[0], new_mm, pichu_mm[2], new_menu)
        blob = bytearray(blob[:region]) + motions
        region = 16 + count * 0x80
        changed = True
        print('Pichu motion arrays split off from Pikachu')
    backup_mm = struct.unpack_from('<IIII', backup, pika + 0x34)
    current_mm = struct.unpack_from('<IIII', blob, pika + 0x34)
    if backup_mm[0] != current_mm[0] or backup_mm[2] != current_mm[2]:
        raise SystemExit('Pikachu motion counts changed; refusing to restore rows')
    main_src = backup[backup_region + backup_mm[1]:backup_region + backup_mm[1] + backup_mm[0] * 12]
    menu_src = backup[backup_region + backup_mm[3]:backup_region + backup_mm[3] + backup_mm[2] * 12]
    main_dst = region + current_mm[1]
    menu_dst = region + current_mm[3]
    if blob[main_dst:main_dst + len(main_src)] != main_src or blob[menu_dst:menu_dst + len(menu_src)] != menu_src:
        blob[main_dst:main_dst + len(main_src)] = main_src
        blob[menu_dst:menu_dst + len(menu_src)] = menu_src
        changed = True
        print('Pikachu motion rows restored')
    if changed:
        fighters_path.write_bytes(blob)


def repair_installed():
    repair_shared_motions()
    pak_path = ASSETS / 'reloc.pak'
    pak = pak_path.read_bytes()
    pak = repair_skeleton_dep(pak)
    count = struct.unpack_from('<I', pak, 12)[0]
    if count < BASE_COUNT + 2:
        raise SystemExit('Pichu character file is missing')
    fid = BASE_COUNT + 1
    data, intern, extern, deps = payload(pak, fid)
    fixed = opaque_black_palettes(data, intern)
    pak = install_css(pak)
    if fixed != data:
        pak = replace_file(pak, fid, fixed, intern, extern, deps)
    pak_path.write_bytes(pak)
    from prepare_reloc_index import main as prepare_index
    prepare_index()


def main():
    if MARKER.exists():
        repair_installed()
        print('Pichu assets already installed')
        return
    if not PATCH.is_dir():
        raise SystemExit(f'missing {PATCH}')
    pak_path = ASSETS / 'reloc.pak'
    fighters_path = ASSETS / 'remix' / 'fighters.bin'
    ram_path = ASSETS / 'remix' / 'ram_image.bin'
    for path in (pak_path, fighters_path, ram_path):
        backup(path)
    pak = pak_path.read_bytes()
    count = struct.unpack_from('<I', pak, 12)[0]
    if count != BASE_COUNT:
        raise SystemExit(f'expected {BASE_COUNT} reloc files, found {count}')

    pika_main = payload(pak, 243)
    pika_moves = payload(pak, 242)
    moveset, script_off = build_moveset(pika_moves[0])

    # New file ids.
    fid_main = BASE_COUNT
    fid_char = BASE_COUNT + 1
    fid_moves = BASE_COUNT + 2
    anim_ids = {name: BASE_COUNT + 3 + i for i, name in enumerate(ANIMS)}

    main = (PATCH / 'main.bin').read_bytes()
    # Pikachu main depends on its moveset, specials, model, and shield pose.
    # Pichu main keeps that chain, with one extra model pointer in the middle.
    deps = pichu_main_deps(main, 0, pika_main[3], fid_char, fid_moves)
    files = [
        (main, 204, 0, deps),
        (opaque_black_palettes((PATCH / 'character.bin').read_bytes(), 1), 1, 0xFFFF, []),
        (moveset, pika_moves[1], pika_moves[2], pika_moves[3]),
    ]
    for name in ANIMS:
        files.append(((PATCH / 'animations' / name).read_bytes(), 0, 0xFFFF, []))
    pak = append_files(pak, files)

    # Crash keeps his portrait. Pichu gets a new sprite pair at the end of the file.
    pak = install_css(pak)
    pak_path.write_bytes(pak)

    # Fighter blob: clone Pikachu's record into slot 0x60.
    blob = bytearray(fighters_path.read_bytes())
    src = 16 + PIKA * 0x80
    dst = 16 + PICHU * 0x80
    crash_motions = struct.unpack_from('<IIII', blob, dst + 0x34)
    blob[dst:dst + 0x80] = blob[src:src + 0x80]
    struct.pack_into('<I', blob, dst, PICHU)
    files9 = list(struct.unpack_from('<9I', blob, dst + 4))
    files9[0] = fid_main
    files9[1] = fid_moves
    files9[3] = fid_char
    struct.pack_into('<9I', blob, dst + 4, *files9)
    struct.pack_into('<I', blob, dst + 0x2C, 0x41C)
    # Copy Pikachu motion arrays into the Crash slot's existing arrays.
    # The record clone above already replaced Crash's offsets with Pikachu's,
    # so the Crash offsets have to be saved before that copy.
    src_mm_count, src_mm_off, src_menu_count, src_menu_off = struct.unpack_from('<IIII', blob, src + 0x34)
    dst_mm_count, dst_mm_off, dst_menu_count, dst_menu_off = crash_motions
    if src_mm_count > dst_mm_count or src_menu_count > dst_menu_count:
        raise SystemExit('Crash motion arrays are shorter than Pikachu')
    region = 16 + 97 * 0x80
    blob[region + dst_mm_off:region + dst_mm_off + src_mm_count * 12] = blob[region + src_mm_off:region + src_mm_off + src_mm_count * 12]
    blob[region + dst_menu_off:region + dst_menu_off + src_menu_count * 12] = blob[region + src_menu_off:region + src_menu_off + src_menu_count * 12]
    struct.pack_into('<IIII', blob, dst + 0x34, src_mm_count, dst_mm_off, src_menu_count, dst_menu_off)

    ids = motion_ids()
    anim_for = {
        0x0A: anim_ids['idle.bin'],
        0xBD: anim_ids['taunt.bin'],
        0xD2: anim_ids['fair.bin'],
        0xD3: anim_ids['bair.bin'],
        0xD1: anim_ids['nair.bin'],
        0xE0: anim_ids['downbstart.bin'],
        0xE1: anim_ids['downbmain.bin'],
        0xE2: anim_ids['downbmain.bin'],
        0xE3: anim_ids['downbend.bin'],
        0xE5: anim_ids['downbmain.bin'],
        0xE6: anim_ids['downbmain.bin'],
        0xE7: anim_ids['downbend.bin'],
    }
    motions = []
    for action, motion in ids.items():
        cur_anim, cur_cmd, _flags = struct.unpack_from('<III', blob, region + dst_mm_off + motion * 12)
        anim = anim_for.get(action, cur_anim)
        cmd = script_off.get(action, cur_cmd)
        motions.append((motion, anim, cmd))
    menu = [
        (0, anim_ids['idle.bin']),
        (1, anim_ids['select.bin']),
        (2, anim_ids['select.bin']),
        (3, anim_ids['select.bin']),
        (4, anim_ids['select.bin']),
        (5, anim_ids['clap.bin']),
    ]
    patch_record(blob, PICHU, motions=motions, menu=menu)
    fighters_path.write_bytes(blob)

    # Crash's down variant selected polygon Crash. Leave Crash with no polygon variant.
    ram = bytearray(ram_path.read_bytes())
    variants = 0x9C9A0
    ram[variants + 0x48 * 4 + 1] = 28
    ram_path.write_bytes(ram)

    from prepare_reloc_index import main as prepare_index
    prepare_index()
    MARKER.write_text('pichu 0x60\n')
    print('Installed Pichu as fighter 0x60; reloc files', struct.unpack_from('<I', pak, 12)[0])
    print('custom scripts', {hex(k): hex(v) for k, v in script_off.items()})


if __name__ == '__main__':
    main()
