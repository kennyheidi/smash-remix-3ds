"""Installs Channel Surfing, the Gex stage (id 0xD8, grremixchannels.c). Runs after install_gex, whose emblem it uses.

Its files are the user's own disc's: nothing of it goes into a build without a game image."""
import struct
from pathlib import Path

from PIL import Image

import build_channel_stage as stage
import install_tifa as tifa
from install_cloud import add_sprite
from install_gex import LOGO_SPRITE
from install_pichu import ASSETS, append_files, payload, reloc_slots, write_chain
from install_robert import extern_chain
from work_paths import WORKSPACE

DUEL_ZONE, HEADER = 0x10C, 0x14
ICONS, ICON_SOURCE = 0xA04, 0xFD38
HEADER_H = WORKSPACE / 'BattleShip-remix/port/remix/remix_channel_stage.h'
SONG = 0x42                             # Mad Monster Mansion, for the channel it starts on


def header_file(pak, base, places):
    data, intern, extern, deps = payload(pak, DUEL_ZONE)
    data, inner, ext = bytearray(data), reloc_slots(data, intern), extern_chain(data, extern)
    new = {(HEADER + 0x10) // 4: (places['tree'], base), (HEADER + 0x40) // 4: (places['geometry'], base), (HEADER + 0x48) // 4: (stage.WALLPAPER_AT, base + 2)}
    if {s for s, _ in ext} != set(new):
        raise SystemExit(f'Duel Zone\'s header links are not where they were: {ext}')
    at = HEADER
    data[at + 0x4C:at + 0x50] = bytes(4)            # no fog
    struct.pack_into('>8h', data, at + 0x6C, 3400, -1500, 4300, -4300, 7300, -3600, 7600, -7600)
    struct.pack_into('>I', data, at + 0x7C, SONG)
    struct.pack_into('>9h', data, at + 0x88, -2300, 2500, -1500, 3000, -3000, 6000, -3400, 6500, -6500)
    struct.pack_into('>6h', data, at + 0x9A, 0, 0, 0, 0, 0, 15000)
    data += bytes(-len(data) % 8)
    table = len(data)
    data += bytes(8)
    links = sorted([(s, t // 4, f) for s, (t, f) in new.items()] + [(table // 4, places['table'] // 4, base)])
    write_chain(data, inner)
    write_chain(data, [l[:2] for l in links])
    return (bytes(data), intern, links[0][0], [l[2] for l in links]), table - HEADER


def icon():
    """The four channels in the quarters of one screen."""
    out = Image.new('RGB', (40, 30), (24, 20, 30))
    for i, c in enumerate(stage.CHANNELS):
        paper = Image.open(f'{stage.channels.OUT}{c}.png').convert('RGB').crop((50, 30, 250, 180)).resize((18, 13), Image.Resampling.LANCZOS)
        out.paste(paper, (1 + i % 2 * 20, 1 + i // 2 * 15))
    return out


def main():
    pak_path = ASSETS / 'reloc.pak'
    pak = pak_path.read_bytes()
    base = struct.unpack_from('<I', pak, 12)[0]
    model, places, papers = stage.build(pak)
    header, table = header_file(pak, base, places)
    files = [model, header, *papers]
    pak = append_files(pak, files)
    at = len(payload(pak, ICONS)[0])
    pak = add_sprite(pak, ICONS, at, ICON_SOURCE, False, b''.join(struct.pack('>H', stage.rgba16(p)) for p in icon().getdata()), (40, 40, 30))
    pak_path.write_bytes(pak)
    values = {'FILE': base + 1, 'HEADER': HEADER, 'TABLE': table, 'HORROR': base + 2, 'PIRATE': base + 3, 'EGYPT': base + 4, 'WESTERN': base + 5, 'PAPER': stage.WALLPAPER_AT,
              'ICON': at, 'EMBLEM': LOGO_SPRITE}
    HEADER_H.write_text('/* Written by tools/install_channel_stage.py. */\n#ifndef REMIX_CHANNEL_STAGE_H\n#define REMIX_CHANNEL_STAGE_H\n\n'
                        + ''.join(f'#define CHANNEL_STAGE_{k} {v:#x}\n' for k, v in values.items()) + '\n#endif\n')
    tifa.register_files(base, len(files), 'reloc_channels')
    from prepare_reloc_index import main as prepare_index
    prepare_index()
    print(f'Channel Surfing installed: files {base} to {base + len(files) - 1}')


if __name__ == '__main__':
    main()
