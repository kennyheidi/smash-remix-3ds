"""Installs the KMART stage (id 0xDA). Runs after the IKEA stage, whose header file it makes the same way."""
import struct

from PIL import Image

import build_kmart_stage as stage
import install_tifa as tifa
from build_channel_stage import rgba16
from install_channel_stage import HEADER, ICONS, ICON_SOURCE
from install_cloud import add_sprite
from install_ikea_stage import header_file
from install_pichu import ASSETS, append_files, payload
from robert_emblem import LOGOS, add_logo
from work_paths import WORKSPACE

HEADER_H = WORKSPACE / 'BattleShip-remix/port/remix/remix_kmart_stage.h'
SONG = 0x34                             # the IKEA stage's: Town Hall and Tom Nook's Store


def emblem():
    """The K, in the plane the emblems are drawn in."""
    k = 34 / 10
    return [tuple(((x - 5.2) * k, (y - 5) * k) for x, y in (q[0], q[i], q[i + 1])) for q in stage.K for i in range(1, len(q) - 1)]


def icon():
    return Image.open(stage.PHOTO).convert('RGB').crop((1020, 60, 1600, 495)).resize((40, 30), Image.Resampling.LANCZOS)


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
    HEADER_H.write_text('/* Written by tools/install_kmart_stage.py. */\n#ifndef REMIX_KMART_STAGE_H\n#define REMIX_KMART_STAGE_H\n\n'
                        + ''.join(f'#define KMART_STAGE_{k} {v:#x}\n' for k, v in values.items()) + '\n#endif\n')
    tifa.register_files(base, len(files), 'reloc_kmart')
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    print(f'KMART stage installed: files {base} to {base + len(files) - 1}')


if __name__ == '__main__':
    main()
