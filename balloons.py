# balloons.py : a day of hot air balloons, drawn with text
# setup:  pip install numpy pillow pygments   (and install ffmpeg)
# run:    python balloons.py            makes balloons.mp4
#         python balloons.py 9.5        saves one frame at 9.5 seconds
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Token

# ---- settings: change these to make it yours ----
SECONDS, FPS = 18, 30
TITLE = "one day, five balloons"
RAMP = " .:-=+*oxO#%@"
FONTS = ["DejaVuSansMono.ttf", "consola.ttf", "Menlo.ttc",
         "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]

# x, y, size, colour one, colour two, sway offset
BALLOONS = [
    (44, 50, 19.0, (236, 84, 62), (255, 214, 130), 0.0),
    (98, 34, 12.5, (52, 150, 170), (240, 240, 220), 1.7),
    (112, 74, 9.0, (240, 160, 50), (170, 50, 90), 3.1),
    (74, 84, 6.0, (150, 100, 200), (250, 200, 210), 4.4),
    (16, 88, 5.0, (80, 170, 110), (250, 230, 150), 5.6),
]

#        top of sky      horizon          near hills
DAWN = [(58, 62, 120), (255, 170, 130), (62, 58, 84)]
NOON = [(52, 130, 205), (190, 226, 240), (58, 128, 70)]
DUSK = [(74, 40, 110), (255, 122, 70), (74, 42, 66)]
NIGHT = [(8, 12, 38), (38, 52, 104), (30, 46, 74)]
DAY = np.array([DAWN, NOON, DUSK, NIGHT], float)

# ---- the grid: every cell is one character ----
VW, VH, ART_H = 1080, 1920, 1164
CW, CH = 8, 12
COLS, ROWS = VW // CW, ART_H // CH
Y, X = np.mgrid[0:ROWS, 0:COLS].astype(float)
Y *= CH / CW
H = ROWS * CH / CW
rng = np.random.default_rng(7)
SEED = rng.random((ROWS, COLS))
GRID = rng.random((64, 64))


def smooth(v):
    v = np.clip(v, 0, 1)
    return v * v * (3 - 2 * v)


def mix(a, b, k):
    k = np.asarray(k, float)
    if k.ndim == 2:
        k = k[..., None]
    return np.asarray(a) * (1 - k) + np.asarray(b) * k


def noise(x, y):
    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = smooth(x - xi), smooth(y - yi)

    def g(i, j):
        return GRID[(yi + j) % 64, (xi + i) % 64]

    top = g(0, 0) * (1 - fx) + g(1, 0) * fx
    low = g(0, 1) * (1 - fx) + g(1, 1) * fx
    return top * (1 - fy) + low * fy


def palette(p):
    i = min(int(p), 2)
    return mix(DAY[i], DAY[i + 1], smooth(p - i))


# the sky: a gradient, then stars once it gets dark
def sky(t, p, pal):
    img = mix(pal[0], pal[1], smooth(Y / 105))
    dark = smooth((p - 2.2) / 0.6)
    twinkle = 0.6 + 0.4 * np.sin(t * 3 + SEED * 900)
    stars = (SEED > 0.982) * (Y < 95) * twinkle * dark
    return mix(img, (255, 250, 225), stars)


# the sun crosses in an arc, the moon takes over
def sun(img, t, p, pal):
    a = np.pi * (p + 0.12) / 2.35
    sx, sy = 68 - 52 * np.cos(a), 100 - 82 * np.sin(a)
    d = np.hypot(X - sx, Y - sy)
    up = 1 - smooth((p - 2.2) / 0.3)
    img = img + np.exp(-d / 17)[..., None] * (150, 95, 40) * up
    img = mix(img, (255, 244, 200), smooth(8 - d) * up)
    mx, my = 72, 60 - 42 * smooth((p - 2.2) / 0.8)
    rise = smooth((p - 2.3) / 0.5)
    d = np.hypot(X - mx, Y - my)
    bite = np.hypot(X - mx - 3.5, Y - my + 2)
    img = img + np.exp(-d / 14)[..., None] * (50, 62, 90) * rise
    return mix(img, (250, 246, 220), (d < 7) * (bite > 6) * rise)


# clouds: three sizes of noise sliding past each other
def clouds(img, t, p, pal):
    n = noise(X / 26 + t * 0.10, Y / 9) * 0.55
    n += noise(X / 12 + t * 0.16, Y / 5 + 9) * 0.3
    n += noise(X / 5 + t * 0.2, Y / 3 + 20) * 0.15
    band = smooth(Y / 25) * smooth((100 - Y) / 30)
    lit = mix(pal[1], (255, 255, 255), 0.45)
    lit = mix(lit, pal[1] * 1.3, smooth(p - 2))
    return mix(img, lit, smooth((n - 0.5) / 0.22) * band * 0.75)


# hills: four ridges, hazy far away and dark up close
def hills(img, t, p, pal):
    for i in range(4):
        x = X + t * (0.3 + i * 0.5) + i * 37
        ridge = 96 + i * 11 - (7 - i) * np.sin(x / (21 - i * 2))
        ridge -= 3 * np.sin(x / 8.3 + i) + (i == 3) * 5 * noise(x, i)
        near = (i + 1) / 4
        col = mix(pal[1], pal[2], 0.25 + 0.75 * near)
        grain = 0.8 + 0.45 * noise(x / 2, Y / 2 + i * 9)
        edge = 1 + 0.35 * np.exp(-np.abs(Y - ridge) / 2)
        shade = (grain * edge)[..., None]
        img = mix(img, col * shade, smooth((Y - ridge) / 1.5))
    return img


# a balloon: round on top, tapered below, lit from the left
def balloon(img, t, p, spec):
    bx, by, r, one, two, off = spec
    bx += 3.5 * np.sin(t * 0.45 + off)
    by += 3.0 * np.sin(t * 0.8 + off * 2) - t * 0.25
    u, v = (X - bx) / r, (Y - by) / r
    wide = np.where(v < 0.3, np.sqrt(np.clip(1 - v * v, 0, 1)),
                    0.954 - 0.72 * (v - 0.3))
    inside = (np.abs(u) < wide) & (v > -1) & (v < 1.25)
    turn = np.arcsin(np.clip(u / np.maximum(wide, 0.05), -1, 1))
    stripe = np.floor((turn + np.pi / 2) / np.pi * 8) % 2
    col = mix(np.array(one, float), two, stripe)
    col = mix(col, two, (np.abs(v - 0.1) < 0.09) * 1.0)
    dark = smooth((p - 1.9) / 0.7)
    light = (1.05 - 0.45 * u - 0.15 * v) * (1 - 0.45 * dark)
    burn = 0.65 + 0.35 * np.sin(t * 2.2 + off * 3)
    glow = np.exp(-((v - 1) ** 2 + u * u) * 0.6) * dark * burn
    col = col * light[..., None] + glow[..., None] * (255, 150, 60)
    img = mix(img, col, inside * 1.0)
    ropes = (np.abs(np.abs(u) - 0.2) < 0.45 / r) & (v > 1.2)
    img = mix(img, (60, 40, 40), (ropes & (v < 1.6)) * 0.9)
    basket = (np.abs(u) < 0.24) & (v > 1.55) & (v < 1.88)
    return mix(img, (150, 96, 52), basket * 1.0)


def balloons(img, t, p, pal):
    for spec in reversed(BALLOONS):
        img = balloon(img, t, p, spec)
    return img


# layers appear one by one, scattered cell by cell
LAYERS = [(0.3, sun), (0.8, clouds), (1.3, hills), (1.9, balloons)]


def scene(t):
    p = 3 * smooth((t - 2.5) / (SECONDS - 4.5))
    pal = palette(p)
    img = sky(t, p, pal)
    for start, layer in LAYERS:
        show = SEED[::-1] < (t - start) / 0.7
        if show.any():
            img = mix(img, layer(img, t, p, pal), show * 1.0)
    return np.clip(img, 0, 255), p


# ---- turn colours into characters ----
def font(size):
    for name in FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    raise SystemExit("Add a monospace font file to FONTS")


def make_glyphs():
    out = []
    for ch in RAMP:
        im = Image.new("L", (CW, CH))
        ImageDraw.Draw(im).text((CW / 2, CH / 2), ch, 255,
                                font(12), anchor="mm")
        out.append(np.asarray(im, float) / 255)
    return np.array(out)


GLYPHS = make_glyphs()


def ascii_art(img):
    luma = img @ (0.3, 0.59, 0.11) / 255
    pick = luma ** 0.8 * (len(RAMP) - 1) + SEED * 0.9 - 0.2
    ink = GLYPHS[np.clip(pick, 0, len(RAMP) - 1).astype(int)]
    ink = ink.transpose(0, 2, 1, 3).reshape(ROWS * CH, COLS * CW)
    big = img.repeat(CH, 0).repeat(CW, 1)
    out = big * (0.42 + 0.95 * ink[..., None])
    return np.clip(out, 0, 255).astype(np.uint8)


# ---- the code panel shows this very file ----
LINE, BAR = 30, 58
PANEL = VH - ART_H - BAR
SOURCE = open(__file__, encoding="utf-8").read()
INKS = [(Token.Comment, (112, 138, 112)), (Token.Keyword, (240, 130, 120)),
        (Token.Name.Function, (255, 205, 120)),
        (Token.Literal.String, (160, 205, 140)),
        (Token.Literal.Number, (130, 190, 235)),
        (Token.Operator, (170, 175, 190))]
# when to look at which function
TOUR = [(0, "sky"), (0.4, "sun"), (0.9, "clouds"), (1.4, "hills"),
        (2.1, "balloon"), (6.0, "scene"), (8.5, "sun"),
        (11.5, "sky"), (14.0, "balloon")]


def code_image():
    rows = SOURCE.count("\n") + 1
    im = Image.new("RGB", (VW, rows * LINE + PANEL), (13, 15, 20))
    d, f = ImageDraw.Draw(im), font(21)
    step = f.getlength("0")
    for n in range(rows):
        d.text((24, n * LINE), f"{n + 1:3}", (70, 76, 90), f)
    row = col = 0
    for kind, text in lex(SOURCE, PythonLexer(stripnl=False)):
        ink = next((c for k, c in INKS if kind in k), (212, 216, 224))
        for i, part in enumerate(text.split("\n")):
            if i:
                row, col = row + 1, 0
            d.text((84 + col * step, row * LINE), part, ink, f)
            col += len(part)
    return np.asarray(im)


def scroll(t):
    lines = SOURCE.split("\n")
    pos = None
    for start, name in TOUR:
        at = next(i for i, s in enumerate(lines)
                  if s.startswith(f"def {name}("))
        goal = (at - 3) * LINE + max(0, t - start) * 26
        k = smooth((t - start) / 0.45)
        pos = goal if pos is None else pos * (1 - k) + goal * k
    return int(pos)


CODE = code_image()


def frame(t):
    img, p = scene(t)
    out = np.zeros((VH, VW, 3), np.uint8)
    out[:ART_H] = ascii_art(img)
    top = scroll(t)
    code = CODE[top:top + PANEL].astype(float)
    code[3 * LINE - 3:4 * LINE - 3] += (26, 30, 44)
    fade = smooth((PANEL - np.arange(PANEL)) / 160)[:, None, None]
    out[ART_H + BAR:] = np.clip(code * fade, 0, 255)
    im = Image.fromarray(out)
    d, f = ImageDraw.Draw(im), font(21)
    d.rectangle((0, ART_H, VW, ART_H + BAR), (24, 27, 35))
    mid = ART_H + BAR // 2
    d.text((24, mid), "balloons.py", (225, 228, 235), f, anchor="lm")
    d.text((VW // 2, mid), TITLE, (150, 156, 170), f, anchor="mm")
    now = ["dawn", "day", "dusk", "night"][int(p + 0.5)]
    d.text((VW - 24, mid), now, (225, 228, 235), f, anchor="rm")
    d.ellipse((VW - 118, mid - 6, VW - 106, mid + 6), (95, 210, 130))
    return im


def main():
    if len(sys.argv) > 1:
        frame(float(sys.argv[1])).save(f"frame_{sys.argv[1]}.png")
        return
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo",
           "-pix_fmt", "rgb24", "-s", f"{VW}x{VH}", "-r", str(FPS),
           "-i", "-", "-c:v", "libx264", "-crf", "19", "-preset",
           "veryfast", "-pix_fmt", "yuv420p", "-movflags",
           "+faststart", "balloons.mp4"]
    pipe = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for n in range(SECONDS * FPS):
        pipe.stdin.write(frame(n / FPS).tobytes())
    pipe.stdin.close()
    if pipe.wait():
        raise SystemExit("ffmpeg could not write the video")


if __name__ == "__main__":
    main()
