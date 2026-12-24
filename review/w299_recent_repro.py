# -*- coding: utf-8 -*-
"""W299 最小复现：「最近打开」去重键/同名共存/重复开置顶/失效自动清（8278810 快照）。

疑点（界面设计转来）：#W290 修复后取证截图「最近打开」清理失效项后仍 3 条，
第 3 条与第 1 条同名不同图——疑似刷新去重错乱。
本脚本在 8278810 快照（w297_wtB）上断言实际行为=设计意图还是 bug。
"""
import os
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["NKART_NO_SETTINGS"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"

WT = r"C:\Users\82389\.dsh\bot\workspace\w297_wtB"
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

    # 复现素材：两条同名不同目录 + 一条其他
    d = tempfile.mkdtemp(prefix="w299_recent_")
    a_dir = os.path.join(d, "a"); b_dir = os.path.join(d, "b")
    os.makedirs(a_dir); os.makedirs(b_dir)
    p_a = os.path.join(a_dir, "图.png")
    p_b = os.path.join(b_dir, "图.png")   # 同名不同目录
    p_c = os.path.join(d, "其他.png")
    for p in (p_a, p_b, p_c):
        with open(p, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n")

    # editor_ui 主窗类名是 MediaWindow（非 MainWindow）——按方法名定位更稳
    cls = next((c for c in vars(EU).values()
                if isinstance(c, type) and "_recent_record" in vars(c)), None)
    check(cls is not None, f"定位含 _recent_record 的主窗类 -> {getattr(cls, '__name__', None)}")
    mw = cls()

    # 1) 同名不同目录 = 两条（按 path 去重的设计）
    mw._recent_record(p_a, "file")
    mw._recent_record(p_b, "file")
    items = mw._recent_load()
    check(len(items) == 2, f"同名不同目录应共存 2 条，实际 {len(items)}：{[i['path'] for i in items]}")
    check({i["path"] for i in items} == {os.path.abspath(p_a), os.path.abspath(p_b)},
          "两条应为 a/b 两个不同 path（同名共存=设计，非去重错乱）")

    # 2) 第三条 + 重复打开同一条 → 去重置顶（MRU）
    mw._recent_record(p_c, "file")
    mw._recent_record(p_a, "file")   # 重复打开 a
    items = mw._recent_load()
    check(len(items) == 3, f"重复打开后总数应仍 3（去重），实际 {len(items)}")
    check(items[0]["path"] == os.path.abspath(p_a), f"重复打开应置顶 a，实际首位={items[0]['path']}")

    # 3) 失效项自动清理（W290 _recent_load 读取即写回）
    os.remove(p_b)
    items = mw._recent_load()
    check(len(items) == 2, f"失效 b 应被自动清掉剩 2，实际 {len(items)}：{[i['path'] for i in items]}")
    check(all(i["path"] != os.path.abspath(p_b) for i in items), "b 不应残留")

    # 4) 空态展示上限 _RECENT_SHOW=3
    blk = mw._build_empty_recent()
    check(mw._RECENT_SHOW == 3 and mw._RECENT_MAX == 5,
          f"展示 3/存储 5 常量：{mw._RECENT_SHOW}/{mw._RECENT_MAX}")
    check(blk is not None, "有历史时应构建最近打开块")

    print("=" * 30)
    if fails:
        print(f"REPRO_RESULT=FAIL ({len(fails)})")
        return 1
    print("REPRO_RESULT=PASS 4/4（按 path 去重+同名共存+MRU 置顶+失效自动清）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
