"""Install Young Zelda from the local EXTRA ROM as fighter 0x61.

Runs after Pichu. Extracted files, motion scripts, and CSS art stay in the
local cooked assets. The public package must not include them.
"""
import importlib.util
import shutil
import struct
from pathlib import Path

from install_pichu import (
    append_files,
    ia8_image,
    payload,
    rgba5551,
    replace_file,
    reloc_slots,
    sprite_buffer,
    write_chain,
    write_sprite,
)
from work_paths import WORKSPACE, material

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
BACKUP = WORKSPACE / 'yzelda-backup'
MARKER = ASSETS / 'yzelda.installed'
ROM = material('extra_rom', 'extra/remix-extra.z64')
ART = WORKSPACE / 'smash3ds/remix/upstream/extra_characters/YZelda'
BASE_COUNT = 5471
YZELDA = 0x61
FOX = 0x01
OLD_ROSTER = 97
PORTRAIT = 0x31B5C
NAME = 0x28008
PORTRAIT_FLASH = 0x860
RELOC_COUNT = 7564
RELOC_TABLE = 0x1AC870
EXTRA_IMAGE = 0x03800000
RAM_BASE = 0x80400000
MAIN_MOTIONS = 0x804F3CC0
MENU_MOTIONS = 0x804F4A50
MAIN_COUNT = 229
MENU_COUNT = 15
ATTR = 0x5F4
COSTUME_MAX = 0x805281D0 + YZELDA
DEFAULT_COSTUMES = 0x8049AAF0 + YZELDA * 8

VANILLA_SIZE = {
    0: 1, 1: 1, 2: 1, 3: 5, 4: 5, 5: 1, 6: 1, 7: 2, 8: 1, 9: 1, 10: 1, 11: 1,
    12: 2, 13: 2, 14: 1, 15: 1, 16: 1, 17: 1, 18: 1, 19: 1, 20: 1, 21: 1, 22: 1,
    23: 1, 24: 1, 25: 1, 26: 1, 27: 1, 28: 1, 29: 1, 30: 1, 31: 4, 32: 1, 33: 1,
    34: 2, 35: 1, 36: 2, 37: 1, 38: 4, 39: 4, 40: 1, 41: 1, 42: 1, 43: 1, 44: 1,
    45: 1, 46: 2, 47: 1, 48: 1, 49: 1, 50: 1, 51: 1,
}
REMIX_SIZE = {
    0xD0: 1, 0xD1: 1, 0xD2: 1, 0xD3: 1, 0xD4: 1, 0xD5: 1, 0xD6: 2, 0xD7: 1,
    0xD8: 1, 0xD9: 2, 0xDA: 1, 0xDB: 1, 0xDC: 2,
}


def reloc_extract():
    path = WORKSPACE / 'BattleShip-remix/debug_tools/reloc_extract/reloc_extract.py'
    spec = importlib.util.spec_from_file_location('reloc_extract', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
            raise SystemExit(f'missing Young Zelda backup {src}')
        shutil.copy2(src, ASSETS / rel)


class ExtraRom:
    def __init__(self, path):
        self.rom = path.read_bytes()
        self.extract = reloc_extract()
        self.data_start = RELOC_TABLE + (RELOC_COUNT + 1) * 12
        if self.rom[self.data_start:self.data_start + 4] != b'vpk0':
            raise SystemExit('EXTRA reloc data start is wrong')

    def entry(self, fid):
        te = self.rom[RELOC_TABLE + fid * 12:RELOC_TABLE + fid * 12 + 12]
        first = struct.unpack('>I', te[:4])[0]
        intern, comp = struct.unpack('>HH', te[4:8])
        extern, decomp = struct.unpack('>HH', te[8:12])
        return {
            'off': first & 0x7FFFFFFF,
            'compressed': bool(first >> 31),
            'intern': intern,
            'comp': comp * 4,
            'extern': extern,
            'decomp': decomp * 4,
        }

    def chain_len(self, data, start):
        count = 0
        seen = set()
        cur = start
        while cur != 0xFFFF:
            if cur in seen or cur * 4 + 4 > len(data):
                raise SystemExit(f'bad reloc chain at {start}')
            seen.add(cur)
            count += 1
            cur = struct.unpack_from('>I', data, cur * 4)[0] >> 16
        return count

    def file(self, fid):
        info = self.entry(fid)
        begin = self.data_start + info['off']
        raw = self.rom[begin:begin + info['comp']]
        data = self.extract.vpk0_decode(raw) if info['compressed'] else raw
        if not info['decomp'] - 3 <= len(data) <= info['decomp'] + 8:
            raise SystemExit(f'file {fid:#x} decompressed to {len(data)}, expected {info["decomp"]}')
        data = data[:info['decomp']].ljust(info['decomp'], b'\0')
        count = 0 if info['extern'] == 0xFFFF else self.chain_len(data, info['extern'])
        deps = list(struct.unpack('>' + 'H' * count, self.rom[begin + info['comp']:begin + info['comp'] + 2 * count])) if count else []
        return data, info['intern'], info['extern'], deps

    def word(self, addr):
        return struct.unpack_from('>I', self.rom, EXTRA_IMAGE + (addr - RAM_BASE))[0]

    def bytes_at(self, addr, size):
        start = EXTRA_IMAGE + (addr - RAM_BASE)
        return self.rom[start:start + size]


def motion_rows(rom, addr, count):
    rows = []
    for i in range(count):
        rows.append(struct.unpack('>III', rom.bytes_at(addr + i * 12, 12)))
    return rows


def collect_scripts(rom, roots):
    regions = []
    seen = set()
    pointers = []

    def add(addr, size):
        regions.append((addr, size))

    def walk_script(addr):
        if addr in seen:
            return
        seen.add(addr)
        pc = addr
        for _ in range(8000):
            word = rom.word(pc)
            kind = word >> 24
            if kind >= 0xD0:
                size = REMIX_SIZE.get(kind, 1)
                add(pc, size * 4)
                if kind == 0xD6:
                    target = rom.word(pc + 4)
                    pointers.append(pc + 4)
                    count = word & 0xFF
                    walk_bytes(target, count * 2)
                if kind == 0xDB:
                    return
                pc += size * 4
                continue
            op = word >> 26
            if op not in VANILLA_SIZE:
                raise SystemExit(f'unknown motion opcode {op} at {pc:#x} from {addr:#x}')
            size = VANILLA_SIZE[op]
            add(pc, size * 4)
            if op in (12, 13, 34, 36, 46):
                target = rom.word(pc + 4)
                pointers.append(pc + 4)
                if op == 12:
                    walk_throw(target)
                elif op == 13:
                    walk_damage(target)
                else:
                    walk_script(target)
            if op in (0, 35, 36):
                return
            pc += size * 4
        raise SystemExit(f'script at {addr:#x} did not end')

    def walk_throw(addr):
        if addr in seen:
            return
        seen.add(addr)
        add(addr, 28)

    def walk_damage(addr):
        if addr in seen:
            return
        seen.add(addr)
        add(addr, 2 * 27 * 4)
        for i in range(54):
            target = rom.word(addr + i * 4)
            pointers.append(addr + i * 4)
            if target:
                walk_script(target)

    def walk_bytes(addr, size):
        if addr in seen:
            return
        seen.add(addr)
        add(addr, (size + 3) & ~3)

    for root in roots:
        walk_script(root)
    return regions, pointers


def merge_regions(regions):
    merged = []
    for addr, size in sorted(regions):
        if not merged or addr > merged[-1][0] + merged[-1][1]:
            merged.append([addr, size])
        else:
            end = max(merged[-1][0] + merged[-1][1], addr + size)
            merged[-1][1] = end - merged[-1][0]
    return merged


def relocate_scripts(rom, ram, roots):
    regions, pointers = collect_scripts(rom, roots)
    merged = merge_regions(regions)
    blob = bytearray()
    mapping = []
    base = RAM_BASE + len(ram)
    if base % 4:
        raise SystemExit('RAM image is not word aligned')
    for addr, size in merged:
        mapping.append((addr, addr + size, base + len(blob)))
        blob += rom.bytes_at(addr, size)
        if len(blob) % 4:
            blob += bytes(4 - len(blob) % 4)

    def translate(addr):
        for start, end, dest in mapping:
            if start <= addr < end:
                return dest + (addr - start)
        return None

    for ptr in pointers:
        old = rom.word(ptr)
        if old == 0:
            continue
        new = translate(old)
        if new is None:
            if old < RAM_BASE:
                continue
            raise SystemExit(f'script pointer {old:#x} at {ptr:#x} was not copied')
        dest = translate(ptr)
        struct.pack_into('>I', blob, dest - base, new)

    relocated = {}
    for root in roots:
        new = translate(root)
        if new is None:
            raise SystemExit(f'root script {root:#x} was not copied')
        relocated[root] = new
    return bytes(blob), relocated


def needed_files(rom, rows):
    need = set()
    for anim, _cmd, _flags in rows:
        if anim:
            need.add(anim)
    pending = list(need) + [0x1D2A, 0x1D2B, 0x1D2C, 0x1D2D, 0x1D2E]
    seen = set()
    while pending:
        fid = pending.pop()
        if fid in seen:
            continue
        seen.add(fid)
        need.add(fid)
        _data, _intern, _extern, deps = rom.file(fid)
        pending.extend(dep for dep in deps if dep not in seen)
    return need


def install_files(pak, rom):
    count = struct.unpack_from('<I', pak, 12)[0]
    if count != BASE_COUNT:
        raise SystemExit(f'expected {BASE_COUNT} reloc files before Young Zelda, found {count}')
    rows = motion_rows(rom, MAIN_MOTIONS, MAIN_COUNT) + motion_rows(rom, MENU_MOTIONS, MENU_COUNT)
    mapping = {}
    appended = []
    for fid in sorted(needed_files(rom, rows)):
        data, intern, extern, deps = rom.file(fid)
        if fid < count:
            current, _i, _e, _d = payload(pak, fid)
            if current == data:
                mapping[fid] = fid
                continue
        mapping[fid] = count + len(appended)
        appended.append([fid, data, intern, extern, deps])
    files = []
    for _fid, data, intern, extern, deps in appended:
        files.append((data, intern, extern, [mapping.get(dep, dep) for dep in deps]))
    if files:
        pak = append_files(pak, files)
    return pak, mapping, len(files)


def append_portrait(pak):
    from PIL import Image
    portraits, intern, extern, deps = payload(pak, 0xA05)
    if len(portraits) != PORTRAIT:
        raise SystemExit(f'portrait file length {len(portraits):#x} is not {PORTRAIT:#x}')
    data = bytearray(portraits)
    sprite_bytes = 68
    bitmap_bytes = 16
    pixel_bytes = 32 * 32 * 2
    block = PORTRAIT_FLASH + sprite_bytes + bitmap_bytes + pixel_bytes
    if block % 4:
        block += 4 - block % 4
    data.extend(bytes(block))
    slots = reloc_slots(data, intern)
    for flash in (0, PORTRAIT_FLASH):
        src = 0x30AA8 + flash
        dst = PORTRAIT + flash
        data[dst:dst + sprite_bytes] = data[src:src + sprite_bytes]
        dst_bitmap = dst + sprite_bytes
        dst_pixels = dst_bitmap + bitmap_bytes
        data[dst_bitmap:dst_bitmap + bitmap_bytes] = data[src + sprite_bytes:src + sprite_bytes + bitmap_bytes]
        slots.append(((dst + 52) // 4, dst_bitmap // 4))
        slots.append(((dst_bitmap + 8) // 4, dst_pixels // 4))
    write_chain(data, slots)
    write_sprite(data, intern, PORTRAIT, rgba5551(Image.open(ART / 'portrait.png')))
    write_sprite(data, intern, PORTRAIT + PORTRAIT_FLASH, rgba5551(Image.open(ART / 'portrait_flash.png')))
    return replace_file(pak, 0xA05, bytes(data), intern, extern, deps)


def append_name(pak):
    names, intern, extern, deps = payload(pak, 0x11)
    if len(names) != NAME:
        raise SystemExit(f'name file length {len(names):#x} is not {NAME:#x}')
    # Extra-character CSS names are 72x16. Pichu's name kept that Crash slot.
    template = 0x256A0
    _sp, sprite, bitmap, nbytes = sprite_buffer(names, intern, template)
    if bitmap.width_img != 72 or bitmap.actualHeight != 16 or sprite.bpp() != 8 or nbytes != 1152:
        raise SystemExit('Pichu name sprite is not the 72x16 IA8 template')
    data = bytearray(names)
    sprite_bytes = 68
    bitmap_bytes = 16
    data.extend(bytes(sprite_bytes + bitmap_bytes + nbytes))
    dst = NAME
    dst_bitmap = dst + sprite_bytes
    dst_pixels = dst_bitmap + bitmap_bytes
    data[dst:dst + sprite_bytes] = names[template:template + sprite_bytes]
    data[dst_bitmap:dst_bitmap + bitmap_bytes] = names[sprite.bitmap_off:sprite.bitmap_off + bitmap_bytes]
    slots = reloc_slots(data, intern)
    slots.append(((dst + 52) // 4, dst_bitmap // 4))
    slots.append(((dst_bitmap + 8) // 4, dst_pixels // 4))
    write_chain(data, slots)
    plate = ia8_image(__import__('PIL').Image.open(ART / 'nameplate.png'), 72, 16)
    if len(plate) != nbytes:
        raise SystemExit('Young Zelda nameplate does not fit the 72x16 CSS name')
    write_sprite(data, intern, dst, plate)
    return replace_file(pak, 0x11, bytes(data), intern, extern, deps)


def remap_row(row, mapping, scripts):
    anim, cmd, flags = row
    if anim:
        anim = mapping.get(anim, anim)
    if cmd in scripts:
        cmd = scripts[cmd]
    elif cmd >= RAM_BASE and cmd != 0x80000000:
        raise SystemExit(f'motion script {cmd:#x} was not relocated')
    return anim, cmd, flags


def install_blob(mapping, scripts, main_size):
    blob = bytearray((ASSETS / 'remix' / 'fighters.bin').read_bytes())
    count = struct.unpack_from('<I', blob, 8)[0]
    if count != OLD_ROSTER:
        raise SystemExit(f'fighter blob count {count}, expected {OLD_ROSTER}')
    old_region = 16 + OLD_ROSTER * 0x80
    records = bytearray(blob[16:old_region])
    motions = bytearray(blob[old_region:])
    for index in range(OLD_ROSTER):
        base = index * 0x80
        for field in (0x38, 0x40):
            off = struct.unpack_from('<I', records, base + field)[0]
            struct.pack_into('<I', records, base + field, off)
    fox = bytearray(records[FOX * 0x80:(FOX + 1) * 0x80])
    struct.pack_into('<I', fox, 0, YZELDA)
    files = list(struct.unpack_from('<9I', fox, 4))
    files[0] = mapping[0x1D2A]
    files[1] = 208
    files[2] = 0
    files[3] = mapping[0x1D2B]
    files[4] = mapping[0x1D2E]
    files[5] = mapping[0x1D2C]
    files[6] = 0x15A
    files[7] = 0xA1
    files[8] = mapping[0x1D2D]
    struct.pack_into('<9I', fox, 4, *files)
    struct.pack_into('<I', fox, 0x28, main_size)
    struct.pack_into('<I', fox, 0x2C, ATTR)
    main_off = len(motions)
    menu_off = main_off + MAIN_COUNT * 12
    struct.pack_into('<IIII', fox, 0x34, MAIN_COUNT, main_off, MENU_COUNT, menu_off)
    records += fox
    rom = ExtraRom(ROM)
    for row in motion_rows(rom, MAIN_MOTIONS, MAIN_COUNT) + motion_rows(rom, MENU_MOTIONS, MENU_COUNT):
        motions += struct.pack('<III', *remap_row(row, mapping, scripts))
    out = bytearray(blob[:16])
    struct.pack_into('<I', out, 8, OLD_ROSTER + 1)
    out += records
    out += motions
    (ASSETS / 'remix' / 'fighters.bin').write_bytes(out)


def patch_costumes(ram):
    ram = bytearray(ram)
    ram[COSTUME_MAX - RAM_BASE] = 8
    ram[DEFAULT_COSTUMES - RAM_BASE:DEFAULT_COSTUMES - RAM_BASE + 8] = bytes((0, 5, 6, 7, 1, 2, 3, 4))
    return ram



EXTRA_GFX_MAGIC = 0x595A4731
GOLD_SCRIPT = 0x038A2CA0
LIGHT_SCRIPT = 0x038A2CE0
GOLD_TEX = 0x0389D8B0
LIGHT_TEX = 0x0389F0E0


def _align(blob, n=16):
    pad = (-len(blob)) % n
    if pad:
        blob.extend(b'\x00' * pad)
    return blob


def append_extra_gfx(ram, rom_bytes):
    """Append EXTRA Light Spark and Gold Sparkles Static, which 2.0.1 does not contain."""
    if len(ram) >= 20 and struct.unpack_from('>I', ram, len(ram) - 20)[0] == EXTRA_GFX_MAGIC:
        return ram
    blob = bytearray(ram)
    _align(blob)

    def place(data):
        _align(blob)
        addr = RAM_BASE + len(blob)
        blob.extend(data)
        return addr

    def place_block(tex_off, count):
        header_off = tex_off - ((24 + count * 4 + 15) & ~15)
        header = bytearray(rom_bytes[header_off:header_off + 24])
        pixels = []
        for i in range(count):
            ptr = struct.unpack_from('>I', rom_bytes, header_off + 24 + i * 4)[0]
            src = EXTRA_IMAGE + (ptr - RAM_BASE)
            pixels.append(rom_bytes[src:src + 2048])
        block_at = len(blob)
        _align(blob)
        block_at = len(blob)
        blob.extend(header)
        blob.extend(b'\x00' * (count * 4))
        _align(blob)
        for i, pix in enumerate(pixels):
            addr = place(pix)
            struct.pack_into('>I', blob, block_at + 24 + i * 4, addr)
        return RAM_BASE + block_at

    gold_script = place(rom_bytes[GOLD_SCRIPT:GOLD_SCRIPT + 0x100])
    light_script = place(rom_bytes[LIGHT_SCRIPT:LIGHT_SCRIPT + 0x100])
    gold_block = place_block(GOLD_TEX, 3)
    light_block = place_block(LIGHT_TEX, 6)
    _align(blob)
    brian = ram.rfind(b'BRIANFX!')        # install_brian.py: his effects' addresses follow; 0 without him
    blob.extend(bytes(12) + struct.pack('>I', RAM_BASE + brian + 8 if brian >= 0 else 0))
    blob.extend(struct.pack('>IIIII', EXTRA_GFX_MAGIC, gold_script, light_script, gold_block, light_block))
    return bytes(blob)


def main():
    if not ROM.is_file():
        raise SystemExit(f'missing {ROM}')
    pak_path = ASSETS / 'reloc.pak'
    count = struct.unpack_from('<I', pak_path.read_bytes(), 12)[0]
    if MARKER.exists() or count != BASE_COUNT:
        if not MARKER.exists():
            raise SystemExit(f'reloc pack has {count} files and no Young Zelda marker')
        restore()
    else:
        snapshot()

    rom = ExtraRom(ROM)
    pak = pak_path.read_bytes()
    pak, mapping, added = install_files(pak, rom)
    pak = append_portrait(pak)
    pak = append_name(pak)
    pak_path.write_bytes(pak)

    roots = []
    for row in motion_rows(rom, MAIN_MOTIONS, MAIN_COUNT) + motion_rows(rom, MENU_MOTIONS, MENU_COUNT):
        cmd = row[1]
        if cmd >= RAM_BASE and cmd != 0x80000000:
            roots.append(cmd)
    ram = (ASSETS / 'remix' / 'ram_image.bin').read_bytes()
    scripts_blob, scripts = relocate_scripts(rom, ram, sorted(set(roots)))
    ram = patch_costumes(ram) + scripts_blob
    ram = append_extra_gfx(ram, rom.rom)
    (ASSETS / 'remix' / 'ram_image.bin').write_bytes(ram)

    main_size = len(rom.file(0x1D2A)[0])
    install_blob(mapping, scripts, main_size)
    MARKER.write_text(f'files {added}\nportrait {PORTRAIT:#x}\nname {NAME:#x}\n', encoding='utf-8')
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    print(f'Young Zelda installed: {added} reloc files, scripts {len(scripts_blob)} bytes')


if __name__ == '__main__':
    main()
