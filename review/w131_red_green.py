# -*- coding: utf-8 -*-
"""W131 回归判定（旧实现判红 / 新实现绿）：高 DPI 下 WM_NCHITTEST 坐标系换算。

旧实现：把 lParam（物理屏幕像素）直接当 Qt 逻辑坐标喂给 hit_test_rect。
  2x 屏 1280x860 窗口，点窗内中部（逻辑 640,433 = 物理 1920,1096），
  旧实现算出局部 (1600, 981) ≫ (w,h) → 判成 HTBOTTOMRIGHT（缩放边框）；
  点顶栏「编辑」按钮（逻辑 1086,20 = 物理 2812,270）→ 旧实现局部 (2492,155)
  → HTBOTTOMRIGHT 而不是按钮 HTCLIENT → 按钮全失灵 = 用户「根本无法使用」。
新实现：title_frame.client_point() → ScreenToClient 得物理偏移再 / DPR。
"""
import inspect
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("NKART_NO_SETTINGS", "1")

import title_frame as tf

FAILS = []
LINES = []


def log(s):
    LINES.append(s)
    print(s)


W, H = 1280, 860
OX, OY = 320, 115          # 窗口逻辑原点（屏幕逻辑像素）
POX, POY = 640, 230        # 客户区屏幕原点（物理像素，= 逻辑 * DPR）
DPR = 2.0

# --- 旧实现判红：物理坐标不换算直接喂 hit_test_rect ---
old_center = tf.hit_test_rect(1920 - OX, 1096 - OY, W, H, False, [])
log("旧实现 窗内中部(物理1920,1096 → 旧算局部1600,981): %s（期望误判成缩放边框）"
    % old_center)
if old_center != tf.HTBOTTOMRIGHT:
    FAILS.append("旧实现应把窗内中部误判成 HTBOTTOMRIGHT，实际 %s" % old_center)

old_edit = tf.hit_test_rect(2812 - OX, 270 - OY, W, H, False,
                            [(1054, 8, 64, 24)])
log("旧实现 顶栏「编辑」中心(物理2812,270 → 旧算局部2492,155): %s（期望不是 HTCLIENT）"
    % old_edit)
if old_edit == tf.HTCLIENT:
    FAILS.append("旧实现应把顶栏按钮误判成非客户区（缩放/标题栏）")

# --- 新实现绿：物理 → 客户区逻辑，再 hit_test_rect 命中按钮 ---
if not hasattr(tf, "screen_to_client"):
    FAILS.append("新实现缺 screen_to_client")
else:
    p = tf.screen_to_client(1920, 1096, POX, POY, DPR)
    log("新实现 screen_to_client(1920,1096,640,230,2.0) = %s" % (p,))
    if p != (640, 433):
        FAILS.append("新实现换算错：%s != (640, 433)" % (p,))
    if tf.hit_test_rect(p[0], p[1], W, H, False, []) != tf.HTCLIENT:
        FAILS.append("新实现窗内中部应 HTCLIENT")
    p2 = tf.screen_to_client(2812, 270, POX, POY, DPR)
    log("新实现 screen_to_client(2812,270,640,230,2.0) = %s" % (p2,))
    h = tf.hit_test_rect(p2[0], p2[1], W, H, False, [(1054, 8, 64, 24)])
    log("新实现 hit_test_rect(编辑中心) = %s（期望 HTCLIENT）" % h)
    if h != tf.HTCLIENT:
        FAILS.append("新实现顶栏按钮应 HTCLIENT，实际 %s" % h)

# --- 新实现：WM_NCHITTEST 分支确实用了 client_point（源码级） ---
import editor_ui as eu
src = inspect.getsource(eu.MediaWindow.nativeEvent)
log("editor_ui.MediaWindow.nativeEvent 使用 client_point: %s"
    % ("client_point" in src))
if "client_point" not in src:
    FAILS.append("editor_ui.nativeEvent 未调用 client_point")

# --- 空态有「批量处理…」入口（1.3.4 把入口下沉到悬浮条后空态丢失，W131 补回） ---
src2 = inspect.getsource(eu.MediaWindow)
log("MediaWindow 空态补 btn_empty_batch: %s" % ("btn_empty_batch" in src2))
if "btn_empty_batch" not in src2:
    FAILS.append("空态缺批量处理入口 btn_empty_batch")

log("结果：%s" % ("FAILS=%r FAIL" % FAILS if FAILS else "FAILS=0 PASS"))
with open(os.path.join(HERE, "w131_red_green.txt"), "w",
          encoding="utf-8") as f:
    f.write("\n".join(LINES) + "\n")
sys.exit(1 if FAILS else 0)
