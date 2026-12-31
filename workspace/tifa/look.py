"""look.py OUT frames fighter:motion ... : Tifa in the moves, one row each, evenly spaced frames. Uses convert() from install_tifa for other skeletons."""
import sys, struct; sys.path[:0] = ['@WORKSPACE@/tifa', '@REPOSITORY@/3ds/tools']
from PIL import Image, ImageDraw
from multiprocessing import Pool
import install_robert_moves as m, build_tifa_model as B, anim as A
from install_pichu import payload, reloc_slots
from view import render
pak = (m.ASSETS/'reloc.pak').read_bytes(); blob = (m.ASSETS/'remix/fighters.bin').read_bytes()
model = payload(pak, 0x14C)[0]; REST = A.rest(model); _, W0 = B.tree(model); TR = B.posed(W0); INV = [B.invert_row(w) for w in W0]
def cell(a):
    from tifa_convert import converted
    f, k, i, n, yaw = a
    R = m.motion_rows(blob, f)[0]
    if k >= len(R): return None
    row = R[k]
    if not row[0]: return None
    d, s, lead = converted(pak, blob, f, k)
    L = A.length(d, [t*4 for _, t in s]); fr = L*i/max(1, n-1)
    W = A.pose(d, s, fr, lead, REST, B.SCALES)
    ts = [(j, [A.apply_row(A.apply_row(p, INV[j]), W[j]) for p in P], r, uv) for j, P, r, uv in TR]
    pt, faces = B.picture_tris(ts)
    root = W[0][3]
    img = render(pt, (150, 150), yaw, (0, 450, root[2]), 640, 0, faces, ss=1)
    out = Image.new('RGB', (150, 150), (96, 116, 146)); d = ImageDraw.Draw(out); d.line((0, 75+450*75/640, 150, 75+450*75/640), fill=(40, 60, 40)); out.paste(img, (0, 0), img)
    d.text((2, 2), f'{f:x}:{k} {fr:.0f}/{L:.0f}', fill=(255, 255, 0)); return out
if __name__ == '__main__':
    n = int(sys.argv[2]); rows = [(int(x.split(':')[0], 16), int(x.split(':')[1])) for x in sys.argv[3:]]
    with Pool(4) as p: c = p.map(cell, [(f, k, i, n, 1.2) for f, k in rows for i in range(n)], chunksize=1)
    S = Image.new('RGB', (150*n, 150*len(rows)))
    for i, im in enumerate(c):
        if im: S.paste(im, (i % n*150, i//n*150))
    S.save(sys.argv[1])
