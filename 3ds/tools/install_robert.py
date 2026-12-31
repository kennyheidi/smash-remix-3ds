"""Install Robert as fighter 0x62 on Captain Falcon's skeleton.

Runs after Young Zelda. The model, portrait, and name stay in the local
cooked assets. The public package must not include them.
"""
import shutil
import struct
from pathlib import Path

from build_steve_model import build_model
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
BACKUP = WORKSPACE / 'robert-backup'
MARKER = ASSETS / 'robert.installed'
PORTRAIT_PNG = material('robert_art', 'robert') / 'portrait-32.png'
BASE_COUNT = 5520
ROBERT = 0x62
CAPTAIN = 0x07
OLD_ROSTER = 98
PORTRAIT = 0x32C10
NAME = 0x284DC
PORTRAIT_FLASH = 0x860
CAPTAIN_MODEL = 0x14C
CAPTAIN_MAIN = 0xEC


def snapshot():
    BACKUP.mkdir(parents=True, exist_ok=True)
    for rel in ('reloc.pak', 'remix/fighters.bin'):
        src = ASSETS / rel
        dst = BACKUP / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def restore():
    for rel in ('reloc.pak', 'remix/fighters.bin'):
        src = BACKUP / rel
        if not src.exists():
            raise SystemExit(f'missing Robert backup {src}')
        shutil.copy2(src, ASSETS / rel)


def extern_chain(data, extern):
    slots = []
    cur = extern
    seen = set()
    while cur != 0xFFFF and cur not in seen:
        seen.add(cur)
        word = struct.unpack_from('>I', data, cur * 4)[0]
        slots.append([cur, word & 0xFFFF])
        cur = (word >> 16) & 0xFFFF
    return slots


def clone_main(pak, model_id, geom_id):
    data, intern, extern, deps = payload(pak, CAPTAIN_MAIN)
    data = bytearray(data)
    deps = [model_id if dep == CAPTAIN_MODEL else dep for dep in deps]
    # Drop Falcon materials and costume matanims so Robert keeps vertex colors.
    drop = {0x1BC // 4, 0x1C0 // 4, 0x1CC // 4, 0x1D0 // 4}
    ext = []
    kept_deps = []
    for i, (slot, target) in enumerate(extern_chain(data, extern)):
        if slot in drop:
            struct.pack_into('>I', data, slot * 4, 0)
            continue
        ext.append([slot, target])
        kept_deps.append(deps[i])
    write_chain(data, ext)
    new_extern = ext[0][0] if ext else 0xFFFF
    # Costume hand swaps would put Falcon hands on Robert. Leave the common mesh.
    intern_slots = []
    for slot, target in reloc_slots(data, intern):
        if slot * 4 in (0x14C + 6 * 4, 0x14C + 12 * 4):
            struct.pack_into('>I', data, slot * 4, 0)
            continue
        intern_slots.append([slot, target])
    write_chain(data, intern_slots)
    new_intern = intern_slots[0][0] if intern_slots else 0xFFFF
    return bytes(data), new_intern, new_extern, kept_deps


def append_portrait(pak):
    from PIL import Image, ImageEnhance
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
    src = 0x31B5C
    for flash in (0, PORTRAIT_FLASH):
        dst = PORTRAIT + flash
        data[dst:dst + sprite_bytes] = portraits[src + flash:src + flash + sprite_bytes]
        dst_bitmap = dst + sprite_bytes
        dst_pixels = dst_bitmap + bitmap_bytes
        data[dst_bitmap:dst_bitmap + bitmap_bytes] = portraits[src + flash + sprite_bytes:src + flash + sprite_bytes + bitmap_bytes]
        slots.append(((dst + 52) // 4, dst_bitmap // 4))
        slots.append(((dst_bitmap + 8) // 4, dst_pixels // 4))
    write_chain(data, slots)
    normal = Image.open(PORTRAIT_PNG).convert('RGBA')
    flash = ImageEnhance.Brightness(normal).enhance(1.45)
    write_sprite(data, intern, PORTRAIT, rgba5551(normal))
    write_sprite(data, intern, PORTRAIT + PORTRAIT_FLASH, rgba5551(flash))
    return replace_file(pak, 0xA05, bytes(data), intern, extern, deps)


def append_name(pak):
    from PIL import Image, ImageDraw, ImageFont
    names, intern, extern, deps = payload(pak, 0x11)
    if len(names) != NAME:
        raise SystemExit(f'name file length {len(names):#x} is not {NAME:#x}')
    template = 0x28008
    _sp, sprite, bitmap, nbytes = sprite_buffer(names, intern, template)
    if bitmap.width_img != 72 or bitmap.actualHeight != 16 or sprite.bpp() != 8 or nbytes != 1152:
        raise SystemExit('Young Zelda name sprite is not the 72x16 IA8 template')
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
    img = Image.new('RGBA', (72, 16), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype('/usr/share/fonts/lato-fonts/Lato-Black.ttf', 13)
    bbox = draw.textbbox((0, 0), 'ROBERT', font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((72 - tw) / 2, (16 - th) / 2 - 1), 'ROBERT', fill=(255, 255, 255, 255), font=font)
    plate = ia8_image(img, 72, 16)
    if len(plate) != nbytes:
        raise SystemExit('Robert nameplate does not fit the 72x16 CSS name')
    write_sprite(data, intern, dst, plate)
    return replace_file(pak, 0x11, bytes(data), intern, extern, deps)


def stock_icon():
    """CI4 head from Bearman's skin for the 8x10 stock icon, stored in a 16-wide buffer."""
    from PIL import Image
    skin = Image.open(str(WORKSPACE / 'steve/bearman_skin.png')).convert('RGBA')
    face = skin.crop((8, 8, 16, 16)).resize((8, 8), Image.Resampling.NEAREST)
    canvas = Image.new('RGBA', (8, 10), (0, 0, 0, 0))
    canvas.paste(face, (0, 1))
    pal_img = canvas.convert('RGB').quantize(colors=15, method=Image.Quantize.MEDIANCUT)
    palette = list(pal_img.getpalette() or [])
    palette += [0] * (48 - len(palette))
    pal = bytearray(struct.pack('>H', 0))
    for i in range(15):
        r, g, b = palette[i * 3:i * 3 + 3]
        pal += struct.pack('>H', ((r >> 3) << 11) | ((g >> 3) << 6) | ((b >> 3) << 1) | 1)
    pixels = bytearray()
    indexed = list(pal_img.getdata())
    alpha = list(canvas.getdata())
    for y in range(10):
        row = []
        for x in range(8):
            i = y * 8 + x
            row.append(0 if alpha[i][3] < 128 else (indexed[i] + 1) & 15)
        row += [0] * 8
        for i in range(0, 16, 2):
            pixels.append((row[i] << 4) | row[i + 1])
    return bytes(pal), bytes(pixels)


def paint_stock(model, intern):
    """Replace the copied Falcon stock icon and costume palettes with Robert's head."""
    data = bytearray(model)
    pal, pixels = stock_icon()
    if len(pixels) != 80:
        raise SystemExit('Robert stock icon is not 16x10 CI4')
    write_sprite(data, intern, 0xC6A8, pixels)
    for off in (0xC5B0, 0xC5D8, 0xC600, 0xC628, 0xC650, 0xC678):
        data[off:off + 32] = pal
    return bytes(data)


def install_blob(geom_id, model_id, main_id, main_size):
    blob = bytearray((ASSETS / 'remix' / 'fighters.bin').read_bytes())
    count = struct.unpack_from('<I', blob, 8)[0]
    if count != OLD_ROSTER:
        raise SystemExit(f'fighter blob count {count}, expected {OLD_ROSTER}')
    old_region = 16 + OLD_ROSTER * 0x80
    records = bytearray(blob[16:old_region])
    motions = bytearray(blob[old_region:])
    captain = bytearray(records[CAPTAIN * 0x80:(CAPTAIN + 1) * 0x80])
    struct.pack_into('<I', captain, 0, ROBERT)
    files = list(struct.unpack_from('<9I', captain, 4))
    files[0] = main_id
    files[2] = geom_id
    files[3] = model_id
    struct.pack_into('<9I', captain, 4, *files)
    struct.pack_into('<I', captain, 0x28, main_size)
    main_count, main_off, menu_count, menu_off = struct.unpack_from('<IIII', captain, 0x34)
    new_main_off = len(motions)
    motions += blob[old_region + main_off:old_region + main_off + main_count * 12]
    new_menu_off = len(motions)
    motions += blob[old_region + menu_off:old_region + menu_off + menu_count * 12]
    struct.pack_into('<IIII', captain, 0x34, main_count, new_main_off, menu_count, new_menu_off)
    out = bytearray(blob[:16])
    struct.pack_into('<I', out, 8, OLD_ROSTER + 1)
    out += records
    out += captain
    out += motions
    (ASSETS / 'remix' / 'fighters.bin').write_bytes(out)


def main():
    if not PORTRAIT_PNG.is_file():
        raise SystemExit(f'missing {PORTRAIT_PNG}')
    pak_path = ASSETS / 'reloc.pak'
    count = struct.unpack_from('<I', pak_path.read_bytes(), 12)[0]
    if MARKER.exists() or count != BASE_COUNT:
        if not MARKER.exists():
            raise SystemExit(f'reloc pack has {count} files and no Robert marker')
        restore()
    else:
        snapshot()

    pak = pak_path.read_bytes()
    model, intern, extern, deps = payload(pak, CAPTAIN_MODEL)
    built = build_model(model, intern, extern, deps)
    model_bytes, model_intern, model_extern, model_deps, geom, geom_intern, _dep = built
    model_bytes = paint_stock(model_bytes, model_intern)
    geom_id = BASE_COUNT
    model_id = BASE_COUNT + 1
    main_id = BASE_COUNT + 2
    model_deps = [geom_id if dep == 0 else dep for dep in model_deps]
    main_bytes, main_intern, main_extern, main_deps = clone_main(pak, model_id, geom_id)
    pak = append_files(pak, [
        (geom, geom_intern, 0xFFFF, []),
        (model_bytes, model_intern, model_extern, model_deps),
        (main_bytes, main_intern, main_extern, main_deps),
    ])
    pak = append_portrait(pak)
    pak = append_name(pak)
    pak_path.write_bytes(pak)
    install_blob(geom_id, model_id, main_id, len(main_bytes))
    MARKER.write_text(
        f'geom {geom_id}\nmodel {model_id}\nmain {main_id}\nportrait {PORTRAIT:#x}\nname {NAME:#x}\n',
        encoding='utf-8',
    )
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    print(f'Robert installed: geom {geom_id}, model {model_id}, main {main_id}')


if __name__ == '__main__':
    main()
