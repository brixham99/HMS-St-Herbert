"""Closed spacecraft blast doors for HMS St Herbert.

Each door is painted once, front-on, as a detailed pale steel-blue double sliding
door (after the reference bulkhead: dark angled bands, amber trim, cyan status
strips, caution kick-plate, striped jambs), split into two interlocking leaves
plus a fixed bevelled frame. The pieces are then warped into strict 2:1 isometric
projection for each wall orientation and cached, so drawing a door each frame is
just a few blits.
"""
from __future__ import annotations

import math
import os

import pygame
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TILE_W, TILE_H = 112, 56

# Near-side (front-edge S / E) doors are ghosted like the see-through front-edge
# door frames in Haunted Mansion, so the floor, props and characters read through them.
NEAR_ALPHA = 84            # leaves and dark opening, ~33%
NEAR_FRAME_ALPHA = 100     # frame, jambs and status lamps a touch clearer, ~39%

SS = 3                      # texture supersampling (texture px per screen px)
DOOR_H = 150                # leaf height in screen px (taller than Archie / Holly)
JAMB = 17                   # side jamb width, screen px
HEAD = 24                   # header height above the leaves, screen px
TOPZ = DOOR_H + HEAD + 5    # top of the frame
BOTZ = -5                   # bottom lip
MARGIN = 6

# palette (pale steel-blue / icy blue-grey)
STEEL = (172, 192, 206)
STEEL_LT = (206, 220, 230)
STEEL_HI = (228, 238, 244)
STEEL_MID = (146, 166, 182)
STEEL_DK = (104, 122, 140)
FRAME = (150, 172, 190)
FRAME_DK = (84, 100, 118)
FRAME_LT = (196, 212, 224)
BAND = (58, 68, 82)
BAND_LT = (84, 96, 112)
AMBER = (236, 176, 44)
AMBER_DK = (150, 104, 20)
AMBER_LT = (255, 214, 110)
CYAN = (96, 236, 255)
CYAN_DK = (30, 120, 150)
RED = (255, 64, 52)
RED_DK = (140, 26, 24)
INK = (34, 42, 54)
SEAM = (40, 48, 60)

_font_cache = {}


def _font(px):
    if px not in _font_cache:
        p = "/usr/share/fonts/truetype/sand-box/google/Aldrich/Aldrich-Regular.ttf"
        if not os.path.exists(p):
            p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        _font_cache[px] = pygame.font.Font(p, px) if os.path.exists(p) else pygame.font.SysFont(None, px, bold=True)
    return _font_cache[px]


class Flat:
    """Front-on drawing helper: x in screen px from the left edge of the opening,
    z in screen px up from the floor. Everything is drawn at SS supersampling."""

    def __init__(self, x0, x1, mirror_text=False):
        self.x0 = x0
        self.mirror_text = mirror_text
        w = int(round((x1 - x0) * SS))
        h = int(round((TOPZ - BOTZ) * SS))
        self.s = pygame.Surface((w, h), pygame.SRCALPHA)

    def P(self, x, z):
        return ((x - self.x0) * SS, (TOPZ - z) * SS)

    def poly(self, pts, col, width=0):
        pygame.draw.polygon(self.s, col, [self.P(x, z) for x, z in pts], int(round(width * SS)))

    def rect(self, x0, z0, x1, z1, col, width=0):
        self.poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], col, width)

    def line(self, a, b, col, width=1.0):
        pygame.draw.line(self.s, col, self.P(*a), self.P(*b), max(1, int(round(width * SS))))

    def circle(self, c, r, col, width=0):
        pygame.draw.circle(self.s, col, self.P(*c), max(1, int(round(r * SS))), int(round(width * SS)))

    def text(self, txt, x, z, px, col, anchor="center"):
        img = _font(int(px * SS)).render(txt, True, col)
        if self.mirror_text:
            img = pygame.transform.flip(img, True, False)
        r = img.get_rect()
        setattr(r, anchor, self.P(x, z))
        self.s.blit(img, r)


def _hazard(f, x0, x1, z0, z1, period=7.0, a=AMBER, b=INK, slope=0.9):
    """Diagonal hazard stripes clipped to a rectangle (drawn as slanted bands)."""
    clip = f.s.get_clip()
    p0 = f.P(x0, z1)
    p1 = f.P(x1, z0)
    f.s.set_clip(pygame.Rect(p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1]))
    f.rect(x0, z0, x1, z1, b)
    x = x0 - (z1 - z0) * slope - period
    i = 0
    while x < x1 + period:
        # band leaning up to the right
        f.poly([(x, z0), (x + period * 0.5, z0), (x + period * 0.5 + (z1 - z0) * slope, z1),
                (x + (z1 - z0) * slope, z1)], a)
        x += period
        i += 1
    f.s.set_clip(clip)


def _chevron(f, x, z, size, col, down=True):
    d = 1 if down else -1
    f.line((x - size, z + d * size * 0.6), (x, z - d * size * 0.4), col, 1.4)
    f.line((x, z - d * size * 0.4), (x + size, z + d * size * 0.6), col, 1.4)


def _leaf(side, locked, label, mirror_text=False):
    """One leaf. side 'L' or 'R'. The leaf includes its half of the centre seam."""
    OW = TILE_W          # opening width in screen px (2 tiles * 56)
    if side == "L":
        f = Flat(-2, OW / 2 + 1, mirror_text)
        xa, xb = 0, OW / 2
    else:
        f = Flat(OW / 2 - 1, OW + 2, mirror_text)
        xa, xb = OW / 2, OW
    mirror = side == "R"

    def mx(x):
        return OW - x if mirror else x

    def mp(pts):
        return [(mx(x), z) for x, z in pts]

    H = DOOR_H
    # base plate with bevel
    f.rect(xa, 0, xb, H, STEEL)
    # subtle vertical panel gradient bands
    f.rect(xa, 0, xb, H, STEEL, 0)
    # outer bevel edges
    outer = xa if side == "L" else xb
    inner = xb if side == "L" else xa
    f.line((outer + (1 if side == "L" else -1), 1), (outer + (1 if side == "L" else -1), H - 1), STEEL_HI, 1.5)
    f.line((xa, H - 1), (xb, H - 1), STEEL_HI, 1.5)
    f.line((xa, 1), (xb, 1), STEEL_DK, 1.5)

    # dark-grey angled geometric band on the outer part of the leaf (reference: big arrow-like band)
    band = [(3, H - 4), (17, H - 4), (17, H - 40), (27, H - 52), (27, 50), (20, 42), (20, 8), (12, 8), (12, 44), (3, 52)]
    f.poly(mp(band), BAND)
    # bevel highlight along the band edge
    f.line(mp([(17, H - 4)])[0], mp([(17, H - 40)])[0], BAND_LT, 1)
    # small bolts
    for (bx, bz) in ((9, H - 12), (9, 60)):
        c = mp([(bx, bz)])[0]
        f.circle(c, 1.6, STEEL_DK)
        f.circle((c[0] - 0.4, c[1] + 0.4), 0.8, STEEL_LT)
    # small black/white checker marker near the top outer corner
    for i, (dx, dz) in enumerate(((0, 0), (3.2, 0), (0, -3.2), (3.2, -3.2))):
        c = mp([(6 + dx, H - 12 + dz)])[0]
        f.rect(c[0], c[1] - 3.0, c[0] + 3.0, c[1], (236, 240, 244) if i in (1, 2) else (22, 26, 32))

    # glowing vertical status strip on the band
    glow = RED if locked else CYAN
    glow_dk = RED_DK if locked else CYAN_DK
    c0 = mp([(21.5, 96)])[0]
    c1 = mp([(24.0, 76)])[0]
    gx0, gx1 = min(c0[0], c1[0]), max(c0[0], c1[0])
    halo = pygame.Surface(f.s.get_size(), pygame.SRCALPHA)
    hp0 = f.P(gx0 - 3, 99)
    hp1 = f.P(gx1 + 3, 73)
    pygame.draw.rect(halo, (*glow, 70), pygame.Rect(hp0[0], hp0[1], hp1[0] - hp0[0], hp1[1] - hp0[1]), border_radius=4 * SS)
    f.s.blit(halo, (0, 0))
    f.rect(gx0, 76, gx1, 96, glow_dk)
    f.rect(gx0 + 0.6, 77, gx1 - 0.6, 95, glow)
    # lower short status strip
    c0 = mp([(14.5, 40)])[0]
    c1 = mp([(17.0, 24)])[0]
    gx0, gx1 = min(c0[0], c1[0]), max(c0[0], c1[0])
    f.rect(gx0, 24, gx1, 40, glow_dk)
    f.rect(gx0 + 0.6, 25, gx1 - 0.6, 39, glow)
    # chevrons
    cc = mp([(22.7, 66)])[0]
    _chevron(f, cc[0], cc[1], 3.2, STEEL_MID, down=True)
    cc = mp([(15.7, 18)])[0]
    _chevron(f, cc[0], cc[1], 3.0, STEEL_MID, down=True)

    # amber trim: vertical strip beside the centre panel, turning into the centre outline
    t0 = mp([(31, H - 3)])[0]
    t1 = mp([(34, 62)])[0]
    f.rect(min(t0[0], t1[0]), 62, max(t0[0], t1[0]), H - 3, AMBER)
    f.line((min(t0[0], t1[0]) + 0.6, 63), (min(t0[0], t1[0]) + 0.6, H - 4), AMBER_LT, 0.8)
    # centre panel outline (amber), stepped like the reference
    outline = [(34, H - 3), (34, 62), (40, 56), (50, 56), (56, 51)]
    pts = mp(outline)
    for p, q in zip(pts, pts[1:]):
        f.line(p, q, AMBER, 3.0)
    # top vent grille in the centre panel
    v0 = mp([(41, H - 9)])[0]
    v1 = mp([(52, H - 25)])[0]
    vx0, vx1 = min(v0[0], v1[0]), max(v0[0], v1[0])
    f.rect(vx0, H - 25, vx1, H - 9, STEEL_DK)
    for i in range(5):
        z = H - 22.5 + i * 3.0
        f.line((vx0 + 1.2, z), (vx1 - 1.2, z), INK, 1.2)
    # small dark square below vent
    q0 = mp([(43.5, H - 32)])[0]
    q1 = mp([(49.5, H - 38)])[0]
    f.rect(min(q0[0], q1[0]), H - 38, max(q0[0], q1[0]), H - 32, (18, 22, 28))
    f.rect(min(q0[0], q1[0]), H - 38, max(q0[0], q1[0]), H - 32, STEEL_DK, 0.8)
    # tiny cyan dash
    d0 = mp([(43, H - 43)])[0]
    d1 = mp([(50, H - 45)])[0]
    f.rect(min(d0[0], d1[0]), H - 45, max(d0[0], d1[0]), H - 43, glow)

    # panel seams
    s0 = mp([(38, 50)])[0]
    f.line((s0[0], 50), (s0[0], 30), STEEL_MID, 0.8)

    # stencilled deck text across the middle (split over the two leaves)
    if (side == "L") != mirror_text:
        f.text("DECK", OW / 2 - 4, 45, 11, INK, anchor="midright")
    else:
        f.text(label, OW / 2 + 4, 45, 11, INK, anchor="midleft")

    # lower dark-grey arch band
    lower = [(27, 30), (34, 24), (56, 24), (56, 17), (37, 17), (30, 23), (30, 0), (24, 0), (24, 26)]
    f.poly(mp(lower), BAND)
    # caution kick-plate at bottom centre
    k0 = mp([(34, 0)])[0]
    k1 = mp([(56, 13)])[0]
    kx0, kx1 = min(k0[0], k1[0]), max(k0[0], k1[0])
    f.rect(kx0, 0, kx1, 13, AMBER)
    for sx in (kx0 + 3.5, kx1 - 6.5):
        f.rect(sx, 2.5, sx + 3.0, 9.5, INK)
    f.line((kx0, 13), (kx1, 13), AMBER_LT, 0.8)
    # tiny stencil above kick plate
    if side == "R":
        f.text("HMS ST HERBERT", OW / 2 + 3, 20.5, 4, STEEL_DK, anchor="midleft")

    if locked:
        # sealed: amber/black hazard bar across the leaf and a red lock lamp
        _hazard(f, xa, xb, 100, 110, period=8.0)
        f.line((xa, 110), (xb, 110), INK, 1)
        f.line((xa, 100), (xb, 100), INK, 1)
        c = mp([(46, 105)])[0]
        if side == "L":
            f.text("SEALED", OW / 2 - 3, 105, 7, (255, 240, 220), anchor="midright")
        else:
            f.circle((OW / 2 + 9, 105), 3.2, (60, 10, 10))
            f.circle((OW / 2 + 9, 105), 2.2, RED)

    # interlocking centre seam: stepped profile
    seam = [(OW / 2, 0), (OW / 2, 20), (OW / 2 - 3, 24), (OW / 2 - 3, 52), (OW / 2, 56),
            (OW / 2, 112), (OW / 2 - 2, 116), (OW / 2 - 2, H)]
    if side == "L":
        # keep only left of seam: paint right side transparent
        cut = seam + [(OW / 2 + 4, H), (OW / 2 + 4, 0)]
        pygame.draw.polygon(f.s, (0, 0, 0, 0), [f.P(x, z) for x, z in cut])
        for p, q in zip(seam, seam[1:]):
            f.line(p, q, SEAM, 1.2)
    else:
        cut = seam + [(OW / 2 - 6, H), (OW / 2 - 6, 0)]
        pygame.draw.polygon(f.s, (0, 0, 0, 0), [f.P(x, z) for x, z in cut])
        for p, q in zip(seam, seam[1:]):
            f.line((p[0] + 0.6, p[1]), (q[0] + 0.6, q[1]), STEEL_HI, 0.8)
    return f


def _frame(locked, front, mirror_text=False):
    """Fixed bevelled bulkhead frame: jambs with hazard stripes, header, sill."""
    OW = TILE_W
    x0 = -JAMB - MARGIN
    x1 = OW + JAMB + MARGIN
    f = Flat(x0, x1, mirror_text)
    glow = RED if locked else CYAN
    # outer bevelled surround
    f.rect(-JAMB - 4, BOTZ, OW + JAMB + 4, TOPZ, FRAME_DK)
    f.rect(-JAMB - 2.5, BOTZ + 1.5, OW + JAMB + 2.5, TOPZ - 1.5, FRAME)
    f.line((-JAMB - 2.5, TOPZ - 2), (OW + JAMB + 2.5, TOPZ - 2), FRAME_LT, 1.2)
    # jambs
    for jx0, jx1 in ((-JAMB, 0), (OW, OW + JAMB)):
        f.rect(jx0, 0, jx1, DOOR_H + 2, FRAME)
        f.rect(jx0, 0, jx1, DOOR_H + 2, FRAME_DK, 1)
        # diagonal white / grey hazard stripes on the jamb
        _hazard(f, jx0 + 3, jx1 - 3, 6, DOOR_H - 4, period=6.0, a=(226, 232, 238), b=(112, 124, 138), slope=0.8)
        f.rect(jx0 + 3, 6, jx1 - 3, DOOR_H - 4, FRAME_DK, 1)
        # amber trim strip on the inner jamb edge
        if jx0 < 0:
            f.rect(-2.6, 0, -0.6, DOOR_H, AMBER)
        else:
            f.rect(OW + 0.6, 0, OW + 2.6, DOOR_H, AMBER)
    # side control panel on the right jamb (reference)
    px0, px1 = OW + 4.5, OW + JAMB - 4.5
    f.rect(px0, 62, px1, 92, (40, 46, 56))
    f.rect(px0 + 1, 63, px1 - 1, 91, (58, 66, 78))
    f.rect(px0 + 2, 80, px1 - 2, 88, AMBER if not locked else RED)
    f.rect(px0 + 2, 70, px1 - 2, 77, (20, 24, 30))
    f.circle(((px0 + px1) / 2, 66.5), 1.4, glow)
    # small panel on left jamb
    lx0, lx1 = -JAMB + 4.5, -4.5
    f.rect(lx0, 66, lx1, 90, (44, 52, 62))
    f.rect(lx0 + 1.5, 70, lx1 - 1.5, 86, (24, 30, 38))
    f.line((lx0 + 2.5, 78), (lx1 - 2.5, 78), glow, 1.2)
    # header
    hz0, hz1 = DOOR_H + 2, DOOR_H + HEAD
    f.rect(-JAMB, hz0, OW + JAMB, hz1, FRAME)
    f.rect(-JAMB, hz0, OW + JAMB, hz1, FRAME_DK, 1)
    f.line((-JAMB, hz1 - 1.5), (OW + JAMB, hz1 - 1.5), FRAME_LT, 1.2)
    # header vents
    for vx in (-JAMB + 4, OW + JAMB - 14):
        for i in range(3):
            f.line((vx, hz0 + 6 + i * 4), (vx + 10, hz0 + 6 + i * 4), FRAME_DK, 1.4)
    # header hazard chevrons in the middle
    _hazard(f, OW / 2 - 26, OW / 2 + 26, hz0 + 4, hz0 + 10, period=7.0)
    # status lamps on the header
    for lx in (OW / 2 - 34, OW / 2 + 34):
        f.circle((lx, (hz0 + hz1) / 2 + 1), 3.4, FRAME_DK)
        f.circle((lx, (hz0 + hz1) / 2 + 1), 2.3, glow)
    if locked:
        f.text("LOCKED", OW / 2, (hz0 + hz1) / 2 + 7, 6, (255, 120, 100))
    # sill / threshold
    f.rect(-JAMB, BOTZ, OW + JAMB, 0, FRAME_DK)
    f.line((-JAMB, 0), (OW + JAMB, 0), AMBER_DK, 1.2)
    # punch the opening out of the frame so leaves / recess show through
    pygame.draw.polygon(f.s, (0, 0, 0, 0), [f.P(0, 0), f.P(OW, 0), f.P(OW, DOOR_H), f.P(0, DOOR_H)])
    # inner shadow lip around the opening
    f.line((0, DOOR_H), (OW, DOOR_H), (30, 36, 46), 1.2)
    return f, x0


def _recess():
    """Dark passage behind the leaves, with a lit threshold strip."""
    OW = TILE_W
    f = Flat(-1, OW + 1)
    f.rect(0, 0, OW, DOOR_H, (6, 8, 16))
    f.rect(3, 0, OW - 3, DOOR_H - 5, (12, 18, 32))
    f.line((4, 2), (OW - 4, 2), (70, 150, 190), 1.5)
    return f


# ----------------------------------------------------------------------------------------------
_cache = {}


def _warp(flat_surf, x0, orient, shade_k=1.0):
    """Warp a front-on texture into isometric. orient +1: wall runs down-right (N/S sides),
    -1: wall runs down-left (W/E sides). Returns (surface, offset of texture origin (x=x0, z=TOPZ)).

    Pure numpy + pygame: inverse-mapped bilinear sampling (premultiplied alpha), no Pillow."""
    rgb = pygame.surfarray.array3d(flat_surf).astype(np.float32)        # (tw, th, 3)
    alp = pygame.surfarray.array_alpha(flat_surf).astype(np.float32)    # (tw, th)
    if shade_k != 1.0:
        rgb *= shade_k
    tw, th = alp.shape
    # premultiplied RGBA, padded with transparent pixels so edge samples fade out cleanly
    src = np.zeros((tw + 2, th + 2, 4), np.float32)
    src[1:-1, 1:-1, :3] = rgb * (alp[..., None] / 255.0)
    src[1:-1, 1:-1, 3] = alp
    # screen offset of texture pixel (tx, ty):
    #   x = x0 + tx / SS ;  z = TOPZ - ty / SS
    #   dx = orient * x ;  dy = x * 0.5 - z
    xs = [x0, x0 + tw / SS]
    zs = [TOPZ, TOPZ - th / SS]
    corners = [(orient * x, 0.5 * x - z) for x in xs for z in zs]
    minx = math.floor(min(c[0] for c in corners)) - 2
    maxx = math.ceil(max(c[0] for c in corners)) + 2
    miny = math.floor(min(c[1] for c in corners)) - 2
    maxy = math.ceil(max(c[1] for c in corners)) + 2
    ow, oh = maxx - minx, maxy - miny
    # output pixel (ox, oy) -> screen offset (minx + ox + .5, miny + oy + .5)
    # tx = SS * orient * dx - SS * x0
    # ty = -0.5 * SS * orient * dx + SS * dy + SS * TOPZ
    ox = np.arange(ow, dtype=np.float32)[:, None]
    oy = np.arange(oh, dtype=np.float32)[None, :]
    dx = minx + ox + 0.5
    dy = miny + oy + 0.5
    tx = SS * orient * dx - SS * x0
    ty = -0.5 * SS * orient * dx + SS * dy + SS * TOPZ
    # sample at pixel centres; +1 for the padding
    sx = tx - 0.5 + 1.0
    sy = ty - 0.5 + 1.0
    ix = np.floor(sx).astype(np.int32)
    iy = np.floor(sy).astype(np.int32)
    fx = (sx - ix)[..., None]
    fy = (sy - iy)[..., None]
    ix0 = np.clip(ix, 0, tw + 1)
    ix1 = np.clip(ix + 1, 0, tw + 1)
    iy0 = np.clip(iy, 0, th + 1)
    iy1 = np.clip(iy + 1, 0, th + 1)
    top = src[ix0, iy0] * (1 - fx) + src[ix1, iy0] * fx
    bot = src[ix0, iy1] * (1 - fx) + src[ix1, iy1] * fx
    out = top * (1 - fy) + bot * fy
    a = out[..., 3]
    col = np.where(a[..., None] > 0.5, out[..., :3] * 255.0 / np.maximum(a[..., None], 1e-3), 0.0)
    surf = pygame.Surface((ow, oh), pygame.SRCALPHA, 32)
    pygame.surfarray.blit_array(surf, np.clip(col, 0, 255).astype(np.uint8))
    pygame.surfarray.pixels_alpha(surf)[:] = np.clip(a, 0, 255).astype(np.uint8)
    return surf, (minx, miny)


def pieces(orient, locked, label, shade_k=1.0):
    key = (orient, locked, label, shade_k)
    if key in _cache:
        return _cache[key]
    mt = orient < 0
    left = _leaf("L", locked, label, mt)
    right = _leaf("R", locked, label, mt)
    frame, fx0 = _frame(locked, False, mt)
    rec = _recess()
    closed = pygame.Surface(frame.s.get_size(), pygame.SRCALPHA)
    for lf in (left, right):
        closed.blit(lf.s, (round((lf.x0 - fx0) * SS), 0))
    closed.blit(frame.s, (0, 0))
    res = {
        "C": _warp(closed, fx0, orient, shade_k),
        "L": _warp(left.s, left.x0, orient, shade_k),
        "R": _warp(right.s, right.x0, orient, shade_k),
        "F": _warp(frame.s, fx0, orient, shade_k),
        "D": _warp(rec.s, rec.x0, orient, 1.0),
    }
    _cache[key] = res
    return res


def anchor(v, room, side):
    """Screen position of the left edge (u = 0) of the doorway opening, on the floor."""
    a, b = room.door_span(side)
    if side == "N":
        return v.p(a, 0)
    if side == "S":
        return v.p(a, room.h)
    if side == "W":
        return v.p(0, a)
    return v.p(room.w, a)


def orient_of(side):
    return 1 if side in ("N", "S") else -1


def _blit(dst, s, pos, alpha):
    if alpha >= 255:
        dst.blit(s, pos)
        return
    s.set_alpha(alpha)
    dst.blit(s, pos)
    s.set_alpha(255)


def draw_door(dst, v, room, side, amount, locked, label="6C", shade_k=1.0, recess=False, clip=None):
    """Draw one door. amount 0 = closed, 1 = fully slid open.
    clip: optional (rect, mask) limiting the leaves to the doorway opening, so they
    disappear into the jambs as they slide apart.
    Front-edge doors (S / E, the near side) are drawn quite transparent."""
    orient = orient_of(side)
    pc = pieces(orient, locked, label, shade_k)
    ax, ay = anchor(v, room, side)
    near = side in ("S", "E")
    leaf_a = NEAR_ALPHA if near else 255
    frame_a = NEAR_FRAME_ALPHA if near else 255
    if recess:
        s, (ox, oy) = pc["D"]
        _blit(dst, s, (ax + ox, ay + oy), leaf_a)
    if amount > 0.0 and not locked and not near:
        # ribbed white docking tunnel behind the back-wall doors (N / W), only in the gap
        # between the leaves; the near-side front doors (S / E) never show tubing
        draw_tube(dst, v, room, side, amount, 1.0, clip)
    slide = amount * (TILE_W / 2 + 6)      # each leaf slides outward into its jamb
    if amount <= 0.0:
        if near:
            # leaves and frame separately so the frame can be a touch clearer
            for leaf in ("L", "R"):
                s, (ox, oy) = pc[leaf]
                _blit(dst, s, (ax + ox, ay + oy), leaf_a)
        else:
            s, (ox, oy) = pc["C"]
            dst.blit(s, (ax + ox, ay + oy))
            return
    elif clip is not None:
        rect, mask = clip
        layer = pygame.Surface(rect.size, pygame.SRCALPHA)
        for leaf, sgn in (("L", -1), ("R", 1)):
            s, (ox, oy) = pc[leaf]
            dx = orient * sgn * slide
            dy = 0.5 * sgn * slide
            layer.blit(s, (ax + ox + dx - rect.x, ay + oy + dy - rect.y))
        layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        if near:
            layer.set_alpha(leaf_a)
        dst.blit(layer, rect.topleft)
    else:
        for leaf, sgn in (("L", -1), ("R", 1)):
            s, (ox, oy) = pc[leaf]
            dx = orient * sgn * slide
            dy = 0.5 * sgn * slide
            _blit(dst, s, (ax + ox + dx, ay + oy + dy), leaf_a)
    s, (ox, oy) = pc["F"]
    _blit(dst, s, (ax + ox, ay + oy), frame_a)


# ----------------------------------------------------------------------------------------------
# Ribbed white docking-tunnel bellows, seen through a doorway only while its blast doors are open.
#
# The tunnel is a short octagonal concertina tube running straight out through the doorway, away
# from the camera. Each screen pixel of the doorway is traced along the isometric view ray
# (which drops one tile across and one tile back, and 56 px down, per tile of depth) until it
# meets the tube's floor, its camera-facing side wall, the chamfered lower corners, or the dark
# far end. The bellows are corrugated along their length, so the ribs read as padded rings with
# shadowed grooves between them, fading into shadow with depth. Built once per wall orientation
# and cached; drawing it is one blit (plus a gap mask while the leaves are still parting).

TUBE_LEN = 1.7            # tunnel length in tiles
TUBE_RIBS = 5.0           # rib rings along the tunnel
TUBE_AMP = 0.07           # corrugation depth, tiles
TUBE_CUT = 0.30           # octagonal corner chamfer, tiles
TUBE_SS = 3               # supersampling
TUBE_STEPS = 220
NEAR_TUBE_ALPHA = 225     # front-edge tunnels stay slightly see-through, like their doors

_tube_cache = {}


def tube(orient, shade_k=1.0):
    """Cached ribbed tunnel interior for a doorway, as (surface, offset from the anchor)."""
    key = (orient, round(shade_k, 3))
    if key in _tube_cache:
        return _tube_cache[key]
    OW_T = TILE_W / 56.0
    HT = DOOR_H / 56.0
    ss = TUBE_SS
    corners = [(orient * u, 0.5 * u - z) for u in (0, TILE_W) for z in (0, DOOR_H)]
    minx = math.floor(min(c[0] for c in corners)) - 1
    maxx = math.ceil(max(c[0] for c in corners)) + 1
    miny = math.floor(min(c[1] for c in corners)) - 1
    maxy = math.ceil(max(c[1] for c in corners)) + 1
    w, h = (maxx - minx) * ss, (maxy - miny) * ss
    ox = np.arange(w, dtype=np.float32)[:, None] / ss + minx + 0.5 / ss
    oy = np.arange(h, dtype=np.float32)[None, :] / ss + miny + 0.5 / ss
    upx = orient * ox
    zpx = 0.5 * orient * ox - oy
    inside = (upx >= 0) & (upx <= TILE_W) & (zpx >= 0) & (zpx <= DOOR_H)
    shape = np.broadcast(ox, oy).shape
    # Raymarch only the doorway interior pixels, dropping each pixel as soon as it hits a wall.
    U_in = np.broadcast_to(upx / 56.0, shape)[inside].astype(np.float32)
    Z_in = np.broadcast_to(zpx / 56.0, shape)[inside].astype(np.float32)
    n_in = U_in.shape[0]

    L = TUBE_LEN
    amp = TUBE_AMP
    cut_base = TUBE_CUT
    inv_sqrt2 = np.float32(0.7071)
    two_pi_ribs_over_L = np.float32(2.0 * math.pi * TUBE_RIBS / L)

    hit_s_in = np.full(n_in, L, np.float32)
    found_in = np.zeros(n_in, bool)
    active = np.arange(n_in, dtype=np.int32)
    prev_m = None
    prev_s = np.float32(0.0)

    for i, s_val in enumerate(np.linspace(0.0, L, TUBE_STEPS)):
        if active.size == 0:
            break
        s = np.float32(s_val)
        bump = np.float32(amp * (0.5 - 0.5 * math.cos(two_pi_ribs_over_L * s_val)))
        c = np.float32(cut_base + bump * 0.5)
        uu = U_in[active] - s
        zz = Z_in[active] - s
        m = uu - bump
        np.minimum(m, (OW_T - bump) - uu, out=m)
        np.minimum(m, zz - bump, out=m)
        np.minimum(m, (HT - bump) - zz, out=m)
        np.minimum(m, (uu + zz - c) * inv_sqrt2, out=m)
        np.minimum(m, ((OW_T - uu) + zz - c) * inv_sqrt2, out=m)
        cur_in = m >= 0
        if i == 0:
            active = active[cur_in]
            prev_m = m[cur_in]
        else:
            exited = ~cur_in
            if exited.any():
                pm = prev_m[exited]
                mm = m[exited]
                denom = pm - mm
                denom = np.where(np.abs(denom) < 1e-6, 1e-6, denom)
                frac = np.clip(pm / denom, 0.0, 1.0)
                idx = active[exited]
                hit_s_in[idx] = prev_s + (s - prev_s) * frac
                found_in[idx] = True
                active = active[cur_in]
                prev_m = m[cur_in]
            else:
                prev_m = m
        prev_s = s

    s = hit_s_in
    bump = amp * (0.5 - 0.5 * np.cos(two_pi_ribs_over_L * s))
    c = cut_base + bump * 0.5
    uu = U_in - s
    zz = Z_in - s
    md = np.stack([
        uu - bump,
        (OW_T - bump) - uu,
        zz - bump,
        (HT - bump) - zz,
        (uu + zz - c) * 0.7071,
        ((OW_T - uu) + zz - c) * 0.7071,
    ])
    kind = np.argmin(md, axis=0)
    phase = 2 * np.pi * TUBE_RIBS * s / L
    crest = 0.5 - 0.5 * np.cos(phase)            # 1 on the crown of a rib, 0 in the groove
    slope = np.sin(phase)                        # rising toward the next crown
    fade = 1.0 - 0.52 * (s / L) ** 1.15
    lum = (150 + 105 * crest ** 0.8) * fade
    # padded roundness: grooves sink into shadow, crowns catch the light
    lum = lum * (0.94 + 0.07 * slope)
    side_k = 0.90 + 0.12 * np.clip(zz / HT, 0, 1)          # side wall brighter toward its top
    far_k = 0.80
    floor_k = 0.86 + 0.10 * np.clip(uu / OW_T, 0, 1)       # floor a touch darker, lit toward the far side
    ceil_k = 1.04
    cham_k = 0.86
    k = np.select([kind == 0, kind == 1, kind == 2, kind == 3, kind == 4, kind == 5],
                  [side_k, far_k, floor_k, ceil_k, cham_k, cham_k * 0.92])
    lum = lum * k
    ivory = np.array([1.0, 0.982, 0.945], np.float32)
    col_in = lum[..., None] * ivory
    far = ~found_in
    far_col = np.array([11, 14, 25], np.float32)
    col_in = np.where(far[..., None], far_col, col_in)
    edge = np.clip((s / L - 0.86) / 0.14, 0, 1) * (~far)
    col_in *= (1 - 0.30 * edge)[..., None]
    rim = np.clip(1.0 - s / 0.06, 0, 1) * (~far)
    col_in *= (1 - 0.35 * rim)[..., None]
    col_in *= shade_k
    col_in = np.clip(col_in, 0, 255).astype(np.uint8)

    col = np.full((w, h, 3), (11, 14, 25), dtype=np.uint8)
    col[inside] = col_in
    surf = pygame.Surface((w, h), pygame.SRCALPHA, 32)
    pygame.surfarray.blit_array(surf, col)
    pygame.surfarray.pixels_alpha(surf)[:] = np.where(inside, 255, 0).astype(np.uint8)
    surf = pygame.transform.smoothscale(surf, (maxx - minx, maxy - miny))
    _tube_cache[key] = (surf, (minx, miny))
    return _tube_cache[key]


def gap_span(amount):
    """Along-wall extent (screen px from the left edge of the opening) of the gap between
    the parting leaves. None when the door is shut."""
    if amount <= 0.0:
        return None
    slide = amount * (TILE_W / 2 + 6)
    g0 = max(0.0, TILE_W / 2 - slide + 1.0)
    g1 = min(float(TILE_W), TILE_W / 2 + slide - 1.0)
    if g1 - g0 < 0.75:
        return None
    return g0, g1


def draw_tube(dst, v, room, side, amount, shade_k=1.0, clip=None):
    """Draw the ribbed tunnel inside the doorway, only in the gap between the parted leaves.
    Nothing is drawn while the door is closed."""
    gap = gap_span(amount)
    if gap is None:
        return False
    orient = orient_of(side)
    s, (ox, oy) = tube(orient, shade_k)
    ax, ay = anchor(v, room, side)
    near = side in ("S", "E")
    g0, g1 = gap
    full = g0 <= 0.0 and g1 >= TILE_W
    if full and clip is not None and not near:
        dst.blit(s, (ax + ox, ay + oy))
        return True
    # limit to the gap between the leaves (and the doorway opening)
    if clip is not None:
        rect, mask = clip
    else:
        rect = pygame.Rect(ax + ox, ay + oy, s.get_width(), s.get_height())
        mask = None
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    layer.blit(s, (ax + ox - rect.x, ay + oy - rect.y))
    if not full:
        gm = pygame.Surface(rect.size, pygame.SRCALPHA)
        pts = []
        for u, z in ((g0, DOOR_H + 1), (g1, DOOR_H + 1), (g1, -3), (g0, -3)):
            pts.append((ax + orient * u - rect.x, ay + 0.5 * u - z - rect.y))
        pygame.draw.polygon(gm, (255, 255, 255, 255), pts)
        layer.blit(gm, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    if mask is not None:
        layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    if near:
        layer.set_alpha(NEAR_TUBE_ALPHA)
    dst.blit(layer, rect.topleft)
    return True
