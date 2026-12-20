"""Caught Red-Handed: The Guilty Cat.

A tiny stdlib-only cartoon renderer.  Every shape is drawn from scratch
into an RGB buffer and encoded as a PNG with zlib -- no image assets,
no third-party imports, deterministic output.
"""

import math
import os
import struct
import zlib

W = H = 1024
px = bytearray(W * H * 3)


def put(x, y, c):
    if 0 <= x < W and 0 <= y < H:
        i = (y * W + x) * 3
        px[i:i + 3] = bytes(c)


def span(y, x0, x1, c):
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    px[i:i + (x1 - x0 + 1) * 3] = bytes(c) * (x1 - x0 + 1)


def blend_span(y, x0, x1, c, a):
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    for x in range(x0, x1 + 1):
        i = (y * W + x) * 3
        px[i] = int(px[i] * (1 - a) + c[0] * a)
        px[i + 1] = int(px[i + 1] * (1 - a) + c[1] * a)
        px[i + 2] = int(px[i + 2] * (1 - a) + c[2] * a)


def rect(x0, y0, x1, y1, c):
    for y in range(int(y0), int(y1) + 1):
        span(y, x0, x1, c)


def ellipse(cx, cy, rx, ry, c, alpha=1.0):
    for y in range(int(cy - ry), int(cy + ry) + 1):
        t = (y - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        if alpha >= 1:
            span(y, cx - dx, cx + dx, c)
        else:
            blend_span(y, cx - dx, cx + dx, c, alpha)


def circle(cx, cy, r, c):
    ellipse(cx, cy, r, r, c)


def polygon(pts, c, alpha=1.0):
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        n = len(pts)
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if (y0 <= y < y1) or (y1 <= y < y0):
                nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            if alpha >= 1:
                span(y, nodes[i], nodes[i + 1], c)
            else:
                blend_span(y, nodes[i], nodes[i + 1], c, alpha)


def stamp_line(x0, y0, x1, y1, r, c):
    steps = max(2, int(math.hypot(x1 - x0, y1 - y0) / max(1.0, r * 0.45)))
    for i in range(steps + 1):
        t = i / steps
        circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, c)


def polyline(pts, r, c):
    for a, b in zip(pts, pts[1:]):
        stamp_line(a[0], a[1], b[0], b[1], r, c)


def arc(cx, cy, rx, ry, a0, a1, r, c):
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / max(1.0, r * 0.5)))
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            stamp_line(prev[0], prev[1], p[0], p[1], r, c)
        prev = p


def bezier(p0, p1, p2, p3, r, c):
    prev = p0
    for i in range(1, 41):
        t = i / 40
        u = 1 - t
        p = (u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
             u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1])
        stamp_line(prev[0], prev[1], p[0], p[1], r, c)
        prev = p


def rounded_rect(x0, y0, x1, y1, r, c):
    rect(x0 + r, y0, x1 - r, y1, c)
    rect(x0, y0 + r, x1, y1 - r, c)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
        circle(cx, cy, r, c)


def rot_rect(cx, cy, hw, hh, ang, c):
    ca, sa = math.cos(ang), math.sin(ang)
    pts = []
    for dx, dy in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)):
        pts.append((cx + dx * ca - dy * sa, cy + dx * sa + dy * ca))
    polygon(pts, c)
    return pts


# 5x7 bitmap font, only the glyphs the cartoon needs
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", "#####"],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    " ": ["....."] * 7,
}


def text(s, cx, y, scale, c):
    w = len(s) * 6 * scale - scale
    x = cx - w // 2
    for ch in s:
        glyph = FONT.get(ch, FONT[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "#":
                    rect(x + gx * scale, y + gy * scale,
                         x + gx * scale + scale - 1, y + gy * scale + scale - 1, c)
        x += 6 * scale
    return w


INK = (58, 36, 28)
ORANGE = (238, 145, 52)
ORANGE_D = (203, 105, 32)
CREAM = (255, 238, 205)
PINK = (244, 150, 160)
COFFEE = (74, 42, 24)
COFFEE_L = (122, 76, 42)


def background():
    # warm kitchen wall, gently graded
    for y in range(0, 712):
        t = y / 712
        c = (int(250 - 26 * t), int(226 - 34 * t), int(178 - 30 * t))
        span(y, 0, W - 1, c)
    # crooked picture of a fish, knocked askew by somebody
    rot_rect(150, 150, 104, 78, -0.10, (122, 82, 52))
    rot_rect(150, 150, 88, 62, -0.10, (196, 228, 226))
    ellipse(138, 150, 46, 24, (86, 160, 190))
    polygon([(178, 150), (214, 126), (214, 174)], (86, 160, 190))
    circle(112, 142, 6, INK)
    arc(104, 158, 16, 10, 0.3, 2.4, 3, INK)
    # wall clock, stopped at the moment of the crime
    circle(918, 348, 56, (255, 252, 240))
    arc(918, 348, 56, 56, 0, 6.29, 7, (122, 82, 52))
    stamp_line(918, 348, 918, 312, 5, INK)
    stamp_line(918, 348, 948, 362, 5, INK)
    circle(918, 348, 7, (200, 60, 50))
    # skirting + wooden tabletop the whole scene sits on
    rect(0, 700, W - 1, 724, (150, 104, 66))
    for y in range(724, H):
        t = (y - 724) / 300
        c = (int(176 - 40 * t), int(120 - 30 * t), int(74 - 18 * t))
        span(y, 0, W - 1, c)
    for i, y in enumerate(range(776, H, 64)):
        rect(0, y, W - 1, y + 4, (128, 84, 48))
    for x in range(60, W, 230):
        stamp_line(x, 730, x - 46, H - 4, 3, (140, 94, 54))
    # soft shadows under the suspects
    ellipse(420, 936, 300, 52, (90, 56, 30), 0.35)
    ellipse(790, 922, 240, 44, (90, 56, 30), 0.30)


def coffee_spill():
    # the puddle: big, glossy, still spreading toward the viewer
    ellipse(748, 902, 252, 66, COFFEE)
    ellipse(640, 880, 150, 44, COFFEE)
    ellipse(872, 884, 128, 40, COFFEE)
    ellipse(742, 888, 196, 42, COFFEE_L, 0.55)
    ellipse(700, 876, 92, 20, (255, 230, 190), 0.35)
    # splash droplets flung across the table
    for x, y, r in [(540, 826, 12), (586, 792, 8), (946, 806, 13), (978, 856, 9),
                    (500, 884, 9), (612, 936, 11), (918, 950, 10), (452, 828, 7),
                    (700, 790, 7), (828, 768, 6)]:
        ellipse(x, y, r + 5, r, COFFEE)
    # (paw prints + evidence marker are drawn later, in the foreground)


def mug():
    # knocked clean over on its side: a cylinder lying with its open
    # mouth toward the cat, base and handle away to the right
    arc(884, 838, 58, 62, -1.35, 1.35, 16, (190, 52, 46))   # handle
    arc(884, 838, 58, 62, -1.35, 1.35, 8, (226, 88, 76))
    polygon([(706, 752), (878, 778), (878, 912), (706, 902)], (206, 64, 56))
    polygon([(706, 752), (878, 778), (878, 824), (706, 806)], (232, 96, 82))
    ellipse(878, 845, 30, 68, (178, 48, 42))                 # base end
    ellipse(706, 827, 38, 76, (250, 240, 226))               # open mouth
    ellipse(702, 827, 28, 62, COFFEE)                       # last coffee
    ellipse(696, 800, 12, 26, COFFEE_L)
    text("NO", 796, 838, 6, (255, 240, 220))
    # steam still curling up from the spill -- freshly done
    for x0 in (716, 792, 862):
        bezier((x0, 742), (x0 - 22, 700), (x0 + 24, 668), (x0 - 4, 622),
               5, (255, 252, 246))


def paw_prints():
    # glossy front edge of the puddle, lapping at the mug
    ellipse(806, 928, 210, 40, COFFEE)
    ellipse(764, 916, 120, 22, COFFEE_L, 0.6)
    # foreground trail of coffee paw prints, from puddle to cat
    for x, y, s in [(668, 952, 1.05), (596, 976, 0.95), (528, 950, 0.88)]:
        ellipse(x, y, int(18 * s), int(14 * s), (52, 30, 18))
        for dx, dy in ((-22, -18), (-8, -25), (8, -25), (22, -18)):
            ellipse(x + dx * s, y + dy * s, int(8 * s), int(10 * s), (52, 30, 18))
    # little yellow evidence marker beside the clearest print
    polygon([(712, 986), (752, 986), (743, 928), (721, 928)], (250, 205, 40))
    polygon([(712, 986), (732, 986), (732, 928), (721, 928)], (232, 178, 24))
    text("1", 732, 944, 4, INK)


def cat_tail():
    # puffed-up tail, bottle-brush thick, curled around his left side
    bezier((238, 880), (96, 850), (84, 640), (168, 548), 44, ORANGE)
    bezier((238, 880), (96, 850), (84, 640), (168, 548), 30, (246, 164, 76))
    for x, y in [(128, 790), (112, 706), (128, 622), (168, 556)]:
        stamp_line(x - 30, y + 14, x + 30, y - 14, 11, ORANGE_D)
    circle(168, 548, 34, ORANGE)


def cat_body():
    # seated body, belly out, trying to look like furniture
    ellipse(420, 688, 238, 262, ORANGE)
    ellipse(420, 724, 148, 196, CREAM)
    # haunches
    ellipse(238, 842, 104, 92, ORANGE)
    ellipse(604, 842, 104, 92, ORANGE)
    for x in (222, 262, 580, 620):
        stamp_line(x, 790, x - 8, 852, 10, ORANGE_D)
    # grounded front leg, planted very deliberately far from the mug
    stamp_line(330, 700, 306, 884, 46, ORANGE)
    ellipse(300, 902, 64, 34, ORANGE)
    ellipse(300, 902, 64, 34, ORANGE)
    for dx in (-34, 0, 34):
        stamp_line(300 + dx, 884, 300 + dx, 914, 4, ORANGE_D)
    # (the raised guilty paw is drawn after the head, in front of it)


def raised_paw():
    # frozen mid-air beside his cheek, still dripping coffee
    bezier((556, 668), (668, 660), (724, 612), (730, 548), 42, ORANGE)
    ellipse(732, 522, 60, 68, ORANGE)
    ellipse(732, 538, 35, 41, PINK)          # main pad, on show
    for dx, dy in ((-42, -46), (-15, -60), (15, -60), (42, -46)):
        ellipse(732 + dx, 522 + dy, 15, 19, PINK)   # toe beans
    # coffee drips falling from the guilty paw
    for x, y, r in [(702, 618, 9), (732, 656, 11), (762, 612, 8), (732, 712, 9)]:
        ellipse(x, y, r, int(r * 1.5), COFFEE)
        polygon([(x - r, y - 4), (x + r, y - 4), (x, y - r * 2.2)], COFFEE)


def cat_head():
    # ears flattened sideways in pure caught-in-the-act panic
    polygon([(282, 252), (84, 306), (196, 428)], ORANGE)
    polygon([(558, 252), (756, 306), (644, 428)], ORANGE)
    polygon([(258, 284), (138, 318), (204, 398)], PINK)
    polygon([(582, 284), (702, 318), (636, 398)], PINK)
    # big round head
    ellipse(420, 392, 248, 214, ORANGE)
    ellipse(420, 470, 168, 128, CREAM)       # muzzle / chin blaze
    # forehead stripes
    for x, tilt in [(348, -14), (420, 0), (492, 14)]:
        stamp_line(x, 196, x + tilt, 262, 13, ORANGE_D)
    for x, y in [(206, 360), (634, 360)]:
        stamp_line(x, y, x + (44 if x < 420 else -44), y + 16, 11, ORANGE_D)
    # huge eyes, pupils slid sideways toward the mug he "never touched"
    for cx in (322, 518):
        ellipse(cx, 386, 76, 92, (255, 255, 252))
        arc(cx, 386, 76, 92, 0, 6.29, 5, INK)
    for cx in (322, 518):
        circle(cx + 36, 404, 34, (38, 26, 22))
        circle(cx + 48, 390, 11, (255, 255, 255))
        circle(cx + 24, 420, 6, (255, 255, 255))
    # brows hoisted to the ceiling
    arc(322, 292, 66, 34, 3.5, 5.9, 9, ORANGE_D)
    arc(518, 292, 66, 34, 3.5, 5.9, 9, ORANGE_D)
    # nose and a tiny, trembling "o" of a mouth
    polygon([(392, 486), (448, 486), (420, 518)], (232, 110, 128))
    ellipse(420, 556, 26, 32, (120, 52, 48))
    ellipse(420, 566, 16, 18, (196, 96, 96))
    # drooping whiskers, all innocence
    for sx, sy, ex, ey in [(300, 500, 128, 470), (300, 528, 136, 548),
                           (540, 500, 712, 470), (540, 528, 704, 548)]:
        bezier((sx, sy), ((sx + ex) // 2, sy - 6), ((sx + ex) // 2, ey - 18),
               (ex, ey), 4, (160, 110, 80))
    # blush of shame
    ellipse(238, 486, 44, 26, PINK, 0.55)
    ellipse(602, 486, 44, 26, PINK, 0.55)
    # sweat drops flying off
    for x, y, r in [(176, 300, 13), (664, 300, 13), (140, 392, 10), (700, 392, 10)]:
        ellipse(x, y, r, int(r * 1.5), (120, 200, 240))
        polygon([(x - r, y - 4), (x + r, y - 4), (x, y - r * 2.4)], (120, 200, 240))
        circle(x - 4, y + 4, 4, (255, 255, 255))


def speech():
    # the lie, delivered deadpan
    polygon([(596, 252), (664, 176), (700, 256)], (255, 255, 252))
    rounded_rect(572, 44, 1004, 208, 48, (255, 255, 252))
    text("I WAS", 788, 70, 8, INK)
    text("ASLEEP.", 788, 140, 8, (206, 64, 56))


def save_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += px[y * W * 3:(y + 1) * W * 3]

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        return out + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    background()
    coffee_spill()
    cat_tail()
    cat_body()
    mug()
    paw_prints()
    cat_head()
    raised_paw()
    speech()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    save_png(os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
