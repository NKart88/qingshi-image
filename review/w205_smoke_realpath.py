# -*- coding: utf-8 -*-
r"""W205 真实路径冒烟：开文件夹→翻5张→点缩略图→切编辑→调亮度→窄窗→Delete→还原。

全流程走产品代码真实路径（MediaWindow 打开/胶片条/切编辑/滑杆/删除确认），
仅把回收站调用替换成「移到临时回收目录」（temp 样张，不真删用户文件，不改产品代码）。
每步截图写入 review\w205_smoke\，日志 review\w205_smoke\w205_smoke.log。
用法：C:\Python314\python.exe -X utf8 review\w205_smoke_realpath.py
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox as _RealBox  # noqa: E402
import PySide6.QtWidgets as _QtW  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402
import viewer as V  # noqa: E402

OUT = os.path.join(HERE, "w205_smoke")
if os.path.isdir(OUT):
    shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT, exist_ok=True)
INI = os.path.join(OUT, "smoke_recent.ini")
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))

log_lines = []


def log(msg):
    print(msg)
    log_lines.append(str(msg))


def _pump(n=16):
    for _ in range(n):
        app.processEvents()


def shot(widget, name):
    p = os.path.join(OUT, name)
    img = widget.grab().toImage()
    img.save(p)
    ok = os.path.getsize(p) > 6000
    log("[shot] %s %dx%d %d bytes %s" % (
        name, img.width(), img.height(), os.path.getsize(p),
        "OK" if ok else "FAIL"))
    assert ok, "截图失败：%s" % name


class _FakeBox(_RealBox):
    asked = []

    @staticmethod
    def question(*a, **k):
        _FakeBox.asked.append(a[1] if len(a) > 1 else "")
        return _RealBox.StandardButton.Yes

    @staticmethod
    def warning(*a, **k):
        _FakeBox.asked.append(a[1] if len(a) > 1 else "")


tmp = tempfile.mkdtemp(prefix="qingshi_smoke_")
srcdir = os.path.join(tmp, "pics")
trash = os.path.join(tmp, "trash")
os.makedirs(srcdir)
os.makedirs(trash)
N = 8
files = []
for i in range(N):
    p = os.path.join(srcdir, "smoke_%02d.png" % (i + 1))
    im = Image.new("RGB", (640, 420), (50 + i * 20, 120, 180 + i * 6))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 150, 36), fill=(20, 20, 20))
    d.text((8, 10), "SMOKE #%02d" % (i + 1), fill=(255, 255, 255))
    im.save(p)
    files.append(p)

trashed = []
orig_recycle_v = V.recycle_path
orig_recycle_e = EU.recycle_path
orig_qbox_e = EU.QMessageBox
orig_qbox_qt = _QtW.QMessageBox
mw = None
try:
    def fake_recycle(path):
        """临时样张的‘回收站’：移到 trash/，返回 True（不真删，可还原）。"""
        trashed.append(path)
        shutil.move(path, os.path.join(trash, os.path.basename(path)))
        return True

    V.recycle_path = fake_recycle
    EU.recycle_path = fake_recycle
    EU.QMessageBox = _FakeBox
    _QtW.QMessageBox = _FakeBox

    assert tm.apply(app, "light"), "主题应用失败"
    mw = EU.MediaWindow()
    mw._geom_clamped = True
    mw.resize(1280, 860)
    mw.show()
    _pump(18)

    # 1) 开文件夹（打开其中一张，胶片条载入整个目录）
    assert mw.open(files[0]), "打开首图失败"
    assert mw.wait_loaded(60000), "首图加载超时"
    assert mw.viewer.strip.set_directory(files[0]) == N, "文件夹载入数量不符"
    _pump(16)
    QTest.qWait(120)
    strip = mw.viewer.strip
    assert len(strip._labels) == N, "胶片条格子数不符"
    shot(mw, "01-开文件夹.png")
    log("[1] 开文件夹 OK  %d 张" % N)

    # 2) 键盘翻 5 张（→ ×5）
    for step in range(1, 6):
        QTest.keyClick(mw.viewer, Qt.Key.Key_Right)
        assert mw.wait_loaded(60000), "翻页超时 %d" % step
        _pump(12)
        QTest.qWait(80)
        assert os.path.abspath(mw.path) == os.path.abspath(files[step]), \
            ("翻第 %d 张失败" % step, mw.path)
        assert strip.current_index == step, \
            ("翻第 %d 张索引不同步" % step, strip.current_index)
        shot(mw, "02-翻%d张.png" % step)
    log("[2] 键盘翻 5 张 OK（索引/主图同步）")

    # 3) 点缩略图（第 3 张，索引 2）
    QTest.mouseClick(strip._labels[2], Qt.MouseButton.LeftButton)
    assert mw.wait_loaded(60000), "点缩略图打开超时"
    _pump(14)
    QTest.qWait(100)
    assert strip.current_index == 2, strip.current_index
    assert os.path.abspath(mw.viewer.path) == os.path.abspath(files[2])
    shot(mw, "03-点缩略图第3张.png")
    log("[3] 点缩略图 OK（当前图 smoke_03.png）")

    # 4) 切到编辑页（编辑的必须是当前图）
    mw.set_mode("edit")
    _pump(14)
    QTest.qWait(120)
    assert mw._mode == "edit", "未进入编辑模式"
    ed = mw.page.ed
    assert os.path.abspath(ed.path) == os.path.abspath(files[2]), \
        ("编辑页不是当前图", ed.path)
    shot(mw, "04-切编辑.png")
    log("[4] 切编辑 OK（当前图一致）")

    # 5) 调亮度（真实修正滑杆 → 应产生脏标记/渲染变化）
    sl = mw.page.adj_sliders.get("brightness")
    assert sl is not None, "找不到亮度滑杆"
    sl.setValue(38)
    _pump(14)
    QTest.qWait(120)
    assert sl.value() == 38, sl.value()
    shot(mw, "05-调亮度.png")
    log("[5] 调亮度 OK  brightness=38")

    # 6) 窄窗 746：数值列不得越界
    mw.resize(746, 820)
    _pump(16)
    QTest.qWait(100)
    assert mw.width() == 746, ("窄窗宽度未生效", mw.width())
    mw.page.tools.setCurrentRow(2)          # 调色面板
    _pump(10)
    from PySide6.QtWidgets import QLabel
    nums = [w for w in mw.page.props.widget(2).findChildren(QLabel)
            if w.objectName() == "sliderValue"]
    assert nums, "找不到调色数值列"
    for lbl in nums:
        br = lbl.mapTo(mw, lbl.rect().bottomRight())
        assert br.x() <= mw.width(), \
            ("数值列越界", lbl.text(), br.x(), mw.width())
    shot(mw, "06-窄窗746.png")
    log("[6] 窄窗 746 OK（%d 个数值列均在界内）" % len(nums))

    # 7) 编辑页 Delete → 回收站确认（FakeBox 自动 Yes）→ 跳下一张
    before = mw.page.ed.path
    QTest.keyClick(mw, Qt.Key.Key_Delete)
    for _ in range(80):
        _pump(4)
        QTest.qWait(30)
        if mw.page.ed.path and \
                os.path.abspath(mw.page.ed.path) != os.path.abspath(before):
            break
    assert not os.path.exists(before), ("原文件应已移入回收站", before)
    assert os.path.exists(os.path.join(trash, os.path.basename(before))), \
        "文件应在临时回收目录"
    _pump(20)
    assert os.path.abspath(mw.page.ed.path) == os.path.abspath(files[3]), \
        ("删除后应跳下一张 smoke_04", mw.page.ed.path)
    shot(mw, "07-Delete后.png")
    log("[7] Delete→回收站 OK（smoke_03 已入临时回收目录，当前 %s）"
        % os.path.basename(mw.page.ed.path))

    # 8) 还原（模拟从回收站恢复）：把文件放回并让查看器重新载入
    back = trashed[0]
    shutil.move(os.path.join(trash, os.path.basename(back)), back)
    assert os.path.exists(back), "还原失败"
    assert mw.open(back), "还原后重新打开失败"
    assert mw.wait_loaded(60000)
    assert mw.viewer.strip.set_directory(back) == N, "还原后目录应重新含 8 张"
    _pump(16)
    QTest.qWait(100)
    assert os.path.abspath(mw.viewer.path) == os.path.abspath(back), mw.viewer.path
    mw.set_mode("view")
    _pump(14)
    shot(mw, "08-还原后.png")
    log("[8] 还原 OK（文件回到原目录，查看器可重新打开）")

    log("W205 SMOKE PASS 8/8")
finally:
    V.recycle_path = orig_recycle_v
    EU.recycle_path = orig_recycle_e
    EU.QMessageBox = orig_qbox_e
    _QtW.QMessageBox = orig_qbox_qt
    if mw is not None:
        try:
            mw.close()
        except Exception:
            pass
        _pump(10)
    try:
        with open(os.path.join(OUT, "w205_smoke.log"), "w",
                  encoding="utf-8") as f:
            f.write("\n".join(log_lines) + "\n")
    except OSError:
        pass
    shutil.rmtree(tmp, ignore_errors=True)
