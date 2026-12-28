"""Bespoke scenery for Pod Bay Doors: outer launch doors, a docked EVA pod and HAL.

Static wall art and the pod are painted once and cached, so each frame only blits
them. Pure pygame and numpy.
"""
from __future__ import annotations

import math
import os

import numpy as np
import pygame

import scenery as sc

SS = 2
# The EVA pod, its cradle and arms are drawn this much larger than the original design.
POD_SCALE = 1.6
HAL_X = 1.45
_fonts = {}
_cache = {}


def font(px):
    px = int(px)
    if px not in _fonts:
        p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        _fonts[px] = pygame.font.Font(p, px) if os.path.exists(p) else pygame.font.SysFont(None, px, bold=True)
    return _fonts[px]


class Canvas:
    """Front-on, left-to-right wall texture; y runs downwards from the top."""

    def __init__(self, tiles, height):
        self.w = int(round(tiles * 56))
        self.h = int(height)
        self.s = pygame.Surface((self.w * SS, self.h * SS), pygame.SRCALPHA)

    def poly(self, pts, col, width=0):
        pygame.draw.polygon(self.s, col, [(x * SS, y * SS) for x, y in pts], int(width * SS))

    def rect(self, x, y, w, h, col, width=0, radius=0):
        pygame.draw.rect(self.s, col, (x * SS, y * SS, w * SS, h * SS), int(width * SS),
                         border_radius=int(radius * SS))

    def line(self, a, b, col, width=1):
        pygame.draw.line(self.s, col, (a[0] * SS, a[1] * SS), (b[0] * SS, b[1] * SS),
                         max(1, int(round(width * SS))))

    def circle(self, c, r, col, width=0):
        pygame.draw.circle(self.s, col, (int(c[0] * SS), int(c[1] * SS)), max(1, int(r * SS)), int(width * SS))

    def ellipse(self, x, y, w, h, col, width=0):
        pygame.draw.ellipse(self.s, col, (x * SS, y * SS, w * SS, h * SS), int(width * SS))

    def text(self, txt, x, y, px, col, max_w=None):
        f = font(px * SS)
        if max_w:
            while px > 5 and f.size(txt)[0] > max_w * SS:
                px -= 1
                f = font(px * SS)
        img = f.render(txt, True, col)
        self.s.blit(img, img.get_rect(center=(int(x * SS), int(y * SS))))

    def hazard(self, x, y, w, h, period=14):
        old = self.s.get_clip()
        self.s.set_clip(pygame.Rect(x * SS, y * SS, w * SS, h * SS))
        self.rect(x, y, w, h, (30, 32, 38))
        t = x - h - period
        while t < x + w + period:
            self.poly([(t, y + h), (t + period / 2, y + h),
                       (t + period / 2 + h, y), (t + h, y)], (236, 190, 48))
            t += period
        self.s.set_clip(old)

    def blit(self, dst, v, side, left, top):
        """Project onto a back wall. left is the wall coordinate at the texture's screen-left edge."""
        slope = 0.5 if side == "N" else -0.5
        ox, oy = v.p(left, 0, top) if side == "N" else v.p(0, left, top)
        corners = [(0, 0), (self.w, slope * self.w), (0, self.h), (self.w, slope * self.w + self.h)]
        miny = math.floor(min(c[1] for c in corners)) - 1
        maxy = math.ceil(max(c[1] for c in corners)) + 2
        ix0, iy0 = math.floor(ox), math.floor(oy) + miny
        ow, oh = self.w + 2, maxy - miny + 1

        rgb = pygame.surfarray.array3d(self.s).astype(np.float32)
        alpha = pygame.surfarray.array_alpha(self.s).astype(np.float32) / 255.0
        src = np.zeros((self.w * SS + 2, self.h * SS + 2, 4), np.float32)
        src[1:-1, 1:-1, :3] = rgb * alpha[..., None]
        src[1:-1, 1:-1, 3] = alpha

        dx = (np.arange(ow, dtype=np.float32)[:, None] + ix0 + 0.5) - ox
        dy = (np.arange(oh, dtype=np.float32)[None, :] + iy0 + 0.5) - oy
        tx = dx * SS - 0.5 + 1
        ty = (dy - slope * dx) * SS - 0.5 + 1
        tx = np.broadcast_to(tx, ty.shape)
        x0 = np.floor(tx).astype(np.int32)
        y0 = np.floor(ty).astype(np.int32)
        fx = (tx - x0)[..., None]
        fy = (ty - y0)[..., None]

        def sample(xx, yy):
            inside = (xx >= 0) & (yy >= 0) & (xx < src.shape[0]) & (yy < src.shape[1])
            out = src[np.clip(xx, 0, src.shape[0] - 1), np.clip(yy, 0, src.shape[1] - 1)]
            return out * inside[..., None]

        out = (sample(x0, y0) * (1 - fx) * (1 - fy) + sample(x0 + 1, y0) * fx * (1 - fy)
               + sample(x0, y0 + 1) * (1 - fx) * fy + sample(x0 + 1, y0 + 1) * fx * fy)
        a = out[..., 3]
        col = out[..., :3] / np.maximum(a[..., None], 1e-5)
        surf = pygame.Surface((ow, oh), pygame.SRCALPHA, 32)
        pygame.surfarray.blit_array(surf, np.clip(col, 0, 255).astype(np.uint8))
        pygame.surfarray.pixels_alpha(surf)[:] = np.clip(a * 255, 0, 255).astype(np.uint8)
        dst.blit(surf, (ix0, iy0))


def chamfer(x0, y0, x1, y1, c):
    return [(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c)]


def launch_doors(tiles):
    c = Canvas(tiles, 184)
    w, h = c.w, c.h
    c.poly(chamfer(0, 0, w, h, 18), (28, 32, 42))
    c.poly(chamfer(3, 3, w - 3, h - 1, 16), (112, 122, 138))
    c.poly(chamfer(8, 7, w - 8, h - 2, 13), (48, 54, 68))

    # header sign
    c.rect(24, 8, w - 48, 25, (20, 24, 34), radius=3)
    c.rect(24, 8, w - 48, 25, (150, 160, 174), 1, radius=3)
    c.text("POD BAY DOORS", w / 2, 20.5, 17, (240, 236, 220), max_w=w - 150)
    for x in (38, w - 66):
        c.hazard(x, 15, 28, 11, 8)

    top, bot = 38, h - 13
    mid = w / 2
    left, right = 20, w - 20

    # two heavy outer leaves
    for side in (0, 1):
        x0 = left if side == 0 else mid + 3
        x1 = mid - 3 if side == 0 else right
        if side == 0:
            leaf = [(x0 + 14, top), (x1, top), (x1, bot), (x0, bot), (x0, top + 14)]
        else:
            leaf = [(x0, top), (x1 - 14, top), (x1, top + 14), (x1, bot), (x0, bot)]
        c.poly(leaf, (190, 196, 202) if side == 0 else (178, 186, 196))
        c.poly(leaf, (70, 78, 92), 2)
        c.rect(x0 + 7, top + 7, x1 - x0 - 14, bot - top - 14, (146, 154, 166), 1, radius=5)

        # lower recessed panels
        n = 3
        pw = (x1 - x0 - 22) / n
        for j in range(n):
            px = x0 + 11 + j * pw
            c.rect(px + 2, bot - 40, pw - 4, 23, (160, 168, 180), radius=2)
            c.line((px + 3, bot - 40), (px + pw - 3, bot - 40), (222, 226, 230), 1)
            c.line((px + 3, bot - 17), (px + pw - 3, bot - 17), (112, 120, 134), 1)

    # solid armoured plating where the observation windows used to be: each leaf
    # carries a big recessed panel with horizontal reinforcing ribs and rivets
    for side in (0, 1):
        x0 = left if side == 0 else mid + 3
        x1 = mid - 3 if side == 0 else right
        if side == 0:
            frame = [(x0 + 14, top + 8), (x1 - 6, top + 8), (x1 - 6, top + 82), (x0 + 6, top + 82), (x0 + 6, top + 16)]
            panel = [(x0 + 17, top + 12), (x1 - 10, top + 12), (x1 - 10, top + 78), (x0 + 10, top + 78), (x0 + 10, top + 19)]
        else:
            frame = [(x0 + 6, top + 8), (x1 - 14, top + 8), (x1 - 6, top + 16), (x1 - 6, top + 82), (x0 + 6, top + 82)]
            panel = [(x0 + 10, top + 12), (x1 - 17, top + 12), (x1 - 10, top + 19), (x1 - 10, top + 78), (x0 + 10, top + 78)]
        c.poly(frame, (150, 158, 170))
        c.poly(frame, (84, 92, 106), 1)
        c.poly(panel, (196, 202, 210) if side == 0 else (186, 192, 202))
        c.poly(panel, (104, 112, 126), 1)
        px0 = (x0 + 10) if side else (x0 + 12)
        px1 = (x1 - 12) if side == 0 else (x1 - 12)
        # reinforcing ribs across the panel
        for yy in (top + 30, top + 47, top + 64):
            c.rect(px0 + 3, yy - 3, px1 - px0 - 6, 6, (160, 168, 180), radius=1)
            c.line((px0 + 4, yy - 3), (px1 - 4, yy - 3), (232, 236, 240), 1)
            c.line((px0 + 4, yy + 3), (px1 - 4, yy + 3), (120, 128, 142), 1)
        # rivets around the panel edge
        for xx in range(int(px0 + 8), int(px1 - 4), 16):
            c.circle((xx, top + 17), 1.4, (96, 104, 118))
            c.circle((xx, top + 73), 1.4, (96, 104, 118))
        # central vertical stiffener
        mx = (px0 + px1) / 2
        c.rect(mx - 3, top + 13, 6, 64, (168, 176, 188))
        c.line((mx - 3, top + 13), (mx - 3, top + 77), (226, 230, 234), 1)

    # central seam between the two sealed leaves
    c.rect(mid - 3, top, 6, bot - top, (40, 46, 58))
    c.line((mid, top), (mid, bot), (18, 20, 28), 1)

    # leaf numbers and outward-opening chevrons
    for side, cx in ((0, (left + mid) / 2), (1, (mid + right) / 2)):
        yy = top + 91
        c.text("01" if side == 0 else "02", cx + (-30 if side == 0 else 30), yy, 12, (48, 54, 66))
        direction = -1 if side == 0 else 1
        for j in range(3):
            ax = cx + direction * (j * 9 - 2)
            c.poly([(ax, yy - 5), (ax + direction * 5, yy), (ax, yy + 5),
                    (ax + direction * 3, yy + 5), (ax + direction * 8, yy),
                    (ax + direction * 3, yy - 5)], (190, 112, 36))

    # locking bars across the centre seam
    for yy in (top + 88, bot - 29):
        c.rect(mid - 17, yy - 5, 34, 11, (54, 60, 74), radius=2)
        c.rect(mid - 14, yy - 3, 28, 6, (126, 134, 148), radius=1)
        c.circle((mid - 11, yy), 1.5, (230, 190, 70))
        c.circle((mid + 11, yy), 1.5, (230, 190, 70))

    # side jambs with hazard stripes and hydraulic rams
    for x in (5, w - 18):
        c.rect(x, 22, 13, h - 25, (62, 68, 82))
        c.hazard(x + 2, 39, 9, h - 51, 10)
        c.rect(x, 22, 13, h - 25, (28, 32, 42), 1)
    for yy in range(44, h - 18, 30):
        for x in (left + 5, right - 5):
            c.circle((x, yy), 1.6, (82, 90, 104))

    # threshold
    c.hazard(5, h - 11, w - 10, 10, 14)
    c.rect(5, h - 11, w - 10, 10, (28, 32, 42), 1)
    return c


def hal_panel():
    c = Canvas(1.65, 142)
    w, h = c.w, c.h
    c.rect(0, 0, w, h, (34, 38, 48), radius=5)
    c.rect(3, 3, w - 6, h - 6, (150, 156, 166), radius=4)
    c.rect(7, 7, w - 14, h - 14, (16, 17, 22), radius=3)

    # no lettering: the red eye sits centred in the upper part of the unit
    cx, cy = w / 2, 50
    c.rect(cx - 33, cy - 33, 66, 66, (30, 30, 36), radius=4)
    c.circle((cx, cy), 30, (8, 8, 12))
    c.circle((cx, cy), 28, (92, 94, 104))
    c.circle((cx, cy), 24.5, (38, 12, 16))
    c.circle((cx, cy), 21, (112, 18, 22))
    c.circle((cx, cy), 18, (190, 28, 28))
    c.circle((cx, cy), 13.5, (238, 48, 32))
    c.circle((cx, cy), 9, (255, 112, 42))
    c.circle((cx, cy), 5, (255, 218, 120))
    c.circle((cx - 7, cy - 8), 3.3, (255, 230, 210))

    # speaker grille and status switches
    for row in range(3):
        for col in range(9):
            c.circle((w / 2 - 24 + col * 6, 99 + row * 5), 1.2, (76, 78, 88))
    for i in range(5):
        x = w / 2 - 27 + i * 11
        c.rect(x, 120, 8, 10, (52, 54, 64), radius=1)
        c.rect(x + 2, 122, 4, 3, (240, 70, 54) if i in (0, 3) else (110, 190, 210))
    return c


def draw_walls(surf, v, room):
    # West wall: the large outer launch doors. Its screen-left end is the larger y.
    a, b = 0.45, room.h - 0.40
    launch_doors(b - a).blit(surf, v, "W", b, 186)
    hal_panel().blit(surf, v, "N", HAL_X - 1.65 / 2, 164)

    # North-right wall: a small launch-control board above the EVA suit lockers.
    c = Canvas(2.25, 48)
    c.rect(0, 0, c.w, c.h, (30, 34, 44), radius=3)
    c.rect(2, 2, c.w - 4, c.h - 4, (142, 150, 162), radius=2)
    c.rect(5, 5, c.w - 10, c.h - 10, (18, 30, 42), radius=2)
    c.text("EVA CONTROL", c.w / 2, 15, 11, (150, 220, 240))
    c.text("BAY PRESSURISED", c.w / 2, 33, 9, (120, 230, 160), max_w=c.w - 18)
    c.blit(surf, v, "N", 5.55, 176)


def _glow(radius, col, strength):
    key = ("glow", radius, col, strength)
    if key not in _cache:
        size = radius * 2 + 1
        yy, xx = np.mgrid[-radius:radius + 1, -radius:radius + 1].astype(np.float32)
        d = np.sqrt(xx * xx + yy * yy) / radius
        k = np.clip(1.0 - d, 0, 1) ** 2 * strength
        arr = np.zeros((size, size, 3), np.uint8)
        for i in range(3):
            arr[..., i] = (k.T * col[i]).astype(np.uint8)
        s = pygame.Surface((size, size))
        pygame.surfarray.blit_array(s, arr)
        _cache[key] = s
    return _cache[key]


def draw_live(surf, v, room, t):
    pulse = 0.5 + 0.5 * math.sin(t * 2.2)
    level = int(round(pulse * 5))
    cx, cy = v.p(HAL_X, 0, 164 - 50)
    g = _glow(58, (255, 30, 20), round(0.30 + level * 0.035, 3))
    surf.blit(g, (cx - 58, cy - 58), special_flags=pygame.BLEND_RGB_ADD)

    # amber warning lamps at the upper corners of the launch doors
    a, b = 0.45, room.h - 0.40
    on = int(t * 1.5) % 2 == 0
    for y in (a + 0.20, b - 0.20):
        x0, y0 = v.p(0, y, 166)
        if on:
            g = _glow(22, (255, 150, 30), 0.55)
            surf.blit(g, (x0 - 22, y0 - 22), special_flags=pygame.BLEND_RGB_ADD)
        pygame.draw.circle(surf, (30, 30, 34), (int(x0), int(y0)), 6)
        pygame.draw.circle(surf, (255, 184, 54) if on else (150, 92, 30), (int(x0), int(y0)), 4)
        pygame.draw.circle(surf, (255, 236, 160) if on else (190, 120, 40), (int(x0) - 1, int(y0) - 1), 1)


class _Local:
    def __init__(self, ox, oy):
        self.ox, self.oy = ox, oy

    def p(self, x, y, z=0.0):
        return (self.ox + (x - y) * 56, self.oy + (x + y) * 28 - z)


def _limb(s, pts, width, col):
    pygame.draw.lines(s, (38, 42, 52), False, pts, width + 4)
    pygame.draw.lines(s, col, False, pts, width)
    for p in pts:
        pygame.draw.circle(s, (38, 42, 52), (int(p[0]), int(p[1])), width // 2 + 2)
        pygame.draw.circle(s, col, (int(p[0]), int(p[1])), max(2, width // 2))
        pygame.draw.circle(s, (232, 184, 58), (int(p[0]), int(p[1])), max(1, width // 4))


def _pod_sprite():
    if "pod" in _cache:
        return _cache["pod"]
    # draw at double resolution via a scaled local view
    scale = 2

    class Hi(_Local):
        def p(self, x, y, z=0.0):
            a, b = super().p(x, y, z)
            return a * scale, b * scale

    # scenery primitives draw some details in raw pixels, so build the cradle at 1x
    # and the spherical pod on a supersampled surface.
    pk = POD_SCALE
    W, H = int(round(260 * pk)) + 8, int(round(270 * pk)) + 8
    ax, ay = 130 * pk + 4, 205 * pk + 4
    s = pygame.Surface((W, H), pygame.SRCALPHA)
    v = _Local(ax, ay)
    sc.shadow(s, v, 0, 0, 0.95 * pk, 0.90 * pk)

    # launch cradle base
    sc.box(s, v, -0.86 * pk, -0.86 * pk, 0.86 * pk, 0.86 * pk, 0, 13 * pk, (82, 90, 104), top=(126, 134, 146), outline=(34, 38, 48))
    sc.hazard_band_y(s, v, 0.86 * pk, -0.84 * pk, 0.84 * pk, 3 * pk, 10 * pk, step=0.21 * pk)
    sc.hazard_band_x(s, v, 0.86 * pk, -0.84 * pk, 0.84 * pk, 3 * pk, 10 * pk, step=0.21 * pk)
    sc.deck_ellipse(s, v, 0, 0, 0.98 * pk, (62, 68, 80), z=13 * pk)
    sc.deck_ellipse(s, v, 0, 0, 0.98 * pk, (170, 178, 188), 2, z=13 * pk)

    # rear cradle uprights
    for px, py in ((-0.66 * pk, 0.30 * pk), (0.30 * pk, -0.66 * pk)):
        sc.box(s, v, px - 0.12 * pk, py - 0.12 * pk, px + 0.12 * pk, py + 0.12 * pk, 13 * pk, 92 * pk, (190, 150, 52),
               top=(232, 196, 84), outline=(48, 44, 36))
    sc.cylinder(s, v, 0, 0, 0.48 * pk, 13 * pk, 40 * pk, (90, 98, 112), top=(130, 138, 150))

    hi = pygame.Surface((W * scale, H * scale), pygame.SRCALPHA)

    def P(x, y):
        return (int(round((ax + x) * scale)), int(round((ay + y) * scale)))

    def circ(x, y, r, col, width=0):
        pygame.draw.circle(hi, col, P(x, y), max(1, int(round(r * scale))), int(width * scale))

    def ell(x, y, w, h, col, width=0):
        pygame.draw.ellipse(hi, col, ((ax + x) * scale, (ay + y) * scale, w * scale, h * scale), int(width * scale))

    def line(a, b, col, width=1):
        pygame.draw.line(hi, col, P(*a), P(*b), max(1, int(round(width * scale))))

    def poly(pts, col, width=0):
        pygame.draw.polygon(hi, col, [P(*p) for p in pts], int(width * scale))

    cz = -108 * pk
    R = 68 * pk

    # antenna and rear thruster housings
    line((18 * pk, cz - 58 * pk), (30 * pk, cz - 88 * pk), (60, 66, 78), 3 * pk)
    circ(30 * pk, cz - 89 * pk, 3.5 * pk, (235, 70, 54))
    for d in (-1, 1):
        x = d * 65 * pk
        poly([(x - 13 * pk, cz - 24 * pk), (x + 13 * pk, cz - 24 * pk), (x + 16 * pk, cz + 20 * pk), (x - 16 * pk, cz + 20 * pk)], (48, 54, 66))
        poly([(x - 10 * pk, cz - 21 * pk), (x + 10 * pk, cz - 21 * pk), (x + 12 * pk, cz + 16 * pk), (x - 12 * pk, cz + 16 * pk)],
             (150, 158, 170) if d < 0 else (116, 124, 138))
        ell(x - 12 * pk, cz + 12 * pk, 24 * pk, 12 * pk, (36, 40, 50))
        ell(x - 7 * pk, cz + 14 * pk, 14 * pk, 7 * pk, (70, 150, 180))

    # shaded spherical hull
    xs = (np.arange(W * scale, dtype=np.float32)[:, None] + 0.5) / scale - ax
    ys = (np.arange(H * scale, dtype=np.float32)[None, :] + 0.5) / scale - (ay + cz)
    nx, ny = xs / R, ys / R
    d2 = nx * nx + ny * ny
    nz = np.sqrt(np.clip(1 - d2, 0, 1))
    light = np.clip(-0.42 * nx - 0.52 * ny + 0.74 * nz, 0, 1)
    spec = np.clip(-0.30 * nx - 0.42 * ny + 0.855 * nz, 0, 1) ** 28
    base = np.array([72, 82, 102], np.float32)
    bright = np.array([246, 246, 238], np.float32)
    kk = (0.12 + 0.88 * light)[..., None]
    col = base + (bright - base) * kk + spec[..., None] * 30
    # painted orange equatorial band following the sphere
    band = ny - 0.30 * (1 - nx * nx) + 0.02
    stripe = (np.abs(band - 0.30) < 0.065) | (np.abs(band - 0.46) < 0.018)
    orange = np.array([226, 142, 42], np.float32) * (0.45 + 0.55 * light)[..., None]
    col = np.where(stripe[..., None], orange, col)
    edge = np.clip((1 - np.sqrt(d2)) * R * scale + 0.5, 0, 1)
    sphere = pygame.Surface((W * scale, H * scale), pygame.SRCALPHA, 32)
    pygame.surfarray.blit_array(sphere, np.clip(col, 0, 255).astype(np.uint8))
    pygame.surfarray.pixels_alpha(sphere)[:] = (edge * 255).astype(np.uint8)
    hi.blit(sphere, (0, 0))
    circ(0, cz, R, (48, 54, 68), 2)

    # hull panel seams
    seam = []
    for j in range(31):
        u = -0.94 + 1.88 * j / 30
        seam.append((u * R, cz + (-0.48 + 0.20 * (1 - u * u)) * R))
    pygame.draw.lines(hi, (150, 156, 166), False, [P(*p) for p in seam], scale)
    for d in (-1, 1):
        pts = []
        for j in range(21):
            u = -0.96 + 1.92 * j / 20
            xx = d * (0.72 + 0.16 * math.cos(u * 1.5)) * math.sqrt(max(0, 1 - u * u))
            pts.append((xx * R, cz + u * R))
        pygame.draw.lines(hi, (140, 148, 160), False, [P(*p) for p in pts], scale)

    # three round cockpit windows, as on the classic EVA pod
    for wx, wy, wr in ((-25 * pk, -17 * pk, 21 * pk), (25 * pk, -17 * pk, 21 * pk), (0, 20 * pk, 19 * pk)):
        cy = cz + wy
        circ(wx, cy + 2 * pk, wr + 5 * pk, (92, 100, 114))
        circ(wx, cy, wr + 4 * pk, (112, 120, 134))
        circ(wx, cy, wr + 2 * pk, (224, 226, 224))
        circ(wx, cy, wr, (30, 38, 54))
        for j in range(10):
            f = j / 9
            circ(wx + 2 * pk * f, cy + 3 * pk * f, max(2, (wr - 2 * pk) * (1 - 0.72 * f)),
                 sc.mix((12, 28, 48), (34, 104, 142), f))
        # glass reflection
        pygame.draw.arc(hi, (150, 220, 240),
                        ((ax + wx - wr + 5 * pk) * scale, (ay + cy - wr + 5 * pk) * scale,
                         (wr * 2 - 10 * pk) * scale, (wr * 2 - 10 * pk) * scale),
                        math.radians(100), math.radians(165), max(1, int(3 * pk * scale)))
        circ(wx + wr * 0.38, cy + wr * 0.35, 1.8 * pk, (100, 180, 210))
        for j in range(6):
            ang = j * math.tau / 6
            circ(wx + math.cos(ang) * (wr + 2.5 * pk), cy + math.sin(ang) * (wr + 2.5 * pk), 0.9 * pk, (80, 86, 98))

    # top hatch
    ell(-17 * pk, cz - R - 3 * pk, 34 * pk, 13 * pk, (70, 76, 90))
    ell(-15 * pk, cz - R - 5 * pk, 30 * pk, 11 * pk, (206, 210, 212))
    ell(-8 * pk, cz - R - 3 * pk, 16 * pk, 6 * pk, (120, 128, 140))

    # articulated manipulator arms and claws
    for d in (-1, 1):
        pts = [(d * 57 * pk, cz + 20 * pk), (d * 88 * pk, cz + 34 * pk), (d * 94 * pk, cz + 66 * pk), (d * 78 * pk, cz + 80 * pk)]
        _limb(hi, [P(*p) for p in pts], int(round(9 * pk * scale)), (188, 194, 200) if d < 0 else (158, 166, 178))
        hx, hy = pts[-1]
        pygame.draw.lines(hi, (40, 44, 54), False,
                          [P(hx - 9 * pk, hy + 3 * pk), P(hx - 8 * pk, hy + 15 * pk), P(hx - 2 * pk, hy + 18 * pk)], max(1, int(round(4 * pk * scale))))
        pygame.draw.lines(hi, (40, 44, 54), False,
                          [P(hx + 8 * pk, hy + 2 * pk), P(hx + 10 * pk, hy + 14 * pk), P(hx + 4 * pk, hy + 18 * pk)], max(1, int(round(4 * pk * scale))))
        circ(hx, hy, 6 * pk, (226, 174, 48))
        circ(hx, hy, 6 * pk, (60, 54, 40), 1)

    s.blit(pygame.transform.smoothscale(hi, (W, H)), (0, 0))

    # front retaining clamps
    for px, py in ((-0.62 * pk, 0.64 * pk), (0.64 * pk, -0.30 * pk), (0.58 * pk, 0.58 * pk)):
        sc.box(s, v, px - 0.13 * pk, py - 0.13 * pk, px + 0.13 * pk, py + 0.13 * pk, 12 * pk, 48 * pk, (214, 170, 54),
               top=(244, 208, 100), outline=(54, 48, 36))
        c = v.p(px, py + 0.13 * pk, 36 * pk)
        pygame.draw.circle(s, (90, 240, 170), (int(c[0]), int(c[1])), max(2, int(round(2 * pk))))

    _cache["pod"] = (s, ax, ay)
    return _cache["pod"]


def eva_pod(s, v, x, y, t):
    img, ax, ay = _pod_sprite()
    cx, cy = v.p(x, y)
    s.blit(img, (cx - ax, cy - ay))


def launch_deck(s, v, x, y, t=0.0):
    """Painted launch lane running from the outer doors to the pod cradle."""
    k = POD_SCALE
    # guide rails from the west wall
    for yy in (y - 0.62 * k, y + 0.62 * k):
        pygame.draw.polygon(s, (42, 46, 56), sc.deck_poly(v, [(0.03, yy - 0.10 * k), (x, yy - 0.10 * k),
                                                               (x, yy + 0.10 * k), (0.03, yy + 0.10 * k)]))
        pygame.draw.line(s, (176, 182, 190), v.p(0.03, yy), v.p(x, yy), 3)
    for i in range(int((x - 0.15) / (0.25 * k))):
        xx = 0.15 + i * 0.25 * k
        pygame.draw.line(s, (100, 106, 116), v.p(xx, y - 0.72 * k), v.p(xx, y + 0.72 * k), 3)

    pad = 1.65 * k
    x0, x1 = x - pad, x + pad
    y0, y1 = y - pad, y + pad
    sc.hazard_border(s, v, max(0.08, x0), y0, x1, y1, width=0.18 * k, step=0.28 * k)
    sc.deck_ellipse(s, v, x, y, pad, (210, 214, 210), 2)
    sc.deck_ellipse(s, v, x, y, 1.48 * k, (120, 150, 164), 1)

    # chevrons in front of the cradle pointing towards the outer doors
    for i in range(2):
        cx = x + (2.05 + i * 0.48) * k
        pts = [(cx, y), (cx + 0.30 * k, y - 0.42 * k), (cx + 0.46 * k, y - 0.42 * k),
               (cx + 0.16 * k, y), (cx + 0.46 * k, y + 0.42 * k), (cx + 0.30 * k, y + 0.42 * k)]
        pygame.draw.polygon(s, (224, 184, 62), sc.deck_poly(v, pts))

    # threshold strip directly inside the outer launch doors
    n = 22
    a, b = 0.55, 7.50
    for i in range(n):
        ya = a + (b - a) * i / n
        yb = a + (b - a) * (i + 1) / n
        pygame.draw.polygon(s, (226, 184, 50) if i % 2 == 0 else (32, 34, 40),
                            sc.deck_poly(v, [(0.02, ya), (0.25, ya), (0.25, yb), (0.02, yb)]))
