s=open('game.py').read()
s=s.replace("TILE_W, TILE_H = 84, 42", "TILE_W, TILE_H = 112, 56")
s=s.replace("WALL_H = 118", "WALL_H = 132")
s=s.replace("TOP_H = 64", "TOP_H = 70")
start=s.index('        self.text("LIVES", "smallb"')
end=s.index("        self.draw_minimap()")
new='''        self.text("LIVES", "smallb", (200, 210, 230), (16, 8), shadow=False)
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
        cryo = f"CRYO {temp:.0f}\u00b0C    {fmt_time(rem)}"
        if self.fixed["cryo_support"]:
            cryo += "   (thaw slowed)"
        self.text(cryo, "hud", col, (W - 18, 9), "topright", shadow=False)
'''
s=s[:start]+new+s[end:]
s=s.replace('''        hint = f"{mode}: Arrows/WASD    Space/E: pick up, drop, repair    Tab: swap Archie/Holly    M: ship map    P: pause    V: control mode    N: sound"''','''        hint = f"{mode} controls: Arrows / WASD     Space / E: pick up, drop, repair     Tab: swap     M: map     P: pause     V: control mode"''')
s=s.replace('''        self.text("CARRYING", "smallb", (200, 210, 230), (W - 250, H - BOTTOM_H + 11), shadow=False)''','''        self.text("CARRYING", "smallb", (200, 210, 230), (W - 168, H - BOTTOM_H + 20), "midright", shadow=False)''')
open('game.py','w').write(s)
print("patched")
