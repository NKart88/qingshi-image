# -*- coding: utf-8 -*-
"""W134 ⑤ 看图画质回归测试（旧实现判红 / 新实现绿）。

用户 15:37 反馈「只有 1:1 才清晰，其他软件无论什么比例都清晰」。
根因（实测）：
  1) 1.3.3 的 paint 预缩放缓存按**逻辑像素**算尺寸，忽略 devicePixelRatio，
     DPR>1 时缓存被再拉伸一次 → 必糊；
  2) DPR=1 时缓存用 QImage.scaled(bilinear) 预缩再 nearest 贴图，也比
     1.3.2 每帧 QPainter+SmoothPixmapTransform 从全分辨率直接缩更软
     （实测 lap 61.1 vs 69.3，-12%）。
修复（viewer.py `_ensure_paint_cache`/`paintEvent`）：按物理像素
`disp*scale*dpr` 生成缓存、一次性 QPainter 平滑缩放、左上角吸设备像素网格
后 1:1 贴图；1:1 及以上仍用原图对象本身（逐像素来自原图）。

本测试三路对比：
  - ref   : PIL LANCZOS 从原图缩到目标物理尺寸（质量参考线）
  - old_dir: 1.3.2 绘制路径（每帧从全分辨率平滑缩放，模拟）
  - old_cache: 1.3.3 旧缓存路径（逻辑像素 + QImage.scaled bilinear）
  - cur   : 当前实现
断言：cur >= old_dir*0.98（清晰度不低于旧版）、cur >= ref*0.93、
      旧缓存 < old_dir*0.98（旧实现判红，证明测试能抓住回归）；
      1:1 画布像素与源图逐像素相等（fit→1:1 切换后仍然相等）；
      DPR=1.5 子进程里 cur 同样不软于 old_dir。
运行：python review/w134_blur_test.py [--out result.txt]
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

OUT = []
FAILS = []


def log(msg=""):
    OUT.append(str(msg))
    print(msg)


def check(name, cond, detail=""):
    ok = bool(cond)
    log(("  PASS  " if ok else "  FAIL  ") + name + (("  (" + str(detail) + ")") if detail else ""))
    if not ok:
        FAILS.append(name)


def build_src(path, w=1600, h=1200):
    """高细节合成图：细线网格 + 小字号拉丁/中文 + 1px 棋盘块。"""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(im)
    # 细线网格（1px 线，最容易暴露缩放模糊）
    for y in range(0, h, 9):
        d.line([(0, y), (w, y)], fill=(30, 40, 60), width=1)
    for x in range(0, w, 13):
        d.line([(x, 0), (x, h)], fill=(70, 90, 110), width=1)
    # 1px 棋盘块
    for yy in range(20, 200, 40):
        for xx in range(20, 220, 40):
            d.rectangle([xx, yy, xx + 20, yy + 20], fill=(20, 20, 20))
    # 多字号文字
    font_paths = [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf",
                  r"C:\Windows\Fonts\arial.ttf"]
    fp = next((p for p in font_paths if os.path.exists(p)), None)
    y = 240
    for size in (12, 13, 14, 16, 18, 22, 28, 36):
        try:
            f = ImageFont.truetype(fp, size) if fp else ImageFont.load_default()
        except Exception:
            f = ImageFont.load_default()
        d.text((30, y), "Nkart 画质测试 文字边缘清晰度 %dpx ABCabc123" % size,
               font=f, fill=(10, 10, 10))
        y += size + 12
    # 细斜线（观察阶梯/糊边）
    for k in range(0, 300, 3):
        d.line([(900 + k, 200), (1000 + k, 500)], fill=(200, 60, 40), width=1)
    im.save(path, "PNG")


def lap_gx(arr):
    """arr: HxWx3 uint8 → (lap, gx)。越大越清晰。"""
    import numpy as np
    a = arr.astype(np.float32)
    g = a.mean(axis=2)
    lap = float(np.abs(4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1]
                       - g[1:-1, :-2] - g[1:-1, 2:]).mean())
    gx = float(np.abs(np.diff(g, axis=1)).mean())
    return lap, gx


def qimage_to_arr(qi):
    import numpy as np
    from PySide6.QtGui import QImage
    q = qi.convertToFormat(QImage.Format.Format_RGB888)
    w, h, bpl = q.width(), q.height(), q.bytesPerLine()
    b = np.frombuffer(q.constBits(), dtype=np.uint8, count=bpl * h).reshape(h, bpl)
    return b[:, :w * 3].reshape(h, w, 3).copy()


def render_widget(widget, w, h):
    widget.resize(w, h)
    widget.show()
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    for _ in range(3):
        app.processEvents()
    pm = widget.grab()
    return pm.toImage()


def _make_old_cache_canvas(V, src):
    """1.3.3 旧缓存路径（逻辑像素 + QImage.scaled bilinear）。"""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    class OldCacheCanvas(V.ImageCanvas):
        def _paint_cache_key(self):
            if self._image is None:
                return None
            return (self._rot, self._flip_h, self._flip_v,
                    round(float(self._scale), 6))

        def _ensure_paint_cache(self):
            key = self._paint_cache_key()
            if (self._paint_cache is not None and self._paint_src is self._image
                    and self._paint_key == key):
                return self._paint_cache
            img = self._transformed()
            if img is None:
                self._invalidate_paint_cache()
                return None
            disp = img.size()
            if self._scale >= 1.0:
                self._paint_cache = img
                self._paint_tw, self._paint_th = disp.width(), disp.height()
            else:
                tw = max(1, int(round(disp.width() * self._scale)))
                th = max(1, int(round(disp.height() * self._scale)))
                self._paint_cache = img.scaled(
                    tw, th, Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)
                self._paint_tw, self._paint_th = tw, th
            self._paint_src = self._image
            self._paint_key = key
            return self._paint_cache

    c = OldCacheCanvas()
    c.set_image(src)
    return c


def _make_old_direct_canvas(V, src):
    """1.3.2 绘制路径（每帧从全分辨率 SmoothPixmapTransform 直接缩放）。"""
    from PySide6.QtCore import QPoint, QRectF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter, QPen

    class OldDirectCanvas(V.ImageCanvas):
        def paintEvent(self, event):
            p = QPainter(self)
            p.fillRect(self.rect(), self._bg)
            img = self._transformed()
            if img is None:
                p.end()
                return
            disp = img.size()
            targw = disp.width() * self._scale
            targh = disp.height() * self._scale
            c = QPoint(self.width() // 2, self.height() // 2)
            target = QRectF(c.x() - targw / 2 + self._offset.x(),
                            c.y() - targh / 2 + self._offset.y(),
                            targw, targh)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,
                            self._scale < 1.0)
            p.drawImage(target, img)
            if self._scale >= 1.0:
                p.setPen(QPen(QColor(90, 100, 120), 1))
                p.drawRect(target)
            p.end()

    c = OldDirectCanvas()
    c.set_image(src)
    return c


def make_canvases(V, src):
    new = V.ImageCanvas()
    new.set_image(src)
    old_d = _make_old_direct_canvas(V, src)
    old_c = _make_old_cache_canvas(V, src)
    return new, old_d, old_c


def run_same_dpr(app):
    from PIL import Image
    V = __import__("viewer")
    import numpy as np
    tmp = tempfile.mkdtemp(prefix="w134_blur_")
    src_path = os.path.join(tmp, "blur_src.png")
    build_src(src_path)
    im = Image.open(src_path).convert("RGB")
    W, H = 1000, 750            # 1600x1200 → 0.625
    new, old_d, old_c = make_canvases(V, im)
    try:
        arrs = {}
        for name, c in (("cur", new), ("old_direct", old_d), ("old_cache", old_c)):
            c._scale = 0.625
            arrs[name] = qimage_to_arr(render_widget(c, W, H))
        # ref: PIL LANCZOS 到同一物理尺寸（DPR=1）
        ref = im.resize((W, H), Image.LANCZOS)
        arrs["ref"] = np.asarray(ref)
        log("[DPR=1] 1600x1200 → 画布 1000x750 (scale=0.625)")
        m = {}
        for k, a in arrs.items():
            lap, gx = lap_gx(a)
            m[k] = (lap, gx)
            log("  %-10s lap=%.2f gx=%.3f" % (k, lap, gx))
        cur_lap, oldd_lap = m["cur"][0], m["old_direct"][0]
        oldc_lap, ref_lap = m["old_cache"][0], m["ref"][0]
        check("新实现清晰度不低于 1.3.2 直接平滑绘制 (cur >= old*0.98)",
              cur_lap >= oldd_lap * 0.98,
              "cur=%.2f old=%.2f ratio=%.3f" % (cur_lap, oldd_lap, cur_lap / oldd_lap))
        check("新实现不软于 LANCZOS 参考线 0.93",
              cur_lap >= ref_lap * 0.93,
              "cur=%.2f ref=%.2f ratio=%.3f" % (cur_lap, ref_lap, cur_lap / ref_lap))
        check("旧缓存实现判红（lap 明显低于旧版直接绘制）",
              oldc_lap < oldd_lap * 0.98,
              "old_cache=%.2f old_direct=%.2f ratio=%.3f" % (oldc_lap, oldd_lap, oldc_lap / oldd_lap))
    finally:
        for c in (new, old_d, old_c):
            c.close()

    # ---- 1:1 逐像素来自原图（含 fit→1:1 切换后不残留低清缓存）----
    small = os.path.join(tmp, "small.png")
    rng = np.random.RandomState(1234)
    arr = rng.randint(0, 256, size=(136, 210, 3), dtype=np.uint8)
    Image.fromarray(arr, "RGB").save(small, "PNG")
    c = V.ImageCanvas()
    try:
        c.set_image(Image.fromarray(arr, "RGB"))
        c.resize(400, 300)
        c.show()
        for _ in range(3):
            app.processEvents()
        c.fit_window()
        for _ in range(3):
            app.processEvents()
        _ = render_widget(c, 400, 300)          # 先渲染低倍缓存
        c.actual_size()                          # 切回 1:1
        for _ in range(3):
            app.processEvents()
        got = qimage_to_arr(render_widget(c, 400, 300))
        off_x = (400 - 210) // 2
        off_y = (300 - 136) // 2
        sub = got[off_y + 1:off_y + 135, off_x + 1:off_x + 209]
        diff = int(np.abs(sub.astype(np.int32) - arr[1:-1, 1:-1].astype(np.int32)).max())
        check("1:1 画布输出与原图逐像素相等（fit→1:1 后）", diff == 0,
              "max_abs_diff=%d" % diff)
    finally:
        c.close()


def run_dpr_child():
    """子进程：QT_SCALE_FACTOR=1.5，比较物理像素上的清晰度。"""
    os.environ["QT_SCALE_FACTOR"] = "1.5"
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from PIL import Image
    import numpy as np
    V = __import__("viewer")
    tmp = tempfile.mkdtemp(prefix="w134_blur_dpr_")
    src_path = os.path.join(tmp, "blur_src.png")
    build_src(src_path)
    new, old_d, old_c = make_canvases(V, Image.open(src_path).convert("RGB"))
    W, H = 500, 400           # 1600x1200 → scale≈0.333（widget 逻辑尺寸）
    dpr = float(new.devicePixelRatioF())
    log("[DPR=%.1f] 1600x1200 → 画布逻辑 500x400" % dpr)
    try:
        got = {}
        for name, c in (("cur", new), ("old_direct", old_d), ("old_cache", old_c)):
            c._scale = W / 1600.0
            qi = render_widget(c, W, H)
            log("  %-10s grab=%dx%d dpr=%.2f" % (name, qi.width(), qi.height(),
                                                  qi.devicePixelRatio()))
            got[name] = qimage_to_arr(qi)       # 物理像素阵列
        # ref: LANCZOS 到物理尺寸
        ref = Image.open(src_path).convert("RGB").resize(
            (round(1600 * W / 1600.0 * dpr), round(1200 * W / 1600.0 * dpr)),
            Image.LANCZOS)
        got["ref"] = np.asarray(ref)
        m = {}
        for k, a in got.items():
            lap, gx = lap_gx(a)
            m[k] = lap
            log("  %-10s lap=%.2f gx=%.3f size=%dx%d" % (k, lap, gx, a.shape[1], a.shape[0]))
        check("DPR 下新实现不软于旧直接绘制 (cur >= old*0.98)",
              m["cur"] >= m["old_direct"] * 0.98,
              "cur=%.2f old=%.2f" % (m["cur"], m["old_direct"]))
        check("DPR 下旧缓存实现判红（被拉伸发糊）",
              m["old_cache"] < m["old_direct"] * 0.98,
              "old_cache=%.2f old=%.2f" % (m["old_cache"], m["old_direct"]))
    finally:
        for c in (new, old_d, old_c):
            c.close()
        app.quit()
    return 0 if not FAILS else 1


def main():
    out_path = None
    if "--out" in sys.argv:
        out_path = sys.argv[sys.argv.index("--out") + 1]
    if "--dpr-child" in sys.argv:
        rc = run_dpr_child()
        if out_path:
            with open(out_path, "w", encoding="utf-8") as f:
                f.write("\n".join(OUT) + "\n")
        sys.exit(rc)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    log("W134-⑤ 看图画质回归测试（旧实现判红 / 新实现绿）")
    run_same_dpr(app)
    # DPR=1.5 子进程（在同一解释器里设置 QT_SCALE_FACTOR 太晚，必须新进程）
    child_out = tempfile.mktemp(prefix="w134_dpr_", suffix=".txt")
    env = dict(os.environ)
    env["QT_SCALE_FACTOR"] = "1.5"
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONIOENCODING"] = "utf-8"
    r = subprocess.run([sys.executable, os.path.abspath(__file__), "--dpr-child",
                        "--out", child_out],
                       env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=300)
    if os.path.exists(child_out):
        for line in open(child_out, encoding="utf-8"):
            line = line.rstrip("\n")
            log(line)
            if "FAIL" in line:
                FAILS.append("child:" + line.strip())
    else:
        log("  FAIL  子进程无输出 rc=%r stderr=%s" % (r.returncode, r.stderr[-400:]))
        FAILS.append("child:no output")
    log("")
    log("结果：FAILS=%d %s" % (len(FAILS), "PASS" if not FAILS else "FAIL"))
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(OUT) + "\n")
    app.quit()
    sys.exit(0 if not FAILS else 1)


if __name__ == "__main__":
    main()
