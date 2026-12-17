#!/usr/bin/env python3
"""One Image: A Friendly Robot Trying to Bake Bread.

Pure-stdlib program: draws a square 1024x1024 PNG of a tiny, earnest
kitchen robot (chef hat, flour dust) proudly holding a hilariously
lopsided sourdough loaf, and writes it to /output/entry.png.

No third-party libraries: the PNG is encoded by hand with zlib/struct.
Deterministic (seeded RNG), no network, no input files.
"""

import math
import os
import random
import struct
import zlib

W = 1024
H = 1024


def C(r, g, b):
    return bytes((r, g, b))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, color):
        """Fill a horizontal run on one scanline (C-speed slice assign)."""
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W, int(x1))
        if x1 <= x0:
            return
        row = y * W * 3
        self.px[row + x0 * 3: row + x1 * 3] = color * (x1 - x0)

    def rect(self, x0, y0, x1, y1, color):
        for y in range(max(0, int(y0)), min(H, int(y1))):
            self.span(y, x0, x1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        for y in range(max(0, int(cy - ry)), min(H, int(cy + ry) + 1)):
            dy = (y - cy) / ry
            dx = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
            self.span(y, cx - dx, cx + dx + 1, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def rounded_rect(self, x0, y0, x1, y1, r, color):
        self.rect(x0 + r, y0, x1 - r, y1, color)
        self.rect(x0, y0 + r, x1, y1 - r, color)
        self.circle(x0 + r, y0 + r, r, color)
        self.circle(x1 - r, y0 + r, r, color)
        self.circle(x0 + r, y1 - r, r, color)
        self.circle(x1 - r, y1 - r, r, color)

    def polygon(self, pts, color):
        """Scanline polygon fill."""
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(H, int(max(ys)) + 1)):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    t = (y - y0) / (y1 - y0)
                    xs.append(x0 + t * (x1 - x0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1] + 1, color)

    def thick_line(self, x0, y0, x1, y1, w, color):
        steps = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        for i in range(steps + 1):
            t = i / steps
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t
            self.circle(int(x), int(y), w // 2, color)

    def blend_circle(self, cx, cy, r, color, alpha):
        """Soft translucent circle (used for flour puffs / glow)."""
        for y in range(max(0, cy - r), min(H, cy + r + 1)):
            dy = (y - cy) / r
            dx = r * math.sqrt(max(0.0, 1.0 - dy * dy))
            x0 = max(0, int(cx - dx))
            x1 = min(W, int(cx + dx) + 1)
            row = y * W * 3
            for x in range(x0, x1):
                i = row + x * 3
                for k in range(3):
                    self.px[i + k] = int(
                        self.px[i + k] * (1 - alpha) + color[k] * alpha)

    def arc(self, cx, cy, r, a0, a1, w, color):
        steps = int(abs(a1 - a0) * r / 6) + 4
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            x = cx + r * math.cos(a)
            y = cy + r * math.sin(a)
            self.circle(int(x), int(y), w // 2, color)


# ---------------------------------------------------------------- font
# Minimal 5x7 bitmap font, just the glyphs the speech bubble needs.
FONT = {
    'I': [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    'a': [".....", ".....", ".###.", "....#", ".####", "#...#", ".###."],
    'b': ["#....", "#....", "####.", "#...#", "#...#", "#...#", "####."],
    'd': ["....#", "....#", ".####", "#...#", "#...#", "#...#", ".####"],
    'e': [".....", ".....", ".###.", "#...#", "#####", "#....", ".###."],
    'f': ["..##.", ".#...", ".#...", "####.", ".#...", ".#...", ".#..."],
    'i': [".....", "..#..", ".....", ".##..", "..#..", "..#..", ".###."],
    'k': ["#....", "#...#", "#..#.", "###..", "#..#.", "#...#", "#...#"],
    'l': [".##..", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    'm': [".....", ".....", "##.#.", "#.#.#", "#.#.#", "#.#.#", "#.#.#"],
    's': [".....", ".....", ".####", "#....", ".###.", "....#", "####."],
    't': ["..#..", "..#..", "####.", "..#..", "..#..", "..#..", "..#.."],
    'y': [".....", ".....", "#...#", "#...#", ".####", "....#", ".###."],
    'o': [".....", ".....", ".###.", "#...#", "#...#", "#...#", ".###."],
    'u': [".....", ".....", "#...#", "#...#", "#...#", "#...#", ".###."],
    'r': [".....", ".....", "#.##.", "##..#", "#....", "#....", "#...."],
    '!': ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    ' ': [".....", ".....", ".....", ".....", ".....", ".....", "....."],
}


def draw_text(cv, text, x, y, scale, color):
    cx = x
    for ch in text:
        g = FONT.get(ch, FONT[' '])
        for r, row in enumerate(g):
            for c, bit in enumerate(row):
                if bit == '#':
                    cv.rect(cx + c * scale, y + r * scale,
                            cx + (c + 1) * scale, y + (r + 1) * scale, color)
        cx += 6 * scale


def text_width(text, scale):
    return (6 * len(text) - 1) * scale


# ---------------------------------------------------------------- scene
def draw(cv):
    rng = random.Random(20261217)

    # --- warm kitchen wall: vertical gradient
    top = (255, 233, 184)
    bot = (246, 201, 143)
    for y in range(H):
        t = y / (H - 1)
        col = C(int(top[0] + (bot[0] - top[0]) * t),
                int(top[1] + (bot[1] - top[1]) * t),
                int(top[2] + (bot[2] - top[2]) * t))
        cv.span(y, 0, W, col)

    # --- soft glow behind the robot
    cv.blend_circle(512, 540, 360, C(255, 248, 220), 0.45)

    # --- oven (right background)
    cv.rounded_rect(720, 200, 990, 740, 28, C(122, 132, 148))
    cv.rounded_rect(736, 216, 974, 724, 20, C(148, 158, 174))
    # oven window: warm glowing glass
    for y in range(300, 560):
        t = (y - 300) / 260
        col = C(int(255 - 40 * t), int(170 - 30 * t), int(60 + 20 * t))
        cv.span(y, 768, 942, col)
    cv.rounded_rect(768, 300, 942, 560, 14, C(255, 170, 60))
    cv.rect(768, 300, 942, 316, C(255, 200, 110))
    # oven handle + knobs
    cv.rounded_rect(760, 250, 950, 272, 10, C(70, 78, 90))
    for kx in (800, 855, 910):
        cv.circle(kx, 620, 16, C(70, 78, 90))
        cv.circle(kx, 620, 9, C(220, 228, 236))

    # --- wooden counter
    for y in range(820, H):
        t = (y - 820) / (H - 820)
        col = C(int(176 - 40 * t), int(123 - 28 * t), int(69 - 16 * t))
        cv.span(y, 0, W, col)
    cv.rect(0, 820, W, 830, C(201, 143, 82))
    # counter plank seams
    for sx in (256, 512, 768):
        cv.rect(sx, 830, sx + 3, H, C(140, 96, 52))

    # --- flour sack (left) with FLOUR label
    cv.polygon([(96, 700), (150, 668), (196, 668), (236, 700),
                (240, 820), (92, 820)], C(244, 238, 222))
    cv.polygon([(150, 668), (172, 640), (196, 668)], C(232, 224, 204))
    cv.thick_line(146, 672, 200, 672, 6, C(180, 140, 90))
    draw_text(cv, "flour", 112, 728, 3, C(120, 90, 60))

    # --- rolling pin (right)
    cv.rounded_rect(792, 852, 968, 884, 16, C(196, 148, 92))
    cv.circle(792, 868, 16, C(170, 122, 70))
    cv.circle(968, 868, 16, C(170, 122, 70))
    cv.rect(772, 862, 792, 874, C(120, 84, 48))
    cv.rect(968, 862, 988, 874, C(120, 84, 48))

    # --- soft shadow under the robot
    cv.blend_circle(512, 828, 190, C(120, 80, 40), 0.25)
    cv.ellipse(512, 826, 185, 26, C(110, 72, 36))

    # --- robot legs + feet
    cv.rounded_rect(442, 742, 490, 812, 12, C(55, 150, 141))
    cv.rounded_rect(534, 742, 582, 812, 12, C(55, 150, 141))
    cv.rounded_rect(428, 796, 498, 824, 12, C(44, 120, 113))
    cv.rounded_rect(526, 796, 596, 824, 12, C(44, 120, 113))

    # --- robot body
    cv.rounded_rect(380, 520, 644, 762, 46, C(79, 184, 173))
    cv.rounded_rect(396, 536, 628, 746, 36, C(94, 200, 189))
    # belly panel + buttons
    cv.rounded_rect(452, 600, 572, 736, 24, C(216, 243, 238))
    for by, bc in ((636, C(232, 90, 90)), (676, C(250, 190, 60)),
                   (716, C(90, 180, 90))):
        cv.circle(512, by, 13, bc)
        cv.circle(512, by, 7, C(255, 255, 255))
    # apron strings
    cv.thick_line(396, 560, 452, 600, 5, C(240, 240, 240))
    cv.thick_line(628, 560, 572, 600, 5, C(240, 240, 240))

    # --- robot arms reaching to the loaf
    cv.thick_line(392, 600, 420, 640, 30, C(55, 150, 141))
    cv.thick_line(632, 600, 604, 640, 30, C(55, 150, 141))
    cv.circle(420, 644, 20, C(55, 150, 141))  # hands
    cv.circle(604, 644, 20, C(55, 150, 141))

    # --- robot head
    cv.rounded_rect(400, 330, 624, 545, 60, C(79, 184, 173))
    cv.rounded_rect(414, 344, 610, 531, 50, C(94, 200, 189))
    # face screen
    cv.rounded_rect(432, 372, 592, 506, 30, C(31, 46, 53))
    # big happy eyes
    for ex in (478, 546):
        cv.ellipse(ex, 424, 26, 34, C(255, 255, 255))
        cv.circle(ex, 432, 13, C(20, 30, 36))
        cv.circle(ex - 5, 424, 5, C(255, 255, 255))
    # proud smile
    cv.arc(512, 452, 34, math.radians(20), math.radians(160), 9, C(255, 255, 255))
    # rosy cheeks
    cv.blend_circle(448, 478, 16, C(255, 120, 120), 0.55)
    cv.blend_circle(576, 478, 16, C(255, 120, 120), 0.55)

    # --- chef hat (puffy white, sitting proud on the head)
    cv.ellipse(448, 322, 62, 40, C(255, 255, 255))
    cv.ellipse(512, 306, 72, 48, C(255, 255, 255))
    cv.ellipse(576, 322, 62, 40, C(255, 255, 255))
    cv.rect(436, 318, 588, 348, C(255, 255, 255))
    cv.rect(436, 340, 588, 348, C(222, 226, 216))
    # flour dust on the hat
    for _ in range(14):
        cv.circle(rng.randint(450, 574), rng.randint(288, 330), 3,
                  C(240, 236, 228))

    # --- the lopsided sourdough loaf, held proudly at chest height
    # crust shadow layer, then golden body made of drooping blobs
    cv.ellipse(512, 648, 208, 116, C(160, 100, 32))
    cv.ellipse(648, 692, 112, 82, C(160, 100, 32))
    cv.ellipse(512, 644, 198, 108, C(224, 164, 74))
    cv.ellipse(640, 688, 104, 74, C(224, 164, 74))
    cv.ellipse(420, 606, 92, 66, C(232, 176, 88))
    cv.ellipse(512, 636, 170, 88, C(238, 186, 96))
    # score slashes on the crust: short diagonal cuts, not arcs
    cv.thick_line(448, 596, 486, 622, 9, C(138, 90, 30))
    cv.thick_line(516, 592, 554, 618, 9, C(138, 90, 30))
    cv.thick_line(584, 612, 620, 640, 8, C(138, 90, 30))
    # flour dust on the loaf
    for _ in range(26):
        cv.circle(rng.randint(360, 680), rng.randint(560, 640), 3,
                  C(250, 244, 232))
    # a crack where the loaf leans
    cv.thick_line(600, 700, 640, 730, 6, C(138, 90, 30))

    # --- steam wisps rising from the warm loaf, curving outward so the
    # face stays clear (the old curls draped over the face like noodles)
    for sx, drift in ((420, -1), (604, 1)):
        for i in range(18):
            t = i / 17
            x = sx + int(drift * (6 + t * 22) + 6 * math.sin(t * 3.0))
            y = 556 - int(t * 62)
            cv.circle(x, y, 5, C(255, 250, 238))

    # --- flour dust on the robot (head, shoulders, arms)
    for _ in range(40):
        cv.circle(rng.randint(410, 614), rng.randint(340, 380), 3,
                  C(250, 246, 238))
    for _ in range(24):
        cv.circle(rng.randint(386, 638), rng.randint(524, 560), 3,
                  C(250, 246, 238))
    # flour puffs drifting in the air
    for _ in range(10):
        cv.blend_circle(rng.randint(300, 724), rng.randint(240, 500),
                        rng.randint(10, 22), C(255, 252, 244), 0.35)
    # flour sprinkled on the counter
    for _ in range(60):
        cv.circle(rng.randint(60, 964), rng.randint(836, 1000), 3,
                  C(250, 244, 230))

    # --- speech bubble: the robot's proud claim
    cv.rounded_rect(64, 92, 336, 232, 26, C(255, 255, 255))
    cv.polygon([(300, 228), (344, 300), (268, 232)], C(255, 255, 255))
    cv.rounded_rect(64, 92, 336, 232, 26, C(255, 255, 255))
    line1 = "I baked it"
    line2 = "myself!"
    s = 3
    draw_text(cv, line1, 200 - text_width(line1, s) // 2, 122, s, C(51, 51, 51))
    draw_text(cv, line2, 200 - text_width(line2, s) // 2, 168, s, C(51, 51, 51))


def write_png(cv, path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)  # filter: none
        raw += cv.px[y * W * 3:(y + 1) * W * 3]
    comp = zlib.compress(bytes(raw), 6)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    if not os.path.isdir(os.path.dirname(out) or "."):
        out = "entry.png"
    cv = Canvas()
    draw(cv)
    size = write_png(cv, out)
    print("wrote %s (%d bytes)" % (out, size))


if __name__ == "__main__":
    main()
