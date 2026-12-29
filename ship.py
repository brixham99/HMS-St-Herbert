"""HMS St Herbert: the deck plan (data) and the pure logic shared by the game and the self-test.

Each room sits on a deck grid at (gx, gy). gy grows towards the stern, gx towards
starboard, so the occupied cells draw the silhouette of the ship: pointed bow at
the top, wide midships with the cryo bays, a waist, and twin engine nacelles aft.

Room coordinates: x runs along the north-east wall (screen down-right), y along
the north-west wall (screen down-left). A door on side N (y = 0) leads to the
room at (gx, gy - 1); S to (gx, gy + 1); W (x = 0) to (gx - 1, gy); E to (gx + 1, gy).
"""
from __future__ import annotations

from collections import deque

SIDES = ("N", "E", "S", "W")
OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}
SIDE_STEP = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}
DIRS = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}
FACING_ORDER = ("E", "S", "W", "N")          # clockwise on screen; Right turns +1
DOOR_W = 2

# Floor / wall palettes per room type.
STYLES = {
    "bridge":   dict(f1=(52, 66, 104), f2=(40, 52, 86), wall=(58, 70, 104), trim=(90, 200, 255), accent=(120, 220, 255), kind="bridge"),
    "lab":      dict(f1=(60, 70, 92), f2=(50, 60, 80), wall=(62, 74, 100), trim=(110, 190, 240), accent=(150, 220, 255), kind="lab"),
    "corridor": dict(f1=(78, 84, 96), f2=(66, 72, 84), wall=(84, 90, 104), trim=(230, 170, 60), accent=(255, 200, 90), kind="corridor"),
    "cryo":     dict(f1=(70, 100, 124), f2=(58, 86, 110), wall=(78, 112, 138), trim=(170, 235, 255), accent=(190, 245, 255), kind="cryo"),
    "computer": dict(f1=(48, 56, 76), f2=(40, 47, 66), wall=(50, 60, 84), trim=(80, 230, 160), accent=(90, 255, 170), kind="computer"),
    "airlock":  dict(f1=(92, 88, 84), f2=(78, 74, 72), wall=(96, 90, 86), trim=(240, 200, 70), accent=(255, 210, 80), kind="airlock"),
    "medbay":   dict(f1=(150, 160, 166), f2=(134, 144, 152), wall=(160, 176, 182), trim=(80, 220, 170), accent=(120, 255, 200), kind="medbay"),
    "quarters": dict(f1=(96, 82, 78), f2=(84, 70, 68), wall=(104, 88, 84), trim=(230, 150, 110), accent=(255, 180, 130), kind="quarters"),
    "cargo":    dict(f1=(84, 80, 70), f2=(72, 68, 60), wall=(90, 84, 72), trim=(230, 180, 50), accent=(255, 200, 60), kind="cargo"),
    "tube":     dict(f1=(56, 60, 66), f2=(46, 50, 56), wall=(60, 64, 72), trim=(255, 140, 50), accent=(255, 160, 70), kind="tube"),
    "nacelle":  dict(f1=(62, 58, 84), f2=(52, 48, 72), wall=(66, 60, 90), trim=(180, 120, 255), accent=(200, 140, 255), kind="nacelle"),
    "engineer": dict(f1=(80, 76, 70), f2=(68, 64, 60), wall=(86, 80, 72), trim=(255, 150, 60), accent=(255, 170, 80), kind="engineer"),
    "reactor":  dict(f1=(58, 66, 70), f2=(48, 56, 60), wall=(60, 70, 76), trim=(120, 255, 200), accent=(140, 255, 210), kind="reactor"),
    "podbay":   dict(f1=(70, 76, 88), f2=(58, 64, 76), wall=(100, 108, 124), trim=(240, 196, 70), accent=(255, 208, 90), kind="airlock"),
    "brig":     dict(f1=(62, 64, 74), f2=(50, 52, 62), wall=(72, 70, 78), trim=(230, 70, 60), accent=(255, 120, 70), kind="brig"),
    "drive":    dict(f1=(54, 50, 84), f2=(44, 42, 72), wall=(58, 52, 92), trim=(170, 130, 255), accent=(190, 150, 255), kind="drive"),
}

START_ROOM = "crew_quarters"

# id: (name, grid, size (w, h), style)
ROOM_DEFS = {
    "bridge":            ("The Bridge",                 (4, 0), (7, 7), "bridge"),
    "sensor_dome":       ("Forward Sensor Dome",        (3, 1), (7, 7), "lab"),
    "astrogation":       ("Astrogation Suite",          (4, 1), (7, 7), "lab"),
    "captains":          ("Captain's Ready Room",       (5, 1), (7, 7), "quarters"),
    "brig":              ("The Brig",                    (5, 2), (10, 9), "brig"),
    "forward_spine":     ("Forward Spine Corridor",     (4, 2), (8, 6), "corridor"),
    "port_airlock":      ("Port Airlock",               (2, 3), (6, 6), "airlock"),
    "port_cryo":         ("Port Cryo Chamber",          (3, 3), (9, 8), "cryo"),
    "computer_core":     ("Central Computer Core",      (4, 3), (8, 8), "computer"),
    "starboard_cryo":    ("Starboard Cryo Chamber",     (5, 3), (9, 8), "cryo"),
    "starboard_airlock": ("Starboard Airlock",          (6, 3), (6, 6), "airlock"),
    "port_wing":         ("Port Wing Gallery",          (1, 4), (7, 6), "corridor"),
    "port_cryo_annex":   ("Port Cryo Antechamber",      (2, 4), (7, 7), "cryo"),
    "medbay":            ("Medbay",                     (3, 4), (8, 7), "medbay"),
    "comms":             ("Comms & Telemetry",          (4, 4), (8, 8), "computer"),
    "crew_quarters":     ("Crew Quarters",              (5, 4), (8, 7), "quarters"),
    "sb_cryo_annex":     ("Starboard Cryo Antechamber", (6, 4), (7, 7), "cryo"),
    "starboard_wing":    ("Starboard Wing Gallery",     (7, 4), (7, 6), "corridor"),
    "port_tube":         ("Port Jefferies Tube",        (2, 5), (5, 8), "tube"),
    "galley":            ("Galley & Mess",              (3, 5), (8, 7), "quarters"),
    "spine_junction":    ("Spine Junction",             (4, 5), (8, 8), "corridor"),
    "cargo":             ("Cargo Bay",                  (5, 5), (9, 8), "cargo"),
    "starboard_tube":    ("Starboard Jefferies Tube",   (6, 5), (5, 8), "tube"),
    "port_conduit":      ("Port Maintenance Conduit",   (2, 6), (5, 7), "tube"),
    "port_waist":        ("Port Waist Passage",         (3, 6), (7, 6), "corridor"),
    "waist":             ("Waist Corridor",             (4, 6), (7, 6), "corridor"),
    "starboard_waist":   ("Starboard Waist Passage",    (5, 6), (7, 6), "corridor"),
    "sb_conduit":        ("Starboard Maintenance Conduit", (6, 6), (5, 7), "tube"),
    "port_plasma":       ("Port Plasma Conduit",        (2, 7), (6, 7), "nacelle"),
    "aft_spine":         ("Aft Spine Corridor",         (4, 7), (7, 7), "corridor"),
    "sb_plasma":         ("Starboard Plasma Conduit",   (6, 7), (6, 7), "nacelle"),
    "port_stabiliser":   ("Port Nacelle Stabiliser",    (1, 8), (7, 7), "nacelle"),
    "port_nacelle":      ("Port Nacelle",               (2, 8), (7, 7), "nacelle"),
    "coolant":           ("Coolant Junction",           (3, 8), (7, 7), "reactor"),
    "engineering":       ("Main Engineering",           (4, 8), (9, 8), "engineer"),
    "robotics":          ("Robotics Maintenance Bay",   (5, 8), (8, 7), "engineer"),
    "sb_nacelle":        ("Starboard Nacelle",          (6, 8), (7, 7), "nacelle"),
    "sb_stabiliser":     ("Starboard Nacelle Stabiliser", (7, 8), (7, 7), "nacelle"),
    "battery":           ("Auxiliary Battery Room",     (2, 9), (6, 6), "nacelle"),
    "reactor":           ("Reactor Core",               (3, 9), (7, 7), "reactor"),
    "hyperspace":        ("Hyperspace Drive Chamber",   (4, 9), (8, 8), "drive"),
    "aft_store":         ("Aft Engineering Store",      (5, 9), (7, 6), "cargo"),
    "pod_bay_doors":     ("Pod Bay Doors",              (6, 9), (8, 8), "podbay"),
}

# Explicit links (room, side). Every adjacency we want joined is listed once.
LINKS = [
    ("bridge", "S"), ("sensor_dome", "E"), ("astrogation", "E"), ("astrogation", "S"),
    ("captains", "S"),
    ("forward_spine", "S"),
    ("port_airlock", "E"), ("port_cryo", "E"), ("computer_core", "E"), ("starboard_cryo", "E"),
    ("port_cryo", "S"), ("computer_core", "S"), ("starboard_cryo", "S"),
    ("port_wing", "E"), ("port_cryo_annex", "E"), ("medbay", "E"), ("comms", "E"),
    ("crew_quarters", "E"), ("sb_cryo_annex", "E"),
    ("port_cryo_annex", "S"), ("medbay", "S"), ("comms", "S"), ("crew_quarters", "S"), ("sb_cryo_annex", "S"),
    ("port_tube", "E"), ("galley", "E"), ("spine_junction", "E"), ("cargo", "E"),
    ("galley", "S"), ("spine_junction", "S"), ("cargo", "S"),
    ("port_tube", "S"), ("starboard_tube", "S"),
    ("port_conduit", "E"), ("port_conduit", "S"), ("starboard_waist", "E"), ("sb_conduit", "S"),
    ("port_waist", "E"), ("waist", "E"),
    ("waist", "S"),
    ("port_plasma", "S"), ("sb_plasma", "S"), ("aft_spine", "S"),
    ("port_stabiliser", "E"), ("port_nacelle", "E"), ("coolant", "E"), ("engineering", "E"),
    ("robotics", "E"), ("sb_nacelle", "E"),
    ("port_nacelle", "S"), ("coolant", "S"), ("engineering", "S"), ("robotics", "S"),
    ("sb_nacelle", "S"),
]

# A sealed maintenance bulkhead: opened when the repaired Spine robot unlocks it.
# Sealed at the start; the repaired Spine Robot unlocks it, opening an aft shortcut.
LOCKED = ("engineering", "E", "robotics")

PART_NAMES = {
    "circuit_board": "Circuit Board",
    "fusion_cell": "Fusion Cell",
    "spanner": "Spanner",
    "optical_core": "Optical Core",
    "coolant": "Cryo Coolant Canister",
    "nav_chip": "Hyperspace Nav Chip",
}

# Repairable systems: id -> dict(kind, name, room, part, pos)
SYSTEMS = {
    "mainframe":     dict(kind="computer", name="Mainframe", room="computer_core", part="circuit_board", pos=(1.5, 1.3)),
    "astrogation":   dict(kind="computer", name="Astrogation Computer", room="astrogation", part="nav_chip", pos=(1.4, 5.6)),
    "cryo_support":  dict(kind="computer", name="Cryo Life-Support Computer", room="port_cryo", part="coolant", pos=(7.6, 1.2)),
    "comms_array":   dict(kind="computer", name="Comms Array", room="comms", part="optical_core", pos=(1.5, 1.3)),
    "reactor_ctrl":  dict(kind="computer", name="Reactor Control", room="reactor", part="fusion_cell", pos=(5.6, 1.2)),
    "port_relay":    dict(kind="electronics", name="Port Nacelle Relay", room="port_stabiliser", part="fusion_cell", pos=(3.5, 1.2)),
    "sb_relay":      dict(kind="electronics", name="Starboard Nacelle Relay", room="sb_stabiliser", part="circuit_board", pos=(3.5, 1.2)),
    "junction_box":  dict(kind="electronics", name="Conduit Junction Box", room="port_conduit", part="spanner", pos=(4.0, 1.6)),
    "hyper_coil":    dict(kind="electronics", name="Hyperspace Coil", room="hyperspace", part="optical_core", pos=(6.6, 1.3)),
    "robot_eng":     dict(kind="robot", name="Engineering Robot", room="engineering", part="spanner", pos=(2.2, 5.6)),
    "robot_bay":     dict(kind="robot", name="Robotics Bay Robot", room="robotics", part="circuit_board", pos=(5.8, 4.8)),
    "robot_cargo":   dict(kind="robot", name="Cargo Robot", room="cargo", part="fusion_cell", pos=(6.8, 5.6)),
    "robot_spine":   dict(kind="robot", name="Spine Robot", room="spine_junction", part="coolant", pos=(1.8, 5.8)),
}

# Loose parts on the floor: (part, room, x, y)
PARTS = [
    ("circuit_board", "captains", 3.5, 4.0),
    ("circuit_board", "starboard_wing", 3.5, 3.0),
    ("circuit_board", "battery", 3.0, 3.0),
    ("fusion_cell", "sensor_dome", 3.5, 4.0),
    ("fusion_cell", "port_wing", 3.5, 3.0),
    ("fusion_cell", "sb_nacelle", 3.5, 3.5),
    ("spanner", "galley", 4.0, 3.5),
    ("spanner", "aft_store", 3.5, 3.0),
    ("optical_core", "starboard_airlock", 3.0, 3.0),
    ("optical_core", "port_plasma", 3.0, 3.5),
    ("coolant", "starboard_cryo", 4.5, 4.0),
    ("coolant", "coolant", 3.5, 4.0),
    ("nav_chip", "port_airlock", 3.0, 3.0),
]

# Scenery props: room -> [(type, x, y)]. Props are solid.
PROPS = {
    "bridge": [("helm", 3.5, 2.6)],
    "sensor_dome": [("console_deco", 1.2, 1.2), ("sensor_dish", 5.6, 1.3), ("crate", 5.6, 5.4)],
    "astrogation": [("console_deco", 5.6, 1.2), ("star_table", 4.6, 4.4)],
    "captains": [("star_table", 4.9, 2.2), ("chair", 4.9, 3.6),
                 ("locker", 6.2, 0.6), ("plant", 0.8, 6.1)],
    "forward_spine": [("locker", 1.0, 0.6), ("locker", 7.0, 0.6)],
    "port_airlock": [("suit_locker", 0.6, 1.0), ("suit_locker", 0.6, 5.0), ("crate", 4.8, 4.8)],
    # Wall-mounted cryo bays (Alien 8 style), flush against the back bulkheads:
    # "pod_n" backs onto the north-east wall (y = 0), "pod_w" onto the north-west wall
    # (x = 0), skipping doorways. The middle of each chamber is left open.
    "port_cryo": [("pod_n", 0.9, 0.0), ("pod_n", 2.15, 0.0), ("pod_n", 3.4, 0.0), ("pod_n", 4.65, 0.0),
                  ("pod_n", 5.9, 0.0),
                  ("pod_w", 0.0, 0.9), ("pod_w", 0.0, 2.15),
                  ("pod_w", 0.0, 5.85), ("pod_w", 0.0, 7.1)],
    "starboard_cryo": [("pod_n", 0.9, 0.0), ("pod_n", 2.15, 0.0), ("pod_n", 3.4, 0.0), ("pod_n", 4.65, 0.0),
                       ("pod_n", 5.9, 0.0), ("pod_n", 7.15, 0.0), ("pod_n", 8.4, 0.0),
                       ("pod_w", 0.0, 0.9), ("pod_w", 0.0, 2.15),
                       ("pod_w", 0.0, 5.85), ("pod_w", 0.0, 7.1)],
    "port_cryo_annex": [("pod_n", 1.0, 0.0), ("pod_n", 2.25, 0.0), ("pod_n", 3.5, 0.0), ("pod_n", 4.75, 0.0),
                        ("pod_n", 6.0, 0.0),
                        ("pod_w", 0.0, 5.0), ("pod_w", 0.0, 6.25)],
    "sb_cryo_annex": [("pod_n", 1.0, 0.0), ("pod_n", 2.25, 0.0), ("pod_n", 3.5, 0.0), ("pod_n", 4.75, 0.0),
                      ("pod_n", 6.0, 0.0),
                      ("pod_w", 0.0, 5.0), ("pod_w", 0.0, 6.25)],
    "computer_core": [("console_deco", 6.6, 1.2), ("console_deco", 1.2, 6.6), ("console_deco", 6.6, 6.6)],
    "starboard_airlock": [("suit_locker", 5.4, 1.0), ("suit_locker", 5.4, 5.0), ("crate", 1.2, 1.2)],
    "port_wing": [("crate", 1.2, 4.6), ("pipe_junction", 1.0, 1.0), ("barrel", 5.8, 1.0)],
    "medbay": [("medbay", 6.4, 1.4), ("med_bed_x", 1.6, 0.7), ("heart_monitor", 3.1, 0.6),
               ("med_bed_y", 0.7, 5.6), ("locker", 7.3, 5.6)],
    "comms": [("console_deco", 6.6, 1.2), ("console_deco", 6.6, 6.6), ("sensor_dish", 1.2, 6.6)],
    "crew_quarters": [("bunk_x", 1.4, 0.55), ("bunk_x", 6.6, 0.55), ("locker", 0.55, 6.2),
                      ("plant", 7.3, 6.3)],
    "starboard_wing": [("crate", 5.6, 4.6), ("pipe_junction", 6.0, 1.0), ("barrel", 1.2, 1.0)],
    "galley": [("galley_counter", 6.6, 0.6), ("mess_table", 2.0, 2.0), ("mess_table", 6.0, 5.2)],
    "spine_junction": [("locker", 6.8, 0.6), ("pipe_junction", 1.0, 1.0)],
    "cargo": [("crate", 1.3, 1.3), ("crate", 2.6, 1.3), ("crate", 1.3, 6.6), ("crate", 7.6, 1.4),
              ("cargo_stack_blue", 8.2, 6.6), ("cargo_stack", 6.2, 6.8), ("barrel", 7.8, 3.0)],
    "port_waist": [("pipe_junction", 1.0, 0.9), ("locker", 6.0, 0.6)],
    "waist": [("locker", 1.0, 0.6), ("locker", 6.0, 0.6), ("barrel", 6.1, 5.1)],
    "starboard_waist": [("pipe_junction", 6.0, 0.9), ("locker", 1.0, 0.6)],
    "port_plasma": [("plasma_coil", 0.8, 1.0), ("plasma_coil", 0.8, 6.0), ("pipe_junction", 5.1, 1.0)],
    "aft_spine": [("locker", 1.0, 0.6), ("locker", 6.0, 0.6), ("pipe_junction", 6.0, 6.0)],
    "sb_plasma": [("plasma_coil", 5.2, 1.0), ("plasma_coil", 5.2, 6.0), ("pipe_junction", 0.9, 1.0)],
    "port_stabiliser": [("plasma_coil", 1.0, 5.8), ("coolant_tank", 5.9, 1.0), ("pipe_junction", 5.9, 5.9)],
    "port_nacelle": [("plasma_coil", 0.8, 5.9), ("coolant_tank", 1.0, 1.0), ("crate", 5.6, 5.4)],
    "coolant": [("coolant_tank", 0.9, 0.9), ("coolant_tank", 6.1, 0.9), ("coolant_tank", 0.9, 6.1),
                ("crate", 5.6, 5.4)],
    "engineering": [("console_deco", 7.6, 1.2), ("crate", 7.6, 6.6), ("pipe_junction", 1.0, 1.0),
                    ("robot_pod", 1.0, 6.9)],
    "robotics": [("crate", 1.3, 1.3), ("console_deco", 6.6, 1.2), ("robot_pod", 3.0, 0.6),
                 ("robot_pod", 4.6, 0.6)],
    "sb_nacelle": [("plasma_coil", 6.2, 5.9), ("coolant_tank", 6.0, 1.0), ("barrel", 1.0, 5.9)],
    "sb_stabiliser": [("plasma_coil", 6.0, 5.8), ("coolant_tank", 1.1, 1.0), ("pipe_junction", 1.1, 5.9)],
    "battery": [("battery_y", 0.55, 1.2), ("battery_y", 0.55, 4.8), ("battery_x", 4.6, 0.55)],
    "reactor": [("drive_core", 1.6, 1.8), ("pylon", 5.6, 5.6), ("pylon", 1.4, 5.6), ("coolant_tank", 6.1, 3.4)],
    "hyperspace": [("hyperdrive", 4.0, 4.0), ("drive_pylon", 1.2, 5.8), ("drive_pylon", 6.8, 5.8),
                   ("plasma_coil", 1.0, 1.0)],
    "aft_store": [("crate", 1.3, 4.6), ("crate", 5.6, 1.3), ("cargo_stack", 1.2, 1.2),
                  ("cargo_stack_blue", 5.7, 4.7), ("barrel", 3.4, 5.1)],
    "pod_bay_doors": [("eva_pod", 2.75, 5.05), ("suit_locker", 6.10, 0.62),
                      ("suit_locker", 7.20, 0.62), ("coolant_tank", 7.10, 3.05),
                      ("coolant_tank", 7.10, 4.15)],
    "port_tube": [("pipe_junction", 0.8, 6.9)],
    "starboard_tube": [("pipe_junction", 4.2, 6.9)],
    "port_conduit": [("barrel", 0.8, 5.9)],
    "brig": [("brig_console", 8.6, 7.4)],
    "sb_conduit": [("barrel", 4.2, 1.0), ("pipe_junction", 0.8, 6.0)],
}

# Flat deck markings: room -> [(type, x, y)]. Painted on the deck, never solid.
DECALS = {
    "reactor": [("reactor_pad", 3.5, 3.6)],
    "hyperspace": [("drive_pad", 4.0, 4.0)],
    "port_airlock": [("airlock_hatch", 3.0, 3.0)],
    "starboard_airlock": [("airlock_hatch", 3.0, 3.0)],
    "cargo": [("cargo_zone", 4.6, 2.2)],
    "aft_store": [("cargo_zone", 3.5, 3.0)],
    "medbay": [("med_cross", 4.2, 3.6)],
    "engineering": [("walk_x", 4.5, 3.8)],
    "forward_spine": [("walk_x", 4.0, 3.0)],
    "aft_spine": [("walk_y", 3.5, 3.5)],
    "coolant": [("walk_x", 3.5, 3.5)],
    "pod_bay_doors": [("pod_launch", 2.75, 5.05)],
}

FOOT = {  # half extents (hx, hy) of solid props
    "pod_n": (0.62, 0.30), "pod_w": (0.30, 0.62), "crate": (0.5, 0.5), "console_deco": (0.55, 0.4), "helm": (1.25, 0.6),
    "drive_core": (0.8, 0.8), "medbay": (0.8, 0.55), "system": (0.55, 0.42), "robot": (0.42, 0.42),
    "mess_table": (0.75, 0.92), "galley_counter": (0.72, 0.42), "bunk_x": (0.88, 0.42), "bunk_y": (0.42, 0.88),
    "locker": (0.44, 0.34), "star_table": (0.84, 0.84), "chair": (0.28, 0.28),
    "med_bed_x": (0.88, 0.42), "med_bed_y": (0.42, 0.88), "heart_monitor": (0.3, 0.26),
    "cargo_stack": (0.52, 0.52), "cargo_stack_blue": (0.52, 0.52), "barrel": (0.36, 0.36),
    "coolant_tank": (0.48, 0.48), "plasma_coil": (0.44, 0.44), "battery_x": (0.88, 0.38), "battery_y": (0.38, 0.88),
    "pylon": (0.28, 0.28), "drive_pylon": (0.28, 0.28), "suit_locker": (0.48, 0.36), "pipe_junction": (0.44, 0.38),
    "eva_pod": (1.38, 1.38),   # 0.86 x POD_SCALE 1.6
    "sensor_dish": (0.42, 0.42), "robot_pod": (0.46, 0.38), "plant": (0.26, 0.26),
}

# The Hyperspace Drive Chamber's centrepiece. Reactor Core keeps the smaller drive_core.
HYPERDRIVE_SCALE = 2.0
FOOT["brig_console"] = (0.55, 0.42)
FOOT["hyperdrive"] = (FOOT["drive_core"][0] * HYPERDRIVE_SCALE, FOOT["drive_core"][1] * HYPERDRIVE_SCALE)

# Painted props are blitted with the bottom of the picture on the prop position, so the
# picture's footprint sits behind that point. Collision uses these boxes instead:
# (offset x, offset y, half width, half depth), measured against the drawn base.
# FOOT itself stays as the drawing/depth size used elsewhere.
COLLIDE = {
    "crate": (-0.32, -0.32, 0.46, 0.43),
    "console_deco": (-0.36, -0.34, 0.50, 0.40),
    "helm": (-0.30, -0.10, 0.95, 0.55),
    "drive_core": (-0.45, -0.40, 0.64, 0.60),
    "medbay": (-0.40, -0.76, 0.48, 0.96),
    "hyperdrive": (-0.70, -0.55, 1.25, 1.15),
    "system": (-0.28, -0.26, 0.50, 0.42),
    "robot": (-0.04, -0.38, 0.46, 0.48),
    "brig_console": (-0.10, -0.10, 0.48, 0.40),
}

# Aliens: room -> [(species, x, y)]
ALIENS = {
    "forward_spine": [("gremlin", 4.0, 3.0)],
    "port_wing": [("crab", 3.0, 3.0)],
    "starboard_wing": [("jelly", 3.0, 2.0)],
    "port_cryo_annex": [("jelly", 3.5, 4.5)],
    "sb_cryo_annex": [("crab", 3.5, 4.5)],
    "port_tube": [("crab", 2.5, 4.0)],
    "starboard_tube": [("crab", 2.5, 3.0)],
    "port_conduit": [("crab", 2.5, 4.5)],
    "sb_conduit": [("gremlin", 2.5, 3.5)],
    "galley": [("gremlin", 2.0, 4.5)],
    "cargo": [("gremlin", 4.5, 4.0), ("crab", 3.0, 6.0)],
    "waist": [("jelly", 3.5, 3.0)],
    "port_waist": [("crab", 3.5, 3.0)],
    "starboard_waist": [("gremlin", 3.5, 3.0)],
    "port_plasma": [("jelly", 3.0, 3.5)],
    "sb_plasma": [("jelly", 3.0, 3.5)],
    "aft_spine": [("gremlin", 3.5, 3.5)],
    "port_nacelle": [("crab", 3.5, 3.5)],
    "sb_nacelle": [("jelly", 3.5, 3.5)],
    "coolant": [("crab", 2.0, 4.5)],
    "engineering": [("gremlin", 6.0, 3.0)],
    "robotics": [("crab", 3.0, 3.0)],
    "reactor": [("jelly", 4.5, 4.5)],
    "battery": [("crab", 2.0, 2.0)],
    "computer_core": [("jelly", 5.5, 5.5)],
    "comms": [("gremlin", 5.5, 5.0)],
    "medbay": [],
}

# Sparking floor hazards: room -> [(x, y, electronics id that calms it)]
SPARKS = {
    "port_nacelle": [(3.5, 4.6, "port_relay")],
    "sb_nacelle": [(3.5, 4.6, "sb_relay")],   # mirrors Port Nacelle, clear of the Pod Bay Doors entrance
    "sb_conduit": [(4.0, 3.5, "junction_box")],
    "hyperspace": [(4.0, 7.0, "hyper_coil")],
    "port_plasma": [(4.7, 3.4, "port_relay")],
}


class Room:
    def __init__(self, rid):
        name, grid, size, style = ROOM_DEFS[rid]
        self.id = rid
        self.name = name
        self.grid = grid
        self.w, self.h = size
        self.style = style
        self.doors = {}          # side -> (target room, target side)
        self.locked = {}         # side -> True if sealed bulkhead

    def door_span(self, side):
        """Tiles along the wall covered by the doorway: [a, b)."""
        if (self.id, side) in DOOR_OFFSETS:
            a = DOOR_OFFSETS[(self.id, side)]
            return a, a + DOOR_W
        length = self.w if side in ("N", "S") else self.h
        a = (length - DOOR_W) // 2
        return a, a + DOOR_W


# Doorways moved off centre: the Brig entrance sits at the starboard end of its
# north-east wall so it opens into the guard area beside the cell block. The
# Captain's Ready Room door is moved to the same relative place on its south edge.
DOOR_OFFSETS = {("brig", "N"): 7.7, ("captains", "S"): 4.95}

ROOMS = {rid: Room(rid) for rid in ROOM_DEFS}
GRID = {r.grid: rid for rid, r in ROOMS.items()}


def _link(a, side, b, locked=False):
    ROOMS[a].doors[side] = (b, OPPOSITE[side])
    ROOMS[b].doors[OPPOSITE[side]] = (a, side)
    if locked:
        ROOMS[a].locked[side] = True
        ROOMS[b].locked[OPPOSITE[side]] = True


for a, side in LINKS:
    gx, gy = ROOMS[a].grid
    dx, dy = SIDE_STEP[side]
    b = GRID.get((gx + dx, gy + dy))
    if b is None:
        raise RuntimeError(f"link {a} {side} has no neighbour")
    _link(a, side, b)

_a, _s, _b = LOCKED
_link(_a, _s, _b, locked=True)


def neighbours(rid, unlocked=True):
    r = ROOMS[rid]
    for side, (b, _) in r.doors.items():
        if unlocked or side not in r.locked:
            yield b


def reachable(start=START_ROOM, unlocked=True):
    seen = {start}
    q = deque([start])
    while q:
        cur = q.popleft()
        for n in neighbours(cur, unlocked):
            if n not in seen:
                seen.add(n)
                q.append(n)
    return seen


def path(start, goal, unlocked=True):
    prev = {start: None}
    q = deque([start])
    while q:
        cur = q.popleft()
        if cur == goal:
            out = []
            while cur is not None:
                out.append(cur)
                cur = prev[cur]
            return out[::-1]
        for n in neighbours(cur, unlocked):
            if n not in prev:
                prev[n] = cur
                q.append(n)
    return None


def validate():
    """Return a list of problems (empty if the deck plan is sound)."""
    problems = []
    reach = reachable(unlocked=True)
    if len(reach) != len(ROOMS):
        problems.append(f"unreachable rooms: {sorted(set(ROOMS) - reach)}")
    for rid, r in ROOMS.items():
        for side, (b, bside) in r.doors.items():
            o = ROOMS[b]
            if o.doors.get(bside, (None,))[0] != rid:
                problems.append(f"door {rid} {side} -> {b} {bside} is not reciprocated")
            gx, gy = r.grid
            dx, dy = SIDE_STEP[side]
            if o.grid != (gx + dx, gy + dy):
                problems.append(f"door {rid} {side} does not lead to the grid neighbour")
            if (side in r.locked) != (bside in o.locked):
                problems.append(f"locked mismatch {rid} {side}")
    # parts suffice
    need = {}
    for s in SYSTEMS.values():
        need[s["part"]] = need.get(s["part"], 0) + 1
    have = {}
    for p, *_ in PARTS:
        have[p] = have.get(p, 0) + 1
    for p, n in need.items():
        if have.get(p, 0) < n:
            problems.append(f"not enough {p}: need {n}, have {have.get(p, 0)}")
    # everything is inside its room and not in a doorway lane
    def inside(room, x, y, m=0.6):
        r = ROOMS[room]
        return m <= x <= r.w - m and m <= y <= r.h - m
    for p, room, x, y in PARTS:
        if room not in ROOMS or not inside(room, x, y):
            problems.append(f"part {p} outside {room}")
    for sid, s in SYSTEMS.items():
        if not inside(s["room"], *s["pos"]):
            problems.append(f"system {sid} outside its room")
    for room, props in PROPS.items():
        for t, x, y in props:
            if not inside(room, x, y, 0.0 if t in ("pod_n", "pod_w") else 0.5):
                problems.append(f"prop {t} outside {room}")
    # the sealed bulkhead is only a shortcut: everything stays reachable without it
    pre = reachable(unlocked=False)
    if len(pre) != len(ROOMS):
        problems.append(f"sealed bulkhead cuts off: {sorted(set(ROOMS) - pre)}")
    return problems


def ship_outline_cells():
    return [r.grid for r in ROOMS.values()]


# The Brig: a deep holding cell set into the back corner. Its rear is the
# north-east wall (y = 0), its left side the north-west wall (x = 0), and its
# right side a solid partition bulkhead. The barred front faces the camera and
# runs from the north-west wall to the partition. The entrance door is on the
# north-east wall, starboard of the partition, opening into the guard area.
BRIG_CELL = dict(x0=0.0, y0=0.0, x1=6.6, y1=6.2, door0=3.3, door1=5.0)
BRIG_PART = dict(x0=6.6, x1=7.1, y0=0.0, y1=6.45)     # partition bulkhead, cell side to guard side
BRIG_CONSOLE = (8.6, 7.4)
BRIG_BOLT = ("robotics", 6.4, 5.6)
BRIG_BUNK = (-0.6, 1.9)          # against the north-west wall
BRIG_SANITARY = (3.3, 0.55)       # against the north-east wall


def brig_cell_solids(locked=False):
    """Solid boxes (cx, cy, hx, hy) for the barred front and the partition bulkhead.

    The cell door gap in the barred front is open until the force-field is locked.
    """
    c = BRIG_CELL
    t = 0.14
    y1, d0, d1, x1 = c["y1"], c["door0"], c["door1"], c["x1"]
    out = [
        (d0 / 2, y1, d0 / 2, t),
        ((d1 + x1) / 2, y1, (x1 - d1) / 2, t),
    ]
    if locked:
        out.append(((d0 + d1) / 2, y1, (d1 - d0) / 2, t))
    p = BRIG_PART
    out.append(((p["x0"] + p["x1"]) / 2, (p["y0"] + p["y1"]) / 2,
                (p["x1"] - p["x0"]) / 2, (p["y1"] - p["y0"]) / 2))
    # cell furniture
    bx, by = BRIG_BUNK
    out.append((bx, by, 0.5, 1.05))
    sx, sy = BRIG_SANITARY
    out.append((sx, sy, 0.55, 0.5))
    return out


def in_brig_cell(x, y, margin=0.0):
    c = BRIG_CELL
    return c["x0"] + margin < x < c["x1"] - margin and c["y0"] + margin < y < c["y1"] - margin
