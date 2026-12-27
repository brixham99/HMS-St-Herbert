s=open('game.py').read()
s=s.replace("panel = pygame.Rect(340, 230, 600, 420)", "panel = pygame.Rect(330, 196, 620, 566)")
s=s.replace('''        y = panel.top + 24
        for label, val in rows:''','''        y = panel.top + 20
        for label, val in rows:''')
s=s.replace('''            y += 36
        if self.state == "name":''','''            y += 32
        pygame.draw.line(scr, (60, 110, 170), (panel.left + 30, y + 4), (panel.right - 30, y + 4), 1)
        if self.state == "name":''')
s=s.replace('''            for i, sc in enumerate(self.scores[:5]):
                self.text(f"{i + 1}. {sc['name']}", "small", (225, 230, 245), (panel.left + 150, y + 38 + i * 22), shadow=False)
                self.text(str(sc["score"]), "small", (225, 230, 245), (panel.right - 150, y + 38 + i * 22), "topright", shadow=False)''','''            for i, sc in enumerate(self.scores[:5]):
                self.text(f"{i + 1}.  {sc['name']}", "smallb", (225, 230, 245), (panel.left + 170, y + 36 + i * 24), shadow=False)
                self.text(str(sc["score"]), "smallb", (225, 230, 245), (panel.right - 170, y + 36 + i * 24), "topright", shadow=False)''')
# feathered ship art for the hyperspace jump
old='''            img = pygame.transform.smoothscale(ship_img, (int(W * sc), int(ship_img.get_height() * W * sc / ship_img.get_width())))
            img.set_alpha(int(255 * k))'''
new='''            img = self.feathered_ship(sc)
            img.set_alpha(int(255 * k))'''
assert old in s
s=s.replace(old,new)
s=s.replace('''    def draw_victory_anim(self):''','''    def feathered_ship(self, sc):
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

    def draw_victory_anim(self):''')
open('game.py','w').write(s)
print('ok')
