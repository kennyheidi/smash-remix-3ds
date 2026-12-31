"""Offline animation player: joint offsets and angles of a fighter animation at a frame, and Tifa drawn in it."""
import struct, sys
from functools import lru_cache
sys.path.insert(0, '@REPOSITORY@/3ds/tools')
from build_robert_model import rot_row, mul_row, apply_row, invert_row, HI_TREE
FR = [1/512]*3 + [1/16384] + [1/4]*3 + [1/4096]*3
FV = [1/512]*3 + [1/16384] + [1/32]*3 + [1/8192]*3

def play(data, off, frame):
    """Track -> value at the frame."""
    T = {}; wait = 0.0; steps = 0
    h = lambda o: struct.unpack_from('>h', data, o)[0]
    while steps < 9000:
        steps += 1
        if wait > frame: break
        if off + 2 > len(data): break
        c = h(off) & 0xFFFF; op = c >> 11; fl = c >> 1 & 0x3FF; tg = c & 1; off += 2
        if op in (0, 13): break
        if op in (2,3,4,5,6,7,8,9,10,11):
            pay = 0
            if tg: pay = h(off); off += 2
            for i in range(10):
                if not fl >> i & 1: continue
                t = T.setdefault(i, [0,0,0,0,0,0,'n'])   # base target rbase rtarget start length kind
                if op == 11: continue
                if op == 6: t[3] = h(off) * FV[i]; off += 2; continue
                t[0] = t[1]; t[1] = h(off) * FR[i]; off += 2
                if op in (4,5): t[2] = t[3]; t[3] = h(off) * FV[i]; off += 2; t[6] = 'c'
                elif op in (7,8): t[2] = t[3]; t[3] = 0; t[6] = 'c'
                elif op in (2,3): t[6] = 'l'; t[2] = (t[1]-t[0])/pay if pay else 0; t[3] = 0
                else: t[6] = 's'; t[3] = 0
                t[4] = wait; t[5] = pay
            if op in (2,4,7,9): wait += pay
        elif op == 1:
            if tg: wait += h(off); off += 2
        elif op == 12: off += 2
        elif op == 14:
            if tg: off += 2
        else: break
    out = {}
    for i, (b, t, rb, rt, st, ln, k) in T.items():
        x = max(0, frame - st)
        if k == 'l': v = b + x*rb if ln else t
        elif k == 's': v = t if x >= ln else b
        elif k == 'c':
            if not ln: v = t
            else:
                u = min(x, ln)/ln
                v = (2*u**3-3*u*u+1)*b + (3*u*u-2*u**3)*t + ln*((u**3-2*u*u+u)*rb + (u**3-u*u)*rt)
        else: v = 0
        out[i] = v
    return out

def length(data, targets):
    n = 0
    for off in targets:
        w = 0; o = off
        for _ in range(9000):
            if o + 2 > len(data): break
            c = struct.unpack_from('>H', data, o)[0]; op = c >> 11; k = bin(c >> 1 & 0x3FF).count('1'); tg = c & 1; o += 2
            if op in (0, 13): break
            if op in (2,3,4,5,6,7,8,9,10,11):
                if tg:
                    if op in (2,4,7,9): w += struct.unpack_from('>h', data, o)[0]
                    o += 2
                if op != 11: o += 2*k*(2 if op in (4,5) else 1)
            elif op == 1:
                if tg: w += struct.unpack_from('>h', data, o)[0]; o += 2
            elif op == 12: o += 2
            elif op == 14 and tg: o += 2
            elif op != 14: break
        n = max(n, w)
    return n

def rest(model, base=HI_TREE, count=26):
    return [struct.unpack_from('>i9f', model, base + j*0x2C)[:1] + struct.unpack_from('>9f', model, base + j*0x2C + 8) for j in range(count)]

def pose(data, slots, frame, lead, skeleton, scales={}, start=0):
    """World matrices. `skeleton`: rest() rows; slot s drives joint s, after the lead ones."""
    W = [None]*len(skeleton); stack = []; T = dict(slots)
    L = [play(data, T[i]*4, frame) if i in T else {} for i in range(lead)]
    for j, r in enumerate(skeleton):
        a = play(data, T[j+lead]*4, frame) if j+lead in T else {}
        t = list(r[1:4]); q = list(r[4:7]); s = scales.get(j, (1,1,1))
        for i in range(3):
            if i in a: q[i] = a[i]
            if i+4 in a: t[i] = a[i+4]
            t[i] *= s[i]
        m = rot_row(*q); m[3][:3] = t
        while stack and stack[-1][0] >= r[0] & 0xfff: stack.pop()
        if stack: W[j] = mul_row(W[stack[-1][1]], m)
        else:
            for l in reversed(L):
                x = rot_row(*(l.get(i, 0) for i in range(3))); x[3][:3] = [l.get(i+4, 0) for i in range(3)]; m = mul_row(x, m)
            W[j] = m
        stack.append((r[0] & 0xfff, j))
    return W
