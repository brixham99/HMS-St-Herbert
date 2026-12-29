"""Procedural strict 2:1 isometric sci-fi scenery for HMS St Herbert.

Every prop is drawn from tile coordinates through the room View, so it sits on the
deck in true isometric projection. Solid props are listed in ship.PROPS (with a
footprint in ship.FOOT); flat deck markings live in ship.DECALS and never block.
"""
from __future__ import annotations

import math

import pygame

TILE_W, TILE_H = 112, 56
KX = TILE_W / 2 / math.sqrt(2)     # screen half-width of a unit circle on the deck
KY = TILE_H / 2 / math.sqrt(2)


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


STEEL = (118, 128, 146)
DARK = (52, 58, 72)
WHITE = (214, 222, 230)


def box(s, v, x0, y0, x1, y1, z0, z1, col, top=None, outline=None, k_left=0.62, k_right=0.82):
    """Axis-aligned isometric box. The +x face (screen right) and +y face (screen left) show."""
    P = v.p
    left = [P(x0, y1, z1), P(x1, y1, z1), P(x1, y1, z0), P(x0, y1, z0)]
    right = [P(x1, y0, z1), P(x1, y1, z1), P(x1, y1, z0), P(x1, y0, z0)]
    pygame.draw.polygon(s, shade(col, k_left), left)
    pygame.draw.polygon(s, shade(col, k_right), right)
    pygame.draw.polygon(s, top or shade(col, 1.12), [P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)])
    if outline:
        for poly in (left, right, [P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)]):
            pygame.draw.polygon(s, outline, poly, 1)


def face_y(s, v, y, x0, x1, z0, z1, col, width=0):
    """Flat detail on the +y (screen lower-left) face of a box."""
    pts = [v.p(x0, y, z1), v.p(x1, y, z1), v.p(x1, y, z0), v.p(x0, y, z0)]
    pygame.draw.polygon(s, col, pts, width)


def face_x(s, v, x, y0, y1, z0, z1, col, width=0):
    """Flat detail on the +x (screen lower-right) face of a box."""
    pts = [v.p(x, y0, z1), v.p(x, y1, z1), v.p(x, y1, z0), v.p(x, y0, z0)]
    pygame.draw.polygon(s, col, pts, width)


def deck_ellipse(s, v, x, y, r, col, width=0, z=0.0, ry_scale=1.0):
    cx, cy = v.p(x, y, z)
    rect = pygame.Rect(0, 0, max(2, 2 * r * KX), max(2, 2 * r * KY * ry_scale))
    rect.center = (cx, cy)
    pygame.draw.ellipse(s, col, rect, width)


def cylinder(s, v, x, y, r, z0, z1, col, top=None, bands=(), glow=None):
    cx, by = v.p(x, y, z0)
    _, ty = v.p(x, y, z1)
    rx, ry = r * KX, r * KY
    body = pygame.Rect(cx - rx, ty, rx * 2, (by - ty) + ry)
    # side
    pygame.draw.rect(s, shade(col, 0.72), (cx - rx, ty, rx * 2, by - ty))
    pygame.draw.ellipse(s, shade(col, 0.72), (cx - rx, by - ry, rx * 2, ry * 2))
    # rounded shading: lighter strip towards the left-front
    pygame.draw.rect(s, shade(col, 0.9), (cx - rx * 0.55, ty, rx * 0.45, by - ty))
    pygame.draw.rect(s, shade(col, 0.55), (cx + rx * 0.55, ty, rx * 0.45, by - ty))
    for zb, bc in bands:
        _, zy = v.p(x, y, zb)
        pygame.draw.rect(s, bc, (cx - rx, zy, rx * 2, 4))
    if glow:
        pygame.draw.rect(s, glow, (cx - rx * 0.28, ty + 8, rx * 0.5, max(2, by - ty - 16)))
    pygame.draw.ellipse(s, top or shade(col, 1.15), (cx - rx, ty - ry, rx * 2, ry * 2))
    pygame.draw.ellipse(s, shade(col, 0.5), (cx - rx, ty - ry, rx * 2, ry * 2), 1)
    pygame.draw.line(s, shade(col, 0.45), (cx - rx, ty), (cx - rx, by), 1)
    pygame.draw.line(s, shade(col, 0.45), (cx + rx, ty), (cx + rx, by), 1)
    return cx, ty, rx, ry


def shadow(s, v, x, y, hx, hy):
    cx, cy = v.p(x, y)
    w, h = (hx + hy) * TILE_W / 2 * 1.05, (hx + hy) * TILE_H / 2 * 1.05
    sh = pygame.Surface((int(w * 2), int(h * 2) + 2), pygame.SRCALPHA)
    pygame.draw.ellipse(sh, (0, 0, 0, 95), sh.get_rect())
    s.blit(sh, (cx - w, cy - h))


def glow_blob(s, v, x, y, r, col, alpha, z=0.0):
    cx, cy = v.p(x, y, z)
    w, h = int(r * KX * 2) + 2, int(r * KY * 2) + 2
    g = pygame.Surface((w, h), pygame.SRCALPHA)
    for i in range(4, 0, -1):
        a = int(alpha * (5 - i) / 4)
        pygame.draw.ellipse(g, (*col, a), (w * (1 - i / 4) / 2, h * (1 - i / 4) / 2, w * i / 4, h * i / 4))
    s.blit(g, (cx - w / 2, cy - h / 2), special_flags=pygame.BLEND_ADD)


def hazard_band_y(s, v, y, x0, x1, z0, z1, step=0.16):
    t = x0
    i = 0
    while t < x1 - 1e-3:
        t2 = min(x1, t + step)
        face_y(s, v, y, t, t2, z0, z1, (232, 192, 50) if i % 2 == 0 else (32, 32, 36))
        t = t2
        i += 1


def hazard_band_x(s, v, x, y0, y1, z0, z1, step=0.16):
    t = y0
    i = 0
    while t < y1 - 1e-3:
        t2 = min(y1, t + step)
        face_x(s, v, x, t, t2, z0, z1, (232, 192, 50) if i % 2 == 0 else (32, 32, 36))
        t = t2
        i += 1


# ----------------------------------------------------------------------------------------------
# Solid props
# ----------------------------------------------------------------------------------------------
def mess_table(s, v, x, y, t, variant=0):
    shadow(s, v, x, y, 0.75, 0.6)
    hx, hy = 0.72, 0.55
    for lx, ly in ((x - hx + 0.08, y - hy + 0.08), (x + hx - 0.08, y - hy + 0.08),
                   (x - hx + 0.08, y + hy - 0.08), (x + hx - 0.08, y + hy - 0.08)):
        box(s, v, lx - 0.04, ly - 0.04, lx + 0.04, ly + 0.04, 0, 30, (70, 76, 90))
    # pedestal column instead of thin legs reads better at this size
    box(s, v, x - 0.12, y - 0.12, x + 0.12, y + 0.12, 0, 30, (80, 88, 104))
    box(s, v, x - hx, y - hy, x + hx, y + hy, 30, 36, (150, 160, 176), top=(186, 196, 210), outline=(60, 66, 80))
    # inlaid trim line
    pygame.draw.polygon(s, (90, 200, 230), [v.p(x - hx + 0.08, y - hy + 0.08, 36), v.p(x + hx - 0.08, y - hy + 0.08, 36),
                                            v.p(x + hx - 0.08, y + hy - 0.08, 36), v.p(x - hx + 0.08, y + hy - 0.08, 36)], 1)
    # trays and cups
    box(s, v, x - 0.5, y - 0.3, x - 0.12, y + 0.05, 36, 38, (70, 110, 150), top=(90, 140, 180))
    box(s, v, x - 0.42, y - 0.24, x - 0.2, y - 0.02, 38, 40, (220, 170, 80), top=(240, 196, 100))
    box(s, v, x + 0.12, y + 0.02, x + 0.5, y + 0.34, 36, 38, (70, 110, 150), top=(90, 140, 180))
    cx, cy = v.p(x + 0.3, y - 0.25, 36)
    pygame.draw.rect(s, (230, 235, 240), (cx - 4, cy - 12, 8, 12))
    pygame.draw.ellipse(s, (120, 80, 50), (cx - 4, cy - 14, 8, 4))
    # bench seats on the two long sides
    for by0, by1 in ((y - hy - 0.36, y - hy - 0.08), (y + hy + 0.08, y + hy + 0.36)):
        box(s, v, x - 0.55, by0, x + 0.55, by1, 16, 21, (60, 110, 140) if variant == 0 else (140, 80, 70),
            top=(90, 150, 180) if variant == 0 else (180, 110, 96))
        box(s, v, x - 0.5, (by0 + by1) / 2 - 0.04, x + 0.5, (by0 + by1) / 2 + 0.04, 0, 16, (70, 76, 90))


def galley_counter(s, v, x, y, t):
    shadow(s, v, x, y, 0.7, 0.45)
    hx, hy = 0.7, 0.4
    box(s, v, x - hx, y - hy, x + hx, y + hy, 0, 40, (120, 130, 146), top=(196, 204, 214), outline=(50, 56, 70))
    face_y(s, v, y + hy, x - hx + 0.06, x + hx - 0.06, 6, 34, (92, 102, 118))
    for i in range(3):
        xx = x - hx + 0.12 + i * 0.44
        face_y(s, v, y + hy, xx, xx + 0.36, 8, 32, (104, 114, 130), 1)
        c = v.p(xx + 0.18, y + hy, 28)
        pygame.draw.line(s, (220, 226, 234), (c[0] - 4, c[1]), (c[0] + 4, c[1] + 2), 2)
    face_x(s, v, x + hx, y - hy + 0.06, y + hy - 0.06, 6, 34, (100, 110, 126))
    # food synthesiser on top with glowing dispenser
    box(s, v, x - 0.55, y - 0.32, x - 0.05, y + 0.1, 40, 78, (80, 90, 108), top=(120, 130, 150), outline=(40, 46, 60))
    face_y(s, v, y + 0.1, x - 0.48, x - 0.12, 50, 70, (20, 30, 44))
    pulse = 0.5 + 0.5 * math.sin(t * 2.5)
    face_y(s, v, y + 0.1, x - 0.44, x - 0.16, 54, 66, mix((40, 120, 90), (110, 255, 180), pulse))
    # cups and a pot
    cx, cy = v.p(x + 0.3, y - 0.05, 40)
    pygame.draw.ellipse(s, (60, 66, 80), (cx - 12, cy - 6, 24, 12))
    pygame.draw.rect(s, (170, 176, 186), (cx - 11, cy - 16, 22, 14))
    pygame.draw.ellipse(s, (210, 216, 224), (cx - 11, cy - 21, 22, 10))
    cx, cy = v.p(x + 0.5, y + 0.2, 40)
    pygame.draw.rect(s, (235, 238, 242), (cx - 3, cy - 9, 7, 9))


def bunk(s, v, x, y, t, along="x"):
    """Crew bunk: along x runs parallel to the north-east wall. Two stacked berths."""
    if along == "x":
        hx, hy = 0.85, 0.38
    else:
        hx, hy = 0.38, 0.85
    shadow(s, v, x, y, hx, hy)
    frame = (86, 94, 110)
    for px, py in ((x - hx, y - hy), (x + hx, y - hy), (x - hx, y + hy), (x + hx, y + hy)):
        box(s, v, px - 0.04, py - 0.04, px + 0.04, py + 0.04, 0, 104, frame)
    for z, blanket in ((22, (70, 110, 170)), (70, (150, 90, 80))):
        box(s, v, x - hx, y - hy, x + hx, y + hy, z, z + 7, (60, 66, 80))
        box(s, v, x - hx + 0.04, y - hy + 0.04, x + hx - 0.04, y + hy - 0.04, z + 7, z + 12, (222, 226, 232), top=(236, 240, 244))
        if along == "x":
            box(s, v, x - hx + 0.3, y - hy + 0.04, x + hx - 0.04, y + hy - 0.04, z + 12, z + 14, blanket, top=shade(blanket, 1.15))
            box(s, v, x - hx + 0.08, y - hy + 0.1, x - hx + 0.26, y + hy - 0.1, z + 12, z + 16, (240, 242, 246))
        else:
            box(s, v, x - hx + 0.04, y - hy + 0.3, x + hx - 0.04, y + hy - 0.04, z + 12, z + 14, blanket, top=shade(blanket, 1.15))
            box(s, v, x - hx + 0.1, y - hy + 0.08, x + hx - 0.1, y - hy + 0.26, z + 12, z + 16, (240, 242, 246))
    # side rail on the lower berth front
    if along == "x":
        box(s, v, x - hx, y + hy - 0.03, x + hx, y + hy + 0.02, 36, 46, frame)
    else:
        box(s, v, x + hx - 0.03, y - hy, x + hx + 0.02, y + hy, 36, 46, frame)


def locker(s, v, x, y, t, col=(96, 110, 130)):
    shadow(s, v, x, y, 0.42, 0.34)
    hx, hy = 0.42, 0.32
    box(s, v, x - hx, y - hy, x + hx, y + hy, 0, 96, col, top=shade(col, 1.2), outline=shade(col, 0.45))
    for i in range(2):
        xx = x - hx + 0.04 + i * 0.42
        face_y(s, v, y + hy, xx, xx + 0.36, 6, 90, shade(col, 0.78))
        face_y(s, v, y + hy, xx, xx + 0.36, 6, 90, shade(col, 0.4), 1)
        for z in (70, 76, 82):
            face_y(s, v, y + hy, xx + 0.08, xx + 0.28, z, z + 2, shade(col, 0.45))
        c = v.p(xx + 0.3, y + hy, 48)
        pygame.draw.rect(s, (220, 226, 234), (c[0] - 1, c[1] - 4, 3, 7))
    face_x(s, v, x + hx, y - hy + 0.04, y + hy - 0.04, 6, 90, shade(col, 0.9), 1)


def star_table(s, v, x, y, t):
    shadow(s, v, x, y, 0.8, 0.8)
    cylinder(s, v, x, y, 0.22, 0, 34, (70, 76, 92))
    cx, ty, rx, ry = cylinder(s, v, x, y, 0.82, 34, 40, (60, 66, 84), top=(26, 40, 70))
    deck_ellipse(s, v, x, y, 0.7, (40, 70, 110), 1, z=40)
    deck_ellipse(s, v, x, y, 0.42, (50, 90, 130), 1, z=40)
    # holographic star chart rising above the table
    hz = 44 + math.sin(t * 1.5) * 2
    glow_blob(s, v, x, y, 0.9, (80, 180, 255), 70, z=hz + 20)
    rnd_pts = [(0.0, 0.0), (0.35, -0.2), (-0.3, 0.25), (0.2, 0.35), (-0.45, -0.3), (0.5, 0.15), (-0.1, -0.45)]
    proj = []
    for i, (dx, dy) in enumerate(rnd_pts):
        px, py = v.p(x + dx, y + dy, hz + 18 + 14 * math.sin(i * 1.7))
        proj.append((px, py))
    for i in range(len(proj) - 1):
        pygame.draw.line(s, (90, 190, 255), proj[i], proj[i + 1], 1)
    pygame.draw.line(s, (90, 190, 255), proj[-1], proj[1], 1)
    for i, (px, py) in enumerate(proj):
        tw = 0.6 + 0.4 * math.sin(t * 3 + i)
        pygame.draw.circle(s, (int(180 * tw + 60), int(230 * tw), 255), (int(px), int(py)), 3 if i == 0 else 2)
    # cone of light from table to hologram
    base = [v.p(x - 0.6, y + 0.3, 41), v.p(x + 0.6, y - 0.3, 41)]


def chair(s, v, x, y, t, col=(120, 60, 60)):
    shadow(s, v, x, y, 0.3, 0.3)
    box(s, v, x - 0.08, y - 0.08, x + 0.08, y + 0.08, 0, 18, (60, 64, 76))
    box(s, v, x - 0.26, y - 0.26, x + 0.26, y + 0.26, 18, 24, col, top=shade(col, 1.2))
    box(s, v, x - 0.26, y - 0.26, x + 0.26, y - 0.18, 24, 58, col, top=shade(col, 1.25))


def med_bed(s, v, x, y, t, along="x"):
    if along == "x":
        hx, hy = 0.85, 0.4
    else:
        hx, hy = 0.4, 0.85
    shadow(s, v, x, y, hx, hy)
    box(s, v, x - 0.1, y - 0.1, x + 0.1, y + 0.1, 0, 26, (120, 130, 140))
    box(s, v, x - hx, y - hy, x + hx, y + hy, 26, 34, (170, 180, 188), top=(200, 208, 214))
    box(s, v, x - hx + 0.05, y - hy + 0.05, x + hx - 0.05, y + hy - 0.05, 34, 40, (226, 236, 238), top=(240, 248, 248))
    if along == "x":
        box(s, v, x - hx + 0.08, y - hy + 0.1, x - hx + 0.3, y + hy - 0.1, 40, 45, (200, 230, 236))
        box(s, v, x - hx + 0.36, y - hy + 0.05, x + hx - 0.05, y + hy - 0.05, 40, 42, (90, 200, 180), top=(120, 220, 200))
        box(s, v, x - hx, y - hy - 0.02, x - hx + 0.04, y + hy + 0.02, 34, 56, (150, 160, 170))
    else:
        box(s, v, x - hx + 0.1, y - hy + 0.08, x + hx - 0.1, y - hy + 0.3, 40, 45, (200, 230, 236))
        box(s, v, x - hx + 0.05, y - hy + 0.36, x + hx - 0.05, y + hy - 0.05, 40, 42, (90, 200, 180), top=(120, 220, 200))


def heart_monitor(s, v, x, y, t):
    shadow(s, v, x, y, 0.3, 0.28)
    box(s, v, x - 0.06, y - 0.06, x + 0.06, y + 0.06, 0, 60, (110, 120, 130))
    cylinder(s, v, x, y, 0.24, 0, 4, (90, 100, 110))
    box(s, v, x - 0.34, y - 0.16, x + 0.34, y + 0.16, 60, 104, (70, 80, 92), top=(110, 120, 132), outline=(30, 36, 44))
    face_y(s, v, y + 0.16, x - 0.29, x + 0.29, 66, 99, (8, 26, 22))
    # ECG trace scrolling
    pts = []
    n = 26
    for i in range(n):
        f = i / (n - 1)
        ph = (f * 2.0 + t * 0.8) % 1.0
        amp = 0
        if 0.42 < ph < 0.5:
            amp = 12
        elif 0.5 <= ph < 0.56:
            amp = -6
        elif 0.7 < ph < 0.82:
            amp = 3
        px, py = v.p(x - 0.27 + f * 0.54, y + 0.16, 82)
        pts.append((px, py - amp))
    pygame.draw.lines(s, (90, 255, 150), False, pts, 2)
    c = v.p(x + 0.22, y + 0.16, 72)
    pygame.draw.circle(s, (255, 90, 100) if int(t * 1.6) % 2 == 0 else (120, 40, 50), (int(c[0]), int(c[1])), 2)


def cargo_stack(s, v, x, y, t, col=(150, 120, 60), levels=2):
    shadow(s, v, x, y, 0.55, 0.55)
    hx = hy = 0.5
    z = 0
    for lv in range(levels):
        c = col if lv % 2 == 0 else shade(col, 0.85)
        h = 44
        box(s, v, x - hx, y - hy, x + hx, y + hy, z, z + h, c, top=shade(c, 1.18), outline=shade(c, 0.45))
        # ribs
        for f in (-0.25, 0.0, 0.25):
            face_y(s, v, y + hy, x + f - 0.03, x + f + 0.03, z + 4, z + h - 4, shade(c, 0.7))
            face_x(s, v, x + hx, y + f - 0.03, y + f + 0.03, z + 4, z + h - 4, shade(c, 0.78))
        # hazard label on the front face
        face_y(s, v, y + hy, x - 0.16, x + 0.16, z + 16, z + 30, (236, 200, 60))
        face_y(s, v, y + hy, x - 0.16, x + 0.16, z + 16, z + 30, (40, 36, 30), 1)
        cc = v.p(x, y + hy, z + 23)
        pygame.draw.line(s, (40, 36, 30), (cc[0] - 6, cc[1] + 2), (cc[0] + 6, cc[1] - 1), 2)
        z += h
    # top lid rim
    pygame.draw.polygon(s, shade(col, 0.6), [v.p(x - hx + 0.08, y - hy + 0.08, z), v.p(x + hx - 0.08, y - hy + 0.08, z),
                                             v.p(x + hx - 0.08, y + hy - 0.08, z), v.p(x - hx + 0.08, y + hy - 0.08, z)], 1)


def barrel(s, v, x, y, t, col=(70, 120, 150)):
    shadow(s, v, x, y, 0.36, 0.36)
    cylinder(s, v, x, y, 0.34, 0, 46, col, bands=((10, shade(col, 0.5)), (34, shade(col, 0.5))))


def coolant_tank(s, v, x, y, t, col=(80, 150, 170), fluid=(90, 230, 255)):
    shadow(s, v, x, y, 0.5, 0.5)
    cylinder(s, v, x, y, 0.26, 0, 8, (60, 66, 80))
    pulse = 0.55 + 0.45 * math.sin(t * 2.2 + x)
    cx, ty, rx, ry = cylinder(s, v, x, y, 0.46, 8, 118, col, bands=((16, shade(col, 0.5)), (108, shade(col, 0.5))),
                              glow=mix(shade(fluid, 0.5), fluid, pulse))
    # dome cap
    pygame.draw.ellipse(s, shade(col, 1.25), (cx - rx * 0.7, ty - ry * 0.7 - 6, rx * 1.4, ry * 1.4))
    # pipe rising from the cap
    pygame.draw.line(s, (150, 160, 176), (cx, ty - 8), (cx, ty - 26), 5)
    # frost flecks
    for i in range(5):
        pygame.draw.circle(s, (230, 248, 255), (int(cx - rx * 0.6 + i * rx * 0.25), int(ty + 30 + (i * 17) % 50)), 1)


def plasma_coil(s, v, x, y, t, col=(190, 120, 255)):
    shadow(s, v, x, y, 0.45, 0.45)
    cylinder(s, v, x, y, 0.42, 0, 12, (60, 56, 80))
    pulse = 0.5 + 0.5 * math.sin(t * 3.0 + y)
    cx, by = v.p(x, y, 12)
    _, ty = v.p(x, y, 120)
    glow_blob(s, v, x, y, 0.8, col, int(50 + 50 * pulse), z=66)
    # glass tube
    rx = 0.26 * KX
    tube = pygame.Surface((int(rx * 2) + 4, int(by - ty) + 4), pygame.SRCALPHA)
    pygame.draw.rect(tube, (*mix((60, 40, 90), col, 0.4 + 0.4 * pulse), 200), tube.get_rect(), border_radius=int(rx))
    s.blit(tube, (cx - rx - 2, ty - 2))
    # coil windings
    for i in range(7):
        zy = ty + 8 + i * (by - ty - 16) / 6
        pygame.draw.arc(s, (220, 200, 255), (cx - rx - 5, zy - 6, rx * 2 + 10, 12), math.pi, 2 * math.pi, 3)
        pygame.draw.arc(s, (120, 100, 170), (cx - rx - 5, zy - 6, rx * 2 + 10, 12), 0, math.pi, 2)
    # bright core
    pygame.draw.line(s, mix(col, (255, 255, 255), 0.4 + 0.4 * pulse), (cx, ty + 6), (cx, by - 6), 3)
    cylinder(s, v, x, y, 0.42, 120, 132, (70, 64, 96))


def battery_rack(s, v, x, y, t, along="x"):
    if along == "x":
        hx, hy = 0.85, 0.36
    else:
        hx, hy = 0.36, 0.85
    shadow(s, v, x, y, hx, hy)
    box(s, v, x - hx, y - hy, x + hx, y + hy, 0, 100, (70, 66, 96), top=(100, 94, 130), outline=(30, 28, 44))
    for row, z in enumerate((8, 54)):
        if along == "x":
            face_y(s, v, y + hy, x - hx + 0.05, x + hx - 0.05, z, z + 38, (34, 32, 52))
            n = 4
            for i in range(n):
                xa = x - hx + 0.1 + i * (2 * hx - 0.2) / n
                xb = xa + (2 * hx - 0.2) / n - 0.06
                face_y(s, v, y + hy, xa, xb, z + 4, z + 34, (60, 56, 90))
                lvl = 0.5 + 0.5 * math.sin(t * 2 + i + row)
                face_y(s, v, y + hy, xa + 0.04, xb - 0.04, z + 7, z + 7 + 22 * (0.55 + 0.4 * lvl), mix((80, 60, 160), (190, 140, 255), lvl))
        else:
            face_x(s, v, x + hx, y - hy + 0.05, y + hy - 0.05, z, z + 38, (34, 32, 52))
            n = 4
            for i in range(n):
                ya = y - hy + 0.1 + i * (2 * hy - 0.2) / n
                yb = ya + (2 * hy - 0.2) / n - 0.06
                face_x(s, v, x + hx, ya, yb, z + 4, z + 34, (60, 56, 90))
                lvl = 0.5 + 0.5 * math.sin(t * 2 + i + row)
                face_x(s, v, x + hx, ya + 0.04, yb - 0.04, z + 7, z + 7 + 22 * (0.55 + 0.4 * lvl), mix((80, 60, 160), (190, 140, 255), lvl))


def pylon(s, v, x, y, t, col=(120, 255, 210)):
    shadow(s, v, x, y, 0.3, 0.3)
    box(s, v, x - 0.26, y - 0.26, x + 0.26, y + 0.26, 0, 8, (60, 68, 74))
    box(s, v, x - 0.14, y - 0.14, x + 0.14, y + 0.14, 8, 96, (90, 100, 108), top=(120, 130, 140))
    pulse = 0.5 + 0.5 * math.sin(t * 3 + x * 1.3 + y)
    for z in (30, 56, 82):
        face_y(s, v, y + 0.14, x - 0.1, x + 0.1, z, z + 8, mix(shade(col, 0.35), col, pulse))
        face_x(s, v, x + 0.14, y - 0.1, y + 0.1, z, z + 8, mix(shade(col, 0.45), col, pulse))
    cx, cy = v.p(x, y, 100)
    pygame.draw.circle(s, mix(shade(col, 0.4), col, pulse), (int(cx), int(cy)), 4)


def suit_locker(s, v, x, y, t):
    """Airlock EVA suit locker with a suit hanging inside a lit alcove."""
    shadow(s, v, x, y, 0.45, 0.36)
    hx, hy = 0.46, 0.34
    box(s, v, x - hx, y - hy, x + hx, y + hy, 0, 112, (120, 116, 104), top=(160, 156, 140), outline=(50, 48, 42))
    face_y(s, v, y + hy, x - hx + 0.06, x + hx - 0.06, 8, 104, (30, 34, 42))
    # suit: torso, helmet, arms
    c = v.p(x, y + hy, 0)
    pygame.draw.rect(s, (222, 224, 214), (c[0] - 9, c[1] - 70, 18, 40), border_radius=4)
    pygame.draw.circle(s, (232, 234, 226), (int(c[0]), int(c[1] - 80)), 10)
    pygame.draw.circle(s, (240, 190, 70), (int(c[0]), int(c[1] - 80)), 6)
    pygame.draw.line(s, (210, 212, 204), (c[0] - 9, c[1] - 66), (c[0] - 16, c[1] - 40), 5)
    pygame.draw.line(s, (210, 212, 204), (c[0] + 9, c[1] - 66), (c[0] + 16, c[1] - 40), 5)
    pygame.draw.line(s, (210, 212, 204), (c[0] - 4, c[1] - 30), (c[0] - 5, c[1] - 12), 5)
    pygame.draw.line(s, (210, 212, 204), (c[0] + 4, c[1] - 30), (c[0] + 5, c[1] - 12), 5)
    face_y(s, v, y + hy, x - hx + 0.06, x + hx - 0.06, 8, 104, (200, 190, 120), 1)


def pipe_junction(s, v, x, y, t):
    """Maintenance manifold: a squat block with valve wheels and pipes."""
    shadow(s, v, x, y, 0.45, 0.4)
    box(s, v, x - 0.42, y - 0.36, x + 0.42, y + 0.36, 0, 46, (96, 92, 84), top=(130, 124, 112), outline=(40, 38, 34))
    for i, px in enumerate((x - 0.22, x + 0.2)):
        cx, cy = v.p(px, y, 46)
        pygame.draw.line(s, (150, 120, 70), (cx, cy), (cx, cy - 22), 6)
        pygame.draw.circle(s, (220, 90, 60) if i == 0 else (80, 180, 230), (int(cx), int(cy - 24)), 8, 3)
        pygame.draw.line(s, (220, 90, 60) if i == 0 else (80, 180, 230), (cx - 7, cy - 24), (cx + 7, cy - 24), 2)
    face_y(s, v, y + 0.36, x - 0.3, x + 0.3, 12, 34, (50, 48, 44))
    c = v.p(x, y + 0.36, 24)
    pygame.draw.circle(s, (255, 200, 80), (int(c[0] - 8), int(c[1])), 3)
    pygame.draw.circle(s, (120, 230, 255), (int(c[0] + 8), int(c[1] + 4)), 3)


def sensor_dish(s, v, x, y, t):
    shadow(s, v, x, y, 0.5, 0.5)
    cylinder(s, v, x, y, 0.2, 0, 40, (80, 90, 110))
    cx, cy = v.p(x, y, 70)
    ang = t * 0.6
    pygame.draw.line(s, (120, 130, 150), v.p(x, y, 40), (cx, cy), 5)
    w = 60
    pygame.draw.ellipse(s, (60, 80, 110), (cx - w / 2, cy - w / 3, w, w * 0.66))
    pygame.draw.ellipse(s, (130, 190, 240), (cx - w / 2 + 5, cy - w / 3 + 4, w - 10, w * 0.66 - 8))
    pygame.draw.ellipse(s, (200, 235, 255), (cx - w / 2 + 5, cy - w / 3 + 4, w - 10, w * 0.66 - 8), 2)
    fx = cx + math.cos(ang) * 10
    pygame.draw.line(s, (80, 100, 130), (cx, cy), (fx, cy - 26), 2)
    pygame.draw.circle(s, (255, 120, 90) if int(t * 2) % 2 else (150, 60, 50), (int(fx), int(cy - 26)), 3)


def robot_pod(s, v, x, y, t):
    """Robot charging alcove / storage pod."""
    shadow(s, v, x, y, 0.45, 0.4)
    hx, hy = 0.44, 0.36
    box(s, v, x - hx, y - hy, x + hx, y + hy, 0, 104, (90, 84, 76), top=(130, 122, 110), outline=(40, 38, 34))
    face_y(s, v, y + hy, x - hx + 0.06, x + hx - 0.06, 10, 96, (26, 26, 30))
    pulse = 0.5 + 0.5 * math.sin(t * 2.4 + x)
    face_y(s, v, y + hy, x - 0.2, x + 0.2, 16, 22, mix((60, 90, 40), (180, 255, 90), pulse))
    c = v.p(x, y + hy, 60)
    pygame.draw.circle(s, (255, 170, 60), (int(c[0]), int(c[1])), 5, 2)


def plant(s, v, x, y, t):
    shadow(s, v, x, y, 0.3, 0.3)
    cylinder(s, v, x, y, 0.24, 0, 22, (150, 120, 90))
    cx, cy = v.p(x, y, 22)
    for i, (dx, dy) in enumerate(((-12, -18), (0, -30), (12, -18), (-6, -24), (7, -26))):
        pygame.draw.line(s, (50, 140, 70), (cx, cy), (cx + dx, cy + dy), 3)
        pygame.draw.ellipse(s, (70, 180, 90), (cx + dx - 6, cy + dy - 5, 12, 9))



_BRIG_CONSOLE_IMG = None


def brig_console(s, v, x, y, t):
    global _BRIG_CONSOLE_IMG
    if _BRIG_CONSOLE_IMG is None:
        import os
        src = pygame.image.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "sprites", "brig_console.png")).convert_alpha()
        h = 104
        _BRIG_CONSOLE_IMG = pygame.transform.smoothscale(src, (int(round(src.get_width() * h / src.get_height())), h))
    shadow(s, v, x, y, 0.55, 0.4)
    img = _BRIG_CONSOLE_IMG
    sx, sy = v.p(x, y)
    s.blit(img, (sx - img.get_width() / 2, sy + 8 - img.get_height()))
    return
    box(s, v, x - 0.48, y - 0.34, x + 0.42, y + 0.32, 0, 34, (70, 78, 96), top=(110, 120, 140))
    box(s, v, x - 0.36, y - 0.24, x + 0.30, y + 0.18, 34, 40, (30, 40, 60), top=(40, 70, 90))
    sx, sy = v.p(x, y, 42)
    pulse = 0.5 + 0.5 * math.sin(t * 4)
    pygame.draw.circle(s, (255, int(80 + 80 * pulse), 60), (int(sx), int(sy)), 4)
    pygame.draw.circle(s, (80, 230, 140), (int(sx + 10), int(sy + 4)), 3)


PROPS = {
    "mess_table": mess_table,
    "galley_counter": galley_counter,
    "bunk_x": lambda s, v, x, y, t: bunk(s, v, x, y, t, "x"),
    "bunk_y": lambda s, v, x, y, t: bunk(s, v, x, y, t, "y"),
    "locker": locker,
    "star_table": star_table,
    "chair": chair,
    "med_bed_x": lambda s, v, x, y, t: med_bed(s, v, x, y, t, "x"),
    "med_bed_y": lambda s, v, x, y, t: med_bed(s, v, x, y, t, "y"),
    "heart_monitor": heart_monitor,
    "cargo_stack": cargo_stack,
    "cargo_stack_blue": lambda s, v, x, y, t: cargo_stack(s, v, x, y, t, (70, 100, 140), 3),
    "barrel": barrel,
    "coolant_tank": coolant_tank,
    "plasma_coil": plasma_coil,
    "battery_x": lambda s, v, x, y, t: battery_rack(s, v, x, y, t, "x"),
    "battery_y": lambda s, v, x, y, t: battery_rack(s, v, x, y, t, "y"),
    "pylon": pylon,
    "drive_pylon": lambda s, v, x, y, t: pylon(s, v, x, y, t, (200, 150, 255)),
    "suit_locker": suit_locker,
    "pipe_junction": pipe_junction,
    "sensor_dish": sensor_dish,
    "robot_pod": robot_pod,
    "plant": plant,
    "brig_console": brig_console,
}


def draw_prop(s, v, kind, x, y, t):
    if kind == "eva_pod":
        import podbay
        podbay.eva_pod(s, v, x, y, t)
        return True
    fn = PROPS.get(kind)
    if fn:
        fn(s, v, x, y, t)
        return True
    return False


# ----------------------------------------------------------------------------------------------
# Flat deck markings (never block movement)
# ----------------------------------------------------------------------------------------------
def deck_poly(v, pts, z=0.0):
    return [v.p(x, y, z) for x, y in pts]


def hazard_border(s, v, x0, y0, x1, y1, width=0.22, step=0.3):
    """Yellow/black hazard border painted on the deck around a rectangle."""
    def strip(ax0, ay0, ax1, ay1, horizontal):
        length = (ax1 - ax0) if horizontal else (ay1 - ay0)
        n = max(1, int(length / step))
        for i in range(n):
            f0 = i / n
            f1 = (i + 1) / n
            if horizontal:
                pts = [(ax0 + length * f0, ay0), (ax0 + length * f1, ay0), (ax0 + length * f1, ay1), (ax0 + length * f0, ay1)]
            else:
                pts = [(ax0, ay0 + length * f0), (ax1, ay0 + length * f0), (ax1, ay0 + length * f1), (ax0, ay0 + length * f1)]
            pygame.draw.polygon(s, (222, 184, 48) if i % 2 == 0 else (34, 34, 38), deck_poly(v, pts))
    strip(x0, y0, x1, y0 + width, True)
    strip(x0, y1 - width, x1, y1, True)
    strip(x0, y0 + width, x0 + width, y1 - width, False)
    strip(x1 - width, y0 + width, x1, y1 - width, False)


def ring(s, v, x, y, r, col, width=3):
    deck_ellipse(s, v, x, y, r, col, width)


DECALS = {}


def decal_reactor_pad(s, v, x, y, t=0.0):
    hazard_border(s, v, x - 1.7, y - 1.7, x + 1.7, y + 1.7)
    ring(s, v, x, y, 1.35, (90, 220, 190), 2)
    ring(s, v, x, y, 1.1, (60, 160, 140), 1)


def decal_drive_pad(s, v, x, y, t=0.0):
    import ship
    k = ship.HYPERDRIVE_SCALE
    h = 1.8 * k
    hazard_border(s, v, x - h, y - h, x + h, y + h, width=0.22 * k, step=0.3 * k)
    ring(s, v, x, y, 1.45 * k, (170, 130, 255), round(2 * k))
    ring(s, v, x, y, 1.2 * k, (120, 90, 210), round(1 * k))


def decal_airlock_hatch(s, v, x, y, t=0.0):
    hazard_border(s, v, x - 1.1, y - 1.1, x + 1.1, y + 1.1, 0.18)
    ring(s, v, x, y, 0.8, (150, 150, 150), 3)
    ring(s, v, x, y, 0.62, (90, 90, 92), 1)
    # hatch wheel spokes
    cx, cy = v.p(x, y)
    for i in range(4):
        a = i * math.pi / 4 + math.pi / 8
        dx, dy = math.cos(a) * 0.6, math.sin(a) * 0.6
        pygame.draw.line(s, (140, 140, 140), v.p(x - dx, y - dy), v.p(x + dx, y + dy), 3)
    pygame.draw.circle(s, (170, 170, 170), (int(cx), int(cy)), 5)


def decal_cargo_zone(s, v, x, y, t=0.0):
    hazard_border(s, v, x - 1.3, y - 1.1, x + 1.3, y + 1.1, 0.16)


def decal_med_cross(s, v, x, y, t=0.0):
    col = (70, 200, 150)
    pygame.draw.polygon(s, col, deck_poly(v, [(x - 0.18, y - 0.55), (x + 0.18, y - 0.55), (x + 0.18, y + 0.55), (x - 0.18, y + 0.55)]))
    pygame.draw.polygon(s, col, deck_poly(v, [(x - 0.55, y - 0.18), (x + 0.55, y - 0.18), (x + 0.55, y + 0.18), (x - 0.55, y + 0.18)]))


def decal_walkway(s, v, x, y, t=0.0, axis="x", length=4.0):
    """Chevron walkway strip along one axis."""
    col = (230, 190, 60)
    n = int(length / 0.6)
    for i in range(n):
        d = -length / 2 + i * 0.6
        if axis == "x":
            pts = [(x + d, y - 0.3), (x + d + 0.25, y), (x + d, y + 0.3), (x + d + 0.12, y + 0.3), (x + d + 0.37, y), (x + d + 0.12, y - 0.3)]
        else:
            pts = [(x - 0.3, y + d), (x, y + d + 0.25), (x + 0.3, y + d), (x + 0.3, y + d + 0.12), (x, y + d + 0.37), (x - 0.3, y + d + 0.12)]
        pygame.draw.polygon(s, col, deck_poly(v, pts), 2)


DECAL_DRAW = {
    "reactor_pad": decal_reactor_pad,
    "drive_pad": decal_drive_pad,
    "airlock_hatch": decal_airlock_hatch,
    "cargo_zone": decal_cargo_zone,
    "med_cross": decal_med_cross,
    "walk_x": lambda s, v, x, y, t=0.0: decal_walkway(s, v, x, y, t, "x"),
    "walk_y": lambda s, v, x, y, t=0.0: decal_walkway(s, v, x, y, t, "y"),
}


def draw_decal(s, v, kind, x, y):
    if kind == "pod_launch":
        import podbay
        podbay.launch_deck(s, v, x, y)
        return
    fn = DECAL_DRAW.get(kind)
    if fn:
        fn(s, v, x, y)
