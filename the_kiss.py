# the_kiss.py : Gustav Klimt's painting, rebuilt with text and maths
# setup:  pip install numpy pillow pygments   (and install ffmpeg)
# run:    python the_kiss.py            makes the_kiss.mp4
#         python the_kiss.py 21         saves one frame at 21 seconds
import inspect
import subprocess
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Token

# ---- settings ----
SECONDS, FPS, STEP = 28, 30, 3.1
HANDLE = ""                     # put your Instagram name here
CAPTION = '> "The Kiss", Gustav Klimt, 1908'
FONTS = ["DejaVuSansMono-Bold.ttf", "consolab.ttf", "Menlo.ttc",
         "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"]

# ---- the canvas: 135 x 93 characters, each one 2 x 3 colour dots ----
VW, VH, HEAD, ART, BAR = 1080, 1920, 146, 1116, 62
PX, CW, CH = 4, 8, 12
W, HT = VW // PX, ART // PX
ROWS, COLS = ART // CH, VW // CW
UNIT = 1000 / W                 # the picture is 1000 units wide
V, U = (np.mgrid[0:HT, 0:W].astype(np.float32) + 0.5) * UNIT
rng = np.random.default_rng(1908)
DUST = rng.random((HT, W), np.float32)
SEED = rng.random((ROWS, COLS), np.float32)
ALL = np.s_[0:HT, 0:W]
COL = np.zeros((HT, W, 3), np.float32)
BASE = np.zeros((HT, W), np.float32)
TXT = np.zeros((ROWS, COLS), int)
T = 0.0

GOLD, PALE, OCHRE = (226, 172, 52), (255, 236, 160), (186, 128, 34)
SKIN, TAN = (250, 216, 188), (206, 148, 104)
BLACK, WHITE, SILVER = (16, 13, 12), (240, 232, 210), (138, 140, 146)
RED, PINK, VIOLET = (232, 74, 48), (238, 130, 170), (164, 88, 206)
BLUE, LEAF, COPPER = (70, 104, 226), (74, 150, 62), (196, 88, 34)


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
    cell = np.s_[rows.start // 3:rows.stop // 3,
                 cols.start // 2:cols.stop // 2]
    if chars not in IDS:
        IDS[chars] = np.array([CHARS.index(c) for c in chars])
    pick = IDS[chars][(SEED[cell] * len(chars)).astype(int)]
    on = mask[1::3, ::2] > 0.5
    TXT[cell][on] = pick[on]


def near(x, y, rx, ry):
    """The small window of the canvas around one shape."""
    x0, x1 = (x - rx) / UNIT, (x + rx) / UNIT
    y0, y1 = (y - ry) / UNIT, (y + ry) / UNIT
    return np.s_[max(0, int(y0) // 3 * 3):min(HT, int(y1) // 3 * 3 + 3),
                 max(0, int(x0) // 2 * 2):min(W, int(x1) // 2 * 2 + 2)]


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


# ---- the big shapes ----
BELL_LINE = curve([(420, 48), (530, 20), (664, 42), (752, 150), (762, 300),
                   (766, 480), (794, 640), (806, 742), (720, 780),
                   (600, 804), (440, 824), (310, 818), (268, 700),
                   (258, 480), (268, 300), (322, 140)])
BELL = draw(BELL_LINE)
BELL_EDGE = draw(BELL_LINE, 9)
ROBE = draw(curve([(395, 205), (470, 240), (505, 310), (518, 430),
                   (538, 610), (566, 796), (440, 811), (322, 805),
                   (284, 690), (276, 480), (286, 320), (332, 240)]))
DRESS = draw(curve([(500, 310), (600, 290), (684, 318), (708, 470),
                    (746, 640), (772, 738), (690, 770), (562, 796),
                    (536, 610), (516, 430)]))
CLIFF = draw(curve([(-60, 800), (120, 772), (300, 790), (560, 772),
                    (760, 752), (836, 770), (846, 850), (806, 940),
                    (770, 1100), (-60, 1100)]))


def make_flowers():
    ink, mask = np.zeros((HT, W, 3), np.float32), np.zeros((HT, W))
    shades = [RED, PINK, VIOLET, BLUE, WHITE, (255, 214, 70), PINK, BLUE]
    for _ in range(420):
        x, y, r = rng.uniform(0, 850), rng.uniform(755, 1033), 0
        r = rng.uniform(5, 11)
        d = np.hypot(U - x, V - y)
        petal = d < r * (0.8 + 0.25 * np.cos(
            5 * np.arctan2(V - y, U - x)))
        ink[petal] = shades[rng.integers(len(shades))]
        ink[d < r * 0.35] = (255, 230, 120)
        mask[petal] = 1
    return ink, mask


def make_tiles():
    """Black, white and silver blocks that never overlap."""
    out, used = [], ROBE < 0.95
    for n in range(2600):
        big = n < 700
        w = rng.uniform(9, 17) if big else rng.uniform(4, 9)
        h = rng.uniform(26, 58) if big else rng.uniform(10, 30)
        x, y = rng.uniform(275, 560), rng.uniform(225, 805)
        box = (abs(U - x) < w + 5) & (abs(V - y) < h + 5)
        if not (box & used).any() and len(out) < 95:
            used = used | box
            ink = [BLACK, BLACK, WHITE, SILVER][rng.integers(4)]
            out.append((x, y, w, h, ink))
    return sorted(out, key=lambda o: o[1])


def make_blooms():
    """Round flowers packed inside her dress."""
    out, used = [], DRESS < 0.95
    shades = [RED, VIOLET, BLUE, PINK, LEAF, RED, VIOLET, WHITE]
    for n in range(3000):
        r = rng.uniform(22, 34) if n < 500 else rng.uniform(8, 18)
        x, y = rng.uniform(505, 770), rng.uniform(320, 790)
        spot = np.hypot(U - x, V - y) < r + 1
        if not (spot & used).any() and len(out) < 80:
            used = used | spot
            out.append((x, y, r, shades[rng.integers(len(shades))]))
    return sorted(out, key=lambda o: o[1])


FLOWER_INK, FLOWERS = make_flowers()
TILES, BLOOMS = make_tiles(), make_blooms()


# ---- the lovers: hair, faces, arms and hands ----
def part(shapes, ink, chars, solid=0.8):
    im = Image.new("L", (W * 4, HT * 4))
    for s in shapes:
        ImageDraw.Draw(im).polygon([tuple(q) for q in s * 4 / UNIT], 255)
    rim = ImageChops.subtract(im.filter(ImageFilter.MaxFilter(5)),
                              im.filter(ImageFilter.MinFilter(3)))
    fill, edge = (np.asarray(m.resize((W, HT), Image.BOX), np.float32)
                  / 255 for m in (im, rim))
    return fill, edge, np.array(ink, float), chars, solid


def face(a, b):
    """Her head is tilted: a runs chin to crown, b across the face."""
    return 592 + 0.87 * a + 0.5 * b, 240 - 0.5 * a + 0.87 * b


def limb(p, q, r1, r2):
    """An arm or a finger: two round ends joined by a taper."""
    p, q = np.array(p, float), np.array(q, float)
    a = np.arctan2(*(q - p)[::-1])
    k = np.linspace(np.pi / 2, 3 * np.pi / 2, 14) + a
    m = k + np.pi
    return np.vstack([p + r1 * np.stack([np.cos(k), np.sin(k)], 1),
                      q + r2 * np.stack([np.cos(m), np.sin(m)], 1)])


def hand(x, y, turn, long=30):
    a = np.radians(turn)
    way, side = (np.cos(a), np.sin(a)), (-np.sin(a), np.cos(a))
    out = [oval(x, y, 21, 21, turn)]
    for i, reach in zip((-1.5, -0.5, 0.5, 1.5), (0.85, 1, 0.97, 0.78)):
        px, py = x + side[0] * i * 11.5, y + side[1] * i * 11.5
        out.append(limb((px + way[0] * 8, py + way[1] * 8),
                        (px + way[0] * (12 + long * reach),
                         py + way[1] * (12 + long * reach)), 4.6, 4.2))
    return out


PARTS = [
    part([oval(650, 208, 92, 84, -30)], COPPER, "sS8&", 0.6),
    part([curve([(424, 130), (520, 150), (530, 215), (500, 250),
                 (420, 240), (404, 190)])], TAN, "::;"),
    part([curve([(316, 268), (342, 234), (394, 208), (450, 214),
                 (512, 232), (516, 270), (420, 266)])],
         (206, 150, 44), "=~-=", 0.5),
    part([curve([(500, 90), (556, 92), (576, 118), (584, 140),
                 (606, 166), (592, 178), (588, 192), (570, 212),
                 (530, 212), (494, 180)])], TAN, "::;"),
    part([oval(478, 104, 78, 58, 8), oval(520, 78, 46, 34, 20)],
         (34, 26, 24), "@8&S", 0.6),
    part([curve([(584, 290), (640, 286), (690, 300), (702, 340),
                 (670, 372), (600, 350), (572, 326)])], SKIN, "..:"),
    part([oval(592, 240, 80, 54, -30)], SKIN, "..:"),
    part([limb((676, 328), (656, 404), 25, 19),
          limb((652, 406), (548, 346), 18, 12)], SKIN, "..:"),
    part(hand(516, 296, -24, 26), TAN, "::;"),
    part(hand(536, 338, 206, 24), SKIN, "..:"),
    part(hand(462, 178, 158, 28), SKIN, "..:"),
    part([curve([(664, 764), (730, 766), (786, 792), (800, 812),
                 (770, 822), (712, 806), (654, 796)])], SKIN, "..:"),
]


def make_details():
    """Closed eyes, brows, nose, lips, fingers, ivy and hair flowers."""
    lash, brow, lip = (84, 46, 34), (150, 84, 50), (206, 52, 50)
    out = []

    def line(pts, ink, width):
        out.append((draw(curve(pts, False), width),
                    np.array(ink, float)))

    for side in (-1, 1):
        c = 23 * side
        line([face(11, c - 13), face(5, c), face(11, c + 13)], lash, 5)
        line([face(27, c - 14), face(32, c), face(27, c + 14)], brow, 4)
        out.append((draw(oval(*face(-16, 30 * side), 13, 10)) * 0.45,
                    np.array((238, 128, 112), float)))
    line([face(8, 5), face(-12, 8), face(-14, 0)], (208, 146, 118), 4)
    line([face(-37, -10), face(-34, 0), face(-37, 10)], lip, 7)
    line([face(-42, -7), face(-44, 0), face(-42, 7)], lip, 5)
    line([(548, 142), (558, 149), (570, 148)], (70, 40, 30), 5)
    line([(542, 126), (556, 124), (572, 130)], (50, 32, 26), 5)
    line([(594, 178), (584, 181), (576, 178)], (150, 66, 52), 5)
    line([(512, 150), (503, 160), (512, 174)], (140, 88, 58), 5)
    for x in (770, 779, 788):
        line([(x - 6, 806), (x + 5, 812)], (196, 146, 118), 3)
    for n in range(26):
        x, y = 482 + 72 * np.cos(n * 2.4) * (n / 26) ** 0.5, \
            98 + 46 * np.sin(n * 2.4) * (n / 26) ** 0.5
        out.append((draw(oval(x, y, 9, 5, n * 50)),
                    np.array((66, 142, 74), float)))
    for n in range(17):
        a = np.radians(-122 + n * 12)
        x, y = 650 + 72 * np.cos(a), 208 + 66 * np.sin(a)
        ink = [WHITE, BLUE, (255, 214, 70)][n % 3]
        out.append((draw(oval(x, y, 9, 9)), np.array(ink, float)))
        out.append((draw(oval(x, y, 3.5, 3.5)), np.array(RED, float)))
    return [(m[at], ink, at) for m, ink in out
            for at in [box_of(m)]]


def box_of(m):
    y, x = np.nonzero(m)
    return np.s_[y.min() // 3 * 3:y.max() // 3 * 3 + 3,
                 x.min() // 2 * 2:x.max() // 2 * 2 + 2]


DETAILS = make_details()


# ---- seven steps, typed out on screen as they paint ----
def gold_leaf(t):
    # gold leaf lands flake by flake, in square patches
    patch = SQUARES[(V / 62).astype(int), (U / 74).astype(int)]
    speck = 0.75 + 0.5 * DUST
    light = (0.34 + 0.42 * patch) * speck
    light = light + 0.05 * np.sin(T * 1.6 + patch * 40)
    paint(DUST < t / 2.2, OCHRE, ".,:;", light)
    for x, y, phase in STARS:
        k = max(0, np.sin(T * 1.3 + phase)) ** 6 * ease(t - 1)
        at = near(x, y, 9, 9)
        d = np.hypot(U[at] - x, V[at] - y)
        COL[at] += (np.exp(-d / 3.5) * k)[..., None] * (255, 226, 150)


def meadow(t):
    # a cliff of flowers grows up and sways in the wind
    top = 1040 - ease(t / 2) * 300 + DUST * 26
    land = CLIFF * (V > top)
    wind = np.sin(U / 34 + V / 21 + T * 1.8)
    blade = 0.62 + 0.3 * np.sin(U / 3.1 + V / 9 + wind) + 0.25 * DUST
    paint(land, (52, 104, 44), "/\\|/", blade)
    bloom = FLOWERS * land * (DUST < (t - 0.7) / 1.4)
    sparkle = 0.92 + 0.22 * np.sin(T * 2.2 + U / 17 + V / 11)
    paint(bloom, FLOWER_INK, "*o@", sparkle, solid=0.6)


def halo(t):
    # one golden bell pours down around the two of them
    fall = V < ease(t / 2.2) * 900 + DUST * 40 - 40
    swirl = np.sin(np.hypot(U % 44 - 22, V % 44 - 22) / 2.6 - T * 1.4)
    light = 0.72 + 0.2 * swirl + 0.12 * DUST
    paint(BELL * fall, GOLD, "oO0@", light)
    glint = 0.85 + 0.15 * np.sin(V / 40 - T * 2)
    paint(BELL_EDGE * fall, PALE, "|", glint, solid=0.6)


def his_robe(t):
    # his robe: hard blocks of black, white and silver
    fall = V < 190 + ease(t / 0.9) * 640
    weave = 0.86 + 0.16 * np.sin(V / 4.2) + 0.1 * DUST
    paint(ROBE * fall, (214, 158, 46), "=~-=", weave)
    for n, (x, y, w, h, ink) in enumerate(TILES):
        k = ease((t - 0.5 - n * 0.018) / 0.4)
        if k > 0:
            at = near(x, y, w, h)
            box = abs(U[at] - x) < w
            box = box & (abs(V[at] - y) < h * k)
            shine = 0.93 + 0.12 * np.sin(T * 2 + n)
            paint(box, ink, "#%8", shine, at, solid=0.62)


def her_dress(t):
    # her dress: soft circles that keep opening like flowers
    fall = V < 280 + ease(t / 0.9) * 540
    thread = 0.8 + 0.22 * np.sin(U / 4 + 2.5 * np.sin(V / 26 + T))
    paint(DRESS * fall, (236, 186, 74), "()", thread)
    for n, (x, y, r, ink) in enumerate(BLOOMS):
        size = r * ease((t - 0.5 - n * 0.022) / 0.5)
        if size > 0:
            at = near(x, y, r, r)
            d = np.hypot(U[at] - x, V[at] - y)
            ring = 0.8 + 0.35 * np.sin(d / 2.4 - T * 2.4)
            paint(d < size, ink, "oO0@", ring, at, solid=0.6)
            paint(d < size * 0.28, PALE, "*", 1.0, at, solid=0.8)


def lovers(t):
    # her copper hair, his dark curls, her closed eyes
    for n, (shape, edge, ink, chars, solid) in enumerate(PARTS):
        here = DUST < ease((t - n * 0.13) / 0.7)
        glow = 0.97 + 0.05 * np.sin(U / 30 + V / 24 - T * 1.3)
        if n in (0, 4):  # the two heads of hair
            glow = glow + 0.35 * np.sin(U / 5 + 2 * np.sin(V / 8))
        paint(shape * here, ink, chars, glow, solid=solid)
        paint(edge * here, ink * 0.5, chars, solid=solid)
    for n, (mark, ink, at) in enumerate(DETAILS):
        k = ease((t - 1.5 - n * 0.012) / 0.4)
        paint(mark * k, ink, ".", at=at, solid=0.9)


def vines(t):
    # golden strands slip from her feet, down over the edge
    for i in range(8):
        long = ease((t - i * 0.1) / 1.6) * (225 - i * 9)
        down = V - 806 + i * 2
        sway = 7 * np.sin(V / 30 + i + T * 1.3) * down / 220
        path = 690 + i * 15 - 0.1 * down + sway
        leaf = 2.5 + 3.2 * np.abs(np.sin(V / 9 + i * 1.7))
        strand = (abs(U - path) < leaf) & (down > 0) & (down < long)
        light = 0.95 + 0.2 * np.sin(V / 14 - T * 3 + i)
        paint(strand, (246, 196, 70), "()v", light, solid=0.6)


STEPS = [gold_leaf, meadow, halo, his_robe, her_dress, lovers, vines]
SQUARES = rng.random((20, 16), np.float32) ** 1.5
STARS = [(rng.uniform(0, 1000), rng.uniform(0, 1000), rng.uniform(0, 6.3))
         for _ in range(46)]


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
        ImageDraw.Draw(im).text((CW / 2, CH / 2), ch, 255, font(12),
                                anchor="mm")
        out.append(np.asarray(im, np.float32) / 255)
    return np.array(out)


GLYPHS = make_glyphs()


def shine(t):
    """A band of light crosses the gold from time to time."""
    pos = (t - 3 * STEP) % 6.2 * 420 - 300
    if t > 3 * STEP:
        band = np.exp(-((U + V * 0.6 - pos) / 55) ** 2) * BELL
        COL[:] += band[..., None] * (90, 72, 28)


def picture(t):
    global T
    T = t
    COL[:], BASE[:], TXT[:] = (9, 6, 4), 0.45, 0
    for n, step in enumerate(STEPS):
        if t >= n * STEP:
            step(t - n * STEP)
    shine(t)
    np.clip(COL, 0, 255, COL)
    small = Image.fromarray(np.clip(COL * 1.25 - 90, 0, 255)
                            .astype(np.uint8))
    bloom = small.filter(ImageFilter.GaussianBlur(3.5))
    bloom = bloom.resize((VW, ART), Image.BILINEAR)
    ink = GLYPHS[TXT].transpose(0, 2, 1, 3).reshape(ART, VW)
    gain = BASE.repeat(PX, 0).repeat(PX, 1) + 0.6 * ink
    out = COL.repeat(PX, 0).repeat(PX, 1) * gain[..., None]
    out += np.asarray(bloom, np.float32) * 0.3
    return np.clip(out, 0, 255).astype(np.uint8)


# ---- the screen around it ----
INKS = [(Token.Comment, (128, 112, 84)), (Token.Keyword, (240, 122, 128)),
        (Token.Operator.Word, (240, 122, 128)),
        (Token.Name.Function, (130, 190, 245)),
        (Token.Name.Builtin, (130, 190, 245)),
        (Token.Literal.String, (166, 210, 130)),
        (Token.Literal.Number, (250, 196, 92)),
        (Token.Operator, (190, 176, 150))]
CODE = [(inspect.getsource(s).rstrip("\n"), inspect.getsourcelines(s)[1])
        for s in STEPS]
AMBER, DIM = (250, 196, 92), (120, 106, 82)


def code_panel(d, t, n):
    text, first = CODE[n]
    f, x0, y0, gap = font(20), 86, HEAD + ART + BAR + 18, 30
    step = f.getlength("0")
    left = int(len(text) * min(1, (t - n * STEP) / (STEP - 0.5)))
    row = col = 0
    d.text((24, y0), f"{first:3}", (84, 72, 52), f)
    for kind, bit in lex(text, PythonLexer()):
        ink = next((c for k, c in INKS if kind in k), (236, 226, 204))
        bit, left = bit[:left], left - min(left, len(bit))
        for i, piece in enumerate(bit.split("\n")):
            if i:
                row, col = row + 1, 0
                if row <= text.count("\n"):
                    d.text((24, y0 + row * gap), f"{first + row:3}",
                           (84, 72, 52), f)
            d.text((x0 + col * step, y0 + row * gap), piece, ink, f)
            col += len(piece)
        if left <= 0:
            break
    if t * 2 % 1 < 0.6 or t < (n + 1) * STEP - 0.5:
        row = min(row, text.count("\n"))
        x, y = x0 + col * step + 2, y0 + row * gap
        d.rectangle((x, y, x + 10, y + 24), AMBER)


def frame(t):
    out = np.full((VH, VW, 3), (12, 9, 6), np.uint8)
    out[HEAD:HEAD + ART] = picture(t)
    im = Image.fromarray(out)
    d, big, f = ImageDraw.Draw(im), font(26), font(20)
    n = min(int(t / STEP), len(STEPS) - 1)
    d.text((24, 40), "~/art $", (132, 208, 142), big)
    d.text((24 + big.getlength("~/art $ "), 40), "python the_kiss.py",
           (244, 236, 216), big)
    d.text((VW - 24, 44), HANDLE or f"t {t:05.2f}s", DIM, f, anchor="ra")
    end = t - len(STEPS) * STEP
    if end > 0:
        d.text((24, 92), CAPTION[:int(end * 18)], AMBER, big)
    else:
        a = np.clip(int((t - 3 * STEP - 0.5) / 0.018), 0, len(TILES))
        b = np.clip(int((t - 4 * STEP - 0.5) / 0.022), 0, len(BLOOMS))
        d.text((24, 94), f"tiles {a:02}/{len(TILES)}   "
               f"flowers {b:02}/{len(BLOOMS)}   "
               f"characters {np.count_nonzero(TXT)}", DIM, f)
    y = HEAD + ART + BAR // 2
    d.text((24, y), "the_kiss.py", (244, 236, 216), f, anchor="lm")
    d.line((24, y + 20, 24 + f.getlength("the_kiss.py"), y + 20), AMBER, 2)
    d.line((0, y + BAR // 2, VW, y + BAR // 2), (40, 32, 20), 1)
    d.text((VW - 226, y), f"step {n + 1}/7  {STEPS[n].__name__}()", DIM,
           f, anchor="rm")
    for i in range(7):
        ink = (50, 41, 27) if i > n else PALE if i == n else AMBER
        d.rectangle((VW - 208 + i * 27, y - 9, VW - 190 + i * 27, y + 9),
                    ink)
    code_panel(d, t, n)
    return im


def raw(n):
    return frame(n / FPS).tobytes()


def main():
    if len(sys.argv) > 1:
        frame(float(sys.argv[1])).save(f"kiss_{sys.argv[1]}.png")
        return
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo",
           "-pix_fmt", "rgb24", "-s", f"{VW}x{VH}", "-r", str(FPS),
           "-i", "-", "-c:v", "libx264", "-crf", "20", "-preset",
           "veryfast", "-pix_fmt", "yuv420p", "-movflags",
           "+faststart", "the_kiss.mp4"]
    pipe = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with Pool() as pool:
        for data in pool.imap(raw, range(SECONDS * FPS), 4):
            pipe.stdin.write(data)
    pipe.stdin.close()
    if pipe.wait():
        raise SystemExit("ffmpeg could not write the video")


if __name__ == "__main__":
    main()
