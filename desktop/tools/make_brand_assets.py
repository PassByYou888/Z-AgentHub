# -*- coding: utf-8 -*-
"""Generate Z-AgentHub brand icons by code (no AI image model).

Outputs to ../../assets/branding:
  z-agenthub.ico                multi-size Windows icon (16..256)
  z-agenthub-512.png            transparent 512px icon
  z-agenthub-256.png            transparent 256px icon
  z-agenthub-icon-sheet.png     icon size sheet
"""
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))  # desktop/tools -> repo
OUT = os.path.join(REPO, "assets", "branding")
os.makedirs(OUT, exist_ok=True)

W = 1024
SS = 3


def hex_rgb(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def gradient_bg(top, bottom, radius=232, size=W):
    c1 = np.array(hex_rgb(top), dtype=np.float32)
    c2 = np.array(hex_rgb(bottom), dtype=np.float32)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    t = np.clip((xx * 0.35 + yy * 0.65) / (size - 1), 0, 1)[..., None]
    arr = (c1 * (1 - t) + c2 * t).astype(np.uint8)
    img = Image.fromarray(arr, "RGB").convert("RGBA")
    m = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size * 4 - 1, size * 4 - 1], radius=radius * 4, fill=255)
    img.putalpha(m.resize((size, size), Image.LANCZOS))
    return img


def finish(base, layer):
    small = layer.resize((W, W), Image.LANCZOS)
    out = Image.alpha_composite(base, small)
    mask = base.getchannel("A")
    out.putalpha(Image.composite(out.getchannel("A"), Image.new("L", out.size, 0), mask))
    return out


def save_set(icon, prefix):
    icon.resize((512, 512), Image.LANCZOS).save(os.path.join(OUT, prefix + "-512.png"))
    icon.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT, prefix + "-256.png"))
    icon.save(os.path.join(OUT, prefix + ".ico"), format="ICO",
              sizes=[(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)])


def make_agenthub():
    base = gradient_bg("#070F1D", "#1B3A63", radius=232)
    layer = Image.new("RGBA", (W * SS, W * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    def S(v):
        return int(round(v * SS))

    # subtle cyan glow top-right
    glow = Image.new("RGBA", (W * SS, W * SS), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([S(520), S(-210), S(1160), S(430)], fill=(76, 201, 240, 46))
    layer = Image.alpha_composite(layer, glow.filter(ImageFilter.GaussianBlur(S(70))))
    d = ImageDraw.Draw(layer)

    d.rounded_rectangle([S(26), S(26), S(998), S(998)], radius=S(214), outline=(76, 201, 240, 70), width=S(5))
    d.arc([S(52), S(52), S(972), S(972)], start=205, end=320, fill=(76, 201, 240, 110), width=S(6))

    cx, cy = 512, 512
    r_node = 292
    angles = [-90, -30, 30, 90, 150, 210]
    pts = [(cx + r_node * math.cos(math.radians(a)), cy + r_node * math.sin(math.radians(a))) for a in angles]

    # soft shadow under network
    sh = Image.new("RGBA", (W * SS, W * SS), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.ellipse([S(cx - 180), S(cy - 150), S(cx + 190), S(cy + 230)], fill=(0, 0, 0, 120))
    layer = Image.alpha_composite(layer, sh.filter(ImageFilter.GaussianBlur(S(26))))
    d = ImageDraw.Draw(layer)

    cyan = (76, 201, 240, 255)
    cyan_dim = (76, 201, 240, 150)
    navy = (7, 17, 31, 255)

    # outer hex ring (thin)
    d.line(pts + [pts[0]], fill=(76, 201, 240, 80), width=S(14), joint="curve")
    # spokes
    for px, py in pts:
        d.line([(S(cx), S(cy)), (S(px), S(py))], fill=cyan_dim, width=S(32))

    # outer nodes
    for px, py in pts:
        nr = 70
        d.ellipse([S(px - nr), S(py - nr), S(px + nr), S(py + nr)], fill=cyan)
        d.ellipse([S(px - 34), S(py - 34), S(px + 34), S(py + 34)], fill=navy)
        d.ellipse([S(px - 15), S(py - 15), S(px + 15), S(py + 15)], fill=(191, 244, 255, 255))

    # central hub
    hr = 162
    d.ellipse([S(cx - hr - 12), S(cy - hr - 12), S(cx + hr + 12), S(cy + hr + 12)], fill=(255, 227, 163, 255))
    d.ellipse([S(cx - hr), S(cy - hr), S(cx + hr), S(cy + hr)], fill=(252, 163, 17, 255))
    d.ellipse([S(cx - hr + 10), S(cy - hr + 10), S(cx + hr - 28), S(cy + hr - 58)], fill=(255, 187, 60, 255))
    d.ellipse([S(cx - hr + 26), S(cy - hr + 26), S(cx + hr - 44), S(cy + hr - 74)], fill=(252, 163, 17, 255))

    # bold Z inside hub
    zpts = [(cx - 86, cy - 86), (cx + 86, cy - 86), (cx - 86, cy + 86), (cx + 86, cy + 86)]
    zpts_s = [(S(x), S(y)) for x, y in zpts]
    d.line(zpts_s, fill=navy, width=S(58), joint="curve")
    for x, y in [(zpts_s[0], None), (zpts_s[3], None)]:
        pass
    for x, y in zpts_s:
        d.ellipse([x - S(29), y - S(29), x + S(29), y + S(29)], fill=navy)
    return finish(base, layer)


def make_sheet(icon, path):
    bg = Image.new("RGBA", (920, 300), (14, 19, 26, 255))
    d = ImageDraw.Draw(bg)
    for i, s in enumerate((160, 96, 64, 48, 32, 24, 16)):
        im = icon.resize((s, s), Image.LANCZOS)
        x = 40 + i * 125
        y = 70 + (160 - s) // 2
        bg.alpha_composite(im, (x, y))
        d.text((x + s // 2 - 12, 250), f"{s}px", fill=(154, 168, 184, 255))
    bg.convert("RGB").save(path)


if __name__ == "__main__":
    icon = make_agenthub()
    save_set(icon, "z-agenthub")
    make_sheet(icon, os.path.join(OUT, "z-agenthub-icon-sheet.png"))
    print("z-agenthub branding icons written to", OUT)
