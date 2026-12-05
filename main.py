#!/usr/bin/env python3
"""Draw the Cutest Puppy -- make.fun bounty entry.

A program that draws ONE cute puppy image to /output/entry.png.

Approach: pure Python stdlib, no network, no third-party packages.
A small software rasterizer draws filled ellipses, polygons and thick
curves into a 2x-supersampled RGB buffer, which is then box-downsampled
to 1024x1024. The PNG is encoded by hand: raw scanlines (filter 0),
zlib compression, and IHDR/IDAT/IEND chunks with CRC32.

The puppy: a big-eyed golden cartoon pup, front-facing, one floppy ear
cocked higher than the other, a red polka-dot bandana, a tiny yellow
butterfly and floating hearts -- immediate "aww", warm colours, clean
composition, and a few distinctive touches so it is not a generic pup.
Everything is deterministic: fixed coordinates, no randomness, no time.
"""

import binascii
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
SW = W * SS                 # supersampled width/height

# ---------------------------------------------------------------- palette
FUR = (232, 168, 92)        # golden tan
FUR_DARK = (139, 90, 43)    # floppy ears
FUR_INNER = (166, 106, 53)  # inner ear
CREAM = (255, 244, 224)     # muzzle / chest / paws
BLAZE = (255, 238, 210)     # forehead blaze
NOSE = (58, 36, 21)         # nose / mouth lines
EYE_BROWN = (74, 44, 22)    # iris
BLACK = (20, 14, 10)
WHITE = (255, 255, 255)
PINK = (244, 130, 140)      # tongue / hearts
BLUSH = (244, 150, 150)
BANDANA = (228, 87, 46)     # red bandana
BUTTERFLY = (255, 210, 63)  # butterfly wings
BUTTERFLY_EDGE = (240, 150, 40)
BG_TOP = (255, 247, 234)
BG_BOT = (255, 222, 182)

# ------------------------------------------------------------------- buffer
buf = [bytearray(SW * 3) for _ in range(SW)]


def _sc(v):
    return int(round(v * SS))


def _span(y, x0, x1, rgb):
    """Fill an opaque horizontal span of supersampled row y."""
    if y < 0 or y >= SW:
        return
    x0 = max(0, x0)
    x1 = min(SW, x1)
    if x1 <= x0:
        return
    buf[y][x0 * 3:x1 * 3] = bytes(rgb) * (x1 - x0)


def _blend_span(y, x0, x1, rgb, alpha):
    """Alpha-blend a horizontal span over supersampled row y."""
    if y < 0 or y >= SW:
        return
    x0 = max(0, x0)
    x1 = min(SW, x1)
    if x1 <= x0:
        return
    row = buf[y]
    r, g, b = rgb
    ia = 1.0 - alpha
    for x in range(x0, x1):
        i = x * 3
        row[i] = int(r * alpha + row[i] * ia)
        row[i + 1] = int(g * alpha + row[i + 1] * ia)
        row[i + 2] = int(b * alpha + row[i + 2] * ia)


def ellipse(cx, cy, rx, ry, rgb, alpha=1.0):
    """Filled ellipse, centre/radii in 1024-canvas coordinates."""
    cx, cy, rx, ry = _sc(cx), _sc(cy), _sc(rx), _sc(ry)
    if rx <= 0 or ry <= 0:
        return
    for yy in range(cy - ry, cy + ry + 1):
        t = (yy - cy) / ry
        dx = int(rx * math.sqrt(max(0.0, 1.0 - t * t)))
        if alpha >= 1.0:
            _span(yy, cx - dx, cx + dx + 1, rgb)
        else:
            _blend_span(yy, cx - dx, cx + dx + 1, rgb, alpha)


def circle(cx, cy, r, rgb, alpha=1.0):
    ellipse(cx, cy, r, r, rgb, alpha)


def polygon(points, rgb):
    """Filled polygon, points in 1024-canvas coordinates."""
    pts = [(_sc(x), _sc(y)) for x, y in points]
    ys = [p[1] for p in pts]
    ymin = max(0, min(ys))
    ymax = min(SW - 1, max(ys))
    n = len(pts)
    for yy in range(ymin, ymax + 1):
        xs = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            _span(yy, int(math.ceil(xs[k])), int(math.floor(xs[k + 1])) + 1, rgb)


def rotated_ellipse(cx, cy, rx, ry, deg, rgb, n=64):
    """Filled ellipse rotated by deg degrees (y-down canvas)."""
    th = math.radians(deg)
    c, s = math.cos(th), math.sin(th)
    pts = []
    for i in range(n):
        a = 2.0 * math.pi * i / n
        x = rx * math.cos(a)
        y = ry * math.sin(a)
        pts.append((cx + x * c - y * s, cy + x * s + y * c))
    polygon(pts, rgb)


def quad(p0, p1, p2, n=24):
    """Sample a quadratic Bezier curve."""
    pts = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def thick_curve(points, r, rgb):
    """Draw a thick curve by stamping circles along sampled points."""
    for (x, y) in points:
        circle(x, y, r, rgb)


def heart(cx, cy, s, rgb):
    """Small heart, s = half-width in canvas pixels."""
    circle(cx - s * 0.45, cy - s * 0.2, s * 0.52, rgb)
    circle(cx + s * 0.45, cy - s * 0.2, s * 0.52, rgb)
    polygon([(cx - s, cy - s * 0.05), (cx + s, cy - s * 0.05),
             (cx, cy + s * 1.05)], rgb)


# ------------------------------------------------------------------ drawing
def draw_background():
    # Warm vertical gradient, cream at top to soft peach at bottom.
    for yy in range(SW):
        t = yy / (SW - 1)
        r = int(BG_TOP[0] + (BG_BOT[0] - BG_TOP[0]) * t)
        g = int(BG_TOP[1] + (BG_BOT[1] - BG_TOP[1]) * t)
        b = int(BG_TOP[2] + (BG_BOT[2] - BG_TOP[2]) * t)
        buf[yy][:] = bytes((r, g, b)) * SW
    # Soft pastel polka dots.
    dots = [
        (110, 140, 24, (255, 214, 224)), (905, 110, 28, (255, 240, 180)),
        (95, 690, 22, (214, 240, 220)), (935, 690, 26, (255, 214, 224)),
        (140, 940, 20, (255, 240, 180)), (890, 940, 22, (214, 240, 220)),
        (300, 90, 18, (255, 214, 224)), (700, 80, 16, (255, 240, 180)),
        (60, 420, 18, (214, 240, 220)), (965, 430, 18, (255, 214, 224)),
    ]
    for (x, y, r, col) in dots:
        circle(x, y, r, col, alpha=0.55)


def draw_shadow():
    # Soft ground shadow: concentric ellipses fading into the background.
    for i in range(8):
        t = i / 7.0
        rx = 400 - 55 * t
        ry = 42 - 6 * t
        r = int(214 + (BG_BOT[0] - 214) * t)
        g = int(170 + (BG_BOT[1] - 170) * t)
        b = int(120 + (BG_BOT[2] - 120) * t)
        ellipse(512, 990, rx, ry, (r, g, b))


def draw_tail():
    # Little wagging tail curling up behind the body on the right.
    thick_curve(quad((795, 905), (868, 862), (866, 782), n=20), 22, FUR)
    circle(866, 782, 22, FUR)


def draw_body():
    ellipse(512, 905, 320, 185, FUR)
    ellipse(512, 862, 160, 95, CREAM)           # chest patch
    # Front paws with toe lines.
    ellipse(395, 965, 100, 50, CREAM)
    ellipse(629, 965, 100, 50, CREAM)
    for px in (395, 629):
        for dx in (-28, 28):
            thick_curve([(px + dx, 942), (px + dx, 972)], 3, (190, 150, 110))


def draw_ears():
    # Left ear hangs low; right ear is cocked a little higher -- playful.
    rotated_ellipse(278, 430, 92, 225, 14, FUR_DARK)
    rotated_ellipse(746, 415, 92, 220, -12, FUR_DARK)
    rotated_ellipse(296, 440, 55, 170, 14, FUR_INNER)
    rotated_ellipse(728, 425, 55, 165, -12, FUR_INNER)


def draw_head():
    ellipse(512, 430, 295, 265, FUR)
    # Forehead tuft: three little spikes of fur on top.
    rotated_ellipse(470, 178, 26, 42, -20, FUR)
    rotated_ellipse(512, 166, 26, 46, 0, FUR)
    rotated_ellipse(554, 178, 26, 42, 20, FUR)
    # Cream blaze down the forehead.
    polygon([(512, 180), (560, 260), (545, 360), (512, 395),
             (479, 360), (464, 260)], BLAZE)
    # Cream muzzle: two overlapping puffs plus chin, kept compact so the
    # snout reads round and cute rather than a wide flat band.
    ellipse(445, 558, 92, 68, CREAM)
    ellipse(579, 558, 92, 68, CREAM)
    ellipse(512, 612, 105, 48, CREAM)


def draw_eye(cx, cy, flip=False):
    # Big glossy cartoon eye.
    ellipse(cx, cy, 60, 70, WHITE)
    ellipse(cx, cy + 4, 42, 48, EYE_BROWN)
    circle(cx, cy - 2, 24, BLACK)
    circle(cx - 14, cy - 20, 15, WHITE)          # main sparkle
    circle(cx + 14, cy + 16, 7, WHITE)           # second sparkle
    # Three little lashes on the OUTER upper edge of the eye.
    s = -1 if flip else 1
    for (dx, dy, ln) in [(38, -52, 15), (50, -34, 13), (56, -12, 11)]:
        x0, y0 = cx + s * dx, cy + dy
        x1, y1 = cx + s * (dx + ln * 0.7), cy + dy - ln * 0.7
        thick_curve([(x0, y0), ((x0 + x1) / 2, (y0 + y1) / 2), (x1, y1)], 3.5, NOSE)
    # Raised happy eyebrow above the eye.
    thick_curve(quad((cx - 48, cy - 98), (cx, cy - 112), (cx + 48, cy - 98)),
                7, (120, 78, 38))


def draw_face():
    draw_eye(405, 425, flip=True)
    draw_eye(619, 425, flip=False)
    # Nose: rounded upside-down heart with a shine.
    polygon([(470, 528), (512, 542), (554, 528), (548, 560),
             (530, 585), (512, 592), (494, 585), (476, 560)], NOSE)
    ellipse(495, 540, 12, 8, WHITE, alpha=0.85)
    # Tongue peeking out, then the little "w" mouth over it.
    ellipse(512, 655, 42, 30, PINK)
    thick_curve([(512, 648), (512, 668)], 3, (214, 100, 110))
    thick_curve([(512, 592), (512, 612)], 4.5, NOSE)
    thick_curve(quad((512, 612), (488, 640), (466, 632), n=16), 5, NOSE)
    thick_curve(quad((512, 612), (536, 640), (558, 632), n=16), 5, NOSE)
    # Rosy cheeks.
    circle(335, 545, 42, BLUSH, alpha=0.38)
    circle(689, 545, 42, BLUSH, alpha=0.38)
    circle(335, 545, 24, BLUSH, alpha=0.25)
    circle(689, 545, 24, BLUSH, alpha=0.25)


def draw_bandana():
    # Red polka-dot bandana around the neck, knot pointing down.
    polygon([(335, 685), (689, 685), (655, 770), (590, 815),
             (512, 835), (434, 815), (369, 770)], BANDANA)
    polygon([(480, 800), (544, 800), (512, 868)], BANDANA)
    for (x, y) in [(400, 720), (470, 745), (560, 745), (620, 720), (512, 758)]:
        circle(x, y, 11, WHITE)


def draw_butterfly():
    # Tiny yellow butterfly fluttering in from the top right.
    for (x, y, rx, ry, deg) in [(812, 158, 34, 25, -25), (848, 158, 34, 25, 25),
                                (818, 184, 22, 15, -25), (842, 184, 22, 15, 25)]:
        rotated_ellipse(x, y, rx, ry, deg, BUTTERFLY_EDGE)
        rotated_ellipse(x, y, rx - 6, ry - 5, deg, BUTTERFLY)
    ellipse(830, 172, 5, 15, NOSE)
    thick_curve(quad((828, 158), (820, 140), (810, 132), n=8), 2.5, NOSE)
    thick_curve(quad((832, 158), (840, 140), (850, 132), n=8), 2.5, NOSE)
    circle(810, 132, 3.5, NOSE)
    circle(850, 132, 3.5, NOSE)
    # Dotted flight path curving toward the puppy, kept small and soft.
    for (x, y, r) in [(775, 235, 4), (738, 268, 3.5)]:
        circle(x, y, r, BUTTERFLY_EDGE, alpha=0.55)


def draw_hearts():
    heart(175, 300, 26, PINK)
    heart(855, 440, 20, PINK)


def draw():
    draw_background()
    draw_shadow()
    draw_tail()
    draw_body()
    draw_ears()
    draw_head()
    draw_face()
    draw_bandana()
    draw_butterfly()
    draw_hearts()


# ---------------------------------------------------------------------- png
def downsample():
    """Box-average the 2x buffer down to 1024x1024 RGB rows."""
    rows = []
    for y in range(H):
        r0 = buf[y * 2]
        r1 = buf[y * 2 + 1]
        out = bytearray(W * 3)
        for x in range(W):
            i = x * 6
            out[x * 3] = (r0[i] + r0[i + 3] + r1[i] + r1[i + 3]) // 4
            out[x * 3 + 1] = (r0[i + 1] + r0[i + 4] + r1[i + 1] + r1[i + 4]) // 4
            out[x * 3 + 2] = (r0[i + 2] + r0[i + 5] + r1[i + 2] + r1[i + 5]) // 4
        rows.append(bytes(out))
    return rows


def _chunk(tag, data):
    c = struct.pack(">I", len(data)) + tag + data
    return c + struct.pack(">I", binascii.crc32(tag + data) & 0xFFFFFFFF)


def write_png(path, rows):
    raw = b"".join(b"\x00" + row for row in rows)
    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += _chunk(b"IDAT", zlib.compress(raw, 6))
    png += _chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return png


def main():
    out = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    draw()
    png = write_png(out, downsample())
    import hashlib
    print("wrote %s" % out)
    print("bytes: %d" % len(png))
    print("sha256: %s" % hashlib.sha256(png).hexdigest())
    print("dimensions: %dx%d" % (W, H))


if __name__ == "__main__":
    main()
