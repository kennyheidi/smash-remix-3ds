"""Shantae's two moves that are not the Melee mod's: the forward smash, a wound-up lash of her ponytail, and the up tilt, her pillow
swung over her head. Both start from poses of the mod's and move her trunk, arms, hair and pillow by hand."""
import numpy as np

UPPER = range(2, 16)            # chest, both arms, neck and head
TAIL, TAILS, PROP = 25, 5, 30
KNOT = 8                        # the hair rides on her head


def pitch(a):
    """Forward is positive: up goes ahead."""
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def between(a, b):
    """The shortest turn from one direction to another."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), float(a @ b)
    if c < -0.9999:
        return pitch(np.pi)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def blend(a, b, w):
    u, _, vt = np.linalg.svd(a * (1 - w) + b * w)
    return u @ np.diag([1, 1, np.sign(np.linalg.det(u @ vt)) or 1]) @ vt


def at(t, *rows):
    """Smooth way through (time, value) rows."""
    ts = [r[0] for r in rows]
    i = max([k for k, x in enumerate(ts) if x <= t] or [0])
    if i + 1 >= len(rows):
        return float(rows[-1][1])
    f = (t - ts[i]) / (ts[i + 1] - ts[i])
    f = f * f * (3 - 2 * f)
    return float(rows[i][1] * (1 - f) + rows[i + 1][1] * f)


def lean(W, X, joints, pivot, turn):
    for j in joints:
        W[j], X[j] = turn @ W[j], pivot + turn @ (X[j] - pivot)


def lay_hair(W, X, start, angles, reach, weight):
    """Lays the ponytail out as a chain. Angles go from hanging down (0) over behind her (90) and up (180) to straight ahead (270)."""
    lengths = [float(np.linalg.norm(X[TAIL + k + 1] - X[TAIL + k])) for k in range(TAILS - 1)]
    place = X[TAIL].copy()
    for k in range(TAILS):
        a = np.radians(angles[k])
        want = np.array([0, -np.cos(a), -np.sin(a)])
        now = X[TAIL + min(k, TAILS - 2) + 1] - X[TAIL + min(k, TAILS - 2)] if k < TAILS - 1 else start
        if k < TAILS - 1:
            start = now
        turn = between(now, want)
        keep = X[TAIL + k].copy()
        if k:
            keep = keep * (1 - weight) + place * weight
        W[TAIL + k] = blend(W[TAIL + k], turn @ W[TAIL + k], weight)
        X[TAIL + k] = keep if k else X[TAIL]
        if k < TAILS - 1:
            place = place + want * lengths[k] * reach
    return


# The lash: she leans back and winds up, and throws all of it forward. Frame 20 is the hit, install_shantae.py: fsmash.
LASH_HIT = 20


def lash(t, W, X):
    back = np.radians(at(t, (0, 0), (9, -48), (16, -60), (19, 8), (22, 30), (29, 26), (44, 0)))
    pivot = X[2].copy()
    chain = [j for j in (*UPPER, *range(TAIL, TAIL + TAILS))]
    lean(W, X, chain, pivot, pitch(back))
    # Her head goes back further than her trunk, and snaps after it.
    nod = np.radians(at(t, (0, 0), (10, -14), (17, -20), (20, 24), (27, 16), (44, 0)))
    lean(W, X, [7, 8, *range(TAIL, TAIL + TAILS)], X[7].copy(), pitch(nod))
    # Arms: out behind her while she winds up, back again for balance as it flies.
    for shoulder in (4, 10):
        side = -1 if X[shoulder][0] < X[2][0] else 1
        w = at(t, (0, 0), (8, 1), (16, 1), (21, 1), (30, 1), (44, 0))
        a = np.radians(at(t, (0, 20), (9, 75), (16, 95), (20, 60), (30, 50), (44, 10)))
        point_arm(W, X, shoulder, np.array([side * .55, -np.cos(a), -np.sin(a)]), w)
    weight = at(t, (0, 0), (7, 1), (34, 1), (44, 0))
    if weight > 0:
        # Every link comes later than the one before: that is what makes it a whip.
        angles = [at(t - k * 0.55, (0, 25), (9, 60), (16, 62), (17.2, 105), (18.4, 200), (19.4, 268), (24, 276), (34, 330), (44, 380)) for k in range(TAILS)]
        reach = at(t, (0, 1), (12, 1), (17, 1.15), (20, 1.35), (24, 1.35), (31, 1.05), (44, 1))
        lay_hair(W, X, np.array([0, -1.0, 0]), angles, reach, weight)


def point_arm(W, X, shoulder, way, weight=1.0, bend=0.0):
    """Points an arm (shoulder, elbow, hand run on by one) along `way`."""
    way = way / np.linalg.norm(way)
    for a, b in ((shoulder, shoulder + 1), (shoulder + 1, shoulder + 2)):
        turn = blend(np.eye(3), between(X[b] - X[a], way), weight)
        lean(W, X, [j for j in range(a, shoulder + 3)], X[a].copy(), turn)


# The pillow: from the ground in front of her in one arc over her head to behind her.
def swing(t, W, X):
    a = np.radians(at(t, (0, 55), (4, 42), (6, 70), (9, 180), (12, 262), (16, 285), (28, 330)))      # 90 is ahead here, 180 up
    # She follows it with her trunk.
    lean(W, X, [*UPPER, *range(TAIL, TAIL + TAILS)], X[2].copy(), pitch(np.radians(at(t, (0, 0), (4, 20), (8, -4), (12, -22), (17, -18), (28, 0)))))
    way = np.array([0, -np.cos(a), np.sin(a)])
    w = at(t, (0, 0.6), (3, 1), (18, 1), (28, 0))
    for shoulder in (4, 10):
        side = X[shoulder][0] - X[2][0]
        point_arm(W, X, shoulder, way + np.array([-side / 260, 0, 0]), w)
    y = way
    x = np.array([1.0, 0, 0])
    W[PROP] = np.stack([x, y, np.cross(x, y)], 1)
    X[PROP] = X[12] + y * 12


MODS = {'lash': lash, 'swing': swing}


def shape(name, t, pose):
    W, X = [w.copy() for w in pose[0]], [x.copy() for x in pose[1]]
    MODS[name](t, W, X)
    return (W, X, *pose[2:])
