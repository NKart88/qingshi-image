# -*- coding: utf-8 -*-
"""W271 瘦身刀口回归冒烟（offscreen；浅色/深色均走默认；不注入键鼠）：
1) cv2 来自 dist_143 包内 _internal（已无 opencv_videoio_ffmpeg510_64.dll）
2) 提取文字 RapidOCR 全链（模型/onnxruntime/cv2 预处理）
3) 主图体检 B 档 check_image(with_text=True)
4) 打印（_print_to → PDF 文件）
5) 打开文件夹（monkeypatch subprocess.Popen 防真弹 explorer）
6) 看图 PDF（viewer.open_pdf）
输出写 stdout；退出码 0=全过，1=有失败。
"""
import os
import sys
import tempfile
import subprocess

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["NKART_NO_SETTINGS"] = "1"

REPO = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
PKG = os.path.join(REPO, "dist_143", "QingshiImage", "_internal")
sys.path.insert(0, PKG)
sys.path.insert(0, REPO)

from PIL import Image, ImageDraw, ImageFont

tmp = tempfile.mkdtemp(prefix="w271_smoke_")
fails = []


def ck(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if extra else ""),
          flush=True)
    if not cond:
        fails.append(name)


# 1) cv2 来自包内
import cv2
cv2_file = os.path.abspath(cv2.__file__).replace("\\", "/")
ck("cv2 from pkg", cv2_file.startswith(PKG.replace("\\", "/")), cv2_file)
ff = os.path.join(PKG, "cv2", "opencv_videoio_ffmpeg510_64.dll")
ck("ffmpeg dll absent in pkg", not os.path.exists(ff))
ck("cv2 basic imencode", bool(cv2.imencode(".png", cv2.cvtColor(
    cv2.UMat(10, 10, cv2.CV_8UC3).get(), cv2.COLOR_BGR2GRAY))[0]))

# 2) 提取文字
png = os.path.join(tmp, "ocr_src.png")
im = Image.new("RGB", (640, 160), "white")
dr = ImageDraw.Draw(im)
font = None
for fp in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf",
           r"C:\Windows\Fonts\simsun.ttc"):
    if os.path.exists(fp):
        try:
            font = ImageFont.truetype(fp, 48)
            break
        except Exception:
            pass
dr.text((16, 40), "青石图片压缩 2026", font=font, fill="black")
im.save(png)

from viewer import _ocr_extract
txt = _ocr_extract(png)
ck("ocr extract nonempty", bool(txt.strip()), repr(txt[:80]))
ck("ocr extract has 2026", "2026" in txt, repr(txt[:80]))

# 3) 体检 B 档
import checker
res = checker.check_image(png, with_text=True, require_white=False)
tres = res.get("text") or {}
ck("health B check_text kind", tres.get("kind") == "text", tres.get("reason"))
ck("health B has verdict", bool(res.get("verdict")), res.get("reasons"))

# 4) 打印 → PDF 文件（用真实 viewer 实例）
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)
import viewer as V
v = V.ImageViewer()
v.resize(800, 600)
v.show()
app.processEvents()
okopen = v.open(png)
app.processEvents()
ck("viewer open png", bool(okopen))
v.wait_loaded(15000) if hasattr(v, "wait_loaded") else None
app.processEvents()

from PySide6.QtPrintSupport import QPrinter
out_pdf = os.path.join(tmp, "print_out.pdf")
printer = QPrinter(QPrinter.PrinterMode.HighResolution)
printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
printer.setOutputFileName(out_pdf)
try:
    v._print_to(printer)
    pr_ok = os.path.exists(out_pdf) and os.path.getsize(out_pdf) > 500
    pr_size = os.path.getsize(out_pdf) if os.path.exists(out_pdf) else 0
except Exception as exc:  # noqa: BLE001
    pr_ok = False
    pr_size = repr(exc)
ck("print_to pdf", pr_ok, pr_size)

# 5) 打开文件夹（monkeypatch，防真弹 explorer）
calls = []
real_popen = subprocess.Popen
subprocess.Popen = lambda *a, **k: calls.append(a)  # noqa: E731
try:
    v.path = png
    v._reveal_in_folder()
finally:
    subprocess.Popen = real_popen
ck("reveal in folder uses explorer /select",
   bool(calls) and "explorer" in str(calls[0][0]) and "/select" in str(calls[0][0]),
   calls[:1])

# 6) 看图 PDF
import core
pdf_src = os.path.join(tmp, "pdf_src.png")
Image.new("RGB", (320, 240), (40, 90, 160)).save(pdf_src)
make_pdf = os.path.join(tmp, "view_src.pdf")
core.images_to_pdf([pdf_src, pdf_src], make_pdf)
ck("make pdf", os.path.exists(make_pdf) and os.path.getsize(make_pdf) > 500)
pdf_ok = v.open_pdf(make_pdf)
app.processEvents()
ck("viewer open_pdf", bool(pdf_ok), getattr(v, "_pdf_doc", None) is not None)

print("SMOKE_CHAIN_FAILS=%d %s" % (len(fails), fails), flush=True)
print("SMOKE_CHAIN_DONE", flush=True)
sys.exit(1 if fails else 0)
