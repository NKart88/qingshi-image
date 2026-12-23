# W134 rev5 探针：EditorPage 各属性页按钮「文字是否被截断」实测（只读，不改代码）
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(_HERE)))  # image-tool 项目根
sys.path.insert(0, _HERE)

from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402
from editor_ui import EditorPage  # noqa: E402
from design import theme_manager as tm  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
tm.apply(app, "light")
page = EditorPage()
page.resize(1180, 720)
page.show()
app.processEvents()

PAD = 12  # QPushButton padding: 0 @sp-6（12px）
print("props width =", page.props.width(), "height =", page.props.height())
bad = []
for idx in range(page.props.count()):
    page.props.setCurrentIndex(idx)
    app.processEvents()
    w = page.props.widget(idx)
    btns = [b for b in w.findChildren(QPushButton) if b.text()]
    print(f"--- page {idx} {w.__class__.__name__} buttons={len(btns)}")
    for b in btns:
        adv = b.fontMetrics().horizontalAdvance(b.text())
        need = adv + 2 * PAD + 2
        flag = "TRUNC" if b.width() < need else "ok"
        if flag == "TRUNC":
            bad.append((idx, b.text(), b.width(), need))
        print(f"    [{flag}] {b.text()!r} w={b.width()} minW={b.minimumWidth()} "
              f"adv={adv} need={need} x={b.x()} y={b.y()}")
print("TRUNCATED:", len(bad))
for item in bad:
    print("   ", item)
page.close()
