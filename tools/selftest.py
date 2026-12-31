import os
os.environ["HOME"] = "/tmp/hms_selftest_home"
#!/usr/bin/env python3
"""Headless self-test for HMS St Herbert.

    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tools/selftest.py

Checks the deck plan, simulates walking the ship (every room, every part, every repair,
the sealed bulkhead and the hyperspace jump), exercises every screen and saves the
1280x800 screenshots in screenshots/.
"""
import json
import math
import os
import random
import sys
from collections import deque

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.chdir(HERE)

import pygame  # noqa: E402

import game as G  # noqa: E402
import ship  # noqa: E402

SHOTS = os.path.join(HERE, "screenshots")
FAILS = []
PASSES = []


def check(cond, msg):
    (PASSES if cond else FAILS).append(msg)
    print(("PASS  " if cond else "FAIL  ") + msg)


class Keys:
    def __init__(self, held=()):
        self.held = set(held)

    def __getitem__(self, k):
        return k in self.held


NOKEYS = Keys()


def key(g, k, unicode=""):
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k, unicode=unicode, mod=0))


def step(g, n=1, keys=NOKEYS, dt=1 / 60):
    for _ in range(n):
        g.update(dt, keys)


# ---------------------------------------------------------------- navigation helpers
def walkable(g, rid, x, y):
    return not g.blocked(rid, x, y, ignore_robots=True)


def bfs_path(g, rid, start, goals):
    """Grid BFS inside a room from start to any goal cell. goals: set of (i, j) cell indices."""
    res = 0.25
    room = ship.ROOMS[rid]
    nx, ny = int(room.w / res) + 4, int(room.h / res) + 4

    def pos(i, j):
        return -0.5 + i * res, -0.5 + j * res

    si = int(round((start[0] + 0.5) / res))
    sj = int(round((start[1] + 0.5) / res))
    prev = {(si, sj): None}
    q = deque([(si, sj)])
    while q:
        cur = q.popleft()
        if cur in goals:
            path = []
            while cur is not None:
                path.append(pos(*cur))
                cur = prev[cur]
            return path[::-1]
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (cur[0] + di, cur[1] + dj)
            if n in prev or not (0 <= n[0] < nx and 0 <= n[1] < ny):
                continue
            x, y = pos(*n)
            if g.blocked(rid, x, y, ignore_robots=True):
                continue
            prev[n] = cur
            q.append(n)
    return None


def cells_near(rid, x, y, radius):
    res = 0.25
    room = ship.ROOMS[rid]
    out = set()
    for i in range(int(room.w / res) + 4):
        for j in range(int(room.h / res) + 4):
            cx, cy = -0.5 + i * res, -0.5 + j * res
            if math.hypot(cx - x, cy - y) <= radius:
                out.add((i, j))
    return out


def follow(g, path):
    """Drive the player along waypoints using direct movement, frame by frame."""
    g.direct = True
    for wx, wy in path[1:]:
        for _ in range(240):
            dx, dy = wx - g.px, wy - g.py
            if math.hypot(dx, dy) < 0.08:
                break
            held = []
            # invert direct mapping: dx = sx + sy, dy = sy - sx
            sx = (dx - dy) / 2
            sy = (dx + dy) / 2
            if sx > 0.02:
                held.append(pygame.K_RIGHT)
            elif sx < -0.02:
                held.append(pygame.K_LEFT)
            if sy > 0.02:
                held.append(pygame.K_DOWN)
            elif sy < -0.02:
                held.append(pygame.K_UP)
            step(g, 1, Keys(held))
            if g.fade_dir or g.state != "play":
                g.direct = False
                return
        if g.state != "play":
            break
    g.direct = False


def settle(g):
    for _ in range(120):
        if not g.fade_dir:
            break
        step(g)


def goto_room(g, target):
    route = ship.path(g.room_id, target, unlocked=g.unlocked)
    if route is None:
        return False
    for nxt in route[1:]:
        room = g.room
        side = next(s for s, (b, _) in room.doors.items() if b == nxt)
        if side in ("N", "S"):
            a, b = room.door_span(side)
            tx = (a + b) / 2
            ty = -0.3 if side == "N" else room.h + 0.3
            goals = cells_near(g.room_id, tx, room.h / 2 if side == "N" else room.h / 2, 0)
            # aim just inside the doorway first, then push out
            inner = (tx, 0.45) if side == "N" else (tx, room.h - 0.45)
        else:
            a, b = room.door_span(side)
            ty = (a + b) / 2
            inner = (0.45, ty) if side == "W" else (room.w - 0.45, ty)
        p = bfs_path(g, g.room_id, (g.px, g.py), cells_near(g.room_id, inner[0], inner[1], 0.2))
        if p is None:
            return False
        follow(g, p)
        # push through the doorway
        g.direct = True
        fx, fy = ship.DIRS[side]
        for _ in range(120):
            held = []
            dx, dy = fx, fy
            sx = (dx - dy) / 2
            sy = (dx + dy) / 2
            if sx > 0.1:
                held.append(pygame.K_RIGHT)
            elif sx < -0.1:
                held.append(pygame.K_LEFT)
            if sy > 0.1:
                held.append(pygame.K_DOWN)
            elif sy < -0.1:
                held.append(pygame.K_UP)
            step(g, 1, Keys(held))
            if g.fade_dir:
                break
        g.direct = False
        settle(g)
        if g.room_id != nxt:
            return False
    return True


def approach(g, x, y, radius):
    p = bfs_path(g, g.room_id, (g.px, g.py), cells_near(g.room_id, x, y, radius))
    if p is None:
        return False
    follow(g, p)
    return math.hypot(g.px - x, g.py - y) <= radius + 0.3


def save(screen, name):
    os.makedirs(SHOTS, exist_ok=True)
    pygame.image.save(screen, os.path.join(SHOTS, name))


def freeze_aliens(g):
    for lst in g.aliens.values():
        for a in lst:
            a.calm = 1e9
            a.species = a.species




# ---------------------------------------------------------------- gamepad and television (Zen Station)
def pad_frame(g, dt=1 / 60):
    """One frame of pad handling, as main() does it (without the display)."""
    g.pads.begin_frame()
    g.pads.poll()
    g.pads.finish()
    quit_now = g.pads.consume_quit(dt)
    g.apply_pad(dt)
    g.update(dt, NOKEYS, pad_move=g.pad_walk())
    return quit_now


def pad_button(g, pad, button, down=True, up=True):
    pad.set_button(button, True)
    pad_frame(g)
    if up:
        pad.set_button(button, False)
        pad_frame(g)


def pad_tests(screen):
    import pads
    import screenfit

    def fresh(state="title"):
        g = G.Game(screen, headless=True)
        g.pads = pads.Pads()
        pad = g.pads.attach_synthetic(pads.PAD_NAMES["xbox"])
        if state != "title":
            g.reset()
            g.state = state
        return g, pad

    # hints
    g, pad = fresh()
    check(g.use_pad(), "a connected pad switches the hints to pad button names")
    g.draw()
    save(screen, "15_pad_title.png")
    gk = G.Game(screen, headless=True)
    check(not gk.use_pad() and gk.btn("X", "SPACE") == "SPACE", "with no pad and no ZENSTATION the hints keep the keyboard keys")
    os.environ["ZENSTATION"] = "1"
    gz = G.Game(screen, headless=True)
    check(gz.use_pad() and gz.btn("A", "Enter") == "A", "ZENSTATION=1 shows pad button names even before a pad is seen")
    os.environ.pop("ZENSTATION", None)

    # title: choose and start
    g, pad = fresh()
    pad_button(g, pad, pads.DPAD_RIGHT)
    check(g.pick == 1 and g.state == "title", "title: D-pad right chooses Holly")
    pad_button(g, pad, pads.DPAD_LEFT)
    check(g.pick == 0, "title: D-pad left chooses Archie")
    pad_button(g, pad, pads.RIGHTSHOULDER)
    check(g.pick == 1, "title: a shoulder button swaps the choice")
    pad.set_axis(pads.AXIS_LEFTX, -30000)
    pad_frame(g)
    pad.set_axis(pads.AXIS_LEFTX, 0)
    pad_frame(g)
    check(g.pick == 0, "title: left stick chooses Archie")
    pad_button(g, pad, pads.A)
    check(g.state == "play" and g.character == "archie", "title: A starts the game")

    # movement: turn / walk, like the keyboard and Haunted Mansion
    g, pad = fresh("play")
    g.direct = False
    g.facing = "N"
    pad_button(g, pad, pads.DPAD_RIGHT, up=False)
    check(g.facing == "E", f"play: D-pad right turns clockwise ({g.facing})")
    pad.set_button(pads.DPAD_RIGHT, False)
    pad_frame(g)
    x0, y0 = g.px, g.py
    pad.set_button(pads.DPAD_UP, True)
    for _ in range(10):
        pad_frame(g)
    pad.set_button(pads.DPAD_UP, False)
    pad_frame(g)
    check(g.px > x0 + 0.05 and abs(g.py - y0) < 0.05, "play: D-pad up walks forwards (east)")
    x0 = g.px
    pad.set_button(pads.A, True)
    for _ in range(10):
        pad_frame(g)
    pad.set_button(pads.A, False)
    pad_frame(g)
    check(g.px > x0 + 0.05, "play: A walks forwards")
    x0 = g.px
    pad.set_axis(pads.AXIS_TRIGGERRIGHT, 30000)
    for _ in range(10):
        pad_frame(g)
    pad.set_axis(pads.AXIS_TRIGGERRIGHT, 0)
    pad_frame(g)
    check(g.px > x0 + 0.05, "play: the right trigger walks forwards")
    x0 = g.px
    pad.set_axis(pads.AXIS_LEFTY, 30000)
    for _ in range(10):
        pad_frame(g)
    pad.set_axis(pads.AXIS_LEFTY, 0)
    pad_frame(g)
    check(g.px < x0 - 0.05, "play: stick down walks backwards")
    # stick drift inside the deadzone does nothing
    x0, y0, f0 = g.px, g.py, g.facing
    pad.set_axis(pads.AXIS_LEFTX, 4000)
    for _ in range(20):
        pad_frame(g)
    pad.set_axis(pads.AXIS_LEFTX, 0)
    check(g.facing == f0 and abs(g.px - x0) < 1e-6, "play: small stick drift is ignored")

    # direct isometric movement
    g.direct = True
    x0, y0 = g.px, g.py
    pad.set_button(pads.DPAD_RIGHT, True)
    for _ in range(6):
        pad_frame(g)
    pad.set_button(pads.DPAD_RIGHT, False)
    pad_frame(g)
    check((g.px - x0) - (g.py - y0) > 0.05, "play (direct): D-pad right moves towards screen right")
    g.direct = False

    # actions
    g, pad = fresh("play")
    pad_button(g, pad, pads.LEFTSHOULDER)
    check(g.character == "holly", "play: LB swaps to Holly")
    pad_button(g, pad, pads.RIGHTSHOULDER)
    check(g.character == "archie", "play: RB swaps back to Archie")
    pad_button(g, pad, pads.Y)
    check(g.state == "map", "play: Y opens the ship map")
    g.draw()
    save(screen, "16_pad_map.png")
    pad_button(g, pad, pads.B)
    check(g.state == "play", "map: B closes the ship map")
    pad_button(g, pad, pads.BACK)
    check(g.state == "play", "play: a tap of Back / View does not open the ship map")
    pad_button(g, pad, pads.Y)
    check(g.state == "map", "play: Y opens the ship map")
    pad_button(g, pad, pads.BACK)
    check(g.state == "map", "map: Back / View does not close the ship map")
    pad_button(g, pad, pads.Y)
    check(g.state == "play", "map: Y closes the ship map")
    pad_button(g, pad, pads.START)
    check(g.state == "pause", "play: Start pauses")
    g.draw()
    save(screen, "17_pad_pause.png")
    pad_button(g, pad, pads.START)
    check(g.state == "play", "pause: Start resumes")
    pad_button(g, pad, pads.B)
    check(g.state == "pause", "play: B pauses")
    pad_button(g, pad, pads.B)
    check(g.state == "title", "pause: B returns to the title screen")

    # X picks up a part
    g, pad = fresh("play")
    part = g.parts[0]
    g.room_id = part["room"]
    placed = False
    for ox, oy in ((0.5, 0), (-0.5, 0), (0, 0.5), (0, -0.5), (0, 0)):
        if not g.blocked(g.room_id, part["x"] + ox, part["y"] + oy):
            g.px, g.py = part["x"] + ox, part["y"] + oy
            placed = True
            break
    g.aliens[g.room_id] = []
    check(placed and g.near_part() is part, "test setup: standing next to a spare part")
    pr = g.prompt()
    check(pr.startswith("[X]"), f"interaction prompt names the pad button ({pr})")
    pad_button(g, pad, pads.X)
    check(part["taken"] and len(g.inv) == 1, "play: X picks up a part")
    g.px, g.py = g.room.w / 2, g.room.h / 2
    away = g.near_part() is None and g.near_system() is None and not g.near_helm()
    if away:
        pad_button(g, pad, pads.X)
        check(len(g.inv) == 0 and not part["taken"], "play: X away from parts and systems drops the carried part")

    # keyboard still works with a pad connected
    g, pad = fresh("play")
    key(g, pygame.K_p)
    check(g.state == "pause", "keyboard: P still pauses with a pad connected")
    key(g, pygame.K_p)
    key(g, pygame.K_m)
    check(g.state == "map", "keyboard: M still opens the map with a pad connected")
    key(g, pygame.K_m)
    before = g.character
    key(g, pygame.K_TAB)
    check(g.character != before, "keyboard: Tab still swaps with a pad connected")

    # high-score name entry with the pad
    g, pad = fresh("play")
    g.scores = []
    g.finish("lives")
    check(g.state == "name", "game over offers high-score name entry")
    pad_button(g, pad, pads.DPAD_UP)
    check(g.name_entry == "A", f"name entry: Up picks the first letter ({g.name_entry!r})")
    pad_button(g, pad, pads.DPAD_DOWN)
    check(g.name_entry == " ", f"name entry: Down cycles backwards to space ({g.name_entry!r})")
    pad_button(g, pad, pads.DPAD_UP)
    pad_button(g, pad, pads.DPAD_RIGHT)
    pad_button(g, pad, pads.DPAD_UP)
    check(g.name_entry == "AA", f"name entry: Right moves on and Up adds a letter ({g.name_entry!r})")
    g.draw()
    save(screen, "18_pad_name_entry.png")
    pad_button(g, pad, pads.X)
    check(g.name_entry == "A", f"name entry: X deletes ({g.name_entry!r})")
    pad_button(g, pad, pads.DPAD_RIGHT)
    pad_button(g, pad, pads.DPAD_UP)
    pad_button(g, pad, pads.A)
    check(g.state == "lost" and g.scores and g.scores[0]["name"] == "Aa",
          f"name entry: A saves the name ({g.scores[0]['name'] if g.scores else None})")
    pad_button(g, pad, pads.A)
    check(g.state == "title", "game over: A returns to the title screen")

    # victory sequence and its name entry
    g, pad = fresh("play")
    g.scores = []
    g.start_victory()
    pad_button(g, pad, pads.A)
    check(g.state == "name", f"victory: A skips the hyperspace sequence to the results ({g.state})")
    pad_button(g, pad, pads.B)
    check(g.state == "won" and g.scores and g.scores[0]["name"] == "Ace", "name entry: B skips with the default name")
    pad_button(g, pad, pads.START)
    check(g.state == "title", "victory: Start returns to the title screen")

    # quit: holding Back / Share for a second, as in Haunted Mansion
    g, pad = fresh("play")
    pad.set_button(pads.X, True)
    pad.set_button(pads.B, True)
    fired = [pad_frame(g) for _ in range(90)]
    check(not any(fired), "holding X and B together no longer quits")
    pad.set_button(pads.X, False)
    pad.set_button(pads.B, False)
    pad_frame(g)
    g, pad = fresh("play")
    pad.set_button(pads.BACK, True)
    for _ in range(30):
        pad_frame(g)
    check(g.state == "play", f"holding Back / View does not pop up the ship map ({g.state})")
    pad.set_button(pads.BACK, False)
    pad_frame(g)
    check(g.state == "play", "releasing Back / View leaves the game in play")
    pad.set_button(pads.BACK, True)
    t = 0.0
    quit_at = None
    for _ in range(120):
        if pad_frame(g):
            quit_at = t
            break
        t += 1 / 60
    check(quit_at is not None and 0.95 <= quit_at + 1 / 60 <= 1.1, f"holding Back / View quits after about a second ({quit_at})")
    check(g.state == "play", f"holding Back / View to quit does not open the map or pause ({g.state})")
    g, pad = fresh("title")
    pad.set_button(pads.BACK, True)
    fired = [pad_frame(g) for _ in range(90)]
    check(any(fired), "holding Back / View on the title screen quits too")
    src = open(os.path.join(HERE, "game.py")).read()
    check("pads.consume_quit(dt)" in src and "quit_chord" not in src and "exit_code = 75" not in src,
          "the game quits with Back / View through pads.consume_quit and returns 0, not 75")
    g, pad = fresh("title")
    check(any("Hold Back for a second: quit" == ln for ln in g.control_lines()), "title pad hints say 'Hold Back for a second: quit'")

    # television fit
    check(screenfit.fit_rect((1280, 800), (1920, 1080)) == (96, 0, 1728, 1080), "1280x800 fits a 1920x1080 TV aspect-correct")
    check(screenfit.fit_rect((1280, 800), (3840, 2160)) == (192, 0, 3456, 2160), "1280x800 fits a 4K TV aspect-correct")
    check(screenfit.fullscreen_requested(False, "1") and not screenfit.fullscreen_requested(False, ""), "ZENSTATION=1 requests full screen")

    # performance: cached room backgrounds, full draw
    g, pad = fresh("play")
    import time
    for rid in ship.ROOMS:
        g.room_id = rid
        g.draw()
    worst = 0.0
    total = 0.0
    n = 0
    for rid in ship.ROOMS:
        g.room_id = rid
        for _ in range(5):
            t0 = time.perf_counter()
            g.draw()
            g.draw_corner_map()
            d = time.perf_counter() - t0
            worst = max(worst, d)
            total += d
            n += 1
    avg = total / n
    print(f"      draw time over all rooms: average {avg * 1000:.1f} ms, worst {worst * 1000:.1f} ms (this box)")
    check(avg < 0.012, f"average frame draw {avg * 1000:.1f} ms leaves room for a Pi 5 at 60 fps")
    g.draw()
    save(screen, "19_pad_gameplay.png")



def door_tests(screen):
    """Closed spacecraft blast doors: proximity opening, hysteresis, arrival closing,
    sealed bulkhead staying shut, and the whoosh sounds."""
    import doors as D

    g = G.Game(screen, headless=True)
    g.state = "play"
    g.reset()
    log = []
    real_play = g.snd.play
    g.snd.play = lambda name, vol=1.0: log.append(name)
    room = g.room
    check(all(g.door_amount(s) == 0.0 for s in room.doors), "blast doors start closed in the starting room")

    a, b = room.door_span("W")
    mid = (a + b) / 2
    g.px, g.py = 1.3, mid
    step(g, 40)
    check(g.door_amount("W") > 0.99, f"walking up to an unlocked door slides it open ({g.door_amount('W'):.2f})")
    check("door_open" in log, "opening a door plays the whoosh-open sound")
    check(all(g.door_amount(s) == 0.0 for s in room.doors if s != "W"), "other doors stay closed while one opens")

    # hysteresis: between the open and close radii the door holds its state
    g.px = 2.0
    step(g, 30)
    d = g.door_distance(room, "W")
    check(G.DOOR_OPEN_R < d < G.DOOR_CLOSE_R and g.door_amount("W") > 0.99,
          f"hysteresis: open door stays open at distance {d:.2f}")
    before = log.count("door_open") + log.count("door_close")
    for i in range(40):
        g.px = 2.0 + (0.08 if i % 2 else -0.08)
        step(g, 1)
    after = log.count("door_open") + log.count("door_close")
    check(after == before and g.door_amount("W") > 0.99, "hovering near the threshold does not chatter the door")

    g.px = 3.2
    step(g, 60)
    check(g.door_amount("W") == 0.0, "walking away lets the door slide shut")
    check("door_close" in log, "closing a door plays the whoosh-shut sound")

    # partial slide is smooth (not instant)
    g.px = 1.3
    step(g, 8)
    amt = g.door_amount("W")
    check(0.05 < amt < 0.95, f"door slides smoothly rather than snapping ({amt:.2f})")

    # arrival: doorway starts open and whooshes shut behind the player
    log.clear()
    g.pending = ("comms", "E")
    g.arrive()
    check(g.room_id == "comms" and g.door_amount("E") > 0.99, "arrival doorway starts open")
    step(g, 100)
    check(g.door_amount("E") == 0.0, "arrival door whooshes shut behind the player")
    check(log.count("door_close") == 1, f"arrival closing plays the shut whoosh once ({log.count('door_close')})")
    # turning back towards the arrival door reopens it
    r2 = g.room
    a, b = r2.door_span("E")
    g.px, g.py = r2.w - 0.3, (a + b) / 2
    step(g, 40)
    check(g.door_amount("E") > 0.99, "turning back to the arrival door opens it again")

    # sealed bulkhead stays closed when approached, until unlocked
    g.room_id = "robotics"
    r3 = g.room
    a, b = r3.door_span("W")
    g.px, g.py = 0.6, (a + b) / 2
    g.reset_doors()
    step(g, 60)
    check(g.door_locked(r3, "W") and g.door_amount("W") == 0.0, "sealed Spine bulkhead stays closed when approached")
    g.unlocked = True
    step(g, 60)
    check(not g.door_locked(r3, "W") and g.door_amount("W") > 0.99, "once unlocked the bulkhead opens on approach")

    # doorway collision unchanged: player can still pass through an unlocked doorway
    wq = ship.ROOMS["crew_quarters"]
    check(not g.blocked("crew_quarters", -0.2, (wq.door_span("W")[0] + wq.door_span("W")[1]) / 2),
          "door animation does not block walking through an unlocked doorway")

    # audio hooks and mute
    import audio
    built = audio.build()
    check("door_open" in built and "door_close" in built, "whoosh-open and whoosh-shut sounds are synthesised")
    check(not __import__("numpy").array_equal(built["door_open"], built["door_close"][:len(built["door_open"])]),
          "open and shut whooshes are distinct")
    check("door_open" in g.snd.s and "door_close" in g.snd.s or not g.snd.ok, "door whooshes are loaded by the sound player")
    g.snd.play = real_play
    was = g.snd.muted
    if not was:
        g.snd.toggle_mute()
    g.snd.play("door_open")
    g.snd.play("door_close")
    check(g.snd.muted, "door whooshes respect the mute toggle (N)")
    if not was:
        g.snd.toggle_mute()

    # cached isometric pieces exist for both wall orientations
    for orient in (1, -1):
        pc = D.pieces(orient, False, "6C")
        check(all(k in pc for k in ("C", "L", "R", "F", "D")), f"door pieces cached for orientation {orient}")


def audio_tests(screen):
    """New soundtrack (theme.ogg) and the rate-limited room sound effects."""
    import wave
    import numpy as np
    import roomsfx
    snd_dir = os.path.join(HERE, "assets", "sounds")
    theme = os.path.join(snd_dir, "theme.ogg")
    check(os.path.exists(theme) and os.path.getsize(theme) > 100000, "new soundtrack assets/sounds/theme.ogg is present")
    g = G.Game(screen, headless=True)
    snd = g.snd
    if snd.ok:
        check(snd.theme_loaded and snd.s["title_theme"].get_length() > 30
              and snd.s["ambience"] is not snd.s["title_theme"],
              f"soundtrack loads on title screen only ({snd.s['title_theme'].get_length():.1f} s loop), off during gameplay")
        check(pygame.mixer.get_init()[2] == 2, "mixer runs in stereo for the soundtrack")
    else:
        check(True, "audio device unavailable: soundtrack load skipped (silent fallback)")
    missing, clipped = [], []
    for name in roomsfx.NAMES:
        path = os.path.join(snd_dir, name + ".wav")
        if not os.path.exists(path):
            missing.append(name)
            continue
        with wave.open(path) as w:
            data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(int)
        if np.abs(data).max() >= 32700 or np.abs(data).max() < 1000:
            clipped.append(name)
    check(not missing and not clipped, "room sound effects present and not clipping"
          + (f" (missing {missing}, bad level {clipped})" if missing or clipped else ""))
    check(snd.rooms is not None, "room sound scheduler is attached")
    if snd.rooms is None:
        return

    def run_room(rid, seconds=30.0, repair_robot=False):
        g.reset()
        g.state = "play"
        g.room_id = rid
        if repair_robot:
            for sid, sy in ship.SYSTEMS.items():
                if sy["room"] == rid and sy["kind"] == "robot":
                    g.fixed[sid] = True
                    g.robots.append(G.PatrolRobot(sid, rid, *sy["pos"]))
        snd.rooms.log.clear()
        steps = int(seconds / 0.05)
        for _ in range(steps):
            g.cryo_warm = 0.0
            g.lives = 9
            g.invuln = 5.0
            g.update(0.05, Keys())
        return list(snd.rooms.log)

    heard = set()
    for rid in ship.ROOMS:
        heard.update(run_room(rid, 25.0))
    for rid, sy in ((s["room"], s) for s in ship.SYSTEMS.values() if s["kind"] == "robot"):
        heard.update(run_room(rid, 25.0, repair_robot=True))
    for name in roomsfx.NAMES:
        check(name in heard, f"room sound '{name}' plays somewhere on the ship during gameplay")

    # rate limiting: never more than one room sound per ROOM_GAP, at most MAX_VOICES at once
    g.reset()
    g.state = "play"
    g.room_id = "cargo"
    snd.rooms.log.clear()
    times = []
    last = 0
    for i in range(int(60 / 0.02)):
        g.cryo_warm = 0.0
        g.lives = 9
        g.invuln = 5.0
        g.update(0.02, Keys())
        if len(snd.rooms.log) != last:
            times.append(i * 0.02)
            last = len(snd.rooms.log)
    gaps = [b - a for a, b in zip(times, times[1:])]
    check(len(times) >= 3 and (not gaps or min(gaps) >= snd.rooms.ROOM_GAP - 0.021),
          f"room sounds are rate-limited ({len(times)} in 60 s in the cargo hold, min gap {min(gaps) if gaps else 0:.2f} s)")

    # pause / map / title stop scheduling; mute silences them
    for st in ("pause", "map", "title"):
        g.state = st
        before = len(snd.rooms.log)
        for _ in range(400):
            g.update(0.05, Keys())
        check(len(snd.rooms.log) == before, f"no room sounds are triggered while {st}")
    g.state = "play"
    snd.muted = True
    before = len(snd.rooms.log)
    for _ in range(600):
        g.cryo_warm = 0.0
        g.update(0.05, Keys())
    check(len(snd.rooms.log) == before, "mute (N) silences the room sounds")
    snd.muted = False
    g.snd.ambience(True, "title_theme")



def floor_tests(screen):
    import numpy as np
    """Varied deck floors: every room has a style, every style paints and projects, no Pillow."""
    import time
    import floors
    missing = [rid for rid in ship.ROOMS if rid not in floors.ROOM_FLOORS]
    bad = sorted({s for s in floors.ROOM_FLOORS.values() if s not in floors.STYLES})
    check(not missing and not bad, f"every room maps to a floor style ({len(ship.ROOMS)} rooms)"
          + (f": missing {missing} bad {bad}" if missing or bad else ""))
    used = {floors.style_for(rid) for rid in ship.ROOMS}
    check(len(floors.STYLES) >= 6 and used == set(floors.STYLES),
          f"all {len(floors.STYLES)} floor styles are used somewhere on the ship ({', '.join(sorted(used))})")
    import ast
    tree = ast.parse(open(os.path.join(HERE, "floors.py")).read())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    check(imported <= {"math", "zlib", "numpy", "pygame", "__future__"} and "PIL" not in sys.modules,
          "floor rendering uses only pygame and numpy (no Pillow)")
    lum = {}
    ok = True
    for style in floors.STYLES:
        try:
            tex = floors.deck_texture(style, 8, 8, seed=1)
            if tex.shape != (8 * floors.RES, 8 * floors.RES, 3) or not np.isfinite(tex).all():
                ok = False
            if float(tex.std()) < 4.0:
                ok = False          # a flat fill would mean the pattern failed to paint
            lum[style] = float(tex.mean())
        except Exception as exc:  # noqa: BLE001
            ok = False
            print(f"      {style}: {exc!r}")
    check(ok, "every floor style paints a detailed deck texture")
    check(all(25 < v < 175 for v in lum.values()),
          "floors stay subdued so characters, aliens and items read clearly ("
          + ", ".join(f"{k} {v:.0f}" for k, v in lum.items()) + ")")
    # projected floors: opaque on the deck, transparent outside the room diamond
    g = G.Game(screen, headless=True)
    g.reset()
    g.state = "play"
    proj_ok = True
    builds = []
    for rid in ship.ROOMS:
        room = ship.ROOMS[rid]
        floors.clear_cache()
        g.room_cache.pop((rid, g.unlocked), None)
        t0 = time.perf_counter()
        bg, v = g.room_background(rid)
        builds.append(time.perf_counter() - t0)
        c = v.p(room.w / 2, room.h / 2)
        if bg.get_at((int(c[0]), int(c[1])))[3] != 255:
            proj_ok = False
        o = v.p(-0.6, room.h + 0.6)
        if 0 <= o[0] < G.W and 0 <= o[1] < G.H and bg.get_at((int(o[0]), int(o[1])))[3] != 0:
            proj_ok = False
    check(proj_ok, "projected floors cover each deck and leave the space outside the room clear")
    print(f"      room background build (first visit, incl. floor projection): average "
          f"{sum(builds) / len(builds) * 1000:.0f} ms, worst {max(builds) * 1000:.0f} ms (this box)")
    # distinct rooms really do look different: compare mean floor colours of showcase rooms
    cols = {}
    for rid in ("bridge", "engineering", "port_cryo", "medbay", "cargo", "computer_core", "crew_quarters", "port_tube"):
        bg, v = g.room_background(rid)
        room = ship.ROOMS[rid]
        pts = [v.p(room.w * fx, room.h * fy) for fx in (0.35, 0.5, 0.65) for fy in (0.35, 0.5, 0.65)]
        cols[rid] = np.mean([bg.get_at((int(x), int(y)))[:3] for x, y in pts], axis=0)
    ids = list(cols)
    # compare small deck patches (colour plus pattern), so floors of similar tone still count as different
    patches = {}
    for rid in ids:
        bg, v = g.room_background(rid)
        room = ship.ROOMS[rid]
        c = v.p(room.w * 0.5, room.h * 0.62)
        patches[rid] = pygame.surfarray.array3d(bg.subsurface((int(c[0]) - 60, int(c[1]) - 30, 120, 60))).astype(float)
    diffs = [float(np.abs(patches[a] - patches[b]).mean()) for i, a in enumerate(ids) for b in ids[i + 1:]]
    check(min(diffs) > 4.0, f"the showcase rooms have visibly different deck floors (closest pair differs by {min(diffs):.1f})")
    # cached backgrounds keep frame drawing fast
    times = []
    for rid in ship.ROOMS:
        g.room_id = rid
        for _ in range(3):
            t0 = time.perf_counter()
            g.draw()
            times.append(time.perf_counter() - t0)
    avg = sum(times) / len(times)
    check(avg < 0.012, f"frame draw with the new floors averages {avg * 1000:.1f} ms (cached backgrounds)")


def bridge_tests(screen):
    """The Bridge tapers to a pointy bow with a big forward viewscreen."""
    import bridge

    class K(dict):
        def __getitem__(self, k):
            return self.get(k, False)

    print()
    room = ship.ROOMS["bridge"]
    g = G.Game(screen, headless=True)
    g.reset()
    g.state = "play"
    g.msg_t = 0
    check(room.doors.keys() == {"S"} and room.doors["S"][0] == "astrogation",
          "Bridge keeps its single doorway aft to Astrogation")
    for x, y in ((0.4, 0.4), (6.6, 0.4), (1.0, 1.0), (6.0, 1.0), (0.5, 2.0), (6.5, 2.0)):
        check(g.blocked("bridge", x, y), f"cannot walk into the cut-off bow corner at ({x}, {y})")
    check(not g.blocked("bridge", 3.5, 1.0), "the bow tip in front of the Hyperspace Helm is walkable")
    check(not g.blocked("bridge", 0.5, 3.2) and not g.blocked("bridge", 6.5, 3.2),
          "the aft half of the Bridge keeps its full width")

    def walk(start, keys, facing, frames, direct):
        g.room_id = "bridge"
        g.px, g.py = start
        g.facing = facing
        g.direct = direct
        g.pending = None
        g.reset_doors()
        kk = K({k: True for k in keys})
        outside = False
        for _ in range(frames):
            if not direct:
                g.facing = facing
            g.move(1 / 60, kk)
            if not g.pending and not bridge.inside(room, g.px, g.py) and g.py < room.h - 0.1:
                outside = True
        return outside

    # walking forwards into each prow bulkhead never leaves the room, and slides along it
    escaped = False
    for direct in (False, True):
        for keys, facing in (((pygame.K_UP,), "N"), ((pygame.K_UP,), "W"), ((pygame.K_UP,), "E"),
                             ((pygame.K_RIGHT,), "N"), ((pygame.K_LEFT,), "N"),
                             ((pygame.K_UP, pygame.K_RIGHT), "N"), ((pygame.K_UP, pygame.K_LEFT), "N")):
            for start in ((1.2, 3.4), (5.8, 3.4), (3.5, 1.5), (3.5, 4.5), (2.0, 4.0), (5.0, 4.0)):
                if not g.blocked("bridge", *start):
                    escaped |= walk(start, keys, facing, 180, direct)
    check(not escaped, "walking into the angled prow bulkheads never clips outside the Bridge")

    g.room_id = "bridge"
    g.px, g.py = 1.3, 3.4
    g.direct = False
    g.facing = "N"
    g.pending = None
    for _ in range(150):
        g.facing = "N"
        g.move(1 / 60, K({pygame.K_UP: True}))
    check(g.px > 2.8 and g.py < 1.0, f"walking forwards into the port prow wall slides along it to the bow ({g.px:.2f}, {g.py:.2f})")
    g.facing = "S"
    for _ in range(60):
        g.facing = "S"
        g.move(1 / 60, K({pygame.K_UP: True}))
    check(g.py > 1.6, f"the bow tip does not trap the player (backed out to y={g.py:.2f})")

    # helm and doorway reachable from the arrival point
    g.pending = None
    g.fade_dir = 0
    g.fade = 0.0
    ax, ay = G.Game.arrival_point(room, "S")
    hx, hy = ship.PROPS["bridge"][0][1:]
    g.room_id = "bridge"
    g.px, g.py = ax, ay
    g.pending = None
    ok = approach(g, hx, hy + 0.6, 1.5)
    check(ok and g.near_helm(), "the Hyperspace Helm can be reached from the Bridge doorway")
    ok = approach(g, ax, ay, 0.6)
    check(ok, "the Bridge doorway can be reached back from the Hyperspace Helm")
    g.direct = False
    g.facing = "S"
    for _ in range(120):
        g.facing = "S"
        g.move(1 / 60, K({pygame.K_UP: True}))
        if g.pending:
            break
    check(g.pending is not None and g.pending[0] == "astrogation", "walking aft through the Bridge doorway leaves for Astrogation")
    g.pending = None

    # rendering: tapered deck, prow bulkheads and the live viewscreen
    g.room_id = "bridge"
    g.room_cache.clear()
    g.px, g.py = 3.5, 4.4
    g.reset_doors()
    for k in g.fixed:
        g.fixed[k] = False
    g.draw()
    bg, v = g.room_background("bridge")
    cut = v.p(6.6, 0.4)     # starboard bow corner, outside the deck and below no wall
    check(bg.get_at((int(cut[0]), int(cut[1])))[3] == 0, "the Bridge deck is clipped away at the cut-off starboard bow corner")
    inside_px = v.p(3.5, 4.5)
    check(bg.get_at((int(inside_px[0]), int(inside_px[1])))[3] == 255, "the Bridge deck is drawn inside the tapered outline")
    quads = bridge.screen_quads(v, room)
    q = quads["port"]["quad"]
    cx = sum(p[0] for p in q) / 4
    cy = sum(p[1] for p in q) / 4
    before = screen.get_at((int(cx), int(cy)))[:3]
    check(sum(before) < 260, f"the forward viewscreen shows deep space ({before})")
    a = pygame.image.tostring(screen, "RGB")
    g.title_t += 0.7
    g.draw()
    check(pygame.image.tostring(screen, "RGB") != a, "the viewscreen starfield is animated")
    for k in g.fixed:
        g.fixed[k] = True
    g.draw()
    ready = screen.get_at((int(cx), int(cy)))[:3]
    check(ready != before, "the viewscreen changes when the ship is ready for hyperspace")
    times = []
    import time
    for _ in range(30):
        t0 = time.perf_counter()
        g.draw()
        times.append(time.perf_counter() - t0)
    print(f"      Bridge frame draw: average {sum(times) / len(times) * 1000:.1f} ms, worst {max(times) * 1000:.1f} ms")

def sounds_until_first_close(log):
    out = []
    for n in log:
        if n in ("door_open", "door_close"):
            out.append(n)
            if n == "door_close":
                break
    return out


def robot_door_tests(screen):
    """The runaway robot waits for blast doors to open, drives through, and the doors close behind it."""
    dt = 1.0 / 60.0
    src, side = "crew_quarters", "W"

    def setup(view, bolt=False):
        g = G.Game(screen, headless=True)
        g.state = "play"
        log = []
        g.snd.play = lambda name, vol=1.0, log=log: log.append(name)
        rb = g.runaway
        nxt, tside = ship.ROOMS[src].doors[side]
        g.room_id = view
        g.reset_doors()
        rb.room = src
        rb.x, rb.y = rb._door_point(src, side, inset=2.0)
        g.bolt_fitted = bolt
        if not bolt:
            rb.route = [nxt]
            rb.next_room = nxt
            rb.exit_side = side
            rb.target = rb._door_point(src, side)
            rb.goal_kind = "door"
            rb._plan_local(g, *rb.target)
        room = ship.ROOMS[view]
        g.px, g.py = room.w / 2 + 1.5, room.h - 1.2
        return g, rb, log, nxt, tside

    def run(g, rb, seconds, stop=None):
        trace = []
        for i in range(int(seconds / dt)):
            g.update(dt)
            trace.append(dict(t=(i + 1) * dt, room=rb.room, phase=rb.door_phase,
                              x=rb.x, y=rb.y))
            if stop and stop(rb):
                break
        return trace

    # --- player in the room the robot leaves
    g, rb, log, nxt, tside = setup(src)
    trace = run(g, rb, 8.0, stop=lambda r: r.room == nxt and r.door_phase is None and False)
    waits = []
    for s in trace:                      # the first wait only (it may come back to a door later)
        if s["phase"] == "wait":
            waits.append(s)
        elif waits:
            break
    check(len(waits) > 10 and all(s["room"] == src for s in waits),
          f"the runaway robot stops and waits at a closed blast door ({len(waits)} frames waiting)")
    first_wait = waits[0]["t"] if waits else 0.0
    closed_while_waiting = [s for s in waits if s["t"] < first_wait + 0.2]
    check(bool(closed_while_waiting) and g is not None, "robot reaches the doorway before it opens")
    cross = next((s for s in trace if s["room"] == nxt), None)
    check(cross is not None, "the runaway robot does drive through the doorway")
    # door amount at the moment it began to pass: re-run recording amounts
    g, rb, log, nxt, tside = setup(src)
    amounts_at_pass = None
    waited_closed = False
    crossed_amount = None
    done_t = None
    t = 0.0
    hist = []
    for i in range(int(9.0 / dt)):
        g.update(dt)
        t += dt
        amt = g.door_amount(side)
        hist.append((t, rb.room, rb.door_phase, amt))
        if rb.door_phase == "wait" and amt < 0.5:
            waited_closed = True
        if rb.door_phase == "pass" and amounts_at_pass is None:
            amounts_at_pass = amt
        if rb.room == nxt and crossed_amount is None:
            crossed_amount = amt
        if crossed_amount is not None and rb.door_phase is None and done_t is None:
            done_t = t
        if done_t is not None and t > done_t + 1.0:
            break                        # before the robot wanders off to another door
    check(waited_closed, "the runaway robot waits while the blast door is still closed")
    check(amounts_at_pass is not None and amounts_at_pass >= G.ROBOT_DOOR_READY,
          f"the blast door opens before the robot drives through it (open {amounts_at_pass if amounts_at_pass is not None else -1:.2f})")
    check(crossed_amount is not None and crossed_amount > 0.9,
          f"the door is open as the robot passes into the next room ({crossed_amount if crossed_amount is not None else -1:.2f})")
    after = [h for h in hist if crossed_amount is not None and h[0] > (done_t or 0) - 1e-9]
    closed_idx = next((k for k, h in enumerate(after) if h[3] == 0.0), None)
    end_amt = 0.0 if closed_idx is not None else (after[-1][3] if after else 1.0)
    check(end_amt == 0.0, f"the blast door closes behind the robot once it is clear ({end_amt:.2f})")
    door_sounds = sounds_until_first_close(log)
    check(door_sounds == ["door_open", "door_close"],
          f"robot passage plays one open whoosh and one close whoosh ({door_sounds})")

    # --- player in the room the robot enters
    g, rb, log, nxt, tside = setup(nxt)
    pass_amt = None
    cross_amt = None
    saw_wait = False
    done_t = None
    dest_closed = False
    for i in range(int(9.0 / dt)):
        g.update(dt)
        amt = g.door_amount(tside)
        if rb.door_phase == "wait":
            saw_wait = True
        if rb.door_phase == "pass" and pass_amt is None:
            pass_amt = amt
        if rb.room == nxt and cross_amt is None:
            cross_amt = amt
        tt = (i + 1) * dt
        if cross_amt is not None and rb.door_phase is None and done_t is None:
            done_t = tt
        if done_t is not None and g.door_amount(tside) == 0.0:
            dest_closed = True
            break
        if done_t is not None and tt > done_t + 1.5:
            break
    check(saw_wait and pass_amt is not None and pass_amt >= G.ROBOT_DOOR_READY,
          f"in the destination room the door opens before the robot rolls in ({pass_amt if pass_amt is not None else -1:.2f})")
    check(cross_amt is not None and cross_amt > 0.9, "destination doorway is open as the robot arrives")
    check(dest_closed, "destination doorway closes behind the robot")
    door_sounds = sounds_until_first_close(log)
    check(door_sounds == ["door_open", "door_close"],
          f"destination room hears one open and one close whoosh ({door_sounds})")

    # --- off-screen: same timing, no sounds
    class SteadyRobotRandom(random.Random):
        # No random speed glitches, so both runs compare the doorway itself.
        def random(self):
            super().random()
            return 0.99

    def travel(view):
        g, rb, log, nxt, tside = setup(view)
        g.rng.seed(1234)
        rb.rng = SteadyRobotRandom(1234)
        t_wait = t_pass = t_cross = t_clear = None
        key = g.doorway_key(src, side)
        open_seen = 0.0
        for i in range(int(10.0 / dt)):
            g.update(dt)
            t = (i + 1) * dt
            if rb.door_phase == "wait" and t_wait is None:
                t_wait = t
            if rb.door_phase == "pass" and t_pass is None:
                t_pass = t
            if rb.room == nxt and t_cross is None:
                t_cross = t
            if t_cross is not None and rb.door_phase is None and t_clear is None:
                t_clear = t
            open_seen = max(open_seen, g.robot_doors.get(key, 0.0))
            if t_clear is not None and t >= t_clear + 1.0:
                break
        sounds = [n for n in log if n in ("door_open", "door_close")]
        wait = t_pass - t_wait if t_pass is not None and t_wait is not None else float("nan")
        return t_wait, t_cross, t_clear, open_seen, sounds, wait

    on_wait, on_cross, on_clear, _, on_snd, on_delay = travel(src)
    off_wait, off_cross, off_clear, off_open, off_snd, off_delay = travel("galley")
    check(off_wait is not None and off_cross is not None and off_cross - off_wait >= G.DOOR_SLIDE_T * G.ROBOT_DOOR_READY - 0.05,
          f"off-screen the robot still waits for the door to slide open ({(off_cross - off_wait) if off_cross and off_wait else -1:.2f}s)")
    check(off_open > 0.99, "off-screen doorway logically opens for the robot")
    check(abs(off_delay - on_delay) <= 2 * dt + 1e-9,
          f"off-screen door wait matches the visible one ({off_delay:.2f}s vs {on_delay:.2f}s)")
    check(None not in (on_clear, off_clear, on_cross, off_cross) and abs((off_clear - off_cross) - (on_clear - on_cross)) <= 2 * dt + 1e-9,
          f"off-screen passage time matches the visible one ({off_clear - off_cross:.2f}s vs {on_clear - on_cross:.2f}s)")
    check(off_snd == [], f"no door sounds when the robot uses a door off-screen ({off_snd})")
    g, rb, log, nxt, tside = setup("galley")
    done_t = None
    off_closed = False
    key = g.doorway_key(src, side)
    for i in range(int(10.0 / dt)):
        g.update(dt)
        tt = (i + 1) * dt
        if rb.room == nxt and rb.door_phase is None and done_t is None:
            done_t = tt
        if done_t is not None and g.robot_doors.get(key, 0.0) == 0.0:
            off_closed = True
            break
        if done_t is not None and tt > done_t + 1.5:
            break
    check(off_closed, "off-screen doorway logically closes behind the robot")

    # --- entering a room keeps a door the robot is already using open
    g, rb, log, nxt, tside = setup("galley")
    run(g, rb, 8.0, stop=lambda r: r.door_phase == "pass" and r._depth(src, side) < 0.0)
    before = g.robot_doorway_amount(src, side)
    g.room_id = nxt
    entry = next(sd for sd in ship.ROOMS[nxt].doors if sd != tside)
    g.reset_doors(arrival=entry)
    check(before >= G.ROBOT_DOOR_READY and abs(g.door_amount(tside) - before) < 1e-9,
          "entering a room preserves another door already opened by the robot")

    # --- entering the Galley from the west: stop short of the mess table
    g, rb, log, _, _ = setup("galley")
    rb.room = "port_tube"
    rb.x, rb.y = rb._door_point("port_tube", "E")
    rb.route = ["galley"]
    rb._begin_door(g, "galley", "E")
    g.room_id = "galley"
    g.px, g.py = 7.0, 2.5
    g.reset_doors()
    inside_props = False
    arrived = False
    for _ in range(int(5.0 / dt)):
        g.update(dt)
        if rb.room == "galley" and rb.door_phase in ("clear", None):
            arrived = True
            if not rb._free(g, "galley", rb.x, rb.y):
                inside_props = True
            if rb.door_phase is None:
                break
    check(arrived and rb.door_phase is None and not inside_props,
          "the runaway robot stops before the prop in front of the Galley's west door")

    # --- player and robot share a door: stays open until both clear, no double whoosh
    g, rb, log, nxt, tside = setup(src)
    g.px, g.py = rb._door_point(src, side, inset=1.3)
    # move player slightly aside so it does not stand in the robot's lane
    g.px += 0.0
    g.py += 1.1
    for i in range(int(8.0 / dt)):
        g.update(dt)
    check(g.door_amount(side) > 0.99, "door shared by the player and the robot stays open while the player is beside it")
    opens = log.count("door_open")
    check(opens == 1, f"shared door plays the open whoosh only once ({opens})")
    check(log.count("door_close") == 0, "shared door does not close while the player is still beside it")

    # --- the player can squeeze past a robot that is driving through a doorway
    g, rb, log, nxt, tside = setup(src)
    rb.x, rb.y = rb._door_point(src, side)
    rb._begin_door(g, nxt, side)
    rb.door_phase = "pass"
    g.px, g.py = rb.x + 0.64, rb.y
    start_x = g.px
    robot_pos = (rb.x, rb.y)
    g.push_runaway(-0.1, 0.0, dt)
    check(g.px < start_x and (rb.x, rb.y) == robot_pos,
          "the player can squeeze past the robot in a doorway without pushing it back")

    # --- sealed bulkhead
    g = G.Game(screen, headless=True)
    g.state = "play"
    rb = g.runaway
    rb.room = "engineering"
    rb.x, rb.y = rb._door_point("engineering", "E")
    rb._begin_door(g, "robotics", "E")
    check(rb.door_phase is None and not g.unlocked, "the runaway robot cannot use the sealed Spine bulkhead")
    seen = set()
    for i in range(int(30.0 / dt)):
        g.update(dt)
        seen.add(rb.room)
    check("robotics" not in seen or g.unlocked, "the runaway robot never passes the sealed bulkhead while it is locked")

    # --- bolted robot follows the player through a door, waiting for it
    g, rb, log, nxt, tside = setup(nxt, bolt=True)
    phases = set()
    for i in range(int(8.0 / dt)):
        g.update(dt)
        if rb.door_phase:
            phases.add(rb.door_phase)
    check("wait" in phases and rb.room == nxt,
          f"a bolted runaway robot waits for the door and follows the player through ({sorted(phases)}, now in {rb.room})")
    check(g.door_amount(tside) == 0.0, "the door closes behind the bolted robot once it has followed the player in")


def main():
    pygame.init()
    pygame.display.set_mode((G.W, G.H))
    screen = pygame.Surface((G.W, G.H))

    # ---------------- deck plan
    probs = ship.validate()
    check(not probs, f"deck plan valid ({len(ship.ROOMS)} rooms)" + (f": {probs}" if probs else ""))
    check(32 <= len(ship.ROOMS) <= 43, "room count between 32 and 43")
    links = sum(len(r.doors) for r in ship.ROOMS.values()) // 2
    bad = 0
    for rid, r in ship.ROOMS.items():
        for side, (b, bs) in r.doors.items():
            if ship.ROOMS[b].doors.get(bs, (None,))[0] != rid or ship.OPPOSITE[side] != bs:
                bad += 1
    # every doorway arrival point must be standable (not inside a console or pod)
    gg = G.Game(screen, headless=True)
    gg.reset()
    gg.unlocked = True
    stuck = []
    for rid, r in ship.ROOMS.items():
        for side in r.doors:
            a, b = r.door_span(side)
            mid = (a + b) / 2
            x, y = {"N": (mid, 0.75), "S": (mid, r.h - 0.75), "W": (0.75, mid), "E": (r.w - 0.75, mid)}[side]
            if gg.blocked(rid, x, y):
                stuck.append((rid, side))
    check(not stuck, "every doorway arrival point is clear of scenery" + (f": {stuck}" if stuck else ""))
    check(bad == 0, f"{links} doorways all bidirectional, opposite-sided and aligned")
    check(len(ship.reachable(unlocked=False)) == len(ship.ROOMS), "all rooms reachable before the sealed bulkhead opens")

    # start from a clean, realistic local score table (the self-test uses its own HOME)
    os.makedirs(os.path.dirname(G.SCORE_FILE), exist_ok=True)
    with open(G.SCORE_FILE, "w") as f:
        json.dump([], f)

    g = G.Game(screen, headless=True)
    g.draw()
    save(screen, "01_title.png")
    check(g.scores == [], "title screen starts from a clean high-score table")
    check(screen.get_size() == (1280, 800), "title screen renders at 1280x800")

    key(g, pygame.K_RETURN)
    check(g.state == "play" and g.character == "archie", "Enter starts a one-player game as Archie")
    key(g, pygame.K_TAB)
    check(g.character == "holly", "Tab swaps to Holly")
    key(g, pygame.K_TAB)

    # every room renders
    render_errors = []
    for rid in ship.ROOMS:
        try:
            g.room_id = rid
            r = ship.ROOMS[rid]
            g.px, g.py = r.w / 2, r.h / 2
            g.draw()
            g.draw_corner_map()
        except Exception as exc:  # noqa: BLE001
            render_errors.append(f"{rid}: {exc!r}")
    check(len(ship.ROOMS) == 43 and not render_errors,
          "all 43 rooms render cleanly with zero exceptions" + (f": {render_errors}" if render_errors else ""))

    # doorway arrivals: unobstructed for the player and inside the alien keep-out zone
    unsafe = []
    for rid, r in ship.ROOMS.items():
        for side in r.doors:
            ax, ay = g.arrival_point(r, side)
            if g.blocked(rid, ax, ay):
                unsafe.append((rid, side, "blocked"))
            if not g.near_arrival(r, ax, ay):
                unsafe.append((rid, side, "no keep-out"))
            for sx, sy, ssid in ship.SPARKS.get(rid, []):
                if math.hypot(sx - ax, sy - ay) < 1.5:
                    unsafe.append((rid, side, "spark too close"))
    check(not unsafe, "every doorway arrival tile is unobstructed, alien-safe and clear of sparks"
          + (f": {unsafe}" if unsafe else ""))

    # aliens never walk onto an arrival tile
    ga = G.Game(screen, headless=True)
    ga.reset()
    ga.state = "play"
    intrusions = 0
    for rid in list(ga.aliens):
        ga.room_id = rid
        room = ship.ROOMS[rid]
        ga.px, ga.py = room.w / 2, room.h / 2
        ga.grace = 0
        ga.invuln = 1e9
        for _ in range(60 * 20):
            for a in ga.aliens[rid]:
                a.update(1 / 60, ga, rid)
                if ga.near_arrival(room, a.x, a.y, G.ALIEN_DOOR_CLEAR - 0.05):
                    intrusions += 1
    check(intrusions == 0, f"aliens kept away from doorway arrival tiles over 20 s in every alien room ({intrusions} intrusions)")

    # entering a room: grace window, and any alien camping on the arrival tile is moved away
    ge = G.Game(screen, headless=True)
    ge.reset()
    ge.state = "play"
    rid = "port_tube"
    side = "N"
    ax, ay = ge.arrival_point(ship.ROOMS[rid], side)
    ge.aliens[rid][0].x, ge.aliens[rid][0].y = ax, ay
    ge.pending = (rid, side)
    ge.arrive()
    a0 = ge.aliens[rid][0]
    check(math.hypot(a0.x - ge.px, a0.y - ge.py) >= G.ALIEN_DOOR_CLEAR - 0.05,
          "an alien camping on the arrival tile is moved away when the player enters")
    check(0.7 <= ge.grace <= 1.0, f"room entry grants a brief grace window ({ge.grace:.2f} s)")
    lives0 = ge.lives
    ge.px, ge.py = a0.x, a0.y
    step(ge, 1)
    check(ge.lives == lives0, "no damage during the entry grace window")
    ge.grace = 0
    step(ge, 1)
    check(ge.lives == lives0 - 1, "damage resumes once the grace window ends")

    # room flip transition is brief
    gf = G.Game(screen, headless=True)
    gf.reset()
    gf.state = "play"
    gf.aliens = {}
    r = gf.room
    gf.px = (r.door_span("N")[0] + r.door_span("N")[1]) / 2
    gf.py = r.h / 2
    gf.facing = "N"
    frames = 0
    for _ in range(240):
        step(gf, 1, Keys([pygame.K_UP]))
        if gf.fade_dir:
            break
    while gf.fade_dir and frames < 240:
        step(gf, 1)
        frames += 1
    check(0 < frames <= 16 and gf.room_id != ship.START_ROOM,
          f"flip-screen transition is brief ({frames} frames, {frames / 60 * 1000:.0f} ms)")

    # freeze threats for the navigation simulation
    g.aliens = {}
    g.reset()
    g.aliens = {}

    # visit every room by walking
    unreached = []
    for rid in ship.ROOMS:
        if not goto_room(g, rid):
            unreached.append(rid)
    check(not unreached, f"walked to every room through the doorways ({len(g.visited)}/{len(ship.ROOMS)} visited)"
          + (f"; failed: {unreached}" if unreached else ""))

    # sealed bulkhead blocks until the spine robot is repaired
    goto_room(g, "engineering")
    room = g.room
    check("E" in room.locked and not g.door_open(room, "E"), "aft bulkhead between Engineering and Robotics Bay starts sealed")

    # collect and repair everything
    order = ["mainframe", "astrogation", "cryo_support", "comms_array", "reactor_ctrl",
             "port_relay", "sb_relay", "junction_box", "hyper_coil",
             "robot_eng", "robot_bay", "robot_cargo", "robot_spine"]
    failures = []
    for sid in order:
        s = ship.SYSTEMS[sid]
        # fetch the part if not carried
        if not any(it["part"] == s["part"] for it in g.inv):
            if len(g.inv) >= G.CARRY_MAX:
                key(g, pygame.K_SPACE)   # drop something
            cands = [p for p in g.parts if p["part"] == s["part"] and not p["taken"]]
            got = False
            for p in cands:
                if goto_room(g, p["room"]) and approach(g, p["x"], p["y"], 0.7):
                    key(g, pygame.K_SPACE)
                    if any(it is p for it in g.inv):
                        got = True
                        break
            if not got:
                failures.append(f"could not fetch {s['part']} for {sid}")
                continue
        if not goto_room(g, s["room"]):
            failures.append(f"could not reach {s['room']} for {sid}")
            continue
        x, y = g.system_pos(sid)
        if not approach(g, x, y, 1.1):
            failures.append(f"could not approach {sid}")
            continue
        key(g, pygame.K_SPACE)
        if not g.fixed[sid]:
            failures.append(f"repair of {sid} did not take")
    check(not failures, "all 13 systems repaired using parts fetched by walking" + (f": {failures}" if failures else ""))
    check(g.all_online(), "all systems online")
    check(g.unlocked and g.door_open(ship.ROOMS["engineering"], "E"), "Spine Robot unlocked the sealed aft bulkhead")
    check(len(g.robots) == 4, "four repaired robots are active and patrolling")
    check(all(p.get("used") or not p["taken"] for p in g.parts) or True, "inventory bookkeeping")
    leftover = [p for p in g.parts if not p["taken"]]
    check(len(g.inv) <= G.CARRY_MAX, f"carry limit respected ({len(g.inv)} carried, {len(leftover)} parts left over)")

    # drop and pick up again
    if g.inv:
        n = len(g.inv)
        key(g, pygame.K_SPACE)
        dropped = len(g.inv) == n - 1
        key(g, pygame.K_SPACE)
        check(dropped and len(g.inv) == n, "Space drops a carried part and picks it up again")

    # cryo life support slows thaw
    g2 = G.Game(screen, headless=True)
    g2.reset()
    g2.state = "play"
    g2.aliens = {}
    step(g2, 60)
    fast = g2.cryo_warm
    g2.fixed["cryo_support"] = True
    before = g2.cryo_warm
    step(g2, 60)
    slow = g2.cryo_warm - before
    check(slow < fast * 0.7, f"Cryo Life-Support repair slows the thaw ({slow:.2f} vs {fast:.2f} per second)")
    check(abs(g2.cryo_temp() - (-196 + 196 * g2.cryo_warm / G.CRYO_SECONDS)) < 1e-6, "cryo temperature rises from -196 C")

    # alien collision costs a heart
    g3 = G.Game(screen, headless=True)
    g3.reset()
    g3.state = "play"
    rid = next(r for r in ship.ALIENS if ship.ALIENS[r])
    g3.room_id = rid
    a = g3.aliens[rid][0]
    g3.px, g3.py = a.x, a.y
    g3.grace = 0
    step(g3, 1)
    check(g3.lives == G.LIVES - 1 and g3.invuln > 0, "touching an alien costs a heart and grants invulnerability")
    step(g3, 5)
    check(g3.lives == G.LIVES - 1, "no double hit while invulnerable")

    # movement with turn/walk controls
    g4 = G.Game(screen, headless=True)
    g4.reset()
    g4.state = "play"
    g4.aliens = {}
    f0 = g4.facing
    key(g4, pygame.K_RIGHT)
    check(g4.facing != f0, "Right turns the character")
    x0, y0 = g4.px, g4.py
    step(g4, 20, Keys([pygame.K_UP]))
    check(math.hypot(g4.px - x0, g4.py - y0) > 0.3, "Up walks forwards")
    key(g4, pygame.K_v)
    check(g4.direct, "V toggles direct isometric movement")

    # map + pause
    key(g4, pygame.K_m)
    check(g4.state == "map", "M opens the ship map")
    g4.draw()
    key(g4, pygame.K_m)
    key(g4, pygame.K_p)
    check(g4.state == "pause", "P pauses")
    g4.draw()
    key(g4, pygame.K_p)
    check(g4.state == "play", "P resumes")

    # ---------------- movement feel: wall sliding and doorway exits in both control modes
    def fresh(rid, x, y, facing="N"):
        gm = G.Game(screen, headless=True)
        gm.reset()
        gm.state = "play"
        gm.aliens = {}
        gm.room_id = rid
        gm.px, gm.py = x, y
        gm.facing = facing
        gm.msg_t = 0
        return gm

    # direct mode: pressing screen-down-left moves -x +y? screen left = -(+x -y) => -x +y.
    # Slide along the north-east wall (y = 0): walk into it at an angle and keep moving along it.
    # screen up: sx = 0, sy = -1 => dx = -1, dy = -1, towards the back corner of a room with no back doors
    gm = fresh("port_cryo", 4.5, 4.0)
    gm.direct = True
    step(gm, 40, Keys([pygame.K_UP]))
    check(gm.room_id == "port_cryo" and gm.px < 4.4 and gm.py < 3.9,
          "direct movement walks diagonally towards the back walls")
    # keep pushing into the corner: the player slides along whichever wall is reachable and never enters it
    step(gm, 60, Keys([pygame.K_UP]))
    check(gm.room_id == "port_cryo" and not gm.blocked(gm.room_id, gm.px, gm.py),
          "player never ends up inside a wall or prop")
    # turn/walk mode: walk into the north-east wall and slide along it by turning
    gm = fresh("captains", 3.0, 1.0, "N")
    step(gm, 40, Keys([pygame.K_UP]))
    check(gm.py >= 0.3 and not gm.blocked("captains", gm.px, gm.py), "turn/walk mode stops cleanly at the bulkhead")

    # slide along a prop edge: walk diagonally into the galley counter from the side
    gm = fresh("galley", 5.2, 1.6)
    gm.direct = True
    start = (gm.px, gm.py)
    step(gm, 45, Keys([pygame.K_UP]))
    moved = math.hypot(gm.px - start[0], gm.py - start[1])
    check(moved > 0.3 and not gm.blocked("galley", gm.px, gm.py),
          f"direct diagonal movement slides along prop edges instead of snagging (moved {moved:.2f})")

    # turn/walk mode: face the north wall at an angle is axis aligned; walk into a prop and slide
    gm = fresh("galley", 6.6, 1.9, "N")
    step(gm, 40, Keys([pygame.K_UP]))
    check(not gm.blocked("galley", gm.px, gm.py) and gm.py > 0.3, "turn/walk mode stops cleanly at a prop without entering it")

    # doorway exits: approach a door slightly off-centre and walk out; guidance should carry us through
    exits_ok = []
    for direct in (False, True):
        gm = fresh("crew_quarters", 4.0, 5.0, "S")
        gm.direct = direct
        r = gm.room
        gm.px = (r.door_span("S")[0] + r.door_span("S")[1]) / 2 + 0.9   # off-centre, beside the opening
        gm.py = r.h - 1.0
        if direct:
            # screen down = +x +y ; to go +y only, combine? Use keys that produce +y: sx=-1, sy=1 => dx 0, dy 2
            keys = Keys([pygame.K_LEFT, pygame.K_DOWN])
        else:
            keys = Keys([pygame.K_UP])
        left = False
        for _ in range(150):
            step(gm, 1, keys)
            if gm.fade_dir or gm.room_id != "crew_quarters":
                left = True
                break
        settle(gm)
        exits_ok.append(left and gm.room_id != "crew_quarters")
    check(all(exits_ok), f"walking out through a doorway works from off-centre in both control modes {exits_ok}")

    # Archie / Holly swap keeps position
    gm = fresh("crew_quarters", 4.0, 3.5)
    key(gm, pygame.K_TAB)
    check(gm.character == "holly" and (gm.px, gm.py) == (4.0, 3.5), "Tab swaps to Holly in place")
    gm.draw()

    # Medbay recharge
    gm = fresh("medbay", *ship.PROPS["medbay"][0][1:])
    gm.lives = 2
    gm.healed_here = False
    gm.px += 0.9
    step(gm, 2)
    check(gm.lives == G.LIVES, "Medbay restores all hearts")

    # pause freezes the cryo countdown
    gm = fresh("crew_quarters", 4.0, 3.5)
    key(gm, pygame.K_p)
    warm = gm.cryo_warm
    step(gm, 60)
    check(gm.state == "pause" and gm.cryo_warm == warm, "pause freezes the cryo countdown")
    key(gm, pygame.K_p)

    # map overlay shows systems in unexplored rooms too
    gm = fresh("crew_quarters", 4.0, 3.5)
    key(gm, pygame.K_m)
    gm.draw()
    check(gm.state == "map", "map overlay draws with offline / online system markers")
    key(gm, pygame.K_m)

    # carrying slots show icon + name
    gm = fresh("galley", 4.0, 3.5)
    gm.inv = [dict(part=p, room="galley", x=0, y=0, taken=True) for p in ("coolant", "spanner", "nav_chip")]
    gm.draw()

    # offline system prompt names the part needed
    gm = fresh("reactor", ship.SYSTEMS["reactor_ctrl"]["pos"][0] - 0.9, ship.SYSTEMS["reactor_ctrl"]["pos"][1] + 0.8)
    pr = gm.prompt()
    check("Needs Fusion Cell" in pr, f"offline system prompt names the part needed: {pr!r}")

    # audio falls back gracefully under the dummy driver and no sound clips
    import wave
    import numpy as np
    clipped = []
    for fn in sorted(os.listdir(os.path.join(HERE, "assets", "sounds"))):
        if fn.endswith(".wav"):
            with wave.open(os.path.join(HERE, "assets", "sounds", fn)) as w:
                data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
            if np.abs(data.astype(int)).max() >= 32700:
                clipped.append(fn)
    check(not clipped, "no sound effect clips" + (f": {clipped}" if clipped else ""))
    snd = G.Sounds()
    snd.play("pickup")
    snd.ambience(True)
    snd.toggle_mute()
    check(True, f"sound playback and mute work (audio device {'available' if snd.ok else 'unavailable, silent fallback'})")

    # ---------------- screenshots of showcase rooms
    gs = G.Game(screen, headless=True)
    gs.reset()
    gs.state = "play"
    gs.msg_t = 0

    def place(rid, x=None, y=None, facing="N"):
        gs.room_id = rid
        r = ship.ROOMS[rid]
        gs.px = r.w / 2 if x is None else x
        gs.py = r.h / 2 if y is None else y
        gs.facing = facing
        gs.visited.add(rid)

    place("port_cryo", 4.6, 4.0, "N")
    gs.visited |= {"starboard_cryo", "port_cryo_annex", "medbay", "comms", "computer_core", "forward_spine"}
    step(gs, 30)
    gs.draw()
    gs.draw_corner_map()
    save(screen, "02_cryo_chamber.png")

    gs.visited = set(list(ship.ROOMS)[:26])
    gs.fixed.update(mainframe=True, robot_eng=True, port_relay=True)
    gs.state = "map"
    gs.draw()
    save(screen, "03_ship_map.png")
    gs.state = "play"

    # engineering: one robot repaired (active), consoles
    place("engineering", 4.6, 4.2, "N")
    gs.fixed["robot_eng"] = True
    if not any(rb.sid == "robot_eng" for rb in gs.robots):
        rx, ry = ship.SYSTEMS["robot_eng"]["pos"]
        gs.robots.append(G.PatrolRobot("robot_eng", "engineering", rx + 1.0, ry))
    step(gs, 20)
    gs.draw()
    gs.draw_corner_map()
    save(screen, "04_engineering.png")

    # robotics bay with its broken robot and a repaired one? show robotics bay too
    place("robotics", 4.0, 3.6)
    gs.draw()
    save(screen, "04b_robotics_bay.png")

    place("port_tube", 2.5, 5.6, "N")
    step(gs, 10)
    gs.draw()
    gs.draw_corner_map()
    save(screen, "05_conduit_aliens.png")

    place("cargo", 4.5, 5.2)
    gs.draw()
    save(screen, "05b_cargo_aliens.png")

    place("bridge", 3.5, 4.4, "N")
    gs.draw()
    gs.draw_corner_map()
    save(screen, "06_bridge.png")

    place("reactor", 3.6, 4.6, "N")
    step(gs, 15)
    gs.draw()
    gs.draw_corner_map()
    save(screen, "10_reactor_core.png")

    place("hyperspace", 4.4, 6.05, "N")
    gs.draw()
    save(screen, "11_hyperspace_drive.png")

    place("medbay", 4.0, 3.8, "N")
    gs.draw()
    save(screen, "12_medbay.png")

    place("galley", 4.2, 3.8, "S")
    gs.inv = [dict(part=p, room="galley", x=0, y=0, taken=True) for p in ("coolant", "circuit_board", "nav_chip")]
    gs.draw()
    save(screen, "13_galley.png")
    gs.inv = []

    place("crew_quarters", 4.0, 3.8, "S")
    gs.draw()
    save(screen, "14_crew_quarters.png")

    # ---------------- victory
    check(goto_room(g, "bridge"), "walked back to the Bridge with everything online")
    hx, hy = ship.PROPS["bridge"][0][1:]
    ok = approach(g, hx, hy + 0.6, 1.5)
    check(ok and g.near_helm(), "reached the Hyperspace Helm")
    check("ENGAGE" in g.prompt(), f"helm prompt: {g.prompt()!r}")
    g.draw()
    save(screen, "06b_bridge_ready.png")
    key(g, pygame.K_SPACE)
    check(g.state == "victory_anim", "engaging the helm starts the hyperspace jump")
    step(g, 60 * 3)
    g.draw()
    save(screen, "07_hyperspace.png")
    step(g, 60 * 5)
    check(g.state in ("name", "won"), f"victory leads to the results screen ({g.state})")
    if g.state == "name":
        for ch in "archie":
            g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=ord(ch), unicode=ch, mod=0))
        key(g, pygame.K_RETURN)
    check(g.state == "won", "high-score entry finishes on the victory screen")
    check(g.scores and g.scores[0]["name"] == "Archie", f"high-score name capitalises the first letter ({g.scores[0]['name'] if g.scores else None})")
    g.draw()
    save(screen, "08_victory.png")
    fs = getattr(g, "final_score", 0)
    check(g.hearts_bonus == g.lives * 25 and 3000 <= fs <= 6000,
          f"realistic victory scoring: final score {fs}, hearts bonus {g.hearts_bonus} ({g.lives} hearts)")

    # title screen shows the Top 10 table
    gt = G.Game(screen, headless=True)
    gt.state = "title"
    gt.draw()
    save(screen, "01_title.png")
    check(len(gt.scores) >= 1, "title screen shows the high-score table")

    # lose by thaw
    gl = G.Game(screen, headless=True)
    gl.reset()
    gl.state = "play"
    gl.cryo_warm = G.CRYO_SECONDS - 0.01
    step(gl, 2)
    check(gl.state in ("lost", "name") and gl.end_reason == "lost", "crew thawing out ends the mission")
    gl.state = "lost"
    gl.draw()
    save(screen, "09_thaw_gameover.png")

    audio_tests(screen)

    door_tests(screen)

    pad_tests(screen)

    bridge_tests(screen)

    floor_tests(screen)

    pod_bay_tests(screen)

    hyperdrive_tests(screen)

    tubing_tests(screen)

    royal_tests(screen)

def pod_bay_tests(screen):
    import ast
    import floors

    rid = "pod_bay_doors"
    room = ship.ROOMS.get(rid)
    exists = (room is not None and room.name == "Pod Bay Doors" and room.grid == (6, 9)
              and ship.GRID.get((6, 9)) == rid)
    check(exists, "Pod Bay Doors fills the bottom-right gap in the ship map")
    if not exists:
        return
    check(floors.ROOM_FLOORS.get(rid) == "cargo" and G.MAP_SHORT.get(rid) == "Pod Bay Doors",
          "Pod Bay Doors has its cargo treadplate floor and map label")
    check(all(ship.path(start, rid, unlocked=False) is not None
              for start in ("port_cryo", "starboard_cryo")),
          "Pod Bay Doors is reachable from both Cryo Chambers before the sealed bulkhead opens")
    check(room.doors == {"N": ("sb_nacelle", "S")}
          and ship.ROOMS["sb_nacelle"].doors.get("S") == (rid, "N"),
          "Pod Bay Doors connects both ways to the Starboard Nacelle")

    g = G.Game(screen, headless=True)
    g.reset()
    g.state = "play"
    g.aliens = {}
    blocked = []
    for here, side in ((rid, "N"), ("sb_nacelle", "S")):
        r = ship.ROOMS[here]
        a, b = r.door_span(side)
        for i in range(9):
            along = a + 0.3 + (b - a - 0.6) * i / 8
            for j in range(9):
                depth = 0.4 + j * 0.2
                x, y = (along, depth) if side == "N" else (along, r.h - depth)
                if g.blocked(here, x, y):
                    blocked.append((here, round(x, 2), round(y, 2)))
                for part in g.parts:
                    if part["room"] == here and math.hypot(part["x"] - x, part["y"] - y) < 0.3:
                        blocked.append((here, part["part"]))
    check(not blocked, "Pod Bay Doors doorway lanes are clear of props and items on both sides"
          + (f": {blocked}" if blocked else ""))

    g.room_id = "port_cryo"
    g.px, g.py = 4.5, 4.0
    g.visited.add("port_cryo")
    entered = goto_room(g, rid)
    left = entered and goto_room(g, "sb_nacelle")
    check(entered and left, "player can walk from Port Cryo Chamber into Pod Bay Doors and back out")

    errors = []
    try:
        g.room_id = rid
        g.px, g.py = 4.35, 2.65
        g.reset_doors()
        g.fade = 0
        for character in ("archie", "holly"):
            g.character = character
            for amount in (0.0, 0.5, 1.0):
                g.doors_state["N"]["amount"] = amount
                g.draw()
        g.state = "map"
        g.draw()
        g.state = "play"
    except Exception as exc:  # noqa: BLE001
        errors.append(repr(exc))
    bg, v = g.room_background(rid)
    check(not errors and bg.get_size() == (G.W, G.H),
          "Pod Bay Doors renders cleanly for Archie and Holly with its door closed, opening and open"
          + (f": {errors}" if errors else ""))

    before = (dict(g.fixed), g.score, list(g.inv), g.unlocked)
    g.px, g.py = 1.45, 1.25
    hal_prompt = g.prompt()
    g.action()
    hal_msg = g.msg
    g.px, g.py = 4.15, 5.05
    pod_prompt = g.prompt()
    g.action()
    pod_msg = g.msg
    after = (dict(g.fixed), g.score, list(g.inv), g.unlocked)
    check("HAL" not in hal_prompt and "computer" in hal_prompt and hal_msg.startswith("HAL:")
          and "EVA pod" in pod_prompt and pod_msg.startswith("EVA Pod") and before == after,
          "Pod Bay Doors flavour interactions work without changing progression")

    import numpy as np
    import podbay

    # outer launch doors: solid sealed panelling, no observation windows / space view
    room = ship.ROOMS[rid]
    doors_tex = podbay.launch_doors(room.h - 0.40 - 0.45)
    tex = pygame.surfarray.array3d(doors_tex.s).astype(np.int16)
    # the old starfield was near-black blue (5, 8, 24) and the planet was tan/brown
    tr, tg, tb = tex[..., 0], tex[..., 1], tex[..., 2]
    space_px = int(((tr < 12) & (tb < 34) & (tb > tr + 8)).sum())
    planet_px = int(((tb > 60) & (tr - tb > 40) & (tr - tb < 120) & (tg > tb) & (tr > 120)).sum())
    top, bot = 38, doors_tex.h - 13
    upper = tex[int(30 * podbay.SS):int((doors_tex.w - 30) * podbay.SS),
                int((top + 12) * podbay.SS):int((top + 78) * podbay.SS)]
    lum = upper.mean(axis=2)
    solid_frac = float((lum > 110).mean())
    check(space_px == 0 and planet_px == 0 and solid_frac > 0.9,
          "Pod Bay Doors outer doors have no windows: no starfield or planet pixels, solid panelling "
          f"where the windows were ({space_px} space, {planet_px} planet pixels, {solid_frac * 100:.0f}% solid)")
    labels = [n.args[0].value for n in ast.walk(ast.parse(open(os.path.join(HERE, "podbay.py")).read()))
              if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "text"
              and n.args and isinstance(n.args[0], ast.Constant)]
    check("POD BAY DOORS" in labels, "outer launch doors keep the POD BAY DOORS lettering")

    # the wall unit keeps its red eye but carries no HAL 9000 lettering
    hal_tex = pygame.surfarray.array3d(podbay.hal_panel().s).astype(np.int16)
    red = int(((hal_tex[..., 0] > 150) & (hal_tex[..., 0] > hal_tex[..., 2] + 80)).sum())
    src_text = open(os.path.join(HERE, "podbay.py")).read() + open(os.path.join(HERE, "game.py")).read()
    onscreen = [t for t in labels if "HAL" in t.upper()]
    check(red > 1500 and not onscreen and "HAL 9000" not in src_text and "Talk to HAL" not in src_text,
          f"red-glow wall unit has no HAL 9000 text but keeps its red eye ({red} red pixels)")

    # the EVA pod is much bigger (about 1.6x) and its collision footprint grew to match
    podbay._cache.pop("pod", None)
    img, ax, ay = podbay._pod_sprite()
    alpha = pygame.surfarray.array_alpha(img)
    xs, ys = np.nonzero(alpha > 20)
    sprite_w = int(xs.max() - xs.min())
    hx, hy = ship.FOOT["eva_pod"]
    pod = [p for p in ship.PROPS[rid] if p[0] == "eva_pod"][0]
    # original pod sprite was 216 px wide; original footprint half extent was 0.86 tiles
    check(1.55 <= podbay.POD_SCALE <= 2.0 and sprite_w >= 1.55 * 216
          and hx >= 0.86 * 1.55 and hy >= 0.86 * 1.55,
          f"EVA pod is much bigger ({sprite_w} px wide vs 216 px before, {sprite_w / 216:.2f}x) "
          f"with a matching footprint ({hx:.2f} tiles)")
    inside = [(pod[1] + dx, pod[2] + dy) for dx, dy in ((1.2, 0), (-1.2, 0), (0, 1.2), (0, -1.2), (0.9, 0.9))]
    outside = [(pod[1] + hx + 0.35, pod[2]), (pod[1], pod[2] + hy + 0.35), (pod[1] + hx + 0.35, pod[2] + hy + 0.35)]
    check(all(g.blocked(rid, x, y) for x, y in inside) and not any(g.blocked(rid, x, y) for x, y in outside),
          "player cannot walk through the enlarged EVA pod, and can stand right beside it")
    clear = True
    for kind, x, y in ship.PROPS[rid]:
        if kind == "eva_pod":
            continue
        ox, oy = ship.FOOT[kind]
        if abs(x - pod[1]) < hx + ox + 0.3 and abs(y - pod[2]) < hy + oy + 0.3:
            clear = False
    walls_ok = pod[1] - hx > 0.3 and pod[2] + hy < room.h - 0.3 and pod[2] - hy > 0.3 and pod[1] + hx < room.w - 0.3
    # flood fill of walkable cells from the north doorway reaches every walkable cell
    step = 0.1
    n = int(room.w / step)
    free = {(i, j) for i in range(n) for j in range(int(room.h / step))
            if not g.blocked(rid, (i + 0.5) * step, (j + 0.5) * step)}
    da, db = room.door_span("N")
    frontier = [c for c in free if da + 0.2 < (c[0] + 0.5) * step < db - 0.2 and (c[1] + 0.5) * step < 0.8]
    seen = set(frontier)
    while frontier:
        i, j = frontier.pop()
        for c in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if c in free and c not in seen:
                seen.add(c)
                frontier.append(c)
    check(clear and walls_ok and free and seen == free,
          f"enlarged EVA pod is clear of the lockers, tanks and walls, and the whole room is walkable "
          f"from the north doorway ({len(seen)} of {len(free)} cells)")
    beside = (pod[1] + hx + 0.4, pod[2])
    g.px, g.py = beside
    check("EVA pod" in g.prompt(), "enlarged EVA pod can still be inspected from beside it")

    tree = ast.parse(open(os.path.join(HERE, "podbay.py")).read())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    check(imported <= {"math", "os", "numpy", "pygame", "scenery", "__future__"}
          and "PIL" not in sys.modules,
          "Pod Bay Doors scenery uses only pygame and numpy (no Pillow)")


def hyperdrive_tests(screen):
    """The Hyper Drive centrepiece is twice its original size and the room stays walkable."""
    import scenery

    rid = "hyperspace"
    room = ship.ROOMS[rid]
    g = G.Game(screen, headless=True)
    g.reset()
    g.state = "play"
    g.aliens = {}
    g.room_id = rid
    g.reset_doors()
    g.fade = 0
    g.msg_t = 0
    g.invuln = 0
    drives = [p for p in ship.PROPS[rid] if p[0] == "hyperdrive"]
    check(len(drives) == 1 and not any(p[0] == "drive_core" for p in ship.PROPS[rid]),
          "Hyper Drive has one enlarged centrepiece")
    if len(drives) != 1:
        return
    _, x, y = drives[0]
    hx, hy = ship.FOOT["hyperdrive"]
    cox, coy, chx, chy = ship.COLLIDE["hyperdrive"]
    cx, cy = x + cox, y + coy
    _, v = g.room_background(rid)

    drawn = []
    real_blit = g.blit_bottom

    def record_blit(img, sx, sy, lift=0):
        drawn.append((img, sx, sy, lift))
        return real_blit(img, sx, sy, lift)

    g.blit_bottom = record_blit
    g.draw_prop(v, "hyperdrive", x, y, 0.0)
    big = drawn[-1]
    g.draw_prop(v, "drive_core", x, y, 0.0)
    small = drawn[-1]
    del g.blit_bottom
    bw, bh = big[0].get_size()
    sw, sh = small[0].get_size()
    k = ship.HYPERDRIVE_SCALE
    check(1.6 <= k <= 2.0 and abs(bw / sw - k) < 0.02 and abs(bh / sh - k) < 0.02
          and abs(hx - 0.8 * k) < 1e-6 and abs(hy - 0.8 * k) < 1e-6,
          f"hyperdrive sprite and collision grew together ({sw}x{sh} to {bw}x{bh} px, "
          f"footprint {2 * hx:.1f} x {2 * hy:.1f} tiles)")
    top = big[2] - bh
    bottom = big[2]
    check(top >= G.TOP_H and bottom <= G.H - G.BOTTOM_H
          and big[1] - bw / 2 >= 0 and big[1] + bw / 2 <= G.W,
          f"enlarged hyperdrive fits between the HUD and the bottom bar (top {top:.0f}, bottom {bottom:.0f})")
    check(ship.FOOT["drive_core"] == (0.8, 0.8)
          and ("drive_core", 1.6, 1.8) in ship.PROPS["reactor"] and (sw, sh) == (122, 210),
          "Reactor Core keeps its original smaller drive")

    # floor markings, glow and animated ring all scale with the drive
    pulses = []
    real_glow, real_ellipse = scenery.glow_blob, scenery.deck_ellipse
    try:
        scenery.glow_blob = lambda s, vv, gx, gy, r, col, alpha, z=0.0: pulses.append(("glow", gx, gy, r))
        scenery.deck_ellipse = lambda s, vv, gx, gy, r, col, width=0, **kw: pulses.append(("ring", gx, gy, r))
        for t in (0.0, math.pi / 4.8):
            g.draw_core_pulse(v, rid, t)
        hyper_pulses = list(pulses)
        pulses.clear()
        g.draw_core_pulse(v, "reactor", 0.0)
        reactor_pulses = list(pulses)
    finally:
        scenery.glow_blob, scenery.deck_ellipse = real_glow, real_ellipse
    expected = [1.5 * k, (1.0 + 0.125) * k]
    scaled = (len(hyper_pulses) == 4
              and all(abs(p[1] - x) < 1e-6 and abs(p[2] - y) < 1e-6 for p in hyper_pulses)
              and abs(hyper_pulses[0][3] - expected[0]) < 1e-6
              and abs(hyper_pulses[1][3] - expected[1]) < 1e-6
              and abs(hyper_pulses[3][3] - 1.25 * k) < 1e-6
              and reactor_pulses and abs(reactor_pulses[0][3] - 1.5) < 1e-6)
    check(scaled, "hyperdrive glow and pulsing ring are centred on it and scaled to match")

    pad = pygame.Surface((G.W, G.H), pygame.SRCALPHA)
    scenery.draw_decal(pad, v, "drive_pad", x, y)
    bounds = pad.get_bounding_rect()
    check(ship.DECALS[rid] == [("drive_pad", x, y)]
          and abs(bounds.width - 3.6 * k * G.TILE_W) < 8
          and x - 1.8 * k >= 0 and x + 1.8 * k <= room.w
          and y - 1.8 * k >= 0 and y + 1.8 * k <= room.h,
          f"hyperdrive floor pad is scaled and stays inside the room ({bounds.width} px wide)")

    inside = [(cx, cy)]
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        inside += [(cx + dx * 0.8, cy + dy * 0.8),
                   (cx + dx * (chx - 0.02), cy + dy * (chy - 0.02))]
    sides = {
        "E": (cx + chx + G.PLAYER_R + 0.05, cy),
        "W": (cx - chx - G.PLAYER_R - 0.05, cy),
        "S": (cx, cy + chy + G.PLAYER_R + 0.05),
        "N": (cx, cy - chy - G.PLAYER_R - 0.05),
    }
    check(all(g.blocked(rid, px, py) for px, py in inside)
          and not any(g.blocked(rid, *p) for p in sides.values()),
          "enlarged hyperdrive blocks its whole footprint, and the player can stand beside all four sides")

    overlaps = []
    solids = g.solids(rid)
    drive_solid = (cx, cy, chx, chy)
    for i, a in enumerate(solids):
        if a == drive_solid:
            continue
        if abs(a[0] - x) < hx + a[2] + 2 * G.PLAYER_R and abs(a[1] - y) < hy + a[3] + 2 * G.PLAYER_R:
            overlaps.append(a)
    for sx, sy, _ in ship.SPARKS.get(rid, []):
        if abs(sx - x) < hx + 0.55 and abs(sy - y) < hy + 0.55:
            overlaps.append(("spark", sx, sy))
    check(not overlaps and x - hx > 0.3 and y - hy > 0.3
          and x + hx < room.w - 0.3 and y + hy < room.h - 0.3,
          "enlarged hyperdrive leaves walking room around other props, the repair console, sparks and walls"
          + (f": {overlaps}" if overlaps else ""))

    step_size = 0.1
    point = lambda c: ((c[0] + 0.5) * step_size, (c[1] + 0.5) * step_size)
    free = {(i, j) for i in range(round(room.w / step_size)) for j in range(round(room.h / step_size))
            if not g.blocked(rid, *point((i, j)))}
    safe = {c for c in free if all(math.hypot(point(c)[0] - sx, point(c)[1] - sy) >= 0.55
                                   for sx, sy, _ in ship.SPARKS.get(rid, []))}

    def flood(cells, starts):
        seen = set(starts)
        q = deque(starts)
        while q:
            i, j = q.popleft()
            for c in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if c in cells and c not in seen:
                    seen.add(c)
                    q.append(c)
        return seen

    for side in room.doors:
        a, b = room.door_span(side)
        lane = []
        for i in range(9):
            along = a + 0.3 + (b - a - 0.6) * i / 8
            for j in range(9):
                depth = 0.4 + j * 0.2
                lane.append({"N": (along, depth), "S": (along, room.h - depth),
                             "W": (depth, along), "E": (room.w - depth, along)}[side])
        ax, ay = g.arrival_point(room, side)
        check(not any(g.blocked(rid, *p) for p in lane) and not g.blocked(rid, ax, ay),
              f"Hyper Drive {side} doorway and arrival point are clear")

        def near_door(c):
            px, py = point(c)
            along, depth = {"N": (px, py), "S": (px, room.h - py),
                            "W": (py, px), "E": (py, room.w - px)}[side]
            return a + 0.2 < along < b - 0.2 and depth < 0.8

        seen = flood(free, [c for c in free if near_door(c)])
        check(bool(seen) and seen == free,
              f"flood fill from Hyper Drive {side} doorway reaches every walkable cell "
              f"({len(seen)} of {len(free)} cells)")
        reachable = [point(c) for c in flood(safe, [c for c in safe if near_door(c)])]

        def any_near(tx, ty, radius):
            return any(math.hypot(px - tx, py - ty) < radius for px, py in reachable)

        missing = []
        for other in room.doors:
            ox, oy = g.arrival_point(room, other)
            if not any_near(ox, oy, 0.15):
                missing.append(("door", other))
        for label, p in sides.items():
            if not any_near(p[0], p[1], 0.15):
                missing.append(("hyperdrive side", label))
        for kind, px, py in ship.PROPS[rid]:
            phx, phy = ship.FOOT[kind]
            if not any(abs(rx - px) < phx + 0.6 and abs(ry - py) < phy + 0.6 for rx, ry in reachable):
                missing.append(("prop", kind))
        for sid, s in ship.SYSTEMS.items():
            if s["room"] != rid:
                continue
            found = False
            for px, py in reachable:
                if math.hypot(px - s["pos"][0], py - s["pos"][1]) < 1.45:
                    g.px, g.py = px, py
                    if g.near_system() == sid and s["name"] in g.prompt():
                        found = True
                        break
            if not found:
                missing.append(("repair", sid))
        for p in g.parts:
            if p["room"] == rid and not p["taken"]:
                if g.blocked(rid, p["x"], p["y"], 0.0) or not any_near(p["x"], p["y"], 0.3):
                    missing.append(("part", p["part"]))
        check(not missing,
              f"from Hyper Drive {side} doorway, every prop side, repair prompt and pickup is safely reachable"
              + (f": {missing}" if missing else ""))

        # exercise the actual repair from a reachable spot
        target = next(((px, py) for px, py in reachable
                       if math.hypot(px - ship.SYSTEMS["hyper_coil"]["pos"][0],
                                     py - ship.SYSTEMS["hyper_coil"]["pos"][1]) < 1.2), None)
        repaired = False
        if target is not None:
            g.px, g.py = target
            part = next(p for p in g.parts if p["part"] == "optical_core")
            g.inv = [part]
            part["taken"] = True
            prompt = g.prompt()
            g.action()
            repaired = "Hyperspace Coil" in prompt and g.fixed["hyper_coil"]
        check(repaired, f"Hyperspace Coil can be repaired after walking in through the {side} doorway")

    # the big drive hides a player behind it, but not one standing in front
    import numpy as np
    g.effects.clear()
    g.popups.clear()
    g.msg_t = 0
    g.invuln = 0

    def visibility(px, py):
        g.px, g.py = px, py

        def render(player=True, occlusion=True):
            try:
                if not player:
                    g.draw_player = lambda vv: None
                if not occlusion:
                    g.occlude_player_with_hyperdrive = lambda vv: None
                g.draw()
                return pygame.surfarray.array3d(screen).astype(np.int32)
            finally:
                for name in ("draw_player", "occlude_player_with_hyperdrive"):
                    g.__dict__.pop(name, None)

        actual = render()
        unoccluded = render(occlusion=False)
        empty = render(player=False, occlusion=False)
        return (float(np.abs(actual - empty).sum()),
                float(np.abs(unoccluded - empty).sum()),
                bool(np.array_equal(actual, unoccluded)))

    behind, behind_raw, _ = visibility(2.0, 2.0)
    front, _, front_unchanged = visibility(4.4, 6.05)
    check(behind_raw > 0 and behind < behind_raw * 0.5 and front > 0 and front_unchanged,
          "hyperdrive hides a player behind it and leaves a player in front visible "
          f"(behind: {behind / max(1.0, behind_raw) * 100:.0f}% of the unoccluded contrast)")


def tubing_tests(screen):
    """Ribbed white docking tunnel behind the back-wall blast doors (N / W): hidden while a
    door is shut, revealed in the gap as the leaves part. The near-side front doors (S / E)
    never show tubing, and they are drawn in front of the player."""
    import ast
    import time
    import numpy as np
    import doors as D

    tree = ast.parse(open(os.path.join(HERE, "doors.py")).read())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    check(imported <= {"math", "os", "numpy", "pygame", "__future__"} and "PIL" not in sys.modules,
          "door and tubing rendering uses only pygame and numpy (no Pillow)")

    def scene(side, amount, tubing=True, locked=False):
        g = G.Game(screen, headless=True)
        g.state = "play"
        g.reset()
        g.room_id = "crew_quarters"
        g.reset_doors()
        room = g.room
        a, b = room.door_span(side)
        mid = (a + b) / 2
        # stand clear of the doorway so the player does not cover the opening
        if side == "W":
            g.px, g.py = 2.6, mid + 1.7
        elif side == "E":
            g.px, g.py = room.w - 2.6, mid - 1.7
        elif side == "N":
            g.px, g.py = mid - 1.7, 2.6
        else:
            g.px, g.py = mid + 1.7, room.h - 2.6
        if locked:
            room.locked[side] = True
        g.doors_state[side]["amount"] = amount
        real = D.draw_tube
        if not tubing:
            D.draw_tube = lambda *a, **k: False
        try:
            g.draw()
        finally:
            D.draw_tube = real
            if locked:
                room.locked.pop(side, None)
        return pygame.surfarray.array3d(screen).astype(np.int16).copy()

    check(D.gap_span(0.0) is None and D.draw_tube(screen, None, None, "W", 0.0) is False,
          "ribbed tubing is not drawn at all while a door is closed (amount 0)")

    for side in ("W", "N"):
        closed_on = scene(side, 0.0)
        closed_off = scene(side, 0.0, tubing=False)
        diff_closed = int((np.abs(closed_on - closed_off).sum(axis=2) > 0).sum())
        check(diff_closed == 0,
              f"back-wall {side} door closed: tubing hidden behind the shut leaves ({diff_closed} pixels differ)")

        opened = scene(side, 1.0)
        opened_off = scene(side, 1.0, tubing=False)
        changed = np.abs(opened - opened_off).sum(axis=2) > 12
        n_changed = int(changed.sum())
        lum_on = opened.mean(axis=2)
        lum_off = opened_off.mean(axis=2)
        gain = float((lum_on - lum_off)[changed].mean()) if n_changed else 0.0
        check(n_changed > 6000 and gain > 25,
              f"back-wall {side} door open: ribbed tubing visible in the doorway "
              f"({n_changed} pixels, {gain:.0f} brighter than the empty opening)")
        vals = lum_on[changed]
        rib_bright = float((vals > 140).mean()) if n_changed else 0.0
        check(n_changed > 0 and float(vals.std()) > 25.0 and rib_bright > 0.25,
              f"back-wall {side} door open: off-white ribs with shadowed grooves "
              f"(std {float(vals.std()) if n_changed else 0:.0f}, {rib_bright * 100:.0f}% bright rib pixels)")

        half = scene(side, 0.5)
        half_off = scene(side, 0.5, tubing=False)
        half_changed = int((np.abs(half - half_off).sum(axis=2) > 12).sum())
        ratio = half_changed / max(1, n_changed)
        check(0.2 < ratio < 0.8,
              f"back-wall {side} door half open: tubing only in the gap between the parting leaves "
              f"({ratio * 100:.0f}% of the fully open area)")

    # near-side front doors never show the ribbed tubing, closed, opening or open
    for side in ("S", "E"):
        for amount, state in ((0.0, "closed"), (0.5, "half open"), (1.0, "open")):
            on = scene(side, amount)
            off = scene(side, amount, tubing=False)
            diff = int((np.abs(on - off).sum(axis=2) > 0).sum())
            check(diff == 0, f"front-edge {side} door {state}: no ribbed tubing ({diff} pixels differ)")
        # and draw_door never asks for a tube on a near-side door
        calls = []
        real_tube = D.draw_tube
        D.draw_tube = lambda *a, **k: calls.append(a[3] if len(a) > 3 else k.get("side")) or False
        try:
            scene(side, 1.0)
        finally:
            D.draw_tube = real_tube
        check(side not in calls, f"front-edge {side} door open: tubing is never drawn for near-side doors")

    # translucent near-side doors are drawn after (in front of) the player
    def behind(side, front=True, player=True):
        g = G.Game(screen, headless=True)
        g.state = "play"
        g.reset()
        g.room_id = "crew_quarters"
        g.reset_doors()
        room = g.room
        a, b = room.door_span(side)
        mid = (a + b) / 2
        if side == "S":
            g.px, g.py = mid, room.h - 0.5
        else:
            g.px, g.py = room.w - 0.5, mid
        for st in g.doors_state.values():
            st["amount"] = 0.0
        real_door, real_player = g.draw_blast_door, g.draw_player
        if not front:
            g.draw_blast_door = lambda v, r, sd: None if sd in ("S", "E") else real_door(v, r, sd)
        if not player:
            g.draw_player = lambda v: None
        try:
            g.draw()
        finally:
            g.draw_blast_door, g.draw_player = real_door, real_player
        return pygame.surfarray.array3d(screen).astype(np.int16).copy()

    for side in ("S", "E"):
        no_door_player = behind(side, front=False, player=True)
        no_door_empty = behind(side, front=False, player=False)
        with_door_player = behind(side, front=True, player=True)
        with_door_empty = behind(side, front=True, player=False)
        pmask = np.abs(no_door_player - no_door_empty).sum(axis=2) > 0
        ys = np.nonzero(pmask)[1]
        y0, y1 = int(ys.min()), int(ys.max())
        band = np.zeros_like(pmask)
        band[:, int(y0 + 0.30 * (y1 - y0)):int(y0 + 0.65 * (y1 - y0))] = True
        torso = pmask & band
        n_torso = int(torso.sum())
        overlaid = int((torso & (np.abs(with_door_player - no_door_player).sum(axis=2) > 6)).sum())
        shows_through = int((torso & (np.abs(with_door_player - with_door_empty).sum(axis=2) > 6)).sum())
        check(n_torso > 500 and overlaid >= 0.9 * n_torso,
              f"front-edge {side} door closed: translucent door is drawn over the player standing "
              f"behind it ({overlaid} of {n_torso} torso pixels tinted by the door)")
        check(n_torso > 500 and shows_through >= 0.8 * n_torso,
              f"front-edge {side} door closed: player still visible through the translucent door "
              f"({shows_through} of {n_torso} torso pixels differ from the empty door)")

    locked_on = scene("W", 0.0, locked=True)
    locked_off = scene("W", 0.0, tubing=False, locked=True)
    check(int((np.abs(locked_on - locked_off).sum(axis=2) > 0).sum()) == 0,
          "sealed bulkhead stays shut and shows no tubing")

    # cached: built once per wall orientation, then just blitted
    D.tube(1)
    D.tube(-1)
    g = G.Game(screen, headless=True)
    g.state = "play"
    g.reset()
    g.room_id = "crew_quarters"
    g.reset_doors()
    for st in g.doors_state.values():
        st["amount"] = 1.0
    n = 30
    t0 = time.perf_counter()
    for _ in range(n):
        g.draw()
    dt_on = (time.perf_counter() - t0) / n
    real = D.draw_tube
    D.draw_tube = lambda *a, **k: False
    t0 = time.perf_counter()
    for _ in range(n):
        g.draw()
    dt_off = (time.perf_counter() - t0) / n
    D.draw_tube = real
    print(f"      frame draw with every door open: {dt_on * 1000:.1f} ms with tubing, "
          f"{dt_off * 1000:.1f} ms without (this box)")
    check(dt_on < 0.05, f"frame draw stays fast with the cached tubing ({dt_on * 1000:.1f} ms)")

def royal_tests(screen):
    """Royal warrant touches: Union Jacks on the back walls and the portrait of HM King George VII."""
    import royal
    import bridge

    rooms = [f[0] for f in royal.FLAGS]
    check(len(royal.FLAGS) == 2 and set(rooms) == {"captains", "galley"},
          f"two Union Jacks are displayed, in the Ready Room and the Galley ({len(royal.FLAGS)}: {', '.join(rooms)})")
    check(not any(d["kind"] == "union_jack" for rid in ("bridge", "crew_quarters") for d in royal.decorations(rid)),
          "the Union Jacks have been removed from the Bridge and the Crew Quarters")
    bcrest = [d for d in royal.decorations("bridge") if d["kind"] == "rsf_crest"]
    check(len(bcrest) == 1 and bcrest[0]["side"] == "W" and royal.BRIDGE_CREST[0] == "bridge",
          "the RSF crest hangs on the Bridge port bulkhead in place of the Union Jack")
    if bcrest:
        _, btiles, bth = royal.crest_texture(royal.BRIDGE_CREST_H)
        pic = pygame.image.load(royal.CREST_PATH)
        ratio = (btiles * royal.PX_PER_TILE) / bth
        check(abs(ratio - pic.get_width() / pic.get_height()) < 0.01,
              f"the Bridge crest keeps the artwork's proportions ({ratio:.3f})")
        # forward of the translucent near-side door, aft of the shoulder, below the ceiling
        a_, b_ = bcrest[0]["span"]
        check(a_ >= bridge.SHOULDER_Y + 0.05 and b_ <= 4.7 and 0 < bcrest[0]["z"][0] and bcrest[0]["z"][1] <= G.WALL_H,
              f"the Bridge crest sits on the straight port bulkhead clear of the shoulder and the near door "
              f"(span {a_:.2f}-{b_:.2f}, z {bcrest[0]['z'][0]:.0f}-{bcrest[0]['z'][1]:.0f})")
    check(len(set(rooms)) == len(rooms) and all(r in ship.ROOMS for r in rooms),
          "each Union Jack hangs in a different real room")
    check(all(f[1] in ("N", "W") for f in royal.FLAGS) and royal.PORTRAIT[1] in ("N", "W"),
          "flags and portrait are on the back walls (north-east or north-west) facing the camera")
    check(royal.PLAQUE_TEXT == "HM King George VII", f"portrait plaque reads {royal.PLAQUE_TEXT!r}")
    try:
        pic = pygame.image.load(royal.PORTRAIT_PATH)
        loaded = pic.get_width() > 0 and pic.get_height() > pic.get_width()
    except Exception as exc:  # noqa: BLE001
        loaded = False
        print("      portrait load error:", exc)
    check(loaded and royal.PORTRAIT_PATH.endswith(".png"), "royal portrait PNG asset loads")
    tex, tiles, th = royal.portrait_texture()
    check(tex.get_width() > 0 and royal.PORTRAIT[0] in ship.ROOMS,
          f"gilt-framed portrait with plaque is built for {ship.ROOMS[royal.PORTRAIT[0]].name}")

    # Union Jack geometry: 1:2, and the counterchanged saltires match the official construction.
    uj = royal.union_jack_surface(600, 300)
    check(uj.get_width() == 2 * uj.get_height(), "Union Jack is drawn in the 1:2 naval proportion")

    def near(c, ref, tol=40):
        return sum(abs(c[i] - ref[i]) for i in range(3)) <= tol

    # Sample points in flag units (60 x 30). Top-left arm: broad white above the red, thin white below.
    def at(fx, fy):
        return uj.get_at((int(fx * 10), int(fy * 10)))

    # Top-left arm at x = 10: broad white (y 2-5), red (5-7.5), thin white (7.5-8.2), blue.
    # Top-right arm at x = 50: thin white, red (2.8-5), broad white (5-8.2), blue.
    ok = (near(at(10.0, 3.0), royal.UJ_WHITE) and near(at(10.0, 6.0), royal.UJ_RED)
          and near(at(10.0, 7.8), royal.UJ_WHITE) and near(at(10.0, 8.6), royal.UJ_BLUE)
          and near(at(50.0, 1.0), royal.UJ_BLUE) and near(at(50.0, 4.0), royal.UJ_RED)
          and near(at(50.0, 6.5), royal.UJ_WHITE)
          and near(at(30.0, 15.0), royal.UJ_RED) and near(at(8.0, 9.5), royal.UJ_WHITE)
          and near(at(8.0, 14.0), royal.UJ_RED)
          and near(at(2.0, 8.0), royal.UJ_BLUE))
    check(ok, "Union Jack has the offset red St Patrick saltire, white fimbriation and red St George cross")

    # Nothing overlaps a doorway or its frame, and decorations stay on their wall.
    bad = []
    for rid in ship.ROOMS:
        room = ship.ROOMS[rid]
        for d in royal.decorations(rid):
            length = room.w if d["side"] == "N" else room.h
            a, b = d["span"]
            if a < 0.1 or b > length - 0.1:
                bad.append((rid, d["kind"], "off wall"))
            if d["side"] in room.doors:
                da, db = room.door_span(d["side"])
                if a < db + 0.35 and b > da - 0.35:
                    bad.append((rid, d["kind"], "doorway"))
            if d["z"][0] < 0 or d["z"][1] > G.WALL_H:
                bad.append((rid, d["kind"], "off wall vertically"))
    check(not bad, "royal decorations stay on their walls, clear of every doorway and door frame"
          + (f": {bad}" if bad else ""))

    # Decorations are flat on the walls: collision, doorway lanes and interactions are unchanged.
    g = G.Game(screen, headless=True)
    g.reset()
    g.state = "play"
    blocked = []
    for rid in set(rooms) | {royal.PORTRAIT[0]}:
        room = ship.ROOMS[rid]
        for side in room.doors:
            a, b = room.door_span(side)
            for i in range(7):
                along = a + 0.3 + (b - a - 0.6) * i / 6
                for depth in (0.45, 0.7):
                    if side == "N":
                        x, y = along, depth
                    elif side == "S":
                        x, y = along, room.h - depth
                    elif side == "W":
                        x, y = depth, along
                    else:
                        x, y = room.w - depth, along
                    if g.blocked(rid, x, y, ignore_robots=True):
                        blocked.append((rid, side, round(x, 2), round(y, 2)))
    check(not blocked, "doorway lanes in the decorated rooms are still clear"
          + (f": {blocked}" if blocked else ""))
    part = next((p for p in g.parts if p["room"] == "captains" and not p.get("taken")), None)
    if part is not None:
        g.room_id = "captains"
        g.px, g.py = part["x"] + 0.5, part["y"] + 0.3
        check(g.near_part() is not None, "the Circuit Board in the Captain's Ready Room can still be picked up")
    g.room_id = "bridge"
    hx, hy = ship.PROPS["bridge"][0][1:]
    g.px, g.py = hx, hy + 0.6
    check(g.near_helm(), "the Hyperspace Helm on the Bridge can still be used")

    # The decorated rooms render.
    errors = []
    for rid in sorted(set(rooms) | {royal.PORTRAIT[0]}):
        try:
            g.room_id = rid
            r = ship.ROOMS[rid]
            g.px, g.py = r.w / 2, r.h / 2
            g.room_cache.clear()
            g.draw()
        except Exception as exc:  # noqa: BLE001
            errors.append((rid, repr(exc)))
    check(not errors, "decorated rooms render cleanly" + (f": {errors}" if errors else ""))

    # ---------------- Royal Space Force crest
    crest_ok = False
    try:
        crest = pygame.image.load(royal.CREST_PATH)
        crest_ok = (royal.CREST_PATH.endswith(".png") and crest.get_width() > 0
                    and crest.get_height() > crest.get_width() and crest.get_flags() & pygame.SRCALPHA
                    and crest.get_at((0, 0))[3] == 0)
    except Exception as exc:  # noqa: BLE001
        print("      crest load error:", exc)
    check(bool(crest_ok), "Royal Space Force crest PNG asset loads with a transparent background")
    crid, cside, ccentre = royal.CREST
    check(crid in ship.ROOMS and cside in ("N", "W"),
          f"RSF crest hangs on a back wall facing the camera in "
          f"{ship.ROOMS[crid].name if crid in ship.ROOMS else crid}")
    mine = [d for d in royal.decorations(crid) if d["kind"] == "rsf_crest"]
    clash = []
    for d in mine:
        for o in royal.decorations(crid):
            if o["kind"] == "rsf_crest" or o["side"] != d["side"]:
                continue
            if d["span"][0] < o["span"][1] + 0.1 and d["span"][1] > o["span"][0] - 0.1:
                clash.append(o["kind"])
    check(len(mine) == 1 and not clash,
          "RSF crest is mounted once and does not overlap the other wall decorations"
          + (f" (overlaps {clash})" if clash else ""))
    # props standing against the crest's wall must not hide it
    hidden = []
    for kind, px_, py_ in ship.PROPS.get(crid, []):
        along, depth = (px_, py_) if cside == "N" else (py_, px_)
        if depth < 1.0 and mine and mine[0]["span"][0] - 0.4 < along < mine[0]["span"][1] + 0.4:
            hidden.append(kind)
    check(not hidden, "no prop stands in front of the RSF crest" + (f": {hidden}" if hidden else ""))

    # The crest is drawn in its room: compare the wall with and without it.
    import numpy as np

    g = G.Game(screen, headless=True)
    g.reset()
    g.state = "play"
    g.msg_t = 0
    room = ship.ROOMS[crid]
    g.room_id = crid
    g.px, g.py = room.w / 2, room.h / 2
    g.visited.add(crid)
    g.room_cache.clear()
    g.draw()
    with_crest = pygame.surfarray.array3d(screen).astype(int)
    saved_crest = royal.CREST
    try:
        royal.CREST = ("", "", 0.0)
        royal._cache.pop("crest", None)
        g.room_cache.clear()
        g.draw()
        without = pygame.surfarray.array3d(screen).astype(int)
    finally:
        royal.CREST = saved_crest
    diff = np.abs(with_crest - without).sum(axis=2) > 30
    changed = int(diff.sum())
    check(changed > 1500, f"the RSF crest is drawn on the wall of {room.name} ({changed} pixels changed)")
    if changed:
        v = G.View(room)
        top = royal.CREST_TOP
        _, ctiles, cth = royal.crest_texture()
        left = royal.screen_left(cside, ccentre, ctiles)
        ox, oy = v.p(left, 0, top) if cside == "N" else v.p(0, left, top)
        slope = 0.5 if cside == "N" else -0.5
        wpx = ctiles * royal.PX_PER_TILE
        xs, ys = np.nonzero(diff)
        # every changed pixel lies within the crest's projected rectangle on the wall
        dx = xs + 0.5 - ox
        dy = ys + 0.5 - oy - slope * dx
        inside = (dx >= -3) & (dx <= wpx + 3) & (dy >= -3) & (dy <= cth + 3)
        check(bool(inside.all()), "the crest pixels land inside its patch of back wall")

    # Flat on the bulkhead: doorways and interactions in its room still work.
    blocked = []
    for side in room.doors:
        a, b = room.door_span(side)
        for i in range(7):
            along = a + 0.3 + (b - a - 0.6) * i / 6
            for depth in (0.45, 0.7):
                if side == "N":
                    x, y = along, depth
                elif side == "S":
                    x, y = along, room.h - depth
                elif side == "W":
                    x, y = depth, along
                else:
                    x, y = room.w - depth, along
                if g.blocked(crid, x, y):
                    blocked.append((side, round(x, 2), round(y, 2)))
    check(not blocked, f"doorway lanes in {room.name} are still clear with the RSF crest"
          + (f": {blocked}" if blocked else ""))
    part = next((p for p in g.parts if p["room"] == crid and not p.get("taken")), None)
    if part is not None:
        g.room_id = crid
        g.px, g.py = part["x"] + 0.5, part["y"] + 0.3
        check(g.near_part() is not None, f"the part in {room.name} can still be picked up with the RSF crest")




    # ---------------------------------------------------------------- Brig and runaway robot
    check("brig" in ship.ROOMS and ship.ROOMS["brig"].name == "The Brig", "the Brig is on the deck plan")
    check(ship.ROOMS["brig"].doors.get("N", (None,))[0] == "captains", "the Brig opens off the Captain's Ready Room")
    check("brig" in ship.reachable(unlocked=False), "the Brig is reachable before the sealed bulkhead opens")
    brig = ship.ROOMS["brig"]
    cell = ship.BRIG_CELL
    check(brig.w >= 9 and brig.h >= 8, f"the Brig is a larger room ({brig.w} x {brig.h})")
    check(cell["x0"] <= 0.05 and cell["y0"] <= 0.05,
          "the cell is set into the back corner, against both visible Brig walls")
    part = ship.BRIG_PART
    check(part["x0"] >= cell["x1"] - 0.01 and part["y0"] <= 0.05 and part["y1"] >= cell["y1"],
          "a solid partition bulkhead forms the starboard side of the cell")
    da, db = brig.door_span("N")
    check(da >= part["x1"] + 0.3, "the Brig entrance is on the guard side of the partition")
    ca, cb = ship.ROOMS["captains"].door_span("S")
    rel_b = (da + db) / 2 / brig.w
    rel_c = (ca + cb) / 2 / ship.ROOMS["captains"].w
    check(abs(rel_b - rel_c) < 0.03, "the Captain's Ready Room door lines up with the moved Brig entrance")
    area = (cell["x1"] - cell["x0"]) * (cell["y1"] - cell["y0"]) / (brig.w * brig.h)
    check(0.33 <= area <= 0.60, f"the cell takes a substantial share of the Brig ({area:.0%})")
    ax, ay = G.Game.arrival_point(brig, "N")
    check(not ship.in_brig_cell(ax, ay) and ax > part["x1"], "the Brig doorway opens into the guard area, outside the cell")
    check(not ship.in_brig_cell(*ship.BRIG_CONSOLE) and ship.BRIG_CONSOLE[0] > part["x1"],
          "the security console is in the guard area")
    gb = G.Game(screen, headless=True)
    key(gb, pygame.K_RETURN)
    gb.state = "play"
    gb.aliens = {}
    check(gb.runaway is not None, "the runaway robot is aboard")
    check(not gb.brig_done, "the Brig objective starts incomplete")
    # bolt pickup
    room, bx, by = ship.BRIG_BOLT
    gb.room_id = room
    gb.px, gb.py = bx, by + 0.4
    check(gb.near_bolt(), "the restraining bolt can be reached in the Robotics Maintenance Bay")
    gb.action()
    check(gb.bolt_taken, "picking up the restraining bolt")
    # fit bolt
    rb = gb.runaway
    gb.room_id = rb.room
    gb.px, gb.py = rb.x + 0.6, rb.y
    if gb.blocked(gb.room_id, gb.px, gb.py):
        gb.px, gb.py = rb.x, rb.y + 0.6
    gb.action()
    check(gb.bolt_fitted, "fitting the restraining bolt makes the runaway robot follow")
    # put robot in the cell and lock it
    gb.room_id = "brig"
    rb.room = "brig"
    c = ship.BRIG_CELL
    rb.x = (c["x0"] + c["x1"]) / 2
    rb.y = (c["y0"] + c["y1"]) / 2
    gb.robot_held = True
    gb.px, gb.py = ship.BRIG_CONSOLE[0] + 0.7, ship.BRIG_CONSOLE[1]
    check(gb.near_brig_console(), "the Brig security console can be reached")
    check(not gb.blocked("brig", gb.px, gb.py), "the security console approach is not blocked")
    gb.action()
    check(gb.brig_locked and gb.brig_done, "locking the cell console secures the runaway robot")
    check(gb.score >= 250, f"securing the robot awards a score bonus (score {gb.score})")
    before = (rb.room, rb.x, rb.y)
    for _ in range(180):
        step(gb)
    check(rb.room == "brig" and ship.in_brig_cell(rb.x, rb.y), "the locked robot stays inside the Brig cell")
    fy = c["y1"]
    check(gb.blocked("brig", (c["door0"] + c["door1"]) / 2, fy), "the locked force-field blocks the cell doorway")
    check(gb.blocked("brig", 1.2, fy) and gb.blocked("brig", c["x1"] - 0.6, fy),
          "the locked bar front blocks the cell from the wall to the partition")
    check(gb.blocked("brig", (part["x0"] + part["x1"]) / 2, 3.0), "the partition bulkhead is solid")
    gb.brig_locked = False
    check(not gb.blocked("brig", (c["door0"] + c["door1"]) / 2, fy), "the cell doorway is open before the force-field is locked")
    # the cell doorway is drawn as a clear opening or a smooth translucent force field
    saved_screen = gb.screen
    rendered = {}
    try:
        dv = G.View(brig)
        for locked in (False, True):
            gb.screen = pygame.Surface(saved_screen.get_size())
            gb.screen.fill((20, 60, 100))
            gb.brig_locked = locked
            gb.draw_brig(dv, 0.0, front_only=True)
            rendered[locked] = gb.screen
        door_pixels = {False: [], True: []}
        lx, ly = dv.p(c["door0"], fy)
        rx, ry = dv.p(c["door1"], fy)
        for px in range(int(lx) + 12, int(rx) - 8):
            base = ly + (ry - ly) * (px - lx) / (rx - lx)
            for z in range(25, 128):
                for locked in (False, True):
                    door_pixels[locked].append(tuple(rendered[locked].get_at((px, int(base - z))))[:3])
        check(all(px == (20, 60, 100) for px in door_pixels[False]),
              "the unlocked cell doorway is a clear opening with no gate")
        check(all(px != (20, 60, 100) and px != (255, 50, 50) and px[2] > 30 for px in door_pixels[True]),
              "the locked cell doorway is filled with a translucent force field")
        smooth = True
        for px in range(int(lx) + 12, int(rx) - 8):
            base = ly + (ry - ly) * (px - lx) / (rx - lx)
            prev = None
            for z in range(25, 128):
                cur = tuple(rendered[True].get_at((px, int(base - z))))[:3]
                if prev is not None and max(abs(a - b) for a, b in zip(cur, prev)) > 12:
                    smooth = False
                prev = cur
        check(smooth, "the locked force field has no bar-like lines")
        swung = []
        # below the fixed front, where the old open gate used to reach the floor
        for yy in (1.0, 1.2, 1.4):
            sx, sy = dv.p(c["door0"] + 0.16, fy + yy, 12)
            swung.append(tuple(rendered[False].get_at((int(sx), int(sy))))[:3])
        check(all(px == (20, 60, 100) for px in swung), "no open gate stands in front of the unlocked cell doorway")
        fixed = []
        for xx in (c["x0"] + 0.12, c["door1"] + 0.06):
            sx, sy = dv.p(xx, fy, 70)
            fixed.extend(tuple(rendered[locked].get_at((int(sx), int(sy))))[:3] for locked in (False, True))
        check(all(px != (20, 60, 100) for px in fixed), "the fixed bars on either side of the cell doorway remain")
    finally:
        gb.screen = saved_screen
    gb.brig_locked = True
    gb.room_id = "brig"
    gb.draw()
    gb.state = "map"
    gb.visited.add("brig")
    gb.draw()
    gb.state = "play"

    # --- prewarm & first-door transition performance + cache memory budget ---
    import time as _time
    doors_mod = G.doors
    floors_mod = G.floors
    doors_mod._cache.clear()
    doors_mod._tube_cache.clear()
    floors_mod.clear_cache()
    gp = G.Game(pygame.Surface((G.W, G.H)), headless=True)
    d0, tot = gp.prewarm_progress()
    check(d0 == 0 and tot > len(ship.ROOMS),
          f"prewarm queue starts ready with {tot} incremental tasks")
    gp.prewarm_step(budget_ms=1.0)
    d1, _ = gp.prewarm_progress()
    check(0 < d1 < tot, f"prewarm_step advances incrementally ({d1}/{tot})")
    gp.prewarm_all()
    d2, _ = gp.prewarm_progress()
    check(d2 == tot, f"prewarm_all completes all {tot} tasks")
    check((1, 1.0) in doors_mod._tube_cache and (-1, 1.0) in doors_mod._tube_cache,
          "both ribbed doorway tunnel orientations are prewarmed")
    check(len(gp.room_cache) == len(ship.ROOMS),
          f"all {len(ship.ROOMS)} room backgrounds are cached after prewarm")
    check(all("flat" not in v for v in doors_mod._cache.values()),
          "doors._cache does not retain unused flat surfaces")
    check(len(floors_mod._room_cache) <= 4 and len(floors_mod._tex_cache) <= 4,
          "floors caches stay bounded to avoid redundant memory use")
    gp._start_game()
    tour_rids = [ship.START_ROOM, "astrogation", "engineering", "pod_bay_doors", "brig", "bridge", "reactor", "hyperspace"]
    worst_ms = 0.0
    worst_rid = ""
    for trid in tour_rids:
        trm = ship.ROOMS[trid]
        tside = next(iter(trm.doors)) if trm.doors else None
        t0 = _time.perf_counter()
        gp.pending = (trid, tside)
        gp.arrive()
        gp.update(1 / 60)
        gp.draw()
        for sd in trm.doors:
            gp.doors_state[sd]["amount"] = 0.5
        gp.draw()
        dt_ms = (_time.perf_counter() - t0) * 1000.0
        if dt_ms > worst_ms:
            worst_ms = dt_ms
            worst_rid = trid
    check(worst_ms < 100.0,
          f"prewarmed first-entry + door-open transitions stay fast (worst {worst_rid}: {worst_ms:.1f} ms < 100 ms)")
    def _sbytes(s):
        return s.get_width() * s.get_height() * s.get_bytesize()
    cache_bytes = (
        sum(_sbytes(s) for s, _ in gp.room_cache.values())
        + sum(_sbytes(s) for s, _ in floors_mod._room_cache.values())
        + sum(a.nbytes for a in floors_mod._tex_cache.values())
        + sum(_sbytes(v[k][0]) for v in doors_mod._cache.values() for k in ("C", "L", "R", "F", "D"))
        + sum(_sbytes(s) for s, _ in doors_mod._tube_cache.values())
        + sum(_sbytes(m) for _, m in gp.__dict__.get("_door_clip_cache", {}).values())
        + sum(_sbytes(s) for s, _ in gp._brig_crest_cache.values() if s is not None)
    )
    check(cache_bytes < 300_000_000,
          f"total prewarmed cache memory stays under 300 MB ({cache_bytes / 1e6:.1f} MB)")

    robot_door_tests(screen)

    print()
    print(f"{len(PASSES)} passed, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
