"""W134 rev5 探针：旋转/翻转按钮截字 + 调色滑杆手柄观感（测量 + 截图基线）。

用法： QT_QPA_PLATFORM=offscreen python review\\w134_rev5_probe.py <out.png>
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NKART_NO_SETTINGS"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPoint, Qt            # noqa: E402
from PySide6.QtGui import QFontDatabase, QFont, QImage, QPainter, QColor  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QGroupBox  # noqa: E402

import editor_ui as EU                           # noqa: E402
from design import theme_manager as tm           # noqa: E402


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "w134_rev5_probe.png")
    app = QApplication.instance() or QApplication(sys.argv)
    for fn in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
        fp = os.path.join(r"C:\Windows\Fonts", fn)
        if os.path.exists(fp):
            QFontDatabase.addApplicationFont(fp)
    fams = set(QFontDatabase.families())
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "DengXian", "Segoe UI"):
        if name in fams:
            app.setFont(QFont(name))
            break
    tm.apply(app, "light")

    sample = os.path.join(HERE, "w133", "sample.png")
    mw = EU.MediaWindow(sample)
    mw.resize(1280, 860)
    mw.show()
    mw.set_mode("edit")
    page = mw.page
    page.tools.setCurrentRow(1)                  # 旋转 / 翻转
    app.processEvents()

    print("props width:", page.props.width(), "page width:", page.width())
    for b in page.findChildren(QPushButton):
        txt = b.text()
        if not txt:
            continue
        fm = b.fontMetrics()
        need = fm.horizontalAdvance(txt)
        print("BTN %-12r geom=%s hint=%s adv=%d avail=%d clip=%s"
              % (txt, (b.x(), b.y(), b.width(), b.height()),
                 (b.sizeHint().width(), b.sizeHint().height()),
                 need, b.width() - 2 * 12, need > b.width() - 2 * 12))
    for k, s in page.adj_sliders.items():
        print("SLIDER %-12s geom=%s hint=%s style=%r"
              % (k, (s.x(), s.y(), s.width(), s.height()),
                 (s.sizeHint().width(), s.sizeHint().height()), s.style().objectName()))

    # 抓旋转页 + 调色页
    imgs = []
    for row, nm in ((1, "rotate"), (2, "adjust")):
        page.tools.setCurrentRow(row)
        app.processEvents()
        full = QImage(page.width(), 560, QImage.Format.Format_ARGB32)
        full.fill(QColor("#f4f6f9"))
        p = QPainter(full)
        page.render(p, QPoint(0, 0))
        p.end()
        pw = page.props
        crop = full.copy(pw.x(), 0, pw.width(), 560)
        img = crop
        imgs.append((nm, img))
        img.save(os.path.join(HERE, "w134_rev5_%s.png" % nm))

    # 并排拼一张
    combo = QImage(2 * 250, 560, QImage.Format.Format_ARGB32)
    combo.fill(QColor("#f4f6f9"))
    p = QPainter(combo)
    for i, (nm, img) in enumerate(imgs):
        p.drawImage(i * 250, 0, img)
    p.end()
    combo.save(out)
    print("SAVED", out)


if __name__ == "__main__":
    main()
