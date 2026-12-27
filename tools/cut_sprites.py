"""Chroma-key the painted magenta-background art into clean transparent sprites."""
import os
import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "art_src")
OUT = os.path.join(HERE, "assets", "sprites")


def key(img):
    a = np.asarray(img.convert("RGB")).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # magenta-ness: how much red and blue exceed green
    m = np.minimum(r, b) - g
    # background estimate from the corners
    corners = np.concatenate([m[:8, :8].ravel(), m[:8, -8:].ravel(), m[-8:, :8].ravel(), m[-8:, -8:].ravel()])
    bg = float(np.median(corners))
    hi, lo = bg * 0.80, bg * 0.22
    alpha = np.clip((hi - m) / (hi - lo), 0, 1)
    # flood from border through "background-ish" pixels so interior magenta-ish colours survive
    bgish = m > lo
    lab, n = ndimage.label(bgish)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    outside = np.isin(lab, list(border))
    # enclosed magenta holes (e.g. between legs) are also background if strongly magenta
    strong = m > bg * 0.9
    kill = outside | strong
    alpha = np.where(kill, alpha, 1.0)
    alpha = np.where(outside & (m > hi), 0.0, alpha)
    # despill: pull red/blue down toward green on semi-transparent / fringe pixels
    fringe = ndimage.binary_dilation(alpha < 0.98, iterations=2)
    spill = np.maximum(0, np.minimum(r, b) - g)
    rr = np.where(fringe, r - spill * np.clip((np.minimum(r, b) - g) / max(bg, 1), 0, 1) * 0.0, r)
    k = np.where(fringe, 1.0, 0.0)
    r2 = r - k * np.maximum(0, r - np.maximum(g, (g + b) / 2)) * 0.9
    b2 = b - k * np.maximum(0, b - np.maximum(g, (g + r) / 2)) * 0.9
    # soften alpha edge slightly
    alpha = ndimage.gaussian_filter(alpha, 0.6)
    out = np.dstack([r2, g, b2, alpha * 255]).clip(0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def crop(im, pad=2):
    a = np.asarray(im)[..., 3]
    ys, xs = np.where(a > 12)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    return im.crop((max(0, x0 - pad), max(0, y0 - pad), min(im.width, x1 + pad), min(im.height, y1 + pad)))


def components(im, min_area=400):
    a = np.asarray(im)[..., 3] > 40
    a = ndimage.binary_closing(a, iterations=6)
    lab, n = ndimage.label(a)
    boxes = []
    for i, sl in enumerate(ndimage.find_objects(lab)):
        area = (lab[sl] == i + 1).sum()
        if area >= min_area:
            boxes.append((sl[1].start, sl[0].start, sl[1].stop, sl[0].stop))
    boxes.sort(key=lambda b: b[0])
    return boxes


def save_scaled(im, name, height):
    w = max(1, round(im.width * height / im.height))
    im = im.resize((w, height), Image.LANCZOS)
    im.save(os.path.join(OUT, name + ".png"))
    return im


def main():
    os.makedirs(OUT, exist_ok=True)
    singles = {
        "cryo_pod": 190, "robot_broken": 96, "robot_repaired": 100, "console_offline": 120, "console_online": 120,
        "alien_crab": 62, "alien_jelly": 72, "alien_gremlin": 70, "helm": 150, "drive_core": 210, "crate": 84, "medbay": 100,
    }
    sheet = []
    for name, h in singles.items():
        im = crop(key(Image.open(os.path.join(SRC, name + ".jpg"))))
        sheet.append((name, save_scaled(im, name, h)))
    items = crop(key(Image.open(os.path.join(SRC, "items.jpg"))))
    names = ["circuit_board", "fusion_cell", "spanner", "optical_core", "coolant", "nav_chip"]
    boxes = components(items)
    print("item components:", len(boxes))
    for nm, bx in zip(names, boxes):
        im = crop(items.crop(bx))
        sheet.append((nm, save_scaled(im, nm, 44)))
    # contact sheet on dark and mid grey to check fringes
    W = sum(s.width + 12 for _, s in sheet)
    H = max(s.height for _, s in sheet) + 20
    cs = Image.new("RGBA", (W, H * 2), (20, 20, 30, 255))
    cs.paste((150, 150, 150, 255), (0, H, W, H * 2))
    x = 6
    for _, s in sheet:
        cs.alpha_composite(s, (x, H - 10 - s.height))
        cs.alpha_composite(s, (x, 2 * H - 10 - s.height))
        x += s.width + 12
    cs.save(os.path.join(SRC, "cut_sheet.png"))
    for n, s in sheet:
        print(n, s.size)


if __name__ == "__main__":
    main()
