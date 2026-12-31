import sys; sys.path.insert(0, '@REPOSITORY@/3ds/tools')
from install_pichu import payload
import install_robert_moves as m
from tifa_anims import convert, family
def converted(pak, blob, f, k):
    a, _, fl = m.motion_rows(blob, f)[0][k]
    d, slots = convert(pak, a, fl, family(blob, f))
    return d, slots, (fl >> 31 & 1) + (fl >> 30 & 1)
