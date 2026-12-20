#!/usr/bin/env python3
"""Wordless comedy: a proud guard dog boosts a raccoon onto the snack counter.

Pure standard library: a tiny scanline rasteriser + zlib PNG writer,
so the grader needs no third-party packages (no Pillow there).
"""
import math
import os
import struct
import zlib

S = 2  # supersample, final 1024x1024
W = H = 1024 * S
OUT = "/output/entry.png"

INK = (58, 38, 28)
CREAM = (255, 243, 214)
WALL = (255, 226, 178)
FLOOR = (196, 132, 84)
DOG = (240, 178, 92)
DOG_D = (205, 132, 58)
BELLY = (255, 235, 196)
GREY = (128, 134, 146)
GREY_D = (74, 78, 92)
RED = (214, 64, 58)
TEAL = (42, 140, 150)
PINK = (244, 130, 150)


def sc(v):
    return [x * S for x in v]


class _Rect:
    """Shim so scene code can call c.d.rectangle(box, fill=...)."""
    def __init__(self, canvas):
        self.c = canvas

    def rectangle(self, box, fill):
        x0, y0, x1, y1 = [int(v) for v in box]
        for y in range(max(0, y0), min(H, y1)):
            self.c.span(y, x0, x1, fill)


class Canvas:
    def __init__(self):
        self.px = bytearray(bytes(WALL) * (W * H))
        self.d = _Rect(self)

    def span(self, y, x0, x1, col):
        x0 = max(0, int(x0)); x1 = min(W, int(x1))
        if x1 <= x0 or y < 0 or y >= H:
            return
        i = (y * W + x0) * 3
        self.px[i:i + (x1 - x0) * 3] = bytes(col) * (x1 - x0)

    def _ellipse_fill(self, box, col):
        x0, y0, x1, y1 = [v * S for v in box]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = max(1.0, (x1 - x0) / 2), max(1.0, (y1 - y0) / 2)
        for y in range(int(y0), int(y1) + 1):
            t = (y - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(y, cx - dx, cx + dx, col)

    def ell(self, box, fill, outline=INK, width=7):
        if outline:
            self._ellipse_fill(box, outline)
            inner = [box[0] + width, box[1] + width, box[2] - width, box[3] - width]
            self._ellipse_fill(inner, fill)
        else:
            self._ellipse_fill(box, fill)

    def _rrect_fill(self, box, rad, col):
        x0, y0, x1, y1 = [v * S for v in box]
        r = rad * S
        for y in range(int(y0), int(y1) + 1):
            dy = max(y0 + r - y, y - (y1 - r), 0)
            if dy > r:
                continue
            inset = r - math.sqrt(max(0.0, r * r - dy * dy)) if dy else 0
            self.span(y, x0 + inset, x1 - inset, col)

    def rrect(self, box, rad, fill, outline=INK, width=7):
        if outline:
            self._rrect_fill(box, rad, outline)
            inner = [box[0] + width, box[1] + width, box[2] - width, box[3] - width]
            self._rrect_fill(inner, max(1, rad - width), fill)
        else:
            self._rrect_fill(box, rad, fill)

    def poly(self, pts, fill, outline=INK, width=7):
        p = [(x * S, y * S) for x, y in pts]
        ys = [q[1] for q in p]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for (ax, ay), (bx, by) in zip(p, p[1:] + p[:1]):
                if (ay <= y < by) or (by <= y < ay):
                    xs.append(ax + (y - ay) * (bx - ax) / (by - ay))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], fill)
        if outline:
            for a, b in zip(pts, pts[1:] + pts[:1]):
                self.line([a, b], fill=outline, width=width)

    def line(self, pts, fill=INK, width=8):
        r = width * S / 2
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            ax, ay, bx, by = ax * S, ay * S, bx * S, by * S
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy) or 1.0
            steps = int(length) + 1
            for i in range(steps + 1):
                cx = ax + dx * i / steps
                cy = ay + dy * i / steps
                for y in range(int(cy - r), int(cy + r) + 1):
                    t = (y - cy) / r
                    if abs(t) < 1:
                        half = r * math.sqrt(1 - t * t)
                        self.span(y, cx - half, cx + half, fill)

    def _sector(self, box, a0, a1, col, ring_width=None):
        x0, y0, x1, y1 = [v * S for v in box]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = max(1.0, (x1 - x0) / 2), max(1.0, (y1 - y0) / 2)
        for y in range(int(y0), int(y1) + 1):
            t = (y - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            x = int(cx - dx)
            while x <= cx + dx:
                ang = math.degrees(math.atan2((y - cy) / ry, (x - cx) / rx)) % 360
                if a0 <= ang <= a1:
                    if ring_width is None:
                        self.span(y, x, cx + dx, col)
                        break
                    rr = math.hypot((x - cx) / rx, (y - cy) / ry)
                    if rr >= 1 - ring_width * S / min(rx, ry):
                        self.span(y, x, x + 1, col)
                x += 1

    def arc(self, box, a0, a1, fill=INK, width=8):
        self._sector(box, a0, a1, fill, ring_width=width)

    def pieslice(self, box, a0, a1, fill, outline=INK, width=6):
        if outline:
            self._sector(box, a0, a1, outline)
            inner = [box[0] + width, box[1] + width, box[2] - width, box[3] - width]
            self._sector(inner, a0, a1, fill)
        else:
            self._sector(box, a0, a1, fill)


def draw_kitchen(c):
    d = c.d
    # wall stripes + floor
    for x in range(0, 1024, 128):
        d.rectangle(sc([x, 0, x + 64, 760]), fill=(255, 233, 194))
    d.rectangle(sc([0, 752, 1024, 1024]), fill=FLOOR)
    for y in (812, 884, 956):
        c.line([(0, y), (1024, y)], fill=(170, 108, 62), width=5)
    for x in range(-200, 1100, 220):
        c.line([(x, 1024), (x + 90, 752)], fill=(170, 108, 62), width=5)
    c.line([(0, 752), (1024, 752)], fill=INK, width=8)
    # rug
    c.ell([90, 880, 700, 1010], fill=(178, 66, 70), width=7)
    c.ell([150, 902, 640, 988], fill=(214, 96, 92), outline=None)
    # open window, night sky, moon (the intruder's way in)
    c.rrect([52, 52, 330, 372], 18, fill=(38, 52, 96), width=10)
    c.ell([238, 82, 306, 150], fill=(255, 240, 170), outline=None)
    c.ell([218, 74, 282, 142], fill=(38, 52, 96), outline=None)
    for x, y in [(96, 110), (150, 76), (196, 150), (110, 210), (262, 220), (86, 300)]:
        c.line([(x - 12, y), (x + 12, y)], fill=(255, 240, 170), width=6)
        c.line([(x, y - 12), (x, y + 12)], fill=(255, 240, 170), width=6)
    c.line([(191, 52), (191, 372)], width=9)
    c.line([(52, 212), (330, 212)], width=9)
    # curtain blown inward
    c.poly([(330, 52), (424, 96), (386, 250), (330, 330)], fill=TEAL)
    c.poly([(52, 52), (118, 52), (92, 330), (52, 330)], fill=TEAL)
    # paw-print trail from window to counter
    for x, y, r in [(300, 700, 16), (410, 736, 16), (530, 712, 16), (640, 744, 16)]:
        c.ell([x - r, y - r * 0.8, x + r, y + r * 0.8], fill=(150, 92, 52), outline=None)
        for dx in (-18, 0, 18):
            c.ell([x + dx - 7, y - 26, x + dx + 7, y - 12], fill=(150, 92, 52), outline=None)
    # wall cabinets top right
    c.rrect([560, 56, 990, 238], 16, fill=(96, 164, 168), width=9)
    for x in (703, 846):
        c.line([(x, 56), (x, 238)], width=7)
    for x in (668, 811, 954):
        c.ell([x - 13, 132, x + 13, 158], fill=(255, 205, 84))
    # counter (right) with cabinet doors
    c.rrect([586, 560, 1024, 622], 14, fill=(255, 250, 238), width=9)
    d.rectangle(sc([606, 622, 1024, 940]), fill=(70, 138, 148))
    c.line([(606, 622), (606, 940)], width=8)
    c.line([(606, 940), (1024, 940)], width=8)
    for x in (746, 886):
        c.line([(x, 622), (x, 940)], width=7)
    for x in (712, 852, 982):
        c.line([(x, 668), (x + 44, 668)], fill=(255, 205, 84), width=11)
    # tipped cookie jar spilling cookies on the counter
    c.poly([(866, 446), (1002, 498), (972, 584), (840, 534)], fill=(196, 228, 232))
    c.ell([828, 438, 900, 548], fill=(150, 200, 208))
    c.ell([850, 470, 878, 518], fill=(92, 60, 36), outline=None)
    c.line([(906, 470), (962, 562)], fill=(255, 255, 255), width=12)
    for x, y in [(820, 548), (782, 562), (742, 546), (862, 566), (706, 564)]:
        c.ell([x - 30, y - 15, x + 30, y + 15], fill=(222, 164, 92))
        for dx, dy in [(-12, -3), (4, 4), (15, -5)]:
            c.ell([x + dx - 5, y + dy - 5, x + dx + 5, y + dy + 5],
                  fill=(92, 60, 36), outline=None)
    # cheese wedge + sausage string waiting on the counter
    c.poly([(636, 560), (716, 560), (716, 502)], fill=(255, 196, 64))
    for x, y, r in [(690, 536, 12), (664, 548, 8), (704, 516, 7)]:
        c.ell([x - r, y - r, x + r, y + r], fill=(232, 158, 40), outline=None)
    for i in range(4):
        x = 928 + i * 4
        y = 392 + i * 38
        c.ell([x - 34, y - 20, x + 34, y + 20], fill=(196, 84, 66))
    c.line([(928, 366), (940, 392)], width=6)


def draw_dog(c):
    # wagging tail + motion arcs
    c.poly([(246, 720), (118, 792), (142, 852), (252, 800)], fill=DOG_D)
    c.ell([104, 778, 190, 862], fill=BELLY)
    for r in (52, 88):
        c.arc([150 - r, 726 - r, 150 + r, 726 + r], 110, 220, fill=INK, width=7)
    # hind legs + big feet
    c.poly([(268, 760), (352, 760), (344, 918), (252, 918)], fill=DOG)
    c.poly([(392, 760), (478, 760), (500, 918), (410, 918)], fill=DOG)
    c.ell([196, 892, 392, 962], fill=DOG)
    c.ell([392, 892, 588, 962], fill=DOG)
    for x in (268, 322, 464, 518):
        c.line([(x, 906), (x, 940)], width=6)
    # round body + belly
    c.ell([208, 420, 560, 830], fill=DOG, width=9)
    c.ell([286, 540, 492, 800], fill=BELLY, outline=None)
    # left arm raised in a proud thumbs-up, clear of the ear
    c.poly([(262, 540), (108, 452), (150, 380), (322, 478)], fill=DOG)
    c.ell([52, 330, 182, 462], fill=DOG)
    c.rrect([118, 252, 172, 360], 26, fill=DOG)  # thumb
    for x in (88, 122):
        c.line([(x, 368), (x, 426)], width=6)
    # right arm stretched out, palm up: boosting the raccoon
    c.line([(500, 566), (648, 584)], fill=INK, width=86)
    c.line([(500, 566), (648, 584)], fill=DOG, width=70)
    c.ell([612, 522, 744, 616], fill=DOG)
    for x in (648, 688, 722):
        c.line([(x, 540), (x - 4, 582)], width=6)
    # floppy ears
    c.poly([(268, 220), (176, 268), (196, 452), (286, 420)], fill=DOG_D)
    c.poly([(462, 214), (556, 276), (528, 452), (444, 414)], fill=DOG_D)
    # big dopey head
    c.ell([232, 150, 520, 486], fill=DOG, width=9)
    # guard cap, tilted, with a star badge (no lettering)
    c.pieslice([238, 92, 514, 300], 180, 360, fill=(52, 84, 140))
    c.poly([(226, 196), (540, 168), (560, 208), (244, 240)], fill=(36, 60, 104))
    cx, cy = 376, 142
    star = []
    import math
    for i in range(10):
        r = 34 if i % 2 == 0 else 15
        a = -math.pi / 2 + i * math.pi / 5
        star.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    c.poly(star, fill=(255, 205, 64), width=5)
    # muzzle, huge grin, tongue lolling
    c.ell([286, 330, 478, 486], fill=BELLY)
    c.ell([338, 330, 426, 392], fill=(70, 44, 40))
    c.ell([356, 340, 392, 362], fill=(150, 110, 104), outline=None)
    c.arc([292, 356, 472, 500], 15, 165, width=10)
    c.poly([(356, 448), (424, 448), (414, 540), (366, 540)], fill=PINK)
    c.line([(390, 462), (390, 524)], fill=(214, 92, 120), width=6)
    # happy closed eyes (proud arcs) + raised brows
    c.arc([272, 252, 348, 318], 200, 340, width=11)
    c.arc([414, 252, 490, 318], 200, 340, width=11)
    c.arc([268, 222, 352, 282], 205, 335, fill=DOG_D, width=9)
    c.arc([410, 222, 494, 282], 205, 335, fill=DOG_D, width=9)
    # rosy cheeks + freckles
    c.ell([252, 360, 316, 404], fill=(248, 168, 140), outline=None)
    c.ell([448, 360, 512, 404], fill=(248, 168, 140), outline=None)
    # collar with round badge
    c.arc([262, 400, 500, 560], 25, 155, fill=RED, width=30)
    c.ell([350, 488, 412, 550], fill=(255, 205, 64))
    c.ell([368, 506, 394, 532], fill=(255, 232, 150), outline=None)


def draw_raccoon(c):
    # striped tail curling behind, tip up in triumph
    c.poly([(636, 500), (540, 470), (516, 392), (584, 372), (660, 452)], fill=GREY)
    for pts in [[(560, 452), (616, 486)], [(540, 410), (600, 440)], [(548, 376), (606, 404)]]:
        c.line(pts, fill=GREY_D, width=20)
    # body perched on the dog's palm
    c.ell([606, 372, 786, 566], fill=GREY, width=8)
    c.ell([648, 442, 748, 552], fill=(226, 228, 234), outline=None)
    # little feet dangling off the palm
    c.ell([612, 536, 684, 584], fill=GREY_D)
    c.ell([716, 536, 788, 584], fill=GREY_D)
    # ears
    c.poly([(626, 300), (612, 224), (690, 262)], fill=GREY)
    c.poly([(748, 262), (822, 220), (812, 302)], fill=GREY)
    c.poly([(636, 282), (632, 246), (666, 266)], fill=PINK, outline=None)
    c.poly([(764, 266), (798, 242), (798, 282)], fill=PINK, outline=None)
    # head with bandit mask
    c.ell([606, 252, 832, 452], fill=GREY, width=8)
    c.poly([(606, 330), (700, 300), (832, 322), (832, 378), (716, 402), (606, 386)],
           fill=GREY_D, outline=None)
    c.ell([662, 372, 782, 452], fill=(238, 238, 242), outline=None)
    # smug half-lidded eyes looking sideways at the loot
    c.ell([652, 322, 706, 366], fill=(255, 255, 255), width=5)
    c.ell([736, 322, 790, 366], fill=(255, 255, 255), width=5)
    c.ell([676, 332, 702, 360], fill=INK, outline=None)
    c.ell([760, 332, 786, 360], fill=INK, outline=None)
    c.line([(648, 326), (710, 320)], width=9)
    c.line([(732, 320), (794, 326)], width=9)
    # nose + self-satisfied smirk, cookie crumb on cheek
    c.ell([700, 386, 744, 420], fill=(52, 44, 48))
    c.arc([668, 392, 762, 462], 20, 130, width=8)
    c.ell([640, 396, 660, 416], fill=(222, 164, 92), outline=None)
    # one arm reaching into the cookie jar
    c.line([(756, 452), (858, 496)], fill=INK, width=64)
    c.line([(756, 452), (858, 496)], fill=GREY, width=48)
    c.ell([828, 458, 902, 530], fill=GREY_D)
    # other arm hugging a stack of stolen snacks
    c.poly([(640, 430), (560, 500), (604, 552), (680, 492)], fill=GREY)
    c.ell([540, 486, 620, 560], fill=GREY_D)
    # cookie stack + donut in its grip
    for i, y in enumerate((470, 438, 406)):
        c.ell([548, y, 648, y + 36], fill=(222, 164, 92))
        for dx in (576, 606, 628):
            c.ell([dx - 5, y + 12, dx + 5, y + 22], fill=(92, 60, 36), outline=None)
    c.ell([566, 330, 650, 412], fill=(244, 150, 180))
    c.ell([592, 356, 624, 388], fill=WALL)
    for x, y in [(586, 348), (622, 344), (634, 376), (584, 384)]:
        c.line([(x - 8, y), (x + 8, y + 6)], fill=(255, 255, 255), width=6)


def draw_extras(c):
    # hearts of pure friendship floating between them
    for cx, cy, r in [(560, 240, 26), (640, 168, 19), (486, 140, 16)]:
        c.ell([cx - r, cy - r * 0.7, cx, cy + r * 0.3], fill=RED, outline=None)
        c.ell([cx, cy - r * 0.7, cx + r, cy + r * 0.3], fill=RED, outline=None)
        c.poly([(cx - r * 0.92, cy), (cx + r * 0.92, cy), (cx, cy + r * 1.25)],
               fill=RED, outline=None)
    # sparkle bursts around the loot
    for x, y in [(864, 272), (906, 420), (560, 330), (966, 330)]:
        c.line([(x - 20, y), (x + 20, y)], fill=(255, 178, 44), width=8)
        c.line([(x, y - 20), (x, y + 20)], fill=(255, 178, 44), width=8)
    # crumbs raining onto the floor
    for x, y in [(560, 700), (500, 790), (600, 850), (430, 880), (660, 970)]:
        c.ell([x - 11, y - 11, x + 11, y + 11], fill=(222, 164, 92))
    # a fallen cookie at the dog's feet: the guard's cut
    c.ell([470, 930, 566, 982], fill=(222, 164, 92))
    for x, y in [(496, 950), (528, 958), (512, 940)]:
        c.ell([x - 6, y - 6, x + 6, y + 6], fill=(92, 60, 36), outline=None)


def draw_scene(c):
    draw_kitchen(c)
    draw_dog(c)
    draw_raccoon(c)
    draw_extras(c)


def write_png(px, path):
    """Downsample the 2x buffer to 1024x1024 and write a PNG with zlib."""
    out_w = out_h = 1024
    raw = bytearray()
    for y in range(out_h):
        raw.append(0)
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        for x in range(out_w):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            for ch in range(3):
                raw.append((px[i0 + ch] + px[i0 + 3 + ch] +
                            px[i1 + ch] + px[i1 + 3 + ch] + 2) // 4)

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", out_w, out_h, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    c = Canvas()
    draw_scene(c)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    write_png(c.px, OUT)
    os.chmod(OUT, 0o644)


if __name__ == "__main__":
    main()
