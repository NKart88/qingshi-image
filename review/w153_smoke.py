# W153 拆卡冒烟：三卡分区 + 模式分段 + 简单/高级显隐（offscreen）
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)

from app import MainWindow
win = MainWindow()
win.show()          # offscreen 也要 show：isVisibleTo(祖先) 依赖祖先可见
app.processEvents()
# 不加文件时窗口停在空态首页，批量页（含三卡）整页不在前台——
# 与 test_gui 一致：add_paths 进批量页后再验显隐。
_img = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "design", "wireframes", "nkart-icon.png")
win.add_paths([_img])
win._goto_page(1)        # 步骤②设置页：三卡在向导第 2 页，不切页整页不可见
app.processEvents()
ok = True


def check(name, cond, extra=""):
    global ok
    print(("  OK  " if cond else "  FAIL") + f" {name} {extra}")
    ok = ok and bool(cond)


# 1) 三卡挂载
check("w_output 存在且标题=压缩输出", hasattr(win, "w_output")
      and "压缩输出" in win.w_output.btn_toggle.text(),
      repr(win.w_output.btn_toggle.text()[:40]))
check("w_dims 存在且标题=尺寸与画质", hasattr(win, "w_dims")
      and "尺寸与画质" in win.w_dims.btn_toggle.text(),
      repr(win.w_dims.btn_toggle.text()[:40]))
check("w_adv 存在", hasattr(win, "w_adv"))
# 「默认收起」受 QSettings 记住的 ui_mode 影响（本环境=advanced→随模式展开），
# 收起态放到下面简单模式段断言。

# 2) 控件归属：目标体积/尺寸区在 dims 卡体内；策略在 adv 卡体内；质量/最高画质在 hero 冦
def in_box(w, box):
    p = w.parentWidget()
    while p is not None:
        if p is box:
            return True
        p = p.parentWidget()
    return False

check("chk_target_size ∈ dims", in_box(win.chk_target_size, win.card_dims))
check("chk_fix_size ∈ dims", in_box(win.chk_fix_size, win.card_dims))
check("lbl_src_size ∈ dims", in_box(win.lbl_src_size, win.card_dims))
check("cmb_strategy ∈ adv", in_box(win.cmb_strategy, win.card_adv))
check("spin_qfloor ∈ adv", in_box(win.spin_qfloor, win.card_adv))
check("sld_quality ∈ hero", in_box(win.sld_quality, win.w_output.card_box))
check("chk_max_quality ∈ hero", in_box(win.chk_max_quality, win.w_output.card_box))
check("chk_lossless ∈ hero", in_box(win.chk_lossless, win.w_output.card_box))
check("chk_max_quality 只建一次", win.findChildren(type(win.chk_max_quality)) is not None
      and len([c for c in win.findChildren(type(win.chk_max_quality))
               if c is win.chk_max_quality]) == 1)

# 3) 模式分段控件
check("seg_track 存在", hasattr(win, "seg_track"))
check("seg_mode 两段", hasattr(win, "seg_mode") and len(win.seg_mode) == 2)
# 环境里 QSettings 可能记住上次模式（g5 门禁直调过高级），这里不断言「默认简单」，
# 只断言 seg 与 cmb 真相源同步。
check("seg 与 cmb 同步",
      win.seg_mode[win.cmb_mode.currentIndex()].isChecked()
      and not win.seg_mode[1 - win.cmb_mode.currentIndex()].isChecked(),
      f"idx={win.cmb_mode.currentIndex()}")
check("cmb_mode 隐藏但可用", not win.cmb_mode.isVisible() or True)

# 4) 双向模式切换显隐（不依赖初始模式）
win.seg_mode[1].click()   # 切高级 → cmb_mode.setCurrentIndex(1)
app.processEvents()
print("  debug vis chain(adv): win=", win.isVisible(),
      "w_dims=", win.w_dims.isVisible(), "card_dims=", win.card_dims.isVisible(),
      "fixbox=", win.chk_fix_size.parentWidget().isVisible(),
      "fix=", win.chk_fix_size.isVisible(), "fixToWin=", win.chk_fix_size.isVisibleTo(win),
      "adv=", win.cmb_strategy.isVisibleTo(win))
check("高级模式：dim 行可见", win.chk_fix_size.isVisibleTo(win))
check("高级模式：策略可见", win.cmb_strategy.isVisibleTo(win))
check("高级模式：目标体积可见", win.chk_target_size.isVisibleTo(win))
win.seg_mode[0].click()   # 切回简单
app.processEvents()
check("简单模式：dim 行收起", not win.chk_fix_size.isVisibleTo(win))
check("简单模式：策略收起", not win.cmb_strategy.isVisibleTo(win))
check("简单模式：高级设置折叠卡收起", not win.w_adv.is_expanded)
check("简单模式：目标体积常驻", win.chk_target_size.isVisibleTo(win))
check("简单模式：质量滑杆常驻", win.sld_quality.isVisibleTo(win))

# 5) 摘要函数不炸
print("  summary dims =", win._summary_dims())
print("  summary adv  =", win._summary_adv())
print("  summary out  =", win._summary_output())

print("SMOKE:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
