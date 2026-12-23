#!/usr/bin/env python3
"""Corgi Astronaut Slurping Ramen in Zero Gravity.

A single 1024x1024 PNG drawn entirely with the Python standard library:
a tiny scanline rasteriser (ellipses, polygons, capsules, arcs, gradients)
rendered at 2x and box-downscaled for antialiasing, plus a hand-written
PNG encoder (zlib + struct). No Pillow, no numpy, no assets.

The scene: a cheerful corgi in a white/teal spacesuit floats in a cabin,
visor flipped open, slurping instant ramen from a floating red cup. In
zero gravity the noodles do not fall -- they spiral through the air from
the chopsticks straight into the corgi's mouth, while broth droplets,
spring-onion rings and a halved egg drift around. A big round window
behind shows Earth and stars.
"""

import math
import os
import struct
import zlib

SIZE = 1024
SS = 2  # supersampling factor; everything is drawn at SIZE*SS then shrunk


class Canvas:
    """RGB raster with span-based fills; coordinates are in final pixels."""

    def __init__(self, size=SIZE, ss=SS):
        self.size = size
        self.ss = ss
        self.w = size * ss
        self.h = size * ss
        self.px = bytearray(self.w * self.h * 3)
        self.clip = None  # optional (cx, cy, r) circular clip, final coords

    # -- low level -----------------------------------------------------
    def _span(self, y, x0, x1, color):
        """Fill horizontal span [x0, x1] on scaled row y."""
        if y < 0 or y >= self.h:
            return
        if self.clip is not None:
            cx, cy, r = (v * self.ss for v in self.clip)
            dy = y - cy
            if abs(dy) > r:
                return
            half = math.sqrt(r * r - dy * dy)
            x0 = max(x0, int(cx - half))
            x1 = min(x1, int(cx + half))
        x0 = max(x0, 0)
        x1 = min(x1, self.w - 1)
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if len(color) == 3:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            a = color[3] / 255.0
            ia = 1.0 - a
            r, g, b = color[0], color[1], color[2]
            px = self.px
            for i in range(base, base + n * 3, 3):
                px[i] = int(r * a + px[i] * ia)
                px[i + 1] = int(g * a + px[i + 1] * ia)
                px[i + 2] = int(b * a + px[i + 2] * ia)

    def _blend_px(self, x, y, color):
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        if self.clip is not None:
            cx, cy, r = (v * self.ss for v in self.clip)
            if (x - cx) ** 2 + (y - cy) ** 2 > r * r:
                return
        i = (y * self.w + x) * 3
        if len(color) == 3:
            self.px[i:i + 3] = bytes(color)
        else:
            a = color[3] / 255.0
            ia = 1.0 - a
            self.px[i] = int(color[0] * a + self.px[i] * ia)
            self.px[i + 1] = int(color[1] * a + self.px[i + 1] * ia)
            self.px[i + 2] = int(color[2] * a + self.px[i + 2] * ia)

    # -- shapes (final-image coordinates) ------------------------------
    def vgradient(self, top, bottom):
        for y in range(self.h):
            t = y / max(1, self.h - 1)
            c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self._span(y, 0, self.w - 1, c)

    def ellipse(self, cx, cy, rx, ry, color, outline=None, ow=5):
        if outline is not None:
            self.ellipse(cx, cy, rx, ry, outline)
            self.ellipse(cx, cy, max(1, rx - ow), max(1, ry - ow), color)
            return
        s = self.ss
        cx, cy, rx, ry = cx * s, cy * s, rx * s, ry * s
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            self._span(y, int(cx - half), int(cx + half), color)

    def circle(self, cx, cy, r, color, outline=None, ow=5):
        self.ellipse(cx, cy, r, r, color, outline=outline, ow=ow)

    def rect(self, x, y, w, h, color):
        s = self.ss
        for yy in range(int(y * s), int((y + h) * s)):
            self._span(yy, int(x * s), int((x + w) * s) - 1, color)

    def rrect(self, x, y, w, h, rad, color, outline=None, ow=5):
        if outline is not None:
            self.rrect(x, y, w, h, rad, outline)
            self.rrect(x + ow, y + ow, w - 2 * ow, h - 2 * ow,
                       max(1, rad - ow), color)
            return
        s = self.ss
        for yy in range(int(y * s), int((y + h) * s)):
            fy = yy / s
            inset = 0.0
            if fy < y + rad:
                d = (y + rad) - fy
                inset = rad - math.sqrt(max(0.0, rad * rad - d * d))
            elif fy > y + h - rad:
                d = fy - (y + h - rad)
                inset = rad - math.sqrt(max(0.0, rad * rad - d * d))
            self._span(yy, int((x + inset) * s), int((x + w - inset) * s) - 1,
                       color)

    def polygon(self, pts, color, outline=None, ow=5):
        if outline is not None:
            # cheap outline: thick polyline around the filled shape
            self.polygon(pts, color)
            self.polyline(list(pts) + [pts[0]], ow * 2, outline)
            return
        s = self.ss
        pts = [(x * s, y * s) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, int(nodes[i]), int(nodes[i + 1]), color)

    def capsule(self, x1, y1, x2, y2, width, color):
        """Thick line with round caps (arms, legs, chopsticks, noodles)."""
        s = self.ss
        x1, y1, x2, y2 = x1 * s, y1 * s, x2 * s, y2 * s
        r = width * s / 2.0
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy or 1.0
        for y in range(int(min(y1, y2) - r), int(max(y1, y2) + r) + 1):
            # find the x-interval of this row within r of the segment by
            # scanning candidate spans around the projected centre
            t = max(0.0, min(1.0, ((y - y1) * dy) / length2)) if dy else 0.0
            # sample the row coarsely to bound, then fill exact runs
            lo = int(min(x1, x2) - r)
            hi = int(max(x1, x2) + r)
            run_start = None
            for x in range(lo, hi + 2):
                inside = False
                if x <= hi:
                    tt = ((x - x1) * dx + (y - y1) * dy) / length2
                    tt = max(0.0, min(1.0, tt))
                    px_ = x1 + tt * dx
                    py_ = y1 + tt * dy
                    inside = (x - px_) ** 2 + (y - py_) ** 2 <= r * r
                if inside and run_start is None:
                    run_start = x
                elif not inside and run_start is not None:
                    self._span(y, run_start, x - 1, color)
                    run_start = None
            _ = t  # (kept for clarity; exact test above decides)

    def polyline(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                         width, color)
        for x, y in pts:
            self.circle(x, y, width / 2.0, color)

    def arc(self, cx, cy, r, width, a0, a1, color):
        """Ring sector; angles in degrees, 0 = east, growing clockwise."""
        s = self.ss
        cx, cy, r = cx * s, cy * s, r * s
        half = width * s / 2.0
        for y in range(int(cy - r - half), int(cy + r + half) + 1):
            run_start = None
            lo = int(cx - r - half)
            hi = int(cx + r + half)
            for x in range(lo, hi + 2):
                inside = False
                if x <= hi:
                    d = math.hypot(x - cx, y - cy)
                    if abs(d - r) <= half:
                        ang = math.degrees(math.atan2(y - cy, x - cx)) % 360
                        lo_a, hi_a = a0 % 360, a1 % 360
                        inside = (lo_a <= ang <= hi_a) if lo_a <= hi_a \
                            else (ang >= lo_a or ang <= hi_a)
                if inside and run_start is None:
                    run_start = x
                elif not inside and run_start is not None:
                    self._span(y, run_start, x - 1, color)
                    run_start = None

    def sparkle(self, cx, cy, r, color):
        self.polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28),
                      (cx + r, cy), (cx + r * 0.28, cy + r * 0.28),
                      (cx, cy + r), (cx - r * 0.28, cy + r * 0.28),
                      (cx - r, cy), (cx - r * 0.28, cy - r * 0.28)], color)

    # -- output ----------------------------------------------------------
    def downscale(self):
        """Box-average the supersampled buffer to final size."""
        s, w, size = self.ss, self.w, self.size
        out = bytearray(size * size * 3)
        px = self.px
        area = s * s
        for y in range(size):
            for x in range(size):
                r = g = b = 0
                for dy in range(s):
                    base = ((y * s + dy) * w + x * s) * 3
                    for dx in range(s):
                        i = base + dx * 3
                        r += px[i]
                        g += px[i + 1]
                        b += px[i + 2]
                o = (y * size + x) * 3
                out[o] = r // area
                out[o + 1] = g // area
                out[o + 2] = b // area
        return out


def write_png(path, size, rgb):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    stride = size * 3
    for y in range(size):
        raw.append(0)  # filter: none
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# ----------------------------------------------------------------------
# Palette
INK = (26, 32, 52)          # consistent dark outline
ORANGE = (232, 138, 60)     # corgi coat
ORANGE_D = (198, 104, 38)
CREAM = (255, 246, 230)
PINK = (244, 150, 160)
SUIT = (244, 248, 250)
SUIT_SHADE = (178, 198, 216, 90)
TEAL = (24, 150, 158)
TEAL_D = (16, 104, 116)
RED = (214, 48, 52)
RED_D = (164, 30, 40)
NOODLE = (250, 205, 84)
BROTH = (238, 140, 52)
BROWN = (146, 96, 52)
GREEN = (84, 190, 96)


def draw_cabin(c):
    c.vgradient((13, 18, 43), (32, 52, 88))
    # soft wall panels and a teal glow low on the left
    c.rrect(36, 36, 330, 250, 28, (70, 96, 140, 60))
    c.rrect(36, 720, 300, 250, 28, (70, 96, 140, 50))
    c.rrect(700, 760, 288, 220, 28, (70, 96, 140, 50))
    c.ellipse(180, 930, 340, 190, (24, 150, 158, 42))
    c.ellipse(920, 90, 260, 150, (90, 120, 210, 36))
    for x, y in [(70, 70), (330, 70), (70, 250), (330, 250),
                 (70, 940), (300, 940), (730, 790), (950, 790),
                 (730, 945), (950, 945)]:
        c.circle(x, y, 7, (150, 175, 205, 140))
    # a few drifting dust motes catching the light
    for i in range(26):
        x = (i * 389 + 80) % 980 + 22
        y = (i * 271 + 60) % 940 + 30
        c.circle(x, y, 2 + (i % 3), (255, 255, 255, 70))


def draw_window(c):
    cx, cy = 742, 322
    c.circle(cx, cy, 240, (96, 118, 142), outline=INK, ow=6)
    c.circle(cx, cy, 222, TEAL_D)
    c.circle(cx, cy, 206, (8, 12, 34))
    c.clip = (cx, cy, 206)
    # stars
    for i in range(110):
        x = cx - 200 + (i * 173 + 41) % 400
        y = cy - 200 + (i * 239 + 17) % 400
        c.circle(x, y, 2 + (i % 3), (255, 255, 255, 120 + (i % 4) * 30))
    for x, y, r in [(600, 190, 13), (880, 165, 10), (905, 330, 12),
                    (575, 360, 9)]:
        c.sparkle(x, y, r, (255, 244, 200))
    # Earth, low in the window so the corgi floats "beside" it
    ex, ey, er = 800, 478, 172
    c.circle(ex, ey, er, (44, 118, 208))
    c.ellipse(ex + 60, ey + 70, 150, 110, (20, 60, 130, 110))  # night side
    for x, y, rx, ry in [(735, 405, 62, 40), (800, 455, 78, 46),
                          (700, 490, 48, 34), (855, 380, 44, 30),
                          (770, 545, 58, 36)]:
        c.ellipse(x, y, rx, ry, (62, 176, 96))
        c.ellipse(x - rx // 3, y - ry // 3, rx // 2, ry // 2, (96, 200, 110))
    for x, y, rx, ry in [(725, 438, 52, 11), (835, 502, 60, 12),
                          (775, 392, 42, 9), (712, 538, 46, 10),
                          (862, 438, 40, 9), (795, 462, 36, 8)]:
        c.ellipse(x, y, rx, ry, (255, 255, 255, 185))
    c.arc(ex, ey, er - 4, 9, 120, 320, (140, 220, 255, 190))  # atmosphere
    c.clip = None
    # rim bolts
    for i in range(12):
        a = math.radians(i * 30 + 15)
        c.circle(cx + 231 * math.cos(a), cy + 231 * math.sin(a), 8,
                 (190, 208, 224), outline=INK, ow=3)
    c.arc(cx, cy, 206, 6, 0, 360, (170, 225, 240, 120))


def onion_ring(c, x, y, r):
    c.arc(x, y, r, 7, 0, 360, GREEN)
    c.arc(x, y, r - 6, 3, 0, 360, (190, 240, 170))


def droplet(c, x, y, r, color=BROTH):
    c.circle(x, y, r, color, outline=INK, ow=3)
    c.circle(x - r // 3, y - r // 3, max(2, r // 3), (255, 255, 255, 200))


def draw_floaters_back(c):
    # halved egg drifting top-left, yolk intact in zero gravity
    c.ellipse(148, 292, 50, 39, CREAM, outline=INK, ow=5)
    c.circle(148, 292, 21, (250, 170, 40), outline=INK, ow=4)
    c.circle(141, 285, 6, (255, 255, 255, 210))
    onion_ring(c, 238, 168, 17)
    onion_ring(c, 92, 452, 14)
    droplet(c, 205, 405, 13)
    droplet(c, 108, 590, 10)
    c.sparkle(300, 105, 14, (255, 244, 200))
    c.sparkle(95, 150, 10, (255, 244, 200))


def limb(c, x1, y1, x2, y2, width):
    c.capsule(x1, y1, x2, y2, width + 13, INK)
    c.capsule(x1, y1, x2, y2, width, SUIT)
    c.capsule(x1, y1 + width * 0.22, x2, y2 + width * 0.22, width * 0.4,
              SUIT_SHADE)


def draw_corgi(c):
    # stub tail peeking out on the left
    c.circle(192, 724, 50, ORANGE, outline=INK, ow=6)
    c.circle(168, 700, 26, CREAM)
    # short floating legs with teal boots
    limb(c, 305, 795, 240, 880, 84)
    limb(c, 500, 810, 572, 888, 84)
    c.ellipse(228, 902, 64, 39, TEAL, outline=INK, ow=6)
    c.ellipse(592, 908, 64, 39, TEAL, outline=INK, ow=6)
    c.ellipse(228, 924, 64, 17, TEAL_D)
    c.ellipse(592, 930, 64, 17, TEAL_D)
    # waving left arm
    limb(c, 240, 615, 148, 505, 76)
    c.circle(138, 492, 43, ORANGE, outline=INK, ow=6)
    c.ellipse(138, 500, 20, 15, PINK)
    for dx in (-22, 0, 22):
        c.circle(138 + dx, 468, 9, PINK)
    # chubby suit body
    c.ellipse(400, 668, 228, 208, SUIT, outline=INK, ow=7)
    c.ellipse(478, 712, 168, 162, SUIT_SHADE)
    c.ellipse(398, 716, 142, 138, (216, 240, 242))
    c.arc(400, 668, 205, 5, 35, 145, (150, 175, 195))  # suit seam
    # waist belt with a gold buckle
    belt = [(400 + 196 * math.cos(math.radians(a)),
             668 + 178 * math.sin(math.radians(a))) for a in range(28, 153, 8)]
    c.polyline(belt, 30, TEAL_D)
    c.rrect(372, 824, 56, 38, 9, (250, 196, 64), outline=INK, ow=5)
    # chest control pack
    c.rrect(322, 578, 156, 108, 18, TEAL_D, outline=INK, ow=6)
    c.rrect(340, 594, 74, 42, 8, (150, 230, 240), outline=INK, ow=4)
    c.polyline([(348, 622), (364, 606), (380, 626), (396, 602), (408, 618)],
               5, TEAL_D)
    for i, col in enumerate([RED, (250, 196, 64), GREEN]):
        c.circle(442, 600 + i * 30, 11, col, outline=INK, ow=4)
    c.circle(358, 660, 13, CREAM, outline=INK, ow=4)
    c.capsule(358, 660, 366, 650, 5, RED)
    # mission patch
    c.circle(262, 632, 29, RED, outline=INK, ow=5)
    c.sparkle(262, 632, 15, CREAM)
    # collar ring the helmet sits on
    c.ellipse(400, 554, 186, 38, TEAL, outline=INK, ow=6)
    c.ellipse(400, 544, 186, 32, TEAL_D)


def draw_head(c):
    # upright corgi ears
    c.polygon([(300, 318), (262, 152), (378, 228)], ORANGE,
              outline=INK, ow=6)
    c.polygon([(500, 318), (538, 152), (422, 228)], ORANGE,
              outline=INK, ow=6)
    c.polygon([(302, 285), (285, 190), (350, 238)], PINK)
    c.polygon([(498, 285), (515, 190), (450, 238)], PINK)
    # head with white blaze and muzzle
    c.ellipse(400, 372, 156, 140, ORANGE, outline=INK, ow=7)
    c.ellipse(400, 300, 52, 78, CREAM)
    c.ellipse(400, 448, 108, 76, CREAM)
    c.ellipse(300, 420, 52, 44, ORANGE_D)   # cheek shading
    c.ellipse(500, 420, 52, 44, ORANGE_D)
    c.ellipse(400, 448, 108, 76, CREAM)
    # faint glass tint over the fur, face drawn crisp on top
    c.circle(400, 365, 216, (170, 220, 255, 26))
    # sparkling happy eyes, raised brows
    for ex in (338, 462):
        c.ellipse(ex, 368, 27, 34, (38, 30, 34))
        c.circle(ex - 9, 355, 10, (255, 255, 255))
        c.circle(ex + 10, 382, 5, (255, 255, 255, 220))
    c.arc(338, 330, 34, 9, 195, 330, ORANGE_D)
    c.arc(462, 330, 34, 9, 210, 345, ORANGE_D)
    # blush
    c.ellipse(292, 438, 30, 17, (244, 150, 160, 150))
    c.ellipse(512, 438, 30, 17, (244, 150, 160, 150))
    # nose and open slurping mouth, tilted toward the noodles
    c.ellipse(400, 432, 34, 24, (52, 38, 44), outline=INK, ow=4)
    c.ellipse(388, 424, 12, 7, (255, 255, 255, 190))
    c.ellipse(448, 482, 38, 30, (120, 34, 44), outline=INK, ow=5)
    c.rrect(424, 456, 48, 15, 6, (255, 255, 255))
    c.ellipse(452, 498, 24, 13, (240, 110, 130))
    c.arc(400, 452, 30, 6, 25, 95, INK)  # smile crease into the slurp
    # helmet: open visor ring, flipped-up flap, glass highlights
    c.arc(400, 365, 216, 17, 0, 360, (150, 205, 228))
    c.arc(400, 365, 216, 5, 0, 360, INK)
    c.arc(400, 365, 196, 20, 185, 258, (255, 255, 255, 165))
    c.arc(400, 365, 196, 12, 18, 62, (255, 255, 255, 90))
    c.polygon([(318, 172), (482, 172), (506, 126), (294, 126)], TEAL,
              outline=INK, ow=6)
    c.rrect(356, 137, 88, 24, 10, CREAM, outline=INK, ow=4)
    c.circle(400, 149, 8, RED)


def draw_ramen(c):
    # right arm reaching out toward the cup
    limb(c, 568, 645, 748, 656, 76)
    # floating instant-ramen cup
    c.polygon([(612, 508), (798, 508), (766, 668), (644, 668)], RED,
              outline=INK, ow=7)
    c.polygon([(624, 566), (786, 566), (778, 612), (632, 612)], CREAM)
    c.polygon([(650, 636), (760, 636), (766, 668), (644, 668)], RED_D)
    c.circle(705, 589, 27, RED, outline=INK, ow=4)
    c.arc(705, 589, 15, 7, 20, 330, CREAM)      # swirl logo on the band
    c.circle(705, 589, 5, CREAM)
    for x in (648, 762):                        # little noodle glyphs
        c.polyline([(x - 12, 582), (x - 4, 596), (x + 4, 582), (x + 12, 596)],
                   6, RED)
    # rim, broth and a mound of noodles
    c.ellipse(705, 508, 95, 27, CREAM, outline=INK, ow=6)
    c.ellipse(705, 508, 80, 20, BROTH)
    for x, y, rx, ry in [(668, 500, 34, 14), (712, 494, 38, 16),
                         (748, 502, 30, 13)]:
        c.ellipse(x, y, rx, ry, NOODLE, outline=INK, ow=4)
    onion_ring(c, 682, 498, 10)
    onion_ring(c, 732, 504, 9)
    droplet(c, 640, 492, 9)
    # squiggles so the mound reads as noodles, not coins
    for yy in (496, 506):
        c.polyline([(648 + i * 12, yy + (5 if i % 2 else -5))
                    for i in range(10)], 5, (222, 164, 52))
    # long chopsticks from the paw on the cup's right side, tips lifting
    # the noodles clear of the cup
    for x1, y1, x2, y2 in [(818, 652, 646, 448), (846, 630, 676, 442)]:
        c.capsule(x1, y1, x2, y2, 17, INK)
        c.capsule(x1, y1, x2, y2, 11, BROWN)
    c.circle(818, 644, 41, ORANGE, outline=INK, ow=6)
    c.ellipse(818, 654, 19, 14, PINK)
    for dx in (-20, 0, 20):
        c.circle(818 + dx, 620, 8, PINK)
    # THE GAG: noodles spiral through zero gravity into the mouth --
    # one clean loop, plus two smooth waves underneath
    loop = [(556 + 36 * math.cos(math.radians(a)),
             428 + 33 * math.sin(math.radians(a)))
            for a in range(-55, 306, 12)]
    wave1 = [(668 - i * 7, 478 + 11 * math.sin(i * 0.55))
             for i in range(29)] + [(462, 484)]
    wave2 = [(640 - i * 7, 512 + 9 * math.sin(i * 0.62 + 1.0))
             for i in range(25)] + [(466, 494)]
    strands = [
        [(652, 452), (622, 418), (592, 402)] + loop
        + [(528, 452), (496, 470), (464, 480)],
        wave1,
        wave2,
    ]
    for pts in strands:
        c.polyline(pts, 18, INK)
    for pts in strands:
        c.polyline(pts, 11, NOODLE)
    # broth droplets and onion rings drifting off the cup
    droplet(c, 596, 392, 12)
    droplet(c, 818, 470, 11)
    droplet(c, 850, 580, 9)
    onion_ring(c, 828, 652, 15)
    onion_ring(c, 560, 560, 13)
    # narutomaki slice floating away, pink swirl and all
    c.circle(888, 742, 40, CREAM, outline=INK, ow=6)
    c.arc(888, 742, 24, 10, 30, 340, (240, 110, 150))
    c.arc(888, 742, 11, 8, 200, 520, (240, 110, 150))
    c.sparkle(850, 838, 13, (255, 244, 200))
    c.sparkle(150, 800, 11, (255, 244, 200))


def render():
    c = Canvas()
    draw_cabin(c)
    draw_window(c)
    draw_floaters_back(c)
    draw_corgi(c)
    draw_head(c)
    draw_ramen(c)
    return c.downscale()


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    n = write_png(path, SIZE, render())
    print(f"wrote {path} ({SIZE}x{SIZE}, {n} bytes)")


if __name__ == "__main__":
    main()
