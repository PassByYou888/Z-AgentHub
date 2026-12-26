# -*- coding: utf-8 -*-
"""Generate deterministic companion icons for the Z-AgentHub unified installer.

These are drawn locally with Pillow primitives (no generative model involved).
Run: python installer/tools/make_companion_icons.py
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "assets" / "icons"

NAVY_TOP = (13, 29, 52, 255)
NAVY_BOTTOM = (7, 17, 31, 255)
CYAN = (76, 201, 240, 255)
TEAL = (45, 212, 191, 255)
BLUE = (84, 160, 255, 255)
AMBER = (251, 191, 36, 255)
RED = (248, 113, 113, 255)
WHITE = (245, 249, 255, 255)
MUTED = (148, 163, 184, 255)


def _canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # vertical gradient inside rounded square mask
    grad = Image.new("RGBA", (size, size), NAVY_BOTTOM)
    px = grad.load()
    for y in range(size):
        t = y / (size - 1)
        r = int(NAVY_TOP[0] * (1 - t) + NAVY_BOTTOM[0] * t)
        g = int(NAVY_TOP[1] * (1 - t) + NAVY_BOTTOM[1] * t)
        b = int(NAVY_TOP[2] * (1 - t) + NAVY_BOTTOM[2] * t)
        for x in range(size):
            px[x, y] = (r, g, b, 255)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((26, 26, size - 26, size - 26), radius=104, fill=255)
    img.paste(grad, (0, 0), mask)
    draw = ImageDraw.Draw(img)
    # subtle inner border
    draw.rounded_rectangle((26, 26, size - 26, size - 26), radius=104, outline=(56, 92, 140, 255), width=6)
    return img, draw


def _save(img: Image.Image, name: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / name
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
    img.resize((256, 256), Image.LANCZOS).save(path, format="ICO", sizes=sizes)
    print(path)


def make_weaver() -> None:
    img, d = _canvas()
    # loom frame
    d.rounded_rectangle((108, 116, 404, 396), radius=36, outline=(56, 92, 140, 255), width=14)
    # horizontal threads
    for idx, y in enumerate((166, 220, 274, 328)):
        color = TEAL if idx % 2 == 0 else CYAN
        d.line((136, y, 376, y), fill=color, width=12)
    # vertical threads
    for idx, x in enumerate((166, 220, 274, 328)):
        color = CYAN if idx % 2 == 0 else TEAL
        d.line((x, 144, x, 372), fill=color, width=10)
    # woven knots
    for x in (220, 328):
        for y in (220, 328):
            d.ellipse((x - 15, y - 15, x + 15, y + 15), fill=WHITE)
    # bright knot highlight
    d.ellipse((256 - 28, 256 - 28, 256 + 28, 256 + 28), fill=(13, 29, 52, 255), outline=AMBER, width=10)
    _save(img, "weaver.ico")


def make_config() -> None:
    img, d = _canvas()
    rows = [(176, AMBER, 190), (256, CYAN, 322), (336, TEAL, 238)]
    for y, color, knob_x in rows:
        d.rounded_rectangle((112, y - 9, 400, y + 9), radius=9, fill=(70, 96, 132, 255))
        d.rounded_rectangle((112, y - 9, knob_x, y + 9), radius=9, fill=color)
        d.ellipse((knob_x - 30, y - 30, knob_x + 30, y + 30), fill=WHITE, outline=color, width=10)
    _save(img, "config.ico")


def make_doctor() -> None:
    img, d = _canvas()
    # monitor circle
    d.ellipse((108, 108, 404, 404), outline=(56, 92, 140, 255), width=14)
    # pulse line
    pts = [(140, 270), (196, 270), (224, 214), (262, 332), (296, 238), (322, 270), (372, 270)]
    d.line(pts, fill=TEAL, width=16, joint="curve")
    # check badge
    d.ellipse((342, 342, 430, 430), fill=TEAL, outline=NAVY_BOTTOM, width=10)
    d.line((362, 386, 382, 406), fill=NAVY_BOTTOM, width=14)
    d.line((382, 406, 410, 366), fill=NAVY_BOTTOM, width=14)
    _save(img, "doctor.ico")


def make_stop() -> None:
    img, d = _canvas()
    d.ellipse((104, 104, 408, 408), outline=RED, width=18)
    d.rounded_rectangle((196, 196, 316, 316), radius=22, fill=RED)
    _save(img, "stop.ico")


def make_installer() -> None:
    img, d = _canvas()
    # download arrow into tray + Z
    d.line((256, 118, 256, 306), fill=CYAN, width=28)
    d.polygon([(196, 260), (316, 260), (256, 336)], fill=CYAN)
    # tray
    d.rounded_rectangle((132, 350, 380, 408), radius=22, outline=WHITE, width=16)
    # little Z accent top-left
    d.line((128, 128, 196, 128), fill=WHITE, width=16)
    d.line((196, 128, 128, 196), fill=WHITE, width=16)
    d.line((128, 196, 196, 196), fill=WHITE, width=16)
    _save(img, "installer.ico")


def make_manual() -> None:
    img, d = _canvas()
    # open book
    d.rounded_rectangle((106, 132, 250, 380), radius=18, fill=(22, 48, 83, 255), outline=BLUE, width=10)
    d.rounded_rectangle((262, 132, 406, 380), radius=18, fill=(22, 48, 83, 255), outline=BLUE, width=10)
    for y in (198, 242, 286):
        d.line((142, y, 218, y), fill=WHITE, width=10)
        d.line((294, y, 370, y), fill=WHITE, width=10)
    d.line((256, 132, 256, 380), fill=BLUE, width=8)
    _save(img, "manual.ico")


def main() -> None:
    make_weaver()
    make_config()
    make_doctor()
    make_stop()
    make_installer()
    make_manual()


if __name__ == "__main__":
    main()