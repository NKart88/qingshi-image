# -*- coding: utf-8 -*-
"""
GUI 端到端测试（离屏模式）：验证队列、后台线程、进度与结果回填。
运行：python test_gui.py
"""
import os
import re
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# 不读写本机持久化设置：否则上一次运行（或 _shot.py 截图脚本）留在注册表里的
# 旋转/裁剪/画质下限会改变本次结果，用例变成「依赖运行历史」的随机测试。
os.environ.setdefault("NKART_NO_SETTINGS", "1")
# W92 双主题：接线后缺省主题变浅色（新用户缺省 light），而本套几何断言是按
# 「旧现实=深色」的基线写的——钉死深色保证 275/263 等历史数不因缺省漂移；
# 浅色是新几何基准，由 design/test_tokens.py 与 W92 新用例另行覆盖。
os.environ.setdefault("NKART_THEME", "dark")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QPoint, QTimer
from PySide6.QtWidgets import QApplication

import core
from app import MainWindow

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "_test_gui")


def make_src(name="a.png", size=(320, 240)):
    from PIL import Image
    os.makedirs(WORK, exist_ok=True)
    p = os.path.join(WORK, name)
    im = Image.new("RGB", size, (120, 60, 200))
    im.save(p)
    return p


def make_noisy_src(name="noise.png", size=(900, 700)):
    """生成高细节噪点图 —— 噪点极难压缩，能真正检验目标体积算法。"""
    import random
    from PIL import Image
    random.seed(42)
    w, h = size
    data = bytearray()
    for _ in range(w * h):
        data += bytes((random.randint(0, 255), random.randint(0, 255),
                       random.randint(0, 255)))
    os.makedirs(WORK, exist_ok=True)
    p = os.path.join(WORK, name)
    Image.frombytes("RGB", (w, h), bytes(data)).save(p)
    return p


def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()

    src = make_src()
    win.add_paths([src])
    assert len(win.rows) == 1, f"队列应有 1 项，实际 {len(win.rows)}"

    # 切到 JPEG + 质量 80 + 输出到测试目录
    idx = win.cmb_format.findData("jpeg")
    win.cmb_format.setCurrentIndex(idx)
    win.spin_quality.setValue(80)
    win.chk_same_dir.setChecked(False)
    win.ed_outdir.setText(WORK)

    win.start_all()
    assert win.active_workers, "没有启动后台任务"

    done = {"ok": False}

    def check():
        if win.active_workers:
            return
        done["ok"] = True
        timer.stop()
        row = win.rows[0]
        print("状态:", row.status)
        print("输出:", row.dst)
        print("大小:", row.src_size, "→", row.dst_size)
        print("提示:", row.message)
        print("总结:", win.stat_files.lbl_value.text(), "/",
              win.stat_saved.lbl_value.text())
        try:
            assert row.status == "完成", f"状态应为完成，实际 {row.status}（{row.message}）"
            assert row.dst_size > 0, "输出大小为 0"
            assert os.path.exists(row.dst), f"输出文件不存在：{row.dst}"
            print("GUI 端到端测试通过 ✔")
            done["ok"] = True
        except AssertionError as exc:
            print("GUI 测试失败:", exc)
            done["ok"] = False
        win.close()
        app.quit()

    timer = QTimer()
    timer.timeout.connect(check)
    timer.start(300)

    QTimer.singleShot(30000, lambda: (print("超时"), app.quit()))
    app.exec()

    if not done["ok"]:
        print("GUI 测试未完成")
        sys.exit(1)


def test_target_size():
    """GUI 端到端：勾选「压到指定大小」后，处理结果必须不超过目标体积。"""
    app = QApplication.instance() or QApplication(sys.argv)
    win = MainWindow()
    win.show()

    src = make_noisy_src()
    win.add_paths([src])

    target_mb = 0.1
    win.chk_target_size.setChecked(True)
    win.spin_target_mb.setValue(target_mb)
    idx = win.cmb_format.findData("jpeg")
    win.cmb_format.setCurrentIndex(idx)
    win.chk_same_dir.setChecked(False)
    win.ed_outdir.setText(WORK)

    # 【W50·A2：MB 一律 10^6（#W18 硬口径），与 app._target_bytes 同步】
    assert win._target_bytes() == int(round(target_mb * 1000 * 1000)), \
        f"目标字节数换算错误：{win._target_bytes()}"

    win.start_all()
    assert win.active_workers, "没有启动后台任务"

    done = {"ok": False}

    def check():
        if win.active_workers:
            return
        done["ok"] = True
        timer.stop()
        row = win.rows[0]
        budget = win._target_bytes()
        print("[目标体积] 状态:", row.status)
        print("[目标体积] 输出:", row.dst)
        print("[目标体积] 大小:", row.src_size, "→", row.dst_size,
              f"(目标 {budget})")
        print("[目标体积] 提示:", row.message)
        try:
            assert row.status == "完成", \
                f"状态应为完成，实际 {row.status}（{row.message}）"
            assert row.dst_size > 0, "输出大小为 0"
            assert os.path.exists(row.dst), f"输出文件不存在：{row.dst}"
            assert row.dst_size <= budget, \
                f"未达标：实际 {row.dst_size} > 目标 {budget}"
            print("目标体积 GUI 测试通过 ✔")
        except AssertionError as exc:
            print("目标体积 GUI 测试失败:", exc)
            done["ok"] = False
        win.close()

    timer = QTimer()
    timer.timeout.connect(check)
    timer.start(300)
    QTimer.singleShot(60000, lambda: (print("超时"), done.update(ok=False)))
    # 用事件循环跑完这一轮
    deadline = {"t": 0}

    def poll():
        deadline["t"] += 1
        if done["ok"] or deadline["t"] > 200:
            app.quit()

    pt = QTimer()
    pt.timeout.connect(poll)
    pt.start(300)
    app.exec()

    if not done["ok"]:
        print("目标体积 GUI 测试未完成")
        sys.exit(1)


def test_format_labels():
    """GUI：格式下拉框与队列表格都要带类型说明。"""
    app = QApplication.instance() or QApplication(sys.argv)
    win = MainWindow()
    win.show()

    print("[格式说明] 下拉框选项：")
    for i in range(win.cmb_format.count()):
        key = win.cmb_format.itemData(i)
        print(f"   {win.cmb_format.itemText(i):26s} key={key}")

    # 每个格式下拉项都应含括号说明
    for i in range(win.cmb_format.count()):
        key = win.cmb_format.itemData(i)
        text = win.cmb_format.itemText(i)
        desc = core.format_desc(key)
        assert desc, f"{key} 缺少类型说明"
        assert desc in text, f"{key} 下拉项未显示说明：{text}"

    # 队列表格：源格式列 + 目标格式列都要有说明
    src = make_src("label.png")
    win.add_paths([src])
    idx = win.cmb_format.findData("jpeg")
    win.cmb_format.setCurrentIndex(idx)
    win.chk_same_dir.setChecked(False)
    win.ed_outdir.setText(WORK)
    win.start_all()

    done = {"ok": False}

    def check():
        if win.active_workers:
            return
        done["ok"] = True
        timer.stop()
        try:
            assert win.table.columnCount() == 7, \
                f"表格列数应为 7，实际 {win.table.columnCount()}"
            headers = [win.table.horizontalHeaderItem(i).text()
                       for i in range(win.table.columnCount())]
            print("[格式说明] 表头:", headers)
            assert "源格式" in headers and "目标格式" in headers, \
                f"表头缺少格式列：{headers}"
            src_cell = win.table.item(0, 1).text()
            dst_cell = win.table.item(0, 2).text()
            print("[格式说明] 源格式列:", src_cell)
            print("[格式说明] 目标格式列:", dst_cell)
            assert "PNG" in src_cell and "无损" in src_cell, \
                f"源格式列缺少说明：{src_cell}"
            assert "JPEG" in dst_cell and "有损" in dst_cell, \
                f"目标格式列缺少说明：{dst_cell}"
            print("格式说明 GUI 测试通过 ✔")
            done["ok"] = True
        except AssertionError as exc:
            print("格式说明 GUI 测试失败:", exc)
            done["ok"] = False
        win.close()

    timer = QTimer()
    timer.timeout.connect(check)
    timer.start(300)
    QTimer.singleShot(60000, lambda: (print("超时"), done.update(ok=False)))
    deadline = {"t": 0}

    def poll():
        deadline["t"] += 1
        if done["ok"] or deadline["t"] > 200:
            app.quit()

    pt = QTimer()
    pt.timeout.connect(poll)
    pt.start(300)
    app.exec()

    if not done["ok"]:
        print("格式说明 GUI 测试未完成")
        sys.exit(1)


def test_target_dimensions():
    """GUI：指定输出分辨率 + 画质下限 —— 必须按指定尺寸输出，且画质不低于下限。"""
    app = QApplication.instance() or QApplication(sys.argv)
    win = MainWindow()
    win.show()

    src = make_noisy_src("dim.png", (1200, 900))
    win.add_paths([src])

    win.chk_target_size.setChecked(True)
    win.spin_target_mb.setValue(0.2)
    win.chk_fix_size.setChecked(True)
    win.spin_width.setValue(640)
    win.spin_height.setValue(480)
    win.spin_qfloor.setValue(75)
    si = win.cmb_strategy.findData("quality")
    win.cmb_strategy.setCurrentIndex(si)

    idx = win.cmb_format.findData("jpeg")
    win.cmb_format.setCurrentIndex(idx)
    win.chk_same_dir.setChecked(False)
    win.ed_outdir.setText(WORK)

    # UI 联动检查
    # W80：原「锁定长宽比例不能被指定输出分辨率拖着禁用」断言删→替——
    # 勾选框已随「尺寸与裁剪」删除，等价覆盖 = 计划层恒保持比例（core 默认）
    assert not hasattr(win, "chk_keep_ratio"), "锁比例勾选框应已随 W80 删除"
    assert core.JobSpec(src="a.png", dst="b.png", target="jpeg").keep_ratio is True, \
        "计划层 keep_ratio 应恒为 True"
    assert win.spin_width.isEnabled(), "宽度输入未启用"
    assert win.chk_max_quality.isEnabled(), "目标体积已开启时「最高画质」应可用"
    assert win.lbl_strategy_hint.text(), "策略说明为空"
    print("[指定尺寸] 策略说明:", win.lbl_strategy_hint.text())

    win.start_all()
    assert win.active_workers, "没有启动后台任务"

    done = {"ok": False, "ran": False}

    def check():
        if win.active_workers:
            return
        done["ran"] = True
        timer.stop()
        row = win.rows[0]
        budget = win._target_bytes()
        print("[指定尺寸] 状态:", row.status)
        print("[指定尺寸] 输出尺寸:", f"{row.width}x{row.height}")
        print("[指定尺寸] 大小:", row.dst_size, f"(目标 {budget})")
        print("[指定尺寸] 提示:", row.message)
        try:
            assert row.status == "完成", \
                f"状态应为完成，实际 {row.status}（{row.message}）"
            assert row.dst_size <= budget, \
                f"未达标：实际 {row.dst_size} > 目标 {budget}"
            # 640x480 等比于 1200x900 → 恰好 640x480
            assert (row.width, row.height) == (640, 480), \
                f"输出尺寸应为 640x480，实际 {row.width}x{row.height}"
            # 提示里可能还带「已改名 xxx.jpg，避免覆盖同名文件」后缀，
            # 用正则只取「质量」后面的数字（原来 split+rstrip 会被后缀带崩）
            mq = re.search(r"质量\s*(\d+)", row.message)
            assert mq, f"提示里找不到画质数字：{row.message}"
            q = int(mq.group(1))
            assert q >= 75, f"画质 {q} 低于下限 75"
            print("指定尺寸 GUI 测试通过 ✔")
            done["ok"] = True
        except AssertionError as exc:
            print("指定尺寸 GUI 测试失败:", exc)
            done["ok"] = False
        win.close()

    timer = QTimer()
    timer.timeout.connect(check)
    timer.start(300)
    QTimer.singleShot(90000, lambda: (print("超时"), done.update(ok=False), app.quit()))
    deadline = {"t": 0}

    def poll():
        deadline["t"] += 1
        if done["ran"] or deadline["t"] > 300:
            app.quit()

    pt = QTimer()
    pt.timeout.connect(poll)
    pt.start(300)
    app.exec()

    if not done["ran"]:
        print("指定尺寸 GUI 测试未完成（任务未结束）")
        sys.exit(1)
    if not done["ok"]:
        print("指定尺寸 GUI 测试失败")
        sys.exit(1)
    print("指定尺寸 GUI 测试通过 ✔")
    return True


def test_pdf_merge():
    """GUI：选 PDF 时多张图应合并成一个多页 PDF。"""
    app = QApplication.instance() or QApplication(sys.argv)
    win = MainWindow()
    win.show()

    srcs = [make_src("p1.png", (400, 300)),
            make_src("p2.png", (300, 400)),
            make_src("p3.png", (500, 500))]
    win.add_paths(srcs)
    assert len(win.rows) == 3, f"队列应有 3 项，实际 {len(win.rows)}"

    idx = win.cmb_format.findData("pdf")
    assert idx >= 0, "格式下拉框缺少 PDF"
    win.cmb_format.setCurrentIndex(idx)
    win.chk_same_dir.setChecked(False)
    win.ed_outdir.setText(WORK)

    # UI 联动检查
    assert win.gbox_pdf.isEnabled(), "PDF 页面设置面板未启用"
    assert win.lbl_pdf_hint.text(), "PDF 说明为空"
    print("[PDF] 说明:", win.lbl_pdf_hint.text())
    print("[PDF] 下拉项:",
          [win.cmb_format.itemText(i) for i in range(win.cmb_format.count())])

    win.start_all()
    assert win.active_workers, "没有启动后台任务"

    done = {"ok": False, "ran": False}

    def check():
        if win.active_workers:
            return
        done["ran"] = True
        timer.stop()
        row = win.rows[0]
        print("[PDF] 状态:", row.status)
        print("[PDF] 输出:", row.dst)
        print("[PDF] 大小:", row.src_size, "→", row.dst_size)
        print("[PDF] 提示:", row.message)
        print("[PDF] 总结:", win.stat_files.lbl_value.text(), "/",
              win.stat_saved.lbl_value.text())
        print("[PDF] 各行状态:", [r.status for r in win.rows])
        try:
            assert row.status == "完成", \
                f"状态应为完成，实际 {row.status}（{row.message}）"
            assert row.dst_size > 0, "输出大小为 0"
            assert os.path.exists(row.dst), f"输出文件不存在：{row.dst}"
            pages = core.pdf_page_count(row.dst)
            assert pages == 3, f"应为 3 页 PDF，实际 {pages} 页"
            assert all(r.status == "已并入 PDF" for r in win.rows[1:]), \
                f"其余行状态应为「已并入 PDF」：{[r.status for r in win.rows[1:]]}"
            print("PDF 合并 GUI 测试通过 ✔")
            done["ok"] = True
        except AssertionError as exc:
            print("PDF 合并 GUI 测试失败:", exc)
            done["ok"] = False
        win.close()

    timer = QTimer()
    timer.timeout.connect(check)
    timer.start(300)
    QTimer.singleShot(60000, lambda: (print("超时"), done.update(ok=False), app.quit()))
    deadline = {"t": 0}

    def poll():
        deadline["t"] += 1
        if done["ran"] or deadline["t"] > 200:
            app.quit()

    pt = QTimer()
    pt.timeout.connect(poll)
    pt.start(300)
    app.exec()

    if not done["ran"]:
        print("PDF 合并 GUI 测试未完成（任务未结束）")
        sys.exit(1)
    if not done["ok"]:
        print("PDF 合并 GUI 测试失败")
        sys.exit(1)
    print("PDF 合并 GUI 测试通过 ✔")
    return True


def test_transform():
    """W80 等价测试：变换 UI 已删除——控件不存在 + 计划层恒无变换/恒保持比例。

    原端到端用例（UI 设裁剪/旋转/镜像 → 断言 500×600）删→替：
    UI 断言换成「控件全部不存在」，行为等价换成 JobSpec 默认 + 无变换时
    原样输出 800×600（core 层变换能力由 test.py 保留覆盖，不在此重复）。
    """
    app = QApplication.instance() or QApplication(sys.argv)
    win = MainWindow()
    win.show()

    # a) UI 删除断言：原变换/尺寸裁剪相关控件与卡全部不存在
    for name in ("spin_crop_left", "spin_crop_top", "spin_crop_right",
                 "spin_crop_bottom", "chk_flip_h", "chk_flip_v",
                 "btn_reset_transform", "lbl_transform_hint", "w_transform",
                 "card_size_output", "chk_keep_ratio", "chk_resize",
                 "spin_edge", "ed_bg", "chk_overwrite", "crop_preview",
                 "_transform_options", "_update_transform_hint",
                 "_current_rotation", "_reset_transform"):
        assert not hasattr(win, name), f"{name} 应已随 W80 删除"

    # b) 计划层/core 等价：JobSpec 默认 = 恒保持比例、无变换、不覆盖、不限长边
    spec = core.JobSpec(src="a.png", dst="b.png", target="png")
    assert spec.keep_ratio is True, spec
    assert spec.rotate == 0 and not spec.flip_h and not spec.flip_v, spec
    assert spec.crop_left == spec.crop_top == 0, spec
    assert spec.crop_right == spec.crop_bottom == 0, spec
    assert spec.max_edge == 0 and spec.overwrite is False, spec

    src = make_src("tf.png", (800, 600))
    win.add_paths([src])
    assert len(win.rows) == 1, f"队列应有 1 项，实际 {len(win.rows)}"
    # 清历史产物：row.dst 停留在计划期路径、不随 core 自动改名更新（既有行为），
    # 不清会读到旧文件（此前该断言正是碰巧读到 12-12 的旧 500×600 才绿）
    for _n in os.listdir(WORK):
        if _n.startswith("tf_converted") and _n.endswith(".png"):
            try:
                os.remove(os.path.join(WORK, _n))
            except OSError:
                pass

    # 目标格式 PNG（无损，便于逐像素校验）
    idx = win.cmb_format.findData("png")
    win.cmb_format.setCurrentIndex(idx)
    win.chk_same_dir.setChecked(False)
    win.ed_outdir.setText(WORK)

    # 关闭「压到指定大小」与「指定输出分辨率」，输出即自然尺寸
    win.chk_target_size.setChecked(False)
    win.chk_fix_size.setChecked(False)
    win.spin_width.setValue(0)
    win.spin_height.setValue(0)

    win.start_all()
    assert win.active_workers, "没有启动后台任务"

    done = {"ok": False, "ran": False}

    def check():
        if win.active_workers:
            return
        done["ran"] = True
        timer.stop()
        row = win.rows[0]
        print("[变换] 状态:", row.status)
        print("[变换] 输出:", row.dst)
        print("[变换] 尺寸:", row.width, "×", row.height)
        try:
            assert row.status == "完成", f"状态应为完成，实际 {row.status}"
            from PIL import Image
            with Image.open(row.dst) as im:
                size = im.size
            print("[变换] 实际像素:", size)
            # W80 等价：无变换时应原样输出 800×600（core 层变换由 test.py 覆盖）
            assert size == (800, 600), f"无变换应原样 800×600，实际 {size}"
            print("变换 GUI 测试通过 ✔")
            done["ok"] = True
        except AssertionError as exc:
            print("变换 GUI 测试失败:", exc)
            done["ok"] = False
        win.close()

    timer = QTimer()
    timer.timeout.connect(check)
    timer.start(300)
    QTimer.singleShot(60000, lambda: (print("超时"), done.update(ok=False), app.quit()))
    deadline = {"t": 0}

    def poll():
        deadline["t"] += 1
        if done["ran"] or deadline["t"] > 200:
            app.quit()

    pt = QTimer()
    pt.timeout.connect(poll)
    pt.start(300)
    app.exec()

    if not done["ran"]:
        print("变换 GUI 测试未完成（任务未结束）")
        sys.exit(1)
    if not done["ok"]:
        print("变换 GUI 测试失败")
        sys.exit(1)
    print("变换 GUI 测试通过 ✔")
    return True


def test_viewer_gui():
    """看图模块 GUI（离屏）：打开 → 信息 → 缩放 → 胶片条切图 → 显示层旋转。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import viewer as V

    src = make_src("v.png", (400, 300))
    make_src("v2.png", (60, 60))
    make_src("v3.png", (60, 60))

    v = V.ImageViewer()
    v.show()
    v.resize(900, 700)
    try:
        assert v.open(src), "open() 返回 False"
        assert v.wait_loaded(), "异步打开超时"
        assert v.canvas.has_image(), "画布没有图像"
        txt = v.panel._lines.text()
        assert "400 × 300" in txt, f"信息面板应显示 400 × 300，实际：{txt!r}"

        before = v.canvas.scale
        v.zoom_in()
        assert v.canvas.scale > before, f"滚轮放大无效：{before} → {v.canvas.scale}"
        v.fit_window()
        assert abs(v.canvas.scale - before) < 1e-6, "适应窗口未回到初始缩放"

        p2 = v.next_frame()
        # W193：切图后胶片条会把同目录全部图片（_test_gui 实测 2110 张）送进 4 线程
        # 缩略图池；主线程 processEvents 要先把积压的 done 事件处理完才轮到
        # _OpenThread 的 loaded 事件（实测正常 ~5s，高负载时 >15s，即 4 次红灯
        # 「切图异步打开超时」的根因，断言在 581 行）。15s 默认上限过紧 → 60s。
        assert v.wait_loaded(60000), "切图异步打开超时"
        assert p2 and os.path.abspath(p2) != os.path.abspath(src), \
            f"胶片条应切到同目录下一张，实际 {p2}"
        txt2 = v.panel._lines.text()
        assert "60 × 60" in txt2, f"切图后信息面板应为 60 × 60，实际：{txt2!r}"

        # 显示层面旋转：显示宽高互换，且不改动文件本身
        s0 = v.canvas.image_size          # 属性（QSize），不是方法
        w0, h0 = s0.width(), s0.height()
        v.canvas.rotate_view(90)
        d1 = v.canvas.displayed_size
        assert (d1.width(), d1.height()) == (h0, w0), \
            f"旋转 90° 宽高应互换：{w0}x{h0} → {d1.width()}x{d1.height()}"
        assert (v.canvas.image_size.width(), v.canvas.image_size.height()) == (w0, h0), \
            "显示旋转不应改动原图尺寸"
        v.canvas.reset_view()
        d2 = v.canvas.displayed_size
        assert (d2.width(), d2.height()) == (w0, h0), "重置视图未恢复"

        print("[查看器] 打开/信息/缩放/胶片条/旋转 OK")
        print("[查看器] 文件:", os.path.basename(v.path))
        return True
    finally:
        v.close()


def test_editor_entry():
    """W6 入口接线：双击队列行 = 主入口打开「看图 / 编辑」；顶部按钮 = 第二入口。"""
    src = make_src("entry.png", (320, 240))
    app = QApplication.instance() or QApplication(sys.argv)
    w = MainWindow()
    w.show()
    w.resize(1200, 800)
    try:
        w.add_paths([src])
        assert len(w.rows) == 1, f"队列应有 1 项，实际 {len(w.rows)}"

        # W238/W241：批量页统一顶栏（返回看图 / 批量处理 / 主题胶囊 / 关于 / 窗控）
        assert w.btn_back.text() == "‹ 返回看图", w.btn_back.text()
        assert w.btn_detail.text() == "任务详情", w.btn_detail.text()

        # 主入口：双击队列行 → 打开编辑窗口（看图模式）
        w.table.selectRow(0)
        w.table.itemDoubleClicked.emit(w.table.item(0, 0))
        mw = w._media_win
        assert mw is not None and mw.isVisible(), "双击行未打开「看图 / 编辑」窗口"
        assert mw.stack.currentIndex() == 0, "双击打开应默认看图模式"
        assert mw.wait_loaded(), "看图页异步打开超时"
        assert mw.viewer.canvas.has_image(), "看图页没有加载图像"

        # 1.3.3-④：编辑页改成切到编辑时懒加载，先切过去再取 Editor
        mw.set_mode("edit")
        # 撤销栈跨模式保留（D1 硬约束）：编辑里做一步 → 切看图 → 切回编辑，栈还在
        ed = mw.page.ed
        ed.apply("crop", label="测试裁剪", left=10, top=10, right=100, bottom=100)
        depth0 = len(ed.stack.ops)
        assert depth0 >= 1, "编辑未入栈"
        mw.set_mode("view")
        assert mw.viewer.canvas.has_image(), "切回看图后图像丢失"
        mw.set_mode("edit")
        assert mw.page.canvas.image_size().width() > 0, "切回编辑后图像丢失"
        assert len(mw.page.ed.stack.ops) == depth0, "跨模式切换丢失撤销栈"
        assert mw.page.ed is ed, "跨模式切换换了 Editor 实例"

        # 第二入口：窗口已开 → 复用同一个窗口（不新建）
        w._open_from_header()
        assert w._media_win is mw, "第二入口应复用已打开的窗口"

        # 「任务详情」按钮：没选中行时不崩、给出提示
        w.table.clearSelection()
        w.table.setCurrentCell(-1, -1)
        w._show_selected_detail()
        assert "选中" in w.statusBar().currentMessage(), w.statusBar().currentMessage()

        # 文件不存在时走状态栏提示，不建窗口
        w.open_editor(os.path.join(WORK, "no_such_file.png"))
        assert "不存在" in w.statusBar().currentMessage(), w.statusBar().currentMessage()

        w.close()
        app.processEvents()
        assert w._media_win is None, "主窗口关闭后应回收编辑窗口"
        print("[入口] 双击主入口/第二入口/撤销栈跨模式/任务详情 OK")
        return True
    finally:
        try:
            w.close()
        except Exception:
            pass


def test_w14_preset_gui():
    """W14 GUI 级：预设填参 / 多平台文件名 / 暂停继续 / 放大弹窗。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import glob as _glob
    import app as app_mod

    real_box = app_mod.QMessageBox

    class _FakeBox:
        """替身弹窗：记录调用、按预设答案返回，避免 offscreen 下模态卡死。"""
        StandardButton = real_box.StandardButton
        calls = []
        _answer = real_box.StandardButton.Yes

        @classmethod
        def question(cls, *a, **k):
            cls.calls.append(("question", a[1] if len(a) > 1 else ""))
            return cls._answer

        @classmethod
        def warning(cls, *a, **k):
            cls.calls.append(("warning", a[1] if len(a) > 1 else ""))
            return cls.StandardButton.Ok

        information = warning
        critical = warning

    app_mod.QMessageBox = _FakeBox
    w = None
    try:
        w = MainWindow()
        srcs = [make_src("w14a.png", (400, 300)), make_src("w14b.png", (400, 300))]
        w.add_paths(srcs)
        assert len(w.rows) == 2, f"应有 2 行，实际 {len(w.rows)}"

        # ---- ① 预设填参：选预设 → 界面参数被接管 ----
        act1 = next((a for a in w.btn_platform.menu().actions()
                     if a.data() == "amazon_main_2000"), None)
        assert act1 is not None, "amazon_main_2000 动作缺失"
        act1.setChecked(True)
        w._on_platform_action("amazon_main_2000")
        assert w.spin_width.value() == 2000 and w.spin_height.value() == 2000, \
            f"宽高应为 2000×2000，实际 {w.spin_width.value()}×{w.spin_height.value()}"
        assert w.chk_fix_size.isChecked(), "预设未勾「指定输出分辨率」"
        assert w.cmb_format.currentData() == "jpeg", w.cmb_format.currentData()
        assert w.spin_target_mb.value() == 10, \
            f"目标体积应 10MB，实际 {w.spin_target_mb.value()}"
        print("[W14] 预设填参 OK")

        # ---- ② 第二个预设（多平台）：计数与提示 ----
        act2 = next((a for a in w.btn_platform.menu().actions()
                     if a.data() == "doudian_sq_1500"), None)
        assert act2 is not None, "doudian_sq_1500 动作缺失"
        act2.setChecked(True)
        w._on_platform_action("doudian_sq_1500")
        assert len(w._preset_keys) == 2, w._preset_keys
        assert "2 个预设" in w.lbl_platform_hint.text(), w.lbl_platform_hint.text()
        assert w.btn_platform.text().startswith("预设（2）"), w.btn_platform.text()
        print("[W14] 多选预设 OK")

        # ---- ③ 放大弹窗 + 暂停/继续（start_all 同步路径）----
        w.chk_retry.setChecked(False)
        w.start_all()
        # 400×300 < 1500/2000，必须弹「目标大于原图」；替身答「是」→ adapt
        assert any(t == "question" and title == "目标大于原图"
                   for t, title in _FakeBox.calls), _FakeBox.calls
        print("[W14] 放大弹窗 OK")
        # 弹窗后批次继续跑：暂停钮已启用，可暂停/继续
        assert w.btn_pause.isEnabled(), "开始后暂停钮应可用"
        w._toggle_pause()
        assert w.btn_pause.text() == "继续", w.btn_pause.text()
        assert w._queue.paused, "队列未进入暂停"
        w._toggle_pause()
        assert w.btn_pause.text() == "暂停", w.btn_pause.text()
        assert not w._queue.paused, "队列未恢复"
        print("[W14] 暂停/继续 OK")

        # ---- ④ 等批末 → 多平台文件名（原名_预设key.ext）----
        done = {"ok": False}

        def check():
            if w.active_workers or (w._queue is not None and w._queue.waiting_count):
                return
            timer.stop()
            try:
                missing = []
                for s in srcs:
                    stem = os.path.splitext(os.path.basename(s))[0]
                    # 【W69 A1】预设导出写用户选的输出目录（默认=原目录），
                    # 不再强制进「_输出\预设名」子树。
                    d = os.path.dirname(s)
                    for key in ("amazon_main_2000", "doudian_sq_1500"):
                        hit = _glob.glob(os.path.join(d, f"{stem}_{key}.*"))
                        if not hit:
                            missing.append(os.path.join(d, f"{stem}_{key}.*"))
                assert not missing, f"缺输出文件：{missing}"
                done["ok"] = True
                print("[W14] 多平台文件名 OK")
            except AssertionError as exc:
                print("W14 GUI 测试失败:", exc)
                done["ok"] = False
            w.close()
            app.quit()

        timer = QTimer()
        timer.timeout.connect(check)
        timer.start(300)
        # 【W89】手泵代替 app.exec()：前序测试遗留的
        # QTimer.singleShot(..., app.quit())（test_gui 各用例的超时地雷）
        # 会在本等待循环里提前把 exec 掐死——批次还没跑完就退出 → 误报
        # 「批次未在超时内完成」。processEvents 期间没有循环在跑，
        # app.quit() 是空操作；60s 上限改由墙钟兜底。
        import time as _time
        _deadline = _time.time() + 60
        while not done["ok"] and _time.time() < _deadline:
            app.processEvents()
            _time.sleep(0.02)
        timer.stop()
        assert done["ok"], "W14 批次未在超时内完成或文件名不符"
        print("[W14] GUI 端到端四项全部通过 ✔")
        return True
    finally:
        # 【W89】先关窗再还原真弹窗：closeEvent 对运行中批次会弹真
        # QMessageBox.question，offscreen 下无人应答 → 永久卡死并吞掉
        # 本函数的真实断言异常。保持替身期间关窗，失败能正常抛出。
        if w is not None:
            try:
                w.close()
            except Exception:
                pass
        app_mod.QMessageBox = real_box


def test_w210_presets_no_upscale_gui():
    """W207-W210 GUI 级：选高清预设（1440×1440）→ 800×800 源图触发
    「目标大于原图」→ 选「是」(adapt) → 产物仍 800×800（默认不放大红线）。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import glob as _glob
    import time as _time
    import app as app_mod
    from PIL import Image as _Image
    real_box = app_mod.QMessageBox

    class _FakeBox:
        StandardButton = real_box.StandardButton
        calls = []
        msgs = []

        @classmethod
        def question(cls, *a, **k):
            cls.calls.append(a[1] if len(a) > 1 else "")
            cls.msgs.append(a[2] if len(a) > 2 else "")
            return cls.StandardButton.Yes

        @classmethod
        def warning(cls, *a, **k):
            cls.calls.append(a[1] if len(a) > 1 else "")
            return cls.StandardButton.Ok

        information = warning
        critical = warning

    app_mod.QMessageBox = _FakeBox
    w = None
    try:
        w = MainWindow()
        # 菜单按平台分组、新 16 条可见
        labels = [a.text() for a in w.btn_platform.menu().actions()]
        for g in ("【淘宝】", "【天猫】", "【京东】", "【拼多多】",
                  "【快手小店】", "【小红书】"):
            assert g in labels, f"预设菜单缺分组 {g}：{labels}"
        src = make_src("w210_800.png", (800, 800))
        # 清掉上一轮同名产物，避免误判为本次生成
        for old in _glob.glob(os.path.join(os.path.dirname(src),
                                           "w210_800_converted.*")):
            try:
                os.remove(old)
            except OSError:
                pass
        w.add_paths([src])
        act = next((a for a in w.btn_platform.menu().actions()
                    if a.data() == "taobao_sq_1440"), None)
        assert act is not None, "taobao_sq_1440 不在预设菜单里"
        act.setChecked(True)
        w._on_platform_action("taobao_sq_1440")
        assert (w.spin_width.value(), w.spin_height.value()) == (1440, 1440), \
            f"预设未填参：{w.spin_width.value()}×{w.spin_height.value()}"
        w.chk_retry.setChecked(False)
        w.start_all()
        assert any("目标大于原图" in c for c in _FakeBox.calls), _FakeBox.calls
        assert any("文字和 LOGO 发虚" in m for m in _FakeBox.msgs), _FakeBox.msgs
        deadline = _time.time() + 60
        out = None
        while _time.time() < deadline:
            app.processEvents()
            _time.sleep(0.02)
            if w.active_workers or (w._queue is not None
                                    and w._queue.waiting_count):
                continue
            hit = _glob.glob(os.path.join(os.path.dirname(src),
                                          "w210_800_converted.*"))
            if hit:
                out = hit[0]
                break
        assert out, "未生成 taobao_sq_1440 产物"
        with _Image.open(out) as im:
            assert im.size == (800, 800), \
                f"800 源图跑 1440 预设应保持 800×800，实际 {im.size}"
        print("[W210] 预设菜单分组 + 800 源图不放大红线 OK")
        return True
    finally:
        if w is not None:
            try:
                w.close()
            except Exception:
                pass
        app_mod.QMessageBox = real_box


def test_w2_default_format():
    """W2 ③：默认目标格式＝JPEG；没动过格式时每张图按透明通道各自判断。

    动过格式（手选/预设/平台）后一律以下拉框为准，透明通道不再插手。
    """
    from PIL import Image
    os.makedirs(WORK, exist_ok=True)
    rgba = os.path.join(WORK, "w2_rgba.png")
    Image.new("RGBA", (32, 32), (255, 0, 0, 90)).save(rgba)
    rgbp = os.path.join(WORK, "w2_rgb.png")
    Image.new("RGB", (32, 32), (5, 6, 7)).save(rgbp)

    w = MainWindow()
    w.show()
    try:
        assert w.cmb_format.currentData() == "jpeg", \
            f"默认目标格式应为 JPEG，实际 {w.cmb_format.currentData()}"
        assert not w._format_touched, "初始不应被当成「动过格式」"
        w.add_paths([rgba, rgbp])
        tgts = [r.target for r in w.rows]
        assert tgts == ["png", "jpeg"], \
            f"混合队列应各按各的透明通道判，实际 {tgts}"
        # 动过格式：已入队行与后续判断统一下拉框值
        w.cmb_format.setCurrentIndex(w.cmb_format.findData("webp"))
        assert w._format_touched, "手选格式后应标记为动过"
        tgts2 = [r.target for r in w.rows]
        assert tgts2 == ["webp", "webp"], \
            f"动过格式后行目标应统一下拉框值，实际 {tgts2}"
        assert w._default_target_for(rgba) == "webp", \
            "动过格式后助手应返回下拉框值"
        # 另开一个未动过格式的窗口：助手按透明通道分支
        w2 = MainWindow()
        try:
            assert not w2._format_touched
            assert w2._default_target_for(rgba) == "png", "未动过：透明图应走 PNG"
            assert w2._default_target_for(rgbp) == "jpeg", "未动过：无透明应走 JPEG"
        finally:
            w2.close()
            w2.deleteLater()
    finally:
        w.close()
        w.deleteLater()
    print("[W2] 默认格式 / 透明通道逐张判定通过 ✔")


def test_w66_fix_suggestion():
    """W66：访问拒绝不再被误映射成「允许覆盖同名文件」。"""
    print("\n--- W66：_fix_suggestion 访问拒绝不误导 ---")
    w = MainWindow()
    try:
        # 目录权限 / 探测临时目录被拦：没有任何一键修复可做 → None
        for msg in (
            "RuntimeError: 无法在输出目录创建探测临时目录"
            "（C:\\Users\\x\\Downloads）：[WinError 5] 拒绝访问。",
            "[WinError 5] Access is denied",
            "PermissionError: [WinError 13] 拒绝访问。",
        ):
            got = w._fix_suggestion(msg)
            assert got is None, \
                f"访问拒绝不应给修复建议（会误导成允许覆盖）：{msg} → {got}"
        # W80：同名冲突的「允许覆盖」一键修复随覆盖勾选框删除；core 走
        # _claim_path 自动改名，该消息不再到达 GUI → 等价 = 返回 None
        got = w._fix_suggestion(
            "FileExistsError: 目标已存在：C:\\out\\a.png")
        assert got is None, \
            f"W80 覆盖修复已删，同名冲突不应再给建议：{got}"
        # 原有正确分支不受影响
        assert "WebP" in w._fix_suggestion("ffmpeg 找不到")[0]
        assert "无损" in w._fix_suggestion("无损模式失败")[0]
    finally:
        w.close()
        w.deleteLater()
    print("[W66] _fix_suggestion 分支通过 ✔")


def test_viewer_w77_layout():
    """W77 批1：看图复刻布局 —— 顶栏关闭钮 / 浮动控制条 / 左右切图钮 /
    滑块↔画布缩放同步 / 信息面板默认隐藏可切换 / ⋯菜单 / 另存为红线。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import tempfile
    import viewer as V

    src = make_src("w77.png", (400, 300))
    v = V.ImageViewer()
    v.show()
    v.resize(900, 700)
    try:
        assert v.open(src), "open() 失败"
        assert v.wait_loaded(), "异步打开超时"

        # B：InfoPanel 默认隐藏，「图片信息」钮切换
        assert v.panel.isHidden(), "信息面板应默认隐藏"
        assert not v.btn_info.isChecked(), "图片信息钮默认不选中"
        v.btn_info.click()
        assert not v.panel.isHidden(), "点图片信息应显示面板"
        v.btn_info.click()
        assert v.panel.isHidden(), "再点应隐藏面板"

        # B：底部控制条 + 画布左右切图钮齐
        for name in ("btn_prev", "btn_next", "btn_zoom_out", "btn_zoom_in",
                     "sld_zoom", "btn_fit", "btn_actual",
                     "btn_edge_prev", "btn_edge_next"):
            assert hasattr(v, name), f"控制条缺 {name}"
        # W229：看图态悬浮条四写文件钮（旋转↻/转格式/压缩/打印）收进 ⋯ 菜单
        for name in ("btn_rotate", "btn_convert", "btn_compress", "btn_print"):
            assert not hasattr(v, name), f"W229 后悬浮条不应再有 {name}"

        # 滑块 ↔ 画布 scale 双向同步
        want = V._scale_to_slider(v.canvas.scale)
        assert abs(v.sld_zoom.value() - want) <= 1, \
            f"打开后滑块应同步画布缩放：slider={v.sld_zoom.value()} want={want}"
        before = v.canvas.scale
        v.sld_zoom.setValue(1000)
        assert v.canvas.scale > before, \
            f"滑块拉满应放大：{before} → {v.canvas.scale}"
        v.zoom_in()
        want2 = V._scale_to_slider(v.canvas.scale)
        assert abs(v.sld_zoom.value() - want2) <= 1, \
            f"画布缩放应回写滑块：slider={v.sld_zoom.value()} want={want2}"

        # C：右下工具条三钮（W229：转格式/压缩/打印已收进 ⋯ 菜单）
        for name in ("btn_info", "btn_ocr", "btn_more"):
            assert hasattr(v, name), f"工具条缺 {name}"
        assert v.btn_ocr.isEnabled(), "有图时提取文字应可用（W159）"
        assert v.btn_info.isEnabled() and v.btn_more.isEnabled(), \
            "图片信息/⋯ 应可用"
        # W229：转格式/压缩/打印在 ⋯ 菜单里，有图时三项都可用
        assert v.act_convert.isEnabled() and v.act_compress.isEnabled() \
            and v.act_print.isEnabled(), \
            "有图时 ⋯ 菜单的转格式/压缩/打印应可用"

        # 批2：转格式子菜单四文本齐（转为 PDF/Word/Excel + 更多工具）
        ctexts = [a.text() for a in v.act_convert.menu().actions() if a.text()]
        for t in ("转为 PDF", "转为 Word", "转为 Excel", "更多工具"):
            assert t in ctexts, f"转格式菜单缺 {t}：{ctexts}"

        # 批2：_convert_run("docx") 真执行冒烟 —— 产物存在、document.xml
        # 在包内、源 sha 不变；用后清理，不污染源目录
        import hashlib
        import shutil
        import zipfile as _zf
        sha_before = hashlib.sha256(open(v.path, "rb").read()).hexdigest()
        out_dir = tempfile.mkdtemp(prefix="w77c_")
        try:
            dst_c = v._convert_run("docx")
            assert os.path.exists(dst_c), f"docx 产物应存在：{dst_c}"
            assert os.path.abspath(dst_c) != os.path.abspath(v.path), \
                "转格式不得覆盖源文件"
            with _zf.ZipFile(dst_c) as zf:
                names = zf.namelist()
                assert "word/document.xml" in names, \
                    f"docx 缺 word/document.xml：{names}"
            sha_after = hashlib.sha256(open(v.path, "rb").read()).hexdigest()
            assert sha_before == sha_after, "转格式不得改源文件"
            # 命名红线：产物已存在时应换 _converted 名（再跑一次）
            dst_c2 = v._convert_run("docx")
            assert os.path.abspath(dst_c2) != os.path.abspath(dst_c), \
                "已有产物时不得覆盖，应另起 _converted 名"
            assert os.path.exists(dst_c), "首个产物应完好"
        finally:
            shutil.rmtree(out_dir, ignore_errors=True)
            for f in os.listdir(os.path.dirname(v.path)):
                if f.startswith(os.path.splitext(os.path.basename(v.path))[0]) \
                        and f.endswith(".docx"):
                    try:
                        os.remove(os.path.join(os.path.dirname(v.path), f))
                    except OSError:
                        pass

        # ⋯ 菜单动作齐（参考图口径）；W229：转格式/压缩/打印收进 ⋯
        texts = [a.text() for a in v.btn_more.menu().actions() if a.text()]
        for t in ("左转 90°", "右转 90°", "水平翻转", "垂直翻转", "全屏",
                  "转格式", "压缩…", "打印…", "另存为…", "在文件夹中显示"):
            assert t in texts, f"⋯菜单缺 {t}：{texts}"

        # 另存为：写新文件；对「当前原图路径」改写 _converted（不覆盖原图）
        out_dir = tempfile.mkdtemp(prefix="w77_")
        dst = os.path.join(out_dir, "copy.png")
        got = v._save_as_to(dst)
        assert got and os.path.exists(got), "另存为应写出文件"
        got2 = v._save_as_to(v.path)
        assert got2 and os.path.abspath(got2) != os.path.abspath(v.path), \
            "另存为不得覆盖原图"
        assert "converted" in os.path.basename(got2), \
            f"同路径应改写 _converted：{got2}"
        assert os.path.exists(v.path), "原图应完好"

        # 左右切图钮可点不崩（同目录可能有多张图）
        v.btn_edge_prev.click()
        v.btn_edge_next.click()
        v.btn_prev.click()
        v.btn_next.click()
        assert v.canvas.has_image(), "切图后画布应仍有图像"

        # A：MediaWindow 顶栏 —— 关闭钮存在，看图/编辑切换保留
        from editor_ui import MediaWindow
        mw = MediaWindow()
        mw.show()
        try:
            assert hasattr(mw, "btn_close"), "顶栏缺关闭钮"
            assert hasattr(mw, "theme_switch"), "顶栏缺主题胶囊"
            assert not hasattr(mw, "btn_view") and not hasattr(mw, "btn_edit"), \
                "W238/W241：旧「看图|编辑」分段应已从顶栏移除"
            # W105②：无图启动默认空态页（_empty=index2），开图后才切看图页 index0
            assert mw.stack.currentIndex() == 2, \
                f"无图默认应停空态页，实际 index={mw.stack.currentIndex()}"
            assert mw.stack.currentWidget() is mw._empty, "空态页应可见"
            mw.btn_close.click()
            assert not mw.isVisible(), "关闭钮应关窗"
        finally:
            mw = None      # WA_DeleteOnClose：交给事件循环回收，勿再访问

        print("[W77] 批1 布局骨架 + 批2 转格式菜单/冒烟 OK")
        return True
    finally:
        v.close()


def test_viewer_w77_compress():
    """W77 批3 + W89：压缩弹窗 —— 智能建议 / 锁比例联动 / 目标 9MB 输出
    ≤ 预算 / 进度「压缩中…N%」上状态行 / 压缩中输入整体置灰 / 取消无残留 /
    成功态绿色「✓ 已成功从 X MB 压缩至 Y MB」+ 主钮「导出」（桩对话框落盘、
    源 sha 不变、默认名走 convert_output_path 红线）/ 导出前取消删临时不留
    半成品 / 看图页非模态提示接线。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import hashlib
    import math

    import numpy as np
    from PIL import Image
    from PySide6.QtCore import QTimer
    import viewer as V

    # >9MB 的噪点 PNG（噪点几乎不可压缩，稳压在 9MB 预算线之上）
    os.makedirs(WORK, exist_ok=True)
    src = os.path.join(WORK, "w77b3.png")
    rng = np.random.default_rng(42)
    arr = rng.integers(0, 256, (1600, 2400, 3), dtype=np.uint8)
    Image.fromarray(arr).save(src)
    src_mb = os.path.getsize(src) / 1e6
    assert src_mb > 9.0, f"测试源图应 >9MB，实际 {src_mb:.2f}MB"

    v = V.ImageViewer()
    v.show()
    try:
        assert v.open(src), "open() 失败"
        assert v.wait_loaded(), "异步打开超时"
        assert v.act_compress.isEnabled(), "有图时压缩应可用"

        # 压缩钮接线（W229：入口在 ⋯ 菜单）：exec 换成不阻塞桩，验证打开弹窗与「记住目标值」
        orig_exec = V.CompressDialog.exec
        V.CompressDialog.exec = lambda self: 1
        try:
            v.act_compress.trigger()
        finally:
            V.CompressDialog.exec = orig_exec
        assert getattr(v, "_compress_mb_cache", None), \
            "关弹窗后应记住当前目标值"

        w, h = 2400, 1600
        dlg = V.CompressDialog(src, w, h)

        # 智能建议：原图 50%、向下取整到 0.1MB、提示显示来源、tooltip
        want_sug = max(0.1, math.floor(src_mb * 0.5 * 10) / 10)
        assert abs(dlg.spin_mb.value() - want_sug) < 1e-6, \
            f"智能建议应为 {want_sug}，实际 {dlg.spin_mb.value()}"
        hint = dlg.lbl_hint.text()
        assert "原图" in hint and "建议" in hint, f"提示应显示来源：{hint}"
        assert "按原图自动建议" in dlg.btn_smart.toolTip(), "智能 tooltip 缺"
        # 用户手改后不会被自动覆盖（只有点智能才重算）
        dlg.spin_mb.setValue(7.7)
        assert abs(dlg.spin_mb.value() - 7.7) < 1e-6, "手改值不应被改回"

        # 分辨率：初始 = 原图；锁比例联动；解锁后各走各的
        assert (dlg.spin_w.value(), dlg.spin_h.value()) == (w, h), \
            "分辨率初始应为原图尺寸"
        dlg.spin_w.setValue(1200)
        assert dlg.spin_h.value() == 800, \
            f"锁比例时改宽应联动高：实际 {dlg.spin_h.value()}"
        dlg.btn_lock.setChecked(False)
        dlg.spin_w.setValue(600)
        assert dlg.spin_h.value() == 800, "解锁后高不应跟着变"
        dlg.btn_lock.setChecked(True)
        dlg.spin_w.setValue(w)
        assert dlg.spin_h.value() == h

        # 取消无残留 + 压缩中输入整体置灰（W89 参考图 A）：排两个 0ms 定时器，
        # 第一个抓运行中的禁用态快照，第二个点「取消」
        # （core 的探测/输出各点都检查取消，Cancelled 后清理 .part 与探测目录）
        dlg._progress_log.clear()
        snap = set(os.listdir(os.path.dirname(src)))
        states: dict = {}

        def _mid_snapshot():
            states.update(
                spin_mb=dlg.spin_mb.isEnabled(),
                combo_unit=dlg.combo_unit.isEnabled(),
                smart=dlg.btn_smart.isEnabled(),
                spin_w=dlg.spin_w.isEnabled(),
                spin_h=dlg.spin_h.isEnabled(),
                lock=dlg.btn_lock.isEnabled(),
                go=dlg.btn_go.isEnabled(),
                go_text=dlg.btn_go.text(),
                cancel=dlg.btn_cancel.isEnabled(),
                progress=dlg.lbl_progress.text())

        QTimer.singleShot(0, _mid_snapshot)
        QTimer.singleShot(0, dlg._on_cancel)
        r = dlg._run()
        assert r["cancelled"] and not r["ok"], f"应判为已取消：{r}"
        assert r["dst"] is None, "取消不应有产物路径"
        after = set(os.listdir(os.path.dirname(src)))
        assert after == snap, f"取消后目录应无残留：{sorted(after - snap)}"
        # 运行中：大小/单位/智能/分辨率/锁链全灰，主钮灰且保持「压缩…」，取消可用
        for k in ("spin_mb", "combo_unit", "smart",
                  "spin_w", "spin_h", "lock"):
            assert states.get(k) is False, f"压缩中 {k} 应禁用：{states}"
        assert states.get("go") is False, f"压缩中主钮应禁用：{states}"
        assert states.get("go_text") == "压缩…", \
            f"压缩中主钮应保持「压缩…」：{states}"
        assert states.get("cancel") is True, "压缩中取消应可用"
        if states.get("progress"):
            assert states["progress"].startswith(
                ("压缩中…", "正在取消")), f"进度应上状态行：{states}"
        # 结束后恢复可编辑
        assert dlg.btn_go.isEnabled(), "取消后压缩钮应恢复可用"
        assert dlg.btn_go.text() == "压缩…", \
            f"按钮文案应复位：{dlg.btn_go.text()}"
        assert all(w.isEnabled() for w in (
            dlg.spin_mb, dlg.combo_unit, dlg.btn_smart,
            dlg.spin_w, dlg.spin_h, dlg.btn_lock)), "取消后输入应恢复可改"
        assert "已取消" in dlg.lbl_progress.text(), \
            f"状态应显示已取消：{dlg.lbl_progress.text()}"

        # 目标 9MB（MB=10^6）：输出 ≤ 预算、进度文案出现、不覆盖原图
        import re as _re
        import core
        from PySide6.QtWidgets import QFileDialog as _QFD

        sha_before = hashlib.sha256(open(src, "rb").read()).hexdigest()
        dlg.spin_mb.setValue(9.0)
        dlg._progress_log.clear()
        r2 = dlg._run()
        assert r2["ok"], f"压缩应成功：{r2['message']}"
        assert r2["dst"] and os.path.exists(r2["dst"]), \
            f"产物应存在：{r2['dst']}"
        assert os.path.abspath(r2["dst"]) != os.path.abspath(src), \
            "压缩不得覆盖原图"
        assert os.path.dirname(os.path.abspath(r2["dst"])) != \
            os.path.dirname(os.path.abspath(src)), \
            "W89：压缩结果应先落临时目录，导出才写盘"
        assert r2["dst_size"] <= 9_000_000, \
            f"输出应 ≤9MB（10^6 口径）：{r2['dst_size']}"
        assert any(t.startswith("压缩中…") and t.endswith("%")
                   for t in dlg._progress_log), \
            f"应记录「压缩中…N%」进度文案：{dlg._progress_log}"

        # 成功态（W89）：不弹 QMessageBox，绿色成功行按实际字节换算 + 主钮「导出」
        txt = dlg.lbl_progress.text()
        m = _re.search(r"已成功从 ([0-9.]+)MB 压缩至 ([0-9.]+)MB", txt)
        assert m, f"成功行文案应为「已成功从 X MB 压缩至 Y MB」：{txt}"
        assert abs(float(m.group(1)) - src_mb) <= 0.06, \
            f"成功行原图体积应按实际字节换算：{m.group(1)} vs {src_mb}"
        assert abs(float(m.group(2)) - r2["dst_size"] / 1e6) <= 0.06, \
            f"成功行结果体积应按实际字节换算：{m.group(2)}"
        assert "✓" in txt and dlg.btn_go.text() == "导出" \
            and dlg.btn_go.isEnabled(), \
            f"成功态应为绿色成功行+「导出」主钮：{txt}/{dlg.btn_go.text()}"
        sha_after = hashlib.sha256(open(src, "rb").read()).hexdigest()
        assert sha_before == sha_after, "压缩不得改源文件"

        # 导出：桩文件对话框 → 写到所选路径，默认名走 convert_output_path 红线
        export_path = os.path.join(WORK, "w77b3_exported.png")
        if os.path.exists(export_path):
            os.remove(export_path)
        for stale in os.listdir(WORK):
            if stale.startswith("w77b3_converted"):
                os.remove(os.path.join(WORK, stale))
        expected_default = core.convert_output_path(src, ".png")
        cap: dict = {}

        def _fake_gsf(parent, title, default, filt=""):
            cap.update(title=title, default=default, filt=filt)
            return (export_path, filt)

        orig_gsf = _QFD.getSaveFileName
        _QFD.getSaveFileName = _fake_gsf
        try:
            dlg.btn_go.click()              # 成功态点「导出」走真实接线
        finally:
            _QFD.getSaveFileName = orig_gsf
        assert cap.get("default") == expected_default, \
            f"默认名应走红线（源目录+stem_converted）：{cap}"
        assert os.path.exists(export_path), "导出产物应存在"
        assert os.path.getsize(export_path) == r2["dst_size"], \
            "导出应与压缩结果字节一致"
        assert dlg.result.get("exported") == os.path.abspath(export_path), \
            f"应记录导出路径：{dlg.result}"
        tmp_dir = dlg._tmp_dir
        assert dlg._tmp_path is None and tmp_dir is None, \
            "导出后临时文件应清理"
        sha_final = hashlib.sha256(open(src, "rb").read()).hexdigest()
        assert sha_final == sha_before, "导出不得改源文件"

        # 导出前取消：关闭且不留半成品（临时目录删除、源目录无残留）
        snap2 = set(os.listdir(os.path.dirname(src)))
        dlg2 = V.CompressDialog(src, w, h)
        dlg2.spin_mb.setValue(9.0)
        r3 = dlg2._run()
        assert r3["ok"], f"压缩应成功：{r3['message']}"
        tmp2 = dlg2._tmp_dir
        assert tmp2 and os.path.isdir(tmp2), "成功后结果应在临时目录"
        dlg2.reject()                       # 导出前点「取消」
        assert not os.path.isdir(tmp2), "导出前取消应删除临时目录"
        assert set(os.listdir(os.path.dirname(src))) == snap2, \
            "导出前取消后源目录应无残留"

        # 看图页非模态提示（W89）：_show_hint 显示；导出成功后接线
        v._show_hint("测试提示")
        assert v._hint_lbl.isVisible() and v._hint_lbl.text() == "测试提示", \
            "提示应可见"
        assert v._hint_timer.isActive(), "提示应自动隐藏计时"
        orig_exec2 = V.CompressDialog.exec

        def _fake_exec(self):
            self.result = {"ok": True,
                           "exported": os.path.join(WORK, "hint_probe.png")}
            return 1

        V.CompressDialog.exec = _fake_exec
        try:
            v.act_compress.trigger()
        finally:
            V.CompressDialog.exec = orig_exec2
        assert "hint_probe" in v._hint_lbl.text() and v._hint_lbl.isVisible(), \
            f"导出成功后看图页应给非模态提示：{v._hint_lbl.text()}"
        v._hint_timer.stop()
        v._hint_lbl.hide()

        os.remove(export_path)
        print("[W89] 压缩弹窗 成功态/导出/禁用/提示 OK")
        return True
    finally:
        v.close()


def test_viewer_w122_compress_thread():
    """W122：看图窗「图片压缩」改后台线程——UI 不阻塞 + 进度实时刷新 + 取消立即生效。

    现场（用户 22:40 截图）：12244×5248 / 68.7MB PNG → 9.0MB，弹窗显示「未响应」，
    进度停在「压缩中…12%」9 分钟，进程仍在烧 CPU。根因：旧实现把
    core.compress_to_size 放在 UI 线程同步跑，只靠 on_progress 里的
    QApplication.processEvents() 硬撑响应；大图一次探测编码好几秒，事件循环
    抽不出来 → Windows 直接把窗口标「未响应」。

    这里用「放慢的 core.compress_to_size」在离屏下验证三件事：
      1. 界面路径（_on_go）走后台线程：压缩跑在子线程，UI 线程的事件循环持续转；
      2. 进度靠信号回传：进度日志里有「压缩中…N%」，不靠 processEvents 撑；
      3. 取消立即生效：点取消立刻置位取消旗标，工作线程很快收工。
    """
    import threading
    import time

    import viewer as V

    app = QApplication.instance() or QApplication(sys.argv)

    src = make_noisy_src("w122_thread.png", (900, 700))

    real = core.compress_to_size
    seen = {"threads": []}

    def slow_compress(job, progress=None, should_cancel=None):
        """假的慢压缩：先空窗（不报进度），再慢慢报进度，最后交给真实现出结果。

        空窗段刻意模拟现场最致命的「12%→60% 无进度上报」：旧实现只在 on_progress
        里调 processEvents，这段没有任何回调 → UI 线程彻底冻结 → Windows 标
        「未响应」。新实现靠后台线程 + 信号，空窗期间 UI 照样活。
        """
        seen["threads"].append(threading.get_ident())
        for _ in range(20):                 # 空窗 1.0s：不报任何进度
            if should_cancel and should_cancel():
                raise core.Cancelled()
            time.sleep(0.05)
        for i in range(20):
            if should_cancel and should_cancel():
                raise core.Cancelled()
            time.sleep(0.05)
            if progress:
                # 报 1%..6.7%，让真实现接着报 8% 起，进度不回退
                progress(1.0 + i * 0.3, "准备中")
        return real(job, progress=progress, should_cancel=should_cancel)

    core.compress_to_size = slow_compress
    try:
        # ---------- 1) 界面路径走线程，UI 线程不被占住 ----------
        dlg = V.CompressDialog(src, 900, 700)
        dlg.spin_mb.setValue(1.0)

        ticks = {"n": 0}
        timer = QTimer()
        timer.setInterval(10)
        timer.timeout.connect(lambda: ticks.__setitem__("n", ticks["n"] + 1))
        timer.start()

        def _boom(*_a, **_k):
            raise AssertionError("界面路径不应再调用同步 _run（会阻塞 UI 线程）")

        dlg._run = _boom  # 界面若走同步路径，这里会炸
        dlg._on_go()      # 界面真走的入口

        assert dlg._thread is not None, "应启动后台线程"
        assert dlg._thread.isRunning(), "后台线程应正在跑"
        assert dlg._running, "应处于压缩中态"
        assert not dlg.btn_go.isEnabled(), "压缩中主钮应禁用"
        assert not dlg.spin_mb.isEnabled(), "压缩中体积输入应置灰"

        ticks_at_start = ticks["n"]
        # 空窗窗口：压缩线程正卡在「无进度上报」的那一段，UI 线程必须照样转
        t_silent = time.time()
        while time.time() - t_silent < 0.8:
            app.processEvents()
            time.sleep(0.01)
        ticks_in_silence = ticks["n"] - ticks_at_start
        assert ticks_in_silence >= 10, (
            "无进度空窗期间 UI 线程仍应转（旧同步实现会在此冻结 → Windows 标未响应）"
            f"：空窗期 tick 仅 {ticks_in_silence}"
        )

        t0 = time.time()
        while time.time() - t0 < 60 and (dlg._thread is not None or dlg._running):
            app.processEvents()
            time.sleep(0.01)
        ticks_at_end = ticks["n"]
        timer.stop()

        assert dlg._thread is None and not dlg._running, "应已收工"
        assert dlg.result.get("ok"), f"压缩应成功：{dlg.result}"
        assert seen["threads"], "压缩函数应被调用"
        assert seen["threads"][0] != threading.get_ident(), "压缩应跑在后台线程"
        assert ticks_at_end - ticks_at_start >= 3, (
            "压缩期间主线程事件循环应持续转（旧同步实现会卡死在这里）"
            f"：ticks {ticks_at_start}→{ticks_at_end}"
        )
        assert any(t.startswith("压缩中…") for t in dlg._progress_log), (
            f"进度应通过信号回传：{dlg._progress_log}"
        )
        assert dlg.lbl_progress.text().startswith("✓"), (
            f"成功态文案：{dlg.lbl_progress.text()}"
        )
        print(
            f"[W122] 走线程路径 OK（压缩线程 != 主线程，空窗期 tick "
            f"{ticks_in_silence}，全程 tick {ticks_at_start}→{ticks_at_end}，"
            f"进度 {len(dlg._progress_log)} 条）"
        )

        # ---------- 2) 取消立即生效 ----------
        dlg2 = V.CompressDialog(src, 900, 700)
        dlg2.spin_mb.setValue(1.0)
        dlg2._on_go()
        assert dlg2._thread is not None and dlg2._thread.isRunning(), "应启动后台线程"
        time.sleep(0.2)
        tmp_dir = dlg2._tmp_dir
        dlg2._on_cancel()
        assert dlg2._cancel_event.is_set(), "取消应立刻置位（跨线程可见）"
        assert dlg2.lbl_progress.text() == "正在取消…", (
            f"取消中文案：{dlg2.lbl_progress.text()}"
        )

        t1 = time.time()
        while time.time() - t1 < 30 and (dlg2._thread is not None or dlg2._running):
            app.processEvents()
            time.sleep(0.01)
        waited = time.time() - t1

        assert dlg2.result.get("cancelled") and not dlg2.result.get("ok"), (
            f"应判为已取消：{dlg2.result}"
        )
        assert waited < 5.0, f"取消后应很快收工，实际 {waited:.1f}s"
        assert "已取消" in dlg2.lbl_progress.text(), (
            f"状态应显示已取消：{dlg2.lbl_progress.text()}"
        )
        assert tmp_dir and not os.path.isdir(tmp_dir), "取消后临时目录应清理"
        print(f"[W122] 取消立即生效 OK（{waited:.2f}s 收工）")

        # 不留悬挂线程（退出时 QThread 仍在跑会崩）
        assert not V._LIVE_THREADS, f"不应残留线程：{V._LIVE_THREADS}"
        return True
    finally:
        core.compress_to_size = real


def test_viewer_w77_ctx_menu():
    """W77 批4：画布右键菜单（截图顺序/无图灰显/各动作）+ 打印
    （QtPrintSupport 对话框接线 + 打印到 PDF 离屏验证）。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import shutil
    import tempfile

    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QContextMenuEvent
    from PySide6.QtWidgets import QFileDialog
    from PySide6.QtPrintSupport import QPrinter
    import PySide6.QtPrintSupport as tp
    import viewer as V

    src = make_src("w77b4.png", (400, 300))
    v = V.ImageViewer()
    v.show()
    tmp = tempfile.mkdtemp(prefix="w77b4_")
    want = ["全选文字", "图片另存为", "复制图片", "复制图片地址",
            "打印", "逆时针旋转", "打开所在文件夹", "粘贴图片"]
    try:
        # ---- 无图：菜单可建，除全选文字外全灰（⑧）----
        m0 = v._build_ctx_menu()
        assert [a.text() for a in m0.actions() if a.text()] == want, \
            [a.text() for a in m0.actions() if a.text()]
        assert len([a for a in m0.actions() if not a.text()]) == 3, \
            "应恰有三条分隔线"
        for a in m0.actions():
            # 1.3.3 ②C：「粘贴图片」恒可用（没图也能粘，粘完就是第一张），
            # 不随「有没有图」灰显
            if a.text() and a.text() not in ("全选文字", "粘贴图片"):
                assert not a.isEnabled(), f"无图时「{a.text()}」应灰显"
        assert [a for a in m0.actions() if a.text() == "粘贴图片"][0].isEnabled(), \
            "「粘贴图片」应恒可用"

        # ---- 有图：顺序/分隔线位置/启用态/tooltip ----
        assert v.open(src), "open() 失败"
        assert v.wait_loaded(), "异步打开超时"
        m = v._build_ctx_menu()
        acts = {a.text(): a for a in m.actions() if a.text()}
        seq = [a.text() for a in m.actions()]
        assert [t for t in seq if t] == want, seq
        blanks = [i for i, t in enumerate(seq) if t == ""]
        assert len(blanks) == 3, seq
        assert blanks[0] == seq.index("打印") + 1 \
            and blanks[1] == seq.index("逆时针旋转") + 1 \
            and blanks[2] == seq.index("打开所在文件夹") + 1, \
            f"分隔线位置不对（打印后/逆时针后/所在文件夹后）：{seq}"
        a_all = acts["全选文字"]
        assert not a_all.isEnabled(), "全选文字应恒禁用（本地图片无文字层）"
        assert "没有可选文字层" in a_all.toolTip(), a_all.toolTip()
        for t in ("图片另存为", "复制图片", "复制图片地址", "打印",
                  "逆时针旋转", "打开所在文件夹"):
            assert acts[t].isEnabled(), f"有图时「{t}」应可用"
        assert "file" in acts["复制图片地址"].toolTip().lower(), \
            acts["复制图片地址"].toolTip()

        # ---- 动作：逆时针旋转 → 画布角度 (前-90)%360（⑤）----
        rot0 = v.canvas._rot
        acts["逆时针旋转"].trigger()
        assert v.canvas._rot == (rot0 - 90) % 360, \
            f"逆时针旋转应为 {rot0}→{(rot0 - 90) % 360}，实际 {v.canvas._rot}"

        # ---- 动作：复制图片 → 剪贴板=当前显示画面（含视角旋转，②）----
        acts["复制图片"].trigger()
        clip_img = QApplication.clipboard().image()
        timg = v.canvas._transformed()
        assert timg is not None and not clip_img.isNull() \
            and clip_img.size() == timg.size(), \
            (clip_img.size(), timg.size() if timg else None)
        v.canvas.reset_view()

        # ---- 动作：复制图片地址 → file:/// 绝对路径（③）----
        acts["复制图片地址"].trigger()
        want_addr = "file:///" + v.path.replace("\\", "/")
        assert QApplication.clipboard().text() == want_addr, \
            QApplication.clipboard().text()

        # ---- 动作：图片另存为 → 默认名=源目录当前文件名、写出成功（①）----
        cap = {}
        real_dst = os.path.join(tmp, "saved.png")
        orig_gsf = QFileDialog.__dict__.get("getSaveFileName")

        def fake_gsf(*a, **k):
            cap["init"] = a[2] if len(a) > 2 else k.get("dir", "")
            return (real_dst, "")

        QFileDialog.getSaveFileName = fake_gsf
        try:
            acts["图片另存为"].trigger()
        finally:
            setattr(QFileDialog, "getSaveFileName", orig_gsf)
        assert cap.get("init") == v.path, \
            f"默认应为源目录当前文件名：{cap.get('init')!r} != {v.path!r}"
        assert os.path.exists(real_dst) and os.path.getsize(real_dst) > 0, \
            "另存为应写出文件"

        # ---- 打印：打印到 PDF 离屏验证（无打印机口径）----
        pdf = os.path.join(tmp, "out.pdf")
        pr = QPrinter(QPrinter.PrinterMode.HighResolution)
        pr.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        pr.setOutputFileName(pdf)
        v._print_to(pr)
        assert os.path.exists(pdf) and os.path.getsize(pdf) > 0, \
            "打印到 PDF 应产出非空文件"

        # ---- 打印：QPrintDialog 接线（桩不阻塞），接受→_print_to，钮同路（④）----
        cap2 = {}

        class FakeDlg:
            def __init__(self, printer, parent=None):
                cap2["printer"] = printer

            def exec(self):
                return 1                      # QDialog.Accepted

        orig_dlg = tp.QPrintDialog
        orig_to = v._print_to
        painted = []
        tp.QPrintDialog = FakeDlg
        v._print_to = lambda p: painted.append(p)
        try:
            v._print()
            acts["打印"].trigger()
        finally:
            tp.QPrintDialog = orig_dlg
            v._print_to = orig_to
        assert len(painted) == 2, f"接受打印后应各走一次 _print_to：{painted}"
        assert cap2.get("printer") is not None, "应把 QPrinter 传给对话框"

        # ---- 右键接线：空白处与图片上各弹一次（⑧，注入 _exec_menu 不真弹）----
        # 注：PySide6 实例方法绕过类字典，QMenu.exec 类补丁拦不住实例调用，
        # 故把最后一步 exec 抽成 _exec_menu，测试用实例属性覆盖（纯 Python 方法可覆盖）。
        got = []
        v.canvas._exec_menu = lambda menu, pos: got.append(menu)
        try:
            v.canvas.contextMenuEvent(QContextMenuEvent(
                QContextMenuEvent.Reason.Mouse, QPoint(3, 3), QPoint(3, 3)))
            cx, cy = v.canvas.width() // 2, v.canvas.height() // 2
            v.canvas.contextMenuEvent(QContextMenuEvent(
                QContextMenuEvent.Reason.Mouse,
                QPoint(cx, cy), QPoint(cx, cy)))
        finally:
            del v.canvas._exec_menu       # 删除实例属性即回退类方法
        assert len(got) == 2, f"画布右键（空白/图片上）均应弹菜单：{len(got)}"
        for menu in got:
            texts = [a.text() for a in menu.actions() if a.text()]
            assert texts == want, texts

        print("[W77] 批4 画布右键菜单 + 打印 OK")
        return True
    finally:
        v.close()
        shutil.rmtree(tmp, ignore_errors=True)


def test_theme_w92():
    """W92 双主题接线：⋯ 菜单主题项存在且可切、窗口锁层按主题分流、
    浅色输入框变高（theme_light 40px 胶囊 vs 深色锁 30px 一档）、
    卡片挂柔影且切换后按新主题重挂。测试末尾复原深色，不影响后续用例。"""
    app = QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtWidgets import QGroupBox, QLineEdit
    from design import theme_manager as _theme
    from app import apply_global_theme

    # W107⑨：全局 QMenu 规则装在 QApplication 级样式表（生产由 main() 装填，
    # 测试进程没人走过 main()，app.styleSheet() 是空的）——这里镜像 main() 装上，
    # 用例结束还原原样式表，不污染后续用例。
    prev_qss = app.styleSheet()
    apply_global_theme(app)

    win = MainWindow()
    win.show()
    try:
        # 起点：门禁钉深色 → 窗口锁=深色锁（含尺寸压制行 #dropArea）
        assert _theme.current() == "dark", f"起点应为深色，实际 {_theme.current()}"
        assert "#dropArea" in win.styleSheet(), "深色锁层未生效"
        # W105⑧c 三档阴影：深色 sm 不挂影（靠 @line-lo 底边）、hero 卡 md 挂影
        cards = win.findChildren(QGroupBox, "card")
        hero = next((g for g in cards if g.property("hero")), None)
        plain = next((g for g in cards if not g.property("hero")), None)
        assert plain is not None and hero is not None, "应有普通卡与 hero 卡"
        assert plain.graphicsEffect() is None, \
            "深色普通卡 sm 档不应挂影（W105⑧c）"
        eff = hero.graphicsEffect()
        assert eff is not None and abs(eff.blurRadius() - 24) < 0.6, \
            f"深色 hero 卡 md 档 blur24，实际 {eff.blurRadius() if eff else None}"

        # ⋯ 溢出菜单里有主题项；W107⑨ 文案缩短为「切换X主题」
        menu = win.btn_more.menu()
        assert win.act_theme is not None, "缺主题 QAction"
        assert win.act_theme in menu.actions(), "主题项不在 ⋯ 菜单里"
        win._refresh_theme_action()
        txt = win.act_theme.text()
        assert txt == "切换浅色主题", f"W107⑨ 深色下应写「切换浅色主题」：{txt}"
        # W107⑨：两套主题都要把 QMenu 规则装进应用样式表（黑底暗字修复）
        assert "QMenu::item:selected" in app.styleSheet(), \
            "W107⑨ 深色样式表应含 QMenu 规则"

        ed = win.findChild(QLineEdit)
        assert ed is not None, "窗口里应有输入框"
        for _ in range(3):
            app.processEvents()
        h_dark = ed.height()

        # 切到浅色：锁层换非尺寸兜底、输入框升到 40px 胶囊档
        win._toggle_theme()
        for _ in range(3):
            app.processEvents()
        assert _theme.current() == "light", f"切换后应为浅色，实际 {_theme.current()}"
        assert "#dropArea" not in win.styleSheet(), "浅色锁层不应再含尺寸压制行"
        assert "QScrollArea" in win.styleSheet(), "浅色锁层应保留滚动区兜底"
        win._refresh_theme_action()
        assert win.act_theme.text() == "切换深色主题", win.act_theme.text()
        assert "QMenu::item:selected" in app.styleSheet(), \
            "W107⑨ 浅色样式表应含 QMenu 规则"
        h_light = ed.height()
        assert h_light >= h_dark + 4, \
            f"浅色输入框应明显更高：深色={h_dark} 浅色={h_light}"
        assert h_light >= 36, f"浅色应为 40px 胶囊档，实际 {h_light}"
        # W105⑧c：浅色按档位重挂——普通卡 sm blur12、hero 卡 md blur20
        eff = plain.graphicsEffect()
        assert eff is not None and abs(eff.blurRadius() - 12) < 0.6, \
            f"浅色普通卡 sm 档 blur12，实际 {eff.blurRadius() if eff else None}"
        eff = hero.graphicsEffect()
        assert eff is not None and abs(eff.blurRadius() - 20) < 0.6, \
            f"浅色 hero 卡 md 档 blur20，实际 {eff.blurRadius() if eff else None}"
    finally:
        if _theme.current() != "dark":
            win._toggle_theme()   # 复原深色（测试模式 persist 不写注册表）
        win.close()
        app.setStyleSheet(prev_qss)   # 还原全局样式表，后续用例同跑前状态


def test_cli_open_w98():
    """W98→W105④ 命令行打开：解析（1 张/多张/不存在/含空格中文路径/Qt
    干扰参数）不变；应用层改 ``_apply_cli_media``——带文件启动只开看图窗
    显示该图，不再入队/弹批量窗。结束关掉看图窗，不污染后续用例。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import shutil
    from app import parse_cli_paths, _apply_cli_media

    from editor_ui import MediaWindow
    media = MediaWindow()          # W105④：CLI 第一界面=看图窗
    media.show()
    try:
        # —— 解析层（纯函数）——
        one = make_src("cli 单张.png", (200, 150))     # 含空格 + 中文
        two = make_src("cli 第二张.jpg", (200, 150))
        notimg = os.path.join(WORK, "cli_note.txt")
        with open(notimg, "w", encoding="utf-8") as fh:
            fh.write("x")
        paths, skipped = parse_cli_paths(
            ["-platform", "offscreen", "-style", "fusion",
             one, notimg, os.path.join(WORK, "cli_不存在.png"), two, one])
        assert paths == [one, two], f"应保序去重：{paths}"
        assert any(s[0].endswith("cli_note.txt") and "图片" in s[1]
                   for s in skipped), skipped
        assert any("不存在" in s[1] for s in skipped), skipped
        assert not any(a in ("offscreen", "fusion") for a, _ in skipped), \
            "Qt 开关取值应静默忽略，不进提示"

        # —— 1 张：看图窗直接加载该图（W105④：不再弹批量窗）——
        opened = _apply_cli_media(media, [one])
        assert media.wait_loaded(), "CLI 单张异步打开超时"
        for _ in range(3):
            app.processEvents()
        assert opened == one, opened
        assert media.path == one, media.path
        assert media.isVisible() and media.viewer.canvas.has_image(), \
            "看图窗应加载图像"
        assert media.stack.currentWidget() is media.viewer, \
            "应从空态切到看图页"

        # —— 多张：看第一张 ——
        opened = _apply_cli_media(media, [one, two])
        for _ in range(3):
            app.processEvents()
        assert opened == one, opened
        assert media.path == one, media.path

        # —— 不存在/不支持：不崩、看图窗标签友好提示 ——
        paths, skipped = parse_cli_paths(
            [os.path.join(WORK, "cli_不存在.png"), notimg])
        assert paths == [] and len(skipped) == 2, (paths, skipped)
        opened = _apply_cli_media(media, paths, skipped)
        for _ in range(3):
            app.processEvents()
        assert opened is None
        msg = media.lbl_file.text()
        assert "忽略" in msg and "不存在" in msg and "图片" in msg, msg

        # —— 目录参数：递归收集（首张进看图）——
        sub = os.path.join(WORK, "cli_dir")
        os.makedirs(sub, exist_ok=True)
        shutil.copy(one, os.path.join(sub, "inner.png"))
        paths, skipped = parse_cli_paths([sub])
        assert paths == [sub] and not skipped, (paths, skipped)
        opened = _apply_cli_media(media, paths, skipped)
        for _ in range(3):
            app.processEvents()
        assert opened == os.path.join(sub, "inner.png"), opened
        assert media.path == opened
    finally:
        media.close()
        for _ in range(3):
            app.processEvents()
    print("[W98/W105] 命令行解析与打开看图通过 ✔")


def test_w100_dim_result():
    """W100：原图尺寸显示 + 锁比例联动 + ③结果表快速查看/打开输出目录。
    （页面切到步骤②/③之前先做纯状态断言；结束关看图窗，不污染后续用例。）"""
    app = QApplication.instance() or QApplication(sys.argv)
    import shutil
    win = MainWindow()
    win.show()
    try:
        # —— 无图：「原图 —」，输出提示为空 ——
        win._update_dim_hint()
        assert win.lbl_src_size.text() == "原图 —", win.lbl_src_size.text()
        assert win.lbl_dim_out.text() == "", win.lbl_dim_out.text()

        a = make_noisy_src("w100 a.png", (1200, 900))
        b = make_noisy_src("w100 b.png", (600, 600))
        win.clear_list()
        win.add_paths([a])
        assert win.lbl_src_size.text() == "原图 1200 × 900", \
            win.lbl_src_size.text()

        # —— 勾「指定输出分辨率」：锁比例开 → 两边 0 自动补成原图尺寸 ——
        win.chk_fix_size.setChecked(True)
        assert (win.spin_width.value(), win.spin_height.value()) == (1200, 900), \
            (win.spin_width.value(), win.spin_height.value())
        assert win.lbl_dim_out.text() == "输出 1200 × 900", win.lbl_dim_out.text()

        # 改宽 → 高按 4:3 联动
        win.spin_width.setValue(600)
        assert win.spin_height.value() == 450, win.spin_height.value()
        # 改高 → 宽联动（最后编辑的一边为主）
        win.spin_height.setValue(300)
        assert win.spin_width.value() == 400, win.spin_width.value()
        assert win.lbl_dim_out.text() == "输出 400 × 300", win.lbl_dim_out.text()

        # —— 取消锁比例：宽高独立，0 = 自动不回写 ——
        win.chk_lock_ratio.setChecked(False)
        win.spin_width.setValue(800)
        assert win.spin_height.value() == 300, "取消锁后不应联动"
        win.spin_height.setValue(0)
        assert win.spin_width.value() == 800, "0 不应回写另一边"
        # 重新勾选 → 把 0（自动）一侧按比例补回具体值
        win.chk_lock_ratio.setChecked(True)
        assert win.spin_height.value() == 600, win.spin_height.value()

        # —— 多张：第 2 张尺寸/比例都不同 ——
        win.add_paths([b])
        assert "另有 1 张不同尺寸" in win.lbl_src_size.text(), \
            win.lbl_src_size.text()
        # 锁比例开 + 队列比例不一 → 输出提示带「不拉伸」说明
        assert "不拉伸" in win.lbl_dim_out.text(), win.lbl_dim_out.text()
        # 选中第 2 行 → 参考图换成 600×600
        win.table.setCurrentCell(1, 0)
        for _ in range(3):
            app.processEvents()
        assert win.lbl_src_size.text().startswith("原图 600 × 600"), \
            win.lbl_src_size.text()

        # —— ③结果表：完成行快速查看 / 打开输出目录 ——
        win.clear_list()
        win.add_paths([a, b])
        out1 = os.path.join(WORK, "w100 out.png")
        shutil.copy(a, out1)
        outpdf = os.path.join(WORK, "w100 out.pdf")
        with open(outpdf, "wb") as fh:
            fh.write(b"%PDF-1.4\n")
        rows = win.rows
        rows[0].status = "完成"
        rows[0].dst = out1
        rows[0].dst_size = 123
        rows[1].status = "已并入 PDF"
        rows[1].dst = outpdf
        rows[1].target = "pdf"
        win._update_stats()
        # 状态格 tooltip：完成行带双击/右键指引
        tip = win.table_result.item(0, 3).toolTip()
        assert "双击" in tip, tip
        # 没跑过批次 → 「打开输出目录」禁用
        assert not win.btn_result_outdir.isEnabled(), "未完成批次不应点亮"

        # PDF 行不可看：状态栏说清、不崩、不开图
        win._open_result_row(1)
        for _ in range(3):
            app.processEvents()
        assert win._media_win is None, "PDF 行不应打开看图窗"
        assert "PDF" in win.statusBar().currentMessage(), \
            win.statusBar().currentMessage()

        # 输出文件不存在：友好提示、不崩（先脱离 pdf 目标，否则先命中文档检查）
        rows[1].status = "完成"
        rows[1].target = "jpeg"
        rows[1].dst = os.path.join(WORK, "w100 不存在.png")
        win._open_result_row(1)
        assert "不存在" in win.statusBar().currentMessage(), \
            win.statusBar().currentMessage()

        # 未完成行：不给入口
        rows[1].status = "排队中"
        rows[1].dst = ""
        ok, why = win._result_row_viewable(rows[1])
        assert not ok and "还没有产出" in why, (ok, why)

        # 完成行双击（直接喂行号）→ 看图窗打开的是该行输出文件
        win._open_result_row(0)
        for _ in range(3):
            app.processEvents()
        assert win._media_win is not None and win._media_win.isVisible(), \
            "完成行应打开看图窗口"
        assert win._media_win.path == out1, win._media_win.path
        assert win._media_win.wait_loaded(), "输出图异步打开超时"
        assert win._media_win.viewer.canvas.has_image(), "输出图应加载"

        # 完成批次 → 「打开输出目录」点亮并指向产物目录
        # （_on_finished 走批末收口，补上 _start_processing 才会建的批次记账）
        win._done = 0
        win._dst_total = 0
        win._fail_msgs = []
        win._fail_count = 0
        res = core.Result(ok=True, src=rows[0].src, dst=out1,
                          src_size=rows[0].src_size or 1000,
                          dst_size=123, width=1200, height=900)
        win._on_finished(0, res)
        for _ in range(3):
            app.processEvents()
        assert win.btn_result_outdir.isEnabled(), "完成后应点亮"
        assert os.path.dirname(out1) in win.btn_result_outdir.toolTip(), \
            win.btn_result_outdir.toolTip()

        # —— fix_lock_ratio 持久化（临时 ini，不碰本机注册表）——
        import app as app_mod
        from PySide6.QtCore import QSettings as _QSettings
        ini = os.path.join(WORK, "w100_lock.ini")
        if os.path.exists(ini):
            os.remove(ini)
        orig_qs = app_mod.QSettings
        had_env = "NKART_NO_SETTINGS" in os.environ
        app_mod.QSettings = lambda *args, **kwargs: _QSettings(
            ini, _QSettings.Format.IniFormat)
        os.environ.pop("NKART_NO_SETTINGS", None)
        try:
            w2 = MainWindow()
            assert w2.chk_lock_ratio.isChecked(), "锁比例缺省应勾选"
            w2.chk_lock_ratio.setChecked(False)
            w2._save_settings()
            w3 = MainWindow()
            assert not w3.chk_lock_ratio.isChecked(), "取消勾选应持久化"
            w3.close()
            w2.close()
        finally:
            app_mod.QSettings = orig_qs
            if had_env:
                os.environ["NKART_NO_SETTINGS"] = "1"
    finally:
        mw = getattr(win, "_media_win", None)
        if mw is not None:
            mw.close()
        win.close()
        win.deleteLater()
        for _ in range(3):
            app.processEvents()
    print("[W100] 原图尺寸/锁比例联动/结果表快速查看通过 ✔")


def test_w105_primary_window():
    """W105④⑦：无参启动第一界面=看图窗（不建批量窗、停空态）；点
    「批量处理…」才懒加载显示 MainWindow；带文件参数只开看图显示该文件。"""
    app = QApplication.instance() or QApplication(sys.argv)
    from app import create_primary_window

    media = holder_mw = None
    try:
        # —— ① 无参：MediaWindow 可见、MainWindow 不创建、停在空态 ——
        media, holder = create_primary_window(app, [])
        media.show()
        for _ in range(5):
            app.processEvents()
        assert media.isVisible(), "无参启动应显示看图窗"
        assert holder["main"] is None, "无参启动不应创建 MainWindow"
        assert media.stack.currentWidget() is media._empty, \
            "无参启动应停在空态"

        # —— ③ 点空态「批量处理」→ MainWindow 懒加载并显示 ——
        media.btn_empty_batch.click()
        for _ in range(5):
            app.processEvents()
        holder_mw = holder["main"]
        assert holder_mw is not None and holder_mw.isVisible(), \
            "点批量处理后 MainWindow 应显示"

        # —— ④ 带文件参数：只开看图显示该文件，不建批量窗 ——
        one = make_src("w105_cli.png", (320, 240))
        media2, holder2 = create_primary_window(app, [one])
        media2.show()
        # W224：异步解码需等结果（旧 5×processEvents 属时序依赖，单跑/冷启动会假红）
        assert media2.wait_loaded(60000), "带参启动异步打开超时"
        for _ in range(5):
            app.processEvents()
        assert media2.path == one, media2.path
        assert media2.viewer.canvas.has_image(), "带参启动应显示该文件"
        assert holder2["main"] is None, "带参启动不应创建 MainWindow"
        assert media2.stack.currentWidget() is media2.viewer, \
            "带参启动应停在看图页"
        media2.close()
        for _ in range(3):
            app.processEvents()
    finally:
        if media is not None:
            media.close()
        if holder_mw is not None:
            holder_mw.close()
        for _ in range(5):
            app.processEvents()
    print("[W105] 第一界面/批量懒加载/带参看图通过 ✔")


def test_w105_long_image_fit():
    """W105③⑤：长图（h/w>2.5）首屏按宽铺满且有纵向滚动余量、窗口尺寸
    ≤ 屏幕可用区、窗口缩放/最大化/还原后保持适应、普通图整图可见、
    工具栏「适应」与 muted 提示随长图切换。"""
    app = QApplication.instance() or QApplication(sys.argv)
    from PIL import Image

    from editor_ui import MediaWindow

    long_p = os.path.join(WORK, "w105_长图.png")      # 1080×20000
    big_p = os.path.join(WORK, "w105_大图.png")       # 4000×8000（h/w=2）
    land_p = os.path.join(WORK, "w105_横图.png")      # 1600×900
    Image.new("RGB", (1080, 20000), (30, 60, 90)).save(long_p)
    Image.new("RGB", (4000, 8000), (90, 60, 30)).save(big_p)
    Image.new("RGB", (1600, 900), (60, 90, 60)).save(land_p)

    media = MediaWindow()
    media.show()
    try:
        scr = media.screen().availableGeometry()
        for _ in range(3):
            app.processEvents()
        # —— 窗口尺寸在屏幕可用区内（初始夹屏）——
        assert media.width() <= scr.width(), (media.width(), scr.width())
        assert media.height() <= scr.height(), (media.height(), scr.height())

        # —— 长图 1080×20000：首屏按宽铺满、可上下滚、按钮=适应宽度 ——
        assert media.open(long_p)
        assert media.wait_loaded(), "长图异步打开超时"
        for _ in range(5):
            app.processEvents()
        c = media.viewer.canvas
        assert c.is_long_image(), "1080×20000 应判长图"
        assert c._fit_mode == "width", c._fit_mode
        disp = c.displayed_size
        assert abs(c.scale - c.width() / disp.width()) < 1e-6, c.scale
        assert disp.height() * c.scale > c.height() + 1, "应有纵向滚动余量"
        assert media.viewer.btn_fit.text() == "适应宽度", \
            media.viewer.btn_fit.text()
        # W142 连跑红灯①（run3）：lbl_fit_hint 挂在悬浮条链上，高负载下
        # 解码/事件超过 2.5s 自动隐藏窗口期，父链隐藏 → isVisibleTo 假阴。
        # 断言前唤醒，测「长图提示状态」而非「悬浮条恰好还没超时」。
        media.viewer._wake_dock()
        for _ in range(3):
            app.processEvents()
        assert media.viewer.lbl_fit_hint.isVisibleTo(media), \
            "长图提示应可见"
        assert media.width() <= scr.width() and media.height() <= scr.height(), \
            "打开长图后窗口不得涨出屏幕"

        # —— 窗口缩放后保持按宽铺满 ——
        media.resize(max(500, scr.width() // 2), max(400, scr.height() // 2))
        for _ in range(5):
            app.processEvents()
        assert c._fit_mode == "width", c._fit_mode
        assert abs(c.scale - c.width() / disp.width()) < 1e-6, c.scale

        # —— 最大化/还原后保持 ——
        media.showMaximized()
        for _ in range(5):
            app.processEvents()
        assert c._fit_mode == "width" and \
            abs(c.scale - c.width() / disp.width()) < 1e-6, c.scale
        media.showNormal()
        for _ in range(5):
            app.processEvents()
        assert c._fit_mode == "width" and \
            abs(c.scale - c.width() / disp.width()) < 1e-6, c.scale

        # —— 4000×8000（h/w=2，不到 2.5 阈值）：整图可见 ——
        assert media.open(big_p)
        assert media.wait_loaded(), "大图异步打开超时"
        for _ in range(5):
            app.processEvents()
        assert not c.is_long_image(), "4000×8000 不应判长图"
        assert c._fit_mode == "window", c._fit_mode
        d2 = c.displayed_size
        assert d2.width() * c.scale <= c.width() + 1, "宽应贴合"
        assert d2.height() * c.scale <= c.height() + 1, "高应可见"
        assert media.viewer.btn_fit.text() == "适应窗口"
        assert not media.viewer.lbl_fit_hint.isVisibleTo(media)

        # —— 普通横图：整图可见 ——
        assert media.open(land_p)
        assert media.wait_loaded(), "横图异步打开超时"
        for _ in range(5):
            app.processEvents()
        assert c._fit_mode == "window", c._fit_mode
        d3 = c.displayed_size
        assert d3.width() * c.scale <= c.width() + 1
        assert d3.height() * c.scale <= c.height() + 1
        assert media.viewer.btn_fit.text() == "适应窗口"
    finally:
        media.close()
        for _ in range(5):
            app.processEvents()
    print("[W105] 长图首屏/窗口夹屏/最大化还原通过 ✔")


def test_w110_theme_and_fit():
    """W110：① 主题切换即时生效（theme_manager 通知链重建 widget 级 QSS、
    画布底、胶片条/提示条配色）+ ②③ 看图页底栏入布局——控制条/工具条在
    画布下方独立行（画布可视区不含底栏），适应窗口按纯画布区计算。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import viewer as V
    from design import theme_manager as tm
    from design import tokens as TD
    from design import tokens_light as TL

    src = make_src("w110.png", (400, 300))
    v = V.ImageViewer()
    v.show()
    v.resize(1100, 700)
    try:
        assert v.open(src), "open() 失败"
        assert v.wait_loaded(), "异步打开超时"
        for _ in range(5):
            app.processEvents()

        # W142：2.5s 自动隐藏是产品行为，open+wait_loaded 在高负载下会超窗，
        # 断言被自家自动隐藏打红（10 连跑 run2 实测 :2087 + 全量 g4 复现）。
        # 验前先 _wake_dock 归位到「已展示」态，再断言可见与后续几何。
        v._wake_dock()
        for _ in range(3):
            app.processEvents()
        assert v.float_dock.isVisible(), "初始任务条应可见"

        # ---- ② W134 ④：底栏整合成一条底部居中悬浮任务条 ----
        stage = v.canvas.parentWidget()
        dock = v.ctl_bar.parentWidget()             # 悬浮任务条（floatDock）
        assert dock is v.float_dock, "控制条应在 float_dock 内"
        assert dock.objectName() == "floatDock", \
            f"任务条应为 floatDock：{dock.objectName()}"
        assert v.tool_bar.parentWidget() is dock, \
            f"工具条应与控制条同宿主：{v.tool_bar.parentWidget().objectName()}"
        assert dock.parentWidget() is stage, "任务条应浮在舞台（画布容器）上"
        cg = v.canvas.geometry()
        assert abs(v.canvas.height() - stage.height()) <= 2, \
            "W134④ 画布应占满舞台（任务条不再占独立布局行）"
        # 任务条浮在画布底部、水平居中、距底约 20px（W132 rev3③：16-24px）
        dg = dock.geometry()
        assert dg.width() <= stage.width() and dg.height() < stage.height(), \
            f"任务条应远小于舞台：dock={dg} stage={stage.size()}"
        center_diff = abs((dg.center().x()) - stage.width() // 2)
        assert center_diff <= 2, f"任务条应水平居中：{center_diff}"
        assert 16 <= stage.height() - dg.bottom() - 1 <= 24, \
            f"任务条距底应约 20px：{stage.height() - dg.bottom() - 1}"
        # 宽屏：缩放组 ▸ 操作组 同一行（底边基本齐平）
        c_p = v.ctl_bar.mapTo(v, QPoint(0, 0))
        t_p = v.tool_bar.mapTo(v, QPoint(0, 0))
        assert abs((c_p.y() + v.ctl_bar.height())
                   - (t_p.y() + v.tool_bar.height())) <= 2, \
            ("左右两组底边应齐平：ctl.bottom="
             f"{c_p.y() + v.ctl_bar.height()} tool.bottom="
             f"{t_p.y() + v.tool_bar.height()}")
        assert v.float_dock._one_row, "1100 宽窗应为同一行"
        # 窄屏可夹：任务条最小宽固定报 0、叠两行时窗口最小宽仍 ≤ 720
        assert v.minimumSizeHint().width() <= 720, \
            f"窗口最小宽应≤720 才能夹进 800 宽屏：{v.minimumSizeHint().width()}"
        v.resize(560, 700)
        for _ in range(10):
            app.processEvents()
        assert not v.float_dock._one_row, "窄屏应自动叠回两行"
        c2 = v.ctl_bar.mapTo(v, QPoint(0, 0))
        t2 = v.tool_bar.mapTo(v, QPoint(0, 0))
        assert t2.y() >= c2.y() + v.ctl_bar.height(), \
            "窄屏叠两行时工具条应在控制条下方"
        v.resize(1100, 700)
        for _ in range(10):
            app.processEvents()
        # 左右翻页钮与顶部提示仍悬浮在画布格内（画布边缘悬浮保留）
        assert v.btn_edge_prev.parentWidget() is stage, "翻页钮应回画布格"
        assert v._hint_lbl.parentWidget() is stage, "顶部提示应回画布格"
        # W110②（参考图）：翻页圆钮在画布左右侧列垂直居中，不与画布相交
        eg_prev = v.btn_edge_prev.geometry()
        eg_next = v.btn_edge_next.geometry()
        assert eg_prev.right() <= cg.left() and eg_next.left() >= cg.right(), \
            (f"翻页钮不得压在图上：prev={eg_prev} canvas={cg} next={eg_next}")
        # W134 ④（用户 15:27）：翻页箭头统一为自绘 _NavButton（42px 圆形/条内 30px）
        assert isinstance(v.btn_edge_prev, V._NavButton)
        assert isinstance(v.btn_edge_next, V._NavButton)
        assert isinstance(v.btn_prev, V._NavButton)
        assert v.btn_edge_prev.text() == "" and v.btn_next.text() == "", \
            "箭头应为自绘 chevron，不得再用文字字符"
        assert v.btn_edge_prev.size().width() == 42, v.btn_edge_prev.size()
        assert v.btn_edge_next.size().width() == 42
        # 悬浮任务条：H 键/菜单一键隐藏+恢复；自动隐藏定时器 2.5s
        assert v._dock_hide_ms == 2500
        # W142：到这里 show 后大概率已超 2.5s（自动隐藏是产品设计），先唤醒
        # 再进 toggle 块，避免负载高时被自家自动隐藏打红。
        v._wake_dock()
        assert v.float_dock.isVisible(), "初始任务条应可见"
        v._toggle_dock()
        assert not v.float_dock.isVisible(), "_toggle_dock 应隐藏任务条"
        v._toggle_dock()
        for _ in range(3):
            app.processEvents()
        assert v.float_dock.isVisible() and not v._dock_manual_hide, \
            "再按一次应恢复显示"
        v._fade_dock()
        from PySide6.QtTest import QTest
        QTest.qWait(320)                      # 180ms 淡出动画走完
        app.processEvents()
        assert not v.float_dock.isVisible(), "淡出完成后应隐藏任务条"
        v._wake_dock()
        for _ in range(3):
            app.processEvents()
        assert v.float_dock.isVisible(), "鼠标移动/_wake_dock 应唤醒任务条"

        # ---- ③ 适应窗口按纯画布可视区计算（底栏不占画布格） ----
        v.fit_window()
        disp = v.canvas.displayed_size          # property（W110：原误写成调用）
        want = max(min(v.canvas.width() / disp.width(),
                       v.canvas.height() / disp.height()), 1e-4)
        assert abs(v.canvas.scale - want) < 1e-6, \
            f"fit_window 应按画布自身尺寸：scale={v.canvas.scale} want={want}"
        assert disp.height() * v.canvas.scale <= v.canvas.height() + 1, \
            "适应窗口后图高不应超过画布可视区高（底栏在画布之外）"

        # 长图按宽度铺满画布（可上下滚动），提示可见
        long_src = make_src("w110_long.png", (180, 900))
        assert v.open(long_src), "长图 open 失败"
        assert v.wait_loaded(), "长图异步打开超时"
        for _ in range(3):
            app.processEvents()
        assert v.canvas.is_long_image(), "180×900 应判为长图"
        d2 = v.canvas.displayed_size
        assert abs(v.canvas.scale * d2.width() - v.canvas.width()) <= 2, \
            "长图应按画布宽度铺满"
        assert v.lbl_fit_hint.isVisible(), "长图应显示铺满提示"

        # ---- ① 主题切换即时生效：widget 级 QSS/画布底/提示色随主题重建 ----
        assert tm.apply(app, "light"), "apply(light) 失败"
        from PySide6.QtGui import QColor as _QC
        card_l = TL.COLORS.get("bg-card", "").lower()
        rgb_l = "%d,%d,%d" % (_QC(card_l).red(), _QC(card_l).green(),
                              _QC(card_l).blue())
        # W157：条体改 bg-card **hex 直写**（HEAD 靠 _rgba("bg-card") 附带的
        # "255,255,255" 子串已不存在）——hex/RGB 双认，语义仍是「已重建为浅色」。
        _dock_ss = v.float_dock.styleSheet().lower()
        assert card_l and (rgb_l in _dock_ss or card_l in _dock_ss), \
            f"切浅色后悬浮任务条 QSS 应重建为浅色 bg-card：{card_l}"
        canvas_l = TL.COLORS.get("canvas", "").lower()
        assert v.canvas._bg.name() == canvas_l, \
            f"画布底应随浅色：{v.canvas._bg.name()} != {canvas_l}"
        assert TL.COLORS.get("bg-overlay", "").lower() \
            in v._hint_lbl.styleSheet().lower(), "顶部提示条未随主题重建"
        assert TL.COLORS.get("fg-2", "").lower() \
            in v.strip._hint.styleSheet().lower(), "胶片条提示色未随主题重建"
        assert TL.COLORS.get("fg-muted", "").lower() \
            in v.lbl_fit_hint.styleSheet().lower(), "长图提示色未随主题重建"

        # 恢复深色后应重建为深色令牌
        assert tm.apply(app, "dark"), "恢复深色失败"
        card_d = TD.COLORS.get("bg-card", "").lower()
        rgb_d = "%d,%d,%d" % (_QC(card_d).red(), _QC(card_d).green(),
                              _QC(card_d).blue())
        assert (rgb_d in v.float_dock.styleSheet().lower()
                or card_d in v.float_dock.styleSheet().lower()), \
            "恢复深色后悬浮任务条未重建"

        # 注销后切换不再重建；手动刷新可恢复（register/注销链路）
        unreg = v._unreg_theme
        assert tm.apply(app, "light"), "再切浅色失败"
        unreg()
        assert tm.apply(app, "dark"), "注销后切深色失败"
        assert (rgb_l in v.float_dock.styleSheet().lower()
                or card_l in v.float_dock.styleSheet().lower()), \
            "注销后不应再收到通知重建"
        v._on_theme_changed()          # 手动按当前（深色）刷新
        assert (rgb_d in v.float_dock.styleSheet().lower()
                or card_d in v.float_dock.styleSheet().lower()), \
            "手动刷新后应回到深色令牌"
    finally:
        # 无论断言成败复原深色（与 test_theme_w92 同规约），不污染后续用例
        tm.apply(QApplication.instance(), "dark")
        v.close()
    print("[W110] 主题即时生效 + 看图页底栏入布局/纯画布适配通过 ✔")


def test_w110_media_window_theme():
    """W109/W110①：MediaWindow（看图/编辑窗）主题化背景。
    - 两套 qss 源与两套 generated 都含 QWidget#mediaWindow 规则；
    - 窗口 objectName 已命名；
    - offscreen 渲染采样窗口左缘空白区像素：浅色不得黑底、深色不得白底
      （read_image 投递层会串图，结论以像素数据为准）。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import os
    from design import theme_manager as tm
    from editor_ui import MediaWindow

    here = os.path.dirname(os.path.abspath(__file__))
    for name in ("theme.qss", "theme_light.qss",
                 "theme.generated.qss", "theme_light.generated.qss"):
        with open(os.path.join(here, "design", name), encoding="utf-8") as f:
            txt = f.read()
        assert "QWidget#mediaWindow" in txt, \
            f"{name} 缺 QWidget#mediaWindow 窗口底规则"

    def _lum(px) -> float:
        return 0.2126 * px[0] + 0.7152 * px[1] + 0.0722 * px[2]

    mw = None
    try:
        for theme in ("light", "dark"):
            assert tm.apply(app, theme), f"apply({theme}) 失败"
            mw = MediaWindow()
            assert mw.objectName() == "mediaWindow", \
                f"MediaWindow 未命名：{mw.objectName()!r}"
            mw.resize(640, 480)
            mw.show()
            for _ in range(6):
                app.processEvents()
            img = mw.grab().toImage()
            # 左缘一列（顶栏以下、底缘以上）采样窗口底，避开居中空态控件
            ys = [int(48 + i * (img.height() - 60) / 12) for i in range(12)]
            lums = [_lum([img.pixelColor(4, y).red(),
                         img.pixelColor(4, y).green(),
                         img.pixelColor(4, y).blue()]) for y in ys]
            med = sorted(lums)[len(lums) // 2]
            if theme == "light":
                assert med > 150, \
                    f"浅色看图窗应浅底（左缘中位亮度 {med:.0f} ≤ 150，疑黑底）"
            else:
                assert med < 80, \
                    f"深色看图窗应深底（左缘中位亮度 {med:.0f} ≥ 80，疑白底）"
            mw.close()
            mw = None
            for _ in range(3):
                app.processEvents()
    finally:
        if mw is not None:
            mw.close()
        tm.apply(QApplication.instance(), "dark")
    print("[W110] MediaWindow 主题化背景（qss 规则 + 双主题像素采样）通过 ✔")


def test_w133_summary_bar():
    """1.3.3 ③：批跑完原地给结论 + 三个动作（开目录 / 导出清单 / 重试失败项）。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import batch_queue
    win = MainWindow()
    win.show()
    outdir = os.path.join(WORK, "w133_out")
    os.makedirs(outdir, exist_ok=True)
    for f in os.listdir(outdir):
        try:
            os.remove(os.path.join(outdir, f))
        except OSError:
            pass
    try:
        src1 = make_src("w133_a.png")
        src2 = make_src("w133_b.png")
        win.add_paths([src1, src2])
        assert len(win.rows) == 2, f"队列应有 2 项，实际 {len(win.rows)}"

        # 模拟一批跑完：1 张成功 + 1 张失败
        r0, r1 = win.rows
        r0.status = "完成"
        r0.dst = os.path.join(outdir, "w133_a.jpg")
        r0.src_size = 5000
        r0.dst_size = 1000
        r1.status = "失败"
        r1.message = "写入被拒绝：目标文件正被占用（PermissionError）"
        win._refresh_table()
        for _ in range(3):
            app.processEvents()

        # ① 摘要条出现：结论胶囊 + 文案 + 失败胶囊
        assert win.summaryBar.isVisible(), "批跑完后摘要条应出现"
        assert win.chip_summary.text() == "有失败", win.chip_summary.text()
        assert win.chip_fail.isVisible(), "有失败时应显示失败胶囊"
        assert win.chip_fail.text() == "失败 1 张", win.chip_fail.text()
        assert "成功 1 张" in win.lbl_summary.text(), win.lbl_summary.text()
        assert "省" in win.lbl_summary.text(), win.lbl_summary.text()

        # ② 失败行的人话原因 + 建议（tooltip），原文不丢
        cell = win.table.item(1, 3)
        assert cell is not None, "失败行状态格缺失"
        assert cell.text().startswith("✗ 失败"), cell.text()
        tip = cell.toolTip()
        assert "原因：" in tip and "建议：" in tip, tip
        assert "原始信息：" in tip and "PermissionError" in tip, tip

        # ③ 失败胶囊＝只看失败行；再点一次恢复
        win._locate_failed()
        for _ in range(3):
            app.processEvents()
        assert win._failed_only is True
        assert win.table.isRowHidden(0) is True, "成功行应被隐藏"
        assert win.table.isRowHidden(1) is False, "失败行应保留"
        assert "只看失败行" in win.statusBar().currentMessage(), \
            win.statusBar().currentMessage()
        win._locate_failed()
        for _ in range(3):
            app.processEvents()
        assert win._failed_only is False
        assert win.table.isRowHidden(0) is False, "恢复后应显示全部行"

        # ④ 导出清单：CSV 落在输出目录，表头 + 每行状态 + 失败原因
        win._export_manifest()
        csvs = [f for f in os.listdir(outdir) if f.startswith("nkart_manifest_")]
        assert len(csvs) == 1, f"应导出 1 个清单文件，实际 {csvs}"
        with open(os.path.join(outdir, csvs[0]), encoding="utf-8-sig") as fh:
            lines = fh.read().splitlines()
        assert "状态" in lines[0] and "失败原因" in lines[0], lines[0]
        assert len(lines) == 3, f"表头 + 2 行，实际 {len(lines)} 行：{lines}"
        assert any("完成" in ln for ln in lines[1:]), lines
        assert any("失败" in ln and "被占用" in ln for ln in lines[1:]), lines
        assert any("写不进去" in ln for ln in lines[1:]), lines

        # ⑤ 重试失败项：只动失败行，已完成行原样不动
        q = batch_queue.BatchQueue()
        task = batch_queue.Task(row=1, src=src2, dst="", state=batch_queue.FAILED)
        q.add(task)
        win._queue = q
        win._pump_queue = lambda: None        # 只看状态迁移，不真跑
        win._retry_failed()
        assert win.rows[1].status == "排队中", win.rows[1].status
        assert win.rows[0].status == "完成", "已完成行不该被重试"
        assert task.state == batch_queue.WAITING, task.state
        assert task.attempts == 0, task.attempts
        assert win._failed_only is False, "重试后应恢复显示全部行"

        # ⑥ 清空队列后摘要条收起
        win.clear_list()
        for _ in range(3):
            app.processEvents()
        assert win.summaryBar.isVisible() is False, "清空后摘要条应收起"
    finally:
        win.close()
        app.processEvents()
    print("[W133-③] 完成摘要条（结论/失败定位/导出清单/重试失败项）通过 ✔")

def test_w134_titlebar():
    """W134 ③：顶栏单行 40px（模式·文件名 / 看图|编辑 / 批量处理 / 三键），
    提示文字移出、按钮区命中 HTCLIENT、标题区命中 HTCAPTION、中间省略保全文。"""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QLabel, QWidget
    from editor_ui import MediaWindow
    app = QApplication.instance()
    mw = MediaWindow()
    try:
        mw.show()
        for _ in range(5):
            app.processEvents()
        tb = mw.findChild(QWidget, "titleBar")
        assert tb is not None, "缺 QWidget#titleBar"
        assert tb.height() == 40 and tb.y() == 0, \
            f"顶栏应 40px 置顶：y={tb.y()} h={tb.height()}"
        # W134 ③（用户 15:28 参考图）：标题只显示文件名，不再带「模式 · 」前缀
        assert mw.lbl_file.text() == "未打开图片", mw.lbl_file.text()
        assert mw.lbl_file.toolTip() == mw.lbl_file.text(), "tooltip 应为完整文本"
        assert tb.findChild(QWidget, "titleLogo") is None, "logo 应已移除"
        # 提示文字不再占顶栏
        tips = [l.text() for l in tb.findChildren(QLabel)]
        assert not any("看图保留视口" in t for t in tips), f"提示仍在顶栏：{tips}"
        # W238/W241：顶栏终态 = 文件名 + 主题胶囊 + 关于 + 窗控；
        # 看图|编辑 分段与顶栏批量钮已移除（批量/编辑入口在看图悬浮条）。
        for b in (mw.theme_switch, mw.btn_min, mw.btn_max, mw.btn_close,
                  mw.btn_about):
            assert tb.isAncestorOf(b), f"{b.objectName()} 不在顶栏内"
        assert not hasattr(mw, "btn_view") and not hasattr(mw, "btn_edit")
        assert not hasattr(mw, "btn_batch")
        ts = mw.theme_switch.mapTo(mw, QPoint(mw.theme_switch.width() // 2,
                                              mw.theme_switch.height() // 2))
        assert mw._hit_test(ts) == 1, "主题胶囊应 HTCLIENT（W238 回归）"
        # 命中：标题拖拽区 HTCAPTION(2)、按钮区 HTCLIENT(1)
        assert mw._hit_test(QPoint(200, 20)) == 2, "标题区应 HTCAPTION"
        bc = mw.btn_close.mapTo(mw, QPoint(8, 8))
        assert mw._hit_test(bc) == 1, "关闭按钮应 HTCLIENT（普通点击）"
        # W162 修（Chief 方案1+2 回归）：关于按钮曾漏出透传名单 → 标题区
        # y<40 判 HTCAPTION → 客户区零事件（hover/点击全死，点下变拖窗）。
        ab = mw.btn_about.mapTo(mw, QPoint(mw.btn_about.width() // 2,
                                           mw.btn_about.height() // 2))
        assert mw._hit_test(ab) == 1, "关于按钮应 HTCLIENT（W162 回归）"
        assert mw._hit_test(QPoint(1, 200)) == 10, "左边框应 HTLEFT(10)"
        assert mw._hit_test(QPoint(500, mw.height() - 2)) == 15, \
            "下边框应 HTBOTTOM(15)"
        # 离屏不动真实窗口样式
        assert mw._custom_frame is False, "离屏测试不应改真实窗口样式"
        # 打开图片：标题 = 仅文件名（模式由分段按钮表达）
        src = make_src("w134_title.png", (240, 180))
        assert mw.open(src) and mw.wait_loaded(), "打开失败"
        for _ in range(3):
            app.processEvents()
        assert mw.lbl_file.text() == "w134_title.png", mw.lbl_file.text()
        mw.set_mode("edit")
        for _ in range(3):
            app.processEvents()
        assert mw.lbl_file.text() == "w134_title.png", mw.lbl_file.text()
        assert mw._mode == "edit" and mw.stack.currentWidget() is mw.page
        # 关闭钮仍能关窗（旧断言兼容；WA_DeleteOnClose 延迟销毁，先断言再放事件）
        mw.btn_close.click()
        assert not mw.isVisible(), "关闭钮应隐藏窗口"
    finally:
        mw = None      # WA_DeleteOnClose：交给事件循环回收，勿再访问
        app.processEvents()
    print("[W134-③] 看图窗顶栏合一（40px 单行/拖拽命中/模式·文件名）通过 ✔")


def test_w131_empty_usable():
    """W131：空态可点 + 高 DPI 标题栏命中（旧实现判红 / 新实现判绿）。"""
    from PySide6.QtCore import QPoint, QRect, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton
    import title_frame
    from editor_ui import MediaWindow
    app = QApplication.instance()

    # --- 1) 物理屏幕坐标 → 客户区逻辑坐标（DPR 2.0 / 1.5 / 1.0） ---
    # 2x 屏：客户区屏幕原点物理 (640,230)，窗口逻辑 1280x860；「打开图片…」按钮
    # 逻辑中心 (640,433) → 物理 (1920,1096)。
    dpr, ox, oy, w, h = 2.0, 640, 230, 1280, 860
    # 旧实现＝把物理坐标直接当 Qt 逻辑全局坐标：局部 (1920-320, 1096-115)
    assert title_frame.hit_test_rect(1920 - 320, 1096 - 115, w, h, False, []) \
        == title_frame.HTBOTTOMRIGHT, "旧实现(未除 DPR)点窗内中部应被误判成右下缩放角"
    assert title_frame.screen_to_client(1920, 1096, ox, oy, dpr) == (640, 433)
    assert title_frame.hit_test_rect(640, 433, w, h, False, []) == title_frame.HTCLIENT
    # 1.5x 屏：标题栏「看图」按钮逻辑中心 (1105,20) → 物理 (1658,30)
    assert title_frame.hit_test_rect(1658, 30, w, h, False, []) == title_frame.HTRIGHT
    assert title_frame.screen_to_client(1658, 30, 0, 0, 1.5) == (1105, 20)
    assert title_frame.hit_test_rect(1105, 20, w, h, False, [(1090, 8, 64, 26)]) \
        == title_frame.HTCLIENT
    assert title_frame.screen_to_client(100, 50, 20, 10, 1.0) == (80, 40)

    # --- 2) 空态（W185 方案 A）：按钮在窗内、无遮挡、合成点击真的触发回调 ---
    from PySide6.QtCore import QSettings
    import tempfile
    _tmpdir = tempfile.mkdtemp(prefix="w185_")
    _ini = os.path.join(_tmpdir, "recent.ini")
    _old_rs = MediaWindow._recent_settings
    # 隔离 QSettings：最近打开落临时 ini，不污染真实注册表/不受历史记录干扰
    MediaWindow._recent_settings = staticmethod(
        lambda: QSettings(_ini, QSettings.Format.IniFormat))
    mw = None
    try:
        mw = MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        for _ in range(5):
            app.processEvents()
        assert mw.stack.currentWidget() is mw._empty, "无图启动应在空态页"
        page = mw._empty
        # W185（方案 A）：唯一主 CTA + 两个幽灵入口；文案取 property（子 QLabel 无聚合 text）
        btns = page.findChildren(QPushButton)
        by_text = {b.property("emptyBtnText"): b for b in btns}
        assert set(by_text) == {"选择图片", "打开文件夹", "批量处理"}, set(by_text)
        assert not any("…" in str(n) for n in by_text), by_text
        # 页内文案（规格 §2）：拖放卡标题/副标/eyebrow + 页面标题
        from PySide6.QtWidgets import QLabel as _QL, QFrame as _QF
        ltexts = [l.text() for l in page.findChildren(_QL)]
        for want_t in ("开始处理图片", "拖放图片或文件夹到这里",
                       "拖到窗口任意位置", "打开图片"):
            assert any(want_t in x for x in ltexts), (want_t, ltexts)
        assert not any("最近打开" in x for x in ltexts), \
            "无历史时最近打开应整块隐藏"
        # 品牌锚点：定稿竖版 lockup（浅/深配对）高 140，副标已在图内
        brand_lbl = page.findChild(_QL, "emptyBrand")
        assert brand_lbl is not None and not brand_lbl.pixmap().isNull(), \
            "空态品牌 lockup 未加载"
        assert brand_lbl.pixmap().height() == 140, brand_lbl.pixmap().height()
        # 拖放卡 760 宽 + 主按钮 44 / 次按钮 42
        drop = page.findChild(_QF, "emptyDropFrame")
        assert drop is not None, "emptyDropFrame 缺失"
        # 宽屏固定 760；小屏（offscreen 800）按 W185 窄屏兜底收窄到 ≥600
        assert 600 <= drop.width() <= 760, drop.width()
        dt = page.findChild(_QL, "emptyDropTitle")
        assert dt is not None and dt.text() == "拖放图片或文件夹到这里", \
            getattr(dt, "text", lambda: None)()
        assert by_text["选择图片"].height() == 44, \
            f"主按钮应高44: {by_text['选择图片'].height()}"
        for _n in ("打开文件夹", "批量处理"):
            assert by_text[_n].height() == 42, \
                f"次按钮应高42: {_n} {by_text[_n].height()}"
        # W185：自定义子布局的按钮最小宽由布局提示回填（防主钮 80 宽截「选择图片」）
        for _n, _b in by_text.items():
            _lay = _b.layout()
            assert _lay is not None, _n
            _need = _lay.sizeHint().width()
            assert _b.minimumWidth() >= _need, (_n, _b.minimumWidth(), _need)
            assert _b.width() >= _need, (_n, _b.width(), _need)
        # 验收①：主 1 实心 @brand，次 2 中性描边 @line（W185 新设计；三卡等权判红）
        # QSS 挂在 #emptyRoot 级联（设计规格：QSS 不用 !important），按钮自身
        # styleSheet() 为空 → 从 root QSS 里抽规则断言
        from design import theme_manager as _tm
        _col = _tm.modules().COLORS
        prim = page.findChildren(QPushButton, "emptyCardBtnPrimary")
        neu = page.findChildren(QPushButton, "emptyCardBtn")
        assert len(prim) == 1 and len(neu) == 2, (len(prim), len(neu))
        _root = page if page.objectName() == "emptyRoot" \
            else page.findChild(_QF, "emptyRoot")
        assert _root is not None, "emptyRoot 缺失"
        _qss = _root.styleSheet()

        def _rule(sel):
            i = _qss.find(sel)
            assert i >= 0, f"QSS 缺规则 {sel}"
            j = _qss.find("}", i)
            return _qss[i:j].lower()

        _brand = _col.get("brand", "").lower()
        _prim_rule = _rule("QPushButton#emptyCardBtnPrimary{")
        assert _brand and _brand in _prim_rule, \
            f"主按钮应为实心 @brand: {_prim_rule[:160]}"
        _line = _col.get("line", "").lower()
        _neu_rule = _rule("QPushButton#emptyCardBtn{")
        assert _line and _line in _neu_rule, \
            f"次按钮应为中性描边 @line: {_neu_rule[:160]}"
        assert _brand not in _neu_rule, "中性按钮不得混入 brand 实心"
        # 三快捷键（W185 条件项）：Ctrl+O / Ctrl+Shift+O / Ctrl+B 真实绑定
        scs = getattr(mw, "_empty_shortcuts", {})
        assert set(scs) == {"Ctrl+O", "Ctrl+Shift+O", "Ctrl+B"}, set(scs)
        wr = mw.rect()
        for b in btns:
            _nm = b.property("emptyBtnText")
            assert b.isVisible(), f"{_nm} 应可见"
            p = b.mapTo(mw, QPoint(0, 0))
            r = QRect(p.x(), p.y(), b.width(), b.height())
            assert wr.contains(r), f"{_nm} 超出窗口: {r} vs {wr}"
            got = QApplication.widgetAt(b.mapToGlobal(b.rect().center()))
            assert got is b or (got is not None and b.isAncestorOf(got)), \
                f"{_nm} 被遮挡，命中的是 {got}"
        hits = []
        mw._pick_file = lambda: hits.append("file")
        mw._pick_folder = lambda: hits.append("folder")
        mw.on_batch = lambda: hits.append("batch")
        for label in ("选择图片", "打开文件夹", "批量处理"):
            QTest.mouseClick(by_text[label], Qt.MouseButton.LeftButton)
            app.processEvents()
        assert hits == ["file", "folder", "batch"], hits
        # W131 接线保留：btn_empty_batch 属性仍在且指向「批量处理」
        assert mw.btn_empty_batch is by_text["批量处理"], mw.btn_empty_batch
        # --- W185 快捷键触发 + 最近打开（第二窗口：类级替换回调后构造，确保
        #     QShortcut/按钮 connect 到桩；QSettings 已隔离到临时 ini）---
        mw = None
        app.processEvents()
        hits2 = []
        _saved_cb = (MediaWindow._pick_file, MediaWindow._pick_folder,
                     MediaWindow._open_batch)
        MediaWindow._pick_file = lambda self: hits2.append("file")
        MediaWindow._pick_folder = lambda self: hits2.append("folder")
        MediaWindow._open_batch = lambda self: hits2.append("batch")
        mw2 = None
        try:
            mw2 = MediaWindow()
            mw2.resize(1280, 860)
            mw2.show()
            for _ in range(5):
                app.processEvents()
            scs2 = getattr(mw2, "_empty_shortcuts", {})
            assert set(scs2) == {"Ctrl+O", "Ctrl+Shift+O", "Ctrl+B"}, set(scs2)
            for k in ("Ctrl+O", "Ctrl+Shift+O", "Ctrl+B"):
                scs2[k].activated.emit()
            app.processEvents()
            assert hits2 == ["file", "folder", "batch"], hits2
            # 无历史：最近打开块不构建（整块隐藏）
            assert mw2._empty_recent_block is None, "无历史时最近打开应整块隐藏"
            # 记录后可见（标题/名称/元信息），去重置顶、上限 5
            rec = make_src("w185_recent.png", (160, 120))
            mw2._recent_record(rec, "file")
            blk = mw2._build_empty_recent()
            assert blk is not None, "有历史时应构建最近打开块"
            rtexts = [l.text() for l in blk.findChildren(_QL)]
            assert "最近打开" in rtexts, rtexts
            assert any("w185_recent" in x for x in rtexts), rtexts
            mw2._recent_record(rec, "file")     # 去重：仍只有 1 条
            assert len(mw2._recent_load()) == 1, mw2._recent_load()
            for i in range(7):
                mw2._recent_record(make_src(f"w185_r{i}.png", (40, 40)), "file")
            got = mw2._recent_load()
            assert len(got) == 5, len(got)
            assert got[0]["path"].endswith("w185_r6.png"), got[0]
            assert all(x["path"] != os.path.abspath(rec) for x in got), \
                "超过上限应淘汰最旧记录"
        finally:
            MediaWindow._pick_file, MediaWindow._pick_folder, \
                MediaWindow._open_batch = _saved_cb
            mw2 = None
            app.processEvents()
    finally:
        MediaWindow._recent_settings = _old_rs
        mw = None
        app.processEvents()

    # --- 3) 看图态：悬浮任务条居中于可视画面底部、翻页箭头完整在窗内 ---
    mw = MediaWindow()
    try:
        mw.resize(1280, 860)
        mw.show()
        for _ in range(5):
            app.processEvents()
        src = make_src("w131_view.png", (320, 240))
        assert mw.open(src) and mw.wait_loaded(), "打开失败"
        for _ in range(10):
            app.processEvents()
        v = mw.viewer
        stage = v._stage
        sw, sh = stage.width(), stage.height()
        fg = v.float_dock.geometry()
        assert fg.width() > 0 and fg.height() > 0, fg
        assert fg.left() >= 0 and fg.top() >= 0 and fg.right() <= sw \
            and fg.bottom() <= sh, f"悬浮条超出可视区: {fg} vs {sw}x{sh}"
        assert abs((fg.left() + fg.width() / 2) - sw / 2) <= 2, \
            f"悬浮条应水平居中: {fg.left() + fg.width() / 2:.1f} vs {sw / 2:.1f}"
        assert 0 <= sh - fg.bottom() <= 32, \
            f"悬浮条应贴可视区底部: bottom={fg.bottom()} sh={sh}"
        for b in (v.btn_edge_prev, v.btn_edge_next):
            p = b.mapTo(stage, QPoint(0, 0))
            r = QRect(p.x(), p.y(), b.width(), b.height())
            assert QRect(0, 0, sw, sh).contains(r), f"翻页箭头被裁: {r} vs {sw}x{sh}"
            assert p.x() <= 24 or (sw - r.right()) <= 24, f"箭头应贴缘内侧: {r}"
        # W142 连跑红灯②（run9）：高负载下 2.5s 自动隐藏后 widgetAt 穿透到
        # ImageCanvas。先唤醒再取点。W238/W241：批量入口改到悬浮条「⧉ 批量」。
        v._wake_dock()
        for _ in range(3):
            app.processEvents()
        fb = mw.viewer.btn_float_batch
        bc = fb.mapToGlobal(fb.rect().center())
        got = QApplication.widgetAt(bc)
        assert got is fb or (got is not None and fb.isAncestorOf(got)), got
        for (ww, hh) in ((900, 640), (640, 480)):
            mw.resize(ww, hh)
            for _ in range(8):
                app.processEvents()
            sw, sh = stage.width(), stage.height()
            fg = v.float_dock.geometry()
            assert fg.left() >= 0 and fg.top() >= 0 and fg.right() <= sw \
                and fg.bottom() <= sh, f"缩窗 {ww}x{hh} 后悬浮条超出: {fg} vs {sw}x{sh}"
            assert abs((fg.left() + fg.width() / 2) - sw / 2) <= 2, fg
    finally:
        mw = None
        app.processEvents()
    print("[W131] 空态可点 + 高 DPI 标题栏命中 + 悬浮条/箭头几何通过 ✔")


def test_w132_rev3_visual():
    """W132 rev3 视觉精修（用户 18:42 三截图）：
    ① 翻页圆钮 42×42 正圆（旧：全局 QPushButton min-height 压成 42×30 椭圆）；
    ② 顶栏「看图|编辑」54×26 小圆角矩形（旧 64×38）；
    ③ 悬浮任务条整条浅灰圆角底板真的画出来（WA_StyledBackground），四周均匀内边距。"""
    app = QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtCore import Qt
    import viewer as V
    import editor_ui as EU
    from PySide6.QtWidgets import QWidget

    src = make_src("w132_visual.png", (320, 240))
    v = V.ImageViewer()
    v.show()
    v.resize(1100, 700)
    try:
        assert v.open(src) and v.wait_loaded()
        v._set_dock_visible(True)
        v._dock_timer.stop()
        for _ in range(10):
            app.processEvents()
        # ① 正圆：宽高必须相等且 = 42（旧实现 42×30）
        for b in (v.btn_edge_prev, v.btn_edge_next):
            assert b.width() == 42 and b.height() == 42, \
                f"翻页圆钮应为 42×42 正圆：{b.width()}x{b.height()}"
            assert b.sizeHint().width() == b.sizeHint().height() == 42
        for b in (v.btn_prev, v.btn_next):
            # W259 P1-1：条内按钮收口到 30 小档（原 W157 32），与 zoom 等钮同高
            assert b.width() == b.height() == 30, (b.width(), b.height())
        # ③ 底板：开启 WA_StyledBackground 且实际抓图有浅灰底（非全透明、非纯白）
        dock = v.float_dock
        assert dock.testAttribute(Qt.WidgetAttribute.WA_StyledBackground), \
            "floatDock 未开启 WA_StyledBackground → QSS 底板不会绘制"
        # 用整窗抓图判断（单独 dock.grab() 会把圆角外也填成底色）
        img = v.grab().toImage()
        dp = dock.mapTo(v, QPoint(0, 0))
        mid_top = img.pixelColor(dp.x() + dock.width() // 2, dp.y() + 3)
        corner = img.pixelColor(dp.x() + 1, dp.y() + 1)
        outside = img.pixelColor(dp.x() - 5, dp.y() + 3)   # 圆角外背景
        # W157 ③ 整改稿：条体走 @bg-card + 发丝边 + 柔影（_bar_qss ①）。
        from PySide6.QtGui import QColor as _QC
        from design import tokens as _tok_mod
        _bg_card = _QC(_tok_mod.COLORS["bg-card"])
        # W159 修（2026-12-22 03:13，红灯根因见 pi_test\probe_w132_repro.py）：
        # btn_ocr「提取文字」加宽悬浮条（941→1031，条左缘 79→34）后，
        # outside 采样点 (dp-5) 落到画布左界外的舞台条带上，且圆角外 1px
        # 处有 W157① 柔影衰减区——corner==outside 的等色前提不再恒成立
        # （红灯 #ededed vs #eeeeee，产品像素无恙）。
        # 回归点不变：圆角外必须透出背景（≠底板色 bg-card），方角回归仍能抓。
        assert corner != _bg_card, \
            f"圆角外应透出背景而非底板色 {_bg_card.name()}：{corner.name()}"
        assert mid_top != outside, "底板区域应盖住画布底（底板没画出来）"
        assert mid_top == _bg_card, \
            f"底板应是 bg-card 令牌色 {_bg_card.name()}，实际 {mid_top.name()}"
        m = dock.layout().contentsMargins()
        assert m.left() == m.right() and m.top() == m.bottom(), \
            f"底板四周内边距应均匀：{m.left()},{m.top()},{m.right()},{m.bottom()}"
        for bar in (v.ctl_bar, v.tool_bar):
            bm = bar.layout().contentsMargins()
            assert (bm.left(), bm.top(), bm.right(), bm.bottom()) == (0, 0, 0, 0), \
                "ctl_bar/tool_bar 自身 margin 应清零（内边距由底板统一给）"
        # ② 顶栏分段：54×26 小圆角矩形
        mw = EU.MediaWindow()
        try:
            mw.show()
            for _ in range(5):
                app.processEvents()
            # W238/W241：顶栏终态没有看图|编辑分段槽/批量钮，改为品牌主题胶囊
            from PySide6.QtWidgets import QFrame as _QF
            assert (mw.theme_switch.width(), mw.theme_switch.height()) == (68, 28), \
                f"W254：主题胶囊应为 68×28：{mw.theme_switch.size()}"
            assert mw.theme_switch.objectName() == "themeSwitch"
            assert not hasattr(mw, "btn_view") and not hasattr(mw, "btn_edit")
            assert mw.findChild(_QF, "segTrack") is None, \
                "旧看图|编辑分段槽应已移除"
            assert mw.findChild(_QF, "titleSep") is None, \
                "旧分段竖线 titleSep 应已移除"
            assert mw.btn_about.height() == 30, \
                f"W254：关于按钮应 30 高：{mw.btn_about.height()}"
            tb = mw.findChild(QWidget, "titleBar")
            assert tb.height() == 40, tb.height()
            assert tb.isAncestorOf(mw.theme_switch) and tb.isAncestorOf(mw.btn_about)
        finally:
            mw.close()
            mw = None
            app.processEvents()
    finally:
        v.close()
        v = None
        app.processEvents()
    print("[W132-rev3] 正圆翻页钮/小分段框/浅灰底板 通过 ✔")


def test_w133_rev4_polish():
    """W133 rev4（用户 18:44/18:48 反馈）：
    A 胶片条改圆角磨砂底板 + 滚动条隐藏 + 高度收紧；
    B 悬停放大预览黑边去除（旧：ToolTip 窗口无 alpha 合成，四周透黑）；
    C 缩略图生成源按 140×DPR×1.5 取（缓存键不含尺寸红线不变）；
    D 左右翻页圆钮同一套规格（浅灰正圆 + 主题色 chevron），底板 token 同源。"""
    app = QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter, QColor, QPixmap
    from PySide6.QtWidgets import QScrollBar
    import viewer as V
    from design import theme_manager as tm
    prev_theme = tm.current() if hasattr(tm, "current") else "light"
    tm.apply(app, "light")

    src = make_src("w133_polish.png", (400, 300))
    v = V.ImageViewer()
    v.show()
    v.resize(1100, 700)
    try:
        assert v.open(src) and v.wait_loaded()
        strip = v.strip
        strip.set_files([src], select=src)
        for _ in range(20):
            app.processEvents()
        # ---- A：胶片条圆角磨砂底板 / 滚动条隐藏 / 高度收紧 ----
        assert strip.objectName() == "filmStrip"
        assert strip.testAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        qss = strip.styleSheet()
        assert "border-radius: 16px" in qss and "rgba(" in qss, qss
        assert "QScrollBar:horizontal" in qss
        assert (strip._scroll.horizontalScrollBarPolicy()
                == Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        assert (strip._scroll.verticalScrollBarPolicy()
                == Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        cell_px = strip._THUMB_PX + 2 * V._ThumbCell._PAD
        assert strip._scroll.height() == cell_px + 4, \
            f"滚动区高度应收紧到 cell+4：{strip._scroll.height()} vs {cell_px + 4}"
        # W186（看图细节优化 §3.2）：档位按钮进 34 高浅灰槽，段 34×28，统一分段模板
        from PySide6.QtWidgets import QLabel as _QL, QFrame as _QF
        tt = strip.findChild(_QF, "thumbTrack")
        assert tt is not None and tt.height() == 34, "缩略图档位槽缺失或非 34 高"
        for b in strip._size_btns.values():
            assert (b.width(), b.height()) == (34, 28), \
                f"档位按钮应为 34×28：{b.width()}x{b.height()}"
        assert strip.findChild(_QL, "thumbSizeLbl") is not None, \
            "缺 QLabel#thumbSizeLbl（W186 改 QSS 规则，切主题才刷新）"
        _fq = strip._foot.styleSheet()
        assert "QFrame#thumbTrack" in _fq and "border-radius: 9px" in _fq
        assert "font-size: 12px" in _fq and "font-weight: 700" in _fq
        img = v.grab().toImage()
        sp = strip.mapTo(v, QPoint(0, 0))
        inside = img.pixelColor(sp.x() + strip.width() // 2, sp.y() + 3)
        outside = img.pixelColor(sp.x() + strip.width() // 2, sp.y() - 3)
        corner = img.pixelColor(sp.x() + 1, sp.y() + 1)
        assert corner == outside, f"胶片条圆角外应透出窗口底：{corner.name()} vs {outside.name()}"
        assert inside != outside, "胶片条底板未画出（与背景同色）"
        assert not (inside.red() == 255 and inside.green() == 255
                    and inside.blue() == 255), f"底板不应是纯白：{inside.name()}"
        # 底板 token：W157 ③ 整改稿把悬浮任务条改为 @bg-card+发丝边，
        # 胶片条保持 @bg-sunken——两者不再同源（旧断言"同源"随整改稿作废）。
        assert f"background: {V._tok('bg-card')}" in V._bar_qss(), \
            "悬浮条底板应是 bg-card 令牌"
        assert V._rgba("bg-sunken", "#eceef3", 0.90) in qss
        # ---- B：悬停预览整窗圆角、无黑边 ----
        pv = V._HoverPreview()
        assert pv.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground), \
            "预览窗未开透明底 → 真机四周会透黑"
        pm = QPixmap(src)
        pv.set_thumb(pm, 140)
        assert (pv.width(), pv.height()) == (140, 140), (pv.width(), pv.height())
        out = QImage(140, 140, QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(QColor(0, 0, 0, 0))
        pv.render(out, QPoint(0, 0))
        c00 = out.pixelColor(1, 1)
        assert c00.alpha() == 0, f"圆角外应真正透明（旧实现为不透明黑）：{c00.getRgb()}"
        edge = out.pixelColor(3, 70)          # 圆角内侧的卡面边缘
        assert edge.alpha() > 200, f"卡面应铺满到边缘：{edge.getRgb()}"
        exp = QColor(V._tok("bg-overlay", "#ffffff"))
        assert max(abs(edge.red() - exp.red()), abs(edge.green() - exp.green()),
                   abs(edge.blue() - exp.blue())) <= 12, \
            f"卡面应为 bg-overlay 浅色（旧实现透黑）：{edge.getRgb()} vs {exp.name()}"
        pv.close()
        # ---- C：缩略图生成源边长 ----
        assert V._thumb_base_px(1.0) == 280
        assert V._thumb_base_px(1.5) == 315
        assert V._thumb_base_px(2.0) == 420, "DPR2 应取 140*2*1.5=420"
        k1 = V.FilmStrip._cache_key(src)
        old_px = strip._THUMB_PX
        strip.set_size("L" if old_px != 140 else "M")
        assert V.FilmStrip._cache_key(src) == k1, "缓存键不得含缩略图尺寸"
        strip._THUMB_PX = old_px
        # ---- D：左右翻页圆钮同一规格 ----
        import re
        for b in (v.btn_edge_prev, v.btn_edge_next):
            assert isinstance(b, V._NavButton) and b.objectName() == "edgeNav"
            assert (b.width(), b.height()) == (42, 42), (b.width(), b.height())
            assert "min-width:42px" in b.styleSheet()
            assert "min-height:42px" in b.styleSheet()
        imgs = []
        for b in (v.btn_edge_prev, v.btn_edge_next):
            gi = b.grab().toImage()
            c = gi.pixelColor(21, 4)          # 圆顶内侧底色
            imgs.append(c)
            assert not (c.red() == 0 and c.green() == 0 and c.blue() == 0), \
                f"翻页圆钮底色不应为黑：{c.name()}"
            assert c.red() > 180 and c.green() > 180 and c.blue() > 180, \
                f"亮色主题翻页圆钮应为浅灰正圆底：{c.name()}"
        assert imgs[0] == imgs[1], f"左右圆钮底色不一致：{imgs[0].name()} vs {imgs[1].name()}"
        # 风格 token：分段/档位底板 r8；W259 P1-1 悬浮条钮收口到 r6 小档
        assert "border-radius: 8px" in V._strip_page_qss()
        assert "border-radius: 6px" in V._bar_qss()
        assert "font-size: 12px" in V._bar_qss()
    finally:
        v.close()
        v = None
        app.processEvents()
        try:
            tm.apply(app, prev_theme or "light")
        except Exception:  # noqa: BLE001
            pass
    print("[W133-rev4] 胶片条底板/预览无黑边/缩略图清晰度/箭头统一 通过 ✔")


def test_w134_rev5_editor_polish():
    """W134 rev5（用户 09:52 反馈 + Chief 追加第 3 条）：
    A 编辑页「旋转 / 翻转」文字显示不全 → 按钮最小宽按文字像素兜底（_fit_btn_text）：
      亮 / 暗两套主题各完整走一遍：8 个分组里任何可见按钮都不得越出 250px 属性侧栏、
      可用宽度不得小于文字像素宽；旋转组 5 钮文案完整、等最小宽。
      （跨 DPI 缩放由 review\\w134_rev5_dpi_probe.py 覆盖。）
    B 调色拉杆方块 → 实心主题色圆点：W157 ⑤ 滑杆去白底/正圆统一——
      16×16 实心圆点 + border:none（2px 白描边随 @handle-ring 移除），
      圆角必须等于外框半宽（Qt 把 999px 在 QSlider 子控件上退化成直角方块），
      亮/暗两套一致，hover 放大到 18×18；未填充段中性灰且补 add-page
      （缺了 Qt 会把未填段画成白底块）、已填充段主题色。
    C installer.iss 按格式勾选关联（静态口径，绝不运行安装器）：[Tasks] 19 条、
      [Registry] 87 条 HKCU 全带 ValueType: string、每格式 5 行只挂
      `assoc_<ext> or associmg`、Tasks 表达式禁逗号、[UninstallRun] 35 条走
      {#ClassesRoot}，并按 Inno /TASKS 解析规则模拟 5 组命令行。"""
    app = QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtGui import QFont, QFontDatabase
    from PySide6.QtWidgets import QGroupBox, QPushButton
    import editor_ui as EU
    from design import tokens, tokens_light, theme_manager as tm

    # 离屏环境必须显式注册中文字体，否则 fontMetrics 退化成窄字体、截字断言不可信
    for fn in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
        fp = os.path.join(r"C:\Windows\Fonts", fn)
        if os.path.exists(fp):
            QFontDatabase.addApplicationFont(fp)
    fams = set(QFontDatabase.families())
    assert any(n in fams for n in ("Microsoft YaHei UI", "Microsoft YaHei")), \
        "未注册到中文字体，截字断言不可信"
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "Segoe UI"):
        if name in fams:
            app.setFont(QFont(name))
            break

    prev_theme = tm.current() if hasattr(tm, "current") else "light"
    src = make_src("w134_rev5.png", (400, 300))
    mw = EU.MediaWindow(src)
    try:
        mw.resize(1280, 860)
        mw.show()
        mw.set_mode("edit")
        page, props = mw.page, mw.page.props
        for _ in range(5):
            app.processEvents()
        assert props.width() == 250, props.width()

        # W135：任何主题都不得截字——亮 / 暗两套各完整走一遍
        for theme in ("light", "dark"):
            assert tm.apply(app, theme), "apply(%s) 失败" % theme
            for _ in range(5):
                app.processEvents()

            overflow, clipped = [], []
            for row in range(page.tools.count()):
                page.tools.setCurrentRow(row)
                props.setCurrentIndex(row)
                app.processEvents()
                cur = props.currentWidget()
                for b in cur.findChildren(QPushButton):
                    txt = b.text()
                    if not txt or not b.isVisible():
                        continue
                    tl = b.mapTo(props, b.rect().topLeft())
                    right = tl.x() + b.width()
                    adv = b.fontMetrics().horizontalAdvance(txt)
                    # QSS padding 0 12px + 1px 边框；W174：link 类按钮 padding 0 4px 且无边框
                    # W197/W199：分段(seg) 4px 无边框；开关(switch) 0px 无文字
                    if b.objectName() == "link":
                        pad, bd = 4, 0
                    else:
                        pad, bd = 12, 2
                    if b.property("seg") == "true":
                        pad, bd = 4, 0
                    if b.property("switch") == "true":
                        pad, bd = 0, 0
                    avail = b.width() - 2 * pad - bd
                    if tl.x() < 0 or right > props.width():
                        overflow.append((row, txt, tl.x(), right))
                    if adv > avail:
                        clipped.append((row, txt, b.width(), adv, avail - adv))
                for g in cur.findChildren(QGroupBox):
                    gl = g.mapTo(props, g.rect().topLeft())
                    assert gl.x() >= 0 and gl.x() + g.width() <= props.width(), \
                        "分组越出属性侧栏（%s）：%r x=%d w=%d" % (
                            theme, g.title(), gl.x(), g.width())
            assert not overflow, \
                "编辑页按钮越出 250px 属性侧栏（%s）：%s" % (theme, overflow)
            assert not clipped, "编辑页按钮文字被截（%s）：%s" % (theme, clipped)

            # 旋转 / 翻转组（W197 新壳）：5 个方向钮（rotBtn）文案完整、等最小宽
            page.tools.setCurrentRow(1)
            props.setCurrentIndex(1)
            app.processEvents()
            btns = [b for b in props.currentWidget().findChildren(QPushButton)
                    if b.objectName() == "rotBtn" and b.isVisible()]
            assert {b.text() for b in btns} == {
                "90°", "180°", "270°", "水平翻转", "垂直翻转"}, \
                [b.text() for b in btns]
            mins = {b.minimumWidth() for b in btns}
            assert len(mins) == 1, \
                "旋转组 5 钮最小宽应统一（%s）：%s" % (theme, sorted(mins))
            for b in btns:
                need = b.fontMetrics().horizontalAdvance(b.text()) + 2 * 8 + 2
                assert b.minimumWidth() >= need, \
                    "旋转钮最小宽不足以完整显示文字（%s）：%r minW=%d need=%d" % (
                        theme, b.text(), b.minimumWidth(), need)
                assert b.width() >= b.minimumWidth(), \
                    "旋转钮被布局压到最小宽以下（%s）：%r w=%d minW=%d" % (
                        theme, b.text(), b.width(), b.minimumWidth())
    finally:
        for th in list(getattr(mw.viewer, "_open_threads", [])):
            th.wait(2000)
        mw.close()
        mw.deleteLater()
        app.processEvents()
        try:
            tm.apply(app, prev_theme or "light")
        except Exception:  # noqa: BLE001
            pass

    # ---- B：滑杆手柄必须是实心主题色圆点（亮/暗两套）----
    def _rule(qss, sel):
        m = re.search(sel + r"\s*\{([^}]*)\}", qss)
        assert m, "QSS 缺规则 %s" % sel
        return m.group(1)

    def _px(body, key):
        m = re.search(key + r":\s*([0-9.]+)px", body)
        return float(m.group(1)) if m else 0.0

    for label, mod in (("light", tokens_light), ("dark", tokens)):
        qss = mod.build_qss()
        body = _rule(qss, r"QSlider::handle:horizontal")
        w, h = _px(body, "width"), _px(body, "height")
        bw, rad = _px(body, "border"), _px(body, "border-radius")
        outer = w + 2 * bw
        assert w == h and 12 <= outer <= 20, (label, w, h, bw)
        assert rad < 100, \
            "%s 手柄圆角不能用 999px（Qt 子控件会退化成直角方块）" % label
        assert abs(rad - outer / 2) <= 1, \
            "%s 手柄圆角应等于外框半宽：radius=%s outer=%s" % (label, rad, outer)
        assert "transparent" not in body, "%s 手柄必须是实心圆点" % label
        bg = re.search(r"background:\s*([^;]+);", body)
        assert bg and bg.group(1).strip().lower() == mod.COLORS["brand"].lower(), \
            "%s 手柄底色应为品牌主色：%s" % (label, bg.group(1) if bg else None)
        assert 14 <= w <= 16, \
            "%s 实心圆点直径应 14~16 逻辑px：w=%s" % (label, w)
        # W157 ⑤ 滑杆去白底（悬浮条整改稿 §3「画掉 theme 里白描边」）：
        # 旧断言「必须 2px 白描边」作废 → 改为「必须 border:none 无描边」，
        # @handle-ring 令牌随白描边一并移除。
        assert re.search(r"border:\s*none", body), \
            "%s 手柄必须 border:none（W157 去白描边）：%s" % (label, body)
        assert "handle-ring" not in mod.COLORS, \
            "%s handle-ring 令牌应随白描边移除" % label
        assert "handle-ring" not in qss, \
            "%s QSS 不应再引用 @handle-ring" % label
        # 未填充段必须有 add-page 规则（缺了 Qt 画成白底块 = 「滑杆白底」元凶）
        _rule(qss, r"QSlider::add-page:horizontal")
        hov = _rule(qss, r"QSlider::handle:horizontal:hover")
        outer_h = _px(hov, "width") + 2 * _px(hov, "border")
        assert outer < outer_h <= outer + 4, (label, outer, outer_h)
        grv = _rule(qss, r"QSlider::groove:horizontal")
        assert 4 <= _px(grv, "height") <= 6, (label, _px(grv, "height"))
        gbg = re.search(r"background:\s*([^;]+);", grv)
        want_track = mod.COLORS["bg-sunken"] if label == "light" else mod.COLORS["bg-input"]
        assert gbg and gbg.group(1).strip().lower() == want_track.lower(), \
            "%s 未填充段应为中性灰 %s：%s" % (
                label, want_track, gbg.group(1) if gbg else None)

    # generated qss 必须与 build_theme.py 的产物一致（否则打包进去的是旧样式）
    for fname, mod in (("theme.generated.qss", tokens),
                       ("theme_light.generated.qss", tokens_light)):
        with open(os.path.join(HERE, "design", fname), encoding="utf-8") as fh:
            on_disk = fh.read()
        want = mod.build_qss().replace("url(nkart://icon/check)",
                                       "url(design/icons/check.svg)")
        assert on_disk == want, \
            "%s 与 build_theme.py 产物不一致，需重跑 design/build_theme.py" % fname

    # ---- C：installer.iss 静态口径（不运行任何安装器）----
    with open(os.path.join(HERE, "installer.iss"), encoding="utf-8-sig") as fh:
        iss = fh.read()
    secs, cur = {}, None
    for raw in iss.splitlines():
        ln = raw.strip()
        if not ln or ln.startswith(";"):
            continue
        m = re.match(r"^\[([A-Za-z]+)\]$", ln)
        if m:
            cur = m.group(1)
            secs.setdefault(cur, [])
            continue
        if cur:
            secs[cur].append(ln)
    tasks, reg, uninst = secs["Tasks"], secs["Registry"], secs["UninstallRun"]

    def fld(ln, key):
        m = re.search(r"(?:^|;\s*)" + key + r':\s*("([^"]*)"|[^;]*)', ln)
        if not m:
            return ""
        return m.group(2) if m.group(2) is not None else m.group(1).strip()

    EXTS = ("png", "jpg", "jpeg", "webp", "gif", "bmp", "avif", "tif", "tiff",
            "jxl", "jp2", "j2k", "ppm", "pgm", "pbm", "dib", "ico")
    assert len(EXTS) == 17
    assert len(tasks) == 19, len(tasks)
    assert {fld(l, "Name") for l in tasks} == \
        {"desktopicon", "associmg"} | {"assoc_" + e for e in EXTS}
    for l in tasks:
        if fld(l, "Name").startswith("assoc"):
            assert "Flags: unchecked" in l, "格式任务必须默认不勾：%s" % l

    assert len(reg) == 87, len(reg)
    for l in reg:
        assert l.startswith("Root: HKCU;"), l
        assert "ValueType: string;" in l, \
            "缺 ValueType 的行在 Inno 6.7.3 只建键不写值：%s" % l
        assert "uninsdeletekey" in l or "uninsdeletevalue" in l, l
        expr = fld(l, "Tasks")
        assert expr and "," not in expr, \
            "Tasks 表达式禁逗号（Inno 6.7.3 按布尔表达式解析）：%s" % l
        parts = [p.strip() for p in re.split(r"\bor\b", expr)]
        assert parts and all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", p)
                             for p in parts), expr

    assert len(uninst) == 36, len(uninst)
    for l in uninst:
        assert "{#ClassesRoot}" in l and "HKCU\\" in l, l

    def is_app_root(ln):
        sub = fld(ln, "Subkey")
        return sub.endswith("Applications\\QingshiImage.exe") or \
            sub.endswith("Applications\\QingshiImage.exe\\shell\\open\\command")

    app_lines = [l for l in reg if is_app_root(l)]
    assert len(app_lines) == 2, len(app_lines)
    for l in app_lines:
        parts = {p.strip() for p in re.split(r"\bor\b", fld(l, "Tasks"))}
        assert parts == {"assoc_" + e for e in EXTS} | {"associmg"}, sorted(parts)

    # 每格式恰好 5 行：OpenWithProgids + ProgID + DefaultIcon + command + SupportedTypes
    for e in EXTS:
        pat = re.compile(r"\bassoc_%s\b" % e)
        n = sum(1 for l in reg
                if not is_app_root(l) and pat.search(fld(l, "Tasks")))
        assert n == 5, "格式 %s 应恰好 5 行注册表，实际 %d" % (e, n)

    # 按 Inno /TASKS 解析规则模拟：命令行逗号列表 → 选中集合，表达式 or 求值
    def written(arg):
        sel = {p.strip() for p in arg.split(",") if p.strip()}
        progids, owp, stypes, appk = set(), set(), set(), False
        for l in reg:
            parts = [p.strip() for p in re.split(r"\bor\b", fld(l, "Tasks"))]
            if not any(p in sel for p in parts):
                continue
            sub, vn = fld(l, "Subkey"), fld(l, "ValueName")
            m = re.search(r"\\NkartImageEditor\.(%s)(\\|$)" % "|".join(EXTS), sub)
            if m and sub.endswith("NkartImageEditor.%s" % m.group(1)):
                progids.add(m.group(1))
            m = re.search(r"\\\.(%s)\\OpenWithProgids$" % "|".join(EXTS), sub)
            if m:
                owp.add(m.group(1))
            if sub.endswith("Applications\\QingshiImage.exe\\SupportedTypes"):
                stypes.add(vn.lstrip("."))
            if is_app_root(l):
                appk = True
        return progids, owp, stypes, appk

    for arg, want, want_app in (
        ("assoc_png,assoc_jpg", {"png", "jpg"}, True),
        ("assoc_avif", {"avif"}, True),
        ("associmg", set(EXTS), True),
        ("", set(), False),
        ("assoc_png,assoc_jpg,assoc_tiff,assoc_ico",
         {"png", "jpg", "tiff", "ico"}, True),
    ):
        p, o, s, a = written(arg)
        assert p == want and o == want and s == want and a == want_app, \
            "/TASKS=%r → progid=%s owp=%s stypes=%s app=%s want=%s" % (
                arg, sorted(p), sorted(o), sorted(s), a, sorted(want))
    print("[W134-rev5] 旋转/翻转不截字 + 滑杆实心圆点 + 安装按格式勾选（静态）通过 ✔")


def _pump(app, n=200):
    """事件泵：与各测试内联 processEvents 循环等价。"""
    for _ in range(n):
        app.processEvents()


def _wait_ocr_idle(v, tries=200):
    """W159：等 OCR 后台任务收尾（QThreadPool + processEvents，不干等）。"""
    import time
    app = QApplication.instance()
    for _ in range(tries):
        app.processEvents()
        if not v._ocr_busy:
            return
        time.sleep(0.02)
    raise AssertionError("OCR 后台任务超时未完成")


def test_w159_ocr_panel():
    """W159 提取文字：入口接线 + 结果面板（识别引擎注入假结果，不跑真模型）。"""
    import tempfile
    import viewer as V
    app = QApplication.instance() or QApplication(sys.argv)
    img = make_src("w159.png", (400, 300))
    v = V.ImageViewer()
    orig = V._ocr_extract
    try:
        v.show()
        _pump(app, 300)
        assert not v.btn_ocr.isEnabled(), "无图时提取文字应禁用"
        assert v.open(img), "应能打开测试图"
        assert v.wait_loaded(), "异步打开超时"
        assert v.btn_ocr.isEnabled(), "有图时提取文字应可用（W159）"

        # 干活/弹窗解耦：注入假识别结果（不跑真引擎、不弹任何模态）
        V._ocr_extract = lambda p: "你好世界\nNKart Image 1.3.4"
        v.btn_ocr.click()
        _wait_ocr_idle(v)
        _pump(app, 100)
        d = v._ocr_dialog
        assert d is not None, "点击后应创建结果面板"
        assert "NKart Image" in d.txt.toPlainText(), \
            f"面板应显示识别结果：{d.txt.toPlainText()!r}"
        assert d.btn_copy.isEnabled() and d.btn_save.isEnabled(), \
            "有结果时复制/存txt应可用"

        # 复制 → 剪贴板
        d.btn_copy.click()
        assert QApplication.clipboard().text() == d.txt.toPlainText(), \
            "复制应把识别文本写入剪贴板"

        # 存 txt：钩子注入目标路径（模态拦截技能——不弹 QFileDialog）
        dst = os.path.join(tempfile.mkdtemp(prefix="w159_"), "out.txt")
        d._ask_save_name = lambda parent: dst
        d.btn_save.click()
        with open(dst, encoding="utf-8") as f:
            got = f.read()
        assert "NKart Image" in got, f"存txt应写入识别文本：{got!r}"

        # 关闭再点：单实例复用、面板重新显示
        d.close()
        _pump(app, 100)
        v.btn_ocr.click()
        _wait_ocr_idle(v)
        _pump(app, 100)
        assert v._ocr_dialog is d, "结果面板应单实例复用"
        assert d.isVisible(), "关闭后再点应重新显示面板"
        print("[W159] 提取文字入口/结果面板/复制/存txt/复用 通过 ✔")
    finally:
        V._ocr_extract = orig
        v.close()
        _pump(app, 300)


def test_w159_ocr_failure():
    """W159：OCR 失败 → 面板显示错误、复制/存txt 禁用、busy 复位。"""
    import viewer as V
    app = QApplication.instance() or QApplication(sys.argv)
    img = make_src("w159_fail.png", (400, 300))
    v = V.ImageViewer()
    orig = V._ocr_extract

    def _boom(p):
        raise RuntimeError("模型没电了")

    try:
        v.show()
        _pump(app, 300)
        assert v.open(img), "应能打开测试图"
        assert v.wait_loaded(), "异步打开超时"
        V._ocr_extract = _boom
        v.btn_ocr.click()
        _wait_ocr_idle(v)
        _pump(app, 100)
        d = v._ocr_dialog
        assert d is not None, "失败也应创建结果面板"
        assert "识别失败" in d.txt.placeholderText(), \
            f"失败信息应显示在面板：{d.txt.placeholderText()!r}"
        assert not d.btn_copy.isEnabled(), "失败时复制应禁用"
        assert not d.btn_save.isEnabled(), "失败时存txt应禁用"
        assert not v._ocr_busy, "失败后 busy 应复位"
        print("[W159] OCR 失败路径 通过 ✔")
    finally:
        V._ocr_extract = orig
        v.close()
        _pump(app, 300)


def test_w193_delete_to_recycle():
    """W193：Delete=删除当前图片到回收站（mock Shell，绝不真删用户文件）。

    覆盖：① 源码静态守卫 FOF_ALLOWUNDO/SHFileOperationW（不是 os.remove）；
    ② 看图窗删中间一张→跳下一张、胶片条同步移除、标题/最近打开更新；
    ③ 删末张→跳上一张；删空→回空态并清画布；
    ④ 编辑页按 Delete（QTest keyClick）→回收站确认、未保存修改提示、跳到下一张；
    ⑤ 取消确认→不删、不跳。
    """
    import shutil
    import tempfile
    import inspect
    import viewer as V
    import editor_ui as EU
    from PySide6.QtWidgets import QMessageBox as _RealBox
    from PySide6.QtTest import QTest
    from PySide6.QtCore import Qt as _Qt
    from PIL import Image

    app = QApplication.instance() or QApplication([])
    src = inspect.getsource(V.recycle_path)
    assert "SHFileOperationW" in src and "FOF_ALLOWUNDO" in src, \
        "recycle_path 必须走 Shell API + FOF_ALLOWUNDO"
    assert "os.remove(" not in src and "os.unlink(" not in src, \
        "recycle_path 不允许永久删除"

    class _FakeBox(_RealBox):
        asked = 0
        warned = 0
        answer = _RealBox.StandardButton.Yes

        @staticmethod
        def question(*a, **k):
            _FakeBox.asked += 1
            return _FakeBox.answer

        @staticmethod
        def warning(*a, **k):
            _FakeBox.warned += 1

    tmp = tempfile.mkdtemp(prefix="qingshi_w193_")
    rec_store = []
    orig_recycle_v = V.recycle_path
    orig_recycle_e = EU.recycle_path
    orig_qbox_e = EU.QMessageBox
    import PySide6.QtWidgets as _QtW
    orig_qbox_qt = _QtW.QMessageBox
    orig_load = EU.MediaWindow._recent_load
    orig_save = EU.MediaWindow._recent_save
    called = []
    win = None
    try:
        vdir = os.path.join(tmp, "v")
        edir = os.path.join(tmp, "e")
        os.makedirs(vdir)
        os.makedirs(edir)
        for n in ("d1.png", "d2.png", "d3.png"):
            Image.new("RGB", (64, 48), (30, 90, 200)).save(
                os.path.join(vdir, n))
        for n in ("e1.png", "e2.png"):
            Image.new("RGB", (64, 48), (30, 90, 200)).save(
                os.path.join(edir, n))

        def fake_recycle(p):
            called.append(os.path.basename(p))
            os.remove(p)                    # 仅测试临时目录样张，模拟“已进回收站”
            return True

        V.recycle_path = fake_recycle
        EU.recycle_path = fake_recycle
        EU.MediaWindow._recent_load = lambda self: list(rec_store)
        EU.MediaWindow._recent_save = (
            lambda self, items: rec_store.__setitem__(slice(None), items))
        # 局部 import（viewer.delete_current 内）与模块级（editor_ui）都指向 fake
        _QtW.QMessageBox = _FakeBox
        EU.QMessageBox = _FakeBox

        win = EU.MediaWindow()
        win.show()
        _pump(app, 100)
        win.open(os.path.join(vdir, "d2.png"))
        assert win.wait_loaded(), "异步打开超时"
        _pump(app, 100)
        assert len(win.viewer.strip._files) == 3, \
            f"胶片条应有 3 张：{win.viewer.strip._files}"
        assert rec_store and os.path.basename(rec_store[0]["path"]) == "d2.png", \
            f"最近打开应记录 d2：{rec_store}"

        # ⑤ 取消确认：不删、不跳
        _FakeBox.answer = _RealBox.StandardButton.Cancel
        assert win.viewer.delete_current() is False, "取消确认应返回 False"
        assert os.path.exists(os.path.join(vdir, "d2.png")), "取消后不得删除"
        assert os.path.basename(win.viewer.path) == "d2.png"
        _FakeBox.answer = _RealBox.StandardButton.Yes

        # ② 删中间一张 d2 → 跳下一张 d3
        assert win.viewer.delete_current() is True
        assert not os.path.exists(os.path.join(vdir, "d2.png")), "d2 应已移走"
        assert called == ["d2.png"], f"回收站调用记录：{called}"
        names = [os.path.basename(f) for f in win.viewer.strip._files]
        assert names == ["d1.png", "d3.png"], f"胶片条应移除 d2：{names}"
        assert win.wait_loaded(), "跳下一张超时"
        _pump(app, 100)
        assert os.path.basename(win.viewer.path) == "d3.png", \
            f"应跳下一张 d3：{win.viewer.path}"
        assert os.path.basename(win.path) == "d3.png", \
            f"MediaWindow.path 应同步 d3：{win.path}"
        assert win.lbl_file.text() == "d3.png", \
            f"标题应更新 d3：{win.lbl_file.text()!r}"
        assert all(os.path.basename(it["path"]) != "d2.png"
                   for it in rec_store), f"d2 应从最近打开移除：{rec_store}"

        # ③ 删末张 d3 → 跳上一张 d1
        assert win.viewer.delete_current() is True
        assert win.wait_loaded()
        _pump(app, 100)
        assert os.path.basename(win.viewer.path) == "d1.png", \
            f"末张应跳上一张 d1：{win.viewer.path}"

        # 删空 → 回空态
        assert win.viewer.delete_current() is True
        _pump(app, 150)
        assert win.viewer.strip._files == [], \
            f"删空后胶片条应为空：{win.viewer.strip._files}"
        assert win.path is None, f"删空后 path 应为 None：{win.path}"
        assert win.stack.currentWidget() is win._empty, "删空后应回空态页"
        assert win.lbl_file.text() == "未打开图片", \
            f"删空后标题应回占位：{win.lbl_file.text()!r}"

        # ④ 编辑页 Delete（QTest keyClick）：删 e1 → 跳 e2（仍编辑模式）
        win.open(os.path.join(edir, "e1.png"))
        assert win.wait_loaded()
        _pump(app, 100)
        win.set_mode("edit")
        _pump(app, 100)
        assert win._mode == "edit"
        # W227：删除前先做一步未保存修改（90° 旋转），让撤销栈非空
        assert win.page.ed is not None and \
            os.path.basename(win.page.ed.path) == "e1.png"
        win.page.ed.apply("rotate90", angle=90)
        win.page._sync_history()
        win.page.canvas.refresh()
        _pump(app, 30)
        assert win.page.is_dirty() and win.page.ed.can_undo, \
            "W227：删除前应有未保存修改（撤销栈非空）"
        assert len(win.page.ed.history) == 1, win.page.ed.history
        asked0 = _FakeBox.asked
        QTest.keyClick(win, _Qt.Key.Key_Delete)
        _pump(app, 150)
        assert _FakeBox.asked == asked0 + 1, "编辑页 Delete 应弹确认框"
        assert not os.path.exists(os.path.join(edir, "e1.png")), "e1 应已移走"
        assert called[-1] == "e1.png"
        assert win.wait_loaded()
        _pump(app, 100)
        assert os.path.basename(win.path) == "e2.png", \
            f"编辑页删除后应跳 e2：{win.path}"
        assert os.path.basename(win.viewer.path) == "e2.png"
        assert win._mode == "edit", "还有下一张时应留在编辑模式"
        assert win.page.ed is not None and \
            os.path.basename(win.page.ed.path) == "e2.png", \
            "编辑页应载入下一张 e2"

        # W227：Delete 后新图是全新会话——撤销/重做栈必须清空，
        # 且撤销不可把已删的 e1 复活（文件、胶片条、编辑页都不回退）
        assert not win.page.ed.can_undo and not win.page.ed.can_redo, \
            "W227：删除后撤销/重做栈应清空"
        assert list(win.page.ed.history) == [], win.page.ed.history
        assert not win.page.is_dirty(), "W227：删除后新图不应继承脏状态"
        win.page.undo()
        win.page.redo()
        _pump(app, 60)
        assert not os.path.exists(os.path.join(edir, "e1.png")), \
            "W227：撤销不得复活已删文件 e1.png"
        assert win.page.ed.undo() is None and win.page.ed.redo() is None, \
            "W227：已删图的操作不可撤销/重做"
        assert [os.path.basename(f) for f in win.viewer.strip._files] == \
            ["e2.png"], win.viewer.strip._files
        assert os.path.basename(win.path) == "e2.png" and \
            os.path.basename(win.page.ed.path) == "e2.png"
        assert win._mode == "edit"

        # 编辑页删最后一张 e2 → 回空态 + 退回看图
        QTest.keyClick(win, _Qt.Key.Key_Delete)
        _pump(app, 150)
        assert not os.path.exists(os.path.join(edir, "e2.png"))
        assert win.path is None
        assert win.stack.currentWidget() is win._empty
        assert win._mode == "view", "删空后应退回看图模式"
        assert not hasattr(win, "btn_view") and not hasattr(win, "btn_edit")
        print("[W193] Delete 删除到回收站（看图/编辑/空态/取消）通过 ✔")
    finally:
        V.recycle_path = orig_recycle_v
        EU.recycle_path = orig_recycle_e
        EU.QMessageBox = orig_qbox_e
        _QtW.QMessageBox = orig_qbox_qt
        EU.MediaWindow._recent_load = orig_load
        EU.MediaWindow._recent_save = orig_save
        if win is not None:
            win.close()
            _pump(app, 200)
        shutil.rmtree(tmp, ignore_errors=True)


def test_w193_batch_page():
    """W193 批量页高级感：步骤条/左队列/格式分段/预设 chips/简单模式折叠。"""
    app = QApplication.instance() or QApplication(sys.argv)
    from app import PRESETS
    from PySide6.QtWidgets import QLabel
    win = None
    try:
        win = MainWindow()
        win.resize(1500, 980)
        win.show()
        for _ in range(20):
            app.processEvents()
        # 步骤条 3 项 + 状态机
        assert [b.text() for b in win.step_badges] == \
            ["添加文件", "设置参数", "处理与导出"], [b.text() for b in win.step_badges]
        win._goto_page(0)
        for _ in range(10):
            app.processEvents()
        assert win.step_items[0].property("state") == "current"
        assert win.step_items[1].property("state") == "todo"
        assert win.step_conns[0].property("state") == "todo"
        # 添加两张 → 步骤②：✓ 完成 + 当前胶囊
        srcs = [make_src("w193a.png", (320, 200)), make_src("w193b.png", (240, 160))]
        assert win.add_paths(srcs) == 2
        win._goto_page(1)
        for _ in range(20):
            app.processEvents()
        assert win.step_items[0].property("state") == "done", \
            win.step_items[0].property("state")
        assert win.step_dots[0].text() == "✓", win.step_dots[0].text()
        assert win.step_conns[0].property("state") == "done"
        assert win.step_items[1].property("state") == "current"
        assert win.step_items[2].property("state") == "todo"
        # 左队列：缩略/名称/元信息/等待胶囊
        assert win.setup_queue.count() == 2, win.setup_queue.count()
        assert win.setup_empty.isHidden(), "有行时 setup_empty 应隐藏"
        row_w = win.setup_queue.itemWidget(win.setup_queue.item(0))
        names = [l.text() for l in row_w.findChildren(QLabel)
                 if l.objectName() == "sqName"]
        assert names == ["w193a.png"], names
        metas = [l.text() for l in row_w.findChildren(QLabel)
                 if l.objectName() == "sqMeta"]
        assert metas and metas[0].startswith("JPEG · ") and metas[0].endswith("B"), metas
        waits = [l for l in row_w.findChildren(QLabel)
                 if l.property("chip") is not None]
        assert waits and waits[0].text() == "等待", \
            [(w.text(), w.property("chip")) for w in waits]
        assert win.setup_queue.item(0).sizeHint().height() == 56
        # 格式分段（PNG/JPEG/WebP）
        assert set(win.fmt_seg_buttons) == {"png", "jpeg", "webp"}
        assert win.fmt_seg_buttons["jpeg"].isChecked()
        win.fmt_seg_buttons["png"].click()
        for _ in range(10):
            app.processEvents()
        assert win.cmb_format.currentData() == "png", win.cmb_format.currentData()
        assert win.fmt_seg_buttons["png"].isChecked()
        assert not win.fmt_seg_buttons["jpeg"].isChecked()
        win.fmt_seg_buttons["webp"].click()
        for _ in range(10):
            app.processEvents()
        assert win.cmb_format.currentData() == "webp", win.cmb_format.currentData()
        # 4 枚预设 chips（62 高）
        keys = [k for k, _t, _s in PRESETS]
        assert set(win.preset_buttons) == set(keys), list(win.preset_buttons)
        for k in keys:
            b = win.preset_buttons[k]
            assert b.height() >= 62, (k, b.height())
            assert b.property("chip") == "preset"
        # 点 chip：套用 + 高亮互斥 + 卡摘要
        win.preset_buttons["wechat"].click()
        for _ in range(10):
            app.processEvents()
        assert win.cmb_format.currentData() == "jpeg", win.cmb_format.currentData()
        assert win.preset_buttons["wechat"].isChecked()
        assert not win.preset_buttons["web"].isChecked()
        assert "已套用" in win._summary_quick(), win._summary_quick()
        # 改格式 → 预设高亮取消（脏标记）
        win.fmt_seg_buttons["png"].click()
        for _ in range(10):
            app.processEvents()
        assert not any(b.isChecked() for b in win.preset_buttons.values()), \
            "改格式应取消预设高亮"
        # 简单模式折叠高级卡；高级模式显示
        win.cmb_mode.setCurrentIndex(0)
        for _ in range(10):
            app.processEvents()
        assert win.w_platform.isHidden() and win.w_adv.isHidden() \
            and win.w_split.isHidden(), "简单模式应隐藏平台/高级/长图分割"
        assert not win.w_quick.isHidden() and not win.w_dims.isHidden()
        win.cmb_mode.setCurrentIndex(1)
        for _ in range(10):
            app.processEvents()
        assert not win.w_platform.isHidden() and not win.w_adv.isHidden()
        print("[W193] 批量页（步骤条/左队列/格式分段/预设 chips/简单折叠）通过 ✔")
    finally:
        if win is not None:
            win.close()
            for _ in range(10):
                app.processEvents()


def test_w195_index_sync():
    """W195/W196/W206：看图窗内换图后当前图/滚动/标题同源。

    覆盖：
    - 点第 30 张缩略图：列表不重建（同一批 cell 对象）、滚动居中、标题同步；
    - 键盘 →：下一张、滚动跟随不回头；
    - 「编辑」分段：编辑页打开的就是当前图（不是目录第一张）；
    - 切回「看图」：仍停当前图、滚动不回首屏；
    - 末张：居中在右端。
    """
    from PySide6.QtCore import Qt as _Qt
    from PySide6.QtTest import QTest
    import tempfile
    import editor_ui as EU
    from PIL import Image

    app = QApplication.instance()
    d = tempfile.mkdtemp(prefix="w195_")
    files = []
    for i in range(40):
        p = os.path.join(d, f"pic{i:02d}.png")
        Image.new("RGB", (120, 80), (30 + i * 5, 100, 160)).save(p)
        files.append(p)
    mw = None
    try:
        mw = EU.MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        mw.open(files[0])
        assert mw.viewer.wait_loaded(60000), "打开首图超时"
        assert mw.viewer.strip.set_directory(files[0]) == 40
        for _ in range(20):
            app.processEvents()
        strip = mw.viewer.strip
        QTest.qWait(120)
        bar = strip._scroll.horizontalScrollBar()
        assert len(strip._labels) == 40
        assert strip.current_index == 0 and bar.value() == 0
        cells_before = [id(c) for c in strip._labels]
        # 点第 30 张（索引 29）
        QTest.mouseClick(strip._labels[29], _Qt.MouseButton.LeftButton)
        assert mw.viewer.wait_loaded(60000), "点缩略图后打开超时"
        for _ in range(20):
            app.processEvents()
        QTest.qWait(140)
        assert os.path.abspath(mw.path) == os.path.abspath(files[29]), \
            ("W196：点缩略图后 MediaWindow.path 未同步", mw.path)
        assert mw.lbl_file.text() == "pic29.png", mw.lbl_file.text()
        assert strip.current_index == 29 and strip._labels[29]._selected
        assert [id(c) for c in strip._labels] == cells_before, \
            "W195：同目录打开不应重建缩略图格子"
        assert bar.maximum() > 0, "胶片条应可滚动"
        assert bar.value() > 0, f"W195：换图后滚动应居中（当前 {bar.value()}）"
        assert bar.value() <= bar.maximum()
        v0 = bar.value()
        # 键盘 → 下一张
        QTest.keyClick(mw.viewer, _Qt.Key.Key_Right)
        assert mw.viewer.wait_loaded(60000), "键盘翻页后打开超时"
        for _ in range(20):
            app.processEvents()
        QTest.qWait(140)
        assert strip.current_index == 30 and strip._labels[30]._selected
        assert os.path.abspath(mw.path) == os.path.abspath(files[30])
        assert bar.value() >= v0, "W206：键盘翻页后滚动不应回头"
        # W206：主图区右侧箭头按钮 → 与键盘同源（next_frame），滚动/索引继续同步
        QTest.mouseClick(mw.viewer.btn_edge_next, _Qt.MouseButton.LeftButton)
        assert mw.viewer.wait_loaded(60000), "点主图右箭头后打开超时"
        for _ in range(20):
            app.processEvents()
        QTest.qWait(140)
        assert strip.current_index == 31 and strip._labels[31]._selected, \
            ("W206：箭头切图后索引未同步", strip.current_index)
        assert os.path.abspath(mw.path) == os.path.abspath(files[31])
        assert bar.value() >= v0, "W206：箭头切图后滚动不应回头"
        # 主图区左侧箭头按钮 → 回上一张
        QTest.mouseClick(mw.viewer.btn_edge_prev, _Qt.MouseButton.LeftButton)
        assert mw.viewer.wait_loaded(60000), "点主图左箭头后打开超时"
        for _ in range(20):
            app.processEvents()
        QTest.qWait(140)
        assert strip.current_index == 30 and strip._labels[30]._selected, \
            ("W206：左箭头后索引未同步", strip.current_index)
        assert bar.value() >= v0, "W206：左箭头后滚动不应回头"
        # 进编辑页：从当前图开始
        mw.set_mode("edit")
        for _ in range(20):
            app.processEvents()
        assert mw._mode == "edit"
        assert os.path.abspath(mw.page.ed.path) == os.path.abspath(files[30]), \
            ("W196：编辑页应从当前图开始", mw.page.ed.path)
        # 切回看图：仍当前图、滚动不回首屏
        mw.set_mode("view")
        for _ in range(20):
            app.processEvents()
        QTest.qWait(140)
        assert strip.current_index == 30 and strip._labels[30]._selected
        assert bar.value() >= v0, "W206：编辑切回看图后滚动不应回首屏"
        # 末张：居中在右端
        QTest.mouseClick(strip._labels[39], _Qt.MouseButton.LeftButton)
        assert mw.viewer.wait_loaded(60000)
        for _ in range(20):
            app.processEvents()
        QTest.qWait(140)
        assert strip.current_index == 39 and strip._labels[39]._selected
        assert bar.value() > v0
        print("[W195/W196/W206] 看图内换图/滚动/标题/编辑同源 通过 ✔")
    finally:
        if mw is not None:
            mw.close()
            for _ in range(10):
                app.processEvents()


def test_w196_edit_from_current():
    """W196：文件夹浏览翻到第 7 张 → 点「编辑」= 当前图（不是目录第一张）；
    点末张缩略图 → 选中/索引保持、不回零、在可视区。"""
    from PySide6.QtCore import Qt as _Qt
    from PySide6.QtTest import QTest
    import editor_ui as EU
    import tempfile
    from PIL import Image

    app = QApplication.instance()
    d = tempfile.mkdtemp(prefix="w196_")
    files = []
    for i in range(10):
        p = os.path.join(d, "img%02d.png" % (i + 1))
        Image.new("RGB", (160, 100), (40 + i * 12, 110, 150)).save(p)
        files.append(p)
    mw = None
    try:
        mw = EU.MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        mw.open(files[0])
        assert mw.viewer.wait_loaded(60000), "打开首图超时"
        assert mw.viewer.strip.set_directory(files[0]) == 10
        for _ in range(20):
            app.processEvents()
        strip = mw.viewer.strip
        QTest.qWait(120)
        bar = strip._scroll.horizontalScrollBar()
        # 选中第 7 张（索引 6）
        QTest.mouseClick(strip._labels[6], _Qt.MouseButton.LeftButton)
        assert mw.viewer.wait_loaded(60000), "第 7 张打开超时"
        for _ in range(20):
            app.processEvents()
        QTest.qWait(140)
        assert strip.current_index == 6 and strip._labels[6]._selected, \
            ("W196：点第 7 张后 strip 索引不符", strip.current_index)
        assert os.path.abspath(mw.path) == os.path.abspath(files[6]), \
            ("W196：主图未同步到第 7 张", mw.path)
        # 点「编辑」：编辑页从第 7 张开始（不是目录第一张）
        mw.set_mode("edit")
        for _ in range(20):
            app.processEvents()
        assert mw._mode == "edit"
        assert os.path.abspath(mw.page.ed.path) == os.path.abspath(files[6]), \
            ("W196：点编辑后编辑页应为第 7 张", mw.page.ed.path)
        # 切回看图，点末张缩略图：索引/选中保持、滚动不回零、在可视区
        mw.set_mode("view")
        for _ in range(20):
            app.processEvents()
        QTest.qWait(140)
        QTest.mouseClick(strip._labels[9], _Qt.MouseButton.LeftButton)
        assert mw.viewer.wait_loaded(60000), "末张打开超时"
        for _ in range(20):
            app.processEvents()
        QTest.qWait(140)
        assert strip.current_index == 9 and strip._labels[9]._selected, \
            ("W196：点末张后 strip 索引/选中不符", strip.current_index)
        assert os.path.abspath(mw.path) == os.path.abspath(files[9]), \
            ("W196：主图未同步到末张", mw.path)
        assert strip.current_index != 0
        if bar.maximum() > 0:
            assert bar.value() > 0, ("W196：末张缩略图应保持在可视区", bar.value())
            lbl = strip._labels[9]
            x = lbl.x() - bar.value()
            vw = strip._scroll.viewport().width()
            assert x >= -1 and x + lbl.width() <= vw + 1, \
                ("W196：末张缩略图不在可视区", (x, lbl.width(), vw))
        print("[W196] 翻到第7张→编辑=当前图 / 点末张缩略图不回零 通过 ✔")
    finally:
        if mw is not None:
            mw.close()
            for _ in range(10):
                app.processEvents()


def test_w205_edit_panels():
    """W205：编辑页 裁剪/旋转/画笔/文字/形状 交互行为断言（临时样张，不写回盘）。

    覆盖：裁剪分段比例→改宽自动算高→应用→撤销；旋转图标钮 90°→撤销 + 任意角度；
    画笔滑杆数值列只更新本行（W174 晚绑定回归）+ 橡皮擦分段；文字对齐分段；
    形状线宽滑杆数值列/写回 + 填充开关。
    """
    from PySide6.QtWidgets import QLabel, QPushButton
    import tempfile
    import editor_ui as EU
    from PIL import Image

    app = QApplication.instance()
    d = tempfile.mkdtemp(prefix="w205_")
    src = os.path.join(d, "w205_src.png")
    Image.new("RGB", (320, 240), (90, 140, 200)).save(src)
    mw = None
    try:
        mw = EU.MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        assert mw.open(src), "W205：打开样张失败"
        assert mw.wait_loaded(60000), "W205：等图超时"
        mw.set_mode("edit")
        for _ in range(12):
            app.processEvents()
        page, cv = mw.page, mw.page.canvas
        size = lambda: (cv._img.width(), cv._img.height())

        # —— 裁剪 ——
        page.tools.setCurrentRow(0)
        for _ in range(6):
            app.processEvents()
        assert not page.btn_apply_crop.isEnabled(), "裁剪：无选区主按钮应禁用"
        assert (page.ed_crop_w.text(), page.ed_crop_h.text()) == ("320", "240"), \
            (page.ed_crop_w.text(), page.ed_crop_h.text())
        seg = [b for _n, _r, b in page._crop_seg_btns if b.text() == "16:9"][0]
        seg.setChecked(True)
        for _ in range(4):
            app.processEvents()
        assert abs(cv._crop_ratio - 16 / 9) < 1e-6 and \
            page.cmb_ratio.currentText() == "16:9"
        page.ed_crop_w.setText("160")
        page.ed_crop_w.setFocus()
        page.ed_crop_w.editingFinished.emit()
        for _ in range(6):
            app.processEvents()
        assert cv._crop is not None
        assert (round(cv._crop.width()), round(cv._crop.height())) == (160, 90), \
            (cv._crop.width(), cv._crop.height())
        assert page.ed_crop_h.text() == "90", page.ed_crop_h.text()
        assert page.btn_apply_crop.isEnabled(), "裁剪：有选区主按钮应启用"
        page.btn_apply_crop.click()
        for _ in range(8):
            app.processEvents()
        assert size() == (160, 90), ("裁剪：应用后应为 160x90", size())
        page.btn_undo.click()
        for _ in range(8):
            app.processEvents()
        assert size() == (320, 240), ("裁剪：撤销后应回 320x240", size())

        # —— 旋转 ——
        page.tools.setCurrentRow(1)
        for _ in range(6):
            app.processEvents()
        rots = [b for b in page._rot_btns if b.objectName() == "rotBtn"]
        assert sorted(b.text() for b in rots) == sorted(
            ["90°", "180°", "270°", "水平翻转", "垂直翻转"]), \
            [b.text() for b in rots]
        [b for b in rots if b.text() == "90°"][0].click()
        for _ in range(8):
            app.processEvents()
        assert size() == (240, 320), ("旋转：90° 后应 240x320", size())
        page.btn_undo.click()
        for _ in range(8):
            app.processEvents()
        assert size() == (320, 240), ("旋转：撤销应回 320x240", size())
        page.spn_angle.setValue(45)
        for _ in range(4):
            app.processEvents()
        assert abs(page.ang_slider.value() - 45) <= 1, "旋转：角度输入未联动滑杆"
        ang_btn = [b for b in page.findChildren(QPushButton)
                   if b.objectName() == "primary" and b.text() == "旋转"][0]
        ang_btn.click()
        for _ in range(8):
            app.processEvents()
        assert size() != (320, 240) and max(size()) > 320, \
            ("旋转：45° 后画布应变大", size())
        page.btn_undo.click()
        for _ in range(8):
            app.processEvents()

        # —— 画笔（晚绑定回归 + 橡皮擦分段）——
        page.tools.setCurrentRow(3)
        for _ in range(6):
            app.processEvents()
        page.spn_brush.setValue(36)
        for _ in range(4):
            app.processEvents()
        vals = [l.text() for l in page.props.widget(3).findChildren(QLabel)
                if l.objectName() == "sliderValue"]
        assert vals[:3] == ["36", "60", "100"], \
            ("画笔：改大小只应更新本行数值列", vals[:3])
        page._brush_mode_btns["erase"].setChecked(True)
        for _ in range(4):
            app.processEvents()
        assert bool(cv.p.get("erase")) is True, "画笔：橡皮擦未写回 canvas.p"
        page._brush_mode_btns["paint"].setChecked(True)
        for _ in range(4):
            app.processEvents()
        assert bool(cv.p.get("erase")) is False, "画笔：切回画笔未复位 erase"

        # —— 文字对齐分段 ——
        page.tools.setCurrentRow(6)
        for _ in range(6):
            app.processEvents()
        page._align_btns["center"].setChecked(True)
        for _ in range(4):
            app.processEvents()
        assert cv.p.get("text_align") == "center", \
            ("文字：对齐分段未写回 center", cv.p.get("text_align"))

        # —— 形状：线宽滑杆 + 填充开关 ——
        page.tools.setCurrentRow(7)
        for _ in range(6):
            app.processEvents()
        page.spn_shape_width.setValue(9)
        for _ in range(4):
            app.processEvents()
        vals7 = [l.text() for l in page.props.widget(7).findChildren(QLabel)
                 if l.objectName() == "sliderValue"]
        assert vals7 and vals7[0] == "9", ("形状：线宽数值列", vals7)
        assert cv.p.get("shape_width") == 9, cv.p.get("shape_width")
        sw = [b for b in page.props.widget(7).findChildren(QPushButton)
              if b.property("switch") == "true"][0]
        before_fill = bool(cv.p.get("shape_fill"))
        sw.setChecked(not before_fill)
        for _ in range(4):
            app.processEvents()
        assert bool(cv.p.get("shape_fill")) is (not before_fill), \
            "形状：填充开关未写回 canvas.p"
        print("[W205] 编辑页 裁剪/旋转/画笔/文字/形状 交互断言 通过 ✔")
    finally:
        if mw is not None:
            mw.close()
            for _ in range(8):
                app.processEvents()


def test_w205_width_fit():
    """W198/W205：746/1280/1920 三档宽度下，调色/裁剪面板数值列不越窗口右边界。"""
    import tempfile
    from PySide6.QtWidgets import QLabel, QWidget
    from PIL import Image
    import editor_ui as EU

    app = QApplication.instance() or QApplication([])
    d = tempfile.mkdtemp(prefix="w205w_")
    src = os.path.join(d, "w205_width.png")
    Image.new("RGB", (640, 480), (90, 140, 200)).save(src)
    mw = None
    try:
        mw = EU.MediaWindow()
        mw.show()
        for _ in range(6):
            app.processEvents()
        assert mw.minimumWidth() <= 746, \
            ("W198：窗口最小宽应 ≤746", mw.minimumWidth())
        assert mw.open(src), "W205：打开样张失败"
        assert mw.wait_loaded(60000), "W205：等图超时"
        mw.set_mode("edit")
        for _ in range(12):
            app.processEvents()
        page = mw.page
        # 屏只有 800 宽时，屏外宽度靠 _geom_clamped 跳过夹屏后设置
        mw._geom_clamped = True
        for w in (746, 1280, 1920):
            mw.resize(w, 900)
            for _ in range(10):
                app.processEvents()
            assert mw.width() == w, ("W198：宽度设定失败", w, mw.width())
            for row, (tid, panel_name) in enumerate(EU.TOOLS):
                page.tools.setCurrentRow(row)
                for _ in range(8):
                    app.processEvents()
                propw = page.props.widget(row)
                assert propw is not None and propw.isVisible(), panel_name
                nums = [l for l in propw.findChildren(QLabel)
                        if l.objectName() == "sliderValue"]
                if row == 2:
                    assert len(nums) >= 3, \
                        ("W205：调色面板数值列数量", len(nums))
                if row == 0:
                    vals = [page.ed_crop_w, page.ed_crop_h]
                    assert all(x.isVisible() for x in vals), "W205：裁剪宽高输入"
                for lbl in nums:
                    r = lbl.rect()
                    br = lbl.mapTo(mw, r.bottomRight())
                    assert br.x() <= mw.width(), \
                        (f"W198/W205：{panel_name} 数值列越界 @{w}px",
                         lbl.text(), br.x(), mw.width())
                    pw = lbl.mapTo(page.props_card, r.bottomRight())
                    assert pw.x() <= page.props_card.width(), \
                        (f"W198/W205：{panel_name} 数值列越出属性卡 @{w}px",
                         lbl.text(), pw.x(), page.props_card.width())
                # W198：8 个面板全部可见子控件不得越出属性卡 / 窗口右边界
                for ch in propw.findChildren(QWidget):
                    if not ch.isVisible() or ch.width() <= 1 or ch.height() <= 1:
                        continue
                    brc = ch.mapTo(page.props_card, ch.rect().bottomRight())
                    assert brc.x() <= page.props_card.width(), \
                        (f"W198：{panel_name} 控件越出属性卡 @{w}px",
                         type(ch).__name__, ch.objectName(), brc.x(),
                         page.props_card.width())
                    brw = ch.mapTo(mw, ch.rect().bottomRight())
                    assert brw.x() <= mw.width(), \
                        (f"W198：{panel_name} 控件越出窗口 @{w}px",
                         type(ch).__name__, ch.objectName(), brw.x(),
                         mw.width())
                if row == 0:
                    for ed in (page.ed_crop_w, page.ed_crop_h):
                        br = ed.mapTo(mw, ed.rect().bottomRight())
                        assert br.x() <= mw.width(), \
                            (f"W198/W205：裁剪宽高越界 @{w}px",
                             ed.text(), br.x(), mw.width())
                # 属性卡整体不越窗口右边界
                pc = page.props_card
                br = pc.mapTo(mw, pc.rect().bottomRight())
                assert br.x() <= mw.width(), \
                    (f"W198/W205：属性卡越界 @{w}px", br.x(), mw.width())
        print("[W198/W205] 746/1280/1920 三档 8 面板数值列/控件不越界 通过 ✔")
    finally:
        if mw is not None:
            mw.close()
            for _ in range(10):
                app.processEvents()


def test_w215_health_ui():
    """W215：校验卡 / 结果表第 8 列 / 体检预检 / 深度检查确认 / CSV 列。"""
    import csv
    import tempfile
    from unittest import mock
    from PIL import Image
    import app as appmod

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.show()
    for _ in range(8):
        app.processEvents()
    try:
        # 1) 校验卡：默认关闭，归高级卡组（简单模式隐藏）
        assert win.chk_health is not None, "W215：缺少 chk_health 勾选"
        assert not win.chk_health.isChecked(), "W215：主图体检默认不应勾选"
        assert win.w_check in win._adv_cards, "W215：校验卡应挂进高级卡组"
        win.cmb_mode.setCurrentIndex(0)
        for _ in range(8):
            app.processEvents()
        assert win.w_check.isHidden(), "W215：简单模式应隐藏校验卡"
        win.cmb_mode.setCurrentIndex(1)
        for _ in range(8):
            app.processEvents()
        assert not win.w_check.isHidden(), "W215：高级模式应显示校验卡"

        # 2) 结果表新增第 8 列「主图体检」
        assert win.table_result.columnCount() == 8, \
            ("W215：结果表应有 8 列", win.table_result.columnCount())
        hdr = win.table_result.horizontalHeaderItem(7)
        assert hdr is not None and hdr.text() == "主图体检", \
            ("W215：第 8 列表头", hdr.text() if hdr else None)

        d = tempfile.mkdtemp(prefix="w215gui_")
        p1 = os.path.join(d, "white_ok.png")
        p2 = os.path.join(d, "fail_small.png")
        Image.new("RGB", (1600, 1600), (255, 255, 255)).save(p1)
        Image.new("RGB", (400, 300), (120, 130, 200)).save(p2)
        win.add_paths([p1, p2])
        for _ in range(8):
            app.processEvents()
        assert len(win.rows) == 2, len(win.rows)
        entries = [(i, None, {}) for i in range(len(win.rows))]
        # 未勾选 → 不体检，结果格是「—」
        win.chk_health.setChecked(False)
        win._run_health_prepass(entries)
        win._refresh_table()
        for _ in range(6):
            app.processEvents()
        assert win.rows[0].check_result is None
        assert win.table_result.item(0, 7).text() == "—", \
            win.table_result.item(0, 7).text()

        # 3) 勾选后预检：1600 白底 PASS / 400×300 彩色 FAIL（含原因）
        win.chk_health.setChecked(True)
        for _ in range(4):
            app.processEvents()
        win._run_health_prepass(entries)
        r0 = win.rows[0].check_result
        r1 = win.rows[1].check_result
        assert r0 and r0["verdict"] == "PASS", r0
        assert r1 and r1["verdict"] == "FAIL", r1
        assert any(k in "；".join(r1["reasons"]) for k in
                   ("最长边", "宽高比", "背景")), r1["reasons"]
        win._refresh_table()
        for _ in range(6):
            app.processEvents()
        t0 = win.table_result.item(0, 7).text()
        t1 = win.table_result.item(1, 7).text()
        assert t0.startswith("✓"), ("W215：PASS 行徽章", t0)
        assert t1.startswith("✗"), ("W215：FAIL 行徽章", t1)
        assert win.table_result.item(1, 7).toolTip(), "W215：应带完整原因提示"

        # 4) 深度检查按钮：未跑完时禁用，全部落定后启用
        assert not win.btn_deep_check.isEnabled(), \
            "W215：队列还在等待时深度检查按钮应禁用"
        for r in win.rows:
            r.status = "完成"
        win._refresh_table()
        for _ in range(6):
            app.processEvents()
        assert win.btn_deep_check.isEnabled(), \
            "W215：队列全部落定后深度检查按钮应启用"

        # 5) 深度检查必须二次确认（取消不启动）+ 预估文案
        captured = {}

        def _fake_q(parent, title, text, *a, **k):
            captured["title"] = title
            captured["text"] = text
            return appmod.QMessageBox.StandardButton.Cancel

        with mock.patch.object(appmod.QMessageBox, "question",
                               side_effect=_fake_q):
            win._start_deep_check()
        for _ in range(4):
            app.processEvents()
        assert win._deep_task is None, "W215：取消确认不应启动深度检查"
        assert "2-7" in captured["text"] and "预计耗时" in captured["text"], \
            captured["text"]
        assert "共 2 张" in captured["text"], captured["text"]

        # 5b) 1000 张的预估口径（32-72 分钟档）
        from app import TaskRow
        _backup = list(win.rows)
        try:
            win.rows = [TaskRow(src=p1, target="jpeg") for _ in range(1000)]
            with mock.patch.object(appmod.QMessageBox, "question",
                                   side_effect=_fake_q):
                win._start_deep_check()
            for _ in range(4):
                app.processEvents()
            assert win._deep_task is None, "W215：取消不应启动 1000 张深度检查"
            assert "1000 张" in captured["text"] and "32-72 分钟" in captured["text"], \
                captured["text"]
        finally:
            win.rows = _backup

        # 6) 合并文字结果：WARN 覆盖 PASS → 行内 ⚠，文字数=1
        text_res = {"kind": "text", "status": "WARN", "value": 1,
                    "icon": "⚠", "reason": "检出文字 1 处",
                    "items": [{"text": "SALE", "score": 0.9}]}
        win._on_deep_row_done(0, text_res)
        for _ in range(4):
            app.processEvents()
        merged = win.rows[0].check_result
        assert merged["verdict"] == "WARN" and merged["text"]["value"] == 1, \
            merged["verdict"]
        assert win.table_result.item(0, 7).text().startswith("⚠"), \
            win.table_result.item(0, 7).text()

        # 7) 导出清单 CSV：加列 最长边/比例/白底/占比(不判)/文字数
        win.chk_same_dir.setChecked(False)
        win.ed_outdir.setText(d)
        win._export_manifest()
        csvs = [f for f in os.listdir(d)
                if f.startswith("nkart_manifest_") and f.endswith(".csv")]
        assert csvs, "W215：未生成导出清单 CSV"
        with open(os.path.join(d, csvs[0]), encoding="utf-8-sig",
                  newline="") as fh:
            lines = list(csv.reader(fh))
        head = lines[0]
        for col in ("最长边", "比例", "白底", "占比(不判)", "文字数"):
            assert col in head, ("W215：CSV 缺列", col, head)
        row0 = lines[1]
        edge = row0[head.index("最长边")]
        assert "1600" in edge and "PASS" in edge, edge
        assert row0[head.index("白底")] == "PASS", row0[head.index("白底")]
        assert row0[head.index("占比(不判)")].endswith("%"), \
            row0[head.index("占比(不判)")]
        assert row0[head.index("文字数")] == "1", row0[head.index("文字数")]
        print("[W215] 主图体检（校验卡/结果列/预检/深度确认/CSV 列）通过 ✔")
    finally:
        if win is not None:
            win.close()
            for _ in range(8):
                app.processEvents()


def test_w224_single_canvas():
    """W224（B 单画布，用户 15:26 拍板）：顶栏方案③（槽外「批量」描边钮）、
    编辑态胶片条常驻（同一 FilmStrip 实例搬进编辑页、紧凑）、●未保存/●已保存
    chip、未保存切态/切批量/切图底栏非模态浮条拦截、从批量返回恢复离开前状态、
    Ctrl+E / Ctrl+B / Ctrl+S / Ctrl+Enter / Esc 键位、746/1280/1920 三档不越界。"""
    from PySide6.QtCore import Qt as _Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QWidget
    import tempfile
    import editor_ui as EU
    from PIL import Image

    app = QApplication.instance()
    d = tempfile.mkdtemp(prefix="w224_")
    files = []
    for i in range(10):
        p = os.path.join(d, "b%02d.png" % (i + 1))
        Image.new("RGB", (320, 240), (30 + i * 10, 120, 170)).save(p)
        files.append(p)
    calls = []
    mw = None
    try:
        mw = EU.MediaWindow(on_batch=lambda: calls.append(1))
        mw.resize(1280, 860)
        mw.show()
        assert mw.open(files[0]), "W224：打开首图失败"
        assert mw.wait_loaded(60000), "W224：等图超时"
        for _ in range(20):
            app.processEvents()
        strip = mw.viewer.strip
        # —— W238/W241：顶栏不再放批量/看图|编辑，入口改为悬浮条「⧉ 批量」「✎ 编辑」 ——
        tb = mw.findChild(QWidget, "titleBar")
        assert tb is not None
        assert not hasattr(mw, "btn_batch"), "W241：顶栏批量钮应已移除"
        assert not hasattr(mw, "btn_view") and not hasattr(mw, "btn_edit")
        fb = mw.viewer.btn_float_batch
        fe = mw.viewer.btn_float_edit
        assert mw.viewer.float_dock.isAncestorOf(fb), \
            "W241：批量钮应在悬浮条内"
        assert mw.viewer.float_dock.isAncestorOf(fe), \
            "W241：编辑钮应在悬浮条内"
        assert fb.isEnabled() and fe.isEnabled(), "开图后批量/编辑应启用"
        assert fb.text() == "批量", fb.text()
        assert fe.text() == "编辑", fe.text()
        # —— 看图态：胶片条在看图页、非紧凑、chip 隐藏 ——
        assert mw.viewer._strip_row.indexOf(strip) >= 0
        assert not strip._compact
        assert mw.lbl_dirty.isHidden(), "W224：看图态不应显示脏 chip"
        # —— Ctrl+E → 编辑态（三重信号） ——
        QTest.keyClick(mw, _Qt.Key.Key_E, _Qt.KeyboardModifier.ControlModifier)
        for _ in range(10):
            app.processEvents()
        assert mw._mode == "edit", "W224：Ctrl+E 应切到编辑态"
        page = mw.page
        assert mw._mode == "edit" and mw.stack.currentWidget() is mw.page
        assert page._strip_lay.indexOf(strip) >= 0, \
            "W224：编辑态胶片条应常驻在编辑页"
        assert page._strip_host.isVisible(), "W224：编辑态胶片条宿主应可见"
        assert strip._compact is True, "W224：编辑态胶片条应紧凑"
        assert strip._foot.isHidden(), "W224：编辑态紧凑条隐藏翻页脚"
        assert not mw.lbl_dirty.isHidden() and \
            mw.lbl_dirty.text() == "● 已保存", mw.lbl_dirty.text()
        # —— 编辑一下（旋转 90°）→ 脏 + chip「未保存」 ——
        page.tools.setCurrentRow(1)
        for _ in range(6):
            app.processEvents()
        rot = [b for b in page._rot_btns
               if b.objectName() == "rotBtn" and b.text() == "90°"][0]
        rot.click()
        for _ in range(10):
            app.processEvents()
        assert page.is_dirty(), "W224：旋转后应脏"
        assert mw.lbl_dirty.text() == "● 未保存", mw.lbl_dirty.text()
        # —— 有脏 Ctrl+E：浮条拦截，不切态 ——
        QTest.keyClick(mw, _Qt.Key.Key_E, _Qt.KeyboardModifier.ControlModifier)
        for _ in range(6):
            app.processEvents()
        assert mw._mode == "edit", "W224：有脏时 Ctrl+E 不应直接切态"
        assert mw._guard.isVisible(), "W224：有脏切态应弹底栏浮条"
        assert [b.text() for b, _ in mw._guard._btns] == \
            ["保存并看图", "放弃并看图", "取消"], \
            [b.text() for b, _ in mw._guard._btns]
        gb = lambda t: [b for b, _ in mw._guard._btns
                        if b.text() == t][0]
        gb("取消").click()
        for _ in range(6):
            app.processEvents()
        assert mw._guard.isHidden() and mw._mode == "edit" and page.is_dirty()
        # —— Esc：先取消 → 有脏 → 守卫（W250② 统一为「保存并看图/放弃并看图」）
        QTest.keyClick(mw, _Qt.Key.Key_Escape)
        for _ in range(6):
            app.processEvents()
        assert mw._guard.isVisible() and mw._mode == "edit"
        gb("放弃并看图").click()
        for _ in range(10):
            app.processEvents()
        assert mw._mode == "view", "W224：放弃并看图应回看图态"
        assert mw.stack.currentWidget() is mw.viewer
        assert mw.viewer._strip_row.indexOf(strip) >= 0, \
            "W224：回看图态胶片条应回到画布下方"
        assert page._strip_lay.count() == 0 and page._strip_host.isHidden()
        assert not strip._compact
        assert mw.lbl_dirty.isHidden()
        assert not page.is_dirty() and not page.ed.can_undo, \
            "W224：放弃修改应恢复磁盘状态"
        # —— 再进编辑+脏 → 点顶栏「批量」被拦截 ——
        mw.set_mode("edit")
        for _ in range(8):
            app.processEvents()
        page.tools.setCurrentRow(1)
        for _ in range(4):
            app.processEvents()
        rot = [b for b in page._rot_btns
               if b.objectName() == "rotBtn" and b.text() == "90°"][0]
        rot.click()
        for _ in range(8):
            app.processEvents()
        assert page.is_dirty()
        mw.viewer.btn_float_batch.click()
        for _ in range(6):
            app.processEvents()
        assert calls == [] and mw._guard.isVisible(), \
            "W224：有脏进批量应被拦截"
        assert [b.text() for b, _ in mw._guard._btns] == \
            ["保存并批量", "放弃并批量", "取消"]
        gb("放弃并批量").click()
        for _ in range(8):
            app.processEvents()
        assert calls == [1], ("W224：批量回调应调用一次", calls)
        assert mw._resume and mw._resume["mode"] == "edit", mw._resume
        assert os.path.abspath(mw._resume["path"]) == \
            os.path.abspath(files[0])
        # —— 从批量返回 → 恢复离开前状态（编辑态+当前图+胶片条） ——
        mw._restore_after_batch()
        for _ in range(8):
            app.processEvents()
        assert mw._mode == "edit" and mw._resume is None
        assert page._strip_lay.indexOf(strip) >= 0 and strip._compact
        assert os.path.abspath(page.ed.path) == os.path.abspath(files[0])
        # —— Ctrl+B（无脏）→ 直接进批量 ——
        QTest.keyClick(mw, _Qt.Key.Key_B, _Qt.KeyboardModifier.ControlModifier)
        for _ in range(6):
            app.processEvents()
        assert calls == [1, 1] and mw._resume is not None
        mw._restore_after_batch()
        for _ in range(8):
            app.processEvents()
        assert mw._mode == "edit"
        # —— Ctrl+Enter 完成（无脏）→ 退出编辑回看图 ——
        QTest.keyClick(mw, _Qt.Key.Key_Return,
                       _Qt.KeyboardModifier.ControlModifier)
        for _ in range(10):
            app.processEvents()
        assert mw._mode == "view", "W224：Ctrl+Enter 完成应退回看图态"
        assert mw.stack.currentWidget() is mw.viewer
        assert mw.viewer._strip_row.indexOf(strip) >= 0 and not strip._compact
        # —— W227：Ctrl+S 只保存不退出（落盘、清脏、保留撤销栈） ——
        import time as _time

        def _wait_save(timeout=20.0):
            t0 = _time.time()
            while _time.time() - t0 < timeout:
                app.processEvents()
                wk = getattr(page, "_worker", None)
                if (wk is not None and wk.isFinished() and not page.is_dirty()
                        and getattr(page, "_after_save", None) is None):
                    break
                _time.sleep(0.02)
            app.processEvents()
            wk = getattr(page, "_worker", None)
            assert not page.is_dirty(), "W227：保存超时（仍为脏）"
            assert wk is not None and wk.isFinished(), "W227：保存线程未结束"

        def _rotate90():
            page.tools.setCurrentRow(1)
            for _ in range(4):
                app.processEvents()
            rb = [b for b in page._rot_btns
                  if b.objectName() == "rotBtn" and b.text() == "90°"][0]
            rb.click()
            for _ in range(10):
                app.processEvents()

        def _disk_size(p):
            with Image.open(p) as _im:
                return _im.size

        mw.set_mode("edit")
        for _ in range(8):
            app.processEvents()
        cur = mw._current_path()
        before = _disk_size(cur)
        _rotate90()
        assert page.is_dirty() and page.ed.can_undo, \
            "W227：旋转后应脏且可撤销"
        hist_before = len(page.ed.history)
        QTest.keyClick(mw, _Qt.Key.Key_S,
                       _Qt.KeyboardModifier.ControlModifier)
        _wait_save()
        assert mw._mode == "edit", "W227：Ctrl+S 只保存，不得退出编辑态"
        assert mw.lbl_dirty.text() == "● 已保存", mw.lbl_dirty.text()
        assert _disk_size(cur) == (before[1], before[0]), \
            ("W227：Ctrl+S 应把旋转结果落盘", before, _disk_size(cur))
        assert os.path.abspath(page.ed.path) == os.path.abspath(cur)
        assert len(page.ed.history) == hist_before, \
            "W227：Ctrl+S 不应清空撤销栈"
        assert len([f for f in os.listdir(os.path.dirname(cur))
                    if f.startswith("b") and f.endswith(".png")]) == 10, \
            "W227：Ctrl+S 应覆盖原文件，不另存新图"
        # —— W227：浮条「保存并看图」→ 落盘 + 切回看图态 ——
        mw.set_mode("edit")
        for _ in range(8):
            app.processEvents()
        cur = mw._current_path()
        before = _disk_size(cur)
        _rotate90()
        assert page.is_dirty(), "W227：保存并看图前应脏"
        QTest.keyClick(mw, _Qt.Key.Key_E,
                       _Qt.KeyboardModifier.ControlModifier)
        for _ in range(6):
            app.processEvents()
        assert mw._mode == "edit" and mw._guard.isVisible(), \
            "W227：有脏 Ctrl+E 应被浮条拦截"
        assert [b.text() for b, _ in mw._guard._btns] == \
            ["保存并看图", "放弃并看图", "取消"]
        gb("保存并看图").click()
        _wait_save()
        for _ in range(8):
            app.processEvents()
        assert mw._mode == "view", "W227：保存并看图应切回看图态"
        assert mw.stack.currentWidget() is mw.viewer
        assert mw.viewer._strip_row.indexOf(strip) >= 0 and not strip._compact
        assert mw._guard.isHidden() and mw.lbl_dirty.isHidden()
        assert not page.is_dirty() and _disk_size(cur) == (before[1], before[0])
        assert mw._mode == "view" and mw.stack.currentWidget() is mw.viewer
        # —— W227：浮条「保存并批量」→ 落盘 + 触发批量 + 记录返回态 ——
        mw.set_mode("edit")
        for _ in range(8):
            app.processEvents()
        cur = mw._current_path()
        before = _disk_size(cur)
        _rotate90()
        assert page.is_dirty(), "W227：保存并批量前应脏"
        calls_before = len(calls)
        mw.viewer.btn_float_batch.click()
        for _ in range(6):
            app.processEvents()
        assert mw._mode == "edit" and mw._guard.isVisible()
        assert len(calls) == calls_before, \
            "W227：点批量应先弹浮条，不得直接进入"
        assert [b.text() for b, _ in mw._guard._btns] == \
            ["保存并批量", "放弃并批量", "取消"]
        gb("保存并批量").click()
        _wait_save()
        for _ in range(8):
            app.processEvents()
        assert len(calls) == calls_before + 1, \
            "W227：保存并批量应在落盘成功后进入批量一次"
        assert mw._guard.isHidden() and not page.is_dirty()
        assert _disk_size(cur) == (before[1], before[0])
        assert mw._resume and mw._resume["mode"] == "edit" and \
            os.path.abspath(mw._resume["path"]) == os.path.abspath(cur), \
            mw._resume
        mw._restore_after_batch()
        for _ in range(8):
            app.processEvents()
        assert mw._mode == "edit" and mw._resume is None
        assert os.path.abspath(page.ed.path) == os.path.abspath(cur)
        # —— 编辑态三档宽度（746/1280/1920）：胶片条/属性卡/工具列不越界 ——
        mw._geom_clamped = True
        mw.set_mode("edit")
        for _ in range(8):
            app.processEvents()
        for w in (746, 1280, 1920):
            mw.resize(w, 900)
            for _ in range(8):
                app.processEvents()
            assert mw.width() == w, ("W224：宽度设定失败", w, mw.width())
            assert page._strip_host.isVisible(), \
                "W224：编辑态胶片条应始终可见 @%d" % w
            sb = page._strip_host.mapTo(
                mw, page._strip_host.rect().bottomRight())
            assert sb.x() <= mw.width(), \
                ("W224：胶片条越界", w, sb.x(), mw.width())
            pc = page.props_card.mapTo(mw, page.props_card.rect().bottomRight())
            assert pc.x() <= mw.width(), \
                ("W224：属性卡越界", w, pc.x(), mw.width())
            tl = page.tools.mapTo(mw, page.tools.rect().bottomRight())
            assert tl.x() <= page.props_card.x(), \
                ("W224：工具列压到属性卡", w, tl.x(), page.props_card.x())
        print("[W224] 单画布动线（方案③顶栏/胶片条常驻/未保存拦截/返回恢复/"
              "三档宽度）通过 ✔")
    finally:
        if mw is not None:
            mw.close()
            for _ in range(10):
                app.processEvents()


def test_w237_blur_brush():
    """W237：编辑页「模糊涂抹」工具沿轨迹落笔必须真正改变像素并入撤销栈。

    复现用户正式版 1.4.1 报修：工具 id=blur 被直接当 op_kind 传给 editor.apply()，
    而 editor._OPS 注册键是 blur_brush，_apply 吞掉 ValueError 后画面无变化。
    用高细节噪点图，在画布上按/拖/抬一笔，断言：入栈 label=模糊涂抹、状态非失败、
    笔画带内像素有变化且局部标准差下降（真高斯模糊）、撤销后恢复原样。
    """
    app = QApplication.instance() or QApplication(sys.argv)
    import tempfile
    import numpy as np
    from PIL import Image
    from PySide6.QtCore import QPointF, QEvent, Qt
    from PySide6.QtGui import QMouseEvent
    import editor_ui as EU

    d = tempfile.mkdtemp(prefix="w237_")
    src = os.path.join(d, "w237_noise.png")
    rng = np.random.default_rng(7)
    Image.fromarray(rng.integers(0, 256, (240, 320, 3), dtype=np.uint8)).save(src)
    mw = None
    try:
        mw = EU.MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        assert mw.open(src), "W237：打开样张失败"
        assert mw.wait_loaded(60000), "W237：等图超时"
        mw.set_mode("edit")
        for _ in range(12):
            app.processEvents()
        page, cv = mw.page, mw.page.canvas
        row = [i for i, (tid, _name) in enumerate(EU.TOOLS) if tid == "blur"][0]
        page.tools.setCurrentRow(row)
        for _ in range(6):
            app.processEvents()
        assert cv.mode == "blur", cv.mode
        assert page.props.currentIndex() == row, "W237：右侧应切到模糊涂抹面板"
        before = np.asarray(cv.ed.preview()).astype(np.int16).copy()
        band = (slice(101, 140), slice(61, 220))        # 笔画痕迹包围盒（笔径 32 + 余量）
        std_before = float(before[band].astype(np.float32).std())
        pts = [(80, 120), (140, 120), (200, 120)]
        wpts = [cv.to_widget(QPointF(x, y)) for x, y in pts]
        ev = QMouseEvent(QEvent.Type.MouseButtonPress, wpts[0],
                         Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier)
        cv.mousePressEvent(ev)
        for p in wpts[1:]:
            ev = QMouseEvent(QEvent.Type.MouseMove, p,
                             Qt.MouseButton.NoButton,
                             Qt.MouseButton.LeftButton,
                             Qt.KeyboardModifier.NoModifier)
            cv.mouseMoveEvent(ev)
        ev = QMouseEvent(QEvent.Type.MouseButtonRelease, wpts[-1],
                         Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier)
        cv.mouseReleaseEvent(ev)
        for _ in range(8):
            app.processEvents()
        after = np.asarray(cv.ed.preview()).astype(np.int16)
        diff = np.abs(after - before)
        changed = int((diff.sum(axis=2) > 0).sum())
        assert cv.ed.history == ["模糊涂抹"], \
            f"W237：模糊涂抹应入栈且 label 为「模糊涂抹」：{cv.ed.history}"
        assert "操作失败" not in page.status_lbl.text(), page.status_lbl.text()
        assert changed > 100, f"W237：涂抹后应有像素变化，实际 {changed} 像素"
        assert int(diff.max()) > 10, f"W237：涂抹强度过低 max_diff={int(diff.max())}"
        # 变化应落在笔画带内（禁止全图误改）
        outside = diff.sum(axis=2).copy()
        outside[band] = 0
        assert int(outside.sum()) == 0, "W237：笔画带外像素也被改动"
        std_after = float(after[band].astype(np.float32).std())
        assert std_after < std_before * 0.8, \
            f"W237：高斯模糊应明显降低局部噪点标准差 {std_before:.1f}→{std_after:.1f}"
        print("[W237] 模糊涂抹落笔改像素+入栈（std %.1f→%.1f，%d px）通过 ✔"
              % (std_before, std_after, changed))
        # 撤销回原图像素
        page.btn_undo.click()
        for _ in range(8):
            app.processEvents()
        undone = np.asarray(cv.ed.preview()).astype(np.int16)
        assert cv.ed.history == [], cv.ed.history
        assert int(np.abs(undone - before).max()) == 0, "W237：撤销后应恢复原像素"
    finally:
        if mw is not None:
            mw.close()
            for _ in range(8):
                app.processEvents()


def test_w229_floatbar_more():
    """W229（用户拍板方案 A）：看图态悬浮条四写文件钮（旋转↻/转格式/压缩/打印）
    收进 ⋯ 菜单；条上只留看图控件；打开图片后菜单项启用态跟原按钮口径一致。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import viewer as V
    from PySide6.QtWidgets import QAbstractButton

    src = make_src("w229_more.png", (320, 240))
    v = V.ImageViewer()
    v.show()
    v.resize(1100, 700)
    try:
        # W229 ①：条上不再有四个写文件钮的属性
        for name in ("btn_rotate", "btn_convert", "btn_compress", "btn_print"):
            assert not hasattr(v, name), f"W229：悬浮条不应再有 {name}"
        # W229 ②：无图时 ⋯ 菜单三项禁用
        assert not v.act_convert.isEnabled() and not v.act_compress.isEnabled() \
            and not v.act_print.isEnabled(), "无图时 ⋯ 菜单三项应禁用"
        # W229 ③：转格式在 ⋯ 里是子菜单，四文本齐
        assert v.act_convert.menu() is not None, "转格式应为 ⋯ 菜单的子菜单"
        sub = [a.text() for a in v.act_convert.menu().actions() if a.text()]
        for t in ("转为 PDF", "转为 Word", "转为 Excel", "更多工具"):
            assert t in sub, f"转格式子菜单缺 {t}：{sub}"
        # W229 ④：条上控件只剩看图件
        ctl_btns = [b.text() for b in v.ctl_bar.findChildren(QAbstractButton)]
        for t in ("↻", "转格式 ▾", "压缩", "打印"):
            assert t not in ctl_btns, f"悬浮条仍有旧钮 {t}：{ctl_btns}"
        tool_btns = [b.text() for b in v.tool_bar.findChildren(QAbstractButton)]
        assert tool_btns == ["图片信息", "提取文字", "⋯",
                             "批量", "编辑"], \
            f"W238：工具条应为看图三钮+批量/编辑：{tool_btns}"

        # W229 ⑤：打开图片后三项启用，且确实挂在 btn_more 菜单里
        assert v.open(src) and v.wait_loaded(), "打开失败"
        for _ in range(5):
            app.processEvents()
        assert v.act_convert.isEnabled() and v.act_compress.isEnabled() \
            and v.act_print.isEnabled(), "有图后 ⋯ 三项应启用"
        menu_acts = v.btn_more.menu().actions()
        for act in (v.act_convert, v.act_compress, v.act_print):
            assert act in menu_acts, f"{act.text()} 不在 ⋯ 菜单里"
        texts = [a.text() for a in menu_acts if a.text()]
        for t in ("转格式", "压缩…", "打印…",
                  "左转 90°", "右转 90°", "水平翻转", "垂直翻转"):
            assert t in texts, f"⋯ 菜单缺 {t}：{texts}"

        # 说明：PDF 页的菜单禁用/启用口径由 W233 用例 test_w233_pdf_open 单独验证。
        print("[W229] 悬浮条四钮收进 ⋯ 菜单（条上控件/菜单项/启用态）通过 ✔")
    finally:
        v.close()


def test_w233_pdf_open():
    """W233：open_pdf 用 QPdfDocument.render 逐页渲染（不再调不存在的 page()）。
    3 页 PDF → 不抛异常、页数=3、页图 1190×1684（A4 pt×2）、菜单态
    打印启用 / 转格式禁用 / 压缩禁用。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import viewer as V
    from PySide6.QtGui import QImage

    imgs = [make_src("w233_p%d.png" % (i + 1), (300, 200)) for i in range(3)]
    os.makedirs(WORK, exist_ok=True)
    pdf = os.path.join(WORK, "w233_a4.pdf")
    core.images_to_pdf(imgs, pdf, page_size="a4", page_mode="exact")

    v = V.ImageViewer()
    v.show()
    v.resize(1100, 700)
    try:
        assert v.open(pdf), "PDF 打开失败"
        for _ in range(8):
            app.processEvents()
        assert v.path == pdf and v.info.get("pages") == 3, v.info
        assert len(v.pages) == 3, f"页数应=3：{len(v.pages)}"
        for k, q in enumerate(v.pages):
            assert isinstance(q, QImage) and not q.isNull(), f"第 {k} 页不是 QImage"
            assert abs(q.width() - 1190) <= 2 and abs(q.height() - 1684) <= 2, \
                f"第 {k} 页尺寸应≈1190×1684：{q.width()}×{q.height()}"
        # 菜单三项态 + OCR 禁用（open_pdf 既有口径）
        assert v.act_print.isEnabled(), "PDF 应可打印当前页"
        assert not v.act_convert.isEnabled(), "PDF 源应禁用转格式"
        assert not v.act_compress.isEnabled(), "PDF 源应禁用压缩"
        assert not v.btn_ocr.isEnabled(), "PDF 源应禁用提取文字"
        # 翻页/切页不抛异常
        v.page_index = 1
        v._show_page(2)
        assert v.page_index == 2 and v.canvas.has_image(), "PDF 切页后画布应有图"
        print("[W233] PDF 3 页渲染/菜单态（打印启用·转格式压缩禁用）通过 ✔")
    finally:
        v.close()


def test_w237_hover_more_menu():
    """W237 追加第 3 条：看图悬浮条 ⋯ 悬停短延时自动弹菜单，路过不误弹，
    光标离开菜单区后自动收起；点击行为（InstantPopup）仍保留。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import viewer as V
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QCursor
    from PySide6.QtTest import QTest

    src = make_src("w237_hover.png", (800, 600))
    v = V.ImageViewer()
    v.resize(1200, 760)
    v.show()
    try:
        assert v.open(src) and v.wait_loaded(), "W237：打开样张失败"
        for _ in range(6):
            app.processEvents()
        assert v.btn_more.isEnabled(), "有图时 ⋯ 应可用"
        assert v.btn_more.popupMode() == v.btn_more.ToolButtonPopupMode.InstantPopup, \
            "点击弹出（InstantPopup）行为应保留"
        bc = v.btn_more.mapToGlobal(v.btn_more.rect().center())
        QCursor.setPos(bc)
        QTest.qWait(30)

        # 路过（<250ms）不得弹出
        QApplication.sendEvent(v.btn_more, QEvent(QEvent.Type.Enter))
        QTest.qWait(100)
        assert not v._more_menu.isVisible(), "W237：短暂路过不应弹出菜单"
        QApplication.sendEvent(v.btn_more, QEvent(QEvent.Type.Leave))
        QTest.qWait(320)
        assert not v._more_menu.isVisible(), "W237：离开后不应再弹出"

        # 持续悬停 250ms 后弹出
        QCursor.setPos(bc)
        QApplication.sendEvent(v.btn_more, QEvent(QEvent.Type.Enter))
        QTest.qWait(420)
        assert v._more_menu.isVisible(), "W237：悬停约 250ms 应自动弹出菜单"

        # 光标移到远处、离开菜单区后自动收起
        QCursor.setPos(v.mapToGlobal(QPoint(4, 4)))
        QTest.qWait(40)
        QApplication.sendEvent(v._more_menu, QEvent(QEvent.Type.Leave))
        QTest.qWait(420)
        assert not v._more_menu.isVisible(), "W237：光标离开菜单区后应自动收起"
        print("[W237] 悬浮条 ⋯ 悬停弹菜单/路过不弹/离开自动收起 通过 ✔")
    finally:
        v.close()


def test_w237_pan_cursor():
    """W237 追加第 5 条：放大/1:1 超出视口后自动手掌光标、左键可平移；
    缩回适应窗口恢复默认箭头；空格临时平移保留。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import viewer as V
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QKeyEvent, QMouseEvent

    src = make_src("w237_pan.png", (900, 1500))
    v = V.ImageViewer()
    v.resize(1000, 640)
    v.show()
    try:
        assert v.open(src) and v.wait_loaded(), "W237：打开样张失败"
        for _ in range(6):
            app.processEvents()
        cv = v.canvas
        assert cv._fit_mode == "window", cv._fit_mode
        assert cv.cursor().shape() == Qt.CursorShape.ArrowCursor, \
            f"适应窗口应为默认箭头：{cv.cursor().shape()}"
        assert not cv._is_pannable(), "适应窗口不应可平移"

        cv.actual_size()
        for _ in range(4):
            app.processEvents()
        assert cv._fit_mode is None and cv._is_pannable()
        assert cv.cursor().shape() == Qt.CursorShape.OpenHandCursor, \
            f"放大态应为张手光标：{cv.cursor().shape()}"

        # 左键拖动平移（不按空格）
        start = cv.rect().center()
        before = QPoint(cv._offset)
        press = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(start),
                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier)
        cv.mousePressEvent(press)
        assert cv.cursor().shape() == Qt.CursorShape.ClosedHandCursor, \
            "拖动中应为合手光标"
        delta = QPoint(34, 46)
        move = QMouseEvent(QEvent.Type.MouseMove, QPointF(start + delta),
                           Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier)
        cv.mouseMoveEvent(move)
        release = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(start + delta),
                              Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                              Qt.KeyboardModifier.NoModifier)
        cv.mouseReleaseEvent(release)
        assert cv._offset == before + delta, \
            f"放大态左键拖动应平移 {delta}：{before}→{cv._offset}"
        assert cv.cursor().shape() == Qt.CursorShape.OpenHandCursor, \
            "松开后应回到张手光标"

        # 缩回适应窗口 → 默认箭头
        cv.fit_window()
        for _ in range(4):
            app.processEvents()
        assert cv.cursor().shape() == Qt.CursorShape.ArrowCursor, \
            "缩回适应窗口应恢复默认箭头"

        # 空格临时切换仍保留
        kp = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space,
                       Qt.KeyboardModifier.NoModifier)
        cv.keyPressEvent(kp)
        assert cv.cursor().shape() == Qt.CursorShape.OpenHandCursor, \
            "空格按住应临时张手"
        kr = QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_Space,
                       Qt.KeyboardModifier.NoModifier)
        cv.keyReleaseEvent(kr)
        assert cv.cursor().shape() == Qt.CursorShape.ArrowCursor, \
            "空格松开应恢复箭头"
        print("[W237] 放大自动手掌光标/左键平移/缩回恢复/空格保留 通过 ✔")
    finally:
        v.close()


def test_w237_batch_default_simple():
    """W237 追加第 6 条：批量页每次打开默认「简单」，旧设置里的
    ui_mode=advanced 不得带回；保存时也不再写入 ui_mode。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import tempfile
    from PySide6.QtCore import QSettings

    mw = MainWindow()
    old_env = os.environ.pop("NKART_NO_SETTINGS", None)
    try:
        d = tempfile.mkdtemp(prefix="w237_set_")
        qs = QSettings(os.path.join(d, "set.ini"), QSettings.Format.IniFormat)
        qs.setValue("settings_version", 2)
        qs.setValue("ui_mode", "advanced")      # 模拟 1.4.1 曾保存过「高级」
        qs.sync()
        assert qs.value("ui_mode") == "advanced"
        mw.settings = qs
        mw.cmb_mode.setCurrentIndex(1)          # 当前界面停在高级
        mw._restore_settings()
        for _ in range(8):
            app.processEvents()
        assert mw.cmb_mode.currentIndex() == 0, \
            f"批量页应默认简单：{mw.cmb_mode.currentIndex()}"
        assert mw.seg_mode[0].isChecked() and not mw.seg_mode[1].isChecked(), \
            "分段控件当前值应为「简单」"
        assert mw._simple_mode(), "默认应为简单模式"
        # 保存后不得再持久化 ui_mode（先删掉模拟的旧键，防止把旧键误判成新写入）
        qs.remove("ui_mode")
        qs.sync()
        mw._save_settings()
        qs.sync()
        assert not qs.contains("ui_mode"), "保存设置不应再写入 ui_mode"
        print("[W237] 批量页默认简单（旧高级设置不带回、不再持久化）通过 ✔")
    finally:
        if old_env is not None:
            os.environ["NKART_NO_SETTINGS"] = old_env
        mw.close()


def test_w237_info_panel_no_jitter():
    """W237 追加第 8 条：信息面板打开时，鼠标沿主图右缘移动读取像素，
    面板/画布/图像位置必须稳定（根因：面板宽度随像素文字 sizeHint 变化）。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import numpy as np
    import tempfile
    from PIL import Image
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    import viewer as V

    d = tempfile.mkdtemp(prefix="w237_jitter_")
    src = os.path.join(d, "w237_tall.png")
    h, w = 1920, 1080
    xx = np.linspace(0, 255, w, dtype=np.uint8)[None, :]
    yy = np.linspace(0, 255, h, dtype=np.uint8)[:, None]
    arr = np.dstack([np.broadcast_to(xx, (h, w)),
                     np.broadcast_to(yy, (h, w)),
                     ((np.arange(h)[:, None] + np.arange(w)[None, :]) * 7) % 256]).astype(np.uint8)
    Image.fromarray(arr).save(src)

    v = V.ImageViewer()
    v.resize(1440, 900)
    v.show()
    try:
        assert v.open(src) and v.wait_loaded(), "W237：打开样张失败"
        for _ in range(6):
            app.processEvents()
        cv = v.canvas
        cv.zoom_at(1.45, cv.rect().center())
        v.panel.setVisible(True)
        for _ in range(8):
            app.processEvents()
        assert v.panel.width() == 256, f"面板应固定 256：{v.panel.width()}"
        geo0 = (cv.geometry().getRect(), v.panel.geometry().getRect(),
                QPointF(cv._offset), round(cv._scale, 6))
        # 沿主图右缘来回移动，制造不同长度/内容的像素读数
        y = cv.height() // 2
        for k in range(60):
            x = cv.width() - 12 - (k % 6) * 3
            ev = QMouseEvent(QEvent.Type.MouseMove, QPointF(x, y),
                             Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                             Qt.KeyboardModifier.NoModifier)
            cv.mouseMoveEvent(ev)
            if k % 5 == 0:
                for _ in range(2):
                    app.processEvents()
        for _ in range(8):
            app.processEvents()
        geo1 = (cv.geometry().getRect(), v.panel.geometry().getRect(),
                QPointF(cv._offset), round(cv._scale, 6))
        assert geo1 == geo0, f"W237：右缘悬停导致布局跳动：{geo0} → {geo1}"
        assert v.panel.width() == 256, v.panel.width()
        # W242：增强后的卡片内容也在，悬停读数仍不得改变几何
        basic = v.panel._lines.text()
        assert "长宽比" in basic and "MP" in basic and "方向" in basic, basic
        assert "PNG" in basic and "字节" in basic, basic
        assert v.panel._fmt_lines.text() != "—", v.panel._fmt_lines.text()
        assert v.panel._color_lines.text().startswith("ICC："), \
            v.panel._color_lines.text()
        assert "像素：" in v.panel._lines.text(), \
            "W237：悬停应追加像素读数"
        print("[W237] 信息面板悬停像素不改变面板/画布几何（无整屏抖动）通过 ✔")
    finally:
        v.close()


def test_w238_theme_entries():
    """W238/W241：主题胶囊在批量空态/看图/编辑三页常驻；批量、看图顶栏胶囊、
    看图 ⋯ 菜单三个入口都能翻转主题并写入 QSettings；_current 清空后能从
    QSettings 读回（重启保持）；两窗胶囊 rect 对齐（右间距/y/尺寸一致）。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import tempfile
    from PySide6.QtCore import QSettings, QCoreApplication
    import editor_ui as EU
    from design import theme_manager as tm

    old_current = tm.current()
    old_no = os.environ.pop("NKART_NO_SETTINGS", None)
    old_theme_env = os.environ.pop("NKART_THEME", None)
    old_fmt = QSettings.defaultFormat()
    old_org = QCoreApplication.organizationName()
    old_appname = QCoreApplication.applicationName()
    d = tempfile.mkdtemp(prefix="w238_theme_")
    mw = win = None
    try:
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat,
                          QSettings.Scope.UserScope, os.path.join(d, "qs"))
        QCoreApplication.setOrganizationName("NkartW238Test")
        QCoreApplication.setApplicationName("NkartW238Test")
        qs = QSettings()
        qs.clear()
        qs.sync()
        assert tm.apply(app, tm.LIGHT), "W238：切浅色失败"
        mw = EU.MediaWindow(on_batch=lambda: None)
        mw.resize(1280, 860)
        mw.show()
        win = MainWindow()
        win.resize(1280, 860)
        win.show()
        for _ in range(12):
            app.processEvents()
        # —— 批量页空态：顶栏胶囊可见（主题入口不再埋在 ⋯ 里） ——
        assert win.theme_switch.isVisible(), "W238：批量空态顶栏缺主题胶囊"
        assert win.btn_back.isVisible() and win.btn_back.text() == "‹ 返回看图"
        assert win.lbl_top_title.text() == "批量处理"
        assert tm.current() == tm.LIGHT
        # —— 入口 1：批量页顶栏胶囊 ——
        win.theme_switch.click()
        for _ in range(8):
            app.processEvents()
        assert tm.current() == tm.DARK, "W238：批量页胶囊点击应切深色"
        assert tm.saved(app) == tm.DARK
        assert QSettings().value("ui/theme") == tm.DARK, \
            "W238：主题未写入 QSettings（重启无法保持）"
        # —— 入口 2：看图顶栏胶囊（看图/编辑共用同一顶栏） ——
        assert mw.theme_switch.isVisible(), "W238：看图态顶栏缺主题胶囊"
        mw.theme_switch.click()
        for _ in range(8):
            app.processEvents()
        assert tm.current() == tm.LIGHT
        assert QSettings().value("ui/theme") == tm.LIGHT
        # —— 入口 3：看图 ⋯ 菜单里的主题切换（复用同一 toggle） ——
        mw.viewer._refresh_more_theme_action()
        assert mw.viewer.act_theme.text() == "切换深色主题", \
            mw.viewer.act_theme.text()
        mw.viewer._toggle_theme_from_menu()
        for _ in range(8):
            app.processEvents()
        assert tm.current() == tm.DARK
        assert QSettings().value("ui/theme") == tm.DARK
        mw.viewer._refresh_more_theme_action()
        assert mw.viewer.act_theme.text() == "切换浅色主题", \
            mw.viewer.act_theme.text()
        # —— “重启保持”：清掉内存中的 _current 后从 QSettings 读回 ——
        tm._current = None
        assert tm.current() == tm.DARK, "W238：重启后未从 QSettings 读回主题"
        # —— 三页胶囊位置一致（批量页 vs 看图/编辑页，同宽 1280） ——
        assert win.theme_switch.size().width() == 68 \
            and win.theme_switch.size().height() == 28, \
            win.theme_switch.size()
        p_batch = win.theme_switch.mapTo(win, QPoint(0, 0))
        p_view = mw.theme_switch.mapTo(mw, QPoint(0, 0))
        # 两窗顶栏右侧结构相同：‹胶囊› + 8 + 关于 + 16 + 三键(46×3) + 0 边距
        right_gap = lambda p, w: w - (p.x() + 68)
        assert right_gap(p_batch, win.width()) == right_gap(p_view, mw.width()) \
            and p_batch.y() == p_view.y(), \
            f"W238：批量/看图顶栏胶囊位置不一致：{p_batch} / {p_view}"
        # —— 编辑态（同一 MediaWindow 顶栏）胶囊仍在且指向同一 rect ——
        src = make_src("w238_theme.png", (320, 240))
        assert mw.open(src) and mw.wait_loaded(60000), "W238：测试图打开失败"
        for _ in range(8):
            app.processEvents()
        mw.set_mode("edit")
        for _ in range(8):
            app.processEvents()
        assert mw._mode == "edit"
        p_edit = mw.theme_switch.mapTo(mw, QPoint(0, 0))
        assert p_edit == p_view, f"W238：编辑态胶囊位置漂移：{p_view}→{p_edit}"
        assert mw.theme_switch.isVisible(), "W238：编辑态顶栏缺主题胶囊"
        # —— 编辑态入口点击也要翻转 + 持久化 ——
        before_edit = tm.current()
        mw.theme_switch.click()
        for _ in range(8):
            app.processEvents()
        assert tm.current() != before_edit, "W238：编辑态胶囊点击未翻转主题"
        assert QSettings().value("ui/theme") == tm.current(), \
            "W238：编辑态主题未写入 QSettings"
        print("[W238] 主题入口三处（批量空态/看图/编辑）+ 持久化 + 三页胶囊对齐 通过 ✔")
    finally:
        if mw is not None:
            mw.close()
        if win is not None:
            win.close()
        for _ in range(6):
            app.processEvents()
        if old_no is None:
            os.environ.pop("NKART_NO_SETTINGS", None)
        else:
            os.environ["NKART_NO_SETTINGS"] = old_no
        if old_theme_env is None:
            os.environ.pop("NKART_THEME", None)
        else:
            os.environ["NKART_THEME"] = old_theme_env
        QSettings.setDefaultFormat(old_fmt)
        QCoreApplication.setOrganizationName(old_org)
        QCoreApplication.setApplicationName(old_appname)
        tm.apply(app, old_current)


def test_w238_dirty_chip_radius():
    """W238 第 12 条：#W224 的 ●未保存/●已保存 chip 对齐设计稿小圆角矩形
    （r=8，非全圆胶囊）；浅/深双主题下未保存均为橙系。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import editor_ui as EU
    from design import theme_manager as tm

    old_current = tm.current()
    mw = EU.MediaWindow()
    try:
        mw.resize(1280, 860)
        mw.show()
        src = make_src("w238_chip.png", (320, 240))
        assert mw.open(src) and mw.wait_loaded(60000), "W238：测试图打开失败"
        for _ in range(6):
            app.processEvents()
        mw.set_mode("edit")
        for _ in range(6):
            app.processEvents()
        lbl = mw.lbl_dirty
        assert not lbl.isHidden(), "W238：编辑态应显示保存状态 chip"
        assert "border-radius:8px" in lbl.styleSheet() \
            and "999px" not in lbl.styleSheet(), \
            f"W238：已保存 chip 应为小圆角矩形：{lbl.styleSheet()}"
        mw.page._on_inplace_edited()
        for _ in range(6):
            app.processEvents()
        assert lbl.text() == "● 未保存", lbl.text()
        s_dark = lbl.styleSheet()
        assert "border-radius:8px" in s_dark and "999px" not in s_dark, s_dark
        # 切浅色：chip 样式随主题重刷（_on_theme_changed 里调用 _update_dirty_chip）
        mw.theme_switch.click()
        for _ in range(8):
            app.processEvents()
        assert tm.current() == tm.LIGHT
        assert lbl.text() == "● 未保存"
        s_light = lbl.styleSheet()
        assert "border-radius:8px" in s_light and "999px" not in s_light, s_light
        assert s_light != s_dark, "W238：切主题后未保存 chip 颜色未刷新"
        assert ("#b45309" in s_light) != ("#fbbf24" in s_light), \
            f"W238：浅色未保存应为橙系：{s_light}"
        print("[W238] 保存状态 chip 小圆角矩形 + 双主题橙系刷新 通过 ✔")
    finally:
        if tm.current() != old_current:
            mw.theme_switch.click()
            for _ in range(6):
                app.processEvents()
        mw.close()


def test_w238_batch_back_restore():
    """W238/W241：批量页返回钮「‹ 返回看图」回到离开前态（编辑态+当前图+
    胶片条位置）；批量页顶栏统一（返回钮/标题/主题胶囊/窗控）。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import tempfile
    from PIL import Image

    d = tempfile.mkdtemp(prefix="w238_back_")
    files = []
    for i in range(24):
        p = os.path.join(d, "s%02d.png" % (i + 1))
        Image.new("RGB", (240, 180), (40 + i * 7, 120, 170)).save(p)
        files.append(p)
    main = None
    try:
        main = MainWindow()
        main.resize(1280, 860)
        main.show()
        for _ in range(8):
            app.processEvents()
        main.open_editor(files[0], mode="edit")
        for _ in range(6):
            app.processEvents()
        mw = main._media_win
        assert mw is not None and mw.wait_loaded(60000), "W238：看图窗打开失败"
        for _ in range(8):
            app.processEvents()
        assert mw._mode == "edit"
        strip = mw.viewer.strip
        assert strip.set_directory(files[0]) == len(files), "W238：胶片条装载失败"
        for _ in range(8):
            app.processEvents()
        mw.set_mode("edit")
        for _ in range(8):
            app.processEvents()
        bar = strip._scroll.horizontalScrollBar()
        assert bar.maximum() > 0, "W238：胶片条应可横向滚动（样本数不足）"
        bar.setValue(min(120, bar.maximum()))
        for _ in range(6):
            app.processEvents()
        before = bar.value()
        assert before > 0
        mw.viewer.btn_float_batch.click()
        for _ in range(8):
            app.processEvents()
        assert main.isVisible(), "W238：看图悬浮条「批量」应显示批量页"
        assert main.lbl_top_title.text() == "批量处理"
        assert main.btn_back.isVisible() and main.btn_back.text() == "‹ 返回看图"
        assert main.theme_switch.isVisible(), "W238：批量页顶栏缺主题胶囊"
        main.btn_back.click()
        for _ in range(20):
            app.processEvents()
        assert not main.isVisible() and mw.isVisible(), \
            "W238：批量页返回钮应回到看图/编辑窗"
        assert mw._mode == "edit", f"W238：返回后应仍在编辑态：{mw._mode}"
        assert os.path.abspath(mw._current_path()) == os.path.abspath(files[0]), \
            "W238：返回后当前图应不变"
        assert mw._resume is None, "W238：返回后应已消费批量前恢复信息"
        assert strip._scroll.horizontalScrollBar().value() == before, \
            f"W238：返回后胶片条位置应恢复：{before}→" \
            f"{strip._scroll.horizontalScrollBar().value()}"
        print("[W238] 批量页返回恢复（编辑态/当前图/胶片条位置）+ 统一顶栏 通过 ✔")
    finally:
        if main is not None:
            if main._media_win is not None:
                main._media_win.close()
            main.close()
        for _ in range(6):
            app.processEvents()


def test_w238_text_inline_editor():
    """W238 Bug2：选文字工具直接点画布就地出输入框，回车确认/Esc 取消；
    双击已放置文字再编辑（仅最后一条，不新增 op）；右栏保留字体/字号/颜色。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import tempfile
    from PIL import Image
    from PySide6.QtCore import Qt, QEvent, QPointF
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLineEdit
    import editor_ui as EU

    d = tempfile.mkdtemp(prefix="w238_text_")
    src = os.path.join(d, "t.png")
    Image.new("RGB", (320, 240), (30, 90, 160)).save(src)
    mw = None
    try:
        mw = EU.MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        assert mw.open(src) and mw.wait_loaded(60000), "W238：测试图打开失败"
        for _ in range(8):
            app.processEvents()
        mw.set_mode("edit")
        for _ in range(8):
            app.processEvents()
        page, cv = mw.page, mw.page.canvas
        assert not hasattr(page, "ed_text"), "W238：右栏不应再有预填内容输入框"
        page.tools.setCurrentRow(6)      # 文字
        for _ in range(6):
            app.processEvents()
        assert cv.mode == "text"
        # ① 点画布空地 → 就地出输入框（不是先往右栏填字）
        p1 = QPoint(cv.width() // 2, cv.height() // 2)
        QTest.mouseClick(cv, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier, p1)
        for _ in range(6):
            app.processEvents()
        ed1 = cv._inline
        assert isinstance(ed1, QLineEdit) and ed1.isVisible(), \
            "W238：点画布应原地出现文字输入框"
        assert cv._inline_op is None
        # ② 输入 + 回车确认 → 生成一条 text op，标脏
        ed1.setText("你好")
        QTest.keyClick(ed1, Qt.Key.Key_Return)
        for _ in range(8):
            app.processEvents()
        assert cv._inline is None, "W238：回车后输入框应收起"
        ops = page.ed.stack.ops
        assert len(ops) == 1 and ops[-1].kind == "text", \
            f"W238：应生成一条文字 op：{[(o.kind) for o in ops]}"
        assert ops[-1].params.get("text") == "你好", ops[-1].params
        assert len(page.ed.history) == 1
        assert page.is_dirty(), "W238：文字入栈后应为未保存"
        assert mw.lbl_dirty.text() == "● 未保存", mw.lbl_dirty.text()
        # ③ 再点空地 + Esc → 取消，不新增 op
        p2 = QPoint(cv.width() // 4, cv.height() // 4)
        QTest.mouseClick(cv, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier, p2)
        for _ in range(6):
            app.processEvents()
        ed2 = cv._inline
        assert ed2 is not None and ed2.isVisible()
        ed2.setText("丢弃")
        QTest.keyClick(ed2, Qt.Key.Key_Escape)
        for _ in range(6):
            app.processEvents()
        assert cv._inline is None, "W238：Esc 后输入框应收起"
        assert len(page.ed.stack.ops) == 1, "W238：Esc 取消不应生成 op"
        # ④ 双击已放置文字 → 预填「你好」→ 改「再见」→ 栈仍 1 条（不重复放置）
        ev = QMouseEvent(QEvent.Type.MouseButtonDblClick, QPointF(p1),
                         Qt.MouseButton.LeftButton,
                         Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier)
        cv.mouseDoubleClickEvent(ev)
        for _ in range(6):
            app.processEvents()
        ed3 = cv._inline
        assert ed3 is not None and ed3.isVisible(), "W238：双击文字应可就地再编辑"
        assert ed3.text() == "你好", f"W238：再编辑应预填原文：{ed3.text()!r}"
        ed3.setText("再见")
        QTest.keyClick(ed3, Qt.Key.Key_Return)
        for _ in range(8):
            app.processEvents()
        assert len(page.ed.stack.ops) == 1, "W238：再编辑不应新增 op"
        assert page.ed.stack.ops[-1].params.get("text") == "再见"
        assert len(page.ed.history) == 1, "W238：就地再编辑不增加撤销步数"
        # ⑤ 撤/重做仍可回放（就地改参数仍在原有撤销步里）
        page.undo()
        for _ in range(8):
            app.processEvents()
        assert page.ed.stack.ops == [], "W238：撤销后应无文字 op"
        page.redo()
        for _ in range(8):
            app.processEvents()
        assert len(page.ed.stack.ops) == 1
        # 右栏保留字体/字号/颜色/对齐参数设置
        for name in ("cmb_font", "chk_bold", "_align_btns"):
            assert hasattr(page, name), f"W238：右栏缺 {name} 参数控件"
        print("[W238] 文字工具就地输入/回车确认/Esc 取消/双击再编辑最后一条 通过 ✔")
    finally:
        if mw is not None:
            mw.close()
        for _ in range(6):
            app.processEvents()


def test_w242_info_panel_and_crop_pairs():
    """W242：①信息面板增强（JPEG/PNG/WebP/TIFF 字段、EXIF、ICC/Alpha、主色调、卡片）
    ②裁剪比例成对切换（3:4↔4:3、2:3↔3:2、9:16↔16:9）与三段控件同步。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import tempfile
    from PIL import Image, PngImagePlugin
    import viewer as V
    import editor_ui as EU

    d = tempfile.mkdtemp(prefix="w242_")
    # —— ① JPEG q=90 + EXIF + GPS ——
    ex = Image.Exif()
    ex[271] = "TestCam"
    ex[272] = "X100"
    ex[305] = "Photoshop"
    ifd = ex.get_ifd(0x8769)
    ifd[36867] = "2024:01:02 03:04:05"
    ifd[33437] = 2.8
    ifd[33434] = 0.004
    ifd[34855] = 400
    ifd[37386] = 50.0
    gps = ex.get_ifd(0x8825)
    gps[1] = "N"
    gps[2] = (39.0, 54.0, 26.0)
    gps[3] = "E"
    gps[4] = (116.0, 23.0, 29.0)
    jp = os.path.join(d, "w242_q90.jpg")
    Image.new("RGB", (320, 200), (200, 80, 40)).save(
        jp, quality=90, exif=ex)
    ji = V.image_info(jp)
    jd = dict(ji["details"])
    assert "色度采样" in jd and "扫描方式" in jd, ji["details"]
    assert "基线" in jd["扫描方式"], jd
    assert "约 90" in jd.get("估计质量", ""), jd.get("估计质量")
    assert "EXIF 缩略图" in jd, jd
    assert ji["color"]["icc"] in ("sRGB", "无"), ji["color"]
    assert 1 <= len(ji["palette"]) <= 5, ji["palette"]
    exd = ji["exif"]
    assert exd.get("相机") == "TestCam X100", exd
    assert exd.get("光圈") == "f/2.8" and exd.get("ISO") == "ISO 400", exd
    assert exd.get("快门") == "1/250 s" and "50 mm" in exd.get("焦距", ""), exd
    assert "GPS" in exd and exd.get("Software") == "Photoshop", exd
    assert "AI 标记" not in exd, exd

    # —— PNG 文本/AI 标记/alpha/位深 ——
    pn = os.path.join(d, "w242_ai.png")
    met = PngImagePlugin.PngInfo()
    met.add_text("Software", "Stable Diffusion WebUI")
    Image.new("RGBA", (120, 80), (10, 120, 220, 128)).save(
        pn, pnginfo=met)
    pi = V.image_info(pn)
    pd = dict(pi["details"])
    assert pd.get("位深") == "8 bit" and "RGBA" in pd.get("颜色类型", ""), pd
    assert pd.get("文本块") == "有" and pi["color"]["alpha"] is True, pd
    assert "Stable Diffusion" in pi["exif"].get("AI 标记", ""), pi["exif"]

    # —— WebP 无损/有损 + TIFF 多页 ——
    for lossless in (False, True):
        wp = os.path.join(d, f"w242_{lossless}.webp")
        Image.new("RGB", (64, 48), (1, 200, 3)).save(
            wp, lossless=lossless)
        wd = dict(V.image_info(wp)["details"])
        assert ("无损" if lossless else "有损") in wd.get("压缩方式", ""), wd
    tf = os.path.join(d, "w242.tif")
    pgs = [Image.new("RGB", (50, 40), (i * 50, 0, 0)) for i in range(2)]
    pgs[0].save(tf, save_all=True, append_images=pgs[1:], compression="tiff_lzw")
    ti = V.image_info(tf)
    td = dict(ti["details"])
    assert ti.get("pages") == 2 and td.get("页数") == "2", (ti.get("pages"), td)
    assert "LZW" in td.get("首页压缩", ""), td

    # —— InfoPanel：卡片分组/固定 256/字段 ——
    panel = V.InfoPanel()
    panel.resize(256, 620)
    panel.show()
    for _ in range(4):
        app.processEvents()
    panel.set_info(ji)
    for _ in range(4):
        app.processEvents()
    assert panel.width() == 256, panel.width()
    basic = panel._lines.text()
    for word in ("长宽比", "MP", "方向", "DPI", "字节", "格式"):
        assert word in basic, (word, basic)
    assert "320 × 200 px" in basic, basic
    assert "估计质量" in panel._fmt_lines.text() or \
        "约 90" in panel._fmt_lines.text(), panel._fmt_lines.text()
    assert "色度采样" in panel._fmt_lines.text(), panel._fmt_lines.text()
    assert "ICC：" in panel._color_lines.text() and \
        "Alpha：" in panel._color_lines.text(), panel._color_lines.text()
    labels = [w.text() for w in panel._palette_box.findChildren(
        V.QLabel)]
    assert any(t.startswith("#") for t in labels), labels
    assert panel._shoot_card.isVisibleTo(panel), "有 EXIF 应显示拍摄信息卡"
    assert "相机：TestCam X100" in panel._shoot_lines.text(), \
        panel._shoot_lines.text()
    panel.set_info(pi)
    for _ in range(4):
        app.processEvents()
    assert "AI 标记" in panel._shoot_lines.text(), panel._shoot_lines.text()
    assert "Alpha：有" in panel._color_lines.text(), panel._color_lines.text()
    assert "位深：8 bit" in panel._fmt_lines.text(), panel._fmt_lines.text()
    panel.set_info({"name": "x.pdf", "size": 12345, "format": "PDF",
                    "mode": "多页", "width": 0, "height": 0, "dpi": None,
                    "pages": 3, "details": [("页数", "3")],
                    "color": {"icc": "无", "alpha": False},
                    "palette": []})
    for _ in range(4):
        app.processEvents()
    assert "页数：3" in panel._lines.text()
    assert "页数：3" in panel._fmt_lines.text()
    assert not panel._shoot_card.isVisibleTo(panel), "无 EXIF 应整组隐藏"
    panel.close()

    # —— ② 裁剪比例成对切换 ——
    src = os.path.join(d, "w242_crop.png")
    Image.new("RGB", (320, 240), (90, 140, 200)).save(src)
    mw = None
    try:
        mw = EU.MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        assert mw.open(src) and mw.wait_loaded(60000), "W242：打开样张失败"
        mw.set_mode("edit")
        for _ in range(10):
            app.processEvents()
        page = mw.page
        cv = page.canvas
        page.tools.setCurrentRow(0)
        for _ in range(6):
            app.processEvents()
        pair_items = list(page._crop_pair_btns)
        assert [l for l, _r, _b in pair_items] == [
            "4:3", "3:4", "3:2", "2:3", "16:9", "9:16"], \
            [l for l, _r, _b in pair_items]
        assert all(b.property("seg") == "true" for _l, _r, b in pair_items)
        pair = lambda name: [b for l, _r, b in page._crop_pair_btns
                             if l == name][0]
        seg = lambda name: [b for l, _r, b in page._crop_seg_btns
                            if l == name][0]
        none_seg = lambda: not any(b.isChecked()
                                   for _l, _r, b in page._crop_seg_btns)

        pair("4:3").click()
        for _ in range(4):
            app.processEvents()
        assert abs(cv._crop_ratio - 4 / 3) < 1e-6 and \
            page.cmb_ratio.currentText() == "4:3" and seg("4:3").isChecked()
        pair("3:4").click()
        for _ in range(4):
            app.processEvents()
        assert abs(cv._crop_ratio - 3 / 4) < 1e-6 and \
            page.cmb_ratio.currentText() == "3:4"
        assert pair("3:4").isChecked() and not pair("4:3").isChecked()
        assert none_seg(), "W242：竖比例不应误亮横分段"
        pair("9:16").click()
        for _ in range(4):
            app.processEvents()
        assert abs(cv._crop_ratio - 9 / 16) < 1e-6 and \
            page.cmb_ratio.currentText() == "9:16"
        assert not seg("16:9").isChecked()
        seg("16:9").click()
        for _ in range(4):
            app.processEvents()
        assert abs(cv._crop_ratio - 16 / 9) < 1e-6 and \
            page.cmb_ratio.currentText() == "16:9"
        assert pair("16:9").isChecked() and not pair("9:16").isChecked()
        page.cmb_ratio.setCurrentText("2:3")
        for _ in range(4):
            app.processEvents()
        assert abs(cv._crop_ratio - 2 / 3) < 1e-6 and \
            pair("2:3").isChecked() and not pair("3:2").isChecked()
        pair("3:2").click()
        for _ in range(4):
            app.processEvents()
        assert abs(cv._crop_ratio - 3 / 2) < 1e-6 and \
            page.cmb_ratio.currentText() == "3:2"
        # 选中竖比例后改宽 → 高按比例自动算（3:4 → 160×213）
        pair("3:4").click()
        for _ in range(4):
            app.processEvents()
        page.ed_crop_w.setText("160")
        page.ed_crop_w.setFocus()
        page.ed_crop_w.editingFinished.emit()
        for _ in range(6):
            app.processEvents()
        assert cv._crop is not None
        assert (round(cv._crop.width()), round(cv._crop.height())) == \
            (160, 213), (cv._crop.width(), cv._crop.height())
        assert page.ed_crop_h.text() == "213", page.ed_crop_h.text()
        print("[W242] 信息面板增强（字段/EXIF/ICC/主色调/卡片）+ 裁剪比例成对切换 通过 ✔")
    finally:
        if mw is not None:
            mw.close()
        for _ in range(6):
            app.processEvents()


def test_w245_editor_cancel_button():
    """W245-1：编辑态底栏三钮「取消 → 另存为… → 完成」；取消=ghost 文字钮；
    无脏直接回看图；有脏走现有守卫；浮条取消留编辑不改，放弃并看图回看图且
    磁盘 sha 不变；Esc 同义保留；浅深×746/1280/1920 底栏按钮 rect 完整。"""
    app = QApplication.instance() or QApplication(sys.argv)
    import hashlib
    import tempfile
    from PySide6.QtCore import QPoint, Qt as _Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication as _QA  # noqa: F401
    from PIL import Image
    import editor_ui as EU
    from design import theme_manager as tm

    d = tempfile.mkdtemp(prefix="w245_")
    src = os.path.join(d, "w245.png")
    Image.new("RGB", (320, 240), (90, 130, 170)).save(src)
    _sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
    sha0 = _sha(src)
    old_theme = tm.current()
    mw = None
    try:
        mw = EU.MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        assert mw.open(src) and mw.wait_loaded(60000), "W245：打开失败"
        for _ in range(8):
            app.processEvents()
        mw.set_mode("edit")
        for _ in range(10):
            app.processEvents()
        page = mw.page
        assert mw._mode == "edit"
        # ① 三钮存在、文案、顺序 取消 → 另存为… → 完成
        for name, txt in (("btn_cancel", "取消"),
                          ("btn_saveas", "另存为…"),
                          ("btn_save", "完成")):
            b = getattr(page, name)
            assert b.isVisible() and b.isEnabled() and b.text() == txt, \
                ("W245：底栏钮异常", name, b.text(), b.isVisible())
        xs = [getattr(page, n).mapTo(mw, QPoint(0, 0)).x()
              for n in ("btn_cancel", "btn_saveas", "btn_save")]
        assert xs[0] < xs[1] < xs[2], ("W245：底栏三钮顺序不对", xs)
        # 取消必须是 ghost 文字钮（透明底、无边框），弱于描边「另存为…」
        qss = page.btn_cancel.styleSheet()
        assert "transparent" in qss and "border:none" in qss, qss
        assert page.btn_cancel.objectName() == "ghostBtn", \
            page.btn_cancel.objectName()
        assert page.btn_saveas.objectName() == "secondary"
        assert page.btn_save.objectName() == "primary"

        # ② 无脏：点取消直接回看图，磁盘不变
        page.btn_cancel.click()
        for _ in range(8):
            app.processEvents()
        assert mw._mode == "view" and mw.stack.currentWidget() is mw.viewer, \
            "W245：无脏取消应直接回看图"
        assert not page.is_dirty() and _sha(src) == sha0

        def _rot90():
            page.tools.setCurrentRow(1)
            for _ in range(4):
                app.processEvents()
            rb = [b for b in page._rot_btns
                  if b.objectName() == "rotBtn" and b.text() == "90°"][0]
            rb.click()
            for _ in range(8):
                app.processEvents()

        def _guard_btn(text):
            return [b for b, _ in mw._guard._btns if b.text() == text][0]

        # ③ 有脏：点取消 → 浮条拦截（保存并看图/放弃并看图/取消）
        mw.set_mode("edit")
        for _ in range(8):
            app.processEvents()
        _rot90()
        assert page.is_dirty() and mw.lbl_dirty.text() == "● 未保存"
        page.btn_cancel.click()
        for _ in range(8):
            app.processEvents()
        assert mw._guard.isVisible() and mw._mode == "edit", \
            "W245：有脏点取消应弹底栏浮条并留在编辑态"
        assert [b.text() for b, _ in mw._guard._btns] == \
            ["保存并看图", "放弃并看图", "取消"], \
            [b.text() for b, _ in mw._guard._btns]
        assert _sha(src) == sha0, "W245：弹守卫时不得写盘"
        # 浮条「取消」→ 留编辑态，改动不丢，磁盘不变
        _guard_btn("取消").click()
        for _ in range(8):
            app.processEvents()
        assert mw._guard.isHidden() and mw._mode == "edit"
        assert page.is_dirty(), "W245：浮条取消后改动应保留"
        assert _sha(src) == sha0
        # 再次点取消 → 浮条「放弃并看图」→ 回看图且磁盘 sha 不变
        page.btn_cancel.click()
        for _ in range(8):
            app.processEvents()
        assert mw._guard.isVisible()
        _guard_btn("放弃并看图").click()
        for _ in range(10):
            app.processEvents()
        assert mw._mode == "view" and mw.stack.currentWidget() is mw.viewer, \
            "W245：放弃并看图应回看图态"
        assert not page.is_dirty() and _sha(src) == sha0, \
            "W245：放弃并看图不得改磁盘"
        assert mw.lbl_dirty.isHidden(), "W245：回看图后 chip 应隐藏"

        # ④ Esc 同义保留（有脏仍是同一守卫链路）
        mw.set_mode("edit")
        for _ in range(8):
            app.processEvents()
        _rot90()
        assert page.is_dirty()
        QTest.keyClick(mw, _Qt.Key.Key_Escape)
        for _ in range(8):
            app.processEvents()
        assert mw._guard.isVisible() and mw._mode == "edit"
        assert [b.text() for b, _ in mw._guard._btns] == \
            ["保存并看图", "放弃并看图", "取消"], \
            [b.text() for b, _ in mw._guard._btns]
        _guard_btn("取消").click()
        for _ in range(6):
            app.processEvents()
        assert mw._mode == "edit" and page.is_dirty()

        # ④b W250④：「浮条→保存并看图」分支闭环——磁盘已更新 + 返回看图态
        import time as _time
        size_before = Image.open(src).size
        page.btn_cancel.click()
        for _ in range(8):
            app.processEvents()
        assert mw._guard.isVisible() and mw._mode == "edit"
        _guard_btn("保存并看图").click()
        deadline = _time.time() + 20
        while _time.time() < deadline and mw._mode != "view":
            app.processEvents()
            _time.sleep(0.05)
        for _ in range(10):
            app.processEvents()
        assert mw._mode == "view" and mw.stack.currentWidget() is mw.viewer, \
            "W250：保存并看图应返回看图态"
        assert mw._guard.isHidden(), "W250：保存并看图后浮条应收起"
        assert not page.is_dirty(), "W250：保存并看图后应不脏"
        assert mw.lbl_dirty.isHidden(), "W250：返回看图后 chip 应隐藏"
        size_after = Image.open(src).size
        assert size_after == (size_before[1], size_before[0]), \
            ("W250：保存并看图应把旋转结果落盘", size_before, size_after)
        assert _sha(src) != sha0, "W250：保存并看图后磁盘内容应更新"

        # ⑤ 浅深 × 746/1280/1920：底栏三钮 rect 完整、不越界、顺序不乱
        mw.set_mode("edit")
        for _ in range(10):
            app.processEvents()
        assert mw._mode == "edit" and page.btn_cancel.isVisible(), \
            "W250：保存并看图后应能再次进入编辑态"
        for theme in (tm.LIGHT, tm.DARK):
            if tm.current() != theme:
                assert tm.apply(app, theme)
                for _ in range(8):
                    app.processEvents()
            for w in (746, 1280, 1920):
                mw.resize(w, 900)
                for _ in range(10):
                    app.processEvents()
                assert mw.width() == w, ("W245：宽度设定失败", w, mw.width())
                rects = []
                for b in (page.btn_cancel, page.btn_saveas, page.btn_save):
                    assert b.isVisible(), ("W245：底栏钮隐藏", theme, w, b.text())
                    p = b.mapTo(mw, QPoint(0, 0))
                    r = (p.x(), p.y(), b.width(), b.height())
                    assert r[2] > 0 and r[3] > 0, ("W245：按钮 rect 为空", r)
                    assert r[0] >= 0 and r[1] >= 0
                    assert r[0] + r[2] <= mw.width(), \
                        ("W245：底栏越界", theme, w, b.text(), r, mw.width())
                    assert r[1] + r[3] <= mw.height(), \
                        ("W245：底栏下越界", theme, w, b.text(), r, mw.height())
                    rects.append(r)
                assert rects[0][0] < rects[1][0] < rects[2][0], rects
                assert rects[0][0] + rects[0][2] <= rects[1][0] and \
                    rects[1][0] + rects[1][2] <= rects[2][0], \
                    ("W245：底栏钮重叠", theme, w, rects)
        print("[W245] 编辑底栏取消钮（顺序/ghost/守卫/放弃不改盘/Esc/三档双主题）通过 ✔")
    finally:
        if mw is not None:
            mw.close()
        for _ in range(8):
            app.processEvents()
        if tm.current() != old_theme:
            tm.apply(app, old_theme)


def test_w245_chip_follows_filename():
    """W245-2：编辑态「● 已保存/未保存」chip 在顶栏左区、紧跟文件名之后
    （gap≤12px），不再与文件名分居两端；三档宽度×浅深主题一致，且不影响
    右侧主题胶囊位置（三页顶栏对齐）；看图态隐藏、文件名位置不漂移。"""
    app = QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtCore import QPoint
    import editor_ui as EU
    from design import theme_manager as tm

    old_theme = tm.current()
    mw = None
    try:
        mw = EU.MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        src = make_src("w245_chip.png", (320, 240))
        assert mw.open(src) and mw.wait_loaded(60000), "W245：打开失败"
        for _ in range(10):
            app.processEvents()
        # 看图态：chip 隐藏；按三档宽度分别记下文件名/主题胶囊位置作参照
        # （主题胶囊右对齐，位置随窗口宽度变，必须同宽度对比）
        assert mw._mode == "view"
        assert mw.lbl_dirty.isHidden(), "W245：看图态 chip 应隐藏"
        file_view = {}
        theme_view = {}
        for w in (746, 1280, 1920):
            mw.resize(w, 900)
            for _ in range(10):
                app.processEvents()
            view_theme = mw.theme_switch.mapTo(mw, QPoint(0, 0))
            theme_view[w] = view_theme
            file_view[w] = mw.lbl_file.mapTo(mw, QPoint(0, 0))
        mw.resize(1280, 900)
        for _ in range(8):
            app.processEvents()
        mw.set_mode("edit")
        for _ in range(10):
            app.processEvents()
        assert mw._mode == "edit"
        chip = mw.lbl_dirty
        assert not chip.isHidden() and chip.text() == "● 已保存", \
            (chip.isHidden(), chip.text())
        gaps = []
        for theme in (tm.LIGHT, tm.DARK):
            assert tm.apply(app, theme)
            for _ in range(8):
                app.processEvents()
            for w in (746, 1280, 1920):
                mw.resize(w, 900)
                for _ in range(12):
                    app.processEvents()
                assert mw.width() == w, (w, mw.width())
                fp = mw.lbl_file.mapTo(mw, QPoint(0, 0))
                cp = chip.mapTo(mw, QPoint(0, 0))
                gap = cp.x() - (fp.x() + mw.lbl_file.width())
                assert 6 <= gap <= 10, \
                    ("W245/W250：chip 应紧跟文件名且间距 8±2px", theme, w,
                     gap, fp, mw.lbl_file.width(), cp)
                assert cp.x() < w / 2, \
                    ("W245：chip 应在顶栏左区", theme, w, cp, w)
                # 垂直居中对齐
                fy = fp.y() + mw.lbl_file.height() / 2
                cy = cp.y() + chip.height() / 2
                assert abs(fy - cy) <= 2, ("W245：chip 与文件名未垂直对齐",
                                           theme, w, fy, cy)
                # 不遮挡/不重叠
                assert cp.x() + chip.width() <= w, \
                    ("W245：chip 越界", theme, w, cp, chip.width(), w)
                gaps.append(gap)
                # 主题胶囊与同宽度看图态位置一致（顶栏右侧结构不动）
                assert mw.theme_switch.mapTo(mw, QPoint(0, 0)) == theme_view[w], \
                    ("W245：chip 左移不应改变主题胶囊位置", theme, w)
        assert max(gaps) - min(gaps) <= 1, \
            ("W245：三档宽/双主题 chip 间距应一致", gaps)
        # 未保存态 chip 变长后仍紧跟文件名
        mw.page._on_inplace_edited()
        for _ in range(8):
            app.processEvents()
        assert chip.text() == "● 未保存"
        fp = mw.lbl_file.mapTo(mw, QPoint(0, 0))
        cp = chip.mapTo(mw, QPoint(0, 0))
        gap_dirty = cp.x() - (fp.x() + mw.lbl_file.width())
        assert 6 <= gap_dirty <= 10, \
            ("W245/W250：未保存 chip 间距应 8±2px", gap_dirty)
        # 回看图：脏态走守卫「放弃并看图」，chip 隐藏、文件名左缘不漂移
        mw.set_mode("view")
        for _ in range(8):
            app.processEvents()
        assert mw._guard.isVisible() and mw._mode == "edit"
        gb = [b for b, _ in mw._guard._btns if b.text() == "放弃并看图"][0]
        gb.click()
        for _ in range(10):
            app.processEvents()
        assert mw._mode == "view" and mw.stack.currentWidget() is mw.viewer
        assert chip.isHidden()
        for w in (746, 1280, 1920):
            mw.resize(w, 900)
            for _ in range(10):
                app.processEvents()
            assert mw.lbl_file.mapTo(mw, QPoint(0, 0)) == file_view[w], \
                ("W245：看图态文件名位置不应漂移", w)
        print("[W245] chip 紧跟文件名（间距8px/左区/三档双主题一致）通过 ✔")
    finally:
        if mw is not None:
            mw.close()
        for _ in range(8):
            app.processEvents()
        if tm.current() != old_theme:
            tm.apply(app, old_theme)


def test_w250_float_icons():
    """W250①：看图态悬浮条「批量 / 编辑」两钮加内联矢量图标（14px，主题令牌
    着色，自绘 QPainter 线稿不引依赖）；其余悬浮条按钮保持纯文字不动。
    三档宽度(746/1280/1920)×浅深主题：图标 14×14 完整、图标+文字在钮内容区
    内不裁切、在钮 rect 内且钮不越界；浅深图标颜色随主题变化；禁用态重画为
    @fg-muted。"""
    app = QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtCore import QPoint as _QPoint, QRect as _QRect, QSize as _QSize
    from PySide6.QtWidgets import QStyle as _QStyle, QStyleOptionButton as _Opt
    import editor_ui as EU
    from design import theme_manager as tm
    import viewer as VW

    old_theme = tm.current()
    mw = None
    try:
        mw = EU.MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        src = make_src("w250_icons.png", (320, 240))
        assert mw.open(src) and mw.wait_loaded(60000), "W250：打开失败"
        for _ in range(10):
            app.processEvents()
        assert mw._mode == "view"
        v = mw.viewer
        fb, fe = v.btn_float_batch, v.btn_float_edit
        for b, name in ((fb, "批量"), (fe, "编辑")):
            assert b.text() == name, ("W250：悬浮条钮文案变了", name, b.text())
            assert not b.icon().isNull(), ("W250：%s 钮应有内联图标" % name)
            assert b.iconSize() == _QSize(14, 14), \
                ("W250：图标尺寸应为 14×14", name, b.iconSize())
        # 其它看图按钮保持纯文字（不加图标）
        for b in (v.btn_prev, v.btn_next, v.btn_zoom_out, v.btn_zoom_in,
                  v.btn_fit, v.btn_actual, v.btn_info, v.btn_ocr, v.btn_more):
            assert b.icon().isNull(), ("W250：此钮应保持纯文字", b.text())

        def _opaque_colors(btn):
            im = btn.icon().pixmap(14, 14).toImage()
            return {im.pixelColor(x, y).name()
                    for x in range(im.width()) for y in range(im.height())
                    if im.pixelColor(x, y).alpha() > 128}

        batch_colors = set()
        for theme in (tm.LIGHT, tm.DARK):
            if tm.current() != theme:
                assert tm.apply(app, theme)
                for _ in range(8):
                    app.processEvents()
            want_batch = VW._tok("brand-ink") if theme == tm.LIGHT \
                else VW._tok("brand-soft")
            cols = _opaque_colors(fb)
            assert cols, ("W250：批量图标是空的", theme)
            assert want_batch.lower() in cols, \
                ("W250：批量图标颜色应随主题令牌", theme, want_batch, cols)
            batch_colors.add(tuple(sorted(cols)))
            cols_e = _opaque_colors(fe)
            assert "#ffffff" in cols_e, ("W250：编辑图标应为白色", theme, cols_e)
            for w in (746, 1280, 1920):
                mw.resize(w, 900)
                for _ in range(10):
                    app.processEvents()
                v._wake_dock()   # 悬浮条 2.5s 静止会淡出，检查前先唤醒
                for _ in range(4):
                    app.processEvents()
                for b, name in ((fb, "批量"), (fe, "编辑")):
                    assert b.isVisible(), ("W250：悬浮条钮隐藏", theme, w, name)
                    opt = _Opt()
                    b.initStyleOption(opt)
                    content = b.style().subElementRect(
                        _QStyle.SubElement.SE_PushButtonContents, opt, b)
                    iw, ih = b.iconSize().width(), b.iconSize().height()
                    tw = b.fontMetrics().horizontalAdvance(b.text())
                    total = iw + 4 + tw
                    assert total <= content.width() + 1, \
                        ("W250：图标+文字被裁切", theme, w, name, total,
                         content.width())
                    x0 = content.x() + max(0, (content.width() - total) // 2)
                    y0 = content.y() + max(0, (content.height() - ih) // 2)
                    irect = _QRect(x0, y0, iw, ih)
                    assert b.rect().contains(irect), \
                        ("W250：图标超出钮 rect", theme, w, name, irect, b.rect())
                    assert irect.width() == 14 and irect.height() == 14
                    p = b.mapTo(mw, _QPoint(0, 0))
                    assert p.x() >= 0 and p.y() >= 0, (theme, w, name, p)
                    assert p.x() + b.width() <= mw.width() and \
                        p.y() + b.height() <= mw.height(), \
                        ("W250：悬浮条钮越界", theme, w, name, p, b.size(),
                         mw.width(), mw.height())
        assert len(batch_colors) == 2, \
            ("W250：浅/深主题下批量图标颜色应不同", batch_colors)
        # 禁用态：重画为 @fg-muted
        fe.setEnabled(False)
        v._refresh_float_icons()
        assert VW._tok("fg-muted").lower() in _opaque_colors(fe), \
            ("W250：禁用态图标应为 fg-muted", VW._tok("fg-muted"), _opaque_colors(fe))
        print("[W250] 悬浮条「批量/编辑」内联矢量图标（14px/主题着色/三档双主题不裁切）通过 ✔")
    finally:
        if mw is not None:
            mw.close()
        for _ in range(8):
            app.processEvents()
        if tm.current() != old_theme:
            tm.apply(app, old_theme)


def test_w254_float_capsule_about():
    """W254（用户 12-23 10:56 实拍）：①悬浮条「批量/编辑」钮缩小并完整落在
    圆角容器内（上下留白对称、不裁切）；②顶栏主题胶囊 68×28、关于钮 30 高，
    两者都在 40px 顶栏内垂直居中；关于钮背景透明（无「白底溢出边框」），
    顶栏整块底色=bg-card（WA_StyledBackground+autoFill+palette 兜底）。
    三档宽度×浅深主题，看图/编辑窗口与批量窗口都查；含抓帧像素校验。"""
    app = QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtCore import QPoint, QSize, Qt
    from PySide6.QtWidgets import QWidget
    import editor_ui as EU
    import app as AP
    from design import theme_manager as tm

    old_theme = tm.current()
    mw = None
    win = None
    try:
        mw = EU.MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        src = make_src("w254_capsule.png", (320, 240))
        assert mw.open(src) and mw.wait_loaded(60000), "W254：打开失败"
        for _ in range(10):
            app.processEvents()
        v = mw.viewer
        dock = v.float_dock
        fb, fe = v.btn_float_batch, v.btn_float_edit

        def _tb_checks(win_obj, bar, cap, about, card, theme, w):
            """顶栏：容器/胶囊/关于 rect 包含关系 + 中性底色 + 抓帧像素。"""
            assert bar.height() == 40, ("W254：顶栏应 40 高", bar.height())
            assert bar.autoFillBackground(), "W254：顶栏应开启 autoFill 兜底"
            assert bar.testAttribute(Qt.WidgetAttribute.WA_StyledBackground), \
                "W254：顶栏应开启 WA_StyledBackground"
            pal_col = bar.palette().color(bar.palette().ColorRole.Window).name()
            assert pal_col.lower() == card.lower(), \
                ("W254：顶栏调色板 Window 色应为 bg-card", theme, pal_col, card)
            assert (cap.width(), cap.height()) == (68, 28), \
                ("W254：主题胶囊应 68×28", cap.size())
            assert about.height() == 30, \
                ("W254：关于钮应 30 高", about.height())
            for wd, name in ((cap, "主题胶囊"), (about, "关于")):
                p = wd.mapTo(bar, QPoint(0, 0))
                assert p.x() >= 0 and p.y() >= 0, \
                    ("W254：顶栏控件越出左上", theme, w, name, p)
                assert p.x() + wd.width() <= bar.width(), \
                    ("W254：顶栏控件越出右缘", theme, w, name, p, wd.width(), bar.width())
                assert p.y() + wd.height() <= bar.height(), \
                    ("W254：顶栏控件越出下缘", theme, w, name, p, wd.height())
            cy_cap = cap.mapTo(bar, QPoint(0, cap.height() // 2)).y()
            cy_about = about.mapTo(bar, QPoint(0, about.height() // 2)).y()
            assert abs(cy_cap - cy_about) <= 1, \
                ("W254：胶囊与关于垂直中线应一致", theme, w, cy_cap, cy_about)
            ss = about.styleSheet()
            assert "background:transparent" in ss.replace(" ", ""), \
                ("W254：关于钮背景应透明（不得出现白底块）", ss[:120])
            # 抓帧：关于钮四角（圆角外）应透出顶栏底色 bg-card
            im = bar.grab().toImage()
            sx = im.width() / float(max(1, bar.width()))
            sy = im.height() / float(max(1, bar.height()))

            def _px(pt):
                return im.pixelColor(int(pt.x() * sx), int(pt.y() * sy)).name().lower()

            pab = about.mapTo(bar, QPoint(0, 0))
            # W259 P1-4：关于钮 QSS 收口到 r6 + 1px 边（与批量返回同值），
            # 取按钮矩形角点（圆角弧外）验证透出顶栏底色（原 r8 时 (2,2) 可用）
            for dx, dy in ((0, 0), (about.width() - 1, 0),
                           (0, about.height() - 1),
                           (about.width() - 1, about.height() - 1)):
                c = _px(QPoint(pab.x() + dx, pab.y() + dy))
                assert c == card.lower(), \
                    ("W254：关于钮圆角处应是顶栏底色（无白底溢出）",
                     theme, w, (dx, dy), c, card)
            c_top = _px(QPoint(pab.x() + about.width() // 2, pab.y() - 2))
            assert c_top == card.lower(), \
                ("W254：关于钮上方应是顶栏底色", theme, w, c_top, card)

        for theme in (tm.LIGHT, tm.DARK):
            if tm.current() != theme:
                assert tm.apply(app, theme)
                for _ in range(8):
                    app.processEvents()
            col = tm.modules().COLORS
            card = col.get("bg-card")
            for w in (746, 1280, 1920):
                mw.resize(w, 900)
                for _ in range(10):
                    app.processEvents()
                v._wake_dock()
                for _ in range(6):
                    app.processEvents()
                assert dock.isVisible(), ("W254：悬浮条隐藏", theme, w)
                d = dock.mapTo(mw, QPoint(0, 0))
                tbar = v.tool_bar
                assert dock.isAncestorOf(tbar), "W254：工具行应在悬浮条容器内"
                tbd = tbar.mapTo(mw, QPoint(0, 0))
                # 工具行（批量/编辑所在行）整体在容器内，四边留白（底/右 ≥4）
                assert tbd.x() >= d.x() and \
                    tbd.x() + tbar.width() <= d.x() + dock.width(), \
                    ("W254：工具行横向超出容器", theme, w, tbd, d)
                assert tbd.y() >= d.y() and \
                    tbd.y() + tbar.height() <= d.y() + dock.height(), \
                    ("W254：工具行纵向超出容器", theme, w, tbd, d, dock.height())
                assert d.x() + dock.width() - (tbd.x() + tbar.width()) >= 4, \
                    ("W254：工具行距容器右缘应留呼吸位", theme, w, tbd, d)
                assert d.y() + dock.height() - (tbd.y() + tbar.height()) >= 4, \
                    ("W254：工具行距容器底缘应留呼吸位", theme, w, tbd, d)
                for b, name in ((fb, "批量"), (fe, "编辑")):
                    assert b.isVisible(), ("W254：悬浮条钮隐藏", theme, w, name)
                    assert tbar.isAncestorOf(b), ("W254：按钮应在工具行内", name)
                    p = b.mapTo(mw, QPoint(0, 0))
                    assert p.x() >= tbd.x() and \
                        p.x() + b.width() <= tbd.x() + tbar.width(), \
                        ("W254：悬浮条钮横向超出工具行", theme, w, name, p, tbd)
                    top_gap = p.y() - tbd.y()
                    bot_gap = (tbd.y() + tbar.height()) - (p.y() + b.height())
                    assert abs(top_gap - bot_gap) <= 1, \
                        ("W254：悬浮条钮相对工具行上下应居中", theme, w, name,
                         top_gap, bot_gap)
                    assert top_gap >= 1 and bot_gap >= 1, \
                        ("W254：悬浮条钮应落在工具行内", theme, w, name,
                         top_gap, bot_gap)
                    assert b.height() == 30, \
                        ("W254：悬浮条钮应 30 高", theme, w, name, b.height())
                pb = fb.mapTo(mw, QPoint(0, 0))
                pe = fe.mapTo(mw, QPoint(0, 0))
                assert pb.y() == pe.y() and pe.x() >= pb.x() + fb.width(), \
                    ("W254：批量/编辑应同一行且批量在左", pb, pe)
                # 顶栏（编辑态：同一 MediaWindow 顶栏）
                mw.set_mode("edit")
                for _ in range(8):
                    app.processEvents()
                tb = mw.findChild(QWidget, "titleBar")
                _tb_checks(mw, tb, mw.theme_switch, mw.btn_about,
                           card, theme, w)
                mw.set_mode("view")
                for _ in range(8):
                    app.processEvents()

        # —— 批量窗口顶栏（最小宽 1000，三档取 1000/1280/1920） ——
        win = AP.MainWindow()
        win.resize(1280, 860)
        win.show()
        for _ in range(10):
            app.processEvents()
        for theme in (tm.LIGHT, tm.DARK):
            if tm.current() != theme:
                assert tm.apply(app, theme)
                for _ in range(8):
                    app.processEvents()
            col = tm.modules().COLORS
            card = col.get("bg-card")
            for w in (1000, 1280, 1920):
                win.resize(w, 900)
                for _ in range(10):
                    app.processEvents()
                assert win.width() == w, ("W254：批量窗宽度设定失败", w, win.width())
                bar = win.findChild(QWidget, "batchTopBar")
                _tb_checks(win, bar, win.theme_switch, win.btn_about,
                           card, theme, w)
        print("[W254] 悬浮条钮⊂容器(上下对称留白) + 胶囊68×28/关于30 在顶栏内且无白底 = 通过 ✔")
    finally:
        if win is not None:
            win.close()
            win = None
        if mw is not None:
            mw.close()
            mw = None
        for _ in range(8):
            app.processEvents()
        if tm.current() != old_theme:
            tm.apply(app, old_theme)


def test_w255_bar_baseline():
    """W255（用户 12-23 11:01 追加）：编辑底栏整排钮（撤销/重做/对比原图/
    取消/另存为/完成）垂直中线差 ≤1px、高均 34、不重叠不越界；
    746/1280/1920 × 浅深主题。根因：ghostBtn 纵向 padding 8px 把「取消」
    撑成 46 高，单写 setFixedHeight(34) 没生效。"""
    app = QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtCore import QPoint
    import editor_ui as EU
    from design import theme_manager as tm

    old_theme = tm.current()
    mw = None
    try:
        mw = EU.MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        src = make_src("w255_bar.png", (320, 240))
        assert mw.open(src) and mw.wait_loaded(60000), "W255：打开失败"
        for _ in range(10):
            app.processEvents()
        mw.set_mode("edit")
        for _ in range(10):
            app.processEvents()
        page = mw.page
        btns = [page.btn_undo, page.btn_redo, page.btn_compare,
                page.btn_cancel, page.btn_saveas, page.btn_save]
        centers_all = []
        for theme in (tm.LIGHT, tm.DARK):
            if tm.current() != theme:
                assert tm.apply(app, theme)
                for _ in range(8):
                    app.processEvents()
            for w in (746, 1280, 1920):
                mw.resize(w, 900)
                for _ in range(10):
                    app.processEvents()
                assert mw.width() == w, ("W255：宽度设定失败", w, mw.width())
                rects = []
                for b in btns:
                    assert b.isVisible(), \
                        ("W255：底栏钮隐藏", theme, w, b.text() or b.objectName())
                    p = b.mapTo(mw, QPoint(0, 0))
                    r = (p.x(), p.y(), b.width(), b.height())
                    assert r[2] > 0 and r[3] > 0, ("W255：按钮 rect 为空", r)
                    assert r[0] >= 0 and r[1] >= 0, ("W255：按钮越出左上", theme, w, r)
                    assert r[0] + r[2] <= mw.width(), \
                        ("W255：底栏越界", theme, w, b.text(), r, mw.width())
                    assert r[1] + r[3] <= mw.height(), \
                        ("W255：底栏下越界", theme, w, b.text(), r, mw.height())
                    assert b.height() == 34, \
                        ("W255：底栏钮应统一 34 高", theme, w,
                         b.text() or b.objectName(), b.height())
                    rects.append(r)
                # —— W255 追加（用户 10:58 实拍「取消很大顶到边缘」）——
                # ①四钮（对比原图|取消|另存为|完成）等高 ±1px、同基线
                four = (page.btn_compare, page.btn_cancel,
                        page.btn_saveas, page.btn_save)
                f_r = []
                for b in four:
                    p = b.mapTo(mw, QPoint(0, 0))
                    f_r.append((p.x(), p.y(), b.width(), b.height()))
                hs = [r[3] for r in f_r]
                assert max(hs) - min(hs) <= 1, \
                    ("W255：四钮应等高(±1px)", theme, w, hs)
                fcy = [r[1] + r[3] / 2.0 for r in f_r]
                assert max(fcy) - min(fcy) <= 1.0, \
                    ("W255：四钮应同水平基线(±1px)", theme, w, fcy, f_r)
                # ②取消钮 rect 完整落在底栏容器（page._bar）内，四边留白
                g = page._bar.geometry()
                bar_rect = (g.x(), g.y(), g.width(), g.height())
                for name_, b, r in (
                        ("取消", page.btn_cancel, f_r[1]),
                        ("对比原图", page.btn_compare, f_r[0]),
                        ("另存为", page.btn_saveas, f_r[2]),
                        ("完成", page.btn_save, f_r[3])):
                    pp = b.mapTo(page, QPoint(0, 0))
                    assert pp.x() >= g.x() and \
                        pp.x() + b.width() <= g.x() + g.width(), \
                        ("W255：%s 横向越出底栏容器" % name_, theme, w,
                         bar_rect, (pp.x(), pp.y(), b.width(), b.height()))
                    assert pp.y() >= g.y() and \
                        pp.y() + b.height() <= g.y() + g.height(), \
                        ("W255：%s 纵向越出底栏容器" % name_, theme, w,
                         bar_rect, (pp.x(), pp.y(), b.width(), b.height()))
                c_pp = page.btn_cancel.mapTo(page, QPoint(0, 0))
                assert c_pp.y() - g.y() >= 4 and \
                    (g.y() + g.height()) - (c_pp.y() + page.btn_cancel.height()) >= 4, \
                    ("W255：取消钮距底栏容器上下应留呼吸位", theme, w,
                     bar_rect, c_pp.y(), page.btn_cancel.height())
                # ③间距一致：取消/另存为/完成三钮间距 == 底栏 spacing（8px）
                gap_cs = f_r[2][0] - (f_r[1][0] + f_r[1][2])
                gap_ss = f_r[3][0] - (f_r[2][0] + f_r[2][2])
                assert gap_cs == gap_ss == page._bar.spacing(), \
                    ("W255：取消/另存为/完成 三钮间距应一致", theme, w,
                     gap_cs, gap_ss, page._bar.spacing())
                # 整排竖直中线一致（用户 11:01 实拍指认「取消偏低」）
                centers = [round(r[1] + r[3] / 2.0, 1) for r in rects]
                assert max(centers) - min(centers) <= 1.0, \
                    ("W255：整排底栏钮垂直中线应一致(≤1px)", theme, w, centers, rects)
                centers_all.extend(centers)
                # 顺序与防重叠：撤销/重做/对比原图 | 取消/另存为/完成
                for i in range(len(rects) - 1):
                    a, b = rects[i], rects[i + 1]
                    assert a[0] + a[2] <= b[0], \
                        ("W255：底栏钮重叠", theme, w, i, a, b)
                xs = [r[0] for r in rects]
                assert xs[2] < xs[3] < xs[4] < xs[5], \
                    ("W255：底栏顺序应 对比原图<取消<另存为<完成", theme, w, xs)
        # 取消钮文字完整（padding 0 14px，宽=文字+28 不裁字）
        fm = page.btn_cancel.fontMetrics()
        tw = fm.horizontalAdvance(page.btn_cancel.text())
        assert page.btn_cancel.width() >= tw + 26, \
            ("W255：取消钮文字被裁", page.btn_cancel.width(), tw)
        print("[W255] 底栏整排中线一致(≤1px)/高34/不重叠 · 三档双主题 通过 ✔")
    finally:
        if mw is not None:
            mw.close()
            mw = None
        for _ in range(8):
            app.processEvents()
        if tm.current() != old_theme:
            tm.apply(app, old_theme)


def test_w259_style_baseline():
    """W259（1.4.3 重打 / 样式基线收口）：
    ①悬浮条两态：看图态按钮顺序 + 全套小档 30 高 / r6 / 12 号字 / 140×20 滑块，
      钮⊂工具行⊂容器；②关于对话框：lockup 176 透明底、主区 bg-card、版本胶囊 pill、
      抓帧无白块；③顶栏按钮三处同源（batchBack/batchAbout/titleAboutBtn 归一化 QSS
      相等、高 30 居中），窗控钮同源；④信息面板「k：v」两列：同卡标签列等宽、
      数值左缘一致、首行基线一致、固定 256 不抖动；⑤主按钮 34 档同屏；⑥三档×浅深。"""
    app = QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtWidgets import QLabel, QWidget
    import editor_ui as EU
    import app as AP
    import brand
    import viewer as V
    from design import theme_manager as tm

    old_theme = tm.current()
    mw = None
    win = None
    dlg = None
    try:
        mw = EU.MediaWindow()
        mw.resize(1280, 860)
        mw.show()
        src = make_src("w259_baseline.png", (320, 240))
        assert mw.open(src) and mw.wait_loaded(60000), "W259：打开失败"
        for _ in range(10):
            app.processEvents()
        v = mw.viewer
        dock = v.float_dock
        row = v.tool_bar
        ctl_bar = v.ctl_bar
        order = [("‹", v.btn_prev), ("›", v.btn_next),
                 ("−", v.btn_zoom_out), ("slider", v.sld_zoom),
                 ("＋", v.btn_zoom_in), ("适应窗口", v.btn_fit),
                 ("1:1", v.btn_actual), ("图片信息", v.btn_info),
                 ("提取文字", v.btn_ocr), ("⋯", v.btn_more),
                 ("批量", v.btn_float_batch), ("编辑", v.btn_float_edit)]
        names = [b.objectName() for _, b in order]
        order_in_layout = []
        for bar_ in (ctl_bar, row):
            lay = bar_.layout()
            for i in range(lay.count()):
                w = lay.itemAt(i).widget()
                if w is not None:
                    order_in_layout.append(w)
        want = [b for _, b in order]
        got = [b for b in order_in_layout if b in want]
        assert got == want, ("W259：悬浮条按钮顺序不对", names,
                             [x.objectName() for x in got])
        # 文案保持（纯文字钮，新增图标只给批量/编辑）
        for txt_, b in (("适应窗口", v.btn_fit), ("1:1", v.btn_actual),
                        ("图片信息", v.btn_info), ("提取文字", v.btn_ocr),
                        ("⋯", v.btn_more), ("批量", v.btn_float_batch),
                        ("编辑", v.btn_float_edit)):
            assert b.text() == txt_, ("W259：按钮文案变了", txt_, b.text())
        bar_qss = V._bar_qss()
        assert "border-radius: 6px" in bar_qss and \
            "min-height: 30px" in bar_qss and \
            "font-size: 12px" in bar_qss and \
            "padding: 0 10px" in bar_qss, "W259：悬浮条钮样式应 r6/30高/12号/0 10"

        for theme in (tm.LIGHT, tm.DARK):
            if tm.current() != theme:
                assert tm.apply(app, theme)
                for _ in range(8):
                    app.processEvents()
            col = tm.modules().COLORS
            card = col.get("bg-card")
            for w in (746, 1280, 1920):
                mw.resize(w, 900)
                for _ in range(10):
                    app.processEvents()
                v._wake_dock()
                for _ in range(6):
                    app.processEvents()
                d = dock.mapTo(mw, QPoint(0, 0))
                assert row.height() == 32 and ctl_bar.height() == 32, \
                    ("W259：两行工具行应 32 高", theme, w,
                     row.height(), ctl_bar.height())
                for bar_ in (ctl_bar, row):
                    tbd = bar_.mapTo(mw, QPoint(0, 0))
                    assert tbd.x() >= d.x() and tbd.y() >= d.y() and \
                        tbd.x() + bar_.width() <= d.x() + dock.width() and \
                        tbd.y() + bar_.height() <= d.y() + dock.height(), \
                        ("W259：工具行应在容器内", theme, w, tbd, d)
                for _, b in order:
                    assert b.isVisible(), ("W259：悬浮条钮隐藏", theme, w, b.objectName())
                    host = ctl_bar if ctl_bar.isAncestorOf(b) else row
                    hbd = host.mapTo(mw, QPoint(0, 0))
                    p = b.mapTo(mw, QPoint(0, 0))
                    assert p.x() >= hbd.x() and \
                        p.x() + b.width() <= hbd.x() + host.width(), \
                        ("W259：钮横向超出工具行", theme, w, b.objectName(), p, hbd)
                    assert p.y() >= hbd.y() and \
                        p.y() + b.height() <= hbd.y() + host.height(), \
                        ("W259：钮纵向超出工具行", theme, w, b.objectName(), p, hbd)
                    cy = p.y() + b.height() / 2.0
                    assert abs(cy - (hbd.y() + host.height() / 2.0)) <= 1.0, \
                        ("W259：钮应垂直居中于工具行", theme, w, b.objectName(), cy, hbd)
                    if b is v.sld_zoom:
                        assert (b.width(), b.height()) == (140, 20), \
                            ("W259：滑块应 140×20", theme, w, b.width(), b.height())
                    else:
                        assert b.height() == 30, \
                            ("W259：悬浮条钮应 30 高", theme, w, b.objectName(), b.height())
                for b in (v.btn_prev, v.btn_next, v.btn_zoom_out,
                          v.btn_zoom_in):
                    assert (b.width(), b.height()) == (30, 30), \
                        ("W259：圆钮应 30×30", theme, w, b.objectName(),
                         b.width(), b.height())

            # —— 关于对话框 ——
            dlg = brand.about_dialog()
            dlg.show()
            for _ in range(10):
                app.processEvents()
            lst = dlg.findChild(QLabel, "aboutLockup")
            assert lst is not None and lst.height() == 176, \
                ("W259：关于 lockup 应 176 高", theme, lst.height() if lst else None)
            assert "transparent" in lst.styleSheet().replace(" ", ""), \
                ("W259：lockup 应透明底", theme, lst.styleSheet())
            dss = dlg.styleSheet().replace(" ", "")
            assert "background:%s" % card.lower() in dss.lower(), \
                ("W259：关于主区应为 bg-card", theme, card, dss[:80])
            assert "999px" in dss, ("W259：版本胶囊应为 pill r999", theme)
            assert dlg.width() == 420 and 380 <= dlg.height() <= 440, \
                ("W259：关于对话框尺寸应 420 宽且不裁内容", theme, dlg.width(), dlg.height())
            # 窗口四角像素应是 bg-card（主区白底/深底与内容区一致）
            im = dlg.grab().toImage()
            for pt in ((3, 3), (dlg.width() - 4, 3),
                       (3, dlg.height() - 4),
                       (dlg.width() - 4, dlg.height() - 4)):
                c = im.pixelColor(*pt).name().lower()
                assert c == card.lower(), ("W259：关于窗角应为 bg-card", theme, pt, c, card)
            # lockup 抓帧角落应透明（lockup PNG 不带底色）
            lim = lst.grab().toImage()
            assert lim.hasAlphaChannel() and \
                lim.pixelColor(1, 1).alpha() == 0, \
                ("W259：lockup 抓帧角落应透明", theme, lim.pixelColor(1, 1).alpha())
            # W259 补：lockup 须在关于窗水平居中（Fixed 宽度下不能靠布局左对齐）
            lx_center = lst.mapTo(dlg, QPoint(0, 0)).x() + lst.width() / 2.0
            assert abs(lx_center - dlg.width() / 2.0) <= 2.0, \
                ("W259：lockup 应水平居中", theme, lx_center, dlg.width())
            # lockup 未贴边：在窗内有主区内边距
            lp = lst.mapTo(dlg, QPoint(0, 0))
            assert lp.x() >= 8 and lp.y() >= 8 and \
                lp.x() + lst.width() <= dlg.width() - 8 and \
                lp.y() + lst.height() <= dlg.height() - 8, \
                ("W259：lockup 不应贴边", theme, lp, dlg.width(), dlg.height())
            # 版本胶囊：pill（QSS 挂在 dialog 上：#aboutVer r999、26 高）
            vlab = dlg.findChild(QLabel, "aboutVer")
            assert vlab is not None and vlab.height() == 26 and \
                vlab.text() == "v" + brand.VERSION, \
                ("W259：版本胶囊应 26 高且显示当前版本", theme,
                 vlab.text() if vlab else None, vlab.height() if vlab else None)
            assert "#aboutVer" in dss and "border-radius:999px" in dss, \
                ("W259：版本胶囊 QSS 应 pill", theme, dss[:200])
            dlg.close()
            dlg.deleteLater()
            dlg = None
            for _ in range(6):
                app.processEvents()

        # —— 信息面板两列行对齐（浅/深各一遍，含固定宽不抖动） ——
        for theme in (tm.LIGHT, tm.DARK):
            if tm.current() != theme:
                assert tm.apply(app, theme)
                for _ in range(8):
                    app.processEvents()
            mw.set_mode("view")
            for _ in range(8):
                app.processEvents()
            if not v.btn_info.isChecked():
                v.btn_info.click()
                for _ in range(8):
                    app.processEvents()
            pnl = v.panel
            assert pnl.isVisible() and pnl.width() == 256, \
                ("W259：信息面板应固定 256", theme, pnl.width())
            for attr, cname in (("_lines", "基础"), ("_fmt_lines", "格式"),
                                ("_color_lines", "色彩"),
                                ("_shoot_lines", "拍摄信息")):
                rows_ = getattr(pnl, attr).rows()
                if not rows_:
                    continue
                lx = [lab.mapTo(pnl, QPoint(0, 0)).x() for lab, _ in rows_]
                vx = [val.mapTo(pnl, QPoint(0, 0)).x() for _, val in rows_]
                assert len(set(lx)) == 1, \
                    ("W259：%s 卡标签列左缘应一致" % cname, theme, lx)
                assert len(set(vx)) == 1, \
                    ("W259：%s 卡数值列左缘应一致" % cname, theme, vx)
                for lab, val in rows_:
                    lp_ = lab.mapTo(pnl, QPoint(0, 0))
                    vp_ = val.mapTo(pnl, QPoint(0, 0))
                    assert abs(lp_.y() + lab.height() / 2.0 -
                               (vp_.y() + val.height() / 2.0)) <= 2.0, \
                        ("W259：%s 卡首行基线应对齐" % cname, theme,
                         lab.text(), lp_.y(), vp_.y(), lab.height(), val.height())
                    assert lp_.x() >= 0 and vp_.x() + val.width() <= pnl.width(), \
                        ("W259：%s 卡行越出面板" % cname, theme,
                         lp_, vp_, val.width(), pnl.width())

        # —— 顶栏按钮同源 + 主按钮 34 档 ——
        win = AP.MainWindow()
        win.resize(1280, 860)
        win.show()
        for _ in range(10):
            app.processEvents()
        mw.set_mode("edit")
        for _ in range(10):
            app.processEvents()
        def _norm(ss, name):
            return ss.replace(name, "@")
        qs_back = _norm(win.btn_back.styleSheet(), "batchBack")
        qs_about = _norm(win.btn_about.styleSheet(), "batchAbout")
        qs_title_about = _norm(mw.btn_about.styleSheet(), "titleAboutBtn")
        assert qs_back == qs_about == qs_title_about, \
            ("W259：顶栏 ghost 钮三处应同值", qs_back, qs_about, qs_title_about)
        for b, nm in ((win.btn_back, "batchBack"), (win.btn_about, "batchAbout"),
                      (mw.btn_about, "titleAboutBtn")):
            assert b.height() == 30, ("W259：ghost 顶栏钮应 30 高", nm, b.height())
            ss = b.styleSheet().replace(" ", "")
            for token in ("border:1pxsolid", "border-radius:6px",
                          "padding:010px", "min-height:28px",
                          "max-height:28px", "font-size:13px"):
                assert token in ss, ("W259：ghost QSS 缺 token", nm, token, ss[:120])
        qs_min = _norm(win.btn_min.styleSheet(), "batchMinBtn")
        qs_max = _norm(win.btn_max.styleSheet(), "batchMaxBtn")
        qs_close = _norm(win.btn_close.styleSheet(), "batchCloseBtn")
        assert qs_min == qs_max, ("W259：最小化/最大化 QSS 应同值", qs_min, qs_max)
        assert "e81123" not in qs_close.lower(), ("W259：关闭钮不应字面量 #e81123", qs_close)
        # 编辑底栏主按钮 34 档与批量主 CTA 34 档
        for b, nm in ((mw.page.btn_save, "编辑完成"),
                      (mw.page.btn_saveas, "另存为"),
                      (mw.page.btn_cancel, "取消"),
                      (win.btn_start, "批量开始处理")):
            assert b.height() == 34, \
                ("W259：主按钮应统一 34 高", nm, b.height(), b.styleSheet()[:100])
        print("[W259] 悬浮条30/r6/12号+滑块140×20 ⊂容器 · 关于lockup176透明/主区bg-card/胶囊pill"
              " · 顶栏三钮同源30 · 信息卡两列基线对齐 · 主按钮34 = 通过 ✔")
    finally:
        if dlg is not None:
            dlg.close()
        if win is not None:
            win.close()
        if mw is not None:
            mw.close()
        for _ in range(8):
            app.processEvents()
        if tm.current() != old_theme:
            tm.apply(app, old_theme)


if __name__ == "__main__":
    main()
    test_target_size()
    test_format_labels()
    test_target_dimensions()
    test_pdf_merge()
    test_transform()
    test_viewer_gui()
    test_editor_entry()
    test_w14_preset_gui()
    test_w210_presets_no_upscale_gui()
    test_w2_default_format()
    test_w66_fix_suggestion()
    test_viewer_w77_layout()
    test_viewer_w77_compress()
    test_viewer_w122_compress_thread()
    test_viewer_w77_ctx_menu()
    test_theme_w92()
    test_cli_open_w98()
    test_w100_dim_result()
    test_w105_primary_window()
    test_w105_long_image_fit()
    test_w110_theme_and_fit()
    test_w110_media_window_theme()
    test_w133_summary_bar()
    test_w134_titlebar()
    test_w131_empty_usable()
    test_w132_rev3_visual()
    test_w133_rev4_polish()
    test_w134_rev5_editor_polish()
    test_w159_ocr_panel()
    test_w159_ocr_failure()
    test_w193_batch_page()
    test_w193_delete_to_recycle()
    test_w195_index_sync()
    test_w196_edit_from_current()
    test_w205_edit_panels()
    test_w205_width_fit()
    test_w215_health_ui()
    test_w224_single_canvas()
    test_w237_blur_brush()
    test_w237_hover_more_menu()
    test_w237_pan_cursor()
    test_w237_batch_default_simple()
    test_w237_info_panel_no_jitter()
    test_w238_theme_entries()
    test_w238_dirty_chip_radius()
    test_w238_batch_back_restore()
    test_w238_text_inline_editor()
    test_w229_floatbar_more()
    test_w233_pdf_open()
    test_w242_info_panel_and_crop_pairs()
    test_w245_editor_cancel_button()
    test_w245_chip_follows_filename()
    test_w250_float_icons()
    test_w254_float_capsule_about()
    test_w255_bar_baseline()
    test_w259_style_baseline()
