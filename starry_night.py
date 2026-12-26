# starry_night.py : Van Gogh's painting, rebuilt with text and maths
# setup:  pip install numpy pillow pygments   (and install ffmpeg)
# run:    python starry_night.py            makes starry_night.mp4
#         python starry_night.py 21         saves one frame at 21 seconds
import inspect
import subprocess
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Token

# ---- settings ----
SECONDS, FPS, STEP = 28, 30, 3.1
SHINE = 1.4                     # 0 is matte, 1.5 is very bright
HANDLE = ""                     # put your Instagram name here
CAPTION = '> "The Starry Night", Vincent van Gogh, 1889'
FONTS = ["DejaVuSansMono-Bold.ttf", "consolab.ttf", "Menlo.ttc",
         "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"]

# ---- the canvas: 90 x 70 characters, each one 3 x 4 colour dots ----
VW, VH, HEAD, ART, BAR = 1080, 1920, 146, 1120, 62
PX, CW, CH = 4, 12, 16
W, HT = VW // PX, ART // PX
ROWS, COLS = ART // CH, VW // CW
UNIT = 1000 / W                 # the picture is 1000 units wide
V, U = (np.mgrid[0:HT, 0:W].astype(np.float32) + 0.5) * UNIT
rng = np.random.default_rng(1889)
DUST = rng.random((HT, W), np.float32)
SEED = rng.random((ROWS, COLS), np.float32)
ALL = np.s_[0:HT, 0:W]
COL = np.zeros((HT, W, 3), np.float32)
BASE = np.zeros((HT, W), np.float32)
FLASH = np.zeros((HT, W), np.float32)   # how freshly painted a dot is
TXT = np.zeros((ROWS, COLS), int)
YI, XI = np.mgrid[0:HT, 0:W]
RAYS = np.zeros((HT, W), np.float32)
T = 0.0


# ---- small tools ----
def ease(k):
    k = np.clip(k, 0, 1)
    return k * k * (3 - 2 * k)


CHARS = " .,:;'-=~+*oO0@%#8&|/\\()<>^vxsS"
IDS = {}


def paint(mask, ink, chars, light=1.0, at=ALL, solid=0.45):
    """Colour the dots under the mask and drop characters on top."""
    mask = np.asarray(mask, np.float32)
    tone = np.asarray(ink, np.float32) * np.asarray(light)[..., None]
    COL[at] += (tone - COL[at]) * mask[..., None]
    BASE[at] += (solid - BASE[at]) * mask
    rows, cols = at
    cell = np.s_[rows.start // 4:rows.stop // 4,
                 cols.start // 3:cols.stop // 3]
    if chars not in IDS:
        IDS[chars] = np.array([CHARS.index(c) for c in chars])
    pick = IDS[chars][(SEED[cell] * len(chars)).astype(int)]
    on = mask[2::4, 1::3] > 0.5
    TXT[cell][on] = pick[on]


def near(x, y, rx, ry):
    """The small window of the canvas around one shape."""
    x0, x1 = (x - rx) / UNIT, (x + rx) / UNIT
    y0, y1 = (y - ry) / UNIT, (y + ry) / UNIT
    return np.s_[max(0, int(y0) // 4 * 4):min(HT, int(y1) // 4 * 4 + 4),
                 max(0, int(x0) // 3 * 3):min(W, int(x1) // 3 * 3 + 3)]


def curve(pts, closed=True):
    """A smooth line through a list of points."""
    p = np.array(pts, float)
    p = np.vstack([p[-1], p, p[:2]] if closed else [p[0], p, p[-1]])
    s = np.linspace(0, 1, 9)[:-1, None]
    out = [0.5 * (2 * b + (c - a) * s + (2 * a - 5 * b + 4 * c - d) * s**2
                  + (3 * b - a - 3 * c + d) * s**3)
           for a, b, c, d in zip(p, p[1:], p[2:], p[3:])]
    return np.vstack(out + [p[-2:-1]])


def draw(pts, width=0):
    """A soft mask: a filled shape, or a line when width is set."""
    im = Image.new("L", (W * 4, HT * 4))
    xy = [tuple(q) for q in np.asarray(pts) * 4 / UNIT]
    if width:
        size = max(1, round(width * 4 / UNIT))
        ImageDraw.Draw(im).line(xy, 255, size, joint="curve")
    else:
        ImageDraw.Draw(im).polygon(xy, 255)
    return np.asarray(im.resize((W, HT), Image.BOX), np.float32) / 255


def oval(x, y, a, b, turn=0):
    k = np.linspace(0, 2 * np.pi, 40)
    c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
    p, q = a * np.cos(k), b * np.sin(k)
    return np.stack([x + p * c - q * s, y + p * s + q * c], 1)


# ---- the wind: which way every brush stroke points ----
BIG, SMALL, MOON = (455, 335), (668, 398), (872, 150)
STARS = [(318, 78, 34), (402, 168, 25), (540, 92, 30), (668, 60, 24),
         (742, 212, 30), (318, 520, 50), (62, 92, 32), (52, 322, 30),
         (92, 498, 26), (598, 196, 20), (946, 372, 26)]
RIBBON = curve([(-40, 372), (90, 398), (215, 372), (318, 282), (420, 226),
                (530, 250), (578, 330), (640, 316), (738, 352), (800, 420),
                (900, 432), (1040, 400)], False)
MIST = curve([(-40, 640), (140, 622), (330, 628), (520, 590), (690, 530),
              (850, 500), (1040, 452)], False)
RIDGE = curve([(-40, 742), (120, 716), (300, 706), (450, 690), (590, 640),
               (720, 584), (840, 572), (930, 536), (1040, 500)], False)


def follow(line, reach):
    """How close each dot is to a line, and the line's direction."""
    best, dx, dy = np.full((HT, W), 1e9), np.zeros((HT, W)), 0
    dy = dx.copy()
    for a, b in zip(line, line[1:]):
        d = np.hypot(U - a[0], V - a[1])
        hit = d < best
        best[hit] = d[hit]
        way = (b - a) / (np.hypot(*(b - a)) + 1e-6)
        dx[hit], dy[hit] = way
    return np.exp(-(best / reach) ** 2), dx, dy


def around(x, y, reach, pull=0.0):
    """Wind turning round a point, drawn inwards by pull."""
    dx, dy = U - x, V - y
    d = np.hypot(dx, dy) + 1
    k = np.exp(-(d / reach) ** 2)
    return k, (-dy - pull * dx) / d, (dx - pull * dy) / d, d


def make_wind():
    fx = np.ones((HT, W)) * 0.5
    fy = 0.22 * np.sin(U / 120 + V / 90) - 0.05
    pulls = [follow(RIBBON, 45), follow(MIST, 60)]
    pulls += [around(*BIG, 105, 0.25)[:3], around(*SMALL, 62, 0.25)[:3]]
    pulls += [around(*MOON, 125)[:3]]
    pulls += [around(x, y, r * 2)[:3] for x, y, r in STARS]
    for n, (k, dx, dy) in enumerate(pulls):
        k = k * (2 if n < 2 else 5)
        fx, fy = fx + k * dx, fy + k * dy
    return np.arctan2(fy, fx)


WIND = make_wind()
RIDGE_Y = np.interp(U[0], RIDGE[:, 0], RIDGE[:, 1])[None, :]
SKY = V < RIDGE_Y + 4


class Strokes:
    """Thousands of short brush marks that follow a direction map."""

    def __init__(self, mask, way, colour, count, length, extra, thick=2):
        ys, xs = np.nonzero(mask)
        pick = rng.integers(len(ys), size=count)
        x, y = xs[pick] + rng.random(count), ys[pick] + rng.random(count)
        self.ink = np.clip(colour(x * UNIT, y * UNIT), 0, 255)
        self.ink *= rng.uniform(0.82, 1.16, (count, 1))
        self.when = rng.random(count).astype(np.float32)
        spots = []
        for s in range(length):
            xi = np.clip(x.astype(int), 0, W - 1)
            yi = np.clip(y.astype(int), 0, HT - 1)
            for ox in range(thick):
                for oy in range(thick):
                    spots.append((np.arange(count), yi + oy, xi + ox,
                                  np.full(count, s)))
            x = x + np.cos(way[yi, xi])
            y = y + np.sin(way[yi, xi])
        n, yy, xx, s = np.concatenate(spots, 1)
        good = (yy < HT) & (xx < W)
        n, yy, xx, s = n[good], yy[good], xx[good], s[good]
        good = mask[yy, xx]
        order = np.argsort(n[good], kind="stable")
        n, yy, xx, s = (q[good][order] for q in (n, yy, xx, s))
        self.id, self.s = np.zeros((HT, W), int), np.zeros((HT, W))
        self.on = np.zeros((HT, W), bool)
        self.id[yy, xx], self.s[yy, xx], self.on[yy, xx] = n, s, True
        self.colour = self.ink[self.id].astype(np.float32)
        self.count, self.length = count, length
        self.dx, self.dy = np.cos(way), np.sin(way)
        turn = np.round(way[2::4, 1::3] / (np.pi / 4)).astype(int) % 4
        self.char = np.array([CHARS.index(c) for c in "-\\|/"])[turn]
        other = np.array([CHARS.index(c) for c in extra])
        mixed = SEED < 0.55
        self.char[mixed] = other[(SEED / 0.55 * len(extra)).astype(int)
                                 .clip(0, len(extra) - 1)][mixed]

    def paint(self, t, span, flow=2.5, solid=0.62, drift=0.0):
        born = self.when[self.id] * span + self.s / self.length * 0.35
        here = self.on & (born < t)
        k = self.s / self.length * 6.28 + self.when[self.id] * 40
        light = 0.95 + 0.27 * np.sin(k - T * flow)
        tone = self.colour
        if drift:  # two copies slide with the wind and swap places
            a = (T * 0.4) % 1
            one, two = self.slide(a * drift), self.slide(
                (a + 0.5) % 1 * drift)
            w = 1 - abs(2 * a - 1)
            tone = one * w + two * (1 - w)
        COL[here] = (tone * light[..., None])[here]
        BASE[here] = solid
        FLASH[here] = np.exp(-(t - born) * 2.6)[here]
        on = here[2::4, 1::3]
        TXT[on] = self.char[on]

    def slide(self, far):
        far = far - 4
        y = np.clip(YI - self.dy * far + 0.5, 0, HT - 1).astype(int)
        x = np.clip(XI - self.dx * far + 0.5, 0, W - 1).astype(int)
        return np.where(self.on[y, x][..., None], self.colour[y, x],
                        self.colour)

    def spin(self, home, now, r, angle, t, span, size=1.0, solid=0.8):
        """Turn a round piece of the painting, and put it at now."""
        at = near(*now, r * size, r * size)
        dx, dy = (U[at] - now[0]) / size, (V[at] - now[1]) / size
        c, q = np.cos(angle), np.sin(angle)
        x = (home[0] + dx * c + dy * q) / UNIT
        y = (home[1] - dx * q + dy * c) / UNIT
        ok = (np.hypot(dx, dy) < r) & (x >= 0) & (y >= 0) & (x < W)
        x = np.clip(x, 0, W - 1).astype(int)
        y = np.clip(y, 0, HT - 1).astype(int)
        mark = self.id[y, x]
        born = self.when[mark] * span + self.s[y, x] / self.length * 0.35
        ok = ok & self.on[y, x] & (born < t) & SKY[at]
        k = self.s[y, x] / self.length * 6.28 + self.when[mark] * 40
        light = 1 + 0.24 * np.sin(k - T * 3)
        COL[at][ok] = (self.colour[y, x] * light[..., None])[ok]
        BASE[at][ok] = solid
        FLASH[at][ok] = np.exp(-(t - born) * 2.6)[ok]
        cell = np.s_[at[0].start // 4:at[0].stop // 4,
                     at[1].start // 3:at[1].stop // 3]
        on = ok[2::4, 1::3]
        TXT[cell][on] = self.char[np.minimum(y // 4, ROWS - 1),
                                  x // 3][2::4, 1::3][on]


def blend(stops, k):
    """Pick colours along a list of colour stops."""
    at = np.linspace(0, 1, len(stops))
    return np.stack([np.interp(k, at, [s[c] for s in stops])
                     for c in range(3)], -1)


def lookup(field, x, y):
    return field[np.clip((y / UNIT).astype(int), 0, HT - 1),
                 np.clip((x / UNIT).astype(int), 0, W - 1)]


# ---- colours of each part ----
BLUES = [(4, 16, 104), (8, 40, 176), (18, 78, 236), (62, 142, 255)]
FOAM = [(8, 44, 190), (34, 110, 250), (150, 206, 255), (255, 252, 230)]
GLOW = [(255, 252, 214), (255, 226, 60), (255, 200, 20), (214, 214, 70),
        (40, 120, 230)]


def night_ink(x, y):
    k = 0.42 + 0.26 * np.sin(x / 70 + y / 38) + 0.12 * np.sin(y / 17)
    return blend(BLUES, k + rng.normal(0, 0.16, len(x)) + y / 4000)


def spiral(x, y, reach):
    dx, dy = U - x, V - y
    d = np.hypot(dx, dy)
    arm = 0.5 + 0.5 * np.cos(np.arctan2(dy, dx) * 1 - d / 13)
    return arm * (d < reach) * 0.95, d < reach


ARM1, IN1 = spiral(*BIG, 112)
ARM2, IN2 = spiral(*SMALL, 64)
RIB, MIS = follow(RIBBON, 34)[0], follow(MIST, 30)[0]
FOAMY = np.maximum.reduce([ARM1, ARM2, RIB * ~IN1 * ~IN2, MIS * 0.95])


def wind_ink(x, y):
    ink = blend(FOAM, lookup(FOAMY, x, y) + rng.normal(0, 0.14, len(x)))
    gold = rng.random(len(x)) < 0.07
    ink[gold] = (255, 214, 60)
    return ink


def star_ink(x, y):
    best = np.full(len(x), 9.0)
    for sx, sy, r in STARS:
        best = np.minimum(best, np.hypot(x - sx, y - sy) / r / 1.75)
    ring = 0.07 * np.sin(best * 22)
    return blend(GLOW, best + ring + rng.normal(0, 0.05, len(x)))


def moon_ink(x, y):
    d = np.hypot(x - MOON[0], y - MOON[1]) / 122
    return blend([(255, 232, 80), (255, 214, 40), (248, 200, 40),
                  (200, 208, 80), (50, 126, 226)],
                 d + 0.05 * np.sin(d * 26) + rng.normal(0, 0.05, len(x)))


def hill_ink(x, y):
    deep = y - np.interp(x, RIDGE[:, 0], RIDGE[:, 1])
    k = 0.42 + 0.34 * np.sin(deep / 9 + x / 60)
    ink = blend([(6, 20, 96), (14, 54, 172), (40, 104, 226),
                 (124, 184, 246)], k + rng.normal(0, 0.14, len(x)))
    ink[deep < 9] = (4, 12, 66)
    return ink


def grove_ink(x, y):
    k = 0.45 + 0.2 * np.sin(x / 31 + y / 13)
    for bx, by, br in BUSH:
        d = np.hypot(x - bx, (y - by) * 1.3) / br
        k = np.where(d < 1, 0.72 - 0.62 * d + (by - y) / 160, k)
    return blend([(4, 38, 34), (10, 84, 58), (34, 140, 76),
                  (150, 206, 92)], k + rng.normal(0, 0.15, len(x)))


def cypress_ink(x, y):
    k = 0.36 + 0.3 * np.sin(x / 7 + 2.2 * np.sin(y / 46))
    return blend([(4, 34, 14), (12, 88, 34), (40, 158, 54),
                  (166, 222, 84)], k + rng.normal(0, 0.15, len(x)))


# ---- the shapes ----
def near_stars(scale):
    return np.any([np.hypot(U - x, V - y) < r * scale
                   for x, y, r in STARS], 0)


DISC = np.hypot(U - MOON[0], V - MOON[1])
CRESCENT = (DISC < 54) & (np.hypot(U - MOON[0] + 26, V - MOON[1] + 6) > 46)
GROVE = V > 838 + 16 * np.abs(np.sin(U / 34)) - U * 0.05
CYPRESS = draw(curve([(188, 48), (204, 150), (232, 260), (236, 350),
                      (262, 430), (280, 400), (292, 500), (300, 640),
                      (322, 780), (330, 900), (352, 1050), (28, 1050),
                      (52, 900), (62, 770), (92, 640), (100, 520),
                      (132, 420), (138, 300), (164, 190)])) > 0.5
FLAME = -np.pi / 2 + 0.5 * np.sin(V / 48 + U / 40) + (U - 190) / 900
SLOPE = np.gradient(RIDGE_Y[0], UNIT)[None, :]
ROLL = np.arctan(SLOPE + 0.35 * np.sin(U / 46 + V / 24))
BUSH = [(rng.uniform(280, 1000), rng.uniform(850, 1040),
         rng.uniform(20, 46)) for _ in range(46)]
CURL = 0.35 * np.sin(U / 38 + V / 17)
for bx, by, br in BUSH:
    inside = np.hypot(U - bx, (V - by) * 1.3) < br
    CURL[inside] = np.arctan2(U - bx, by - V)[inside]

NIGHT = Strokes(SKY, WIND, night_ink, 9000, 15, "~=+~")
GUSTS = Strokes(SKY & (IN1 | IN2 | (RIB > 0.25) | (MIS > 0.25)), WIND,
                wind_ink, 4200, 14, "~S8=")
LIGHTS = Strokes(near_stars(1.75) & SKY, WIND, star_ink, 3000, 7, "*+@0")
MOONLIGHT = Strokes(DISC < 122, WIND, moon_ink, 1700, 10, "o0%*")
HILLS = Strokes(~SKY, ROLL, hill_ink, 4800, 13, "^~=<")
TREES = Strokes(GROVE, CURL, grove_ink, 3600, 8, "&%o8")
FLAMES = Strokes(CYPRESS, FLAME, cypress_ink, 3800, 17, "()S#")
LAYERS = [NIGHT, GUSTS, LIGHTS, MOONLIGHT, HILLS, TREES, FLAMES]
HOMES = [(392, 812, 50, 34, 26), (452, 830, 54, 38, 22),
         (600, 826, 46, 34, 26), (650, 806, 52, 36, 30),
         (706, 834, 60, 38, 24), (768, 810, 46, 34, 26),
         (822, 828, 56, 40, 28), (890, 806, 50, 36, 24),
         (944, 832, 60, 40, 26), (560, 850, 44, 30, 20),
         (420, 860, 50, 32, 22), (670, 862, 54, 32, 24),
         (800, 866, 50, 30, 22), (900, 866, 52, 32, 24)]
WALLS = [(74, 104, 140), (104, 128, 138), (52, 78, 122), (128, 132, 112)]
ROOFS = [(36, 50, 96), (120, 70, 56), (60, 82, 110), (78, 60, 80)]


def make_village():
    """Walls, roofs and windows, as small painted patches."""
    out = []

    def add(pts, ink, lamp=False):
        pts = np.array(pts, float)
        m = np.maximum(draw(pts), draw(np.vstack([pts, pts[:1]]), 1))
        rim = draw(np.vstack([pts, pts[:1]]), 4)
        y, x = np.nonzero(np.maximum(m, rim))
        at = np.s_[y.min() // 4 * 4:y.max() // 4 * 4 + 4,
                   x.min() // 3 * 3:x.max() // 3 * 3 + 3]
        out.append((m[at], rim[at] * (not lamp), at, ink, lamp))

    def box(x, y, w, h):
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]

    def church():
        add(box(498, 792, 76, 52), (92, 116, 138))
        add([(490, 794), (506, 764), (570, 764), (582, 794)], ROOFS[2])
        add(box(508, 728, 26, 116), (112, 136, 150))
        add([(504, 730), (521, 606), (538, 730)], (46, 62, 108))
        add(box(516, 748, 10, 16), (255, 206, 84), True)
        add(box(548, 808, 12, 16), (255, 206, 84), True)

    church()
    for n, (x, y, w, h, top) in enumerate(HOMES):
        add(box(x, y, w, h), WALLS[n % 4])
        add([(x - 5, y + 1), (x + w * 0.25, y - top),
             (x + w * 0.8, y - top), (x + w + 5, y + 1)], ROOFS[n % 4])
        add(box(x + w * 0.2, y + 11, 11, 13), (255, 206, 84), True)
        if n % 3:
            add(box(x + w * 0.62, y + 11, 11, 13), (250, 176, 60), True)
    return out


VILLAGE = make_village()


# ---- seven steps, typed out on screen as they paint ----
def night(t):
    # thousands of blue strokes, each one bending with the wind
    paint(SKY * (DUST < t / 1.5), (6, 24, 120), ".,:")
    NIGHT.paint(t, 2.2, drift=8)


def wind(t):
    # two great spirals roll across the sky like waves
    GUSTS.paint(t, 2.0, flow=3.4, solid=0.7, drift=9)
    GUSTS.spin(BIG, BIG, 108, T * 0.5, t, 2.0)
    GUSTS.spin(SMALL, SMALL, 60, T * 0.75, t, 2.0)


def stars(t):
    # eleven stars fly in on a curve, then never stop turning
    for n, (x, y, r) in enumerate(STARS):
        k = ease((t - n * 0.09) / 1.7)
        if k == 0:
            continue
        far, a = (1 - k) * 380, n * 2.4 + 5 * (1 - k)
        now = (np.clip(x + far * np.cos(a) + 3 * np.sin(T + n), 9, 990),
               np.clip(y + far * np.sin(a) + 3 * np.cos(T + n), 9, 990))
        size = (0.35 + 0.65 * k) * (1 + 0.09 * np.sin(T * 2.6 + n * 2))
        turn = T * (1.1 + n % 3 * 0.3)
        LIGHTS.spin((x, y), now, r * 1.7, turn, 9, 1, size, solid=0.9)
        at = near(*now, r * 3, r * 3)
        dx, dy = abs(U[at] - now[0]), abs(V[at] - now[1])
        d = np.hypot(dx, dy)
        paint(d < r * 0.36 * size, (255, 254, 232), "@", at=at, solid=1.2)
        beam = np.exp(-dy / 3 - dx / r) + np.exp(-dx / 3 - dy / r)
        RAYS[at] += beam * (0.65 + 0.35 * np.sin(T * 3 + n * 1.7))


def moon(t):
    # the moon keeps its halo turning, even while it sleeps
    MOONLIGHT.spin(MOON, MOON, 121, T * 0.35, t, 1.4, solid=0.9)
    rise = CRESCENT * (DUST < (t - 0.8) / 0.9)
    warm = 1 + 0.05 * np.sin(T * 1.7 + V / 14)
    paint(rise, (255, 122, 10), "0@", warm, solid=0.8)
    haze = np.exp(-(DISC / 95) ** 2) * ease(t / 1.5)
    COL[:] += (haze * ~CRESCENT)[..., None] * (20, 12, 0)


def hills(t):
    # blue hills lean in, then the dark olive trees
    HILLS.paint(t, 1.5, flow=1.6, drift=5)
    TREES.paint(t - 1.0, 1.2, flow=1.6)


def village(t):
    # a sleeping village, with a lamp in every window
    for n, (wall, rim, at, ink, lamp) in enumerate(VILLAGE):
        k = ease((t - n * 0.034) / 0.4)
        light = 0.85 + 0.3 * DUST[at]
        fresh = np.exp(-max(0, t - n * 0.034) * 1.8) * wall * (k > 0)
        FLASH[at] = np.maximum(FLASH[at] * (1 - wall * k), fresh)
        if lamp:
            light = 0.95 + 0.12 * np.sin(T * 2.6 + n * 2.3)
        paint(wall * k, ink, "0" if lamp else "=#", light, at,
              solid=1.6 if lamp else 1.15)
        paint(rim * k * 0.85, (12, 18, 44), "|", at=at, solid=0.6)


def cypress(t):
    # last, the cypress climbs from the ground like a flame
    climb = 1060 - ease(t / 2) * 1060 + DUST * 60
    paint(CYPRESS * (V > climb), (4, 34, 16), "|/")
    keep, FLAMES.on = FLAMES.on, FLAMES.on & (V > climb)
    FLAMES.paint(t + 9, 1, flow=3.2, solid=0.8, drift=9)
    FLAMES.on = keep
    edge = np.exp(-np.clip(V - climb, 0, 999) / 70) * (t < 2.4)
    FLASH[:] = np.where(CYPRESS & (V > climb), edge, FLASH)


STEPS = [night, wind, stars, moon, hills, village, cypress]


# ---- from colours to characters ----
def font(size):
    for name in FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    raise SystemExit("Add a monospace font file to FONTS")


def make_glyphs():
    out = []
    for ch in CHARS:
        im = Image.new("L", (CW, CH))
        ImageDraw.Draw(im).text((CW / 2, CH / 2), ch, 255, font(17),
                                anchor="mm")
        out.append(np.asarray(im, np.float32) / 255)
    return np.array(out)


GLYPHS = make_glyphs()


def climb_line(t):
    """Where the top of the growing cypress is right now."""
    return 1060 - ease((t - 6 * STEP) / 2) * 1060


def picture(t):
    global T
    T = t
    COL[:], BASE[:], TXT[:] = (6, 9, 20), 0.45, 0
    FLASH[:], RAYS[:] = 0, 0
    for n, step in enumerate(STEPS):
        if t >= n * STEP:
            step(t - n * STEP)
    # SHINE: only yellow and white areas are lifted, blues stay deep
    warm = COL[..., 0] * 0.6 + COL[..., 1] * 0.4
    lit = ease((warm - 105) / 95) * (1 - 0.8 * CRESCENT)
    wave = np.sin(U / 38 + V / 55 - t * 2.4) ** 8
    COL[:] *= (1 + lit * (0.1 + 0.2 * wave) * SHINE)[..., None]
    gold = ease((COL[..., 0] - COL[..., 2] - 50) / 90) * lit
    COL[..., 2] *= 1 - 0.5 * gold
    COL[..., 0] *= 1 + 0.12 * gold
    COL[..., 1] *= 1 - 0.1 * gold
    np.clip(COL, 0, 255, COL)
    glint = RAYS * SKY * (~CYPRESS | (V < climb_line(t)))
    rich = COL ** 2 / 255 * gold[..., None]
    ice = (lit * (1 - gold) * (BASE < 1.1))[..., None]
    rich += ice * (10, 62, 190)   # white glows blue, gold glows gold
    rich += glint[..., None] * (255, 236, 150)
    small = Image.fromarray(np.clip(rich, 0, 255).astype(np.uint8))
    soft = Image.fromarray(np.clip(COL * 1.25 - 90, 0, 255)
                           .astype(np.uint8))
    soft = soft.filter(ImageFilter.GaussianBlur(3.5))
    halo = np.asarray(soft.resize((VW, ART), Image.BILINEAR),
                      np.float32) * 0.3
    for reach, power in ((1.2, 0.3), (5, 0.42), (11, 0.3)):
        blur = small.filter(ImageFilter.GaussianBlur(reach))
        halo += np.asarray(blur.resize((VW, ART), Image.BILINEAR),
                           np.float32) * power * SHINE
    # the characters: brighter than the paint, white hot when new
    beat = np.sin(t * (1.1 + SEED * 1.4) + SEED[::-1] * 40)
    twinkle = np.clip(beat, 0, 1) ** 14 * (TXT > 0)
    fresh = FLASH[2::4, 1::3]
    hot = np.clip(fresh + twinkle * 0.7, 0, 1)
    wide = hot.repeat(CH, 0).repeat(CW, 1)[..., None]
    ink = GLYPHS[TXT].transpose(0, 2, 1, 3).reshape(ART, VW, 1)
    fill = BASE * 0.72 + gold * 0.12 * SHINE - lit * 0.08
    paint_up = COL.repeat(PX, 0).repeat(PX, 1)
    letters = paint_up * 1.45 + (14, 26, 44)
    letters = np.minimum(letters, 255).astype(np.float32)
    letters += (np.array((255, 248, 214), np.float32) - letters) * wide
    fill = fill.repeat(PX, 0).repeat(PX, 1)[..., None]
    cool = (1 - ice * (0.36, 0.14, -0.14)).astype(np.float32)
    cool = cool.repeat(PX, 0).repeat(PX, 1)
    out = paint_up * cool * fill * (1 - 0.5 * wide)
    out += (letters - out) * ink
    spark = Image.fromarray((hot * 255).astype(np.uint8))
    spark = spark.resize((W, HT), Image.BILINEAR)
    spark = spark.filter(ImageFilter.GaussianBlur(2.5))
    spark = np.asarray(spark.resize((VW, ART), Image.BILINEAR), np.float32)
    halo = halo * 0.8 + spark[..., None] * (0.16, 0.17, 0.15)
    inner = np.maximum(lit * 0.8, CRESCENT * 0.9)
    halo *= (1 - inner).repeat(PX, 0).repeat(PX, 1)[..., None]
    halo += np.asarray(
        small.resize((VW, ART), Image.BILINEAR), np.float32) * 0.12
    out += halo * (1 - np.clip(out, 0, 255) / 300)
    return np.clip(out, 0, 255).astype(np.uint8)


# ---- the screen around it ----
INKS = [(Token.Comment, (112, 128, 160)), (Token.Keyword, (240, 122, 128)),
        (Token.Operator.Word, (240, 122, 128)),
        (Token.Name.Function, (130, 190, 245)),
        (Token.Name.Builtin, (130, 190, 245)),
        (Token.Literal.String, (166, 210, 130)),
        (Token.Literal.Number, (250, 196, 92)),
        (Token.Operator, (190, 176, 150))]
CODE = [(inspect.getsource(s).rstrip("\n"), inspect.getsourcelines(s)[1])
        for s in STEPS]
AMBER, DIM = (250, 200, 84), (104, 118, 152)
PALE = (255, 240, 180)


def code_panel(d, t, n):
    text, first = CODE[n]
    f, x0, y0, gap = font(20), 86, HEAD + ART + BAR + 18, 30
    step = f.getlength("0")
    left = int(len(text) * min(1, (t - n * STEP) / (STEP - 0.5)))
    row = col = 0
    d.text((24, y0), f"{first:3}", (62, 74, 104), f)
    for kind, bit in lex(text, PythonLexer()):
        ink = next((c for k, c in INKS if kind in k), (236, 226, 204))
        bit, left = bit[:left], left - min(left, len(bit))
        for i, piece in enumerate(bit.split("\n")):
            if i:
                row, col = row + 1, 0
                if row <= text.count("\n"):
                    d.text((24, y0 + row * gap), f"{first + row:3}",
                           (62, 74, 104), f)
            d.text((x0 + col * step, y0 + row * gap), piece, ink, f)
            col += len(piece)
        if left <= 0:
            break
    if t * 2 % 1 < 0.6 or t < (n + 1) * STEP - 0.5:
        row = min(row, text.count("\n"))
        x, y = x0 + col * step + 2, y0 + row * gap
        d.rectangle((x, y, x + 10, y + 24), AMBER)


def frame(t):
    out = np.full((VH, VW, 3), (7, 10, 20), np.uint8)
    out[HEAD:HEAD + ART] = picture(t)
    im = Image.fromarray(out)
    d, big, f = ImageDraw.Draw(im), font(26), font(20)
    n = min(int(t / STEP), len(STEPS) - 1)
    d.text((24, 40), "~/art $", (132, 208, 142), big)
    d.text((24 + big.getlength("~/art $ "), 40), "python starry_night.py",
           (244, 236, 216), big)
    d.text((VW - 24, 44), HANDLE or f"t {t:05.2f}s", DIM, f, anchor="ra")
    end = t - len(STEPS) * STEP
    if end > 0:
        d.text((24, 92), CAPTION[:int(end * 18)], AMBER, big)
    else:
        done = sum(layer.count * min(1, max(0, t - i * STEP) / 2.2)
                   for i, layer in zip((0, 1, 2, 3, 4, 4, 6), LAYERS))
        d.text((24, 94), f"brush strokes {int(done):05}   "
               f"stars {min(11, max(0, int((t - 2 * STEP) * 8))):02}/11",
               DIM, f)
    y = HEAD + ART + BAR // 2
    d.text((24, y), "starry_night.py", (244, 236, 216), f, anchor="lm")
    d.line((24, y + 20, 24 + f.getlength("starry_night.py"), y + 20), AMBER, 2)
    d.line((0, y + BAR // 2, VW, y + BAR // 2), (28, 36, 58), 1)
    d.text((VW - 226, y), f"step {n + 1}/7  {STEPS[n].__name__}()", DIM,
           f, anchor="rm")
    for i in range(7):
        ink = (32, 40, 62) if i > n else PALE if i == n else AMBER
        d.rectangle((VW - 208 + i * 27, y - 9, VW - 190 + i * 27, y + 9),
                    ink)
    code_panel(d, t, n)
    return im


def raw(n):
    return frame(n / FPS).tobytes()


def main():
    if len(sys.argv) > 1:
        frame(float(sys.argv[1])).save(f"starry_{sys.argv[1]}.png")
        return
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo",
           "-pix_fmt", "rgb24", "-s", f"{VW}x{VH}", "-r", str(FPS),
           "-i", "-", "-c:v", "libx264", "-crf", "20", "-preset",
           "veryfast", "-pix_fmt", "yuv420p", "-movflags",
           "+faststart", "starry_night.mp4"]
    pipe = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with Pool() as pool:
        for data in pool.imap(raw, range(SECONDS * FPS), 4):
            pipe.stdin.write(data)
    pipe.stdin.close()
    if pipe.wait():
        raise SystemExit("ffmpeg could not write the video")


if __name__ == "__main__":
    main()
