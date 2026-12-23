# -*- coding: utf-8 -*-
"""W50 冒烟：F8 补边不放大 / F2 精确尺寸 / U2 clamp / s4 放大提示 / F6 拉伸口径。"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw
import core, fit

TMP = tempfile.mkdtemp(prefix="w50smoke_")
ok = True

def ck(name, cond, detail=""):
    global ok
    print(("OK   " if cond else "FAIL ") + name + ("  ｜ " + detail if detail else ""))
    if not cond:
        ok = False

def make_tex(w, h, sq=None):
    """bg=浅灰，中心红方块（默认 45% 边长）。"""
    im = Image.new("RGB", (w, h), (230, 230, 230))
    d = ImageDraw.Draw(im)
    s = sq if sq else int(min(w, h) * 0.45)
    x, y = (w - s) // 2, (h - s) // 2
    d.rectangle([x, y, x + s - 1, y + s - 1], fill=(220, 20, 20))
    return im, s

def run(tag, src_im, tw, th, fit_mode, keep_ratio=True, target="jpeg",
        allow_enlarge=False, target_bytes=0, extra=None):
    sp = os.path.join(TMP, tag + "_src.png")
    src_im.save(sp)
    dp = os.path.join(TMP, tag + "_out." + ("jpg" if target == "jpeg" else target))
    if os.path.exists(dp):
        os.remove(dp)
    kw = dict(src=sp, dst=dp, target=target, quality=95, overwrite=True,
              target_width=tw, target_height=th, keep_ratio=keep_ratio,
              fit_mode=fit_mode, allow_enlarge=allow_enlarge)
    if target_bytes:
        kw["target_bytes"] = target_bytes
    if extra:
        kw.update(extra)
    r = core.run_job(job=core.JobSpec(**kw))
    out = Image.open(dp)
    return out, r

# 1) F8 edge 400×400→800×800：主体自然尺寸 267、输出精确 (800,800)
im, sq = make_tex(400, 400)
out, r = run("f8e", im, 800, 800, "edge")
px = out.load()
red = [(x, y) for y in range(out.size[1]) for x in range(out.size[0])
       if px[x, y][0] > 180 and px[x, y][1] < 80 and px[x, y][2] < 80]
bw = (max(x for x, y in red) - min(x for x, y in red) + 1) if red else 0
ck("F8 edge 主体保持自然尺寸", out.size == (800, 800) and abs(bw - sq) <= 3,
   "out=%s 主体宽=%d 源=%d msg=%r" % (out.size, bw, sq, r.message))

# 2) F8 blur / crop 同口径
im, sq = make_tex(400, 400)
out, r = run("f8b", im, 800, 800, "blur")
ck("F8 blur 主体保持自然尺寸", out.size == (800, 800), "out=%s msg=%r" % (out.size, r.message))
im, sq = make_tex(400, 400)
out, r = run("f8c", im, 800, 800, "crop")
px = out.load()
red = [(x, y) for y in range(out.size[1]) for x in range(out.size[0])
       if px[x, y][0] > 180 and px[x, y][1] < 80 and px[x, y][2] < 80]
bw = (max(x for x, y in red) - min(x for x, y in red) + 1) if red else 0
ck("F8 crop 走补边（主体不放大）", out.size == (800, 800) and abs(bw - sq) <= 3,
   "out=%s 主体宽=%d 源=%d" % (out.size, bw, sq))

# 3) F2 精确：1501×1500→1500×1500 / 742×708→1363×1502 / 1200×900→1500×1500
for (sw, sh, tw, th) in ((1501, 1500, 1500, 1500), (742, 708, 1363, 1502),
                         (1200, 900, 1500, 1500), (1001, 1000, 1000, 1000)):
    im, _ = make_tex(sw, sh)
    out, r = run("f2_%d" % tw, im, tw, th, "edge")
    ck("F2 精确 %dx%d→%dx%d" % (sw, sh, tw, th), out.size == (tw, th),
       "out=%s" % (out.size,))

# 4) F2-random 比例容差组
for (sw, sh, tw, th) in ((1200, 1201, 800, 800), (1000, 1010, 1000, 1000),
                         (2000, 2010, 2000, 2000)):
    im, _ = make_tex(sw, sh)
    out, r = run("tol_%d" % sw, im, tw, th, "edge")
    ck("容差组 %dx%d→%dx%d" % (sw, sh, tw, th), out.size == (tw, th),
       "out=%s" % (out.size,))

# 5) U2 clamp：非预设无适配不放大；allow_enlarge 放行
im, _ = make_tex(1200, 900)
out, r = run("u2", im, 2000, 2000, "", keep_ratio=True)
ck("U2 clamp 不放大", out.size == (1200, 900), "out=%s msg=%r" % (out.size, r.message))
im, _ = make_tex(1200, 900)
out, r = run("u2b", im, 2000, 2000, "", keep_ratio=True, allow_enlarge=True)
ck("U2 allow_enlarge 放行", out.size == (2000, 1500), "out=%s" % (out.size,))

# 6) s4 scale：等比放大 + target_bytes，message 必须含「放大」
im, _ = make_tex(1000, 1000)
out, r = run("s4", im, 2000, 2000, "edge", target_bytes=10 * 1000 * 1000)
ck("s4 scale 输出 2000×2000 且 message 标放大",
   out.size == (2000, 2000) and "放大" in (r.message or ""),
   "out=%s msg=%r" % (out.size, r.message))

# 7) F6 拉伸口径：keep_ratio=False 必须标拉伸；keep_ratio=True 无适配不标
im, _ = make_tex(1200, 900)
out, r = run("f6n", im, 800, 800, "", keep_ratio=False)
ck("F6 keep_ratio=False 拉伸+标「拉伸」",
   out.size == (800, 800) and "拉伸" in (r.message or ""),
   "out=%s msg=%r" % (out.size, r.message))
im, _ = make_tex(1200, 900)
out, r = run("f6y", im, 800, 800, "", keep_ratio=True)
ck("F6 keep_ratio=True 不标拉伸",
   out.size == (800, 600) and "拉伸" not in (r.message or ""),
   "out=%s msg=%r" % (out.size, r.message))

# 8) F1 等比适配 e2e：1200×900→800×800 edge，主体不裁
im, sq = make_tex(1200, 900, sq=600)
out, r = run("f1", im, 800, 800, "edge")
ck("F1 1200×900→800×800 edge 输出精确", out.size == (800, 800),
   "out=%s msg=%r" % (out.size, r.message))

# 9) F9/fit_size 自洽抽查（直调）
bad = []
for _ in range(30):
    import random
    rnd = random.Random(7)
    sw, sh = rnd.randint(200, 1500), rnd.randint(200, 1500)
    tw, th = rnd.randint(200, 1500), rnd.randint(200, 1500)
    if not fit.needs_fit(sw, sh, tw, th):
        continue
    for mode in ("edge", "blur", "crop"):
        a1 = fit.fit_size(sw, sh, tw, th, mode)
        a2 = fit.apply_fit(mode, make_tex(sw, sh)[0], tw, th).size
        if a1 != a2:
            bad.append("%s %dx%d→%dx%d fit_size=%s apply=%s" % (mode, sw, sh, tw, th, a1, a2))
ck("F9/fit_size自洽（30 组内）", not bad, "; ".join(bad[:5]))

print("\n" + ("ALL OK" if ok else "HAS FAIL"))
sys.exit(0 if ok else 1)
