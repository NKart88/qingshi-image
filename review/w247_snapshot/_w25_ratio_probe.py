# -*- coding: utf-8 -*-
"""W25 追问：1200×900 未指定尺寸 + 极小预算，输出 w/h 与 4:3 的偏差列表。

判定口径（Chief m02233）：
- 偏差随尺寸变小单调变大 → 取整误差；
- 触底（短边=_min_edge）那一刻突变 → 比例被改坏（已修：按 base 比例反算一次取整）。
W23 已改 lock_size=bool(explicit_size)，本组全部走「未指定尺寸 → 允许缩尺寸」路径。
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool")

from PIL import Image  # noqa: E402
import core            # noqa: E402

WORK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_w25")
os.makedirs(WORK, exist_ok=True)

# 噪声源图（不可压缩，逼出极限缩放）1200×900 = 4:3
src = os.path.join(WORK, "noise_1200x900.png")
if not os.path.exists(src):
    import random
    random.seed(20261213)
    px = bytes(random.randrange(256) for _ in range(1200 * 900 * 3))
    Image.frombytes("RGB", (1200, 900), px).save(src)

BASE = 1200.0 / 900.0  # 1.33333
BUDGETS = [1, 10, 100, 512, 1024]
STRATEGIES = ["size", "balanced"]

print(f"源：{src} ({os.path.getsize(src)} B)  base比例={BASE:.4f}  "
      f"_min_edge=max(16,int(1200*0.01))=16 → 触底期望 21×16 (16×1200/900=21.33→21)")
print(f"{'策略':<10}{'预算B':>7}{'输出':>12}{'w/h':>9}{'偏差%':>9}{'体积B':>9}  备注")
print("-" * 78)

for st in STRATEGIES:
    for b in BUDGETS:
        dst = os.path.join(WORK, f"{st}_b{b}.jpg")
        job = core.JobSpec(src=src, dst=dst, target="jpeg",
                           target_bytes=b, strategy=st,
                           quality_floor=0, max_quality=False)
        res = core.run_job(job)
        if not res.ok:
            print(f"{st:<10}{b:>7}  FAIL: {res.message}")
            continue
        w, h = res.width, res.height
        ratio = w / float(h)
        dev = (ratio - BASE) / BASE * 100.0
        at_floor = "触底(短边=16)" if min(w, h) == 16 else ""
        print(f"{st:<10}{b:>7}{f'{w}x{h}':>12}{ratio:>9.4f}{dev:>+9.2f}"
              f"{res.dst_size:>9}  {at_floor} {res.message[:40]}")
print("-" * 78)
print("期望（修复后）：触底点 21×16 → w/h=1.3125 → 偏差 -1.56%（单次取整的固有界，"
      "round(16×4/3)=round(21.33)=21，长边少 0.33px）；"
      "偏差随预算单调变化、触底点无跳变 → 无破比例。")
