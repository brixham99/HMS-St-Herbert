#!/usr/bin/env python3
"""HMS St Herbert - an isometric flip-screen spaceship adventure starring Archie and Holly.

Inspired by Alien 8 (Ultimate Play the Game) and built in the style of Haunted Mansion.
Run:  python3 game.py
"""
from __future__ import annotations

import json
import math
import os
import random
import sys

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
    "crab": dict(sprite="alien_crab", speed=1.5, name="conduit crab"),
    "jelly": dict(sprite="alien_jelly", speed=1.0, name="jelly-spore", flies=True),
    "gremlin": dict(sprite="alien_gremlin", speed=1.8, name="star-gremlin"),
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
        self.reset()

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
        self.reset_doors()
        self.aliens = {}
        for rid, lst in ship.ALIENS.items():
            self.aliens[rid] = [Alien(sp, x, y, self.rng) for sp, x, y in lst]
        self.robots = []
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
        mid_x = (room.door_span("N")[0] + room.door_span("N")[1]) / 2
        mid_y = (room.door_span("W")[0] + room.door_span("W")[1]) / 2
        inset = 0.75
        return {"N": (mid_x, inset), "S": (mid_x, room.h - inset),
                "W": (inset, mid_y), "E": (room.w - inset, mid_y)}[side]

    def near_arrival(self, room, x, y, clear=None):
        clear = ALIEN_DOOR_CLEAR if clear is None else clear
        for side in room.doors:
            ax, ay = self.arrival_point(room, side)
            if math.hypot(x - ax, y - ay) < clear:
                return True
        return False

    # ---------------------------------------------------------------- collision
    def solids(self, rid):
        room = ship.ROOMS[rid]
        out = []
        for t, x, y in ship.PROPS.get(rid, []):
            hx, hy = ship.FOOT[t]
            out.append((x, y, hx, hy))
        for sid, s in ship.SYSTEMS.items():
            if s["room"] == rid and s["kind"] != "robot":
                hx, hy = ship.FOOT["system"]
                out.append((s["pos"][0], s["pos"][1], hx, hy))
            elif s["room"] == rid and s["kind"] == "robot" and not self.fixed[sid]:
                hx, hy = ship.FOOT["robot"]
                out.append((s["pos"][0], s["pos"][1], hx, hy))
        return out

    def blocked(self, rid, x, y, r=PLAYER_R, aliens=False, ignore_robots=False):
        room = ship.ROOMS[rid]
        m = 0.22 + r * 0.5
        in_door_x = lambda: room.door_span("N")[0] + 0.15 < x < room.door_span("N")[1] - 0.15
        in_door_y = lambda: room.door_span("W")[0] + 0.15 < y < room.door_span("W")[1] - 0.15
        # allow passing through open doorways (negative margin) for the player
        def edge_ok(side, coord, limit_low):
            if side in room.doors and self.door_open(room, side) and not aliens:
                if side in ("N", "S"):
                    return in_door_x()
                return in_door_y()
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
                    self.reset()
                    self.state = "play"
                    self.snd.ambience(True)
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

    def action(self):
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
                    self.room_cache.clear()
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
        mid_x = (room.door_span("N")[0] + room.door_span("N")[1]) / 2
        mid_y = (room.door_span("W")[0] + room.door_span("W")[1]) / 2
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
        key = (rid, self.unlocked)
        if key in self.room_cache:
            return self.room_cache[key]
        room = ship.ROOMS[rid]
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
        for a in self.aliens.get(rid, []):
            items.append((a.x + a.y, lambda a=a: self.draw_alien(v, a, t)))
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

    def draw_alien(self, v, a, t):
        info = ALIEN_INFO[a.species]
        img = self.art.spr[info["sprite"]]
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

    def draw_spark_hazard(self, v, x, y, t):
        sx, sy = v.p(x, y)
        pygame.draw.ellipse(self.screen, (40, 40, 48), (sx - 22, sy - 11, 44, 22))
        pygame.draw.ellipse(self.screen, (200, 160, 60), (sx - 22, sy - 11, 44, 22), 2)
        if int(t * 9) % 3 != 0:
            self.sparks(sx, sy - 4, t, 6)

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
