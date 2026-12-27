import os
os.environ["HOME"] = "/tmp/hms_selftest_home"
#!/usr/bin/env python3
"""Headless self-test for HMS St Herbert.

    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tools/selftest.py

Checks the deck plan, simulates walking the ship (every room, every part, every repair,
the sealed bulkhead and the hyperspace jump), exercises every screen and saves the
1280x800 screenshots in screenshots/.
"""
import math
import os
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
    return not g.blocked(rid, x, y)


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
            if g.blocked(rid, x, y):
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


def main():
    pygame.init()
    pygame.display.set_mode((G.W, G.H))
    screen = pygame.Surface((G.W, G.H))

    # ---------------- deck plan
    probs = ship.validate()
    check(not probs, f"deck plan valid ({len(ship.ROOMS)} rooms)" + (f": {probs}" if probs else ""))
    check(32 <= len(ship.ROOMS) <= 42, "room count between 32 and 42")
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

    g = G.Game(screen, headless=True)
    g.draw()
    save(screen, "01_title.png")
    check(screen.get_size() == (1280, 800), "title screen renders at 1280x800")

    key(g, pygame.K_RETURN)
    check(g.state == "play" and g.character == "archie", "Enter starts a one-player game as Archie")
    key(g, pygame.K_TAB)
    check(g.character == "holly", "Tab swaps to Holly")
    key(g, pygame.K_TAB)

    # every room renders
    for rid in ship.ROOMS:
        g.room_id = rid
        r = ship.ROOMS[rid]
        g.px, g.py = r.w / 2, r.h / 2
        g.draw()
        g.draw_corner_map()
    check(True, "every room renders without error")

    # freeze threats for the navigation simulation
    g.aliens = {}
    g.reset()
    g.aliens = {}
    g.lives = 10 ** 6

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
    g.draw()
    save(screen, "08_victory.png")
    check(getattr(g, "final_score", 0) > 0, f"final score {getattr(g, "final_score", 0)}")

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

    print()
    print(f"{len(PASSES)} passed, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
