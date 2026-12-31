"""Royal touches for HMS St Herbert, a ship built under royal warrant.

A pair of wall-mounted Union Jacks, a gilt-framed portrait of
HM King George VII in the Captain's Ready Room and the Royal Space Force crest
(Captain's Ready Room and the Bridge). Everything is painted once into a
flat, front-on wall texture, cached, and projected onto the isometric back walls
(the north-east wall, side "N", and the north-west wall, side "W") with pygame and
numpy, the same way as the Pod Bay wall art. Nothing here is solid: the decorations
are flat on the bulkheads, so doorways, props and interactions are untouched.
"""
from __future__ import annotations

import math
import os

import numpy as np
import pygame

HERE = os.path.dirname(os.path.abspath(__file__))
PORTRAIT_PATH = os.path.join(HERE, "assets", "art", "king_george_vii.png")
PLAQUE_TEXT = "HM King George VII"
CREST_PATH = os.path.join(HERE, "assets", "art", "rsf_crest.png")

PX_PER_TILE = 56          # horizontal screen pixels per tile along a back wall
SS = 3                    # supersampling of the flat wall textures

# Union Jack colours (the College of Arms approved shades).
UJ_BLUE = (1, 33, 105)
UJ_RED = (200, 16, 46)
UJ_WHITE = (255, 255, 255)

# Wall-mounted Union Jacks: (room, side, centre along the wall in tiles, flag width in tiles,
# z of the top of the brass rail).
# Each sits on a clear stretch of back wall between the conduit pipes and the mid rail,
# clear of doorways and their frames.
FLAG_TOP = 118            # z of the top of the brass rail
FLAGS = [
    ("captains", "W", 5.65, 2.1, FLAG_TOP),        # aft of the doorway to Astrogation
    ("galley", "N", 1.35, 2.0, FLAG_TOP),          # port of the north doorway
]

# The royal portrait: Captain's Ready Room, centred on the clear north-east wall.
PORTRAIT = ("captains", "N", 3.3)
PORTRAIT_TOP = 168

# The Royal Space Force crest: Captain's Ready Room, north-east wall, between the corner
# and the portrait of HM King George VII. (room, side, centre along the wall in tiles)
CREST = ("captains", "N", 1.22)
CREST_TOP = 181
CREST_H = 170.0           # screen pixels, crown to scroll

# A second RSF crest on the Bridge, on the straight port bulkhead where a Union Jack used to hang,
# forward of the near-side door so the translucent door never covers it.
BRIDGE_CREST = ("bridge", "W", 3.78)
BRIDGE_CREST_TOP = 164
BRIDGE_CREST_H = 134.0

_cache = {}
_fonts = {}


def font(px):
    px = int(px)
    if not pygame.font.get_init():
        pygame.font.init()
    if px not in _fonts:
        for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
            if os.path.exists(p):
                _fonts[px] = pygame.font.Font(p, px)
                break
        else:
            _fonts[px] = pygame.font.SysFont(None, px, bold=True)
    return _fonts[px]


# ----------------------------------------------------------------------------------------------
# Union Jack, drawn to the official construction (1:2, the naval proportion)
def union_jack_array(w, h):
    """RGB array (w, h, 3) of a correct Union Jack, w = 2h.

    Construction (thicknesses relative to the flag height): white saltire 6/30,
    red St Patrick saltire 4/30 counterchanged by the pinwheel clip (so the red is
    offset and the white shows 3/30 on one side and 1/30 on the other), red St
    George's cross 8/30 with a white fimbriation of 2/30.
    """
    u = h / 30.0
    xs = (np.arange(w, dtype=np.float64) + 0.5) * (60.0 / w)
    ys = (np.arange(h, dtype=np.float64) + 0.5) * (30.0 / h)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    img = np.zeros((w, h, 3), np.float64)
    img[:] = UJ_BLUE
    L = math.hypot(60.0, 30.0)
    # perpendicular distances (in flag units) to the two corner-to-corner diagonals
    d1 = np.abs(30.0 * X - 60.0 * Y) / L            # top-left to bottom-right
    d2 = np.abs(30.0 * X + 60.0 * Y - 1800.0) / L   # bottom-left to top-right
    img[np.minimum(d1, d2) <= 3.0] = UJ_WHITE
    # pinwheel clip: the red saltire only shows in alternating halves of each arm
    def cross2(ax, ay, bx, by):
        return ax * by - ay * bx

    def tri(p, q, r):
        s1 = cross2(q[0] - p[0], q[1] - p[1], X - p[0], Y - p[1])
        s2 = cross2(r[0] - q[0], r[1] - q[1], X - q[0], Y - q[1])
        s3 = cross2(p[0] - r[0], p[1] - r[1], X - r[0], Y - r[1])
        return ((s1 >= 0) & (s2 >= 0) & (s3 >= 0)) | ((s1 <= 0) & (s2 <= 0) & (s3 <= 0))

    C = (30.0, 15.0)
    pin = (tri(C, (60.0, 15.0), (60.0, 30.0)) | tri(C, (30.0, 30.0), (0.0, 30.0))
           | tri(C, (0.0, 15.0), (0.0, 0.0)) | tri(C, (30.0, 0.0), (60.0, 0.0)))
    d = np.minimum(d1, d2)
    img[(d <= 2.0) & pin] = UJ_RED
    # St George's cross with its white fimbriation
    img[(np.abs(X - 30.0) <= 6.0) | (np.abs(Y - 15.0) <= 6.0)] = UJ_WHITE
    img[(np.abs(X - 30.0) <= 4.0) | (np.abs(Y - 15.0) <= 4.0)] = UJ_RED
    return img


def union_jack_surface(w, h):
    key = ("uj", w, h)
    if key not in _cache:
        arr = union_jack_array(w, h)
        s = pygame.Surface((w, h))
        pygame.surfarray.blit_array(s, arr.astype(np.uint8))
        _cache[key] = s
    return _cache[key]


def _fabric(flag, side):
    """Give the flat flag a little cloth shading and shade it for the wall it hangs on."""
    w, h = flag.get_size()
    arr = pygame.surfarray.array3d(flag).astype(np.float64)
    x = np.linspace(0, 1, w)[:, None]
    fold = 1.0 + 0.07 * np.sin(x * math.tau * 2.0) - 0.04 * np.linspace(0, 1, h)[None, :]
    k = 1.0 if side == "N" else 0.84
    arr *= fold[..., None] * k
    out = flag.copy()
    pygame.surfarray.blit_array(out, np.clip(arr, 0, 255).astype(np.uint8))
    return out


def flag_texture(width_tiles, side):
    """A Union Jack hung from a brass rail with ball finials. Returns (surface, tiles, height)."""
    key = ("flag", width_tiles, side)
    if key in _cache:
        return _cache[key]
    fw = width_tiles * PX_PER_TILE
    fh = fw / 2.0
    pad_x, rail_h, pad_b = 7.0, 9.0, 5.0
    tw, th = fw + 2 * pad_x, rail_h + fh + pad_b
    s = pygame.Surface((int(math.ceil(tw * SS)), int(math.ceil(th * SS))), pygame.SRCALPHA)
    S = lambda v: int(round(v * SS))

    def shade(c, k):
        return tuple(max(0, min(255, int(v * k))) for v in c)

    lit = 1.0 if side == "N" else 0.84
    brass = shade((206, 164, 72), lit)
    # shadow cast on the bulkhead
    sh = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    pygame.draw.rect(sh, (0, 0, 0, 70), (S(pad_x + 2), S(rail_h + 3), S(fw), S(fh)), border_radius=S(1))
    s.blit(sh, (0, 0))
    # the flag itself
    flag = union_jack_surface(S(fw), S(fh))
    flag = _fabric(flag, side)
    s.blit(flag, (S(pad_x), S(rail_h)))
    pygame.draw.rect(s, shade((20, 20, 30), lit), (S(pad_x), S(rail_h), S(fw), S(fh)), max(1, S(0.6)))
    # hanging loops over the rail
    for i in range(5):
        lx = pad_x + fw * (i + 0.5) / 5
        pygame.draw.rect(s, shade((225, 225, 215), lit), (S(lx - 1.2), S(rail_h - 4.5), S(2.4), S(6)),
                         border_radius=S(1))
    # brass rail and finials
    pygame.draw.line(s, shade((90, 64, 20), lit), (S(3), S(4.2)), (S(tw - 3), S(4.2)), max(1, S(3.2)))
    pygame.draw.line(s, brass, (S(3), S(3.4)), (S(tw - 3), S(3.4)), max(1, S(2.4)))
    pygame.draw.line(s, shade((250, 226, 150), lit), (S(3), S(2.7)), (S(tw - 3), S(2.7)), max(1, S(0.7)))
    for fx in (3.0, tw - 3.0):
        pygame.draw.circle(s, shade((90, 64, 20), lit), (S(fx), S(3.6)), S(3.0))
        pygame.draw.circle(s, brass, (S(fx), S(3.4)), S(2.5))
        pygame.draw.circle(s, shade((255, 236, 170), lit), (S(fx - 0.7), S(2.6)), S(0.9))
    _cache[key] = (s, tw / PX_PER_TILE, th, pad_x)
    return _cache[key]


# ----------------------------------------------------------------------------------------------
# royal portrait
def portrait_texture():
    """Gilt-framed portrait with a plaque beneath. Returns (surface, tiles, height)."""
    key = "portrait"
    if key in _cache:
        return _cache[key]
    pic_w = 76.0
    pic_h = pic_w * 4.0 / 3.0
    frame = 6.0
    plaque_h = 13.0
    gap = 4.0
    pad = 4.0
    fw, fh = pic_w + 2 * frame, pic_h + 2 * frame
    tw = fw + 2 * pad
    th = pad + fh + gap + plaque_h + pad
    s = pygame.Surface((S_(tw), S_(th)), pygame.SRCALPHA)

    def R(x, y, w, h):
        return pygame.Rect(S_(x), S_(y), S_(w), S_(h))

    # shadow
    pygame.draw.rect(s, (0, 0, 0, 80), R(pad + 3, pad + 3, fw, fh))
    # gilt frame: dark outer edge, gold body, bevel highlights, dark inner lip
    x0, y0 = pad, pad
    pygame.draw.rect(s, (70, 48, 12), R(x0, y0, fw, fh))
    pygame.draw.rect(s, (176, 132, 44), R(x0 + 1, y0 + 1, fw - 2, fh - 2))
    pygame.draw.rect(s, (226, 186, 84), R(x0 + 2, y0 + 2, fw - 4, fh - 4))
    pygame.draw.rect(s, (150, 108, 32), R(x0 + 3.5, y0 + 3.5, fw - 7, fh - 7))
    pygame.draw.rect(s, (240, 208, 120), R(x0 + 4.3, y0 + 4.3, fw - 8.6, fh - 8.6), max(1, S_(0.6)))
    pygame.draw.rect(s, (60, 40, 10), R(x0 + frame - 1, y0 + frame - 1, pic_w + 2, pic_h + 2))
    # corner ornaments
    for cx, cy in ((x0 + 3, y0 + 3), (x0 + fw - 3, y0 + 3), (x0 + 3, y0 + fh - 3), (x0 + fw - 3, y0 + fh - 3)):
        pygame.draw.circle(s, (120, 84, 22), (S_(cx), S_(cy)), S_(2.2))
        pygame.draw.circle(s, (246, 214, 126), (S_(cx), S_(cy)), S_(1.5))
    # painting
    pic = pygame.image.load(PORTRAIT_PATH).convert()
    pic = pygame.transform.smoothscale(pic, (S_(pic_w), S_(pic_h)))
    s.blit(pic, (S_(x0 + frame), S_(y0 + frame)))
    # subtle glass highlight
    gl = pygame.Surface((S_(pic_w), S_(pic_h)), pygame.SRCALPHA)
    pygame.draw.polygon(gl, (255, 255, 255, 22), [(0, 0), (S_(pic_w * 0.45), 0), (0, S_(pic_h * 0.55))])
    s.blit(gl, (S_(x0 + frame), S_(y0 + frame)))
    # plaque
    pw = fw * 0.86
    px0 = (tw - pw) / 2
    py0 = y0 + fh + gap
    pygame.draw.rect(s, (0, 0, 0, 70), R(px0 + 1.5, py0 + 1.5, pw, plaque_h))
    pygame.draw.rect(s, (80, 56, 14), R(px0, py0, pw, plaque_h), border_radius=S_(1.5))
    pygame.draw.rect(s, (214, 174, 76), R(px0 + 0.8, py0 + 0.8, pw - 1.6, plaque_h - 1.6), border_radius=S_(1.2))
    pygame.draw.rect(s, (120, 86, 24), R(px0 + 2.0, py0 + 2.0, pw - 4.0, plaque_h - 4.0), max(1, S_(0.5)))
    px = 6.4 * SS
    txt = font(px).render(PLAQUE_TEXT, True, (52, 34, 8))
    while txt.get_width() > S_(pw - 7) and px > 6:
        px -= 1
        txt = font(px).render(PLAQUE_TEXT, True, (52, 34, 8))
    s.blit(txt, txt.get_rect(center=(S_(tw / 2), S_(py0 + plaque_h / 2))))
    _cache[key] = (s, tw / PX_PER_TILE, th)
    return _cache[key]


def crest_texture(height=None):
    """Royal Space Force crest (King's Crown, gold ring, space eagle). Returns (surface, tiles, height)."""
    th = CREST_H if height is None else float(height)
    key = ("crest", th)
    if key in _cache:
        return _cache[key]
    pic = pygame.image.load(CREST_PATH).convert_alpha()
    tw = th * pic.get_width() / pic.get_height()
    s = pygame.transform.smoothscale(pic, (S_(tw), S_(th)))
    _cache[key] = (s, tw / PX_PER_TILE, th)
    return _cache[key]


def crests(rid):
    """RSF crests mounted by this module in a room: (side, centre, top, height)."""
    return [(c[1], c[2], top, h) for c, top, h in ((CREST, CREST_TOP, CREST_H),
                                                    (BRIDGE_CREST, BRIDGE_CREST_TOP, BRIDGE_CREST_H))
            if c[0] == rid]
def S_(v):
    return int(round(v * SS))


# ----------------------------------------------------------------------------------------------
# projection onto the isometric back walls
def blit_wall(dst, v, side, left, top, tex):
    """Project a flat texture onto a back wall.

    left is the wall coordinate at the texture's screen-left edge; top is the z of its top.
    The texture is supersampled SS times.
    """
    w = tex.get_width() / SS
    h = tex.get_height() / SS
    slope = 0.5 if side == "N" else -0.5
    ox, oy = v.p(left, 0, top) if side == "N" else v.p(0, left, top)
    corners = [(0, 0), (w, slope * w), (0, h), (w, slope * w + h)]
    miny = math.floor(min(c[1] for c in corners)) - 1
    maxy = math.ceil(max(c[1] for c in corners)) + 2
    ix0, iy0 = math.floor(ox), math.floor(oy) + miny
    ow, oh = int(math.ceil(w)) + 2, maxy - miny + 1

    rgb = pygame.surfarray.array3d(tex).astype(np.float32)
    alpha = pygame.surfarray.array_alpha(tex).astype(np.float32) / 255.0
    src = np.zeros((tex.get_width() + 2, tex.get_height() + 2, 4), np.float32)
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


def screen_left(side, centre, tiles):
    """Wall coordinate of the screen-left edge of a decoration centred at `centre`."""
    return centre - tiles / 2 if side == "N" else centre + tiles / 2


def decorations(rid):
    """Decorations in a room as dicts: kind, side, span (wall coords), z range."""
    out = []
    for room, side, centre, width, top in FLAGS:
        if room != rid:
            continue
        _, tiles, th, pad_x = flag_texture(width, side)
        a = centre - width / 2
        out.append(dict(kind="union_jack", room=room, side=side, centre=centre, width=width,
                        span=(a, a + width), z=(top - 9.0 - width * PX_PER_TILE / 2, top)))
    if PORTRAIT[0] == rid:
        _, tiles, th = portrait_texture()
        c = PORTRAIT[2]
        out.append(dict(kind="portrait", room=rid, side=PORTRAIT[1], centre=c, width=tiles,
                        span=(c - tiles / 2, c + tiles / 2), z=(PORTRAIT_TOP - th, PORTRAIT_TOP)))
    for side, c, top, h in crests(rid):
        _, tiles, th = crest_texture(h)
        out.append(dict(kind="rsf_crest", room=rid, side=side, centre=c, width=tiles,
                        span=(c - tiles / 2, c + tiles / 2), z=(top - th, top)))
    return out


def draw_walls(surf, v, rid):
    for room, side, centre, width, top in FLAGS:
        if room != rid:
            continue
        tex, tiles, th, pad_x = flag_texture(width, side)
        left = screen_left(side, centre, width) - pad_x / PX_PER_TILE * (1 if side == "N" else -1)
        blit_wall(surf, v, side, left, top, tex)
    if PORTRAIT[0] == rid:
        tex, tiles, th = portrait_texture()
        blit_wall(surf, v, PORTRAIT[1], screen_left(PORTRAIT[1], PORTRAIT[2], tiles), PORTRAIT_TOP, tex)
    for side, c, top, h in crests(rid):
        tex, tiles, th = crest_texture(h)
        blit_wall(surf, v, side, screen_left(side, c, tiles), top, tex)
