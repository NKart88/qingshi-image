"""变换功能测试：裁剪 / 旋转 / 镜像 / 翻转。"""
import os, sys, tempfile, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

TMP = tempfile.mkdtemp(prefix="nkart_tf_")
SRC = os.path.join(TMP, "src.png")

def make_src(w=800, h=600):
    from PIL import Image
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = (x % 256, y % 256, (x + y) % 256)
    im.save(SRC)
    return SRC

def px_of(path, x, y):
    from PIL import Image
    with Image.open(path) as im:
        return im.convert("RGB").getpixel((x, y))

def size_of(path):
    from PIL import Image
    with Image.open(path) as im:
        return im.size

ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS  " if cond else "FAIL  ") + name + ("  " + str(extra) if extra else ""))
    if not cond:
        ok = False

make_src(800, 600)
T = "png"   # PNG 无损，便于逐像素比对

def run(dst, **kw):
    job = core.JobSpec(src=SRC, dst=os.path.join(TMP, dst), target=T, **kw)
    core.run_pillow(job)
    return job.dst

# --- 1) 裁剪 ---
d = run("crop.png", crop_left=100, crop_top=50, crop_right=100, crop_bottom=50)
check("裁剪尺寸 = 600×500", size_of(d) == (600, 500), size_of(d))
check("裁剪后左上像素 = 原(100,50)", px_of(d, 0, 0) == px_of(SRC, 100, 50),
      (px_of(d, 0, 0), px_of(SRC, 100, 50)))
check("裁剪后右下像素 = 原(699,549)", px_of(d, 599, 499) == px_of(SRC, 699, 549))

# --- 2) 旋转 90（顺时针）---
d = run("r90.png", rotate=90)
check("旋转90后尺寸 = 600×800", size_of(d) == (600, 800), size_of(d))
check("旋转90：右上角像素 = 原左上角", px_of(d, 599, 0) == px_of(SRC, 0, 0),
      (px_of(d, 599, 0), px_of(SRC, 0, 0)))
check("旋转90：左下角像素 = 原右下角", px_of(d, 0, 799) == px_of(SRC, 799, 599))

# --- 3) 旋转 180 ---
d = run("r180.png", rotate=180)
check("旋转180后尺寸不变", size_of(d) == (800, 600), size_of(d))
check("旋转180：右下像素 = 原左上", px_of(d, 799, 599) == px_of(SRC, 0, 0))

# --- 4) 旋转 270 ---
d = run("r270.png", rotate=270)
check("旋转270后尺寸 = 600×800", size_of(d) == (600, 800), size_of(d))
check("旋转270：左下像素 = 原左上", px_of(d, 0, 799) == px_of(SRC, 0, 0))

# --- 5) 水平镜像 ---
d = run("fh.png", flip_h=True)
check("水平镜像：左上像素 = 原右上", px_of(d, 0, 0) == px_of(SRC, 799, 0))
check("水平镜像：尺寸不变", size_of(d) == (800, 600))

# --- 6) 垂直镜像 ---
d = run("fv.png", flip_v=True)
check("垂直镜像：左上像素 = 原左下", px_of(d, 0, 0) == px_of(SRC, 0, 599))

# --- 7) 组合：裁剪+旋转+镜像 ---
d = run("combo.png", crop_left=100, crop_top=50, crop_right=100, crop_bottom=50,
        rotate=90, flip_h=True)
check("组合后尺寸 = 500×600", size_of(d) == (500, 600), size_of(d))

# --- 8) 变换 + max_edge 缩放 ---
d = run("sc.png", rotate=90, max_edge=300)
check("变换+最长边300 → 225×300", size_of(d) == (225, 300), size_of(d))
d = run("sc2.png", rotate=90, max_edge=400)
check("变换+最长边400 → 300×400", size_of(d) == (300, 400), size_of(d))

# --- 9) 非法裁剪抛 ValueError ---
try:
    job = core.JobSpec(src=SRC, dst=os.path.join(TMP, "bad.png"), target=T,
                       crop_left=700, crop_right=200)
    core.run_pillow(job)
    check("非法裁剪抛 ValueError", False, "没有抛异常")
except ValueError as e:
    check("非法裁剪抛 ValueError", True, str(e)[:46])

# --- 10) transform_size / has_transform / normalize_rotation ---
j = core.JobSpec(src=SRC, dst="x", target=T)
check("has_transform(无变换)=False", core.has_transform(j) is False)
check("transform_size 无变换", core.transform_size(800, 600, j) == (800, 600))
j2 = core.JobSpec(src=SRC, dst="x", target=T, rotate=90)
check("transform_size 旋转90", core.transform_size(800, 600, j2) == (600, 800))
j3 = core.JobSpec(src=SRC, dst="x", target=T, crop_left=100, crop_bottom=50)
check("transform_size 裁剪", core.transform_size(800, 600, j3) == (700, 550))
check("normalize_rotation(45)→90", core.normalize_rotation(45) == 90, core.normalize_rotation(45))
check("normalize_rotation(0)→0", core.normalize_rotation(0) == 0)
check("normalize_rotation(100)→90", core.normalize_rotation(100) == 90)
check("normalize_rotation(-90)→270", core.normalize_rotation(-90) == 270)
check("normalize_rotation(359)→0", core.normalize_rotation(359) == 0)

# --- 11) PDF 带变换（页尺寸应随旋转变化）---
dst_pdf = os.path.join(TMP, "t.pdf")
core.images_to_pdf([SRC], dst_pdf, page_size="auto", page_mode="fit",
                    rotate=90, crop_left=100, crop_top=50,
                    crop_right=100, crop_bottom=50)
check("PDF+变换 页数=1", core.pdf_page_count(dst_pdf) == 1)
check("PDF+变换 文件非空", os.path.getsize(dst_pdf) > 1000, os.path.getsize(dst_pdf))

# --- 12) PNG 保留透明度 ---
rgba = os.path.join(TMP, "a.png")
from PIL import Image
Image.new("RGBA", (100, 50), (255, 0, 0, 128)).save(rgba)
job = core.JobSpec(src=rgba, dst=os.path.join(TMP, "a2.png"), target="png", rotate=90)
core.run_pillow(job)
with Image.open(job.dst) as im:
    check("PNG 旋转后仍为 RGBA", im.mode == "RGBA", im.mode)
    check("PNG 旋转后尺寸 50×100", im.size == (50, 100), im.size)

# --- 13) 变换 + JPEG（不透明通道合成）---
job = core.JobSpec(src=rgba, dst=os.path.join(TMP, "a3.jpg"), target="jpeg",
                   rotate=90, background="#FFFFFF")
core.run_pillow(job)
with Image.open(job.dst) as im:
    check("JPEG 变换后模式 RGB", im.mode == "RGB", im.mode)

# --- 14) WebP 变换 ---
job = core.JobSpec(src=SRC, dst=os.path.join(TMP, "w.webp"), target="webp", rotate=180)
core.run_pillow(job)
check("WebP 旋转180 尺寸不变", size_of(job.dst) == (800, 600), size_of(job.dst))

shutil.rmtree(TMP, ignore_errors=True)
print("\nRESULT:", "ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
