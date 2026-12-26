# -*- coding: utf-8 -*-
"""Generate Z-AgentHub promo images (code-drawn, real UI screenshot only)."""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(REPO, "assets", "branding")
SHOTS = os.path.join(REPO, "docs", "images")
os.makedirs(OUT, exist_ok=True)

ICON = os.path.join(OUT, "z-agenthub-512.png")
SHOT = os.path.join(SHOTS, "desktop-gui-running.png")

_WIN = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or os.path.join(os.sep, "Windows")
_FONTS = os.path.join(_WIN, "Fonts")
F_CN_B = os.path.join(_FONTS, "msyhbd.ttc")
F_CN = os.path.join(_FONTS, "msyh.ttc")
F_EN_B = os.path.join(_FONTS, "segoeuib.ttf")
F_EN = os.path.join(_FONTS, "segoeui.ttf")


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.truetype(F_CN, size)


def hx(s):
    s = s.lstrip("#")
    return np.array([int(s[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)


def gradient(w, h, c1, c2):
    a, b = hx(c1), hx(c2)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (xx / (w - 1)) * 0.5 + (yy / (h - 1)) * 0.5
    arr = (a[None, None, :] * (1 - t[..., None]) + b[None, None, :] * t[..., None]).astype(np.uint8)
    return Image.fromarray(arr, "RGB").convert("RGBA")


def add_glow(img, box, color, blur, alpha=255):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse(box, fill=tuple(color) + (alpha,))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))


def add_dots(img, step=44, alpha=24):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w, h = img.size
    for y in range(0, h, step):
        for x in range(0, w, step):
            d.ellipse([x, y, x + 2, y + 2], fill=(255, 255, 255, alpha))
    img.alpha_composite(layer)


def rounded_paste(img, src, box, radius=18, border=(76, 201, 240, 150)):
    x, y, w, h = box
    im = Image.open(src).convert("RGB").resize((w, h), Image.LANCZOS).convert("RGBA")
    m = Image.new("L", (w * 3, h * 3), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * 3 - 1, h * 3 - 1], radius=radius * 3, fill=255)
    im.putalpha(m.resize((w, h), Image.LANCZOS))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x + 8, y + 18, x + w + 8, y + h + 18], radius=radius, fill=(0, 0, 0, 160))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(26)))
    img.alpha_composite(im, (x, y))
    bd = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(bd).rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=radius, outline=border, width=2)
    img.alpha_composite(bd)


def pill(img, x, y, text, f, fg=(224, 244, 255, 255), bg=(20, 54, 92, 180), outline=(76, 201, 240, 130), padx=16, pady=8):
    d = ImageDraw.Draw(img)
    bb = d.textbbox((0, 0), text, font=f)
    w = bb[2] - bb[0] + padx * 2
    h = bb[3] - bb[1] + pady * 2 + 4
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=bg, outline=outline, width=1)
    ld.text((x + padx, y + pady - bb[1] + 2), text, font=f, fill=fg)
    img.alpha_composite(lay)
    return w, h


def brand_row(img, x, y, icon_size, name, ver, f_name, f_ver):
    ic = Image.open(ICON).convert("RGBA").resize((icon_size, icon_size), Image.LANCZOS)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x + 4, y + 8, x + icon_size + 4, y + icon_size + 8], radius=int(icon_size * 0.22), fill=(0, 0, 0, 130))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12)))
    img.alpha_composite(ic, (x, y))
    d = ImageDraw.Draw(img)
    tx = x + icon_size + 22
    ty = y + (icon_size - 60) // 2 if icon_size >= 80 else y - 2
    d.text((tx, ty), name, font=f_name, fill=(245, 250, 255, 255))
    bb = d.textbbox((tx, ty), name, font=f_name)
    py = ty + (bb[3] - bb[1]) + 16
    pill(img, tx, py, ver, f_ver, fg=(255, 209, 102, 255), bg=(255, 209, 102, 28), outline=(252, 163, 17, 130), padx=12, pady=5)


def bullet(img, x, y, text, f, dot=(76, 201, 240, 255), fg=(226, 238, 250, 255), gap=22):
    d = ImageDraw.Draw(img)
    d.ellipse([x, y + 12, x + 10, y + 22], fill=dot)
    d.text((x + gap, y), text, font=f, fill=fg)


def make_hero():
    W, H = 1600, 900
    img = gradient(W, H, "#050C18", "#0D2A4E")
    add_glow(img, [1000, -260, 1800, 400], (40, 130, 210), 130, 110)
    add_glow(img, [-260, 560, 420, 1120], (252, 163, 17), 130, 46)
    add_dots(img, 44, 22)

    brand_row(img, 84, 62, 92, "Z-AgentHub", "v1.1 · 本地 AI 运行底座", font(F_EN_B, 46), font(F_CN, 20))

    d = ImageDraw.Draw(img)
    d.text((80, 224), "本地 AI 的运行底座", font=font(F_CN_B, 74), fill=(246, 251, 255, 255))
    d.text((86, 336), "桌面控制台 · MCP · RAG 知识库", font=font(F_CN_B, 34), fill=(76, 201, 240, 255))

    fb = font(F_CN, 25)
    bullet(img, 88, 424, "统一管理模型下载、服务启停、运行日志与配置", fb)
    bullet(img, 88, 480, "内置 RAG 知识库与 DeepSeek 问答、混合检索评估", fb)
    bullet(img, 88, 536, "MCP 网关与 26 语言编程支持，桌面 / Web 双控制台", fb)

    tw, _ = pill(img, 86, 650, "Lazarus + FPC 原生 UI", font(F_CN, 20))
    pill(img, 86 + tw + 12, 650, "26 / 26 编程语言", font(F_CN, 20))
    tw2, _ = pill(img, 86, 708, "RAG 混合检索", font(F_CN, 20))
    pill(img, 86 + tw2 + 12, 708, "一键部署服务", font(F_CN, 20))

    d.text((88, 824), "zpascal.net  ·  github.com/PassByYou888/Z-AgentHub  ·  MIT", font=font(F_EN, 19), fill=(155, 195, 230, 220))

    rounded_paste(img, SHOT, (806, 176, 716, 470), 18)
    d2 = ImageDraw.Draw(img)
    d2.rounded_rectangle([806, 126, 1118, 164], radius=19, fill=(255, 209, 102, 240))
    d2.text((824, 131), "● 桌面控制台 · 服务运行中", font=font(F_CN_B, 20), fill=(10, 22, 38, 255))
    img.convert("RGB").save(os.path.join(OUT, "z-agenthub-hero-1600x900.png"))


def make_card():
    W, H = 1200, 630
    img = gradient(W, H, "#050C18", "#0D2A4E")
    add_glow(img, [760, -220, 1400, 340], (40, 130, 210), 110, 105)
    add_glow(img, [-160, 420, 360, 820], (252, 163, 17), 100, 42)
    add_dots(img, 40, 20)

    brand_row(img, 52, 40, 64, "Z-AgentHub", "v1.1", font(F_EN_B, 33), font(F_CN, 16))
    d = ImageDraw.Draw(img)
    d.text((48, 146), "本地 AI 的运行底座", font=font(F_CN_B, 52), fill=(246, 251, 255, 255))
    d.text((52, 220), "桌面控制台 · MCP · RAG 知识库", font=font(F_CN_B, 24), fill=(76, 201, 240, 255))

    fb = font(F_CN, 21)
    bullet(img, 54, 288, "模型下载、服务启停、日志、设置一站式", fb)
    bullet(img, 54, 332, "内置 RAG 知识库与 DeepSeek 问答", fb)
    bullet(img, 54, 376, "MCP 网关 + 26 语言支持，双控制台", fb)

    tw, _ = pill(img, 52, 456, "Lazarus + FPC 原生 UI", font(F_CN, 16), padx=13, pady=6)
    pill(img, 52 + tw + 10, 456, "26 / 26 编程语言", font(F_CN, 16), padx=13, pady=6)
    tw2, _ = pill(img, 52, 500, "RAG 混合检索", font(F_CN, 16), padx=13, pady=6)
    pill(img, 52 + tw2 + 10, 500, "一键部署服务", font(F_CN, 16), padx=13, pady=6)

    d.text((54, 568), "zpascal.net · GitHub 开源 · MIT", font=font(F_CN, 16), fill=(155, 195, 230, 220))

    rounded_paste(img, SHOT, (606, 128, 542, 356), 14)
    d2 = ImageDraw.Draw(img)
    d2.rounded_rectangle([606, 88, 818, 118], radius=15, fill=(255, 209, 102, 240))
    d2.text((620, 92), "● 桌面控制台 · 服务运行中", font=font(F_CN_B, 15), fill=(10, 22, 38, 255))
    img.convert("RGB").save(os.path.join(OUT, "z-agenthub-promo-1200x630.png"))


if __name__ == "__main__":
    make_hero()
    make_card()
    print("agenthub promo images written to", OUT)