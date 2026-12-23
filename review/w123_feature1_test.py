#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""W123-① 回归测试：记住上次设置 + 「我的」命名预设。

用法：
    python review\\w123_feature1_test.py --out review\\w123_feature1_result.txt

设计要点：
- 用临时 ini 文件当 QSettings 容器，不碰本机注册表（等价于 NKART_NO_SETTINGS
  的隔离目的，但本测试要验证「记住/不记住」的行为，必须有真实存储）。
- QInputDialog / QMessageBox 全部打桩，测的是业务逻辑不是弹窗。
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NKART_NO_SETTINGS"] = "1"      # 关掉 app 自己的注册表写入

from PySide6.QtCore import QSettings                     # noqa: E402
from PySide6.QtWidgets import (QApplication, QInputDialog,  # noqa: E402
                               QMessageBox)

import app as appmod                                    # noqa: E402

FAILS: list[str] = []
NOTES: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"  PASS  {name}" + (f"  ({detail})" if detail else ""))
    else:
        print(f"  FAIL  {name}  {detail}")
        FAILS.append(f"{name}: {detail}")


def make_window(settings: QSettings):
    win = appmod.MainWindow()
    win.settings = settings
    return win


def restore(win, settings: QSettings):
    """手动跑一次「恢复设置」。

    构造 MainWindow 时 NKART_NO_SETTINGS=1 会让 _restore_settings 直接返回
    （避免读本机注册表）；这里换成临时 ini 后再手动调一次。
    """
    win.settings = settings
    os.environ.pop("NKART_NO_SETTINGS", None)
    try:
        win._restore_settings()
    finally:
        os.environ["NKART_NO_SETTINGS"] = "1"


def save_settings(win):
    """手动跑一次「保存设置」（同 restore 的理由）。"""
    os.environ.pop("NKART_NO_SETTINGS", None)
    try:
        win._save_settings()
    finally:
        os.environ["NKART_NO_SETTINGS"] = "1"


def stub_dialogs(name_input: str = "我的预设", answer: bool = True):
    """把 QInputDialog / QMessageBox 打桩。"""
    QInputDialog.getText = staticmethod(
        lambda *a, **k: (name_input, True) if a[2:3] != ("",) else (name_input, True))
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
    QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)
    QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    app = QApplication.instance() or QApplication([])

    tmpdir = tempfile.mkdtemp(prefix="nkart_w123_f1_")
    ini = os.path.join(tmpdir, "settings.ini")

    # ---------------- T1 齿轮菜单存在 ----------------
    print("T1 齿轮菜单（设置入口）")
    st = QSettings(ini, QSettings.Format.IniFormat)
    win = make_window(st)
    check("齿轮按钮存在", getattr(win, "btn_gear", None) is not None)
    acts = win._gear_menu.actions()
    texts = [a.text() for a in acts if a.text()]
    check("菜单含「记住上次设置」", "记住上次设置" in texts, str(texts))
    check("菜单含「恢复默认设置」", "恢复默认设置" in texts, str(texts))
    rem = [a for a in acts if a.text() == "记住上次设置"]
    check("「记住上次设置」可勾选", bool(rem) and rem[0].isCheckable())
    check("「记住上次设置」默认开", bool(rem) and rem[0].isChecked())
    check("恢复默认设置不可勾选",
          all(not a.isCheckable() for a in acts if a.text() == "恢复默认设置"))

    # ---------------- T2 「我的 ▾」chip + 「+ 保存当前为预设」 ----------------
    print("T2 我的预设 chip + 保存按钮")
    check("「我的 ▾」chip 存在", getattr(win, "btn_my_presets", None) is not None)
    check("chip 文本是「我的 ▾」",
          win.btn_my_presets.text() == "我的 ▾", win.btn_my_presets.text())
    check("「+ 保存当前为预设」按钮存在",
          getattr(win, "btn_save_my_preset", None) is not None)
    check("预设行里 chip 与按钮都在预设卡内",
          win.btn_my_presets.parentWidget() is not None)

    # ---------------- T3 保存 / 套用 ----------------
    print("T3 保存命名预设 + 套用")
    stub_dialogs("压测档")
    win.spin_quality.setValue(66)
    win.chk_target_size.setChecked(True)
    win.spin_target_mb.setValue(3.5)
    win._save_my_preset()
    data = win._my_presets()
    check("预设已落盘", "压测档" in data, str(list(data.keys())))
    p = data.get("压测档", {})
    check("预设存了整套参数",
          p.get("quality") == 66 and p.get("target_on") is True
          and abs(float(p.get("target_mb", 0)) - 3.5) < 1e-6, str(p))
    menu_texts = [a.text() for a in win._my_presets_menu.actions() if a.text()]
    check("菜单里出现该预设", "压测档" in menu_texts, str(menu_texts))

    # 改乱界面 → 套回预设
    win.spin_quality.setValue(10)
    win.chk_target_size.setChecked(False)
    win.spin_target_mb.setValue(9.0)
    win._apply_my_preset("压测档")
    check("套用后质量还原", win.spin_quality.value() == 66,
          str(win.spin_quality.value()))
    check("套用后目标体积还原",
          win.chk_target_size.isChecked()
          and abs(win.spin_target_mb.value() - 3.5) < 1e-6,
          f"{win.chk_target_size.isChecked()} {win.spin_target_mb.value()}")

    # ---------------- T4 重命名 / 覆盖 / 删除 ----------------
    print("T4 重命名 / 覆盖 / 删除")
    stub_dialogs("压测档2")
    win._rename_my_preset("压测档")
    data = win._my_presets()
    check("重命名生效", "压测档2" in data and "压测档" not in data,
          str(list(data.keys())))
    win.spin_quality.setValue(88)
    win._overwrite_my_preset("压测档2")
    check("覆盖为当前设置",
          win._my_presets()["压测档2"].get("quality") == 88,
          str(win._my_presets()["压测档2"].get("quality")))
    win._delete_my_preset("压测档2")
    check("删除生效", "压测档2" not in win._my_presets(),
          str(list(win._my_presets().keys())))

    # ---------------- T5 记住/不记住 ----------------
    print("T5 记住上次设置 开/关")
    st2 = QSettings(ini, QSettings.Format.IniFormat)
    st2.setValue("quality", 55)
    st2.setValue("target_size_on", True)
    st2.setValue("target_mb", 2.0)
    st2.setValue("remember_last", True)
    st2.sync()
    win2 = appmod.MainWindow()
    restore(win2, st2)
    check("开：恢复上次的质量", win2.spin_quality.value() == 55,
          str(win2.spin_quality.value()))
    check("开：恢复目标体积", win2.chk_target_size.isChecked()
          and abs(win2.spin_target_mb.value() - 2.0) < 1e-6,
          f"{win2.chk_target_size.isChecked()} {win2.spin_target_mb.value()}")
    check("开：齿轮勾选态同步",
          win2.act_remember.isChecked())

    st3 = QSettings(ini, QSettings.Format.IniFormat)
    st3.setValue("quality", 55)
    st3.setValue("target_size_on", True)
    st3.setValue("remember_last", False)
    st3.sync()
    win3 = appmod.MainWindow()
    restore(win3, st3)
    check("关：不恢复上次质量（用默认 92）", win3.spin_quality.value() == 92,
          str(win3.spin_quality.value()))
    check("关：不恢复目标体积勾选", not win3.chk_target_size.isChecked())
    check("关：齿轮勾选态同步为未勾选", not win3.act_remember.isChecked())

    # 切开关 → 立即生效并落盘
    win3.act_remember.setChecked(True)
    check("切开关后 _remember_last 立即更新", win3._remember_last is True)
    save_settings(win3)          # 真实环境里由开关自己触发保存，这里补一次
    check("切开关后落盘 remember_last=True",
          st3.value("remember_last", False, bool) is True,
          str(st3.value("remember_last")))

    # ---------------- T6 恢复默认设置 ----------------
    print("T6 恢复默认设置")
    stub_dialogs("x")
    win2.spin_quality.setValue(33)
    win2.chk_target_size.setChecked(True)
    win2._reset_to_defaults()
    check("质量回默认 92", win2.spin_quality.value() == 92,
          str(win2.spin_quality.value()))
    check("目标体积勾选已清", not win2.chk_target_size.isChecked())
    check("已记住的质量被清掉",
          st2.value("quality", None) is None, str(st2.value("quality", None)))

    # ---------------- T7 保存到 ini 后能读回（真·记住） ----------------
    print("T7 保存→重启闭环")
    st4 = QSettings(ini, QSettings.Format.IniFormat)
    st4.setValue("remember_last", True)
    st4.sync()
    win4 = appmod.MainWindow()
    restore(win4, st4)
    win4.spin_quality.setValue(41)
    save_settings(win4)
    st5 = QSettings(ini, QSettings.Format.IniFormat)
    check("质量已写入 settings", int(st5.value("quality", 0)) == 41,
          str(st5.value("quality")))
    check("remember_last 已写入", bool(st5.value("remember_last", False)) is True)
    check("wizard_page 已写入", "wizard_page" in st5.allKeys(),
          str(st5.allKeys()))

    summary = (f"FAILS={len(FAILS)}\n" + ("\n".join(FAILS) if FAILS else "all green")
               + "\n")
    print(summary)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(summary)
            for n in NOTES:
                f.write(n + "\n")
    return 1 if FAILS else 0


if __name__ == "__main__":
    try:
        rc = main()
    except Exception:
        traceback.print_exc()
        rc = 2
    sys.exit(rc)
