"""Installs the IKEA stage (id 0xD9). Runs after every fighter, so that nobody else's file numbers move."""
import struct

from PIL import Image

import build_ikea_stage as stage
import install_tifa as tifa
from build_channel_stage import WALLPAPER_AT, rgba16
from install_channel_stage import DUEL_ZONE, HEADER, ICONS, ICON_SOURCE
from install_cloud import add_sprite
from install_pichu import ASSETS, append_files, payload, reloc_slots, write_chain
from install_robert import extern_chain
from robert_emblem import LOGOS, add_logo
from work_paths import WORKSPACE

HEADER_H = WORKSPACE / 'BattleShip-remix/port/remix/remix_ikea_stage.h'
SONG = 0x34                             # Town Hall and Tom Nook's Store


def header_file(pak, base, places):
    data, intern, extern, deps = payload(pak, DUEL_ZONE)
    data, inner, ext = bytearray(data), reloc_slots(data, intern), extern_chain(data, extern)
    new = {(HEADER + 0x10) // 4: (places['tree'], base), (HEADER + 0x40) // 4: (places['geometry'], base), (HEADER + 0x48) // 4: (WALLPAPER_AT, base + 2)}
    if {s for s, _ in ext} != set(new):
        raise SystemExit(f'Duel Zone\'s header links are not where they were: {ext}')
    at = HEADER
    data[at + 0x4C:at + 0x50] = bytes(4)            # no fog
    struct.pack_into('>8h', data, at + 0x6C, 3400, -1500, 4300, -4300, 7300, -3600, 7600, -7600)
    struct.pack_into('>I', data, at + 0x7C, SONG)
    struct.pack_into('>9h', data, at + 0x88, -2300, 2500, -1500, 3000, -3000, 6000, -3400, 6500, -6500)
    struct.pack_into('>6h', data, at + 0x9A, 0, 0, 0, 0, 0, 15000)
    links = sorted((s, t // 4, f) for s, (t, f) in new.items())
    write_chain(data, inner)
    write_chain(data, [l[:2] for l in links])
    return bytes(data), intern, links[0][0], [l[2] for l in links]


def emblem():
    """The store's name, in the plane the emblems are drawn in."""
    wide = stage.width('IKEA', 10)
    k, tris, at = 39 / wide, [], 0.0
    for c in 'IKEA':
        w, parts = stage.LETTERS[c]
        for q in parts:
            p = [((x + at - wide / 2) * k, (y - 5) * k) for x, y in q]
            tris += [(p[0], p[1], p[2]), (p[0], p[2], p[3])]
        at += w + 1.3
    return tris


def icon():
    return Image.open(stage.PHOTO).convert('RGB').crop((190, 60, 590, 360)).resize((40, 30), Image.Resampling.LANCZOS)


def main():
    pak_path = ASSETS / 'reloc.pak'
    pak = pak_path.read_bytes()
    base = struct.unpack_from('<I', pak, 12)[0]
    model, places, paper = stage.build(pak)
    files = [model, header_file(pak, base, places), paper]
    pak = append_files(pak, files)
    at = len(payload(pak, ICONS)[0])
    pak = add_sprite(pak, ICONS, at, ICON_SOURCE, False, b''.join(struct.pack('>H', rgba16(p)) for p in icon().getdata()), (40, 40, 30))
    logo = len(payload(pak, LOGOS)[0]) + 0x610
    pak = add_logo(pak, emblem(), logo)
    pak_path.write_bytes(pak)
    values = {'FILE': base + 1, 'HEADER': HEADER, 'ICON': at, 'EMBLEM': logo}
    HEADER_H.write_text('/* Written by tools/install_ikea_stage.py. */\n#ifndef REMIX_IKEA_STAGE_H\n#define REMIX_IKEA_STAGE_H\n\n'
                        + ''.join(f'#define IKEA_STAGE_{k} {v:#x}\n' for k, v in values.items()) + '\n#endif\n')
    tifa.register_files(base, len(files), 'reloc_ikea')
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    print(f'IKEA stage installed: files {base} to {base + len(files) - 1}')


if __name__ == '__main__':
    main()
