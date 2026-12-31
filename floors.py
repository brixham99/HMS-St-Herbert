"""Varied spaceship deck floors for HMS St Herbert.

Each room gets one of eight floor styles according to its role. The pattern for a
style is painted procedurally in deck coordinates (tile units, axis-aligned with
the room) with numpy, then projected into strict 2:1 isometric screen space by an
inverse mapping, so every seam, bolt and slot lies flat on the deck and lines up
with the walls, doorways and props. The result is cached per room, so drawing a
frame only blits the cached room background as before.

Only pygame and numpy are used (no Pillow), so the Zen Station Pi 5 needs nothing
extra.
"""
from __future__ import annotations

import math
import zlib

import numpy as np
import pygame

TILE_W, TILE_H = 112, 56
RES = 64          # texture pixels per deck tile
SS = 2            # supersampling of the isometric projection

STYLES = ("command", "grating", "cryo", "medbay", "cargo", "server", "habitation", "catwalk")

STYLE_NAMES = {
    "command": "Command deck panelling",
    "grating": "Industrial walk-grating",
    "cryo": "Frosted cryo deck",
    "medbay": "Clean medbay tiles",
    "cargo": "Cargo treadplate",
    "server": "Raised server deck",
    "habitation": "Crew habitation deck",
    "catwalk": "Maintenance catwalk",
}

# Room -> floor style, by role.
ROOM_FLOORS = {
    # command / bridge deck
    "bridge": "command", "astrogation": "command", "captains": "command", "brig": "command", "sensor_dome": "command",
    # industrial grating
    "engineering": "grating", "reactor": "grating", "hyperspace": "grating", "coolant": "grating",
    "battery": "grating", "port_nacelle": "grating", "sb_nacelle": "grating",
    "port_stabiliser": "grating", "sb_stabiliser": "grating",
    # frosted cryo deck
    "port_cryo": "cryo", "starboard_cryo": "cryo", "port_cryo_annex": "cryo", "sb_cryo_annex": "cryo",
    # clean medbay
    "medbay": "medbay",
    # heavy cargo / airlock treadplate
    "cargo": "cargo", "port_airlock": "cargo", "starboard_airlock": "cargo", "robotics": "cargo",
    "aft_store": "cargo", "pod_bay_doors": "cargo",
    # raised server deck
    "computer_core": "server", "comms": "server",
    # habitation
    "crew_quarters": "habitation", "galley": "habitation",
    # maintenance catwalks and passages
    "port_tube": "catwalk", "starboard_tube": "catwalk", "port_conduit": "catwalk", "sb_conduit": "catwalk",
    "port_plasma": "catwalk", "sb_plasma": "catwalk",
    "port_waist": "catwalk", "waist": "catwalk", "starboard_waist": "catwalk",
    "forward_spine": "catwalk", "aft_spine": "catwalk", "spine_junction": "catwalk",
    "port_wing": "catwalk", "starboard_wing": "catwalk",
}


def style_for(room):
    rid = getattr(room, "id", room)
    return ROOM_FLOORS.get(rid, "command")


# ----------------------------------------------------------------------------------------------
# small numpy helpers
def _c(col):
    return np.array(col, dtype=np.float32)


def _mix(a, b, t):
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)
    t = np.asarray(t, dtype=np.float32)
    if t.ndim == 2:
        t = t[..., None]
    return a * (1 - t) + b * t


def _smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _band(d, half, soft=0.012):
    """1 where |d| < half, with soft edges."""
    return 1.0 - _smooth(half - soft, half + soft, np.abs(d))


def _noise(shape, seed, cells):
    """Smooth value noise in [0, 1] with roughly the given number of features across the texture."""
    rng = np.random.default_rng(seed)
    h, w = shape
    gh = max(2, int(cells * h / max(h, w)) + 2)
    gw = max(2, int(cells * w / max(h, w)) + 2)
    g = rng.random((gh, gw)).astype(np.float32)
    ys = np.linspace(0, gh - 1.001, h)
    xs = np.linspace(0, gw - 1.001, w)
    y0 = ys.astype(int)
    x0 = xs.astype(int)
    fy = (ys - y0)[:, None]
    fx = (xs - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy)
    fx = fx * fx * (3 - 2 * fx)
    a = g[y0][:, x0]
    b = g[y0][:, x0 + 1]
    c = g[y0 + 1][:, x0]
    d = g[y0 + 1][:, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def _grain(shape, seed, amp):
    rng = np.random.default_rng(seed)
    return (rng.random(shape).astype(np.float32) - 0.5) * amp


class Deck:
    """Deck-coordinate canvas: X across (tiles), Y down (tiles)."""

    def __init__(self, w, h, seed):
        self.w, self.h = float(w), float(h)
        self.pw, self.ph = int(round(w * RES)), int(round(h * RES))
        ys, xs = np.mgrid[0:self.ph, 0:self.pw]
        self.X = ((xs + 0.5) / RES).astype(np.float32)
        self.Y = ((ys + 0.5) / RES).astype(np.float32)
        self.seed = seed

    def noise(self, cells, k=0):
        return _noise((self.ph, self.pw), self.seed * 17 + k, cells)

    def edge_dist(self):
        return np.minimum(np.minimum(self.X, self.w - self.X), np.minimum(self.Y, self.h - self.Y))

    def long_axis(self):
        return "y" if self.h >= self.w else "x"


def _dots(X, Y, px, py, ox=0.0, oy=0.0):
    dx = np.mod(X - ox + px / 2, px) - px / 2
    dy = np.mod(Y - oy + py / 2, py) - py / 2
    return np.hypot(dx, dy)


def _bolt(img, d, r):
    """Small bolts: dark rim, lit head."""
    rim = 1.0 - _smooth(r, r + 0.012, d)
    head = 1.0 - _smooth(r * 0.6, r * 0.6 + 0.012, d)
    img *= (1 - rim * 0.45)[..., None]
    img[:] = _mix(img, np.minimum(img * 1.35 + 16, 255), head * 0.8)
    return img


def _hazard(img, X, Y, mask, period=0.36, a=(166, 140, 52), b=(40, 40, 44)):
    stripe = (np.mod(X + Y, period) < period / 2).astype(np.float32)
    col = _mix(_c(b), _c(a), stripe)
    return _mix(img, col, mask * 0.85)


def _panel_bevel(img, lx, ly, pw, ph, edge, inset, strength=0.2):
    dx = np.minimum(lx, pw - lx)
    dy = np.minimum(ly, ph - ly)
    lip = _band(edge - inset, 0.02)
    far = ((lx < pw / 2) & (dx <= dy)) | ((ly < ph / 2) & (dy < dx))
    img = _mix(img, img * (1 + strength) + 6, lip * far)
    img = _mix(img, img * (1 - strength), lip * (~far))
    return img


# ----------------------------------------------------------------------------------------------
# styles
def _command(d: Deck):
    X, Y = d.X, d.Y
    pw, ph = 1.5, 1.5
    row = np.floor(Y / ph)
    off = np.where(row % 2 == 0, 0.0, pw / 2).astype(np.float32)
    lx = np.mod(X + off, pw)
    ly = np.mod(Y, ph)
    dx = np.minimum(lx, pw - lx)
    dy = np.minimum(ly, ph - ly)
    ch = 0.24
    edge = np.minimum(np.minimum(dx, dy), (dx + dy - ch) / math.sqrt(2))
    img = np.broadcast_to(_c((50, 62, 94)), (d.ph, d.pw, 3)).copy()
    pid = (np.floor((X + off) / pw) * 7 + row * 3) % 5
    img *= (0.95 + 0.025 * pid)[..., None]
    img *= (0.97 + 0.06 * d.noise(6))[..., None]
    seam = 1.0 - _smooth(0.012, 0.035, edge)
    img = _mix(img, _c((24, 30, 48)), seam)
    img = _panel_bevel(img, lx, ly, pw, ph, edge, 0.06)
    inset = _band(edge - 0.20, 0.010)
    img = _mix(img, img * 0.88, inset * 0.8)
    inlay = _band(edge - 0.115, 0.012)
    tone = ((np.floor((X + off) / pw) + row) % 3 == 0)
    img = _mix(img, _c((78, 150, 186)), inlay * tone * 0.55)
    img = _mix(img, _c((160, 126, 66)), inlay * (~tone) * 0.45)
    bx = np.minimum(np.abs(lx - ch), np.abs(lx - (pw - ch)))
    by = np.minimum(np.abs(ly - ch), np.abs(ly - (ph - ch)))
    _bolt(img, np.hypot(bx, by), 0.035)
    return img


def _grating(d: Deck):
    X, Y = d.X, d.Y
    sub = np.broadcast_to(_c((20, 21, 24)), (d.ph, d.pw, 3)).copy()
    for yy, col, hw in ((0.9, (58, 52, 46), 0.10), (2.6, (40, 52, 62), 0.07),
                        (4.4, (62, 46, 36), 0.09), (6.3, (44, 50, 56), 0.06)):
        yy = yy % max(d.h, 1.0)
        m = _band(Y - yy, hw, 0.02)
        sh = 1.0 - np.abs(Y - yy) / hw * 0.5
        sub = _mix(sub, _c(col) * np.clip(sh, 0.4, 1)[..., None], m)
    for xx in (1.7, 5.2):
        m = _band(X - (xx % max(d.w, 1.0)), 0.05, 0.02)
        sub = _mix(sub, _c((46, 44, 50)), m)
    pb, pc = 0.15, 0.75
    fb = np.mod(X, pb)
    bar = fb < pb * 0.55
    cross = np.mod(Y, pc) < 0.07
    metal = bar | cross
    bars = np.broadcast_to(_c((84, 82, 76)), (d.ph, d.pw, 3)).copy()
    bars *= (0.94 + 0.10 * d.noise(9, 1))[..., None]
    bars = _mix(bars, bars * 1.25 + 8, ((fb < 0.018) & bar).astype(np.float32))
    bars = _mix(bars, bars * 0.72, ((fb > pb * 0.55 - 0.02) & bar).astype(np.float32))
    bars = _mix(bars, bars * 1.10, (cross & ~bar).astype(np.float32))
    img = np.where(metal[..., None], bars, sub * 0.9)
    gap_shadow = (~metal) & (fb < pb * 0.55 + 0.025)
    img = np.where(gap_shadow[..., None], img * 0.6, img)
    e = d.edge_dist()
    border = 1.0 - _smooth(0.40, 0.43, e)
    plate = np.broadcast_to(_c((74, 71, 66)), (d.ph, d.pw, 3)).copy()
    plate *= (0.95 + 0.08 * d.noise(12, 2))[..., None]
    seamline = _band(np.mod(X + Y, 1.0), 0.012)
    plate = _mix(plate, plate * 0.7, seamline)
    img = _mix(img, plate, border)
    img = _mix(img, _c((120, 116, 106)), _band(e - 0.415, 0.015) * 0.8)
    img = _hazard(img, X, Y, _band(e - 0.50, 0.055), period=0.34)
    bd = _dots(X, Y, 0.5, 0.5, ox=0.25, oy=0.25)
    _bolt(img, np.where((border > 0.5) & (e > 0.08), bd, 9.0), 0.035)
    return img


def _hex_cells(X, Y, size):
    q = (2.0 / 3.0 * X) / size
    r = (-1.0 / 3.0 * X + math.sqrt(3) / 3.0 * Y) / size
    cx, cz = q, r
    cy = -cx - cz
    rx, ry, rz = np.round(cx), np.round(cy), np.round(cz)
    ddx, ddy, ddz = np.abs(rx - cx), np.abs(ry - cy), np.abs(rz - cz)
    mx = (ddx > ddy) & (ddx > ddz)
    mz = (~mx) & (ddz > ddy)
    rx = np.where(mx, -ry - rz, rx)
    rz = np.where(mz, -rx - ry, rz)
    hx = size * 1.5 * rx
    hy = size * math.sqrt(3) * (rz + rx / 2)
    dx = np.abs(X - hx)
    dy = np.abs(Y - hy)
    dist_edge = size - np.maximum(dx, dx * 0.5 + dy * math.sqrt(3) / 2)
    return dist_edge, rx, rz, X - hx, Y - hy


def _cryo(d: Deck):
    X, Y = d.X, d.Y
    de, rx, rz, lx, ly = _hex_cells(X, Y, 0.46)
    img = np.broadcast_to(_c((104, 128, 146)), (d.ph, d.pw, 3)).copy()
    cid = (rx * 13 + rz * 7) % 4
    img *= (0.95 + 0.03 * cid)[..., None]
    img *= (0.97 + 0.05 * d.noise(7, 3))[..., None]
    frost = _smooth(0.55, 0.85, d.noise(14, 4))
    img = _mix(img, _c((150, 172, 186)), frost * 0.35)
    groove = 1.0 - _smooth(0.012, 0.032, de)
    img = _mix(img, _c((58, 76, 92)), groove)
    img = _mix(img, _c((176, 202, 216)), _band(de - 0.05, 0.014) * 0.55)
    img = _mix(img, img * 0.92, _band(de - 0.11, 0.008))
    vent = ((rx + rz * 2) % 3 == 0)
    slots = np.zeros_like(X)
    for k in (-1, 0, 1):
        slots = np.maximum(slots, _band(ly - k * 0.075, 0.018) * (np.abs(lx) < 0.17))
    img = _mix(img, _c((52, 70, 86)), slots * vent)
    return img


def _medbay(d: Deck):
    X, Y = d.X, d.Y
    lx = np.mod(X, 1.0)
    ly = np.mod(Y, 1.0)
    edge = np.minimum(np.minimum(lx, 1 - lx), np.minimum(ly, 1 - ly))
    img = np.broadcast_to(_c((146, 156, 162)), (d.ph, d.pw, 3)).copy()
    img *= (0.975 + 0.04 * d.noise(8, 5))[..., None]
    grout = 1.0 - _smooth(0.012, 0.03, edge)
    img = _mix(img, _c((104, 116, 122)), grout)
    img = _panel_bevel(img, lx, ly, 1.0, 1.0, edge, 0.05, strength=0.07)
    strip = np.maximum(_band(np.mod(X, 3.0), 0.035), _band(np.mod(Y, 3.0), 0.035))
    img = _mix(img, _c((70, 156, 146)), strip * 0.85)
    return img


def _cargo(d: Deck):
    X, Y = d.X, d.Y
    pw = ph = 1.5
    lx = np.mod(X, pw)
    ly = np.mod(Y, ph)
    edge = np.minimum(np.minimum(lx, pw - lx), np.minimum(ly, ph - ly))
    img = np.broadcast_to(_c((86, 82, 74)), (d.ph, d.pw, 3)).copy()
    pid = (np.floor(X / pw) * 5 + np.floor(Y / ph) * 3) % 4
    img *= (0.95 + 0.03 * pid)[..., None]
    scuff = _smooth(0.6, 0.9, d.noise(18, 6))
    img = _mix(img, img * 1.12 + 6, scuff * 0.5)
    img *= (0.97 + 0.05 * d.noise(5, 7))[..., None]
    c = 0.26
    ix = np.floor(X / c)
    iy = np.floor(Y / c)
    fx = np.mod(X, c) - c / 2
    fy = np.mod(Y, c) - c / 2
    alt = ((ix + iy) % 2 == 0)
    u = np.where(alt, fx + fy, fx - fy) / math.sqrt(2)
    v = np.where(alt, fx - fy, fx + fy) / math.sqrt(2)
    loz = np.abs(u) / 0.085 + np.abs(v) / 0.034
    tread = 1.0 - _smooth(0.85, 1.05, loz)
    tread_hi = 1.0 - _smooth(0.55, 0.8, np.abs(u + 0.012) / 0.085 + np.abs(v + 0.008) / 0.034)
    tread_sh = 1.0 - _smooth(0.55, 0.8, np.abs(u - 0.014) / 0.085 + np.abs(v - 0.010) / 0.034)
    img = _mix(img, img * 0.74, tread * 0.9)
    img = _mix(img, img * 0.80, tread_sh * 0.6)
    img = _mix(img, img * 1.34 + 10, tread_hi * 0.85)
    seam = 1.0 - _smooth(0.012, 0.03, edge)
    img = _mix(img, _c((40, 38, 34)), seam)
    img = _mix(img, img * 1.15, _band(edge - 0.045, 0.012))
    bd = np.full_like(X, 9.0)
    for ox, oy in ((0.11, 0.11), (0.11, 0.75), (0.75, 0.11)):
        bd = np.minimum(bd, np.hypot(np.minimum(np.abs(lx - ox), np.abs(lx - (pw - ox))),
                                     np.minimum(np.abs(ly - oy), np.abs(ly - (ph - oy)))))
    _bolt(img, bd, 0.034)
    e = d.edge_dist()
    img = _hazard(img, X, Y, _band(e - 0.22, 0.09), period=0.40)
    img = _mix(img, _c((36, 34, 32)), _band(e - 0.32, 0.012))
    return img


def _server(d: Deck):
    X, Y = d.X, d.Y
    lx = np.mod(X, 1.0)
    ly = np.mod(Y, 1.0)
    dx = np.minimum(lx, 1 - lx)
    dy = np.minimum(ly, 1 - ly)
    edge = np.minimum(dx, dy)
    img = np.broadcast_to(_c((44, 50, 66)), (d.ph, d.pw, 3)).copy()
    img *= (0.96 + 0.07 * d.noise(7, 8))[..., None]
    pd = _dots(X, Y, 0.1, 0.1, ox=0.05, oy=0.05)
    inside = edge > 0.12
    holes = (1.0 - _smooth(0.018, 0.03, pd)) * inside
    img = _mix(img, _c((20, 23, 32)), holes)
    seam = 1.0 - _smooth(0.014, 0.032, edge)
    img = _mix(img, _c((16, 18, 26)), seam)
    gx = (np.floor(X) % 2 == 0)
    gy = (np.floor(Y) % 2 == 1)
    lit = np.maximum((dx <= dy) & gx, (dy < dx) & gy)
    halo = _band(edge, 0.07) * lit
    img = _mix(img, _c((40, 120, 120)), halo * 0.35)
    img = _mix(img, _c((70, 200, 190)), seam * lit * 0.75)
    cd = np.hypot(dx, dy)
    img = _mix(img, _c((22, 25, 34)), (1.0 - _smooth(0.02, 0.032, cd)) * 0.9)
    return img


def _habitation(d: Deck):
    X, Y = d.X, d.Y
    pw = ph = 1.25
    lx = np.mod(X, pw)
    ly = np.mod(Y, ph)
    edge = np.minimum(np.minimum(lx, pw - lx), np.minimum(ly, ph - ly))
    img = np.broadcast_to(_c((92, 82, 78)), (d.ph, d.pw, 3)).copy()
    pid = (np.floor(X / pw) + np.floor(Y / ph)) % 2
    img *= (0.96 + 0.05 * pid)[..., None]
    img *= (0.97 + 0.05 * d.noise(6, 9))[..., None]
    seam = 1.0 - _smooth(0.012, 0.03, edge)
    img = _mix(img, _c((52, 45, 43)), seam)
    img = _mix(img, _c((66, 58, 56)), _band(edge - 0.10, 0.018))
    img = _mix(img, img * 1.14, _band(edge - 0.125, 0.008))
    if d.long_axis() == "y":
        c, across, along = d.w / 2, X, Y
    else:
        c, across, along = d.h / 2, Y, X
    walk = 1.0 - _smooth(0.95, 1.0, np.abs(across - c))
    rib = (np.mod(along, 0.22) < 0.09).astype(np.float32)
    walkcol = _mix(_c((100, 90, 84)), _c((76, 68, 64)), rib)
    img = _mix(img, walkcol, walk * 0.9)
    for s in (-1.0, 1.0):
        img = _mix(img, _c((150, 112, 84)), _band(across - c - s * 1.0, 0.025) * 0.7)
    return img


def _catwalk(d: Deck):
    X, Y = d.X, d.Y
    if d.long_axis() == "y":
        across, along, c, half = X, Y, d.w / 2, d.w / 2
    else:
        across, along, c, half = Y, X, d.h / 2, d.h / 2
    a = np.abs(across - c)
    img = np.broadcast_to(_c((58, 60, 66)), (d.ph, d.pw, 3)).copy()
    img *= (0.95 + 0.08 * d.noise(8, 10))[..., None]
    tw = min(0.75, max(0.45, half - 1.55))
    t_in = 1.15
    trough = (a > t_in) & (a < t_in + tw)
    img = np.where(trough[..., None], _c((22, 23, 28)), img)
    for off, col in ((0.22, (70, 62, 56)), (0.42, (46, 58, 70)), (0.60, (74, 52, 40))):
        if off < tw - 0.05:
            img = _mix(img, _c(col), _band(a - (t_in + off), 0.045, 0.015) * trough)
    img = _mix(img, _c((112, 112, 116)), _band(a - t_in, 0.018) * 0.8)
    img = _mix(img, _c((104, 104, 108)), _band(a - (t_in + tw), 0.018) * 0.8)
    strap = (np.mod(along, 1.0) < 0.06) & trough
    img = np.where(strap[..., None], _c((92, 92, 96)), img)
    walk = a < t_in
    rib_gap = np.mod(along, 0.16) > 0.095
    grate = np.where(rib_gap[..., None], _c((24, 25, 30)), _c((88, 88, 90)))
    for s in (0.0, 0.55, 1.05):
        grate = np.where((_band(a - s, 0.025) > 0.5)[..., None], _c((100, 100, 102)), grate)
    img = np.where(walk[..., None], grate, img)
    img = _hazard(img, X, Y, _band(a - (t_in - 0.07), 0.045), period=0.32)
    return img


PAINTERS = {
    "command": _command,
    "grating": _grating,
    "cryo": _cryo,
    "medbay": _medbay,
    "cargo": _cargo,
    "server": _server,
    "habitation": _habitation,
    "catwalk": _catwalk,
}

_tex_cache = {}
_room_cache = {}
_TEX_CACHE_MAX = 4
_ROOM_CACHE_MAX = 4


def _cache_put(cache, key, val, limit):
    if key in cache:
        cache[key] = val
        return
    while len(cache) >= limit:
        cache.pop(next(iter(cache)))
    cache[key] = val


def deck_texture(style, w, h, seed=0):
    key = (style, w, h, seed)
    if key not in _tex_cache:
        d = Deck(w, h, seed)
        img = PAINTERS[style](d)
        mean = img.reshape(-1, 3).mean(axis=0)
        img = mean + (img - mean) * 0.92
        img += _grain(img.shape[:2], seed + 3, 5.0)[..., None]
        _cache_put(_tex_cache, key, np.clip(img, 0, 255).astype(np.float32), _TEX_CACHE_MAX)
    return _tex_cache[key]


def _sample(tex, x, y):
    """Nearest-texel lookup; at SS=2 supersampling the box filter afterwards smooths it."""
    ph, pw = tex.shape[:2]
    xi = np.clip((x * RES).astype(np.int32), 0, pw - 1)
    yi = np.clip((y * RES).astype(np.int32), 0, ph - 1)
    return tex[yi, xi]


def _bilinear(tex, x, y):
    ph, pw = tex.shape[:2]
    fx = np.clip(x * RES - 0.5, 0, pw - 1).astype(np.float32)
    fy = np.clip(y * RES - 0.5, 0, ph - 1).astype(np.float32)
    x0 = fx.astype(np.int32)
    y0 = fy.astype(np.int32)
    x1 = np.minimum(x0 + 1, pw - 1)
    y1 = np.minimum(y0 + 1, ph - 1)
    tx = (fx - x0)[..., None]
    ty = (fy - y0)[..., None]
    top = tex[y0, x0]
    top += (tex[y0, x1] - top) * tx
    bot = tex[y1, x0]
    bot += (tex[y1, x1] - bot) * tx
    top += (bot - top) * ty
    return top


def _render_floor_cropped(size, v, room, style=None, clip=None):
    """Cropped SRCALPHA surface + (bx0, by0) offset for a room's isometric floor."""
    style = style or style_for(room)
    rid = getattr(room, "id", None)
    W, H = size
    key = (rid, style, room.w, room.h, round(v.ox, 2), round(v.oy, 2), W, H, clip is not None)
    if key in _room_cache:
        return _room_cache[key]
    seed = zlib.crc32(str(rid or style).encode()) % 1000
    tex = deck_texture(style, room.w, room.h, seed=seed)
    hw, hh = TILE_W / 2.0, TILE_H / 2.0
    # only project the bounding box of the room's floor diamond (plus a pixel)
    corners = [v.p(0, 0), v.p(room.w, 0), v.p(room.w, room.h), v.p(0, room.h)]
    bx0 = max(0, int(math.floor(min(c[0] for c in corners))) - 1)
    bx1 = min(W, int(math.ceil(max(c[0] for c in corners))) + 1)
    by0 = max(0, int(math.floor(min(c[1] for c in corners))) - 1)
    by1 = min(H, int(math.ceil(max(c[1] for c in corners))) + 1)
    sx = bx0 + (np.arange((bx1 - bx0) * SS, dtype=np.float32) + 0.5) / SS
    sy = by0 + (np.arange((by1 - by0) * SS, dtype=np.float32) + 0.5) / SS
    u = (sx[None, :] - v.ox) / hw
    vv = (sy[:, None] - v.oy) / hh
    x = ((u + vv) / 2.0).astype(np.float32)
    y = ((vv - u) / 2.0).astype(np.float32)
    inside = (x >= 0) & (x < room.w) & (y >= 0) & (y < room.h)
    if clip is not None:
        inside &= np.asarray(clip(x, y), dtype=bool)
    rgb = _sample(tex, x, y)
    alpha = inside.astype(np.float32)
    bh, bw = by1 - by0, bx1 - bx0
    if SS == 2:
        # Fast explicit 2x2 box filter (avoids slow strided multi-axis mean in numpy)
        rgb = (rgb[0::2, 0::2] + rgb[0::2, 1::2] + rgb[1::2, 0::2] + rgb[1::2, 1::2]) * 0.25
        alpha = (alpha[0::2, 0::2] + alpha[0::2, 1::2] + alpha[1::2, 0::2] + alpha[1::2, 1::2]) * 0.25
    else:
        rgb = rgb.reshape(bh, SS, bw, SS, 3).mean(axis=(1, 3))
        alpha = alpha.reshape(bh, SS, bw, SS).mean(axis=(1, 3))
    rgba = np.empty((bh, bw, 4), dtype=np.uint8)
    rgba[..., :3] = rgb.astype(np.uint8)
    rgba[..., 3] = (alpha * 255).astype(np.uint8)
    sub = pygame.image.frombuffer(np.ascontiguousarray(rgba).tobytes(), (bw, bh), "RGBA").convert_alpha()
    val = (sub, (bx0, by0))
    _cache_put(_room_cache, key, val, _ROOM_CACHE_MAX)
    return val


def render_room_floor(surf, v, room, style=None, clip=None):
    """SRCALPHA surface the size of surf with this room's floor projected isometrically.

    clip(x, y) may be a vectorised deck-space mask (arrays -> bool array), e.g. the
    Bridge bow polygon."""
    sub, pos = _render_floor_cropped(surf.get_size(), v, room, style, clip)
    out = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    out.blit(sub, pos)
    return out


def draw_floor(surf, v, room, style=None, clip=None):
    sub, pos = _render_floor_cropped(surf.get_size(), v, room, style, clip)
    surf.blit(sub, pos)


def clear_cache():
    _tex_cache.clear()
    _room_cache.clear()
