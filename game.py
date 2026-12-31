#!/usr/bin/env python3
"""HMS St Herbert - an isometric flip-screen spaceship adventure starring Archie and Holly.

Inspired by Alien 8 (Ultimate Play the Game) and built in the style of Haunted Mansion.
Run:  python3 game.py
"""
from __future__ import annotations

from collections import deque
import json
import math
import os
import random
import sys
import time
import zlib

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

import ship
import scenery
import pads
import screenfit
from audio import Sounds
import doors
import floors
import bridge
import podbay
import royal

HERE = os.path.dirname(os.path.abspath(__file__))
SPRITE_DIR = os.path.join(HERE, "assets", "sprites")
CHAR_DIR = os.path.join(HERE, "assets", "characters")
ART_DIR = os.path.join(HERE, "assets", "art")
SAVE_DIR = os.path.join(os.path.expanduser("~"), ".hms_st_herbert")
SCORE_FILE = os.path.join(SAVE_DIR, "scores.json")

W, H = 1280, 800
TILE_W, TILE_H = 112, 56
WALL_H = 190          # tall bulkheads (~+44% over the original 132)
DOOR_H = 126         # doorway opening height, scaled up with the bulkheads
SLAB = 16
TOP_H = 70
BOTTOM_H = 40

BRAND = "Anderson Family - Gaming Creations"
COPYRIGHT = "\u00a9 2026 - Made in England"

LIVES = 5
CARRY_MAX = 3
PLAYER_R = 0.26
PLAYER_SPEED = 3.1
TURN_S = 0.2
STEP_MIN = 0.45
INVULN = 2.2
FADE = 0.045                # each half of the flip-screen fade (~110 ms in total)
CRYO_START = -196.0
CRYO_SECONDS = 14 * 60          # time from -196 to 0 with life-support offline
CRYO_SLOW = 0.55                # thaw rate once the Cryo Life-Support Computer is repaired
ENTRY_GRACE = 0.9           # no alien / spark damage just after walking through a door
ALIEN_DOOR_CLEAR = 1.6      # aliens keep this far away from doorway arrival tiles
DOOR_OPEN_R = 1.75          # an unlocked blast door slides open when the player is this close
DOOR_CLOSE_R = 2.35         # ... and shuts again once they are this far away (hysteresis)
DOOR_SLIDE_T = 0.42         # seconds for a door to slide fully open or shut
DOOR_ARRIVE_DELAY = 0.35    # arrival door stays open briefly before whooshing shut
DOOR_RETURN = 0.22          # moving back towards the arrival door by this much reopens it
ROBOT_DOOR_READY = 0.85     # the runaway robot drives through once the door is this far open
ROBOT_DOOR_OUT = 0.45       # how far past the wall line the robot rolls into the doorway before switching rooms
ROBOT_DOOR_IN = -0.35       # ... and where it appears, inside the doorway, in the room it enters
ROBOT_DOOR_CLEAR = 1.35     # the robot is clear of a doorway once it is this far inside the room

DIRS = ship.DIRS
FACING_ORDER = ship.FACING_ORDER
FACING_SPRITE = {"N": "ne", "E": "se", "S": "sw", "W": "nw"}
OPPOSITE = ship.OPPOSITE

TURN_KEYS = {pygame.K_LEFT: -1, pygame.K_RIGHT: 1, pygame.K_a: -1, pygame.K_d: 1}
MOVE_KEYS = {pygame.K_UP: 1, pygame.K_w: 1, pygame.K_DOWN: -1, pygame.K_s: -1}
ACTION_KEYS = (pygame.K_SPACE, pygame.K_e, pygame.K_RETURN)

KIND_LABEL = {"computer": "COMPUTERS", "electronics": "ELECTRONICS", "robot": "ROBOTS"}
PART_SHORT = {
    "circuit_board": ("Circuit", "Board"),
    "fusion_cell": ("Fusion", "Cell"),
    "spanner": ("Spanner",),
    "optical_core": ("Optical", "Core"),
    "coolant": ("Cryo", "Coolant"),
    "nav_chip": ("Nav", "Chip"),
}
KIND_TOTAL = {k: sum(1 for s in ship.SYSTEMS.values() if s["kind"] == k) for k in KIND_LABEL}

ALIEN_INFO = {
    "crab": dict(sprite="alien_crab", speed=1.5, name="conduit crab", fps=7.0),
    "jelly": dict(sprite="alien_jelly", speed=1.0, name="jelly-spore", flies=True, fps=4.5),
    "gremlin": dict(sprite="alien_gremlin", speed=1.8, name="star-gremlin", fps=6.0),
}

MAP_SHORT = {
    "bridge": "Bridge", "sensor_dome": "Sensor Dome", "astrogation": "Astrog.", "captains": "Captain",
    "forward_spine": "Forward Spine", "port_airlock": "Port Airlock", "port_cryo": "Port Cryo",
    "computer_core": "Comp Core", "starboard_cryo": "Stbd Cryo", "starboard_airlock": "Stbd Airlock",
    "port_wing": "Port Wing", "port_cryo_annex": "Port Cryo Ante", "medbay": "Medbay", "comms": "Comms",
    "crew_quarters": "Crew Quarters", "sb_cryo_annex": "Stbd Cryo Ante", "starboard_wing": "Stbd Wing",
    "port_tube": "Port Tube", "galley": "Galley", "spine_junction": "Spine Junction", "cargo": "Cargo Bay",
    "starboard_tube": "Stbd Tube", "port_conduit": "Port Conduit", "port_waist": "Port Waist", "waist": "Waist",
    "starboard_waist": "Stbd Waist", "sb_conduit": "Stbd Conduit", "port_plasma": "Port Plasma",
    "aft_spine": "Aft Spine", "sb_plasma": "Stbd Plasma", "port_stabiliser": "Port Stab.",
    "port_nacelle": "Port Nacelle", "coolant": "Coolant", "engineering": "Eng.", "robotics": "Robot Bay",
    "sb_nacelle": "Stbd Nacelle", "sb_stabiliser": "Stbd Stab.", "battery": "Battery Room",
    "reactor": "Reactor Core", "hyperspace": "Hyper Drive", "aft_store": "Aft Store",
    "pod_bay_doors": "Pod Bay Doors",
}


def load_font(size, bold=False, display=False):
    if display:
        p = "/usr/share/fonts/truetype/sand-box/google/Orbitron/Orbitron-VariableFont_wght.ttf"
        if os.path.exists(p):
            f = pygame.font.Font(p, size)
            try:
                f.set_bold(True)
            except Exception:
                pass
            return f
    p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if os.path.exists(p):
        return pygame.font.Font(p, size)
    return pygame.font.SysFont("dejavusans", size, bold=bold)


def fmt_time(s):
    s = max(0, int(s))
    return f"{s // 60}:{s % 60:02d}"


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def mix_col(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class View:
    """Projection for one room: tile coords -> screen."""

    def __init__(self, room):
        self.room = room
        w, h = room.w, room.h
        span_x = (w + h) * TILE_W / 2
        self.ox = W / 2 + (h - w) * TILE_W / 4
        floor_h = (w + h) * TILE_H / 2
        avail_top = TOP_H + 4
        avail_bot = H - BOTTOM_H - SLAB - 3
        total = floor_h + WALL_H
        self.oy = avail_top + WALL_H + max(0, (avail_bot - avail_top - total) / 2)
        self.span_x = span_x

    def p(self, x, y, z=0.0):
        return (self.ox + (x - y) * TILE_W / 2, self.oy + (x + y) * TILE_H / 2 - z)

    def depth(self, x, y):
        return x + y


# ----------------------------------------------------------------------------------------------
class Art:
    def __init__(self):
        self.spr = {}
        for f in os.listdir(SPRITE_DIR):
            if f.endswith(".png"):
                self.spr[f[:-4]] = pygame.image.load(os.path.join(SPRITE_DIR, f)).convert_alpha()
        self.chars = {}
        self.anchor = {}
        for c in ("archie", "holly"):
            meta = json.load(open(os.path.join(CHAR_DIR, f"{c}_walk.json")))
            scale = 0.8
            for d in ("ne", "nw", "se", "sw"):
                st = pygame.image.load(os.path.join(CHAR_DIR, f"{c}_{d}.png")).convert_alpha()
                wk = pygame.image.load(os.path.join(CHAR_DIR, f"{c}_{d}_walk.png")).convert_alpha()
                fw, fh = meta["size"]
                frames = [wk.subsurface((i * fw, 0, fw, fh)).copy() for i in range(meta["frames"])]
                def sc(s):
                    return pygame.transform.smoothscale(s, (max(1, round(s.get_width() * scale)), max(1, round(s.get_height() * scale))))
                self.chars[(c, d, "stand")] = sc(st)
                self.chars[(c, d, "walk")] = [sc(fr) for fr in frames]
                ax, ay = meta["facings"][d]["anchor"]
                self.anchor[(c, d)] = (ax * scale, ay * scale)
        self.alien_frames = {}
        for species, info in ALIEN_INFO.items():
            frames = []
            i = 0
            while True:
                fp = os.path.join(SPRITE_DIR, f"{info['sprite']}_{i}.png")
                if not os.path.exists(fp):
                    break
                frames.append(pygame.image.load(fp).convert_alpha())
                i += 1
            self.alien_frames[species] = frames
        self.crest = None
        cp = os.path.join(ART_DIR, "rsf_crest.png")
        if os.path.exists(cp):
            self.crest = pygame.image.load(cp).convert_alpha()
        self.title = None
        tp = os.path.join(ART_DIR, "title_ship.jpg")
        if os.path.exists(tp):
            self.title = pygame.image.load(tp).convert()

    def char(self, c, facing, frame=None):
        d = FACING_SPRITE[facing]
        if frame is None:
            return self.chars[(c, d, "stand")], self.anchor[(c, d)]
        return self.chars[(c, d, "walk")][frame % 8], self.anchor[(c, d)]


# ----------------------------------------------------------------------------------------------
class Alien:
    def __init__(self, species, x, y, rng):
        self.species = species
        self.x, self.y = x, y
        self.rng = rng
        a = rng.uniform(0, math.tau)
        self.dx, self.dy = math.cos(a), math.sin(a)
        self.t = rng.uniform(0, 6)
        self.turn_t = rng.uniform(1, 3)
        self.calm = 0.0

    def update(self, dt, game, room):
        self.t += dt
        info = ALIEN_INFO[self.species]
        sp = info["speed"] * (0.35 if self.calm > 0 else 1.0)
        self.calm = max(0.0, self.calm - dt)
        px, py = game.px, game.py
        dist = math.hypot(px - self.x, py - self.y)
        if self.species == "gremlin" and dist < 3.2 and self.calm <= 0:
            if dist > 1e-3:
                self.dx, self.dy = (px - self.x) / dist, (py - self.y) / dist
        elif self.species == "crab" and dist < 2.6 and self.calm <= 0:
            if dist > 1e-3:
                self.dx, self.dy = (px - self.x) / dist, (py - self.y) / dist
            sp *= 1.25
        else:
            self.turn_t -= dt
            if self.turn_t <= 0:
                self.turn_t = self.rng.uniform(1.2, 3.0)
                a = self.rng.uniform(0, math.tau)
                self.dx, self.dy = math.cos(a), math.sin(a)
        nx, ny = self.x + self.dx * sp * dt, self.y + self.dy * sp * dt
        if game.blocked(room, nx, self.y, 0.25, aliens=True):
            self.dx = -self.dx
            nx = self.x
        if game.blocked(room, self.x, ny, 0.25, aliens=True):
            self.dy = -self.dy
            ny = self.y
        self.x, self.y = nx, ny


class PatrolRobot:
    def __init__(self, sid, room, x, y):
        self.sid = sid
        self.room = room
        self.x, self.y = x, y
        self.dir = 1
        self.axis = 0
        self.t = 0.0

    def update(self, dt, game):
        self.t += dt
        sp = 1.2
        if self.axis == 0:
            nx = self.x + self.dir * sp * dt
            if game.blocked(self.room, nx, self.y, 0.4, aliens=True, ignore_robots=True):
                self.dir = -self.dir
            else:
                self.x = nx
        # calm aliens nearby
        for a in game.aliens.get(self.room, []):
            if math.hypot(a.x - self.x, a.y - self.y) < 2.2:
                a.calm = 2.5
                d = math.hypot(a.x - self.x, a.y - self.y) or 1
                a.dx, a.dy = (a.x - self.x) / d, (a.y - self.y) / d


# ----------------------------------------------------------------------------------------------

GIBBERISH = (
    "BZZT-KRRK!", "VRRP 0x??", "KLONK-EEE!", "0101 ERR?", "WHRRR-ZZT",
    "GL1TCH//", "NZZK POP", "ERR-BEEP", "KRZZT 404", "BLRP-TKTK",
    "ZZAP? NO", "FZZT-OOK", "RBT MAL-", "QWER-ZZ", "PING? PONG!",
)


class RunawayRobot:
    """A malfunctioning robot that wanders the whole ship, even rooms the player is not in.

    It paths from room to room through the doors, sparks and glitches, babbles gibberish,
    and is solid, so it gets in the way. It never hurts the player.
    """

    R = 0.36

    def __init__(self, room, x, y, rng):
        self.room = room
        self.x, self.y = x, y
        self.rng = rng
        self.t = 0.0
        self.route = []          # rooms still to visit, next first
        self.target = None       # (x, y) local goal
        self.path = []           # local waypoints
        self.goal_kind = None    # "door" or "wander"
        self.next_room = None
        self.exit_side = None
        self.say_t = rng.uniform(1.0, 2.5)
        self.bubble = ""
        self.bubble_t = 0.0
        self.babble = 0
        self.stuck_t = 0.0
        self.follow_detour = 0.0
        self.glitch_t = 0.0
        self.facing = 1
        self.visited = {room}
        self.speed = 1.15
        self.door_phase = None   # None, "wait" (at a closed door), "pass" (driving through) or "clear" (rolling in)
        self.door_from = None    # room the robot is leaving
        self.door_side = None    # side of that room's doorway
        self.door_to = None      # room the robot is entering
        self.door_to_side = None
        self.door_follow = False # crossing while bolted and following the player
        self.door_wait_t = 0.0

    # -------------------------------------------------------------- routing
    def _choose_route(self, game):
        rooms = [rid for rid in ship.reachable(ship.START_ROOM, unlocked=game.unlocked) if rid != self.room]
        if not rooms:
            self.route = []
            return
        goal = self.rng.choice(rooms)
        path = ship.path(self.room, goal, unlocked=game.unlocked) or []
        self.route = path[1:]

    def _door_point(self, rid, side, inset=0.62):
        room = ship.ROOMS[rid]
        a, b = room.door_span(side)
        mid = (a + b) / 2
        if side == "N":
            return mid, inset
        if side == "S":
            return mid, room.h - inset
        if side == "W":
            return inset, mid
        return room.w - inset, mid

    def _side_to(self, rid, nxt):
        for side, (b, _) in ship.ROOMS[rid].doors.items():
            if b == nxt:
                return side
        return None

    def _free(self, game, rid, x, y):
        saved = game.runaway
        game.runaway = None
        try:
            # aliens=False so doorway arrival tiles stay usable; the robot has to reach the doors
            return not game.blocked(rid, x, y, self.R, aliens=False, ignore_robots=True)
        finally:
            game.runaway = saved

    def _plan_local(self, game, tx, ty):
        """Coarse grid path from the robot to (tx, ty) inside its room."""
        rid = self.room
        room = ship.ROOMS[rid]
        step = 0.32
        nx = max(2, int(room.w / step))
        ny = max(2, int(room.h / step))

        def cell(x, y):
            return (min(nx - 1, max(0, int(x / step))), min(ny - 1, max(0, int(y / step))))

        def pos(c):
            return (c[0] + 0.5) * step, (c[1] + 0.5) * step

        start = cell(self.x, self.y)
        goal = cell(tx, ty)
        free = set()
        for i in range(nx):
            for j in range(ny):
                x, y = pos((i, j))
                if self._free(game, rid, x, y):
                    free.add((i, j))
        free.add(start)
        if goal not in free:
            # nearest free cell to the goal
            best, bd = None, 1e9
            for c in free:
                x, y = pos(c)
                d = math.hypot(x - tx, y - ty)
                if d < bd:
                    best, bd = c, d
            if best is None:
                self.path = [(tx, ty)]
                return
            goal = best
        prev = {start: None}
        q = [start]
        while q:
            cur = q.pop(0)
            if cur == goal:
                break
            i, j = cur
            for c in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if c in free and c not in prev and 0 <= c[0] < nx and 0 <= c[1] < ny:
                    prev[c] = cur
                    q.append(c)
        if goal not in prev:
            self.path = [(tx, ty)]
            return
        cells = []
        cur = goal
        while cur is not None:
            cells.append(cur)
            cur = prev[cur]
        cells.reverse()
        pts = [pos(c) for c in cells[1:]]
        pts.append((tx, ty))
        self.path = pts

    def _set_goal(self, game):
        if not self.route:
            self._choose_route(game)
        if self.route:
            nxt = self.route[0]
            side = self._side_to(self.room, nxt)
            if side is None or (side in ship.ROOMS[self.room].locked and not game.unlocked):
                self.route = []
                self._choose_route(game)
                if not self.route:
                    self._wander(game)
                    return
                nxt = self.route[0]
                side = self._side_to(self.room, nxt)
            self.next_room = nxt
            self.exit_side = side
            self.target = self._door_point(self.room, side)
            self.goal_kind = "door"
        else:
            self._wander(game)
            return
        self._plan_local(game, *self.target)

    def _wander(self, game):
        room = ship.ROOMS[self.room]
        for _ in range(30):
            x = self.rng.uniform(1.0, room.w - 1.0)
            y = self.rng.uniform(1.0, room.h - 1.0)
            if self._free(game, self.room, x, y):
                self.target = (x, y)
                self.goal_kind = "wander"
                self._plan_local(game, x, y)
                return
        self.target = (self.x, self.y)
        self.path = []
        self.goal_kind = "wander"

    def _cross(self, game):
        nxt = self.next_room
        side = self.exit_side
        if nxt is None or side is None:
            self.route = []
            return
        target_side = ship.ROOMS[self.room].doors[side][1]
        self.room = nxt
        self.visited.add(nxt)
        self.x, self.y = self._door_point(nxt, target_side, inset=0.8)
        if self.route and self.route[0] == nxt:
            self.route.pop(0)
        self.next_room = None
        self.exit_side = None
        self.path = []
        self.target = None
        # sometimes linger and potter about before moving on
        if not getattr(game, "bolt_fitted", False) and self.rng.random() < 0.45:
            self._wander(game)

    def update(self, dt, game):
        self.t += dt
        if getattr(game, "brig_locked", False) or getattr(game, "robot_held", False):
            self.door_phase = None
            self._stay_in_cell(dt, game)
            return
        if getattr(game, "bolt_fitted", False):
            self._follow_player(dt, game)
            self._babble(dt, game)
            return
        self.glitch_t = max(0.0, self.glitch_t - dt)
        if self.rng.random() < dt * 0.7:
            self.glitch_t = self.rng.uniform(0.08, 0.22)
        self.bubble_t = max(0.0, self.bubble_t - dt)
        self.say_t -= dt
        if self.say_t <= 0:
            self.say_t = self.rng.uniform(2.2, 4.2)
            self.bubble = self.rng.choice(GIBBERISH)
            self.bubble_t = 1.8
            self.babble = self.rng.randrange(3)
            if self.room == game.room_id and game.state == "play":
                game.snd.play(f"robot_babble_{self.babble}", 0.55)

        if self.target is None or (not self.path and self.goal_kind != "door"):
            self._set_goal(game)
        if self.door_phase:
            self._drive_door(dt, game)
            return
        if not self.path:
            if self.goal_kind == "door" and self.target and math.hypot(self.target[0] - self.x, self.target[1] - self.y) < 0.7:
                self._begin_door(game, self.next_room, self.exit_side)
                return
            else:
                self.target = None
            return

        tx, ty = self.path[0]
        dx, dy = tx - self.x, ty - self.y
        dist = math.hypot(dx, dy)
        if dist < 0.12:
            self.path.pop(0)
            if not self.path and self.goal_kind == "door":
                self._begin_door(game, self.next_room, self.exit_side)
            elif not self.path:
                self.target = None
            return
        sp = self.speed * (1.35 if self.glitch_t > 0 else 1.0)
        step = min(dist, sp * dt)
        nx = self.x + dx / dist * step
        ny = self.y + dy / dist * step
        if abs(dx) > 0.05:
            self.facing = 1 if dx - dy > 0 else -1
        moved = False
        if self._free(game, self.room, nx, ny) or self.goal_kind == "door":
            # near a door the lane is kept clear; still refuse props
            if self._free(game, self.room, nx, self.y):
                self.x = nx
                moved = True
            if self._free(game, self.room, self.x, ny):
                self.y = ny
                moved = True
        if not moved:
            self.stuck_t += dt
            if self.stuck_t > 0.6:
                self.stuck_t = 0.0
                self.path = []
                self.target = None
                self.route = []
        else:
            self.stuck_t = 0.0
        self._shove(game)

    def _shove(self, game):
        if self.room != game.room_id or game.state != "play":
            return
        dx, dy = game.px - self.x, game.py - self.y
        d = math.hypot(dx, dy)
        need = self.R + PLAYER_R + 0.02
        if d >= need:
            return
        if d < 1e-3:
            dx, dy, d = 1.0, 0.0, 1.0
        push = need - d
        ux, uy = dx / d, dy / d
        px, py = game.px + ux * push, game.py + uy * push
        if not game.blocked(game.room_id, px, py):
            game.px, game.py = px, py
        else:
            # player is against something; step the robot back instead
            bx, by = self.x - ux * push, self.y - uy * push
            if self._free(game, self.room, bx, by):
                self.x, self.y = bx, by



    def _babble(self, dt, game):
        self.glitch_t = max(0.0, self.glitch_t - dt)
        if self.rng.random() < dt * 0.7:
            self.glitch_t = self.rng.uniform(0.08, 0.22)
        self.bubble_t = max(0.0, self.bubble_t - dt)
        self.say_t -= dt
        if self.say_t <= 0:
            self.say_t = self.rng.uniform(2.2, 4.2)
            self.bubble = self.rng.choice(GIBBERISH)
            self.bubble_t = 1.8
            self.babble = self.rng.randrange(3)
            if self.room == game.room_id and game.state == "play":
                game.snd.play(f"robot_babble_{self.babble}", 0.55)

    def _stay_in_cell(self, dt, game):
        self.room = "brig"
        self._babble(dt, game)
        # potter about inside the cell, never leaving it
        c = ship.BRIG_CELL
        if self.target is None or not self.path:
            for _ in range(20):
                x = self.rng.uniform(c["x0"] + 1.6, c["x1"] - 1.8)
                y = self.rng.uniform(c["y0"] + 1.4, c["y1"] - 1.8)
                if ship.in_brig_cell(x, y, 0.4):
                    self.target = (x, y)
                    self.path = [(x, y)]
                    break
            else:
                self.path = []
                return
        if self.y > c["y1"] - 1.3:
            # drift back from the cell door so the doorway never stays blocked
            self.target = (self.x, c["y1"] - 2.0)
            self.path = [self.target]
        tx, ty = self.path[0]
        dx, dy = tx - self.x, ty - self.y
        dist = math.hypot(dx, dy)
        if dist < 0.1:
            self.path = []
            self.target = None
            return
        step = min(dist, 0.55 * dt)
        nx = self.x + dx / dist * step
        ny = self.y + dy / dist * step
        if ship.in_brig_cell(nx, ny, 0.38) or (ship.in_brig_cell(nx, ny, 0.05) and ny < self.y):
            self.x, self.y = nx, ny
        else:
            self.path = []
            self.target = None

    def _step_toward(self, game, tx, ty, dt, speed=None):
        dx, dy = tx - self.x, ty - self.y
        dist = math.hypot(dx, dy)
        if dist < 0.08:
            return True
        sp = self.speed if speed is None else speed
        step = min(dist, sp * dt)
        nx = self.x + dx / dist * step
        ny = self.y + dy / dist * step
        if abs(dx) > 0.05:
            self.facing = 1 if dx - dy > 0 else -1
        moved = False
        if self._free(game, self.room, nx, self.y):
            self.x = nx
            moved = True
        if self._free(game, self.room, self.x, ny):
            self.y = ny
            moved = True
        return moved

    def _line_blocked(self, game, tx, ty):
        """True if the straight line from the robot to (tx, ty) crosses a solid."""
        dist = math.hypot(tx - self.x, ty - self.y)
        n = max(1, int(dist / 0.12))
        for i in range(1, n):
            x = self.x + (tx - self.x) * i / n
            y = self.y + (ty - self.y) * i / n
            if not self._free(game, self.room, x, y):
                return True
        return False

    def _follow_player(self, dt, game):
        """Bolted: trail the player through the ship, then wait once inside the cell."""
        if self.room == "brig" and ship.in_brig_cell(self.x, self.y, 0.15):
            game.robot_held = True
            game.say("The runaway robot is inside the cell! Use the security console to lock it in.", 3.6)
            self.target = None
            self.path = []
            return
        if self.door_phase:
            self._drive_door(dt, game)
            return
        if self.room == game.room_id:
            d = math.hypot(game.px - self.x, game.py - self.y)
            if d > 0.95:
                if self.room == "brig" and self.follow_detour > 0 and self.goal_kind == "trail" and self.path:
                    moved = False          # keep following the detour instead of pushing into the wall
                else:
                    moved = self._step_toward(game, game.px, game.py, dt, 1.55)
                if self.room == "brig" and self._line_blocked(game, game.px, game.py):
                    moved = False          # sliding along the partition still counts as moving, but the way is blocked
                if self.room == "brig" and (not moved or self.follow_detour > 0):
                    # the partition and bars can stand between the robot and the player:
                    # walk a planned route round them instead of pushing straight at the player
                    self.follow_detour = 0.8 if not moved else max(0.0, self.follow_detour - dt)
                    if (not self.path or self.goal_kind != "trail" or self.target is None
                            or math.hypot(self.target[0] - game.px, self.target[1] - game.py) > 0.6):
                        self.goal_kind = "trail"
                        self.target = (game.px, game.py)
                        self._plan_local(game, game.px, game.py)
                    if self.path:
                        wx, wy = self.path[0]
                        if math.hypot(wx - self.x, wy - self.y) < 0.12:
                            self.path.pop(0)
                        else:
                            self._step_toward(game, wx, wy, dt, 1.55)
                elif self.room != "brig":
                    self.follow_detour = 0.0
            self._shove(game)
            return
        if self.door_phase:
            self._drive_door(dt, game)
            return
        # head for the door that leads towards the player's room
        route = ship.path(self.room, game.room_id, unlocked=game.unlocked) or []
        if len(route) < 2:
            return
        nxt = route[1]
        side = self._side_to(self.room, nxt)
        if side is None:
            return
        tx, ty = self._door_point(self.room, side)
        if math.hypot(tx - self.x, ty - self.y) < 0.55:
            self.next_room = nxt
            self.exit_side = side
            self.route = route[1:]
            self._begin_door(game, nxt, side, follow=True)
            return
        if (not self.path or self.goal_kind != "follow" or self.next_room != nxt
                or self.target is None or math.hypot(self.target[0] - tx, self.target[1] - ty) > 0.2):
            self.goal_kind = "follow"
            self.next_room = nxt
            self.exit_side = side
            self.target = (tx, ty)
            self._plan_local(game, tx, ty)
        if self.path:
            wx, wy = self.path[0]
            if math.hypot(wx - self.x, wy - self.y) < 0.12:
                self.path.pop(0)
            else:
                self._step_toward(game, wx, wy, dt, 1.55)
        else:
            self._step_toward(game, tx, ty, dt, 1.55)

    # -------------------------------------------------------------- blast doors
    @staticmethod
    def _axis(rid, side):
        """(axis, wall coordinate, outward sign) for the doorway on this side."""
        room = ship.ROOMS[rid]
        if side == "N":
            return 1, 0.0, -1
        if side == "S":
            return 1, float(room.h), 1
        if side == "W":
            return 0, 0.0, -1
        return 0, float(room.w), 1

    def _depth(self, rid, side):
        """Distance into the room from the wall line of the doorway (negative = out in the doorway)."""
        axis, wall, out = self._axis(rid, side)
        c = self.x if axis == 0 else self.y
        return -(c - wall) * out

    def _set_depth(self, rid, side, depth, lateral=None):
        axis, wall, out = self._axis(rid, side)
        c = wall - out * depth
        room = ship.ROOMS[rid]
        a, b = room.door_span(side)
        lat = (a + b) / 2 if lateral is None else lateral
        if axis == 0:
            self.x, self.y = c, lat
        else:
            self.x, self.y = lat, c

    def _lateral(self, rid, side):
        axis, _, _ = self._axis(rid, side)
        return self.y if axis == 0 else self.x

    def _begin_door(self, game, nxt, side, follow=False):
        """Reached a doorway: stop in front of it and ask for it to open."""
        if nxt is None or side is None or side not in ship.ROOMS[self.room].doors:
            self.route = []
            self.target = None
            return
        if not game.door_open(ship.ROOMS[self.room], side):
            # sealed bulkhead: the robot cannot pass a door the player cannot
            self.route = []
            self.target = None
            self.path = []
            return
        self.door_phase = "wait"
        self.door_from = self.room
        self.door_side = side
        self.door_to = ship.ROOMS[self.room].doors[side][0]
        self.door_to_side = ship.ROOMS[self.room].doors[side][1]
        self.door_follow = follow
        self.door_wait_t = 0.0
        self.next_room = self.door_to
        self.exit_side = side
        self.path = []

    def _end_door(self):
        self.door_phase = None
        self.door_from = self.door_side = self.door_to = self.door_to_side = None

    def _drive_door(self, dt, game):
        """Wait for the blast door, drive through it and roll clear on the other side."""
        phase = self.door_phase
        if phase == "wait":
            rid, side = self.door_from, self.door_side
            if self.room != rid or not game.door_open(ship.ROOMS[rid], side):
                self._end_door()
                self.route = []
                self.target = None
                return
            self.door_wait_t += dt
            if game.robot_doorway_amount(rid, side) < ROBOT_DOOR_READY:
                if self.door_wait_t > 6.0:      # never wait forever
                    self._end_door()
                    self.route = []
                    self.target = None
                return
            self.door_phase = "pass"
            phase = "pass"
        sp = self.speed * (1.35 if self.glitch_t > 0 else 1.0)
        if phase == "pass":
            rid, side = self.door_from, self.door_side
            depth = self._depth(rid, side)
            lat = self._lateral(rid, side)
            a, b = ship.ROOMS[rid].door_span(side)
            lat += max(-sp * dt, min(sp * dt, (a + b) / 2 - lat))
            depth -= sp * dt
            if depth <= -ROBOT_DOOR_OUT:
                # through the doorway: appear just inside it on the other side
                self.room = self.door_to
                self.visited.add(self.room)
                if self.route and self.route[0] == self.room:
                    self.route.pop(0)
                self.next_room = None
                self.exit_side = None
                self.path = []
                self.target = None
                self._set_depth(self.room, self.door_to_side, ROBOT_DOOR_IN)
                self.door_phase = "clear"
                return
            self._set_depth(rid, side, depth, lat)
            axis, _, out = self._axis(rid, side)
            if axis == 0:
                self.facing = 1 if out > 0 else -1
            return
        if phase == "clear":
            rid, side = self.door_to, self.door_to_side
            if self.room != rid:
                self._end_door()
                return
            depth = self._depth(rid, side) + sp * dt
            ox, oy = self.x, self.y
            self._set_depth(rid, side, depth)
            if depth > 0.0 and not self._free(game, rid, self.x, self.y):
                # A prop stands in front of this door (the Galley's west door):
                # stop here if already inside and let normal pathfinding go round it.
                self.x, self.y = ox, oy
                d = self._depth(rid, side)
                while d + 0.02 < depth:
                    self._set_depth(rid, side, d + 0.02)
                    if not self._free(game, rid, self.x, self.y):
                        self._set_depth(rid, side, d)
                        break
                    d += 0.02
                if d < ROBOT_DOOR_CLEAR:
                    self._set_depth(rid, side, d if d >= 0 else 0.0)
                depth = ROBOT_DOOR_CLEAR
            if depth >= ROBOT_DOOR_CLEAR:
                follow = self.door_follow
                self._end_door()
                # sometimes linger and potter about before moving on
                if not follow and not getattr(game, "bolt_fitted", False) and self.rng.random() < 0.45:
                    self._wander(game)
            return


class Game:
    def __init__(self, screen, headless=False):
        self.screen = screen
        self.headless = headless
        self.art = Art()
        self.snd = Sounds()
        self.fonts = {
            "hud": load_font(20, bold=True),
            "small": load_font(15),
            "smallb": load_font(15, bold=True),
            "room": load_font(24, bold=True),
            "title": load_font(84, display=True),
            "sub": load_font(30, display=True),
            "big": load_font(48, display=True),
            "mid": load_font(22, bold=True),
        }
        self.rng = random.Random()
        self.state = "title"
        self.pick = 0
        self.title_t = 0.0
        self.direct = False
        self.scores = self.load_scores()
        self.room_cache = {}
        self.pads = None               # pads.Pads, set by main(); tests may attach synthetic pads
        self.zenstation = os.environ.get("ZENSTATION", "").strip() == "1"
        self._menu_repeat = pads.MenuRepeat()
        self._pad_ctx = None
        self.name_cursor = 0
        self.stars = [(self.rng.randrange(W), self.rng.randrange(H), self.rng.uniform(0.3, 1.0)) for _ in range(220)]
        self._brig_crest_cache = {}
        self.reset()
        self._init_prewarm()

    # ---------------------------------------------------------------- persistence
    def load_scores(self):
        try:
            with open(SCORE_FILE) as f:
                return json.load(f)
        except Exception:
            return []

    def save_scores(self):
        try:
            os.makedirs(SAVE_DIR, exist_ok=True)
            with open(SCORE_FILE, "w") as f:
                json.dump(self.scores[:10], f)
        except Exception:
            pass

    # ---------------------------------------------------------------- game setup
    def reset(self):
        self.room_id = ship.START_ROOM
        r = ship.ROOMS[self.room_id]
        self.px, self.py = r.w / 2, r.h / 2 + 0.5
        self.facing = "N"
        self.character = "archie" if self.pick == 0 else "holly"
        self.lives = LIVES
        self.score = 0
        self.inv = []
        self.parts = [dict(part=p, room=rm, x=x, y=y, taken=False) for p, rm, x, y in ship.PARTS]
        self.fixed = {sid: False for sid in ship.SYSTEMS}
        self.unlocked = False
        self.visited = {self.room_id}
        self.elapsed = 0.0
        self.cryo_warm = 0.0            # seconds of thaw accumulated (scaled)
        self.invuln = 0.0
        self.grace = ENTRY_GRACE
        self.walk_phase = 0.0
        self.walking = False
        self.step_credit = 0.0
        self.turn_timer = 0.0
        self.turn_held = 0
        self.msg = ""
        self.msg_t = 0.0
        self.popups = []
        self.fade = 0.0
        self.fade_dir = 0
        self.pending = None
        self.entry_side = None
        self.entry_pos = None
        self.doors_state = {}
        self.door_room = None
        self.robot_doors = {}
        self.reset_doors()
        self.aliens = {}
        for rid, lst in ship.ALIENS.items():
            self.aliens[rid] = [Alien(sp, x, y, self.rng) for sp, x, y in lst]
        self.robots = []
        self.runaway = self.spawn_runaway()
        self.robot_doors = {}          # logical blast-door positions for the runaway robot, per doorway
        self.brig_locked = False
        self.bolt_taken = False
        self.bolt_fitted = False
        self.robot_held = False
        self.brig_done = False
        self.effects = []
        self.healed_here = False
        self.warn_t = 0.0
        self.chirp_t = 4.0
        self.step_t = 0.0
        self.victory_t = 0.0
        self.end_reason = ""
        self.name_entry = ""
        self.entering_name = False
        self.map_from = None
        self.paused_from = "play"
        self.time_bonus = 0
        self.say("The crew are frozen and slowly thawing. Repair every system and reach the Bridge!", 5.0)

    # ---------------------------------------------------------------- prewarm
    def _init_prewarm(self):
        """Build an incremental prewarm queue so doors and rooms are ready before first entry.

        Order:
        1. Essential: both ribbed door tunnel orientations + START_ROOM (background & doors).
        2. BFS outward from START_ROOM across all rooms, splitting floor texture generation,
           room background rendering, and each unique door piece into small steps so the
           title screen stays responsive and the music never stutters.
        """
        tasks = []
        seen_pieces = set()

        # 1. Ribbed door tunnels (used on every back-wall N/W door open; only 2 keys total)
        tasks.append(lambda: doors.tube(1, 1.0))
        tasks.append(lambda: doors.tube(-1, 1.0))

        # BFS order outward from START_ROOM
        order = []
        seen = {ship.START_ROOM}
        q = deque([ship.START_ROOM])
        while q:
            rid = q.popleft()
            order.append(rid)
            for nxt, _ in ship.ROOMS[rid].doors.values():
                if nxt not in seen:
                    seen.add(nxt)
                    q.append(nxt)
        for rid in ship.ROOMS:
            if rid not in seen:
                seen.add(rid)
                order.append(rid)

        def add_room_tasks(rid):
            rm = ship.ROOMS[rid]
            style = floors.style_for(rm)
            seed = zlib.crc32(str(rid).encode()) % 1000
            tasks.append(lambda st=style, w=rm.w, h=rm.h, sd=seed: floors.deck_texture(st, w, h, seed=sd))
            tasks.append(lambda r=rid: self.room_background(r))
            lbl = self.door_label(rm)
            v = View(rm)
            for side in rm.doors:
                orient = doors.orient_of(side)
                shade_k = 1.0 if side in ("N", "S") else 0.86
                locked = side in rm.locked
                pkey = (orient, locked, lbl, shade_k)
                if pkey not in seen_pieces:
                    seen_pieces.add(pkey)
                    tasks.append(lambda o=orient, lk=locked, lb=lbl, sk=shade_k: doors.pieces(o, lk, lb, sk))
                if locked:
                    # Also prewarm unlocked variant for rooms with a locked door
                    pkey_u = (orient, False, lbl, shade_k)
                    if pkey_u not in seen_pieces:
                        seen_pieces.add(pkey_u)
                        tasks.append(lambda o=orient, lb=lbl, sk=shade_k: doors.pieces(o, False, lb, sk))
                tasks.append(lambda vv=v, rr=rm, sd=side: self.door_clip(vv, rr, sd))
            if rid == "pod_bay_doors":
                tasks.append(lambda: podbay._pod_sprite())
            elif rid == "hyperspace":
                tasks.append(lambda: self.hyperdrive_image())
            elif rid == "brig":
                tasks.append(lambda vv=v: self._brig_crest_surface(vv))

        add_room_tasks(ship.START_ROOM)
        self._prewarm_essential_count = len(tasks)
        for rid in order[1:]:
            add_room_tasks(rid)
        self._prewarm_tasks = tasks
        self._prewarm_idx = 0

    def prewarm_progress(self):
        return self._prewarm_idx, len(self._prewarm_tasks)

    def prewarm_step(self, budget_ms=6.0):
        """Run small prewarm tasks within a frame time budget. Returns True when complete."""
        tasks = self._prewarm_tasks
        n = len(tasks)
        if self._prewarm_idx >= n:
            return True
        deadline = time.perf_counter() + budget_ms / 1000.0
        while self._prewarm_idx < n:
            tasks[self._prewarm_idx]()
            self._prewarm_idx += 1
            if time.perf_counter() >= deadline:
                break
        return self._prewarm_idx >= n

    def prewarm_essential(self):
        """Ensure door tunnels and the starting room are warm before gameplay begins."""
        tasks = self._prewarm_tasks
        limit = min(self._prewarm_essential_count, len(tasks))
        while self._prewarm_idx < limit:
            tasks[self._prewarm_idx]()
            self._prewarm_idx += 1

    def prewarm_all(self):
        """Complete all remaining prewarm tasks synchronously."""
        tasks = self._prewarm_tasks
        n = len(tasks)
        while self._prewarm_idx < n:
            tasks[self._prewarm_idx]()
            self._prewarm_idx += 1

    # ---------------------------------------------------------------- helpers
    def say(self, text, t=3.2):
        self.msg, self.msg_t = text, t

    def popup(self, text, col=(255, 230, 120)):
        self.popups.append([text, self.px, self.py, 1.3, col])

    @property
    def room(self):
        return ship.ROOMS[self.room_id]

    def counts(self):
        out = {}
        for k in KIND_LABEL:
            out[k] = sum(1 for sid, s in ship.SYSTEMS.items() if s["kind"] == k and self.fixed[sid])
        return out

    def all_online(self):
        return all(self.fixed.values())

    def cryo_temp(self):
        frac = min(1.0, self.cryo_warm / CRYO_SECONDS)
        return CRYO_START + (0 - CRYO_START) * frac

    def cryo_remaining(self):
        rate = CRYO_SLOW if self.fixed["cryo_support"] else 1.0
        return max(0.0, (CRYO_SECONDS - self.cryo_warm) / rate)

    def door_open(self, room, side):
        return side not in room.locked or self.unlocked

    # ---------------------------------------------------------------- blast doors
    def reset_doors(self, arrival=None):
        """Closed doors for the current room; the arrival doorway starts open and
        whooshes shut behind the player as they step into the room."""
        self.door_room = self.room_id
        self.doors_state = {}
        for side in self.room.doors:
            st = dict(amount=0.0, want=False, latch=False, latch_d=0.0, delay=0.0, moving=0)
            if side == arrival:
                st.update(amount=1.0, latch=True, delay=DOOR_ARRIVE_DELAY,
                          latch_d=self.door_distance(self.room, side))
            elif (getattr(self, "robot_doors", None) and not self.door_locked(self.room, side)
                  and self.robot_holds_door(self.room_id, side)):
                # Enter another room while the robot is using one of its doors:
                # keep that door as far open as it already was.
                amount = self.robot_doors.get(self.doorway_key(self.room_id, side), 0.0)
                st.update(amount=amount, want=True, moving=1 if 0.0 < amount < 1.0 else 0)
            self.doors_state[side] = st

    def door_distance(self, room, side):
        a, b = room.door_span(side)
        mid = (a + b) / 2
        cx, cy = {"N": (mid, 0.0), "S": (mid, float(room.h)),
                  "W": (0.0, mid), "E": (float(room.w), mid)}[side]
        return math.hypot(self.px - cx, self.py - cy)

    def door_amount(self, side):
        st = self.doors_state.get(side)
        return st["amount"] if st else 0.0

    def door_locked(self, room, side):
        return not self.door_open(room, side)

    @staticmethod
    def doorway_key(rid, side):
        "One key per physical doorway, shared by the rooms on either side."
        nxt, tside = ship.ROOMS[rid].doors[side]
        return tuple(sorted(((rid, side), (nxt, tside))))

    def robot_holds_door(self, rid, side):
        "True while the runaway robot is waiting at, driving through or clearing this doorway."
        rb = getattr(self, "runaway", None)
        if rb is None or not rb.door_phase or side not in ship.ROOMS[rid].doors:
            return False
        if rb.door_phase == "wait" and not self.door_open(ship.ROOMS[rb.door_from], rb.door_side):
            return False
        key = self.doorway_key(rid, side)
        return key == self.doorway_key(rb.door_from, rb.door_side)

    def robot_doorway_amount(self, rid, side):
        """How far open a doorway is: the visible door if the player is in either room,
        otherwise the logical position kept for the off-screen robot."""
        if self.door_room == self.room_id:
            if rid == self.room_id and side in self.doors_state:
                return self.doors_state[side]["amount"]
            nxt, tside = ship.ROOMS[rid].doors[side]
            if nxt == self.room_id and tside in self.doors_state:
                return self.doors_state[tside]["amount"]
        return self.robot_doors.get(self.doorway_key(rid, side), 0.0)

    def update_robot_doors(self, dt):
        """Keep logical door positions for every doorway, with the same slide timing.
        Doorways beside the player follow the visible doors; the others open for the
        robot and shut behind it silently."""
        live = self.door_room == self.room_id
        seen = set()
        for rid, room in ship.ROOMS.items():
            for side in room.doors:
                key = self.doorway_key(rid, side)
                if key in seen:
                    continue
                seen.add(key)
                nxt, tside = room.doors[side]
                if live and rid == self.room_id and side in self.doors_state:
                    self.robot_doors[key] = self.doors_state[side]["amount"]
                    continue
                if live and nxt == self.room_id and tside in self.doors_state:
                    self.robot_doors[key] = self.doors_state[tside]["amount"]
                    continue
                amt = self.robot_doors.get(key, 0.0)
                want = self.door_open(room, side) and self.robot_holds_door(rid, side)
                if want:
                    amt = min(1.0, amt + dt / DOOR_SLIDE_T)
                else:
                    amt = max(0.0, amt - dt / DOOR_SLIDE_T)
                self.robot_doors[key] = amt

    def update_doors(self, dt):
        if self.door_room != self.room_id or set(self.doors_state) != set(self.room.doors):
            self.reset_doors()
        room = self.room
        for side, st in self.doors_state.items():
            d = self.door_distance(room, side)
            if self.door_locked(room, side):
                st["want"] = False
                st["latch"] = False
            else:
                if st["latch"]:
                    # arrival door: stays committed to closing until the player has walked
                    # away, or turns back towards the door to leave again
                    if d > DOOR_CLOSE_R or d < st["latch_d"] - DOOR_RETURN:
                        st["latch"] = False
                if st["latch"]:
                    st["want"] = False
                elif st["want"]:
                    if d > DOOR_CLOSE_R:
                        st["want"] = False
                elif d < DOOR_OPEN_R:
                    st["want"] = True
                if self.robot_holds_door(self.room_id, side):
                    # the runaway robot is using this door: open it, or keep it open until
                    # both the robot and the player are clear (no extra whoosh if already moving)
                    st["want"] = True
                    st["latch"] = False
            if st["delay"] > 0:
                st["delay"] -= dt
                target = st["amount"]
            else:
                target = 1.0 if st["want"] else 0.0
            prev = st["amount"]
            if target > prev:
                st["amount"] = min(target, prev + dt / DOOR_SLIDE_T)
            elif target < prev:
                st["amount"] = max(target, prev - dt / DOOR_SLIDE_T)
            # sounds: one whoosh when a leaf starts moving each way
            if st["amount"] > prev + 1e-9:
                if st["moving"] != 1:
                    st["moving"] = 1
                    self.snd.play("door_open", 0.7)
            elif st["amount"] < prev - 1e-9:
                if st["moving"] != -1:
                    st["moving"] = -1
                    self.snd.play("door_close", 0.7)
            else:
                st["moving"] = 0

    @staticmethod
    def arrival_point(room, side):
        """Where a player stands just after entering through the door on this side."""
        mid_ns = lambda sd: sum(room.door_span(sd)) / 2
        inset = 0.75
        return {"N": (mid_ns("N"), inset), "S": (mid_ns("S"), room.h - inset),
                "W": (inset, mid_ns("W")), "E": (room.w - inset, mid_ns("E"))}[side]

    def near_arrival(self, room, x, y, clear=None):
        clear = ALIEN_DOOR_CLEAR if clear is None else clear
        for side in room.doors:
            ax, ay = self.arrival_point(room, side)
            if math.hypot(x - ax, y - ay) < clear:
                return True
        return False

    # ---------------------------------------------------------------- collision
    @staticmethod
    def collide_box(kind):
        """Collision box (offset x, offset y, half width, half depth) for a solid prop."""
        box = ship.COLLIDE.get(kind)
        if box is not None:
            return box
        hx, hy = ship.FOOT[kind]
        return 0.0, 0.0, hx, hy

    def spawn_runaway(self):
        """Put the runaway robot in a room away from the crew quarters start."""
        for rid in ("robotics", "cargo", "engineering", "galley"):
            if rid not in ship.ROOMS or rid == ship.START_ROOM:
                continue
            room = ship.ROOMS[rid]
            for x, y in ((room.w / 2, room.h / 2), (room.w / 2 + 1, room.h / 2), (2.0, 2.0)):
                if not self.blocked(rid, x, y, RunawayRobot.R, aliens=True):
                    return RunawayRobot(rid, x, y, self.rng)
        room = ship.ROOMS[ship.START_ROOM]
        return RunawayRobot(ship.START_ROOM, room.w / 2, 1.5, self.rng)

    def solids(self, rid):
        room = ship.ROOMS[rid]
        out = []
        for t, x, y in ship.PROPS.get(rid, []):
            ox, oy, hx, hy = self.collide_box(t)
            out.append((x + ox, y + oy, hx, hy))
        for sid, s in ship.SYSTEMS.items():
            if s["room"] == rid and s["kind"] != "robot":
                ox, oy, hx, hy = self.collide_box("system")
                out.append((s["pos"][0] + ox, s["pos"][1] + oy, hx, hy))
            elif s["room"] == rid and s["kind"] == "robot" and not self.fixed[sid]:
                x, y = self.system_pos(sid)
                ox, oy, hx, hy = self.collide_box("robot")
                out.append((x + ox, y + oy, hx, hy))
        if rid == "brig":
            out.extend(ship.brig_cell_solids(getattr(self, "brig_locked", False)))
        return out

    def blocked(self, rid, x, y, r=PLAYER_R, aliens=False, ignore_robots=False):
        room = ship.ROOMS[rid]
        m = 0.22 + r * 0.5
        def in_span(sd, c):
            a, b = room.door_span(sd)
            return a + 0.15 < c < b - 0.15
        # allow passing through open doorways (negative margin) for the player
        def edge_ok(side, coord, limit_low):
            if side in room.doors and self.door_open(room, side) and not aliens:
                if side in ("N", "S"):
                    return in_span(side, x)
                return in_span(side, y)
            return False
        if x < m and not (edge_ok("W", x, True)):
            return True
        if x > room.w - m and not edge_ok("E", x, False):
            return True
        if y < m and not edge_ok("N", y, True):
            return True
        if y > room.h - m and not edge_ok("S", y, False):
            return True
        if x < -0.6 or y < -0.6 or x > room.w + 0.6 or y > room.h + 0.6:
            return True
        if rid == "bridge" and bridge.bow_blocked(room, x, y, m):
            return True
        for sx, sy, hx, hy in self.solids(rid):
            if abs(x - sx) < hx + r and abs(y - sy) < hy + r:
                return True
        rb = getattr(self, "runaway", None)
        if rb is not None and rb.room == rid and not ignore_robots:
            if abs(x - rb.x) < rb.R + r and abs(y - rb.y) < rb.R + r:
                return True
        if aliens and self.near_arrival(room, x, y):
            # aliens and patrolling robots never camp on a doorway arrival tile
            return True
        # dropped parts are not solid
        return False

    # ---------------------------------------------------------------- input
    def handle_event(self, e):
        if e.type == pygame.KEYDOWN:
            k = e.key
            if self.state == "title":
                if k in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a, pygame.K_d, pygame.K_UP, pygame.K_DOWN):
                    self.pick = 1 - self.pick
                    self.snd.play("select")
                elif k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                    self._start_game()
                elif k == pygame.K_v:
                    self.direct = not self.direct
                return
            if self.state == "name":
                self.name_key(e)
                return
            if self.state in ("won", "lost"):
                if k in (pygame.K_RETURN, pygame.K_SPACE):
                    self.state = "title"
                    self.snd.ambience(True, "title_theme")
                return
            if k == pygame.K_ESCAPE:
                if self.state == "map":
                    self.state = "play"
                elif self.state == "pause":
                    self.state = "title"
                    self.snd.ambience(True, "title_theme")
                else:
                    self.state = "pause"
                return
            if k == pygame.K_p:
                self.state = "play" if self.state == "pause" else ("pause" if self.state == "play" else self.state)
                return
            if k == pygame.K_m:
                if self.state == "map":
                    self.state = "play"
                elif self.state == "play":
                    self.state = "map"
                return
            if self.state != "play":
                return
            if k == pygame.K_TAB:
                self.character = "holly" if self.character == "archie" else "archie"
                self.snd.play("swap")
                self.say(f"Now playing as {self.character.capitalize()}", 1.6)
            elif k == pygame.K_v:
                self.direct = not self.direct
                self.say("Direct isometric movement" if self.direct else "Turn and walk controls", 1.6)
            elif k == pygame.K_n:
                muted = self.snd.toggle_mute()
                if not muted:
                    self.snd.ambience(True)
                self.say("Sound off" if muted else "Sound on", 1.4)
            elif k in ACTION_KEYS:
                self.action()
            elif k in TURN_KEYS and not self.direct:
                self.turn(TURN_KEYS[k])
                self.turn_held = TURN_KEYS[k]
                self.turn_timer = TURN_S * 1.6

    def name_key(self, e):
        if e.key == pygame.K_RETURN:
            name = self.name_entry.strip()[:8] or "Ace"
            name = name[:1].upper() + name[1:]
            self.scores.append({"name": name, "score": self.final_score, "won": self.end_reason == "won"})
            self.scores.sort(key=lambda s: -s["score"])
            self.save_scores()
            self.state = "won" if self.end_reason == "won" else "lost"
        elif e.key == pygame.K_BACKSPACE:
            self.name_entry = self.name_entry[:-1]
        elif e.unicode and (e.unicode.isalnum() or e.unicode == " ") and len(self.name_entry) < 8:
            self.name_entry += e.unicode

    def turn(self, d):
        i = FACING_ORDER.index(self.facing)
        self.facing = FACING_ORDER[(i + d) % 4]

    # ---------------------------------------------------------------- actions
    def near_part(self):
        best, bd = None, 0.95
        for p in self.parts:
            if p["taken"] or p["room"] != self.room_id:
                continue
            d = math.hypot(p["x"] - self.px, p["y"] - self.py)
            if d < bd:
                best, bd = p, d
        return best

    def near_system(self):
        best, bd = None, 1.45
        for sid, s in ship.SYSTEMS.items():
            if s["room"] != self.room_id:
                continue
            x, y = self.system_pos(sid)
            d = math.hypot(x - self.px, y - self.py)
            if d < bd:
                best, bd = sid, d
        return best

    def system_pos(self, sid):
        for rb in self.robots:
            if rb.sid == sid:
                return rb.x, rb.y
        return ship.SYSTEMS[sid]["pos"]

    def near_helm(self):
        if self.room_id != "bridge":
            return False
        hx, hy = ship.PROPS["bridge"][0][1:]
        return math.hypot(self.px - hx, self.py - (hy + 0.6)) < 1.9

    def near_pod_flavour(self):
        """Optional scenery inspections in Pod Bay Doors; never affect progression."""
        if self.room_id != "pod_bay_doors":
            return None
        if math.hypot(self.px - podbay.HAL_X, self.py - 0.65) < 1.35:
            return "hal"
        for kind, x, y in ship.PROPS.get(self.room_id, []):
            if kind == "eva_pod" and math.hypot(self.px - x, self.py - y) < 2.05 * podbay.POD_SCALE:
                return "pod"
        return None

    def near_bolt(self):
        if self.bolt_taken:
            return False
        room, x, y = ship.BRIG_BOLT
        return self.room_id == room and math.hypot(self.px - x, self.py - y) < 0.9

    def near_runaway(self):
        rb = self.runaway
        if rb is None or rb.room != self.room_id or self.brig_locked:
            return False
        return math.hypot(self.px - rb.x, self.py - rb.y) < 1.15

    def near_brig_console(self):
        if self.room_id != "brig":
            return False
        x, y = ship.BRIG_CONSOLE
        return math.hypot(self.px - x, self.py - y) < 1.25

    def action(self):
        if self.near_bolt():
            self.bolt_taken = True
            self.score += 20
            self.popup("+20")
            self.snd.play("pickup")
            self.say("Picked up the restraining bolt. Fit it to the runaway robot to make it follow you.", 3.6)
            return
        if self.bolt_taken and not self.bolt_fitted and self.near_runaway():
            self.bolt_fitted = True
            self.snd.play("repair_robot")
            self.say("Restraining bolt fitted! The runaway robot will follow you. Lead it into the Brig.", 3.8)
            return
        if self.near_brig_console():
            if self.brig_locked:
                self.say("The cell is locked. The runaway robot is safely in the Brig.", 2.6)
                return
            rb = self.runaway
            inside = rb is not None and rb.room == "brig" and ship.in_brig_cell(rb.x, rb.y, 0.05)
            if not inside:
                self.snd.play("deny")
                self.say("The cell is empty. Lead the runaway robot inside first.", 2.8)
                return
            if ship.in_brig_cell(self.px, self.py, -0.1):
                self.snd.play("deny")
                self.say("Step out of the cell before locking the force-field.", 2.6)
                return
            self.brig_locked = True
            self.robot_held = True
            self.brig_done = True
            self.score += 250
            self.popup("+250", (140, 255, 170))
            self.snd.play("unlock")
            self.say("Force-field locked! The runaway robot is secured in the Brig.", 4.0)
            return
        p = self.near_part()
        if p is not None:
            if len(self.inv) >= CARRY_MAX:
                self.snd.play("deny")
                self.say(f"You can only carry {CARRY_MAX} parts. Drop one first ({self.btn('X', 'Space')} away from parts).", 2.6)
                return
            p["taken"] = True
            self.inv.append(p)
            self.score += 10
            self.popup("+10")
            self.snd.play("pickup")
            self.say(f"Picked up the {ship.PART_NAMES[p['part']]}", 2.0)
            return
        sid = self.near_system()
        if sid is not None:
            s = ship.SYSTEMS[sid]
            if self.fixed[sid]:
                self.say(f"{s['name']} is online and working.", 1.8)
                return
            need = s["part"]
            idx = next((i for i, it in enumerate(self.inv) if it["part"] == need), None)
            if idx is None:
                self.snd.play("deny")
                self.say(f"{s['name']} needs a {ship.PART_NAMES[need]}.", 2.4)
                return
            it = self.inv.pop(idx)
            it["used"] = True
            self.fixed[sid] = True
            pts = {"computer": 100, "electronics": 80, "robot": 120}[s["kind"]]
            self.score += pts
            self.popup(f"+{pts}", (140, 255, 170))
            x, y = self.system_pos(sid)
            self.effects.append(dict(kind="repair", room=self.room_id, x=x, y=y, t=0.0))
            if s["kind"] == "robot":
                self.snd.play("repair_robot")
                self.robots.append(PatrolRobot(sid, self.room_id, x, y))
                if sid == "robot_spine":
                    self.unlocked = True
                    new_cache = {}
                    for (crid, _), val in self.room_cache.items():
                        if not ship.ROOMS[crid].locked:
                            new_cache[(crid, True)] = val
                    self.room_cache = new_cache
                    self.say("The Spine Robot beeps happily and unlocks the sealed aft bulkhead!", 4.0)
                    self.snd.play("unlock")
                else:
                    self.say(f"{s['name']} repaired! It whirs to life and patrols, calming nearby aliens.", 3.4)
            else:
                self.snd.play("boot")
                extra = ""
                if sid == "cryo_support":
                    extra = " The cryo thaw has slowed right down."
                self.say(f"{s['name']} is back online!{extra}", 3.4)
            if self.all_online():
                self.say("ALL SYSTEMS ONLINE - ENGAGE HYPERSPACE ON THE BRIDGE!", 6.0)
            return
        if self.near_helm():
            if self.all_online():
                self.start_victory()
            else:
                c = self.counts()
                missing = ", ".join(f"{KIND_LABEL[k].lower()} {c[k]}/{KIND_TOTAL[k]}" for k in KIND_LABEL)
                self.snd.play("deny")
                self.say(f"Hyperspace helm offline: {missing}.", 3.0)
            return
        # Carrying a part keeps the normal drop action available everywhere.
        flavour = self.near_pod_flavour() if not self.inv else None
        if flavour == "hal":
            lines = (
                "HAL: I'm sorry, but I'm afraid I can't open the pod bay doors.",
                "HAL: The outer doors are sealed for your safety. Shall I sing you Daisy?",
                "HAL: All pod bay systems are perfectly normal. Probably.",
            )
            n = getattr(self, "hal_talks", 0)
            self.hal_talks = n + 1
            self.snd.play("select")
            self.say(lines[n % len(lines)], 3.8)
            return
        if flavour == "pod":
            self.say("EVA Pod 01 is docked in its launch cradle. Please keep your arms inside the sphere.", 3.2)
            return
        if self.inv:
            it = self.inv.pop()
            # drop in front if free, else at feet
            fx, fy = DIRS[self.facing]
            dx, dy = self.px + fx * 0.7, self.py + fy * 0.7
            if self.blocked(self.room_id, dx, dy, 0.2):
                dx, dy = self.px, self.py
            it.update(room=self.room_id, x=dx, y=dy, taken=False)
            self.snd.play("drop")
            self.say(f"Dropped the {ship.PART_NAMES[it['part']]}", 1.6)
            return
        self.say("Nothing to pick up or repair here.", 1.2)

    def prompt(self):
        if self.near_bolt():
            return f"[{self.btn('X', 'SPACE')}] Pick up the restraining bolt"
        if self.bolt_taken and not self.bolt_fitted and self.near_runaway():
            return f"[{self.btn('X', 'SPACE')}] Fit the restraining bolt"
        if self.near_brig_console():
            if self.brig_locked:
                return "Brig cell: LOCKED"
            return f"[{self.btn('X', 'SPACE')}] Lock the brig cell"
        p = self.near_part()
        if p is not None:
            return f"[{self.btn('X', 'SPACE')}] Pick up {ship.PART_NAMES[p['part']]}"
        sid = self.near_system()
        if sid is not None:
            s = ship.SYSTEMS[sid]
            if self.fixed[sid]:
                return f"{s['name']}: ONLINE"
            need = s["part"]
            if any(it["part"] == need for it in self.inv):
                verb = "Repair" if s["kind"] == "robot" else "Fit"
                return f"[{self.btn('X', 'SPACE')}] {verb} {s['name']} with the {ship.PART_NAMES[need]}"
            verb = "Repair" if s["kind"] == "robot" else "Fit"
            state = "broken" if s["kind"] == "robot" else "offline"
            return f"{s['name']} {state} - Needs {ship.PART_NAMES[need]}"
        if self.near_helm():
            if self.all_online():
                return f"[{self.btn('X', 'SPACE')}] ENGAGE HYPERSPACE!"
            return "Hyperspace Helm - offline until all systems are repaired"
        flavour = self.near_pod_flavour() if not self.inv else None
        if flavour == "hal":
            return f"[{self.btn('X', 'SPACE')}] Talk to the red-eyed computer"
        if flavour == "pod":
            return f"[{self.btn('X', 'SPACE')}] Inspect EVA pod"
        if self.inv:
            return f"[{self.btn('X', 'SPACE')}] Drop {ship.PART_NAMES[self.inv[-1]['part']]}"
        return ""

    # ---------------------------------------------------------------- update
    def update(self, dt, keys=None, pad_move=None):
        self.title_t += dt
        if getattr(self.snd, "rooms", None) is not None:
            self.snd.rooms.update(self, dt)   # soft, rate-limited room sound effects
        if self.state == "victory_anim":
            self.victory_t += dt
            if self.victory_t > 7.0:
                self.finish("won")
            return
        if self.state == "title":
            if not self.headless:
                self.prewarm_step(budget_ms=6.0)
            return
        if self.state != "play":
            return
        self.elapsed += dt
        rate = CRYO_SLOW if self.fixed["cryo_support"] else 1.0
        self.cryo_warm += dt * rate
        if self.cryo_warm >= CRYO_SECONDS:
            self.finish("thaw")
            return
        rem = self.cryo_remaining()
        self.warn_t -= dt
        if rem < 120 and self.warn_t <= 0:
            self.snd.play("warn", 0.6)
            self.warn_t = 6.0 if rem > 60 else 3.0
        self.msg_t = max(0.0, self.msg_t - dt)
        self.invuln = max(0.0, self.invuln - dt)
        self.grace = max(0.0, self.grace - dt)
        for p in self.popups:
            p[3] -= dt
        self.popups = [p for p in self.popups if p[3] > 0]
        for fx in self.effects:
            fx["t"] += dt
        self.effects = [fx for fx in self.effects if fx["t"] < 1.4]

        self.update_doors(dt)

        # fade transitions
        if self.fade_dir:
            self.fade += self.fade_dir * dt / FADE
            if self.fade_dir > 0 and self.fade >= 1:
                self.fade = 1
                self.arrive()
                self.fade_dir = -1
            elif self.fade_dir < 0 and self.fade <= 0:
                self.fade = 0
                self.fade_dir = 0
            return

        if keys is None:
            keys = pygame.key.get_pressed()
        self.move(dt, keys, pad_move)

        for a in self.aliens.get(self.room_id, []):
            a.update(dt, self, self.room_id)
        for rb in self.robots:
            rb.update(dt, self)
        if getattr(self, "runaway", None) is not None:
            self.runaway.update(dt, self)
        self.update_robot_doors(dt)
        self.chirp_t -= dt
        if self.aliens.get(self.room_id) and self.chirp_t <= 0 and getattr(self.snd, "rooms", None) is None:
            self.snd.play("chirp", 0.35)
            self.chirp_t = self.rng.uniform(3.0, 6.0)

        # collisions with aliens
        if self.invuln <= 0 and self.grace <= 0:
            for a in self.aliens.get(self.room_id, []):
                if math.hypot(a.x - self.px, a.y - self.py) < 0.55:
                    self.hurt()
                    break
            else:
                for x, y, sid in ship.SPARKS.get(self.room_id, []):
                    if not self.fixed[sid] and math.hypot(x - self.px, y - self.py) < 0.55:
                        self.hurt()
                        break
        # medbay
        if self.room_id == "medbay":
            mx, my = ship.PROPS["medbay"][0][1:]
            if math.hypot(self.px - mx, self.py - my) < 1.7 and self.lives < LIVES and not self.healed_here:
                self.lives = LIVES
                self.healed_here = True
                self.snd.play("heal")
                self.say("Medbay restored all your hearts!", 2.4)
                self.popup("Hearts restored", (255, 120, 140))

    def move(self, dt, keys, pad_move=None):
        dx = dy = 0.0
        # pad_move: (x, y, forward) from the stick / D-pad, x right, y down, forward from A / RT
        pmx, pmy, pfwd = pad_move if pad_move is not None else (0, 0, False)
        if self.direct:
            sx = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a])
            sy = (keys[pygame.K_DOWN] or keys[pygame.K_s]) - (keys[pygame.K_UP] or keys[pygame.K_w])
            if not sx and not sy and (pmx or pmy):
                sx, sy = pmx, pmy
            direct_fwd = (not sx and not sy and not pmx and not pmy and pfwd
                          and not any(keys[k] for k in (pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s,
                                                        pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d)))
            # screen right = +x -y ; screen down = +x +y
            dx, dy = sx + sy, sy - sx
            if direct_fwd:
                dx, dy = DIRS[self.facing]
        else:
            fwd = (keys[pygame.K_UP] or keys[pygame.K_w]) - (keys[pygame.K_DOWN] or keys[pygame.K_s])
            held = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a])
            if not fwd and not held and pad_move is not None:
                # same convention as the keyboard and Haunted Mansion: a turn wins over a step
                if pmx:
                    held = 1 if pmx > 0 else -1
                elif pmy:
                    fwd = -1 if pmy > 0 else 1
                elif pfwd:
                    fwd = 1           # A or the right trigger walks forwards
            if fwd:
                fx, fy = DIRS[self.facing]
                dx, dy = fx * fwd, fy * fwd
            if held:
                self.turn_timer -= dt
                if self.turn_timer <= 0:
                    self.turn(1 if held > 0 else -1)
                    self.turn_timer = TURN_S
            else:
                self.turn_timer = 0.0
        n = math.hypot(dx, dy)
        self.walking = n > 0
        if not n:
            return
        if self.direct:
            # face the direction of travel (nearest axis)
            if abs(dx) > abs(dy):
                self.facing = "E" if dx > 0 else "W"
            else:
                self.facing = "S" if dy > 0 else "N"
        dx, dy = dx / n * PLAYER_SPEED * dt, dy / n * PLAYER_SPEED * dt
        dx, dy = self.door_guidance(dx, dy)
        moved = 0.0
        want_dx, want_dy = dx, dy
        nx = self.px + dx
        if not self.blocked(self.room_id, nx, self.py):
            moved += abs(nx - self.px)
            self.px = nx
        ny = self.py + dy
        if not self.blocked(self.room_id, self.px, ny):
            moved += abs(ny - self.py)
            self.py = ny
        if moved == 0.0 and want_dx != 0.0 and want_dy != 0.0:
            # corner slide: if both axes are blocked, try a small sideways slide along the
            # obstacle so the player does not snag on prop corners
            for sx, sy in ((want_dy, -want_dx), (-want_dy, want_dx)):
                if sx == 0 and sy == 0:
                    continue
                m = math.hypot(sx, sy)
                tx, ty = self.px + sx / m * PLAYER_SPEED * dt, self.py + sy / m * PLAYER_SPEED * dt
                if not self.blocked(self.room_id, tx, ty):
                    self.px, self.py = tx, ty
                    moved += PLAYER_SPEED * dt
                    break
        if moved == 0.0 and self.room_id == "bridge" and (want_dx or want_dy):
            # slide along the angled prow bulkheads instead of stopping dead
            if bridge.slide_along_bow(self, self.room_id, want_dx, want_dy):
                moved += math.hypot(want_dx, want_dy)
        if moved == 0.0 and (want_dx or want_dy):
            self.push_runaway(want_dx, want_dy, dt)
        if moved > 0:
            self.walk_phase += moved / 1.1
            self.step_credit += moved
            self.step_t -= dt
            if self.step_t <= 0:
                self.snd.play("step" if int(self.walk_phase * 2) % 2 else "step2", 0.35)
                self.step_t = 0.32
            whole = int(self.step_credit)
            if whole:
                self.score += whole
                self.step_credit -= whole
        self.check_exit()

    def door_guidance(self, dx, dy):
        """Walking towards a doorway that is slightly off to one side nudges the player
        gently towards the middle of the opening, so leaving a room feels generous
        rather than requiring pixel-perfect alignment."""
        room = self.room
        for side in room.doors:
            if not self.door_open(room, side):
                continue
            a, b = room.door_span(side)
            mid = (a + b) / 2
            if side in ("N", "S"):
                outward = dy < 0 if side == "N" else dy > 0
                dist = self.py if side == "N" else room.h - self.py
                off = mid - self.px
                lateral_limit = 1.35
            else:
                outward = dx < 0 if side == "W" else dx > 0
                dist = self.px if side == "W" else room.w - self.px
                off = mid - self.py
                lateral_limit = 1.35
            if not outward or dist > 1.3 or abs(off) > lateral_limit or abs(off) < 0.02:
                continue
            pull = min(abs(off), 0.9 * math.hypot(dx, dy) + 0.02) * (1 if off > 0 else -1)
            if side in ("N", "S"):
                if self.direct or abs(dx) < 1e-9:
                    nx = self.px + pull
                    if not self.blocked(self.room_id, nx, self.py):
                        self.px = nx
            else:
                if self.direct or abs(dy) < 1e-9:
                    ny = self.py + pull
                    if not self.blocked(self.room_id, self.px, ny):
                        self.py = ny
        return dx, dy


    def push_runaway(self, want_dx, want_dy, dt):
        """If the player walks into the runaway robot, it steps aside rather than sealing the way."""
        rb = self.runaway
        if rb is None or rb.room != self.room_id or self.brig_locked:
            return
        if rb.door_phase in ("pass", "clear"):
            # The robot keeps to its doorway path; let the player squeeze past it
            # rather than blocking a doorway for the whole crossing.
            reach = rb.R + PLAYER_R + 0.12
            if abs(self.px - rb.x) < reach and abs(self.py - rb.y) < reach:
                for tx, ty in ((self.px + want_dx, self.py + want_dy),
                               (self.px + want_dx, self.py),
                               (self.px, self.py + want_dy)):
                    if (tx, ty) != (self.px, self.py) and not self.blocked(
                            self.room_id, tx, ty, ignore_robots=True):
                        self.px, self.py = tx, ty
                        break
            return
        n = math.hypot(want_dx, want_dy)
        if n < 1e-6:
            return
        ux, uy = want_dx / n, want_dy / n
        # only if the robot is the thing in the way
        nx, ny = self.px + ux * 0.12, self.py + uy * 0.12
        if abs(nx - rb.x) >= rb.R + PLAYER_R and abs(ny - rb.y) >= rb.R + PLAYER_R:
            return
        push = PLAYER_SPEED * dt
        order = ((ux, uy), (-uy, ux), (uy, -ux))
        if self.robot_held:
            # beside the cell door, nudge the waiting robot sideways first so the doorway stays clear
            order = ((-uy, ux), (uy, -ux), (ux, uy))
        for sx, sy in order:
            bx, by = rb.x + sx * push * 1.4, rb.y + sy * push * 1.4
            saved = self.runaway
            self.runaway = None
            free = not self.blocked(rb.room, bx, by, rb.R)
            self.runaway = saved
            if free and self.robot_held and not ship.in_brig_cell(bx, by, 0.02):
                free = False          # a waiting robot can be nudged aside, but stays in its cell
            if free:
                rb.x, rb.y = bx, by
                return

    def check_exit(self):
        room = self.room
        side = None
        if self.py < -0.05:
            side = "N"
        elif self.py > room.h + 0.05:
            side = "S"
        elif self.px < -0.05:
            side = "W"
        elif self.px > room.w + 0.05:
            side = "E"
        if side and side in room.doors and self.door_open(room, side):
            target, tside = room.doors[side]
            self.pending = (target, tside)
            self.fade_dir = 1

    def arrive(self):
        target, tside = self.pending
        self.pending = None
        self.room_id = target
        room = self.room
        a, b = room.door_span(tside)
        mid_x = (a + b) / 2
        mid_y = (a + b) / 2
        inset = 0.75
        if tside == "N":
            self.px, self.py = mid_x, inset
        elif tside == "S":
            self.px, self.py = mid_x, room.h - inset
        elif tside == "W":
            self.px, self.py = inset, mid_y
        else:
            self.px, self.py = room.w - inset, mid_y
        self.facing = OPPOSITE[tside]
        if self.blocked(self.room_id, self.px, self.py):
            # never arrive inside a console or pod: step further in, then sideways
            fx, fy = DIRS[self.facing]
            placed = False
            for k in range(1, 12):
                for side_off in (0, 0.5, -0.5, 1.0, -1.0):
                    cx = self.px + fx * 0.3 * k + (-fy) * side_off
                    cy = self.py + fy * 0.3 * k + fx * side_off
                    if 0.3 < cx < room.w - 0.3 and 0.3 < cy < room.h - 0.3 and not self.blocked(self.room_id, cx, cy):
                        self.px, self.py = cx, cy
                        placed = True
                        break
                if placed:
                    break
        self.grace = ENTRY_GRACE
        self.reset_doors(arrival=tside)
        self.clear_arrivals(room)
        self.healed_here = False
        if target not in self.visited:
            self.visited.add(target)
            self.score += 5
            self.popup("+5")
        self.entry_pos = (self.px, self.py)

    def clear_arrivals(self, room):
        """Push any alien loitering on a doorway arrival tile further into the room."""
        for a in self.aliens.get(room.id, []):
            if not self.near_arrival(room, a.x, a.y):
                continue
            best = None
            for side in room.doors:
                ax, ay = self.arrival_point(room, side)
                d = math.hypot(a.x - ax, a.y - ay)
                if d < ALIEN_DOOR_CLEAR and (best is None or d < best[0]):
                    best = (d, ax, ay)
            if best is None:
                continue
            _, ax, ay = best
            dx, dy = a.x - ax, a.y - ay
            n = math.hypot(dx, dy)
            if n < 1e-3:
                dx, dy, n = room.w / 2 - ax, room.h / 2 - ay, math.hypot(room.w / 2 - ax, room.h / 2 - ay) or 1
            dx, dy = dx / n, dy / n
            for k in range(1, 16):
                cx, cy = ax + dx * (ALIEN_DOOR_CLEAR + 0.15 + 0.1 * k), ay + dy * (ALIEN_DOOR_CLEAR + 0.15 + 0.1 * k)
                if 0.4 < cx < room.w - 0.4 and 0.4 < cy < room.h - 0.4 and not self.blocked(room.id, cx, cy, 0.25, aliens=True):
                    a.x, a.y = cx, cy
                    break
            else:
                cx, cy = room.w / 2, room.h / 2
                if not self.blocked(room.id, cx, cy, 0.25, aliens=True):
                    a.x, a.y = cx, cy

    def hurt(self):
        self.lives -= 1
        self.invuln = INVULN
        self.snd.play("zap")
        if self.lives <= 0:
            self.finish("lives")
            return
        self.say("Ouch! Mind the aliens and sparking conduits.", 2.0)
        # back to entry point or room centre
        if self.entry_pos and self.room_id != ship.START_ROOM:
            self.px, self.py = self.entry_pos
        else:
            r = self.room
            self.px, self.py = r.w / 2, r.h / 2
        self.grace = 0.6

    def start_victory(self):
        self.state = "victory_anim"
        self.victory_t = 0.0
        self.snd.play("hyperspace")
        self.snd.ambience(False)

    def finish(self, reason):
        self.end_reason = "won" if reason == "won" else "lost"
        self.lose_kind = reason
        margin = self.cryo_remaining()
        self.time_bonus = int(margin / 2) if reason == "won" else 0
        hearts_bonus = max(0, min(self.lives, LIVES)) * 25 if reason == "won" else 0
        self.final_score = self.score + self.time_bonus + hearts_bonus + (500 if reason == "won" else 0)
        self.hearts_bonus = hearts_bonus
        self.snd.play("win" if reason == "won" else "gameover")
        qualifies = len(self.scores) < 10 or self.final_score > min(s["score"] for s in self.scores)
        if qualifies:
            self.state = "name"
            self.name_entry = ""
            self.name_cursor = 0
        else:
            self.state = self.end_reason

    # -------------------------------------------------------------- gamepad
    NAME_MAX = 8
    NAME_CYCLE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 "

    def use_pad(self):
        """True while a controller is plugged in, or on the Zen Station (hints then name pad buttons)."""
        return self.zenstation or (self.pads is not None and self.pads.player(0) is not None)

    def btn(self, pad_key, keyboard):
        """The on-screen name of a control: a pad button in pad mode, else the key."""
        if not self.use_pad():
            return keyboard
        fam = "xbox"
        if self.pads is not None and self.pads.player(0) is not None:
            fam = self.pads.player(0).family
        if pad_key in ("LB", "RB"):
            if fam == "playstation":
                return {"LB": "L1", "RB": "R1"}[pad_key]
            return pad_key
        return pads.LABELS.get(fam, pads.LABELS["xbox"]).get(pad_key, pad_key)

    def control_lines(self):
        """The title screen's control list in pad mode (the keyboard list is drawn unchanged)."""
        a, x, y = self.btn("A", "Enter"), self.btn("X", "Space"), self.btn("Y", "M")
        rt, start, b = self.btn("RT", ""), self.btn("START", "P"), self.btn("B", "Esc")
        lb, rb = self.btn("LB", "Tab"), self.btn("RB", "Tab")
        back = self.btn("BACK", "Esc")
        return [
            "Left stick or D-pad: turn and walk",
            f"{a} / {rt}: walk forwards      {x}: pick up, drop, fit, repair",
            f"{lb} / {rb}: swap Archie / Holly      {y}: ship map",
            f"{start}: pause      {b}: back",
            f"Hold {back} for a second: quit",
        ]

    def apply_pad(self, dt):
        """One frame of the first pad: menus, name entry and button presses.
        Held walking is applied later, in update(), from pad_walk()."""
        if self.pads is None:
            return
        pad = self.pads.player(0)
        if pad is None:
            return
        ctx = self.state
        if ctx != self._pad_ctx:
            self._pad_ctx = ctx
            self._menu_repeat.reset()
        if self.state in ("title", "name"):
            for dx, dy in self._menu_repeat.pulses(pad.menu_vector(), dt):
                self._pad_menu(dx, dy)
        for button in sorted(pad.pressed):
            self._pad_button(button)

    def pad_walk(self):
        """(x, y, forward) for walking this frame, or None."""
        if self.pads is None or self.state != "play":
            return None
        pad = self.pads.player(0)
        if pad is None:
            return None
        x, y = pad.raw_xy()
        fwd = pad._rt_on or pad.buttons[pads.A]
        if pad.buttons[pads.X] and pad.buttons[pads.B]:
            return (0, 0, False)
        return (x, y, bool(fwd))

    def _pad_menu(self, dx, dy):
        if self.state == "title":
            if dx < 0:
                self._pick(0)
            elif dx > 0:
                self._pick(1)
            elif dy:
                self._pick(1 - self.pick)
        elif self.state == "name":
            if dx:
                self.name_cursor = max(0, min(len(self.name_entry), self.name_cursor + dx))
            if dy:
                self._name_cycle(-1 if dy > 0 else 1)

    def _pick(self, i):
        if self.pick != i:
            self.pick = i
            self.snd.play("select")

    def _name_cycle(self, step):
        """Up / down cycles the letter under the cursor (Haunted Mansion's pad name entry)."""
        name = self.name_entry
        c = self.name_cursor
        cyc = self.NAME_CYCLE
        if c >= len(name):
            if len(name) >= self.NAME_MAX:
                return
            self.name_entry = name + (cyc[0] if step > 0 else cyc[-1])
            self.name_cursor = len(self.name_entry) - 1
            return
        ch = name[c].upper()
        i = cyc.index(ch) if ch in cyc else 0
        self.name_entry = name[:c] + cyc[(i + step) % len(cyc)] + name[c + 1:]

    def _name_delete(self):
        name = self.name_entry
        c = self.name_cursor
        if not name:
            return
        if c >= len(name):
            self.name_entry = name[:-1]
            self.name_cursor = len(self.name_entry)
        else:
            self.name_entry = name[:c] + name[c + 1:]
            self.name_cursor = min(c, len(self.name_entry))

    def _save_name(self):
        name = self.name_entry.strip()[:self.NAME_MAX] or "Ace"
        if name.isupper():
            name = name[:1] + name[1:].lower()
        else:
            name = name[:1].upper() + name[1:]
        self.scores.append({"name": name, "score": self.final_score, "won": self.end_reason == "won"})
        self.scores.sort(key=lambda s: -s["score"])
        self.save_scores()
        self.state = "won" if self.end_reason == "won" else "lost"

    def _start_game(self):
        self.prewarm_essential()
        self.reset()
        self.state = "play"
        self.snd.ambience(True)

    def _to_title(self):
        self.state = "title"
        self.snd.ambience(True, "title_theme")

    def _pad_button(self, button):
        if button == pads.GUIDE:
            return
        st = self.state
        if st == "title":
            if button in (pads.A, pads.START):
                self._start_game()
            elif button in (pads.LEFTSHOULDER, pads.RIGHTSHOULDER):
                self._pick(1 - self.pick)
            return
        if st == "name":
            if button in (pads.A, pads.START):
                self._save_name()
            elif button == pads.X:
                self._name_delete()
            elif button == pads.B:
                # skip: keep the default name so the pad can always finish
                self.name_entry = ""
                self._save_name()
            return
        if st in ("won", "lost"):
            if button in (pads.A, pads.START, pads.B):
                self._to_title()
            return
        if st == "victory_anim":
            if button in (pads.A, pads.START):
                self.finish("won")
            return
        if st == "map":
            if button in (pads.Y, pads.B, pads.START):
                self.state = "play"
            return
        if st == "pause":
            if button in (pads.START, pads.A):
                self.state = "play"
            elif button == pads.B:
                self._to_title()
            elif button == pads.Y:
                self.state = "map"
            return
        if st != "play":
            return
        if button == pads.X:
            self.action()
        elif button == pads.Y:
            self.state = "map"
        elif button == pads.START:
            self.state = "pause"
        elif button == pads.B:
            self.state = "pause"
        elif button in (pads.LEFTSHOULDER, pads.RIGHTSHOULDER):
            self.character = "holly" if self.character == "archie" else "archie"
            self.snd.play("swap")
            self.say(f"Now playing as {self.character.capitalize()}", 1.6)

    # ---------------------------------------------------------------- drawing
    def text(self, s, font, col, pos, anchor="topleft", shadow=True):
        f = self.fonts[font] if isinstance(font, str) else font
        img = f.render(s, True, col)
        r = img.get_rect(**{anchor: pos})
        if shadow:
            sh = f.render(s, True, (0, 0, 0))
            self.screen.blit(sh, r.move(2, 2))
        self.screen.blit(img, r)
        return r

    def draw(self):
        scr = self.screen
        if self.state == "title":
            self.draw_title()
            return
        if self.state == "victory_anim":
            self.draw_victory_anim()
            return
        if self.state in ("won", "lost", "name"):
            self.draw_end()
            return
        scr.fill((6, 7, 14))
        self.draw_room()
        self.draw_hud()
        if self.state == "map":
            self.draw_map()
        elif self.state == "pause":
            self.draw_pause()
        if self.fade > 0:
            ov = pygame.Surface((W, H))
            ov.fill((0, 0, 0))
            ov.set_alpha(int(255 * self.fade))
            scr.blit(ov, (0, 0))

    # ---- room background
    def room_background(self, rid):
        room = ship.ROOMS[rid]
        key = (rid, self.unlocked)
        if key in self.room_cache:
            return self.room_cache[key]
        if not room.locked:
            alt = (rid, not self.unlocked)
            if alt in self.room_cache:
                self.room_cache[key] = self.room_cache.pop(alt)
                return self.room_cache[key]
        st = ship.STYLES[room.style]
        surf = pygame.Surface((W, H), pygame.SRCALPHA)
        v = View(room)
        w, h = room.w, room.h
        # slab sides (the tapered Bridge draws its own deck edge later)
        tapered = bridge.is_bridge(room)
        for (x0, y0), (x1, y1), k in (() if tapered else (((0, h), (w, h), 0.45), ((w, 0), (w, h), 0.35))):
            a = v.p(x0, y0)
            b = v.p(x1, y1)
            pygame.draw.polygon(surf, shade(st["f2"], k), [a, b, (b[0], b[1] + SLAB), (a[0], a[1] + SLAB)])
        # floor: varied spaceship deck styles per room (see floors.py), cached per room
        floors.draw_floor(surf, v, room)
        # recessed under-floor conduit trenches with glowing cables
        self.draw_floor_trenches(surf, v, room, st)
        for kind, dx, dy in ship.DECALS.get(rid, []):
            scenery.draw_decal(surf, v, kind, dx, dy)
        if st["kind"] == "cryo":
            frost = pygame.Surface((W, H), pygame.SRCALPHA)
            for i in range(40):
                x = self.rng.uniform(0, w)
                y = self.rng.uniform(0, h)
                c = v.p(x, y)
                pygame.draw.circle(frost, (220, 245, 255, 40), (int(c[0]), int(c[1])), self.rng.randint(6, 18))
            surf.blit(frost, (0, 0))
        # doorway floor markings on open edges
        for side in room.doors:
            self.draw_door_floor(surf, v, room, side, st)
        if tapered:
            # clip the deck to the pointy bow, then raise the angled prow bulkheads
            bridge.clip_floor(surf, v, room)
            bridge.draw_bow_conduits(surf, v, room)
            bridge.draw_slabs(surf, v, room, st)
            bridge.draw_background(self, surf, v, room, st)
            royal.draw_walls(surf, v, rid)
        else:
            # walls: north (y=0) and west (x=0)
            self.draw_wall(surf, v, room, "N", st)
            self.draw_wall(surf, v, room, "W", st)
            if rid == "pod_bay_doors":
                podbay.draw_walls(surf, v, room)
            royal.draw_walls(surf, v, rid)
        self.room_cache[key] = (surf, v)
        return surf, v

    def draw_floor_trenches(self, surf, v, room, st):
        """Dark recessed conduit channels set into the deck, carrying glowing cables."""
        kind = st["kind"]
        w, h = room.w, room.h
        if kind in ("cryo", "computer", "lab"):
            cols = [(70, 200, 255), (120, 240, 255)]
        elif kind in ("engineer", "reactor", "nacelle", "drive", "tube"):
            cols = [(255, 150, 50), (255, 200, 90)]
        elif kind == "medbay":
            cols = [(90, 230, 190), (140, 255, 220)]
        else:
            cols = [(150, 170, 200), (190, 205, 230)]
        glow_k = 0.55 if kind in ("corridor", "cargo", "quarters", "airlock", "bridge") else 0.9

        def trench(axis, fixed, a0, a1, width=0.26):
            hw = width / 2
            if axis == "x":   # runs along x at y = fixed
                quad = lambda o0, o1: [v.p(a0, fixed + o0), v.p(a1, fixed + o0), v.p(a1, fixed + o1), v.p(a0, fixed + o1)]
                line = lambda off: (v.p(a0, fixed + off), v.p(a1, fixed + off))
            else:
                quad = lambda o0, o1: [v.p(fixed + o0, a0), v.p(fixed + o0, a1), v.p(fixed + o1, a1), v.p(fixed + o1, a0)]
                line = lambda off: (v.p(fixed + off, a0), v.p(fixed + off, a1))
            pygame.draw.polygon(surf, (16, 20, 30), quad(-hw, hw))
            pygame.draw.polygon(surf, (60, 70, 88), quad(-hw, hw), 1)
            glow = pygame.Surface((W, H), pygame.SRCALPHA)
            for off, col in ((-0.05, cols[0]), (0.05, cols[1])):
                a, b = line(off)
                pygame.draw.line(glow, (*col, int(70 * glow_k)), a, b, 6)
                pygame.draw.line(surf, tuple(int(c * (0.55 + 0.45 * glow_k)) for c in col), a, b, 2)
            surf.blit(glow, (0, 0))
            # cross braces over the trench
            n = int(a1 - a0)
            for i in range(n + 1):
                t = a0 + i
                if axis == "x":
                    a, b = v.p(t, fixed - hw), v.p(t, fixed + hw)
                else:
                    a, b = v.p(fixed - hw, t), v.p(fixed + hw, t)
                pygame.draw.line(surf, (90, 100, 120), a, b, 2)

        # two channels crossing the deck, kept off the door lanes where possible
        trench("x", 0.55, 0.3, w - 0.3)
        trench("y", w - 0.55, 0.3, h - 0.3)

    def draw_door_floor(self, surf, v, room, side, st):
        a, b = room.door_span(side)
        opened = self.door_open(room, side)
        col = st["accent"] if opened else (230, 70, 60)
        if side == "S":
            pts = [v.p(a, room.h - 0.35), v.p(b, room.h - 0.35), v.p(b, room.h), v.p(a, room.h)]
        elif side == "E":
            pts = [v.p(room.w - 0.35, a), v.p(room.w, a), v.p(room.w, b), v.p(room.w - 0.35, b)]
        else:
            return
        pygame.draw.polygon(surf, shade(col, 0.55), pts)
        pygame.draw.polygon(surf, col, pts, 2)
        # arrow
        if side == "S":
            c = v.p((a + b) / 2, room.h - 0.18)
            pygame.draw.polygon(surf, (240, 240, 240), [(c[0] - 8, c[1] - 4), (c[0] + 8, c[1] - 4), (c[0], c[1] + 4)])
        else:
            c = v.p(room.w - 0.18, (a + b) / 2)
            pygame.draw.polygon(surf, (240, 240, 240), [(c[0] - 4, c[1] - 8), (c[0] - 4, c[1] + 8), (c[0] + 4, c[1])])

    def wall_blocked_spans(self, room, side, st):
        """Ranges along the wall (in tiles) where ducting, ribs and cables must not run:
        doorway openings (plus their frames) and Bridge / lab viewports."""
        length = room.w if side == "N" else room.h
        spans = []
        if side in room.doors:
            a, b = room.door_span(side)
            spans.append((a - 0.35, b + 0.35))
        if st["kind"] in ("bridge", "lab") and side == "N":
            for t in range(length):
                if room.doors.get("N") and room.door_span("N")[0] - 1 <= t < room.door_span("N")[1] + 1:
                    continue
                spans.append((t + 0.08, t + 0.92))
        return spans

    @staticmethod
    def _free_runs(length, spans, margin=0.0):
        cuts = sorted((max(0.0, a - margin), min(length, b + margin)) for a, b in spans)
        runs = []
        cur = 0.0
        for a, b in cuts:
            if a > cur:
                runs.append((cur, a))
            cur = max(cur, b)
        if cur < length:
            runs.append((cur, length))
        return [(a, b) for a, b in runs if b - a > 0.15]

    def draw_wall(self, surf, v, room, side, st):
        length = room.w if side == "N" else room.h
        if side == "N":
            base = lambda t, z=0: v.p(t, 0, z)
            k = 0.95
        else:
            base = lambda t, z=0: v.p(0, t, z)
            k = 0.72
        kind = st["kind"]
        wc = shade(st["wall"], k)
        p0 = base(0)
        p1 = base(length)
        poly = [(p0[0], p0[1] - WALL_H), (p1[0], p1[1] - WALL_H), p1, p0]
        pygame.draw.polygon(surf, wc, poly)
        # bulkhead panel lines
        for t in range(1, length):
            pygame.draw.line(surf, shade(wc, 0.78), base(t, WALL_H), base(t), 1)
            pygame.draw.line(surf, shade(wc, 1.08), (base(t, WALL_H)[0] + 1, base(t, WALL_H)[1]), (base(t)[0] + 1, base(t)[1]), 1)
        # lower kick plate and mid rail
        for z, kk, th in ((0, 0.62, 14), (30, 1.18, 2)):
            band = [base(0, z + th), base(length, z + th), base(length, z), base(0, z)]
            if th > 4:
                pygame.draw.polygon(surf, shade(wc, kk), band)
            else:
                pygame.draw.line(surf, shade(st["trim"], k * kk), base(0, z), base(length, z), th)
        pygame.draw.line(surf, shade(wc, 1.25), base(0, 14), base(length, 14), 1)

        spans = self.wall_blocked_spans(room, side, st)
        runs = self._free_runs(length, spans)

        def in_span(t, pad=0.0):
            return any(a - pad <= t <= b + pad for a, b in spans)

        # ---- vertical bulkhead ribs with pipe clamps
        rib = shade(wc, 1.32)
        rib_dark = shade(wc, 0.5)
        t = 0.5
        while t < length - 0.2:
            if not in_span(t, 0.05) and t > 0.2:
                a = base(t, WALL_H - 3)
                b = base(t, 14)
                pygame.draw.line(surf, rib_dark, (a[0] + 2, a[1]), (b[0] + 2, b[1]), 2)
                pygame.draw.line(surf, rib, a, b, 3)
                pygame.draw.line(surf, shade(wc, 1.65), (a[0] - 1, a[1]), (b[0] - 1, b[1]), 1)
            t += 1.0

        # ---- upper-wall rectangular air duct with ventilation grilles
        duct_top, duct_bot = WALL_H - 8, WALL_H - 34
        duct_col = shade(mix_col(wc, (170, 180, 195), 0.35), 1.0)
        for a0, b0 in runs:
            quad = [base(a0, duct_top), base(b0, duct_top), base(b0, duct_bot), base(a0, duct_bot)]
            pygame.draw.polygon(surf, shade(duct_col, 0.92), quad)
            pygame.draw.polygon(surf, shade(duct_col, 0.55), quad, 1)
            pygame.draw.line(surf, shade(duct_col, 1.35), base(a0, duct_top - 2), base(b0, duct_top - 2), 2)
            pygame.draw.line(surf, shade(duct_col, 0.6), base(a0, duct_bot + 1), base(b0, duct_bot + 1), 2)
            # duct segment joints and grille slots
            tt = math.ceil(a0 * 2) / 2
            while tt < b0 - 0.1:
                if tt > a0 + 0.1 and abs(tt - round(tt)) < 0.01:
                    pygame.draw.line(surf, shade(duct_col, 0.6), base(tt, duct_top), base(tt, duct_bot), 2)
                tt += 0.5
            g = a0 + 0.25
            while g < b0 - 0.45:
                for j in range(4):
                    z = duct_top - 7 - j * 4
                    pygame.draw.line(surf, shade(duct_col, 0.42), base(g, z), base(g + 0.32, z), 2)
                g += 1.0

        # ---- bundled cabling / conduit pipes running along the wall under the duct
        if kind in ("cryo",):
            pipes = [(WALL_H - 48, (170, 225, 245)), (WALL_H - 58, (120, 190, 230)), (WALL_H - 68, (210, 240, 255))]
        elif kind in ("engineer", "reactor", "nacelle", "drive", "tube"):
            pipes = [(WALL_H - 48, (230, 140, 50)), (WALL_H - 58, (190, 110, 60)), (WALL_H - 68, (90, 160, 210))]
        elif kind in ("computer",):
            pipes = [(WALL_H - 48, (60, 200, 150)), (WALL_H - 58, (70, 150, 230)), (WALL_H - 68, (200, 210, 80))]
        else:
            pipes = [(WALL_H - 48, (120, 135, 160)), (WALL_H - 58, (90, 110, 140)), (WALL_H - 68, (170, 150, 90))]
        for a0, b0 in runs:
            for z, col in pipes:
                pygame.draw.line(surf, shade(col, k * 0.55), (base(a0, z)[0], base(a0, z)[1] + 2), (base(b0, z)[0], base(b0, z)[1] + 2), 5)
                pygame.draw.line(surf, shade(col, k), base(a0, z), base(b0, z), 4)
                pygame.draw.line(surf, shade(col, min(1.6, k * 1.45)), (base(a0, z)[0], base(a0, z)[1] - 1), (base(b0, z)[0], base(b0, z)[1] - 1), 1)
        # clamps + small status panels on the ribs
        t = 0.5
        idx = 0
        glow = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        while t < length - 0.2:
            if not in_span(t, 0.05) and t > 0.2:
                for z, col in pipes:
                    c = base(t, z)
                    pygame.draw.rect(surf, shade(wc, 0.5), (c[0] - 3, c[1] - 8, 7, 16), border_radius=2)
                    pygame.draw.rect(surf, shade(wc, 1.3), (c[0] - 3, c[1] - 8, 7, 16), 1, border_radius=2)
                if idx % 2 == 0:
                    # small glowing junction / status panel low on the bulkhead
                    c = base(t, 52)
                    pw, ph = 12, 16
                    pygame.draw.rect(surf, shade(wc, 0.55), (c[0] - pw / 2, c[1] - ph / 2, pw, ph), border_radius=2)
                    pygame.draw.rect(surf, shade(wc, 1.35), (c[0] - pw / 2, c[1] - ph / 2, pw, ph), 1, border_radius=2)
                    ncol = st["accent"] if idx % 4 == 0 else (110, 220, 255)
                    for j, lc in enumerate((ncol, (255, 190, 70), ncol)):
                        pygame.draw.circle(surf, lc, (int(c[0]), int(c[1] - 4 + j * 4)), 1)
                    pygame.draw.circle(glow, (*ncol, 45), (int(c[0]), int(c[1])), 12)
                idx += 1
            t += 1.0
        surf.blit(glow, (0, 0))

        # ---- theme-specific details on the lower wall
        if kind == "cryo":
            # frost-rimmed coolant manifold along the kick plate
            for a0, b0 in runs:
                z = 22
                pygame.draw.line(surf, (150, 200, 225), base(a0, z), base(b0, z), 6)
                pygame.draw.line(surf, (235, 250, 255), (base(a0, z)[0], base(a0, z)[1] - 2), (base(b0, z)[0], base(b0, z)[1] - 2), 2)
                tt = a0 + 0.3
                while tt < b0:
                    c = base(tt, z)
                    pygame.draw.circle(surf, (240, 252, 255), (int(c[0]), int(c[1] + 3)), 2)
                    tt += 0.35
        elif kind == "computer":
            # tall server-rack strips with blinking status LEDs
            t = 1.0
            while t < length - 0.6:
                if not in_span(t, 0.45):
                    quad = [base(t - 0.32, 104), base(t + 0.32, 104), base(t + 0.32, 34), base(t - 0.32, 34)]
                    pygame.draw.polygon(surf, shade(wc, 0.55), quad)
                    pygame.draw.polygon(surf, shade(wc, 1.3), quad, 1)
                    for j in range(8):
                        z = 40 + j * 8
                        lc = [(80, 255, 150), (90, 220, 255), (255, 200, 70)][(j + int(t)) % 3]
                        pygame.draw.line(surf, lc, base(t - 0.2, z), base(t + 0.2, z), 2)
                t += 1.0
        elif kind in ("engineer", "reactor", "nacelle", "drive"):
            # yellow / black hazard striping along the lower bulkhead
            for a0, b0 in runs:
                tt = a0
                i = 0
                while tt < b0 - 0.01:
                    t2 = min(b0, tt + 0.25)
                    col = (235, 195, 50) if i % 2 == 0 else (30, 30, 34)
                    quad = [base(tt, 30), base(t2, 30), base(t2, 16), base(tt, 16)]
                    pygame.draw.polygon(surf, col, quad)
                    tt = t2
                    i += 1
        elif kind in ("bridge", "lab") and side == "N":
            pass

        # top edge
        pygame.draw.line(surf, shade(wc, 1.4), (p0[0], p0[1] - WALL_H), (p1[0], p1[1] - WALL_H), 3)

        # windows on bridge / lab north wall, with an overhead instrument brow
        if kind in ("bridge", "lab") and side == "N":
            for t in range(length):
                if room.doors.get("N") and room.door_span("N")[0] - 1 <= t < room.door_span("N")[1] + 1:
                    continue
                a = base(t + 0.15, WALL_H - 44)
                b = base(t + 0.85, WALL_H - 44)
                c = base(t + 0.85, WALL_H - 104)
                d = base(t + 0.15, WALL_H - 104)
                pygame.draw.polygon(surf, (8, 10, 28), [a, b, c, d])
                pygame.draw.polygon(surf, (120, 150, 190), [a, b, c, d], 2)
                for i in range(4):
                    sx = a[0] + (b[0] - a[0]) * (0.15 + 0.22 * i)
                    sy = a[1] + (b[1] - a[1]) * (0.15 + 0.22 * i) - 16 - 9 * ((t + i) % 3)
                    pygame.draw.circle(surf, (230, 235, 255), (int(sx), int(sy)), 1)
                # instrument brow above the viewport
                e = base(t + 0.2, WALL_H - 8)
                f = base(t + 0.8, WALL_H - 8)
                g = base(t + 0.8, WALL_H - 36)
                hh = base(t + 0.2, WALL_H - 36)
                pygame.draw.polygon(surf, shade(wc, 0.6), [e, f, g, hh])
                pygame.draw.polygon(surf, shade(wc, 1.3), [e, f, g, hh], 1)
                for i in range(3):
                    q = base(t + 0.32 + i * 0.18, WALL_H - 22)
                    pygame.draw.circle(surf, [(90, 230, 255), (255, 200, 80), (120, 255, 160)][(t + i) % 3], (int(q[0]), int(q[1])), 2)

        # doorway recess: dark passage behind the sliding blast doors (drawn live)
        if side in room.doors:
            a, b = room.door_span(side)
            dh = doors.DOOR_H
            pts = [base(a, dh), base(b, dh), base(b), base(a)]
            pygame.draw.polygon(surf, (6, 8, 16), pts)
            inner = [base(a + 0.12, dh - 6), base(b - 0.12, dh - 6), base(b - 0.12), base(a + 0.12)]
            pygame.draw.polygon(surf, (12, 18, 32), inner)
            pygame.draw.line(surf, (70, 150, 190), base(a + 0.15, 2), base(b - 0.15, 2), 2)

    def door_label(self, room):
        gx, gy = room.grid
        return f"{gx + 1}{'ABCDEFGH'[gy % 8]}"

    def draw_blast_door(self, v, room, side):
        st = self.doors_state.get(side)
        amount = st["amount"] if st else 0.0
        # smooth ease so the leaves glide to a stop
        eased = amount * amount * (3 - 2 * amount)
        locked = self.door_locked(room, side)
        front = side in ("S", "E")
        shade_k = 1.0 if side in ("N", "S") else 0.86
        doors.draw_door(self.screen, v, room, side, 0.0 if locked else eased, locked,
                        label=self.door_label(room), shade_k=shade_k, recess=front,
                        clip=self.door_clip(v, room, side))

    def door_clip(self, v, room, side):
        """Mask that hides the sliding leaves once they pass into the jambs."""
        cache = self.__dict__.setdefault("_door_clip_cache", {})
        key = (room.id, side)
        if key not in cache:
            a, b = room.door_span(side)
            pad = 0.02
            dh = doors.DOOR_H + 1
            if side == "N":
                pts = [v.p(a - pad, 0, dh), v.p(b + pad, 0, dh), v.p(b + pad, 0, -3), v.p(a - pad, 0, -3)]
            elif side == "S":
                pts = [v.p(a - pad, room.h, dh), v.p(b + pad, room.h, dh), v.p(b + pad, room.h, -3), v.p(a - pad, room.h, -3)]
            elif side == "W":
                pts = [v.p(0, a - pad, dh), v.p(0, b + pad, dh), v.p(0, b + pad, -3), v.p(0, a - pad, -3)]
            else:
                pts = [v.p(room.w, a - pad, dh), v.p(room.w, b + pad, dh), v.p(room.w, b + pad, -3), v.p(room.w, a - pad, -3)]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            rect = pygame.Rect(int(min(xs)) - 2, int(min(ys)) - 2, int(max(xs) - min(xs)) + 5, int(max(ys) - min(ys)) + 5)
            mask = pygame.Surface(rect.size, pygame.SRCALPHA)
            pygame.draw.polygon(mask, (255, 255, 255, 255), [(p[0] - rect.x, p[1] - rect.y) for p in pts])
            cache[key] = (rect, mask)
        return cache[key]

    def draw_room(self):
        bg, v = self.room_background(self.room_id)
        self.screen.blit(bg, (0, 0))
        if self.door_room != self.room_id:
            self.reset_doors()
        for side in self.room.doors:
            if side in ("N", "W"):
                self.draw_blast_door(v, self.room, side)
        rid = self.room_id
        room = self.room
        t = self.title_t
        if rid == "bridge":
            bridge.draw_viewscreen(self.screen, v, room, t, ready=self.all_online(),
                                   jumping=self.state == "victory_anim")
        elif ship.STYLES[room.style]["kind"] == "lab":
            self.draw_viewport_stars(v, room, t)
        if rid in ("reactor", "hyperspace"):
            self.draw_core_pulse(v, rid, t)
        if rid == "pod_bay_doors":
            podbay.draw_live(self.screen, v, room, t)
        if rid == "brig":
            self.draw_brig(v, t)
        items = []   # (depth, fn)
        for kind, x, y in ship.PROPS.get(rid, []):
            if kind == "hyperdrive":
                depth = x + y + ship.FOOT[kind][0]
            else:
                depth = x + y + (0.8 if kind in ("drive_core",) else 0.4)
            items.append((depth, lambda k=kind, x=x, y=y: self.draw_prop(v, k, x, y, t)))
        for sid, s in ship.SYSTEMS.items():
            if s["room"] != rid:
                continue
            x, y = self.system_pos(sid)
            items.append((x + y + 0.4, lambda sid=sid, x=x, y=y: self.draw_system(v, sid, x, y, t)))
        for p in self.parts:
            if not p["taken"] and p["room"] == rid:
                items.append((p["x"] + p["y"] - 0.2, lambda p=p: self.draw_part(v, p, t)))
        if rid == ship.BRIG_BOLT[0] and not self.bolt_taken:
            bx, by = ship.BRIG_BOLT[1], ship.BRIG_BOLT[2]
            items.append((bx + by - 0.2, lambda bx=bx, by=by: self.draw_bolt(v, bx, by, t)))
        for a in self.aliens.get(rid, []):
            items.append((a.x + a.y, lambda a=a: self.draw_alien(v, a, t)))
        rb = getattr(self, "runaway", None)
        if rb is not None and rb.room == rid:
            items.append((rb.x + rb.y, lambda rb=rb: self.draw_runaway(v, rb, t)))
        for x, y, sid in ship.SPARKS.get(rid, []):
            if not self.fixed[sid]:
                items.append((x + y - 0.5, lambda x=x, y=y: self.draw_spark_hazard(v, x, y, t)))
        blink = self.invuln > 0 and int(self.invuln * 10) % 2 == 0
        items.sort(key=lambda it: it[0])
        for _, fn in items:
            fn()
        blink_player = blink
        if not blink_player:
            self.draw_player(v)
            if rid == "hyperspace":
                self.occlude_player_with_hyperdrive(v)
        if rid == "brig":
            self.occlude_brig_front(v, t)
        # front-wall blast doors sit on the near edges; drawn after the props and the
        # player so the character is seen through the translucent near-side doors, like
        # foreground walls in an isometric view. Effects, popups, prompts, the HUD and
        # the room fade are all drawn after these doors and stay on top of them.
        for side in room.doors:
            if side in ("S", "E"):
                self.draw_blast_door(v, room, side)
        for fx in self.effects:
            if fx["room"] == rid:
                self.draw_effect(v, fx)
        for text, x, y, life, col in self.popups:
            sx, sy = v.p(x, y, 120 + (1.3 - life) * 30)
            self.text(text, "mid", col, (sx, sy), "center")
        # prompt
        pr = self.prompt() if self.state == "play" else ""
        if pr:
            f = self.fonts["mid"]
            img = f.render(pr, True, (255, 255, 255))
            r = img.get_rect(center=(W // 2, H - BOTTOM_H - 22))
            box = r.inflate(24, 10)
            s = pygame.Surface(box.size, pygame.SRCALPHA)
            pygame.draw.rect(s, (8, 12, 26, 210), s.get_rect(), border_radius=8)
            pygame.draw.rect(s, (90, 200, 255, 220), s.get_rect(), 2, border_radius=8)
            self.screen.blit(s, box)
            self.screen.blit(img, r)

    def viewport_quads(self, v, room):
        cache = self.__dict__.setdefault("_vp_cache", {})
        key = (room.id, self.unlocked)
        if key not in cache:
            quads = []
            length = room.w
            base = lambda tt, z=0: v.p(tt, 0, z)
            for ti in range(length):
                if room.doors.get("N") and room.door_span("N")[0] - 1 <= ti < room.door_span("N")[1] + 1:
                    continue
                a = base(ti + 0.15, WALL_H - 44)
                b = base(ti + 0.85, WALL_H - 44)
                c = base(ti + 0.85, WALL_H - 104)
                d = base(ti + 0.15, WALL_H - 104)
                rnd = random.Random(room.id.__hash__() % 1000 * 31 + ti)
                stars = [(rnd.uniform(0.08, 0.92), rnd.uniform(0.1, 0.9), rnd.uniform(0, math.tau),
                          rnd.uniform(1.2, 3.2), rnd.random() < 0.25) for _ in range(5)]
                quads.append(((a, b, c, d), stars, ti))
            cache[key] = quads
        return cache[key]

    def draw_viewport_stars(self, v, room, t):
        """Twinkling stars drifting slowly across the panoramic viewports."""
        scr = self.screen
        for (a, b, c, d), stars, ti in self.viewport_quads(v, room):
            # redraw the glass so the baked-in static stars are replaced by live ones
            pygame.draw.polygon(scr, (6, 8, 26), [a, b, c, d])
            # faint nebula wash
            neb = pygame.Surface((W, H), pygame.SRCALPHA)
            pygame.draw.polygon(neb, (60, 30, 110, 55), [a, b, c, d])
            scr.blit(neb, (0, 0))
            for u, w, ph, sp, big in stars:
                u = (u + t * 0.012) % 1.0
                u = 0.06 + u * 0.88
                # bilinear interpolation inside the parallelogram: bottom edge a->b, top edge d->c
                bx = a[0] + (b[0] - a[0]) * u
                by = a[1] + (b[1] - a[1]) * u
                tx = d[0] + (c[0] - d[0]) * u
                ty = d[1] + (c[1] - d[1]) * u
                px = bx + (tx - bx) * w
                py = by + (ty - by) * w
                tw = 0.5 + 0.5 * math.sin(t * sp + ph)
                col = (int(150 + 105 * tw), int(160 + 95 * tw), 255)
                if big and tw > 0.55:
                    pygame.draw.line(scr, col, (px - 3, py), (px + 3, py), 1)
                    pygame.draw.line(scr, col, (px, py - 3), (px, py + 3), 1)
                else:
                    pygame.draw.circle(scr, col, (int(px), int(py)), 1 if tw < 0.6 else 2)
            pygame.draw.polygon(scr, (120, 150, 190), [a, b, c, d], 2)

    def draw_core_pulse(self, v, rid, t):
        """Soft pulsing glow on the deck around the reactor / drive pad."""
        for kind, x, y in ship.DECALS.get(rid, []):
            if kind not in ("reactor_pad", "drive_pad"):
                continue
            col = (90, 255, 210) if kind == "reactor_pad" else (190, 140, 255)
            pulse = 0.5 + 0.5 * math.sin(t * 2.4)
            k = ship.HYPERDRIVE_SCALE if kind == "drive_pad" else 1.0
            scenery.glow_blob(self.screen, v, x, y, 1.5 * k, col, int(30 + 40 * pulse))
            r = (1.0 + 0.25 * pulse) * k
            scenery.deck_ellipse(self.screen, v, x, y, r, col, round(2 * k))

    def shadow(self, v, x, y, rx, ry=None, alpha=110):
        ry = ry or rx * 0.5
        sx, sy = v.p(x, y)
        s = pygame.Surface((rx * 2, int(ry * 2) + 2), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (0, 0, 0, alpha), s.get_rect())
        self.screen.blit(s, (sx - rx, sy - ry))

    def blit_bottom(self, img, sx, sy, lift=0):
        self.screen.blit(img, (sx - img.get_width() / 2, sy - img.get_height() - lift))

    def draw_prop(self, v, kind, x, y, t):
        sx, sy = v.p(x, y)
        if kind in ("pod_n", "pod_w"):
            # Wall-mounted cryo bay. The sprite's back is on its upper-right side, so it
            # sits flush on the north-east wall; mirrored, it sits flush on the north-west wall.
            img = self.art.spr["cryo_rack"]
            if kind == "pod_n":
                ax, ay = x + 0.66, y + 0.88
            else:
                img = pygame.transform.flip(img, True, False)
                ax, ay = x + 0.88, y + 0.66
            sx, sy = v.p(ax, ay)
            self.blit_bottom(img, sx, sy + 10)
            # status light pulse
            warm = min(1.0, self.cryo_warm / CRYO_SECONDS)
            col = mix_col((80, 230, 255), (255, 90, 60), warm)
            pulse = 0.6 + 0.4 * math.sin(t * 3 + x * 2 + y * 2)
            lx = sx + (24 if kind == "pod_n" else -24)
            pygame.draw.circle(self.screen, col, (int(lx), int(sy - 4)), int(2 + 2 * pulse))
        elif kind == "helm":
            img = self.art.spr["helm"]
            self.shadow(v, x, y, 80, 36)
            if not self.all_online():
                img = img.copy()
                img.fill((120, 120, 140, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self.blit_bottom(img, sx, sy + 10)
            if self.all_online():
                glow = pygame.Surface((200, 80), pygame.SRCALPHA)
                pygame.draw.ellipse(glow, (80, 200, 255, int(60 + 40 * math.sin(t * 4))), glow.get_rect())
                self.screen.blit(glow, (sx - 100, sy - 40), special_flags=pygame.BLEND_ADD)
        elif kind == "console_deco":
            img = self.art.spr["console_online"]
            self.shadow(v, x, y, 36)
            self.blit_bottom(img, sx, sy + 6)
        elif kind == "hyperdrive":
            k = ship.HYPERDRIVE_SCALE
            img = self.hyperdrive_image()
            self.shadow(v, x, y, img.get_width() * 0.45)
            self.blit_bottom(img, sx, sy + 6 * k)
        elif kind in scenery.PROPS or kind == "eva_pod":
            scenery.draw_prop(self.screen, v, kind, x, y, t)
        else:
            img = self.art.spr.get(kind)
            if img is None:
                return
            self.shadow(v, x, y, img.get_width() * 0.45)
            self.blit_bottom(img, sx, sy + 6)

    def hyperdrive_image(self):
        img = self.__dict__.get("_hyperdrive_img")
        if img is None:
            src = self.art.spr["drive_core"]
            k = ship.HYPERDRIVE_SCALE
            img = pygame.transform.smoothscale(src, (round(src.get_width() * k), round(src.get_height() * k)))
            self._hyperdrive_img = img
        return img

    def occlude_player_with_hyperdrive(self, v):
        """The enlarged hyperdrive hides a player walking behind it, leaving a faint outline."""
        for kind, x, y in ship.PROPS.get(self.room_id, []):
            if kind != "hyperdrive":
                continue
            hx, hy = ship.FOOT[kind]
            if self.px >= x + hx or self.py >= y + hy:
                continue
            frame = int(self.walk_phase * 8) % 8 if self.walking else None
            player, (ax, ay) = self.art.char(self.character, self.facing, frame)
            psx, psy = v.p(self.px, self.py)
            prect = player.get_rect(topleft=(round(psx - ax), round(psy - ay)))
            # include the player's shadow
            area = prect.inflate(12, 12).union(pygame.Rect(round(psx - 24), round(psy - 12), 48, 26))
            img = self.hyperdrive_image()
            sx, sy = v.p(x, y)
            dpos = (round(sx - img.get_width() / 2), round(sy + 6 * ship.HYPERDRIVE_SCALE - img.get_height()))
            old_clip = self.screen.get_clip()
            self.screen.set_clip(area.clip(old_clip))
            self.screen.blit(img, dpos)
            ghost = player.copy()
            ghost.set_alpha(70)
            self.screen.blit(ghost, prect)
            self.screen.set_clip(old_clip)

    def draw_system(self, v, sid, x, y, t):
        s = ship.SYSTEMS[sid]
        sx, sy = v.p(x, y)
        fixed = self.fixed[sid]
        if s["kind"] == "robot":
            img = self.art.spr["robot_repaired" if fixed else "robot_broken"]
            self.shadow(v, x, y, 34)
            lift = abs(math.sin(t * 3)) * 3 if fixed else 0
            self.blit_bottom(img, sx, sy + 6, lift)
            if not fixed:
                self.sparks(sx + 10, sy - 50, t, 5)
                self.beacon(sx, sy - img.get_height() - 14, t)
            else:
                pygame.draw.circle(self.screen, (120, 255, 160), (int(sx), int(sy - img.get_height() - 8 + lift)), 3)
        else:
            img = self.art.spr["console_online" if fixed else "console_offline"]
            self.shadow(v, x, y, 36)
            self.blit_bottom(img, sx, sy + 6)
            if not fixed:
                self.sparks(sx + 18, sy - 40, t, 4)
                self.beacon(sx, sy - img.get_height() - 12, t)
            else:
                # flicker scan line
                yy = sy - 95 + (t * 30 % 30)
                pygame.draw.line(self.screen, (180, 255, 210), (sx - 14, yy), (sx + 12, yy - 6), 1)
        # label plate
        name = s["name"]
        col = (130, 255, 170) if fixed else (255, 190, 110)
        f = self.fonts["smallb"]
        img2 = f.render(name, True, col)
        r = img2.get_rect(center=(sx, sy + 20))
        bg = pygame.Surface(r.inflate(10, 4).size, pygame.SRCALPHA)
        bg.fill((5, 8, 18, 170))
        self.screen.blit(bg, r.inflate(10, 4))
        self.screen.blit(img2, r)

    def beacon(self, x, y, t):
        """Pulsing red warning beacon above an offline system."""
        pulse = 0.5 + 0.5 * math.sin(t * 5.0)
        r = int(10 + 8 * pulse)
        g = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
        pygame.draw.circle(g, (255, 50, 40, int(50 + 70 * pulse)), (r + 1, r + 1), r)
        self.screen.blit(g, (x - r - 1, y - r - 1), special_flags=pygame.BLEND_ADD)
        pygame.draw.circle(self.screen, (120, 20, 20), (int(x), int(y)), 6)
        pygame.draw.circle(self.screen, (int(170 + 85 * pulse), int(40 + 40 * pulse), 40), (int(x), int(y)), 4)
        pygame.draw.circle(self.screen, (255, 200, 190), (int(x - 1), int(y - 1)), 1)

    def sparks(self, x, y, t, n):
        rnd = random.Random(int(t * 12))
        for i in range(n):
            a = rnd.uniform(0, math.tau)
            d = rnd.uniform(2, 16)
            col = rnd.choice([(255, 240, 140), (255, 180, 60), (200, 230, 255)])
            pygame.draw.line(self.screen, col, (x, y), (x + math.cos(a) * d, y + math.sin(a) * d), 2)

    def draw_part(self, v, p, t):
        img = self.art.spr[p["part"]]
        sx, sy = v.p(p["x"], p["y"])
        bob = 6 + math.sin(t * 3 + p["x"]) * 4
        self.shadow(v, p["x"], p["y"], 18, 9, 90)
        pulse = 0.5 + 0.5 * math.sin(t * 3.5 + p["y"])
        gw, gh = 64, 30
        glow = pygame.Surface((gw, gh), pygame.SRCALPHA)
        for i in range(3, 0, -1):
            pygame.draw.ellipse(glow, (255, 220, 110, int((25 + 25 * pulse) * (4 - i) / 3)),
                                (gw * (3 - i) / 6, gh * (3 - i) / 6, gw * i / 3, gh * i / 3))
        self.screen.blit(glow, (sx - gw / 2, sy - gh / 2), special_flags=pygame.BLEND_ADD)
        ring = pygame.Surface((gw, gh), pygame.SRCALPHA)
        pygame.draw.ellipse(ring, (255, 230, 140, int(90 + 80 * pulse)), ring.get_rect(), 2)
        self.screen.blit(ring, (sx - gw / 2, sy - gh / 2))
        self.blit_bottom(img, sx, sy, bob)
        # glint
        g = (math.sin(t * 5 + p["y"]) + 1) / 2
        if g > 0.8:
            gx, gy = sx + 8, sy - bob - img.get_height() + 6
            pygame.draw.line(self.screen, (255, 255, 255), (gx - 5, gy), (gx + 5, gy), 1)
            pygame.draw.line(self.screen, (255, 255, 255), (gx, gy - 5), (gx, gy + 5), 1)

    def alien_frame(self, a):
        """Painted animation frame for an alien, cycling on its own clock."""
        info = ALIEN_INFO[a.species]
        frames = self.art.alien_frames.get(a.species)
        if not frames:
            return self.art.spr[info["sprite"]]
        rate = info.get("fps", 6.0) * (0.45 if a.calm > 0 else 1.0)
        return frames[int(a.t * rate) % len(frames)]

    def draw_alien(self, v, a, t):
        info = ALIEN_INFO[a.species]
        img = self.alien_frame(a)
        sx, sy = v.p(a.x, a.y)
        if info.get("flies"):
            lift = 26 + math.sin(a.t * 2.5) * 6
            self.shadow(v, a.x, a.y, 18, 9, 70)
        else:
            lift = abs(math.sin(a.t * 8)) * 4
            self.shadow(v, a.x, a.y, 22, 10, 100)
        if a.dx > 0.1 and a.species != "jelly":
            img = pygame.transform.flip(img, True, False)
        if a.calm > 0:
            img = img.copy()
            img.fill((150, 170, 255, 255), special_flags=pygame.BLEND_RGBA_MULT)
        self.blit_bottom(img, sx, sy + 4, lift)


    def draw_objective(self):
        if self.state not in ("play", "map", "pause"):
            return
        if self.brig_done:
            text = "Objective complete: runaway robot secured in the Brig"
            col = (140, 255, 170)
        elif self.bolt_fitted:
            text = "Objective: lead the runaway robot into the Brig cell"
            col = (255, 220, 120)
        elif self.bolt_taken:
            text = "Objective: fit the restraining bolt to the runaway robot"
            col = (255, 220, 120)
        else:
            text = "Objective: trap the runaway robot in the Brig"
            col = (255, 220, 120)
        img = self.fonts["smallb"].render(text, True, col)
        r = img.get_rect(bottomleft=(16, H - BOTTOM_H - 12))
        box = r.inflate(16, 8)
        plate = pygame.Surface(box.size, pygame.SRCALPHA)
        pygame.draw.rect(plate, (8, 12, 26, 190), plate.get_rect(), border_radius=6)
        pygame.draw.rect(plate, col, plate.get_rect(), 1, border_radius=6)
        self.screen.blit(plate, box)
        self.screen.blit(img, r)

    def draw_bolt(self, v, x, y, t):
        sx, sy = v.p(x, y)
        bob = math.sin(t * 3) * 2
        pygame.draw.ellipse(self.screen, (20, 22, 30), (sx - 12, sy - 5, 24, 10))
        pygame.draw.circle(self.screen, (210, 180, 70), (int(sx), int(sy - 10 + bob)), 8)
        pygame.draw.circle(self.screen, (255, 230, 140), (int(sx - 2), int(sy - 12 + bob)), 3)
        pygame.draw.rect(self.screen, (180, 60, 50), (sx - 3, sy - 8 + bob, 6, 5))


    def brig_sprite(self, name, height):
        key = ("_brig_spr", name, height)
        img = self.__dict__.get(key)
        if img is None:
            src = self.art.spr[name]
            w = max(1, int(round(src.get_width() * height / src.get_height())))
            img = pygame.transform.smoothscale(src, (w, int(height)))
            self.__dict__[key] = img
        return img

    def draw_brig_partition(self, v):
        """Solid bulkhead forming the starboard side of the cell, same height and style as the room walls."""
        import scenery
        p = ship.BRIG_PART
        st = ship.STYLES["brig"]
        wc = st["wall"]
        x0, x1, y0, y1 = p["x0"], p["x1"], p["y0"], p["y1"]
        scenery.box(self.screen, v, x0, y0, x1, y1, 0, WALL_H, wc, top=shade(wc, 1.22),
                    outline=shade(wc, 0.45), k_left=0.72, k_right=0.95)
        # panel lines on the guard face (+x) and the near end (+y)
        t = 1.0
        while t < y1 - 0.3:
            a0 = v.p(x1, t, WALL_H)
            a1 = v.p(x1, t, 0)
            pygame.draw.line(self.screen, shade(wc, 0.72), a0, a1, 1)
            t += 1.0
        # kick plate and mid rail on both visible faces
        for z, th, k in ((0, 14, 0.62), (30, 3, 1.0)):
            col = shade(wc, k) if th > 4 else shade(st["trim"], 0.95)
            band = [v.p(x1, y0, z + th), v.p(x1, y1, z + th), v.p(x1, y1, z), v.p(x1, y0, z)]
            pygame.draw.polygon(self.screen, col, band)
            band = [v.p(x0, y1, z + th), v.p(x1, y1, z + th), v.p(x1, y1, z), v.p(x0, y1, z)]
            pygame.draw.polygon(self.screen, shade(col, 0.8), band)
        # upper duct band on the guard face
        duct = [v.p(x1, y0, WALL_H - 8), v.p(x1, y1, WALL_H - 8), v.p(x1, y1, WALL_H - 34), v.p(x1, y0, WALL_H - 34)]
        pygame.draw.polygon(self.screen, shade(wc, 1.18), duct)
        pygame.draw.polygon(self.screen, shade(wc, 0.55), duct, 1)
        # ribs
        t = 0.5
        while t < y1 - 0.2:
            a0 = v.p(x1, t, WALL_H - 36)
            a1 = v.p(x1, t, 34)
            pygame.draw.line(self.screen, shade(wc, 1.35), a0, a1, 3)
            t += 1.0
        # top cap edge highlight
        pygame.draw.line(self.screen, shade(wc, 1.45), v.p(x0, y1, WALL_H), v.p(x1, y1, WALL_H), 2)
        pygame.draw.line(self.screen, shade(wc, 1.45), v.p(x1, y0, WALL_H), v.p(x1, y1, WALL_H), 2)

    def _brig_crest_surface(self, v):
        tex, tiles, th = royal.crest_texture()
        key = (id(tex), round(v.ox, 2), round(v.oy, 2))
        cached = self._brig_crest_cache.get(key)
        if cached is not None:
            return cached
        p = ship.BRIG_PART
        centre = 3.1
        left = royal.screen_left("W", centre, tiles)
        tmp = pygame.Surface((W, H), pygame.SRCALPHA)
        royal.blit_wall(tmp, v, "W", left, royal.CREST_TOP, tex)
        bbox = tmp.get_bounding_rect()
        dx = p["x1"] * TILE_W / 2
        dy = p["x1"] * TILE_H / 2
        if bbox.width > 0 and bbox.height > 0:
            crop = tmp.subsurface(bbox).copy()
            val = (crop, (bbox.x + dx, bbox.y + dy))
        else:
            val = (None, (0, 0))
        self._brig_crest_cache = {key: val}
        return val

    def draw_brig_crest(self, v):
        """RSF crest on the guard face of the partition, projected like the Captain's Ready Room crest."""
        surf, pos = self._brig_crest_surface(v)
        if surf is not None:
            self.screen.blit(surf, pos)

    def occlude_brig_front(self, v, t):
        """Redraw the bars and partition over anyone standing behind them. The prisoner is never redrawn over the bars."""
        c = ship.BRIG_CELL
        p = ship.BRIG_PART
        fy = c["y1"]
        rb = self.runaway
        robot_here = rb is not None and rb.room == "brig"

        def behind_bars(x, y):
            return y < fy + 0.05 and x < p["x1"] + 0.1

        def behind_part(x, y):
            return x < p["x1"] and y < p["y1"] + 0.3

        player_behind_bars = behind_bars(self.px, self.py)
        robot_behind_bars = robot_here and behind_bars(rb.x, rb.y)
        player_behind_part = behind_part(self.px, self.py)
        robot_behind_part = robot_here and behind_part(rb.x, rb.y)
        if player_behind_part or robot_behind_part:
            self.draw_brig_partition(v)
            self.draw_brig_crest(v)
        if player_behind_bars or robot_behind_bars or player_behind_part or robot_behind_part:
            self.draw_brig(v, t, front_only=True)
        # anyone on the guard side is in front of the bars and the partition
        if robot_here and not robot_behind_bars and not robot_behind_part:
            if player_behind_bars or robot_behind_bars or player_behind_part or robot_behind_part:
                self.draw_runaway(v, rb, t)
        if not player_behind_bars and not player_behind_part:
            if player_behind_bars or robot_behind_bars or player_behind_part or robot_behind_part:
                self.draw_player(v)

    def draw_brig(self, v, t, front_only=False):
        """Holding cell set into the back corner of the Brig, barred front from wall to partition."""
        import scenery
        c = ship.BRIG_CELL
        p = ship.BRIG_PART
        x0, x1, fy = c["x0"], c["x1"], c["y1"]
        d0, d1 = c["door0"], c["door1"]
        HGT = 150
        locked = self.brig_locked

        def bar(x, y, height, w=5, col=(188, 196, 210)):
            sx, sy = v.p(x, y)
            pygame.draw.line(self.screen, (40, 44, 54), (sx + 2, sy), (sx + 2, sy - height), w + 2)
            pygame.draw.line(self.screen, col, (sx, sy), (sx, sy - height), w)
            pygame.draw.line(self.screen, (236, 240, 246), (sx - 1, sy - 2), (sx - 1, sy - height + 2), 1)

        def beam(ax, bx, y, z, thick, col, dy=0.0):
            p0 = v.p(ax, y + dy, z)
            p1 = v.p(bx, y + dy, z)
            pygame.draw.line(self.screen, col, p0, p1, thick)

        def front():
            # floor rail and header beam, anchored into the north-west wall and the partition
            rail_y = fy
            for z, thick, col in ((6, 12, (58, 62, 74)), (10, 6, (128, 136, 150))):
                beam(x0, x1 + 0.1, rail_y, z, thick, col)
            # bars
            spans = [(x0 + 0.12, d0 - 0.06), (d1 + 0.06, x1 - 0.05)]
            for a, b in spans:
                n = max(2, int(round((b - a) / 0.30)))
                for i in range(n + 1):
                    bar(a + (b - a) * i / n, fy, HGT)
            # header beam
            beam(x0 - 0.02, x1 + 0.12, fy, HGT + 6, 16, (52, 56, 68))
            beam(x0 - 0.02, x1 + 0.12, fy, HGT + 10, 6, (150, 158, 172))
            beam(x0 - 0.02, x1 + 0.12, fy, HGT - 1, 3, (96, 102, 116))
            # cell door frame
            def door_frame():
                for x in (d0, d1):
                    sx, sy = v.p(x, fy)
                    pygame.draw.line(self.screen, (44, 48, 58), (sx + 2, sy + 2), (sx + 2, sy - HGT - 12), 12)
                    pygame.draw.line(self.screen, (170, 178, 192), (sx - 2, sy), (sx - 2, sy - HGT - 10), 4)
                beam(d0 - 0.08, d1 + 0.08, fy, HGT + 8, 18, (60, 64, 76))
                beam(d0 - 0.08, d1 + 0.08, fy, HGT + 13, 5, (176, 184, 198))


            door_frame()

            # the cell door is a force field only: a clear opening when unlocked,
            # a smooth translucent energy sheet filling the frame when locked
            if locked:
                import numpy as np
                l, r = v.p(d0, fy), v.p(d1, fy)
                left, right = int(math.floor(l[0])), int(math.ceil(r[0]))
                top = int(math.floor(l[1] - HGT))
                bottom = int(math.ceil(r[1])) + 1
                fw, fh = max(1, right - left), max(1, bottom - top)
                field = pygame.Surface((fw, fh), pygame.SRCALPHA)
                xs = np.arange(fw, dtype=np.float32)[:, None] + left
                ys = np.arange(fh, dtype=np.float32)[None, :] + top
                u = (xs - l[0]) / (r[0] - l[0])
                h = (l[1] + (r[1] - l[1]) * u) - ys
                inside = (u >= 0) & (u <= 1) & (h >= 0) & (h <= HGT)
                pulse = 0.5 + 0.5 * math.sin(t * 3.0)
                # soft glow that deepens towards the frame, with no lines or bars
                edge_x = np.minimum(u, 1 - u) * (r[0] - l[0])
                edge_y = np.minimum(h, HGT - h)
                edge = np.clip(np.minimum(edge_x, edge_y), 0, None)
                glow = np.exp(-edge / 14.0)
                shimmer = 0.5 + 0.5 * np.sin(u * 3.1 + h / 55.0 - t * 1.7)
                alpha = 92 + 10 * pulse + 12 * shimmer + 88 * glow
                rgba = np.zeros((fw, fh, 4), dtype=np.uint8)
                rgba[..., 0] = 255
                rgba[..., 1] = np.clip(48 + 86 * glow + 12 * shimmer, 0, 255)
                rgba[..., 2] = np.clip(58 + 80 * glow + 12 * shimmer, 0, 255)
                rgba[..., 3] = np.where(inside, np.clip(alpha, 0, 255), 0)
                pygame.surfarray.pixels3d(field)[:] = rgba[..., :3]
                pygame.surfarray.pixels_alpha(field)[:] = rgba[..., 3]
                self.screen.blit(field, (left, top))
                door_frame()          # keep the frame cleanly in front of the field
            else:
                # open doorway: dark threshold only, no field
                bl = v.p(d0 + 0.1, fy)
                br = v.p(d1 - 0.1, fy)
                pygame.draw.line(self.screen, (30, 32, 40), bl, br, 3)

            # small force-field emitters set into the door posts
            for x in (d0, d1):
                for z in (35, 75, 115):
                    ex, ey = v.p(x, fy, z)
                    pygame.draw.rect(self.screen, (30, 33, 42), (int(ex) - 4, int(ey) - 6, 9, 12), border_radius=2)
                    col = (255, 105, 90) if locked else (80, 205, 120)
                    pygame.draw.rect(self.screen, col, (int(ex) - 1, int(ey) - 3, 3, 6), border_radius=1)

            # lock lamps on the door posts
            for x in (d0, d1):
                sx, sy = v.p(x, fy, HGT + 22)
                pulse = 0.5 + 0.5 * math.sin(t * 5 + x)
                lamp = (255, int(50 + 60 * pulse), 40) if locked else (70, int(190 + 50 * pulse), 100)
                pygame.draw.circle(self.screen, (28, 30, 36), (int(sx), int(sy)), 6)
                pygame.draw.circle(self.screen, lamp, (int(sx), int(sy)), 4)
            # CELL sign on the header beam
            cx, cy = v.p((d0 + d1) / 2, fy, HGT + 8)
            label = self.fonts["smallb"].render("CELL", True, (255, 232, 150))
            rr = label.get_rect(center=(cx, cy))
            plate = rr.inflate(16, 6)
            pygame.draw.rect(self.screen, (22, 24, 32), plate, border_radius=3)
            pygame.draw.rect(self.screen, (226, 186, 74), plate, 2, border_radius=3)
            self.screen.blit(label, rr)

        if front_only:
            front()
            return

        # distinct cell floor
        floor = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
        quad = [v.p(x0, 0), v.p(p["x1"], 0), v.p(p["x1"], fy), v.p(x0, fy)]
        pygame.draw.polygon(floor, (46, 44, 52, 255), quad)
        # plate seams
        step = 1.0
        xx = x0 + step
        while xx < x1:
            pygame.draw.line(floor, (30, 28, 36, 255), v.p(xx, 0), v.p(xx, fy), 2)
            pygame.draw.line(floor, (66, 62, 72, 255), v.p(xx + 0.03, 0), v.p(xx + 0.03, fy), 1)
            xx += step
        yy = step
        while yy < fy:
            pygame.draw.line(floor, (30, 28, 36, 255), v.p(0, yy), v.p(x1, yy), 2)
            yy += step
        pygame.draw.polygon(floor, (90, 84, 96, 255), [v.p(x0, 0), v.p(x1, 0), v.p(x1, fy), v.p(x0, fy)], 2)
        self.screen.blit(floor, (0, 0))

        # hazard stripes only at the cell door threshold, on the guard side
        stripes = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
        n = 8
        for i in range(n):
            a = d0 - 0.25 + (d1 - d0 + 0.5) * i / n
            b = d0 - 0.25 + (d1 - d0 + 0.5) * (i + 1) / n
            col = (236, 196, 36, 235) if i % 2 == 0 else (22, 22, 26, 235)
            pts = [v.p(a, fy + 0.18), v.p(b, fy + 0.18), v.p(b, fy + 0.62), v.p(a, fy + 0.62)]
            pygame.draw.polygon(stripes, col, pts)
        self.screen.blit(stripes, (0, 0))

        # caged light on the north-east wall inside the cell
        lamp = self.brig_sprite("brig_light", 62)
        lx, ly = v.p(1.7, 0.0, 122)
        self.screen.blit(lamp, (lx - lamp.get_width() / 2, ly - lamp.get_height() / 2))

        # bunk against the north-west wall
        bx, by = ship.BRIG_BUNK
        bunk = self.brig_sprite("brig_bunk", 118)
        sx, sy = v.p(bx + 0.35, by + 0.9)
        self.shadow(v, bx + 0.3, by, 60, 26, 90)
        self.blit_bottom(bunk, sx, sy)
        # sanitary unit against the north-east wall
        ux, uy = ship.BRIG_SANITARY
        unit = self.brig_sprite("brig_sanitary", 70)
        sx, sy = v.p(ux, uy + 0.35)
        self.shadow(v, ux, uy + 0.2, 34, 16, 90)
        self.blit_bottom(unit, sx, sy)

        self.draw_brig_partition(v)
        self.draw_brig_crest(v)
        front()

    def draw_runaway(self, v, rb, t):
        img = self.art.spr.get("runaway_robot")
        if img is None:
            return
        sx, sy = v.p(rb.x, rb.y)
        bob = abs(math.sin(rb.t * 7)) * 3
        jitter = 0
        if rb.glitch_t > 0:
            jitter = 3 if int(rb.t * 40) % 2 == 0 else -3
        self.shadow(v, rb.x, rb.y, 28, 12, 110)
        if rb.facing < 0:
            img = pygame.transform.flip(img, True, False)
        if rb.glitch_t > 0 and int(rb.t * 30) % 3 == 0:
            img = img.copy()
            img.fill((255, 170, 170, 255), special_flags=pygame.BLEND_RGBA_MULT)
        self.blit_bottom(img, sx + jitter, sy + 6, bob)
        self.sparks(sx + 16 + jitter, sy - 48, rb.t * 1.7, 4)
        if rb.bubble_t > 0 and rb.bubble:
            f = self.fonts["smallb"]
            txt = f.render(rb.bubble, True, (255, 236, 170))
            r = txt.get_rect(center=(sx + jitter, sy - img.get_height() - 18))
            bg = r.inflate(14, 8)
            plate = pygame.Surface(bg.size, pygame.SRCALPHA)
            pygame.draw.rect(plate, (12, 16, 32, 220), plate.get_rect(), border_radius=8)
            pygame.draw.rect(plate, (255, 190, 90, 230), plate.get_rect(), 2, border_radius=8)
            self.screen.blit(plate, bg)
            self.screen.blit(txt, r)

    def draw_spark_hazard(self, v, x, y, t):
        sx, sy = v.p(x, y)
        pygame.draw.ellipse(self.screen, (40, 40, 48), (sx - 22, sy - 11, 44, 22))
        pygame.draw.ellipse(self.screen, (200, 160, 60), (sx - 22, sy - 11, 44, 22), 2)
        # crackling arc: the burst jumps about and flares, with a short dark gap
        phase = int(t * 14)
        if phase % 5 != 0:
            self.sparks(sx, sy - 4, t, 7)
            rnd = random.Random(phase * 17 + int(x * 10) + int(y * 3))
            pts = [(sx, sy - 6)]
            for i in range(4):
                pts.append((sx + rnd.uniform(-16, 16), sy - 10 - i * 7 + rnd.uniform(-3, 3)))
            col = (255, 250, 190) if phase % 2 == 0 else (160, 220, 255)
            pygame.draw.lines(self.screen, col, False, pts, 2)
            if phase % 3 == 0:
                glow = pygame.Surface((36, 24), pygame.SRCALPHA)
                pygame.draw.ellipse(glow, (255, 220, 90, 90), glow.get_rect())
                self.screen.blit(glow, (sx - 18, sy - 18), special_flags=pygame.BLEND_ADD)

    def draw_effect(self, v, fx):
        sx, sy = v.p(fx["x"], fx["y"])
        k = fx["t"] / 1.4
        rnd = random.Random(int(fx["t"] * 20))
        for i in range(14):
            a = rnd.uniform(0, math.tau)
            d = rnd.uniform(10, 60) * (0.4 + k)
            col = rnd.choice([(140, 255, 180), (255, 255, 200), (120, 220, 255)])
            pygame.draw.circle(self.screen, col, (int(sx + math.cos(a) * d), int(sy - 50 + math.sin(a) * d * 0.6 - k * 30)), 3)
        r = int(20 + k * 70)
        ring = pygame.Surface((r * 2 + 4, r + 4), pygame.SRCALPHA)
        pygame.draw.ellipse(ring, (120, 255, 170, int(200 * (1 - k))), ring.get_rect(), 3)
        self.screen.blit(ring, (sx - r - 2, sy - r / 2 - 2))

    def draw_player(self, v):
        frame = int(self.walk_phase * 8) % 8 if self.walking else None
        img, (ax, ay) = self.art.char(self.character, self.facing, frame)
        sx, sy = v.p(self.px, self.py)
        self.shadow(v, self.px, self.py, 22, 10, 110)
        self.screen.blit(img, (sx - ax, sy - ay))

    # ---- HUD
    def heart(self, x, y, filled=True):
        col = (230, 50, 70) if filled else (70, 40, 50)
        pts = []
        for i in range(30):
            a = i / 30 * math.tau
            hx = 16 * math.sin(a) ** 3
            hy = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
            pts.append((x + hx * 0.8, y + hy * 0.8))
        pygame.draw.polygon(self.screen, col, pts)
        pygame.draw.polygon(self.screen, (255, 170, 180) if filled else (90, 60, 70), pts, 1)

    def draw_hud(self):
        scr = self.screen
        pygame.draw.rect(scr, (10, 12, 24), (0, 0, W, TOP_H))
        pygame.draw.line(scr, (70, 150, 220), (0, TOP_H), (W, TOP_H), 2)
        self.text("LIVES", "smallb", (200, 210, 230), (16, 8), shadow=False)
        for i in range(LIVES):
            self.heart(112 + i * 28, 20, i < self.lives)
        c = self.counts()
        x = 262
        for k in ("computer", "electronics", "robot"):
            done = c[k] == KIND_TOTAL[k]
            col = (120, 255, 160) if done else (230, 235, 245)
            rr = self.text(f"{KIND_LABEL[k]} {c[k]}/{KIND_TOTAL[k]}", "hud", col, (x, 9), shadow=False)
            x = rr.right + 26
        self.text(f"SCORE {self.score}", "hud", (255, 220, 120), (x, 9), shadow=False)
        # second line: room name
        self.text(self.room.name, "room", (150, 220, 255), (W // 2, 50), "center", shadow=False)
        self.draw_objective()
        temp = self.cryo_temp()
        rem = self.cryo_remaining()
        warm = min(1.0, self.cryo_warm / CRYO_SECONDS)
        col = mix_col((140, 220, 255), (255, 110, 80), warm)
        # The thaw-slowed note lives on its own badge on the second header line, so the
        # right-aligned CRYO readout can never run into the SCORE even with 5+ digits.
        cryo = f"CRYO {temp:.0f}°C   {fmt_time(rem)}"
        self.text(cryo, "hud", col, (W - 18, 9), "topright", shadow=False)
        if self.fixed["cryo_support"]:
            bf = self.fonts["smallb"]
            bimg = bf.render("THAW SLOWED", True, (150, 240, 255))
            badge = bimg.get_rect(topright=(W - 18, 38))
            badge.inflate_ip(18, 6)
            pygame.draw.rect(scr, (12, 40, 60), badge, border_radius=badge.height // 2)
            pygame.draw.rect(scr, (90, 220, 255), badge, 2, border_radius=badge.height // 2)
            pygame.draw.circle(scr, (120, 240, 255), (badge.left + 9, badge.centery), 3)
            scr.blit(bimg, bimg.get_rect(midright=(badge.right - 8, badge.centery)))
        self.draw_minimap()
        # bottom bar
        pygame.draw.rect(scr, (10, 12, 24), (0, H - BOTTOM_H, W, BOTTOM_H))
        pygame.draw.line(scr, (70, 150, 220), (0, H - BOTTOM_H), (W, H - BOTTOM_H), 2)
        mode = "Direct" if self.direct else "Turn/walk"
        if self.use_pad():
            hint = (f"{mode}: stick / D-pad    {self.btn('X', '')}: pick up, drop, repair    "
                    f"{self.btn('LB', '')}/{self.btn('RB', '')}: swap    {self.btn('Y', '')}: map    "
                    f"{self.btn('START', '')}: pause")
        else:
            hint = f"{mode}: Arrows / WASD    Space / E: pick up, drop, repair    Tab: swap    M: map    P: pause    V: control mode"
        self.text(hint, "small", (190, 200, 220), (12, H - BOTTOM_H + 11), shadow=False)
        # inventory: three slots rising above the bottom bar, each with the part icon and name
        slot_w, slot_h, gap = 78, 36, 4
        x0 = W - 6 - CARRY_MAX * slot_w - (CARRY_MAX - 1) * gap
        self.text("CARRYING", "smallb", (200, 210, 230), (x0 - 8, H - BOTTOM_H + 20), "midright", shadow=False)
        nf = self.fonts.get("tiny")
        if nf is None:
            nf = self.fonts["tiny"] = load_font(11, bold=True)
        for i in range(CARRY_MAX):
            rect = pygame.Rect(x0 + i * (slot_w + gap), H - BOTTOM_H + 2, slot_w, slot_h)
            panel = pygame.Surface(rect.size, pygame.SRCALPHA)
            pygame.draw.rect(panel, (14, 18, 36, 225), panel.get_rect(), border_radius=6)
            pygame.draw.rect(panel, (80, 120, 170, 255), panel.get_rect(), 1, border_radius=6)
            scr.blit(panel, rect)
            if i < len(self.inv):
                part = self.inv[i]["part"]
                img = self.art.spr[part]
                sc = min(30 / img.get_height(), 30 / img.get_width())
                im = pygame.transform.smoothscale(img, (max(1, int(img.get_width() * sc)), max(1, int(img.get_height() * sc))))
                scr.blit(im, im.get_rect(center=(rect.left + 17, rect.centery)))
                lines = PART_SHORT.get(part, (ship.PART_NAMES[part],))
                top = rect.centery - (len(lines) - 1) * 6
                for j, ln in enumerate(lines):
                    img2 = nf.render(ln, True, (255, 236, 170))
                    scr.blit(img2, img2.get_rect(midleft=(rect.left + 34, top + j * 12)))
        if self.msg_t > 0 and self.msg and self.state == "play":
            f = self.fonts["mid"]
            img = f.render(self.msg, True, (255, 240, 200))
            r = img.get_rect(center=(W // 2, TOP_H + 26))
            box = r.inflate(28, 12)
            s = pygame.Surface(box.size, pygame.SRCALPHA)
            pygame.draw.rect(s, (10, 14, 30, 215), s.get_rect(), border_radius=8)
            pygame.draw.rect(s, (255, 200, 90, 200), s.get_rect(), 2, border_radius=8)
            scr.blit(s, box)
            scr.blit(img, r)

    def ship_cells(self, ox, oy, cell, alpha_unvisited=True, labels=True):
        scr = self.screen
        surf = pygame.Surface((W, H), pygame.SRCALPHA)
        gx0 = min(r.grid[0] for r in ship.ROOMS.values())
        gy0 = min(r.grid[1] for r in ship.ROOMS.values())
        rects = {}
        for rid, r in ship.ROOMS.items():
            gx, gy = r.grid
            rect = pygame.Rect(ox + (gx - gx0) * cell, oy + (gy - gy0) * cell, cell - 3, cell - 3)
            rects[rid] = rect
        # links
        for rid, r in ship.ROOMS.items():
            for side, (b, _) in r.doors.items():
                if side in ("S", "E"):
                    locked = side in r.locked and not self.unlocked
                    col = (240, 80, 70, 230) if locked else (120, 170, 220, 200)
                    pygame.draw.line(surf, col, rects[rid].center, rects[b].center, max(2, cell // 8))
        for rid, r in ship.ROOMS.items():
            rect = rects[rid]
            seen = rid in self.visited
            st = ship.STYLES[r.style]
            if seen:
                col = (*shade(st["wall"], 1.3), 240)
            else:
                col = (60, 80, 120, 90 if alpha_unvisited else 0)
            pygame.draw.rect(surf, col, rect, border_radius=3)
            pygame.draw.rect(surf, (150, 200, 255, 200 if seen else 90), rect, 1, border_radius=3)
            if rid == self.room_id:
                pygame.draw.rect(surf, (255, 230, 90, 255), rect.inflate(4, 4), 3, border_radius=4)
            if labels and cell >= 40:
                self.draw_room_icon(surf, rid, rect, seen)
        scr.blit(surf, (0, 0))
        return rects

    def fit_map_label(self, label, max_w):
        """Wrap a map label into lines no wider than max_w, shrinking the font if a
        single word is still too wide, so labels always stay inside their room box."""
        words = label.split()
        for size in range(11, 6, -1):
            f = load_font(size, bold=True)
            lines, cur = [], ""
            for wd in words:
                trial = (cur + " " + wd).strip()
                if f.size(trial)[0] > max_w and cur:
                    lines.append(cur)
                    cur = wd
                else:
                    cur = trial
            lines.append(cur)
            if len(lines) <= 3 and all(f.size(ln)[0] <= max_w for ln in lines):
                return f, lines
        return f, lines

    def draw_room_icon(self, surf, rid, rect, seen=True):
        cx, cy = rect.center
        if seen and ship.STYLES[ship.ROOMS[rid].style]["kind"] == "cryo":
            pygame.draw.line(surf, (200, 245, 255), (cx - 6, cy), (cx + 6, cy), 2)
            pygame.draw.line(surf, (200, 245, 255), (cx, cy - 6), (cx, cy + 6), 2)
        for sid, s in ship.SYSTEMS.items():
            if s["room"] != rid:
                continue
            fixed = self.fixed[sid]
            if s["kind"] == "robot":
                col = (120, 255, 150) if fixed else (255, 150, 60)
                pygame.draw.rect(surf, col, (rect.right - 16, rect.bottom - 16, 11, 11), border_radius=2)
            elif s["kind"] == "computer":
                col = (120, 255, 150) if fixed else (255, 90, 80)
                pygame.draw.rect(surf, col, (rect.left + 4, rect.top + 4, 12, 9))
            else:
                col = (120, 255, 150) if fixed else (255, 210, 70)
                pygame.draw.circle(surf, col, (rect.right - 9, rect.top + 9), 5)
        if rid == "bridge" and seen:
            pygame.draw.polygon(surf, (255, 255, 255), [(cx, rect.top + 4), (cx - 6, rect.top + 15), (cx + 6, rect.top + 15)])

    def draw_minimap(self):
        cell = 15
        gx1 = max(r.grid[0] for r in ship.ROOMS.values())
        gx0 = min(r.grid[0] for r in ship.ROOMS.values())
        wpx = (gx1 - gx0 + 1) * cell
        ox = W - wpx - 14
        oy = 6
        panel = pygame.Surface((wpx + 10, TOP_H - 8), pygame.SRCALPHA)
        # minimap is small: draw scaled into top bar? It won't fit vertically (10 rows * 15 = 150).
        # Draw it below the top bar at the right instead.
        self.minimap_pos = (ox, TOP_H + 8)

    def draw_corner_map(self):
        cell = 17
        gx1 = max(r.grid[0] for r in ship.ROOMS.values())
        gx0 = min(r.grid[0] for r in ship.ROOMS.values())
        gy1 = max(r.grid[1] for r in ship.ROOMS.values())
        gy0 = min(r.grid[1] for r in ship.ROOMS.values())
        wpx = (gx1 - gx0 + 1) * cell
        hpx = (gy1 - gy0 + 1) * cell
        ox = W - wpx - 16
        oy = TOP_H + 10
        panel = pygame.Surface((wpx + 12, hpx + 12), pygame.SRCALPHA)
        pygame.draw.rect(panel, (6, 10, 22, 170), panel.get_rect(), border_radius=6)
        self.screen.blit(panel, (ox - 6, oy - 6))
        self.ship_cells(ox, oy, cell, labels=False)

    def draw_map(self):
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((2, 4, 12, 240))
        self.screen.blit(ov, (0, 0))
        self.text("HMS ST HERBERT - SHIP MAP", "big", (150, 220, 255), (W // 2, 40), "center")
        cell = 64
        gx1 = max(r.grid[0] for r in ship.ROOMS.values())
        gx0 = min(r.grid[0] for r in ship.ROOMS.values())
        wpx = (gx1 - gx0 + 1) * cell
        rects = self.ship_cells(W // 2 - wpx // 2 + 130, 104, cell)
        # names for visited rooms, wrapped to fit inside each cell
        for rid, rect in rects.items():
            if rid not in self.visited:
                continue
            # rect.width - 8 leaves at least a 4px margin on both sides of the box
            f, lines = self.fit_map_label(MAP_SHORT.get(rid, ship.ROOMS[rid].name), rect.width - 8)
            top = rect.centery + 6
            lh = f.get_height() - 1
            for i, ln in enumerate(lines[:3]):
                img = f.render(ln, True, (240, 244, 252))
                yy = top + (i - (len(lines[:3]) - 1) / 2) * lh
                self.screen.blit(img, img.get_rect(center=(rect.centerx, yy)))
        # legend
        lx = 40
        ly = 150
        self.text("KEY", "mid", (255, 220, 120), (lx, ly))
        legend = [
            ((200, 245, 255), "cross", "Cryo chamber"),
            ((255, 90, 80), "rect", "Computer offline"),
            ((120, 255, 150), "rect", "Computer online"),
            ((255, 210, 70), "circle", "Electronics offline"),
            ((255, 150, 60), "small", "Robot broken"),
            ((120, 255, 150), "small", "Robot repaired"),
            ((255, 255, 255), "tri", "Bridge / Hyperspace Helm"),
            ((60, 80, 120), "dim", "Not yet explored"),
            ((255, 230, 90), "outline", "You are here"),
        ]
        for i, (col, shape, label) in enumerate(legend):
            y = ly + 40 + i * 34
            if shape == "circle":
                pygame.draw.circle(self.screen, col, (lx + 12, y + 10), 7)
            elif shape == "tri":
                pygame.draw.polygon(self.screen, col, [(lx + 12, y + 2), (lx + 4, y + 18), (lx + 20, y + 18)])
            elif shape == "outline":
                pygame.draw.rect(self.screen, col, (lx + 2, y, 22, 20), 3)
            elif shape == "dim":
                pygame.draw.rect(self.screen, col, (lx + 2, y, 22, 20), border_radius=3)
                pygame.draw.rect(self.screen, (150, 200, 255), (lx + 2, y, 22, 20), 1, border_radius=3)
            elif shape == "cross":
                pygame.draw.line(self.screen, col, (lx + 3, y + 10), (lx + 21, y + 10), 3)
                pygame.draw.line(self.screen, col, (lx + 12, y + 1), (lx + 12, y + 19), 3)
            else:
                pygame.draw.rect(self.screen, col, (lx + 3, y + 2, 18, 15), border_radius=2)
            self.text(label, "small", (220, 225, 240), (lx + 34, y + 2), shadow=False)
        c = self.counts()
        yy = ly + 40 + len(legend) * 34 + 16
        for k in KIND_LABEL:
            self.text(f"{KIND_LABEL[k].title()} {c[k]}/{KIND_TOTAL[k]}", "mid", (200, 230, 255), (lx, yy))
            yy += 30
        self.text(f"Rooms explored {len(self.visited)}/{len(ship.ROOMS)}", "mid", (200, 230, 255), (lx, yy))
        if self.use_pad():
            foot = f"{self.btn('Y', '')} / {self.btn('B', '')}: back to the ship"
        else:
            foot = "M / Esc: back to the ship"
        self.text(foot, "small", (180, 190, 210), (W // 2, H - 30), "center")

    def draw_pause(self):
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((0, 0, 10, 190))
        self.screen.blit(ov, (0, 0))
        self.text("PAUSED", "big", (150, 220, 255), (W // 2, 250), "center")
        if self.use_pad():
            lines = [
                f"Left stick or D-pad: turn and walk      {self.btn('A', '')} / {self.btn('RT', '')}: walk forwards",
                f"{self.btn('X', '')}: pick up, drop, fit a part or repair",
                f"{self.btn('LB', '')} / {self.btn('RB', '')}: swap between Archie and Holly      {self.btn('Y', '')}: ship map",
                f"{self.btn('START', '')} / {self.btn('A', '')}: resume      {self.btn('B', '')}: title screen",
                f"Hold {self.btn('BACK', '')} for a second: quit",
            ]
        else:
            lines = [
                "Left / Right (A / D): turn      Up / Down (W / S): walk forwards / backwards",
                "V: switch to direct isometric movement (and back)",
                "Space / E: pick up, drop, fit a part or repair",
                "Tab: swap between Archie and Holly      M: ship map",
                "N: sound on / off      P: resume      Esc: title screen",
            ]
        for i, ln in enumerate(lines):
            self.text(ln, "mid", (230, 235, 245), (W // 2, 340 + i * 40), "center")

    # ---- title
    def title_crest_image(self, height=150):
        img = self.__dict__.get("_title_crest")
        if img is None and self.art.crest is not None:
            src = self.art.crest
            w = max(1, round(src.get_width() * height / src.get_height()))
            img = pygame.transform.smoothscale(src, (w, height))
            self._title_crest = img
        return img

    def draw_title_crests(self):
        """Royal Space Force crest, scaled into the empty top corners beside the title."""
        img = self.title_crest_image()
        if img is None:
            return
        y = 18
        for x in (28, W - 28 - img.get_width()):
            self.screen.blit(img, (x, y))

    def draw_title(self):
        scr = self.screen
        scr.fill((2, 3, 10))
        if self.art.title:
            img = pygame.transform.smoothscale(self.art.title, (W, int(self.art.title.get_height() * W / self.art.title.get_width())))
            scr.blit(img, (0, (H - img.get_height()) // 2))
            dim = pygame.Surface((W, H), pygame.SRCALPHA)
            dim.fill((0, 0, 20, 90))
            scr.blit(dim, (0, 0))
        else:
            scr.fill((4, 6, 18))
        # title plate
        self.draw_title_crests()
        self.text("HMS ST HERBERT", "title", (235, 245, 255), (W // 2, 70), "center")
        self.text("An Archie & Holly adventure aboard the sleeping starship", "mid", (190, 220, 255), (W // 2, 135), "center")
        # characters
        for i, c in enumerate(("archie", "holly")):
            x = 150 + i * 980
            img, (ax, ay) = self.art.char(c, "S" if i == 0 else "S")
            img = pygame.transform.smoothscale(img, (int(img.get_width() * 1.5), int(img.get_height() * 1.5)))
            bob = math.sin(self.title_t * 2 + i) * 4
            scr.blit(img, (x - img.get_width() / 2, 470 - img.get_height() + bob))
            sel = self.pick == i
            self.text(c.capitalize(), "sub", (255, 230, 120) if sel else (200, 210, 230), (x, 490), "center")
            if sel:
                pygame.draw.rect(scr, (255, 230, 120), (x - 70, 512, 140, 4), border_radius=2)
        # menu panel
        panel = pygame.Rect(330, 420, 620, 300)
        s = pygame.Surface(panel.size, pygame.SRCALPHA)
        pygame.draw.rect(s, (6, 10, 26, 215), s.get_rect(), border_radius=14)
        pygame.draw.rect(s, (90, 190, 255, 230), s.get_rect(), 2, border_radius=14)
        scr.blit(s, panel)
        who = "Archie" if self.pick == 0 else "Holly"
        self.text(f"Play as {who}", "sub", (255, 230, 120), (panel.centerx, panel.top + 30), "center")
        if self.use_pad():
            choose = f"Left / Right: choose Archie or Holly      {self.btn('A', '')}: start"
        else:
            choose = "Left / Right: choose Archie or Holly      Enter / Space: start"
        self.text(choose, "small", (220, 230, 245), (panel.centerx, panel.top + 62), "center")
        if self.use_pad():
            lines = self.control_lines() + [
                "Repair 5 computers, 4 electronics and 4 robots,",
                "then engage hyperspace on the Bridge before the crew thaw!",
            ]
        else:
          lines = [
              "Left / Right (A / D): turn    Up / Down (W / S): walk",
              "V: direct isometric movement on / off",
              "Space / E: pick up, drop, fit parts, repair, engage",
              "Tab: swap Archie / Holly    M: ship map    P: pause",
              "Repair 5 computers, 4 electronics and 4 robots,",
              "then engage hyperspace on the Bridge before the crew thaw!",
          ]
        for i, ln in enumerate(lines):
            col = (255, 210, 140) if i >= len(self.control_lines()) else (210, 220, 240)
            self.text(ln, "small", col, (panel.centerx, panel.top + 96 + i * 26), "center", shadow=False)
        if int(self.title_t * 1.5) % 2 == 0:
            self.text(f"PRESS {self.btn('A', 'ENTER')} TO START", "mid", (140, 255, 190), (panel.centerx, panel.bottom - 26), "center")
        self.text(BRAND, "mid", (255, 230, 170), (W // 2, H - 62), "center")
        self.text(COPYRIGHT, "small", (210, 215, 230), (W // 2, H - 32), "center")
        self.draw_title_scores()

    def draw_title_scores(self):
        panel = pygame.Rect(12, 524, 306, 250)
        s = pygame.Surface(panel.size, pygame.SRCALPHA)
        pygame.draw.rect(s, (6, 10, 26, 205), s.get_rect(), border_radius=12)
        pygame.draw.rect(s, (90, 190, 255, 220), s.get_rect(), 2, border_radius=12)
        self.screen.blit(s, panel)
        self.text("TOP 10 HIGH SCORES", "smallb", (255, 220, 120), (panel.centerx, panel.top + 13), "center")
        pygame.draw.line(self.screen, (60, 110, 170), (panel.left + 16, panel.top + 28), (panel.right - 16, panel.top + 28), 1)
        if not self.scores:
            self.text("No scores yet - be the first!", "small", (200, 210, 230), (panel.centerx, panel.top + 110), "center")
            return
        for i, sc in enumerate(self.scores[:10]):
            colx = panel.left + 12 if i < 5 else panel.centerx + 8
            y = panel.top + 36 + (i % 5) * 40
            col = (255, 236, 170) if i == 0 else (225, 230, 245)
            name = str(sc.get("name", "Ace"))
            name = name[:1].upper() + name[1:]
            self.text(f"{i + 1:>2}.", "smallb", col, (colx, y), shadow=False)
            self.text(name[:8], "smallb", col, (colx + 26, y), shadow=False)
            self.text(str(sc.get("score", 0)), "smallb", col, (colx + 140, y), "topright", shadow=False)
            if not sc.get("won", True):
                pass

    # ---- victory animation
    def feathered_ship(self, sc):
        key = round(sc, 3)
        cache = self.__dict__.setdefault("_feather", {})
        if key not in cache:
            ship_img = self.art.title
            w, h = int(W * sc), int(ship_img.get_height() * W * sc / ship_img.get_width())
            img = pygame.transform.smoothscale(ship_img, (w, h)).convert_alpha()
            mask = pygame.Surface((w, h), pygame.SRCALPHA)
            # soft elliptical fade so the painting melts into the starfield
            steps = 40
            for i in range(steps, 0, -1):
                a = int(255 * (1 - (i / steps) ** 3))
                rw, rh = w * i / steps, h * i / steps
                pygame.draw.ellipse(mask, (255, 255, 255, 255 - a + 0), (w / 2 - rw / 2, h / 2 - rh / 2, rw, rh))
            # rebuild mask properly: alpha 255 in centre, 0 at edge
            import numpy as np
            yy, xx = np.mgrid[0:h, 0:w]
            d = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2
            al = np.clip((1.0 - d) / 0.45, 0, 1)
            arr = pygame.surfarray.pixels_alpha(img)
            arr[:] = (arr * al.T).astype(arr.dtype)
            del arr
            cache[key] = img
        return cache[key].copy()

    def draw_victory_anim(self):
        scr = self.screen
        scr.fill((2, 2, 10))
        t = self.victory_t
        cx, cy = W / 2, H / 2
        for i, (sx, sy, b) in enumerate(self.stars):
            dx, dy = sx - cx, sy - cy
            stretch = 1 + t * t * 0.9
            ex, ey = cx + dx * stretch, cy + dy * stretch
            col = (int(160 * b + 60), int(180 * b + 60), 255)
            if t < 1.2:
                pygame.draw.circle(scr, col, (int(sx), int(sy)), 1 if b < 0.7 else 2)
            else:
                pygame.draw.line(scr, col, (cx + dx * (stretch - 0.25 * t), cy + dy * (stretch - 0.25 * t)), (ex, ey), 2)
        if self.art.title:
            ship_img = self.art.title
            # use the ship art scaled, fading in
            k = min(1.0, t / 1.5)
            sc = 0.35 + 0.25 * min(1, t / 6)
            img = self.feathered_ship(sc)
            img.set_alpha(int(255 * k))
            scr.blit(img, img.get_rect(center=(cx, cy + 60 - t * 6)))
        if t > 1.0:
            self.text("HYPERSPACE JUMP!", "title", (180, 230, 255), (cx, 90), "center")
            self.text("HMS St Herbert surges safely into hyperspace", "sub", (230, 240, 255), (cx, 170), "center")

    def draw_end(self):
        scr = self.screen
        if self.end_reason == "won":
            self.victory_t = max(self.victory_t, 7.0)
            self.draw_victory_anim()
        else:
            scr.fill((6, 4, 12))
            for sx, sy, b in self.stars:
                pygame.draw.circle(scr, (int(200 * b), int(200 * b), int(230 * b)), (sx, sy), 1)
            title = "THE CREW HAVE THAWED!" if self.lose_kind == "thaw" else "MISSION FAILED"
            self.text(title, "big", (255, 140, 110), (W // 2, 90), "center")
            sub = "The frozen crew woke before the ship was ready." if self.lose_kind == "thaw" else "Archie and Holly ran out of hearts."
            if self.lose_kind == "lives":
                sub = f"{self.character.capitalize()} ran out of hearts."
            self.text(sub, "mid", (230, 230, 240), (W // 2, 150), "center")
        panel = pygame.Rect(330, 196, 620, 566)
        s = pygame.Surface(panel.size, pygame.SRCALPHA)
        pygame.draw.rect(s, (6, 10, 26, 225), s.get_rect(), border_radius=14)
        pygame.draw.rect(s, (90, 190, 255, 230), s.get_rect(), 2, border_radius=14)
        scr.blit(s, panel)
        c = self.counts()
        rows = [
            ("Score", self.score),
            (f"Systems online", f"{sum(c.values())}/13"),
            ("Rooms explored", f"{len(self.visited)}/{len(ship.ROOMS)}"),
            ("Time", fmt_time(self.elapsed)),
        ]
        if self.end_reason == "won":
            rows += [("Cryo margin bonus", self.time_bonus), ("Hearts bonus", self.hearts_bonus), ("Hyperspace bonus", 500)]
        rows.append(("FINAL SCORE", self.final_score))
        y = panel.top + 20
        for label, val in rows:
            col = (255, 230, 120) if label == "FINAL SCORE" else (225, 230, 245)
            self.text(str(label), "mid", col, (panel.left + 40, y), shadow=False)
            self.text(str(val), "mid", col, (panel.right - 40, y), "topright", shadow=False)
            y += 32
        pygame.draw.line(scr, (60, 110, 170), (panel.left + 30, y + 12), (panel.right - 30, y + 12), 1)
        if self.state == "name":
            self.text("New high score! Type your name:", "mid", (140, 255, 190), (panel.centerx, y + 10), "center")
            caret = "_" if int(self.title_t * 2) % 2 == 0 else " "
            if self.use_pad():
                name = self.name_entry
                c = self.name_cursor
                if c >= len(name):
                    shown = name + (caret if caret == "_" else "_")
                else:
                    mark = f"[{name[c]}]" if caret == "_" else name[c]
                    shown = name[:c] + mark + name[c + 1:]
            else:
                shown = self.name_entry + caret
            self.text(shown.strip() or "_", "sub", (255, 255, 255), (panel.centerx, y + 50), "center")
            if self.use_pad():
                hint = (f"Up / Down: letter    Left / Right: move    {self.btn('A', '')}: save    "
                        f"{self.btn('X', '')}: delete    {self.btn('B', '')}: skip")
            else:
                hint = "Enter: save"
            self.text(hint, "small", (200, 210, 230), (panel.centerx, y + 95), "center")
        else:
            self.text("HIGH SCORES", "mid", (150, 220, 255), (panel.centerx, y + 22), "center")
            for i, sc in enumerate(self.scores[:10]):
                colx = panel.left + 60 if i < 5 else panel.centerx + 30
                yy = y + 50 + (i % 5) * 24
                nm = str(sc["name"])
                nm = nm[:1].upper() + nm[1:]
                self.text(f"{i + 1:>2}.  {nm}", "smallb", (225, 230, 245), (colx, yy), shadow=False)
                self.text(str(sc["score"]), "smallb", (225, 230, 245), (colx + 220, yy), "topright", shadow=False)
            self.text(f"{self.btn('A', 'Enter')}: title screen", "small", (200, 210, 230), (panel.centerx, panel.bottom - 24), "center")
        self.text(BRAND + "    " + COPYRIGHT, "small", (200, 205, 220), (W // 2, H - 30), "center")


# ----------------------------------------------------------------------------------------------
def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    fullscreen = screenfit.fullscreen_requested("--fullscreen" in argv)
    pad_choice = None
    if "--pad" in argv:
        i = argv.index("--pad")
        if i + 1 < len(argv) and argv[i + 1] in pads.PAD_NAMES:
            pad_choice = argv[i + 1]
    pygame.mixer.pre_init(22050, -16, 1, 512)
    pygame.init()
    headless = os.environ.get("SDL_VIDEODRIVER") == "dummy"
    view = screenfit.open_display((W, H), fullscreen=fullscreen and not headless, headless=headless)
    screen = view.surface
    pygame.display.set_caption("HMS St Herbert")
    canvas = pygame.Surface((W, H))
    game = Game(canvas)
    game.pads = pads.Pads()
    if not headless:
        game.pads.scan()
    if pad_choice:
        game.pads.attach_synthetic(pads.PAD_NAMES[pad_choice])
    game.snd.ambience(True, "title_theme")
    clock = pygame.time.Clock()
    running = True
    while running:
        dt = min(0.05, clock.tick(60) / 1000)
        game.pads.begin_frame()
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif game.pads.handle_event(e):
                pass
            else:
                game.handle_event(e)
        game.pads.poll()
        game.pads.finish()
        # Holding Back / Share for about a second leaves cleanly, back to the launcher.
        if game.pads.consume_quit(dt):
            running = False
            break
        game.apply_pad(dt)
        game.update(dt, pad_move=game.pad_walk())
        game.draw()
        if game.state in ("play", "pause"):
            game.draw_corner_map()
        if screen is canvas or screen.get_size() == (W, H):
            if screen is not canvas:
                screen.blit(canvas, (0, 0))
        else:
            screen.fill((0, 0, 0))
            sw, sh = screen.get_size()
            k = min(sw / W, sh / H)
            scaled = pygame.transform.smoothscale(canvas, (int(W * k), int(H * k)))
            screen.blit(scaled, ((sw - scaled.get_width()) // 2, (sh - scaled.get_height()) // 2))
        view.present()
    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
