# -*- coding: utf-8 -*-
"""W303 ③抽验：dc38d6b normcase——大小写不同路径重开程序后「最近打开」不重复。

复用 review\w299_recent_repro.py 模式：两轮独立 MediaWindow 实例（模拟重开），
第一轮用两种大小写变体各开一次同一真实文件，第二轮读回应只有一条（normcase 去重）。
基线=8eba80d 快照（w311_wt）。断言 3 条；全绿=PASS。
"""
import os
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["NKART_NO_SETTINGS"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"

WT = r"C:\Users\82389\.dsh\bot\workspace\w311_wt"
sys.path.insert(0, WT)

fails = []


def check(cond, msg):
    print(("ok  " if cond else "FAIL"), msg)
    if not cond:
        fails.append(msg)


def main():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv)
    import editor_ui as EU
    cls = next((c for c in vars(EU).values()
                if isinstance(c, type) and "_recent_record" in vars(c)), None)
    check(cls is not None, f"定位主窗类 -> {getattr(cls, '__name__', None)}")

    d = tempfile.mkdtemp(prefix="w303_normcase_")
    sub = os.path.join(d, "SubDir")
    os.makedirs(sub)
    p = os.path.join(sub, "图.png")          # 原形
    p_upper = os.path.join(d, "SUBDIR", "图.png")  # 目录大小写变体
    with open(p, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n")

    # 第一轮：同一真实文件用两种大小写写法各 record 一次
    mw1 = cls()
    mw1._recent_record(p, "file")
    mw1._recent_record(p_upper, "file")     # 变体（Windows 同文件）
    items1 = mw1._recent_load()
    check(len(items1) == 1,
          f"变体应 normcase 去重只剩 1 条，实际 {len(items1)}：{[i['path'] for i in items1]}")

    # 第二轮：模拟重开程序（新实例读同一 ini），不重复
    mw2 = cls()
    items2 = mw2._recent_load()
    check(len(items2) == 1,
          f"重开后读回应 1 条不重复，实际 {len(items2)}：{[i['path'] for i in items2]}")

    # remove 用变体路径也应命中（normcase 比较）
    mw2._recent_remove(p_upper)
    items3 = mw2._recent_load()
    check(len(items3) == 0,
          f"remove 变体应命中清空，实际 {len(items3)}：{[i['path'] for i in items3]}")

    print("=" * 30)
    if fails:
        print(f"NORMCASE_RESULT=FAIL ({len(fails)})")
        return 1
    print("NORMCASE_RESULT=PASS 3/3（变体去重/重开不重复/remove 变体命中）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
