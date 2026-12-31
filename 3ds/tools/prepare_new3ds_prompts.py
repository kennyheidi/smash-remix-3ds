"""Draw the New 3DS pictures: the console on the bottom-screen button guide, and the
Circle Pad, A, B and shield prompts of the How to Play demo (scexplain.c).

Everything is drawn from the front at 8x and reduced, so it stays clean at its real size.
The file: magic, sizes, three 80x48 CI8 poses, three 24x39 CI8 buttons, then the guide.
"""
import struct
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'assets' / 'new3ds-prompt.bin'
GUIDE_W, GUIDE_H = 112, 132
POSE_W, POSE_H = 80, 48
BUTTON_W, BUTTON_H, BUTTON_BYTES = 24, 39, 944
Z = 8

SHELL, SHELL_EDGE, SHELL_LIGHT = (66, 70, 78), (150, 156, 166), (92, 97, 107)
BEZEL, SCREEN, GOLD = (20, 21, 24), (38, 52, 78), (214, 170, 52)
PAD, PAD_TOP, KEY = (118, 123, 132), (186, 190, 198), (34, 36, 41)
RED, YELLOW, BLUE, GREEN = (222, 62, 54), (236, 186, 48), (62, 112, 222), (48, 168, 92)
GLYPHS = {'A': '010101111101101', 'B': '110101110101110', 'X': '101101010101101', 'Y': '101101010010010',
          'L': '100100100100111', 'R': '110101110101101', '/': '001001010100100'}


class Canvas:
    """Coordinates in final pixels, drawn Z times larger."""

    def __init__(self, w, h):
        self.size = (w, h)
        self.im = Image.new('RGBA', (w * Z, h * Z), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def box(self, x0, y0, x1, y1, fill, r=0.0, edge=None, width=1.0):
        self.d.rounded_rectangle((x0 * Z, y0 * Z, x1 * Z - 1, y1 * Z - 1), r * Z, fill, edge, int(width * Z) if edge else 0)

    def disc(self, x, y, r, fill):
        self.d.ellipse(((x - r) * Z, (y - r) * Z, (x + r) * Z - 1, (y + r) * Z - 1), fill)

    def done(self):
        # Colours must not darken towards the transparent outside, so reduce them premultiplied.
        return self.im.convert('RGBa').resize(self.size, Image.Resampling.BOX).convert('RGBA')


def letter(im, x, y, ch, color=(255, 255, 255)):
    for i, bit in enumerate(GLYPHS[ch]):
        if bit == '1':
            im.putpixel((x + i % 3, y + i // 3), color + (255,))


def lower_half(c, x, y, w, h, stick=(0, 0)):
    """The half with the controls. Returns the centres of X, Y, A and B."""
    c.box(x, y, x + w, y + h, SHELL, 6, SHELL_EDGE)
    sw, sh = w * 0.475, w * 0.356
    sx, sy = x + (w - sw) / 2, y + 5
    c.box(sx - 2, sy - 2, sx + sw + 2, sy + sh + 2, BEZEL, 1.5)
    c.box(sx, sy, sx + sw, sy + sh, SCREEN)
    left, right = x + w * 0.13, x + w * 0.865
    big, small = w * 0.078, w * 0.043
    c.disc(left, y + h * 0.27, big, KEY)
    c.disc(left + stick[0], y + h * 0.27 + stick[1], big * 0.8, PAD_TOP)
    c.disc(left + stick[0], y + h * 0.27 + stick[1], big * 0.55, PAD)
    dy, arm, half = y + h * 0.66, w * 0.066, w * 0.024
    c.box(left - arm, dy - half, left + arm, dy + half, KEY, 0.8)
    c.box(left - half, dy - arm, left + half, dy + arm, KEY, 0.8)
    by, gap = y + h * 0.33, w * 0.071
    spots = {'X': (right, by - gap, BLUE), 'B': (right, by + gap, YELLOW), 'Y': (right - gap, by, GREEN), 'A': (right + gap, by, RED)}
    for px, py, color in spots.values():
        c.disc(px, py, small, color)
    c.disc(x + w * 0.775, y + h * 0.085, w * 0.02, PAD_TOP)     # C-stick
    for k in (0.69, 0.8):                                       # START, SELECT
        c.box(right - 4, y + h * k - 1.3, right + 4, y + h * k + 1.3, KEY, 1.3)
    c.box(x + w / 2 - 5, y + h - 6, x + w / 2 + 5, y + h - 3, PAD, 1.5)     # HOME
    return spots


def guide():
    c = Canvas(GUIDE_W, GUIDE_H)
    w = GUIDE_W
    c.box(7, 62, w - 7, 72, SHELL_LIGHT, 2)                      # hinge
    c.box(0, 0, w, 65, SHELL, 6, SHELL_EDGE)
    c.box(19, 7, w - 19, 53, BEZEL, 2)
    c.box(22, 10, w - 22, 50.8, SCREEN)
    c.disc(w / 2, 3.8, 1.2, KEY)
    for sx in (9.5, w - 9.5):
        for sy in (24, 28, 32, 36):
            c.disc(sx - 2, sy, 0.9, KEY), c.disc(sx + 2, sy, 0.9, KEY)
    c.disc(w / 2, 30.4, 14, GOLD)                                # Smash emblem on the top screen
    c.box(w / 2 - 6.5, 16, w / 2 - 3.5, 45, SCREEN)
    c.box(w / 2 - 15, 33.5, w / 2 + 15, 36.5, SCREEN)
    lower_half(c, 0, 69, w, 63)
    for i in range(3):                                           # rows on the bottom screen
        c.box(34, 78 + i * 11, 78, 86 + i * 11, (58, 76, 110), 1)
    return c.done()


def pose(stick):
    """The Circle Pad up close, centred where the demo's tap spark and move arrows are placed.

    The shield button ends 13 pixels in and the A button starts at 66.
    """
    c = Canvas(POSE_W, POSE_H)
    x, y = 35, 25
    c.box(20, 9, 50, 41, SHELL, 6, SHELL_EDGE)
    c.disc(x, y, 13.5, KEY)
    x, y = x + stick[0], y + stick[1]
    c.disc(x, y, 9.5, PAD_TOP)
    c.disc(x, y, 7, PAD)
    return c.done()


def round_button(color, ch):
    c = Canvas(BUTTON_W, BUTTON_H)
    y = BUTTON_H / 2
    c.disc(12, y, 11.5, (240, 240, 244))
    c.disc(12, y, 10.4, tuple(int(v * 0.72) for v in color))
    c.disc(12, y - 0.8, 9.4, color)
    return big_letters(c.done(), ch, 2)


def shoulder_button():
    c = Canvas(BUTTON_W, BUTTON_H)
    c.box(0, 11, 24, 28, (240, 240, 244), 5)
    c.box(1.1, 12.1, 22.9, 26.9, (84, 92, 106), 4)
    return big_letters(c.done(), 'L/R', 1.5)


def big_letters(im, chars, scale):
    w = int((len(chars) * 4 - 1) * scale)
    h = int(5 * scale)
    small = Image.new('RGBA', (len(chars) * 4 - 1, 5), (0, 0, 0, 0))
    for i, ch in enumerate(chars):
        letter(small, i * 4, 0, ch)
    small = small.resize((w, h), Image.Resampling.NEAREST)
    im.alpha_composite(small, ((im.width - w) // 2, (im.height - h) // 2))
    return im


def ci8(im):
    """15 colours; index 0 is clear."""
    clear = [a < 128 for a in im.getchannel('A').tobytes()]
    q = im.convert('RGB').quantize(15, Image.Quantize.MEDIANCUT, kmeans=4, dither=Image.Dither.NONE)
    palette = (q.getpalette() + [0] * 45)[:45]
    words = [0] + [(palette[i] >> 3) << 11 | (palette[i + 1] >> 3) << 6 | (palette[i + 2] >> 3) << 1 | 1 for i in range(0, 45, 3)]
    return bytes(0 if gone else i + 1 for gone, i in zip(clear, q.tobytes())), struct.pack('>16H', *words)     # the game reads palettes in N64 byte order


def main():
    blob = bytearray(b'N3DS' + struct.pack('<4H', POSE_W, POSE_H, BUTTON_W, BUTTON_H))
    pictures = [pose((0, 0)), pose((0, -4)), pose((4, 0))]     # idle, up, forward
    buttons = [round_button(RED, 'A'), round_button(YELLOW, 'B'), shoulder_button()]
    for im in pictures + buttons:
        pixels, palette = ci8(im)
        blob += pixels + (bytes(BUTTON_BYTES - len(pixels)) if im in buttons else b'') + palette
    blob += struct.pack('<2H', GUIDE_W, GUIDE_H)
    for r, g, b, a in zip(*[iter(guide().tobytes())] * 4):
        blob += struct.pack('<HB', (r >> 3) << 11 | (g >> 2) << 5 | b >> 3, (a * 32 + 127) // 255)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(blob)
    print('wrote', OUT, 'bytes', len(blob))


if __name__ == '__main__':
    main()
