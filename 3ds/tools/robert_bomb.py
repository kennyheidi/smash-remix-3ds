"""Robert's down special bomb: Peppy's stun bomb drawn as a flat coin.

Builds two files for install_robert_moves to append: the coin model, and a copy
of Peppy's bomb attributes that points at it.
"""
import struct
from pathlib import Path

from PIL import Image

from install_pichu import payload, reloc_slots, write_chain
from work_paths import material

PICTURE = material('robert_art', 'robert') / 'bomb.webp'
PEPPY_FILE = 0x110D     # Peppy's laser and bomb attributes
PEPPY_BOMB = 0x1138     # bomb model
BODY_LIST = 0x18BC      # display list slots of the bomb body and of its fuse spark
SPARK_LIST = 0x18CC
EMPTY_LIST = 0x17E0
BODY_OFFSET = (30, 90, 15)  # the body's joint sits here from the point the bomb spins around
RADIUS = 105
SIZE = 32


def texels():
    img = Image.open(PICTURE).convert('RGBA')
    img = img.crop(img.getchannel('A').getbbox()).resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    out = bytearray()
    for r, g, b, a in img.getdata():
        out += struct.pack('>H', ((r >> 3) << 11) | ((g >> 3) << 6) | ((b >> 3) << 1) | (a >= 128))
    return bytes(out)


def coin_model(pak):
    data, intern, extern, deps = payload(pak, PEPPY_BOMB)
    data = bytearray(data)
    data += bytes(-len(data) % 8)
    slots = [list(s) for s in reloc_slots(data, intern)]
    tex = len(data)
    data += texels()
    vtx = len(data)
    ox, oy, oz = BODY_OFFSET
    for x, y, s, t in ((-1, 1, 0, 0), (-1, -1, 0, SIZE), (1, -1, SIZE, SIZE), (1, 1, SIZE, 0)):
        data += struct.pack('>hhhHhhBBBB', x * RADIUS - ox, y * RADIUS - oy, -oz, 0, s * 32, t * 32, 255, 255, 255, 255)
    dl = len(data)
    words = [
        (0xE7000000, 0),
        (0xD9DDFFFF, 0),                    # no lighting
        (0xE2001E01, 1),                    # the rest as Peppy's body: two passes, cut out by alpha
        (0xE200001C, 0x0C193078),
        (0xF9000000, 0),
        (0xFCFFFFFF, 0xFFFCF238),           # texture colour only, second pass keeps it
        (0xE3001001, 0),                    # no palette
        (0xD7000002, 0xFFFFFFFF),
        (0xFD100000, 0),
        (0xF5100000, 0x07094250),
        (0xE6000000, 0),
        (0xF3000000, 0x073FF100),
        (0xE7000000, 0),
        (0xF5101000, 0x00094250),
        (0xF2000000, 0x0007C07C),
        (0x01004008, 0),
        (0x06000204, 0x00000406),           # front
        (0x06040200, 0x00060400),           # back
        (0xE7000000, 0),
        (0xE2001E01, 0),
        (0xE200001C, 0x00552078),
        (0xD9FFFFFF, 0x00220000),
        (0xDF000000, 0),
    ]
    for n, (w0, w1) in enumerate(words):
        if w0 == 0xFD100000:
            slots.append([(dl + n * 8 + 4) // 4, tex // 4])
        elif w0 == 0x01004008:
            slots.append([(dl + n * 8 + 4) // 4, vtx // 4])
        data += struct.pack('>II', w0, w1)
    found = {s[0]: s for s in slots}
    found[BODY_LIST // 4][1] = dl // 4
    found[SPARK_LIST // 4][1] = EMPTY_LIST // 4
    write_chain(data, slots)
    return bytes(data), slots[0][0], extern, deps


def attributes(pak, model_id):
    data, intern, extern, deps = payload(pak, PEPPY_FILE)
    data = bytearray(data)
    kept = [s for s, d in zip(reloc_slots(data, extern), deps) if d == PEPPY_BOMB]
    if [s[0] * 4 for s in kept] != [0x40, 0x48]:
        raise SystemExit("Peppy's bomb attributes are not where expected")
    data[0:4] = bytes(4)    # his laser's graphic is not needed
    write_chain(data, kept)
    return bytes(data), intern, kept[0][0], [model_id, model_id]
