s=open('game.py').read()
# message banner drawn after overlays, only in play
old='''        if self.msg_t > 0 and self.msg:
            f = self.fonts["mid"]'''
assert old in s
s=s.replace(old,'''        if self.msg_t > 0 and self.msg and self.state == "play":
            f = self.fonts["mid"]''')
# short map names
short = '''
MAP_SHORT = {
    "bridge": "Bridge", "sensor_dome": "Sensor Dome", "astrogation": "Astrogation", "captains": "Captain's Room",
    "forward_spine": "Forward Spine", "port_airlock": "Port Airlock", "port_cryo": "Port Cryo",
    "computer_core": "Computer Core", "starboard_cryo": "Starboard Cryo", "starboard_airlock": "Stbd Airlock",
    "port_wing": "Port Wing", "port_cryo_annex": "Port Cryo Antechamber", "medbay": "Medbay", "comms": "Comms",
    "crew_quarters": "Crew Quarters", "sb_cryo_annex": "Stbd Cryo Antechamber", "starboard_wing": "Stbd Wing",
    "port_tube": "Port Tube", "galley": "Galley", "spine_junction": "Spine Junction", "cargo": "Cargo Bay",
    "starboard_tube": "Stbd Tube", "port_conduit": "Port Conduit", "port_waist": "Port Waist", "waist": "Waist",
    "starboard_waist": "Stbd Waist", "sb_conduit": "Stbd Conduit", "port_plasma": "Port Plasma",
    "aft_spine": "Aft Spine", "sb_plasma": "Stbd Plasma", "port_stabiliser": "Port Stabiliser",
    "port_nacelle": "Port Nacelle", "coolant": "Coolant", "engineering": "Engineering", "robotics": "Robotics Bay",
    "sb_nacelle": "Stbd Nacelle", "sb_stabiliser": "Stbd Stabiliser", "battery": "Battery Room",
    "reactor": "Reactor Core", "hyperspace": "Hyperspace Drive", "aft_store": "Aft Store",
}
'''
s=s.replace("\n\ndef load_font(", short + "\n\ndef load_font(", 1)
start=s.index("        # names for visited rooms")
end=s.index("        # legend")
new='''        # names for visited rooms, wrapped to fit inside each cell
        f = load_font(11, bold=True)
        for rid, rect in rects.items():
            if rid not in self.visited:
                continue
            words = MAP_SHORT.get(rid, ship.ROOMS[rid].name).split()
            lines, cur = [], ""
            for wd in words:
                trial = (cur + " " + wd).strip()
                if f.size(trial)[0] > rect.width - 6 and cur:
                    lines.append(cur)
                    cur = wd
                else:
                    cur = trial
            lines.append(cur)
            top = rect.centery + 6
            for i, ln in enumerate(lines[:3]):
                img = f.render(ln, True, (240, 244, 252))
                yy = top + (i - (len(lines[:3]) - 1) / 2) * 12
                self.screen.blit(img, img.get_rect(center=(rect.centerx, yy)))
'''
s=s[:start]+new+s[end:]
s=s.replace("ov.fill((2, 4, 12, 215))", "ov.fill((2, 4, 12, 240))")
s=s.replace('''        cell = 62
        gx1 = max(r.grid[0] for r in ship.ROOMS.values())
        gx0 = min(r.grid[0] for r in ship.ROOMS.values())
        wpx = (gx1 - gx0 + 1) * cell
        rects = self.ship_cells(W // 2 - wpx // 2 + 120, 110, cell)''','''        cell = 64
        gx1 = max(r.grid[0] for r in ship.ROOMS.values())
        gx0 = min(r.grid[0] for r in ship.ROOMS.values())
        wpx = (gx1 - gx0 + 1) * cell
        rects = self.ship_cells(W // 2 - wpx // 2 + 130, 104, cell)''')
# bigger corner radar
s=s.replace('''    def draw_corner_map(self):
        cell = 14''','''    def draw_corner_map(self):
        cell = 17''')
open('game.py','w').write(s)
print('ok')
