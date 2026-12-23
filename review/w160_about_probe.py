import os, sys
sys.path.insert(0, r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool")
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
import brand
from design import theme_manager as tm
app = QApplication([])
fails=[]
for theme in ("light","dark"):
    assert tm.apply(app, theme)
    dlg = brand.about_dialog()
    texts=[w.text() for w in dlg.findChildren(QLabel)]
    # W187：邮箱/主页改为 QPushButton#aboutLink（不再是 QLabel 富文本）
    btn_texts=[w.text() for w in dlg.findChildren(QPushButton) if w.objectName()=="aboutLink"]
    joined=" ".join(texts + btn_texts)
    # W187：关于页品牌名只在 lockup 图内出现（不再有「轻识」文本行）；
    # 版本号进 aboutVer 胶囊，文案 v+VERSION
    for s in (brand.VERSION, brand.EMAIL, brand.URL):
        if s not in joined: fails.append(f"{theme}: 缺 {s!r}")
    ver=[w for w in dlg.findChildren(QLabel) if w.objectName()=="aboutVer"]
    if not ver or ver[0].text() != "v" + brand.VERSION:
        fails.append(f"{theme}: 版本胶囊缺失/文案错 {[w.text() for w in ver]!r}")
    if any("轻识" in t for t in texts):
        fails.append(f"{theme}: 品牌名中文文本残留（应只在 lockup 图内）")
    if "NK image" in joined or "NKart Image" in joined:
        fails.append(f"{theme}: 旧写法残留 {joined!r}")
    lock=[w for w in dlg.findChildren(QLabel) if w.objectName()=="aboutLockup"][0]
    if lock.pixmap() is None or lock.pixmap().isNull(): fails.append(f"{theme}: lockup 图未加载")
    else:
        print(f"{theme} lockup {lock.pixmap().width()}x{lock.pixmap().height()}")
        # 规范 §2.5 竖版高 160-200（等比 560x724 → 宽≈136）
        if not (160 <= lock.pixmap().height() <= 200):
            fails.append(f"{theme}: lockup 高 {lock.pixmap().height()} 不在 160-200")
print("texts:", " | ".join(t for t in texts if t))
print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)
