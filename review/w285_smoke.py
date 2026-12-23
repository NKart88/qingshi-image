# -*- coding: utf-8 -*-
"""W285 新包 PYZ 离屏冒烟 ×6（#W285 任务③）：4 项照旧 + 2 项文案实证。

载荷=dist_143\\QingshiImage\\QingshiImage.exe（b7222e2 重打包，exe sha
E74535716938545E924AB6CD61818D3A8A05C69BD09BF71F6DFF933E3C1C378C）包内字节码。
四项：OCR 提取 / 主图体检 B 档 / 看图开 PDF / 打印（同 review\\w280_smoke.py）。
两项文案实证（W277 口径）：
  A) viewer._aspect_text(691,1121) == "0.62（宽÷高·竖图）"（宽在前+方向）
  B) editor_ui.CROP_RATIOS / CROP_PAIR_RATIOS 成对 chip「裁剪 3:2」前缀
任一 FAIL → exit 1。日志：review\\w285_smoke.log
"""
import marshal
import os
import sys
import tempfile
import traceback
import types

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["NKART_NO_SETTINGS"] = "1"
os.environ["NKART_THEME"] = "dark"

REPO = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
EXE = os.path.join(REPO, "dist_143", "QingshiImage", "QingshiImage.exe")
OUT = os.path.join(REPO, "review", "w285_probe")
sys.path.insert(0, REPO)

from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader  # noqa: E402

arch = CArchiveReader(EXE)
keys = [k for k in arch.toc if "PYZ" in str(k).upper()]
data = arch.extract(keys[0])
if isinstance(data, tuple):
    data = data[-1]
pyz_path = os.path.join(tempfile.gettempdir(), "w285_smoke.pyz")
with open(pyz_path, "wb") as fh:
    fh.write(data)
pyz = ZlibArchiveReader(pyz_path)

DESIGN_MODS = ["design.tokens", "design.tokens_light", "design.theme_manager",
               "design.theme_switch", "design.interaction"]
MOD_ORDER = ["brand", "undo", "core", "fit", "presets", "batch_queue",
             "checker", "editor", "title_frame", "viewer", "editor_ui", "app"]


def mod_register_only(name, is_pkg=False):
    mod = types.ModuleType(name)
    mod.__package__ = name
    parts = name.split(".")
    if is_pkg:
        mod.__path__ = [os.path.join(REPO, *parts)]
    mod.__file__ = os.path.join(REPO, *parts, "__init__.py")
    sys.modules[name] = mod
    mod.__pkg_origin__ = "SHIM:" + name
    return mod


def load_module(name, is_pkg=False):
    if name == "app":
        raw = arch.extract("app")
    else:
        raw = pyz.extract(name)
    if isinstance(raw, tuple):
        raw = raw[-1]
    if isinstance(raw, (bytes, bytearray)):
        code = marshal.loads(bytes(raw))
    elif isinstance(raw, types.CodeType):
        code = raw
    else:
        return mod_register_only(name, is_pkg)
    mod = types.ModuleType(name)
    mod.__package__ = name.rpartition(".")[0]
    parts = name.split(".")
    if is_pkg:
        mod.__path__ = [os.path.join(REPO, *parts)]
    mod.__file__ = os.path.join(REPO, *parts[:-1], parts[-1] + ".py") if len(parts) > 1 \
        else os.path.join(REPO, parts[0] + ".py")
    sys.modules[name] = mod
    mod.__pkg_origin__ = ("CArchive:app" if name == "app" else "PYZ:" + name)
    exec(code, mod.__dict__)
    return mod


fails = []


def check(cond, msg):
    print(("ok  " if cond else "FAIL"), msg)
    if not cond:
        fails.append(msg)


def main():
    from PySide6.QtWidgets import QApplication
    _qapp = QApplication.instance() or QApplication(sys.argv)

    os.makedirs(OUT, exist_ok=True)
    load_module("design", is_pkg=True)
    for m in DESIGN_MODS:
        load_module(m)
    for m in MOD_ORDER:
        load_module(m)

    V = sys.modules["viewer"]
    CK = sys.modules["checker"]
    EU = sys.modules["editor_ui"]

    # ---- 1) OCR 提取 ----
    from PIL import Image, ImageDraw, ImageFont
    png = os.path.join(OUT, "ocr_src.png")
    im = Image.new("RGB", (420, 96), "white")
    dr = ImageDraw.Draw(im)
    font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 40)
    dr.text((12, 24), "青石图片压缩 2026", font=font, fill="black")
    im.save(png)
    try:
        t = V._ocr_extract(png)
        check(bool(t) and ("青石" in t or "2026" in t), f"[OCR] _ocr_extract -> {t!r}")
    except Exception:
        traceback.print_exc()
        check(False, "[OCR] raised")

    # ---- 2) 主图体检 B 档 ----
    try:
        r = CK.check_image(png, ratio="1:1", with_text=True, ocr=V._ocr_detect)
        check(r is not None, f"[B档] check_image -> verdict={r.get('verdict') if isinstance(r, dict) else r!r}")
    except Exception:
        traceback.print_exc()
        check(False, "[B档] raised")

    # ---- 3) 看图开 PDF ----
    try:
        from PySide6.QtCore import QSize, QUrl
        from PySide6.QtPdf import QPdfDocument
        pdf = os.path.join(OUT, "one_page.pdf")
        Image.new("RGB", (300, 200), "white").save(pdf)
        doc = QPdfDocument()
        try:
            doc.load(pdf)
        except TypeError:
            doc.load(QUrl.fromLocalFile(pdf))
        check(doc.pageCount() >= 1, f"[PDF] load pageCount={doc.pageCount()}")
        qimg = doc.render(0, QSize(200, 200))
        check(not qimg.isNull() and qimg.width() > 0,
              f"[PDF] render -> {qimg.width()}x{qimg.height()}")
    except Exception:
        traceback.print_exc()
        check(False, "[PDF] raised")

    # ---- 4) 打印（_print_to→PDF）----
    try:
        from PySide6.QtGui import QImage
        from PySide6.QtPrintSupport import QPrinter
        cls = next((c for c in vars(V).values()
                    if isinstance(c, type) and "_print_to" in vars(c)), None)
        qimg = QImage(200, 150, QImage.Format.Format_RGB32)
        qimg.fill(0xFFFFFF)
        shim = types.SimpleNamespace(
            canvas=types.SimpleNamespace(_transformed=lambda: qimg))
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        out_pdf = os.path.join(OUT, "print_out.pdf")
        printer.setOutputFileName(out_pdf)
        cls._print_to(shim, printer)
        sz = os.path.getsize(out_pdf) if os.path.exists(out_pdf) else 0
        check(sz > 500, f"[打印] {cls.__name__}._print_to -> print_out.pdf {sz}B")
    except Exception:
        traceback.print_exc()
        check(False, "[打印] raised")

    # ---- 5) 文案 A：信息面板比例口径「0.62（宽÷高·竖图）」----
    # 注意：_aspect_text 是 viewer.InfoPanel 的 @staticmethod（viewer.py:1290），
    # 不是模块级函数——首跑 getattr(V, "_aspect_text") 取错层导致 FAIL。
    try:
        panel = getattr(V, "InfoPanel", None)
        asp = getattr(panel, "_aspect_text", None)
        check(asp is not None, f"[文案A] viewer.InfoPanel._aspect_text 存在")
        if asp:
            check(asp(691, 1121) == "0.62（宽÷高·竖图）",
                  f"[文案A] _aspect_text(691,1121) -> {asp(691, 1121)!r}")
            check(asp(1121, 691) == "1.62（宽÷高·横图）",
                  f"[文案A] _aspect_text(1121,691) -> {asp(1121, 691)!r}")
            check(asp(100, 100) == "1.00（宽÷高·方图）",
                  f"[文案A] _aspect_text(100,100) -> {asp(100, 100)!r}")
    except Exception:
        traceback.print_exc()
        check(False, "[文案A] raised")

    # ---- 6) 文案 B：裁剪预设「裁剪」前缀（下拉+成对 chip「裁剪 3:2」）----
    try:
        ratios = getattr(EU, "CROP_RATIOS", None)
        pairs = getattr(EU, "CROP_PAIR_RATIOS", None)
        check(ratios is not None and pairs is not None,
              f"[文案B] CROP_RATIOS/CROP_PAIR_RATIOS 存在")
        if ratios and pairs:
            check(("裁剪 3:2", 3 / 2) in ratios,
                  f"[文案B] CROP_RATIOS 含 ('裁剪 3:2', 1.5)：{ratios}")
            check(("裁剪 3:2", 3 / 2) in pairs,
                  f"[文案B] CROP_PAIR_RATIOS 含 ('裁剪 3:2', 1.5)：{pairs}")
            bad = [n for n, _ in list(ratios) if n != "自由" and not n.startswith("裁剪")]
            check(not bad, f"[文案B] 下拉除「自由」全带「裁剪」前缀，例外={bad}")
            bad2 = [n for n, _ in pairs if not n.startswith("裁剪")]
            check(not bad2, f"[文案B] 成对 chip 全带「裁剪」前缀，例外={bad2}")
    except Exception:
        traceback.print_exc()
        check(False, "[文案B] raised")

    print("=" * 30)
    if fails:
        print(f"SMOKE_RESULT=FAIL ({len(fails)})")
        return 1
    print("SMOKE_RESULT=PASS 6/6")
    return 0


if __name__ == "__main__":
    sys.exit(main())
