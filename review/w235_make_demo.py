# -*- coding: utf-8 -*-
r"""W235 官网素材用「虚构演示数据」生成（无任何真实客户信息/真实商品图）。

全部由本脚本程序绘制：假商品图 / 假证件 / 假聊天 / 示例海报 / 示例文档(PDF) /
示例动图(GIF) / 损坏文件 / 超大尺寸文件，供 site_assets 重拍（W235）使用。

产出（review\_w235_demo\）：
  products\  轻识好物-01..12-*.jpg   1600x1200 假商品图（批量队列/设置页）
  gallery\   看图/编辑用：a01 海报 6000x4000、12 张商品图副本、
             g01 示例动图 8 帧 GIF、d01 三轮 PDF、id01 假证件、chat01 假聊天、
             ocr01 含字图（复用 review\_site_demo\ocr\ocr_sample_cn.png）
  batch\     结果回执用：8 张商品图 + 损坏示例-截断.jpg + 超大尺寸示例-20000x20000.png
  id_regions.json  假证件字段 bbox（1800x1100 图像坐标），供马赛克笔迹定位
用法：C:\Python314\python.exe -X utf8 review\w235_make_demo.py
"""
import json
import os
import shutil

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_w235_demo")
PROD = os.path.join(OUT, "products")
GAL = os.path.join(OUT, "gallery")
BATCH = os.path.join(OUT, "batch")
OUTD = os.path.join(OUT, "out")
FONT = r"C:\Windows\Fonts\msyh.ttc"
FONTB = r"C:\Windows\Fonts\msyhbd.ttc"


def F(size, bold=False):
    return ImageFont.truetype(FONTB if bold else FONT, max(1, int(size)))


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def grad(w, h, c1, c2):
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    arr = (np.array(c1, np.float32)[None, :] * (1.0 - ys)
           + np.array(c2, np.float32)[None, :] * ys)
    arr = np.repeat(arr[:, None, :], w, axis=1)
    return Image.fromarray(arr.astype(np.uint8), "RGB")


class Pen:
    """按最终坐标画图（内部乘 s 放大，s=2 画完再缩回，边缘更平滑）。"""

    def __init__(self, d, s):
        self.d = d
        self.s = s

    def b(self, *v):
        return tuple(int(round(x * self.s)) for x in v)

    def rr(self, x0, y0, x1, y1, r, fill):
        s = self.s
        self.d.rounded_rectangle(self.b(x0, y0, x1, y1), radius=int(r * s),
                                 fill=fill)

    def rect(self, x0, y0, x1, y1, fill):
        self.d.rectangle(self.b(x0, y0, x1, y1), fill=fill)

    def ell(self, x0, y0, x1, y1, fill=None, outline=None, width=0):
        self.d.ellipse(self.b(x0, y0, x1, y1), fill=fill, outline=outline,
                       width=int(width * self.s))

    def poly(self, pts, fill):
        s = self.s
        self.d.polygon([(int(x * s), int(y * s)) for x, y in pts], fill=fill)

    def arc(self, x0, y0, x1, y1, a0, a1, fill, width):
        self.d.arc(self.b(x0, y0, x1, y1), start=a0, end=a1, fill=fill,
                   width=int(width * self.s))


PRODUCTS = [
    ("帆布托特包", "¥129", (250, 246, 238), (238, 228, 214), (198, 152, 112), (124, 88, 58), "bag"),
    ("陶瓷马克杯", "¥69", (248, 245, 241), (236, 240, 246), (232, 224, 210), (92, 104, 120), "mug"),
    ("无线头戴耳机", "¥399", (245, 247, 252), (228, 234, 246), (58, 64, 82), (128, 138, 160), "headphone"),
    ("保温随行杯", "¥159", (246, 248, 243), (232, 242, 232), (120, 170, 140), (70, 110, 86), "bottle"),
    ("轻便运动鞋", "¥259", (250, 246, 243), (240, 234, 232), (226, 206, 190), (120, 96, 82), "shoe"),
    ("桌面台灯", "¥189", (252, 248, 240), (244, 238, 224), (236, 208, 150), (150, 120, 74), "lamp"),
    ("落地绿植", "¥79", (246, 250, 244), (232, 244, 230), (126, 182, 130), (80, 130, 86), "plant"),
    ("复古相机", "¥1299", (248, 248, 252), (232, 236, 246), (168, 150, 132), (96, 84, 72), "camera"),
    ("简约手表", "¥899", (247, 246, 250), (230, 232, 242), (74, 86, 110), (180, 190, 212), "watch"),
    ("签字笔礼盒", "¥45", (250, 247, 243), (238, 230, 222), (70, 74, 88), (170, 176, 196), "pen"),
    ("黑框眼镜", "¥219", (248, 248, 250), (232, 234, 240), (60, 64, 76), (140, 148, 168), "glasses"),
    ("手账笔记本", "¥39", (250, 246, 242), (240, 228, 222), (176, 108, 92), (112, 62, 52), "notebook"),
]


def shape(kind, p, primary, dark):
    """产品几何（坐标是 1600x1200 口径，p 内部乘 2 画在 3200x2400 上）。"""
    if kind == "bag":
        p.arc(620, 300, 980, 760, 180, 360, dark, 26)
        p.rr(520, 480, 1080, 980, 40, primary)
        p.rr(610, 700, 990, 900, 24, mix(primary, (255, 255, 255), 0.18))
        p.rr(790, 600, 850, 660, 12, dark)
    elif kind == "mug":
        p.rr(560, 470, 1000, 960, 36, primary)
        p.ell(560, 420, 1000, 520, fill=mix(primary, (255, 255, 255), 0.35))
        p.ell(596, 444, 964, 502, fill=dark)
        p.arc(930, 560, 1230, 880, -90, 90, primary, 46)
    elif kind == "headphone":
        p.arc(540, 240, 1060, 900, 180, 360, dark, 54)
        p.rr(520, 560, 700, 920, 70, primary)
        p.rr(900, 560, 1080, 920, 70, primary)
        p.rr(556, 600, 664, 880, 50, mix(primary, (255, 255, 255), 0.25))
        p.rr(936, 600, 1044, 880, 50, mix(primary, (255, 255, 255), 0.25))
    elif kind == "bottle":
        p.rr(680, 430, 920, 1010, 60, primary)
        p.rr(720, 300, 880, 450, 24, dark)
        p.rr(680, 590, 920, 830, 12, mix(primary, (255, 255, 255), 0.8))
    elif kind == "shoe":
        p.poly([(470, 840), (620, 620), (820, 650), (1020, 760),
                (1150, 860), (1150, 900), (470, 900)], primary)
        p.rr(450, 880, 1160, 960, 40, dark)
    elif kind == "lamp":
        p.poly([(620, 320), (1000, 320), (1120, 600), (500, 600)], primary)
        p.rect(778, 600, 822, 960, dark)
        p.rr(640, 940, 960, 1000, 30, dark)
    elif kind == "plant":
        p.poly([(660, 760), (940, 760), (900, 1010), (700, 1010)], primary)
        p.ell(520, 430, 780, 650, fill=mix(primary, (255, 255, 255), 0.25))
        p.ell(820, 400, 1080, 620, fill=mix(primary, (255, 255, 255), 0.1))
        p.ell(660, 300, 900, 560, fill=dark)
        p.rect(796, 560, 806, 780, dark)
    elif kind == "camera":
        p.rr(660, 460, 900, 540, 20, primary)
        p.rr(480, 520, 1120, 940, 44, primary)
        p.ell(640, 600, 960, 880, fill=dark)
        p.ell(720, 660, 880, 820, fill=mix(primary, (255, 255, 255), 0.3))
        p.ell(1000, 560, 1044, 604, fill=(250, 240, 200))
        p.rr(540, 560, 620, 600, 10, dark)
    elif kind == "watch":
        p.rr(720, 260, 880, 1040, 30, dark)
        p.ell(580, 560, 1020, 1000, fill=primary)
        p.ell(640, 620, 960, 940, fill=mix(primary, (255, 255, 255), 0.85))
        p.rect(794, 700, 806, 790, dark)
        p.rect(800, 780, 880, 792, dark)
        p.ell(1000, 760, 1036, 800, fill=dark)
    elif kind == "pen":
        p.rr(720, 360, 880, 980, 26, primary)
        p.rr(700, 300, 900, 440, 20, dark)
        p.rr(720, 480, 880, 520, 6, mix(primary, (255, 255, 255), 0.5))
        p.poly([(740, 960), (860, 960), (800, 1030)], dark)
    elif kind == "glasses":
        p.ell(480, 560, 800, 880, fill=mix(primary, (255, 255, 255), 0.72),
              outline=dark, width=18)
        p.ell(840, 560, 1160, 880, fill=mix(primary, (255, 255, 255), 0.72),
              outline=dark, width=18)
        p.arc(800, 640, 840, 720, -90, 90, dark, 14)
        p.rect(390, 620, 480, 640, dark)
        p.rect(1160, 620, 1250, 640, dark)
    elif kind == "notebook":
        p.rr(560, 360, 1040, 1000, 24, primary)
        p.rr(560, 360, 640, 1000, 24, dark)
        for i in range(4):
            p.rr(700, 500 + i * 90, 960, 516 + i * 90, 6,
                 mix(primary, (255, 255, 255), 0.78))
        p.rr(900, 360, 940, 600, 6, (204, 82, 82))


def make_product(i, item):
    name, price, c1, c2, primary, dark, kind = item
    S = 2
    im = grad(1600 * S, 1200 * S, c1, c2)
    d = ImageDraw.Draw(im)
    p = Pen(d, S)
    p.ell(1180, -220, 1680, 280, fill=mix(c2, (255, 255, 255), 0.55))
    p.ell(520, 940, 1080, 1030, fill=mix(c2, (60, 60, 70), 0.10))
    shape(kind, p, primary, dark)
    d.text((180, 110), "轻识好物 · 示例商品", font=F(34 * S),
           fill=(110, 116, 130), anchor="lt")
    d.text((3020, 110), "虚构演示画面", font=F(28 * S),
           fill=(150, 156, 170), anchor="rt")
    d.text((180, 2125), name, font=F(60 * S, True), fill=(32, 38, 54),
           anchor="lt")
    d.text((3020, 2125), price, font=F(58 * S, True), fill=(176, 64, 48),
           anchor="rt")
    im = im.resize((1600, 1200), Image.LANCZOS)
    path = os.path.join(PROD, "轻识好物-%02d-%s.jpg" % (i, name))
    im.save(path, quality=94)
    return path


def make_poster(path):
    W, H = 6000, 4000
    im = grad(W, H, (250, 236, 224), (236, 246, 252))
    d = ImageDraw.Draw(im)
    d.ellipse((3600, 560, 5450, 2410), fill=(255, 238, 206))
    d.ellipse((3620, 3300, 5180, 3600), fill=(226, 214, 202))
    d.rounded_rectangle((3300, 1500, 5300, 3500), radius=180,
                        fill=(198, 152, 112))
    d.arc((3850, 900, 4750, 2500), start=180, end=360, fill=(124, 88, 58),
          width=110)
    d.rounded_rectangle((3720, 2500, 4880, 3200), radius=60,
                        fill=(216, 178, 142))
    d.text((380, 760), "轻识好物", font=F(380, True), fill=(38, 44, 60),
           anchor="lt")
    d.text((400, 1290), "2026 春夏新作", font=F(180), fill=(70, 80, 100),
           anchor="lt")
    d.rectangle((400, 1600, 1800, 1616), fill=(198, 152, 112))
    d.text((400, 1700), "好图不将就 · 一键压到合规", font=F(108),
           fill=(100, 110, 128), anchor="lt")
    d.text((400, 2080), "示例海报 · 虚构商品 · 6000×4000", font=F(84),
           fill=(140, 148, 164), anchor="lt")
    d.text((3330, 3560), "帆布托特包", font=F(170, True), fill=(38, 44, 60),
           anchor="lt")
    d.text((5290, 3520), "¥129", font=F(200, True), fill=(180, 70, 52),
           anchor="rt")
    im.save(path, quality=92)


def make_gif(path):
    W, H = 1200, 900
    frames = []
    for i in range(8):
        im = grad(W, H, mix((240, 244, 250), (206, 226, 250), i / 7),
                  mix((252, 246, 238), (232, 242, 252), i / 7))
        d = ImageDraw.Draw(im)
        d.ellipse((880, 60, 1140, 320), fill=(255, 238, 206))
        import math
        ang = 2.0 * math.pi * i / 8.0
        cx = 600 + 250 * math.cos(ang)
        cy = 500 + 130 * math.sin(ang)
        d.ellipse((cx - 120, cy - 120, cx + 120, cy + 120),
                  fill=(90, 120, 200))
        d.text((70, 60), "示例动图 · 8 帧", font=F(56, True),
               fill=(38, 44, 60), anchor="lt")
        d.text((70, 140), "虚构演示画面 · GIF 多帧切换", font=F(32),
               fill=(120, 128, 146), anchor="lt")
        d.text((70, 820), "轻识 NK Image · 图片批处理器", font=F(30),
               fill=(120, 128, 146), anchor="lt")
        frames.append(im)
    frames[0].save(path, save_all=True, append_images=frames[1:],
                   duration=140, loop=0)


def _wrap(text, font, max_w, d):
    lines = []
    cur = ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if d.textlength(cur + ch, font=font) > max_w:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def _paragraph(d, x, y, text, font, fill, max_w, line_h=60):
    for line in _wrap(text, font, max_w, d):
        d.text((x, y), line, font=font, fill=fill, anchor="lt")
        y += line_h
    return y


def make_pdf(path):
    W, H = 1240, 1754
    pages = []
    titles = ["产品规格说明（示例）", "平台规格一览（示例）", "合规提示（示例）"]
    bodies = [
        ["本示例文档用于演示轻识 NK Image 的多页 PDF 打开与翻页。共 3 页。",
         "本文件由脚本生成，内容为虚构演示数据，不含任何真实客户信息。",
         "在查看器中可用左右方向键翻页，信息面板会显示「页数：3」。"],
        ["1:1 主图（合规）：800×800；1:1 主图（建议高清）：1440×1440。",
         "3:4 竖图（底线）：750×1000；3:4 竖图（高清）：1440×1920。",
         "默认不放大不拉伸：小于目标尺寸的原图不会强行放大。"],
        ["强行把 800×800 拉伸到 1440×1440，文字和 LOGO 容易发虚，不建议。",
         "放大路径需要二次确认，并给出风险提示。",
         "全部处理都在本地完成，不上传任何图片。"],
    ]
    for n in range(3):
        im = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, W, 150), fill=(36, 48, 84))
        d.text((70, 45), "轻识 NK Image", font=F(56, True), fill=(255, 255, 255),
               anchor="lt")
        d.text((W - 70, 60), "示例文档", font=F(36), fill=(206, 216, 236),
               anchor="rt")
        d.text((W // 2, 800), "示例", font=F(360, True), fill=(240, 243, 248),
               anchor="mm")
        d.text((90, 250), titles[n], font=F(64, True), fill=(32, 38, 54),
               anchor="lt")
        d.rectangle((90, 345, 400, 353), fill=(198, 152, 112))
        y = 400
        for para in bodies[n]:
            y = _paragraph(d, 90, y, para, F(36), (60, 68, 84), 1060, 62)
            y += 28
        d.text((90, 1560), "虚构演示文档 · 不构成任何规格承诺", font=F(30),
               fill=(150, 156, 170), anchor="lt")
        d.text((W // 2, 1655), "第 %d 页 / 共 3 页" % (n + 1), font=F(34),
               fill=(120, 130, 150), anchor="mt")
        pages.append(im)
    pages[0].save(path, save_all=True, append_images=pages[1:], resolution=150)


def make_id_card(path):
    W, H = 1800, 1100
    im = grad(W, H, (244, 249, 255), (228, 239, 252))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((36, 36, W - 36, H - 36), radius=40,
                        outline=(176, 203, 232), width=6)
    d.text((100, 88), "居民身份证（虚构示例）", font=F(62, True),
           fill=(176, 36, 36), anchor="lt")
    d.text((W - 100, 110), "仅供功能演示 · 信息均为虚构", font=F(34),
           fill=(120, 132, 150), anchor="rt")
    # 头像（圆角框 + 人像剪影，按圆角矩形裁剪）
    av = Image.new("RGBA", (340, 380), (0, 0, 0, 0))
    ad = ImageDraw.Draw(av)
    ad.rounded_rectangle((0, 0, 339, 379), radius=28,
                         fill=(214, 227, 243, 255))
    ad.ellipse((96, 60, 244, 208), fill=(148, 165, 188, 255))
    ad.ellipse((40, 230, 300, 500), fill=(148, 165, 188, 255))
    shape_mask = Image.new("L", (340, 380), 0)
    ImageDraw.Draw(shape_mask).rounded_rectangle((0, 0, 339, 379),
                                                 radius=28, fill=255)
    av.putalpha(ImageChops.multiply(av.getchannel("A"), shape_mask))
    im.paste(av, (1360, 170), av)
    lab, val = (110, 120, 138), (28, 36, 52)
    regions = {}

    def value(text, x, y, size, key, pad=10):
        f = F(size, True)
        d.text((x, y), text, font=f, fill=val, anchor="lt")
        bb = d.textbbox((x, y), text, font=f, anchor="lt")
        regions[key] = [bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad]
        return bb

    d.text((110, 240), "姓名", font=F(40), fill=lab, anchor="lt")
    value("张示例", 330, 224, 58, "name")
    d.text((110, 360), "性别", font=F(40), fill=lab, anchor="lt")
    value("男", 330, 344, 56, "sex")
    d.text((760, 360), "民族", font=F(40), fill=lab, anchor="lt")
    value("汉", 900, 344, 56, "nation")
    d.text((110, 475), "出生", font=F(40), fill=lab, anchor="lt")
    value("1990 年 1 月 1 日", 330, 459, 52, "birth")
    d.text((110, 590), "住址", font=F(40), fill=lab, anchor="lt")
    b1 = value("示例省示例市示例区", 330, 574, 52, "addr1")
    b2 = value("示例路 1 号 2 单元 301 室", 330, 648, 52, "addr2")
    regions["address"] = [min(b1[0], b2[0]) - 10, b1[1] - 10,
                          max(b1[2], b2[2]) + 10, b2[3] + 10]
    for k in ("addr1", "addr2"):
        regions.pop(k, None)
    d.text((110, 760), "公民身份号码", font=F(42), fill=lab, anchor="lt")
    value("1234 5678 9012 3456", 110, 830, 68, "idno")
    d.text((110, 985), "本图为虚构示例，仅用于功能演示（马赛克 / 打码）",
           font=F(34), fill=(120, 132, 150), anchor="lt")
    d.ellipse((1580, 880, 1740, 1040), outline=(200, 60, 60), width=8)
    d.text((1660, 960), "示例", font=F(44, True), fill=(200, 60, 60),
           anchor="mm")
    regions["avatar"] = [1450, 224, 1610, 384]
    regions["shoulder"] = [1380, 396, 1660, 552]
    im.save(path)
    with open(os.path.join(OUT, "id_regions.json"), "w", encoding="utf-8") as fh:
        json.dump({"image": os.path.basename(path), "size": [W, H],
                   "regions": regions}, fh, ensure_ascii=False, indent=1)


def make_chat(path):
    W, H = 1200, 1600
    im = Image.new("RGB", (W, H), (245, 247, 250))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 100), fill=(255, 255, 255))
    d.line((0, 100, W, 100), fill=(224, 228, 236), width=2)
    d.text((48, 50), "示例聊天 · 虚构", font=F(44, True), fill=(30, 40, 60),
           anchor="lm")
    d.text((W - 48, 50), "不含真实客户信息", font=F(28), fill=(140, 148, 162),
           anchor="rm")
    msgs = [(False, "在吗？这个尺寸能直接上传吗？"),
            (True, "可以，800×800 就是合规主图尺寸。"),
            (False, "我这张原图只有 640×640，能拉大吗？"),
            (True, "不建议强行拉伸，文字和 LOGO 会发虚，建议换高清原图。"),
            (False, "好的，那我重新拍一张。"),
            (True, "拍好发我，我帮你批量压到 1MB 以内。")]
    font = F(38)
    y = 160
    for mine, text in msgs:
        lines = _wrap(text, font, 720, d)
        th = len(lines) * 56
        bw = max(d.textlength(s, font=font) for s in lines) + 56
        bh = th + 44
        if mine:
            x0 = W - 60 - bw
            fill = (198, 222, 255)
        else:
            x0 = 60
            fill = (255, 255, 255)
        d.rounded_rectangle((x0, y, x0 + bw, y + bh), radius=26, fill=fill)
        ty = y + 22
        for s in lines:
            d.text((x0 + 28, ty), s, font=font, fill=(30, 40, 60), anchor="lt")
            ty += 56
        y += bh + 34
    d.text((W // 2, H - 60), "本对话为功能演示虚构内容", font=F(30),
           fill=(150, 156, 170), anchor="mm")
    im.save(path)


def main():
    for d in (PROD, GAL, BATCH, OUTD):
        if os.path.isdir(d):
            for n in os.listdir(d):
                fp = os.path.join(d, n)
                if os.path.isfile(fp):
                    os.remove(fp)
        os.makedirs(d, exist_ok=True)
    make = []
    prod_paths = []
    for i, item in enumerate(PRODUCTS, 1):
        prod_paths.append(make_product(i, item))
    print("[products] %d" % len(prod_paths))
    # gallery：商品图副本 + 海报/GIF/PDF/证件/聊天/OCR 样张
    for p in prod_paths:
        shutil.copyfile(p, os.path.join(GAL, os.path.basename(p)))
    make_poster(os.path.join(GAL, "a01-海报-6000x4000.jpg"))
    make_gif(os.path.join(GAL, "g01-示例动图-8帧.gif"))
    make_pdf(os.path.join(GAL, "d01-示例文档-3页.pdf"))
    make_id_card(os.path.join(GAL, "id01-假证件-打码示例.png"))
    make_chat(os.path.join(GAL, "chat01-假聊天截图.png"))
    ocr_src = os.path.join(HERE, "_site_demo", "ocr", "ocr_sample_cn.png")
    if os.path.exists(ocr_src):
        shutil.copyfile(ocr_src, os.path.join(GAL, "ocr01-文字提取示例.png"))
    else:
        print("[warn] OCR sample missing:", ocr_src)
    # batch：8 张商品 + 损坏 + 超大尺寸
    for p in prod_paths[:8]:
        shutil.copyfile(p, os.path.join(BATCH, os.path.basename(p)))
    with open(prod_paths[8], "rb") as fh:
        raw = fh.read()
    with open(os.path.join(BATCH, "损坏示例-截断.jpg"), "wb") as fh:
        fh.write(raw[:700])
    Image.new("1", (20000, 20000), 1).save(
        os.path.join(BATCH, "超大尺寸示例-20000x20000.png"))
    print("[done] products=%d gallery=%d batch=%d" % (
        len(os.listdir(PROD)), len(os.listdir(GAL)), len(os.listdir(BATCH))))
    for d in (PROD, GAL, BATCH):
        print("[dir] %s" % d)


if __name__ == "__main__":
    main()
