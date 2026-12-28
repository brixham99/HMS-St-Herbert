"""The Bridge of HMS St Herbert: a tapered, pointy-bowed room with a panoramic viewscreen.

The Bridge sits at the very nose of the ship, so its forward end (towards -y, the
north-east bulkhead) tapers to a prow. In room coordinates the bow tip is at
(w / 2, NOSE_Y) on the forward edge; two angled prow bulkheads run back from it to
the port shoulder (0, SHOULDER_Y) on the north-west wall and the starboard shoulder
(w, SHOULDER_Y) on the south-east edge. The aft half stays square, so the doorway
to Astrogation on the south-west edge is untouched.

Everything here works in room tile coordinates through the room View, so the
angled walls stay in strict 2:1 isometric projection.
"""
from __future__ import annotations

import math
import random

import pygame

NOSE_Y = 0.0
SHOULDER_Y = 2.8
WALL_H = 190
SLAB = 16


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def is_bridge(room):
    return getattr(room, "id", room) == "bridge"


def outline(room):
    """Floor polygon, clockwise on screen starting at the bow tip."""
    w, h = float(room.w), float(room.h)
    return [(w / 2, NOSE_Y), (w, SHOULDER_Y), (w, h), (0.0, h), (0.0, SHOULDER_Y)]


def _edges(poly):
    return [(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))]


def _seg_dist(px, py, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + dx * t), py - (ay + dy * t))


def inside(room, x, y, margin=0.0):
    """True if (x, y) is inside the tapered deck and at least `margin` from its edge."""
    poly = outline(room)
    n = len(poly)
    ins = True
    for (ax, ay), (bx, by) in _edges(poly):
        # clockwise on screen is clockwise in tile space too (affine, orientation preserving)
        if (bx - ax) * (y - ay) - (by - ay) * (x - ax) < -1e-9:
            ins = False
            break
    if not ins:
        return False
    if margin > 0:
        for a, b in _edges(poly):
            if _seg_dist(x, y, a, b) < margin:
                return False
    return True


def bow_blocked(room, x, y, margin):
    """Collision test for the cut-off bow corners (the square edges are checked elsewhere)."""
    if y >= SHOULDER_Y + margin:
        return False
    return not inside(room, x, y, margin)


# ----------------------------------------------------------------------------------------------
# walls
def _wall_fn(v, a, b):
    """Return (base(t, z), length) for the vertical wall from floor point a to b."""
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L

    def base(t, z=0.0):
        return v.p(a[0] + ux * t, a[1] + uy * t, z)
    return base, L


def _quad(surf, base, t0, t1, z0, z1, col, width=0):
    pygame.draw.polygon(surf, col, [base(t0, z1), base(t1, z1), base(t1, z0), base(t0, z0)], width)


def draw_bulkhead(surf, v, a, b, st, k, glow_panels=True):
    """Industrial bulkhead between floor points a and b, styled like the ship's other walls."""
    base, L = _wall_fn(v, a, b)
    wc = shade(st["wall"], k)
    p0, p1 = base(0), base(L)
    pygame.draw.polygon(surf, wc, [base(0, WALL_H), base(L, WALL_H), p1, p0])
    # panel seams
    t = 1.0
    while t < L - 0.05:
        pygame.draw.line(surf, shade(wc, 0.78), base(t, WALL_H), base(t), 1)
        q = base(t, WALL_H)
        r = base(t)
        pygame.draw.line(surf, shade(wc, 1.08), (q[0] + 1, q[1]), (r[0] + 1, r[1]), 1)
        t += 1.0
    # kick plate and mid rail
    _quad(surf, base, 0, L, 0, 14, shade(wc, 0.62))
    pygame.draw.line(surf, shade(st["trim"], k * 1.18), base(0, 30), base(L, 30), 2)
    pygame.draw.line(surf, shade(wc, 1.25), base(0, 14), base(L, 14), 1)
    # vertical ribs
    rib, rib_dark = shade(wc, 1.32), shade(wc, 0.5)
    t = 0.5
    while t < L - 0.2:
        a1, b1 = base(t, WALL_H - 3), base(t, 14)
        pygame.draw.line(surf, rib_dark, (a1[0] + 2, a1[1]), (b1[0] + 2, b1[1]), 2)
        pygame.draw.line(surf, rib, a1, b1, 3)
        pygame.draw.line(surf, shade(wc, 1.65), (a1[0] - 1, a1[1]), (b1[0] - 1, b1[1]), 1)
        t += 1.0
    # overhead duct
    duct_top, duct_bot = WALL_H - 8, WALL_H - 34
    duct_col = mix(wc, (170, 180, 195), 0.35)
    _quad(surf, base, 0.05, L - 0.05, duct_bot, duct_top, shade(duct_col, 0.92))
    _quad(surf, base, 0.05, L - 0.05, duct_bot, duct_top, shade(duct_col, 0.55), 1)
    pygame.draw.line(surf, shade(duct_col, 1.35), base(0.05, duct_top - 2), base(L - 0.05, duct_top - 2), 2)
    pygame.draw.line(surf, shade(duct_col, 0.6), base(0.05, duct_bot + 1), base(L - 0.05, duct_bot + 1), 2)
    tt = 0.5
    while tt < L - 0.1:
        pygame.draw.line(surf, shade(duct_col, 0.6), base(tt, duct_top), base(tt, duct_bot), 2)
        tt += 1.0
    g = 0.25
    while g < L - 0.45:
        for j in range(4):
            z = duct_top - 7 - j * 4
            pygame.draw.line(surf, shade(duct_col, 0.42), base(g, z), base(g + 0.32, z), 2)
        g += 1.0
    # bundled cabling under the duct
    pipes = [(WALL_H - 48, (120, 135, 160)), (WALL_H - 58, (90, 110, 140)), (WALL_H - 68, (170, 150, 90))]
    for z, col in pipes:
        pygame.draw.line(surf, shade(col, k * 0.55), (base(0, z)[0], base(0, z)[1] + 2), (base(L, z)[0], base(L, z)[1] + 2), 5)
        pygame.draw.line(surf, shade(col, k), base(0, z), base(L, z), 4)
        pygame.draw.line(surf, shade(col, min(1.6, k * 1.45)), (base(0, z)[0], base(0, z)[1] - 1), (base(L, z)[0], base(L, z)[1] - 1), 1)
    glow = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    t, idx = 0.5, 0
    while t < L - 0.2:
        for z, col in pipes:
            c = base(t, z)
            pygame.draw.rect(surf, shade(wc, 0.5), (c[0] - 3, c[1] - 8, 7, 16), border_radius=2)
            pygame.draw.rect(surf, shade(wc, 1.3), (c[0] - 3, c[1] - 8, 7, 16), 1, border_radius=2)
        if glow_panels and idx % 2 == 0:
            c = base(t, 52)
            pygame.draw.rect(surf, shade(wc, 0.55), (c[0] - 6, c[1] - 8, 12, 16), border_radius=2)
            pygame.draw.rect(surf, shade(wc, 1.35), (c[0] - 6, c[1] - 8, 12, 16), 1, border_radius=2)
            ncol = st["accent"] if idx % 4 == 0 else (110, 220, 255)
            for j, lc in enumerate((ncol, (255, 190, 70), ncol)):
                pygame.draw.circle(surf, lc, (int(c[0]), int(c[1] - 4 + j * 4)), 1)
            pygame.draw.circle(glow, (*ncol, 45), (int(c[0]), int(c[1])), 12)
        idx += 1
        t += 1.0
    surf.blit(glow, (0, 0))
    pygame.draw.line(surf, shade(wc, 1.4), base(0, WALL_H), base(L, WALL_H), 3)
    return base, L


def _corner_post(surf, v, x, y, st, k=1.0):
    c0 = v.p(x, y, 0)
    c1 = v.p(x, y, WALL_H)
    pygame.draw.line(surf, shade(st["wall"], 0.45 * k), (c0[0] + 3, c0[1]), (c1[0] + 3, c1[1]), 3)
    pygame.draw.line(surf, shade(st["wall"], 1.45 * k), c0, c1, 4)
    pygame.draw.line(surf, shade(st["trim"], 0.9), (c0[0] - 1, c0[1]), (c1[0] - 1, c1[1]), 1)


# ----------------------------------------------------------------------------------------------
# viewscreen frame (baked); the glass itself is repainted live every frame
SCREEN_Z0, SCREEN_Z1 = 50, WALL_H - 40
SCREEN_T0 = 0.55          # gap from the shoulder end of each prow wall


def prow_walls(room):
    w = float(room.w)
    nose = (w / 2, NOSE_Y)
    return {"port": ((0.0, SHOULDER_Y), nose), "starboard": (nose, (w, SHOULDER_Y))}


def screen_quads(v, room):
    """Glass quads (bottom-left, bottom-right, top-right, top-left) for each prow wall."""
    out = {}
    for name, (a, b) in prow_walls(room).items():
        base, L = _wall_fn(v, a, b)
        if name == "port":
            t0, t1 = SCREEN_T0, L - 0.32
        else:
            t0, t1 = 0.32, L - SCREEN_T0
        out[name] = dict(base=base, L=L, t0=t0, t1=t1,
                         quad=[base(t0, SCREEN_Z0), base(t1, SCREEN_Z0), base(t1, SCREEN_Z1), base(t0, SCREEN_Z1)])
    return out


def draw_screen_frames(surf, v, room, st):
    wc = st["wall"]
    quads = screen_quads(v, room)
    for name, q in quads.items():
        base, t0, t1 = q["base"], q["t0"], q["t1"]
        if name == "starboard":
            # the starboard prow is seen almost edge-on: a bank of lit status panels instead
            _quad(surf, base, t0 - 0.15, t1 + 0.15, SCREEN_Z0 - 12, SCREEN_Z1 + 12, shade(wc, 0.45))
            _quad(surf, base, t0 - 0.15, t1 + 0.15, SCREEN_Z0 - 12, SCREEN_Z1 + 12, shade(wc, 1.45), 2)
            rows = 4
            for r_ in range(rows):
                z0 = SCREEN_Z0 - 4 + r_ * (SCREEN_Z1 - SCREEN_Z0 + 8) / rows + 3
                z1 = SCREEN_Z0 - 4 + (r_ + 1) * (SCREEN_Z1 - SCREEN_Z0 + 8) / rows - 3
                _quad(surf, base, t0, t1, z0, z1, (16, 22, 38))
                _quad(surf, base, t0, t1, z0, z1, shade(wc, 1.2), 1)
                for j in range(3):
                    c = base(t0 + (t1 - t0) * (0.25 + 0.25 * j), (z0 + z1) / 2)
                    pygame.draw.circle(surf, [(90, 230, 255), (120, 255, 160), (255, 200, 80)][(r_ + j) % 3],
                                       (int(c[0]), int(c[1])), 2)
            continue
        # heavy bulkhead trim around the glass
        _quad(surf, base, t0 - 0.22, t1 + 0.22, SCREEN_Z0 - 12, SCREEN_Z1 + 12, shade(wc, 0.42))
        _quad(surf, base, t0 - 0.22, t1 + 0.22, SCREEN_Z0 - 12, SCREEN_Z1 + 12, shade(wc, 1.5), 2)
        _quad(surf, base, t0 - 0.08, t1 + 0.08, SCREEN_Z0 - 4, SCREEN_Z1 + 4, (18, 22, 34))
        pygame.draw.polygon(surf, (6, 8, 26), q["quad"])
        # lower bezel: HUD telemetry lamps
        _quad(surf, base, t0 - 0.22, t1 + 0.22, SCREEN_Z0 - 12, SCREEN_Z0 - 4, shade(wc, 0.7))
        n = int((t1 - t0) / 0.28)
        for i in range(n):
            t = t0 + 0.14 + i * 0.28
            c = base(t, SCREEN_Z0 - 8)
            col = [(90, 230, 255), (255, 200, 80), (120, 255, 160), (90, 230, 255)][i % 4]
            pygame.draw.rect(surf, col, (c[0] - 3, c[1] - 2, 6, 3))
        # upper bezel indicator lights
        n = int((t1 - t0) / 0.5)
        for i in range(n + 1):
            c = base(t0 + (t1 - t0) * i / max(1, n), SCREEN_Z1 + 8)
            pygame.draw.circle(surf, (120, 220, 255) if i % 2 == 0 else (255, 190, 70), (int(c[0]), int(c[1])), 2)


# ----------------------------------------------------------------------------------------------
# floor
def clip_floor(surf, v, room):
    """Erase everything drawn outside the tapered deck polygon."""
    mask = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    pygame.draw.polygon(mask, (255, 255, 255, 255), [v.p(x, y) for x, y in outline(room)])
    surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)


def draw_slabs(surf, v, room, st):
    w, h = float(room.w), float(room.h)
    edges = [((0.0, h), (w, h), 0.45), ((w, SHOULDER_Y), (w, h), 0.35),
             ((w / 2, NOSE_Y), (w, SHOULDER_Y), 0.40)]
    for (x0, y0), (x1, y1), k in edges:
        a, b = v.p(x0, y0), v.p(x1, y1)
        pygame.draw.polygon(surf, shade(st["f2"], k), [a, b, (b[0], b[1] + SLAB), (a[0], a[1] + SLAB)])


def draw_bow_conduits(surf, v, room):
    """Glowing deck conduits running parallel to the prow bulkheads towards the bow."""
    w = float(room.w)
    nose = (w / 2, NOSE_Y)
    for (sx, sy), (nx, ny) in (((0.0, SHOULDER_Y), nose), ((w, SHOULDER_Y), nose)):
        L = math.hypot(nx - sx, ny - sy)
        ux, uy = (nx - sx) / L, (ny - sy) / L
        # inward normal
        cx, cy = w / 2, 4.0
        px, py = -uy, ux
        mx, my = (sx + nx) / 2, (sy + ny) / 2
        if (cx - mx) * px + (cy - my) * py < 0:
            px, py = -px, -py
        off = 0.55
        a = (sx + ux * 0.5 + px * off, sy + uy * 0.5 + py * off)
        b = (nx - ux * 0.9 + px * off, ny - uy * 0.9 + py * off)
        hw = 0.12
        quad = [v.p(a[0] + px * hw, a[1] + py * hw), v.p(b[0] + px * hw, b[1] + py * hw),
                v.p(b[0] - px * hw, b[1] - py * hw), v.p(a[0] - px * hw, a[1] - py * hw)]
        pygame.draw.polygon(surf, (16, 20, 30), quad)
        pygame.draw.polygon(surf, (60, 70, 88), quad, 1)
        pygame.draw.line(surf, (110, 125, 150), v.p(*a), v.p(*b), 2)


def draw_background(game, surf, v, room, st):
    """Walls of the tapered Bridge, drawn after the (clipped) floor."""
    w, h = float(room.w), float(room.h)
    nose = (w / 2, NOSE_Y)
    # port prow bulkhead (faces the camera like the north-east wall), then the bow post
    draw_bulkhead(surf, v, (0.0, SHOULDER_Y), nose, st, 0.95)
    # straight port (north-west) bulkhead, aft of the shoulder
    draw_bulkhead(surf, v, (0.0, SHOULDER_Y), (0.0, h), st, 0.72)
    _corner_post(surf, v, 0.0, SHOULDER_Y, st, 0.85)
    # starboard prow bulkhead
    draw_bulkhead(surf, v, nose, (w, SHOULDER_Y), st, 0.80)
    _corner_post(surf, v, w / 2, NOSE_Y, st, 1.0)
    _corner_post(surf, v, w, SHOULDER_Y, st, 0.8)
    draw_screen_frames(surf, v, room, st)


# ----------------------------------------------------------------------------------------------
# live viewscreen
_FONT = None


def _font():
    global _FONT
    if _FONT is None:
        p = "/usr/share/fonts/truetype/sand-box/google/Orbitron/Orbitron-VariableFont_wght.ttf"
        try:
            _FONT = pygame.font.Font(p, 13)
        except Exception:
            _FONT = pygame.font.Font(None, 16)
    return _FONT


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


class _Pane:
    """Maps panorama coordinates (s along the bow, 0..1; q up the glass, 0..1) to the screen."""

    def __init__(self, quad, s0, s1):
        self.bl, self.br, self.tr, self.tl = quad
        self.s0, self.s1 = s0, s1

    def at(self, s, q):
        u = (s - self.s0) / (self.s1 - self.s0)
        b = _lerp(self.bl, self.br, u)
        t = _lerp(self.tl, self.tr, u)
        return _lerp(b, t, q)


_STARS = None


def _stars():
    global _STARS
    if _STARS is None:
        rnd = random.Random(1888)
        _STARS = [(rnd.random(), rnd.uniform(0.05, 0.95), rnd.uniform(0, math.tau), rnd.uniform(1.0, 3.4),
                   rnd.random()) for _ in range(150)]
    return _STARS


def draw_viewscreen(scr, v, room, t, ready=False, jumping=False):
    quads = screen_quads(v, room)
    pq, sq = quads["port"], quads["starboard"]
    lp = pq["t1"] - pq["t0"]
    ls = sq["t1"] - sq["t0"]
    split = lp / (lp + ls)
    panes = [_Pane(pq["quad"], 0.0, split), _Pane(sq["quad"], split, 1.0)]
    glass = [pq["quad"]]

    layer = pygame.Surface(scr.get_size(), pygame.SRCALPHA)
    for g in glass:
        pygame.draw.polygon(layer, (4, 6, 22, 255), g)
    # nebula clouds
    neb = pygame.Surface(scr.get_size(), pygame.SRCALPHA)
    for s, q, r, col in ((0.30, 0.62, 70, (90, 40, 150)), (0.38, 0.50, 46, (40, 80, 170)),
                         (0.72, 0.35, 60, (30, 110, 140)), (0.22, 0.30, 40, (120, 40, 110))):
        for pane in panes:
            if pane.s0 - 0.1 <= s <= pane.s1 + 0.1:
                c = pane.at(s, q)
                for rr, al in ((r, 26), (r * 0.66, 30), (r * 0.36, 34)):
                    pygame.draw.circle(neb, (*col, al), (int(c[0]), int(c[1])), int(rr))
    layer.blit(neb, (0, 0))
    # distant planet with a ring, on the starboard pane
    sp = panes[0]
    pc = sp.at(split * 0.80, 0.55)
    pr = 22
    pygame.draw.ellipse(layer, (150, 120, 190, 150), (pc[0] - pr * 2.0, pc[1] - pr * 0.55, pr * 4.0, pr * 1.1), 2)
    pygame.draw.circle(layer, (70, 90, 150), (int(pc[0]), int(pc[1])), pr)
    pygame.draw.circle(layer, (120, 150, 210), (int(pc[0] - 6), int(pc[1] - 6)), int(pr * 0.72))
    pygame.draw.circle(layer, (170, 195, 235), (int(pc[0] - 10), int(pc[1] - 9)), int(pr * 0.38))
    shade_s = pygame.Surface((pr * 2 + 2, pr * 2 + 2), pygame.SRCALPHA)
    pygame.draw.circle(shade_s, (4, 6, 22, 170), (int(pr * 0.55), int(pr * 1.25)), pr)
    clip = pygame.Surface(shade_s.get_size(), pygame.SRCALPHA)
    pygame.draw.circle(clip, (255, 255, 255, 255), (pr + 1, pr + 1), pr)
    shade_s.blit(clip, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    layer.blit(shade_s, (pc[0] - pr - 1, pc[1] - pr - 1))
    # front half of the ring
    pygame.draw.arc(layer, (190, 170, 220, 200), (pc[0] - pr * 2.0, pc[1] - pr * 0.55, pr * 4.0, pr * 1.1),
                    math.pi, math.tau, 2)

    # stars: twinkling, drifting slowly; streaking when the ship is ready to jump
    streak = ready or jumping
    for s, q, ph, spd, big in _stars():
        s = (s + t * (0.05 if jumping else 0.004)) % 1.0
        tw = 0.5 + 0.5 * math.sin(t * spd + ph)
        col = (int(150 + 105 * tw), int(160 + 95 * tw), 255)
        for pane in panes:
            if pane.s0 <= s <= pane.s1:
                c = pane.at(s, q)
                if streak:
                    ln = (26 if jumping else 12) * (0.5 + big)
                    # streaks radiate from the centre of the panorama
                    d = (s - 0.5)
                    ex = c[0] + (1 if d >= 0 else -1) * ln
                    pygame.draw.line(layer, col, c, (ex, c[1] + (q - 0.5) * ln * 0.5), 1 if big < 0.7 else 2)
                elif big > 0.8 and tw > 0.55:
                    pygame.draw.line(layer, col, (c[0] - 3, c[1]), (c[0] + 3, c[1]), 1)
                    pygame.draw.line(layer, col, (c[0], c[1] - 3), (c[0], c[1] + 3), 1)
                else:
                    pygame.draw.circle(layer, col, (int(c[0]), int(c[1])), 1 if tw < 0.6 else 2)
                break

    # faint tactical HUD framing and reticle
    hud = (90, 220, 255, 120) if not ready else (120, 255, 210, 170)
    for pane in panes:
        for s in (pane.s0 + 0.03, pane.s1 - 0.03):
            pygame.draw.line(layer, hud, pane.at(s, 0.08), pane.at(s, 0.2), 1)
            pygame.draw.line(layer, hud, pane.at(s, 0.8), pane.at(s, 0.92), 1)
        for q in (0.08, 0.92):
            a = pane.s0 + 0.015
            b = pane.s0 + 0.06
            pygame.draw.line(layer, hud, pane.at(a, q), pane.at(b, q), 1)
            pygame.draw.line(layer, hud, pane.at(pane.s1 - 0.06, q), pane.at(pane.s1 - 0.015, q), 1)
    # centre reticle across the bow
    rc = panes[0].at(split, 0.52)
    rr = 22 + 2 * math.sin(t * 2.0)
    pygame.draw.circle(layer, hud, (int(rc[0]), int(rc[1])), int(rr), 1)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        pygame.draw.line(layer, hud, (rc[0] + dx * (rr - 7), rc[1] + dy * (rr - 7)),
                         (rc[0] + dx * (rr + 9), rc[1] + dy * (rr + 9)), 1)
    # heading ticks along the top
    for i in range(1, 20):
        s = i / 20
        for pane in panes:
            if pane.s0 <= s <= pane.s1:
                pygame.draw.line(layer, hud, pane.at(s, 0.95), pane.at(s, 0.90 if i % 5 else 0.86), 1)

    # status caption
    if ready or jumping:
        label = "HYPERSPACE ENGAGED" if jumping else "HYPERSPACE READY"
        pulse = 0.6 + 0.4 * math.sin(t * 5)
        col = (int(120 + 100 * pulse), 255, int(200 + 55 * pulse))
    else:
        label = "FORWARD VIEW"
        col = (120, 200, 240)
    img = _font().render(label, True, col)
    lc = panes[0].at(split * 0.5, 0.86)
    layer.blit(img, img.get_rect(center=(int(lc[0]), int(lc[1]))))

    if ready:
        glow = pygame.Surface(scr.get_size(), pygame.SRCALPHA)
        for g in glass:
            pygame.draw.polygon(glow, (60, 200, 255, int(28 + 22 * math.sin(t * 3))), g)
        layer.blit(glow, (0, 0))

    # clip to the glass
    mask = pygame.Surface(scr.get_size(), pygame.SRCALPHA)
    for g in glass:
        pygame.draw.polygon(mask, (255, 255, 255, 255), g)
    layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    scr.blit(layer, (0, 0))
    frame_col = (150, 230, 255) if not ready else (140, 255, 220)
    for g in glass:
        pygame.draw.polygon(scr, frame_col, g, 2)


BOW_EDGES = (((0.0, SHOULDER_Y), None), (None, (1.0, SHOULDER_Y)))


def slide_along_bow(game, rid, dx, dy):
    """When a step is stopped dead by an angled prow bulkhead, slide along that wall.

    Axis-separated movement stops completely when walking straight along x or y into a
    diagonal wall, so project the intended step onto the prow wall and take that instead.
    Returns True if the player slid."""
    room = game.room
    w = float(room.w)
    nose = (w / 2, NOSE_Y)
    walls = [((0.0, SHOULDER_Y), nose), (nose, (w, SHOULDER_Y))]
    m = 0.22 + G_PLAYER_R * 0.5
    best = None
    for a, b in walls:
        # only slide on the wall the player is actually pressed against
        if _seg_dist(game.px, game.py, a, b) > m + 0.12:
            continue
        tx, ty = b[0] - a[0], b[1] - a[1]
        L = math.hypot(tx, ty)
        tx, ty = tx / L, ty / L
        dot = dx * tx + dy * ty
        if abs(dot) < 1e-4:
            continue
        nx, ny = game.px + tx * dot, game.py + ty * dot
        if not game.blocked(rid, nx, ny):
            if best is None or abs(dot) > best[0]:
                best = (abs(dot), nx, ny)
    if best is None:
        return False
    game.px, game.py = best[1], best[2]
    return True


G_PLAYER_R = 0.26
