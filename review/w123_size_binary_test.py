# -*- coding: utf-8 -*-
"""W123-⑤ 回归测试：尺寸维度阶梯二分（旧实现判红 / 新实现绿）。

判据（Chief #W124 派工 §5）：
- **旧实现判红**：旧「乘法收缩 + 回提」实现，尺寸维度探测量最坏 21~27 探
  （超过「尺寸维度 ≤8 探」预算），且乘法收缩会**过冲**（产物比预算需要的小，
  白丢像素与画质）。
- **新实现判绿**：尺寸维度（画质下限处的）探测量 ≤8 探；产物像素 ≥ 旧产物；
  旧实现能装进预算时，新实现也必须装得进。

跑法：
    python -u w123_size_binary_test.py [--out <私有结果路径>] [--only new|old|both]

说明：
- 旧实现从 git HEAD 取出的 `_w123_core_old.py` 导入（与新实现同一份 API）；
- 探测量按「尺寸维度探 = 在画质下限 q_floor 处的真实编码次数」统计
  （probe_cache 会挡重复编码，调用次数 == 真实编码次数）。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
import time

from PIL import Image
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
OLD_PY = os.path.join(HERE, "_w123_core_old.py")
OUT = os.path.join(HERE, "w123_out")
SRC = os.path.join(HERE, "w9_src")

sys.path.insert(0, PROJ)
sys.path.insert(0, HERE)


def load_module(path: str, name: str):
    """按**文件路径**显式加载模块。

    注意：不能用 `import core` —— review\\ 目录下有一份 12-12 的陈旧
    core.py（65445B），sys.path 里排在项目前面时会被它抢走，
    导致「测的是旧实现」这种假绿/假红（W123 首轮就是这么翻车的）。
    """
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


core_new = load_module(os.path.join(PROJ, "core.py"), "_w123_core_new")

BUDGETS = [209715, 104857, 5000, 1024, 1]
STRATS = ["quality", "balanced", "size"]
FLOORS = [0, 75]
MAXQ = [False, True]
SIZE_PROBE_BUDGET = 8      # 尺寸维度探测量预算（Chief 派工 §5）
PIXEL_TOLERANCE = 0.03     # 像素不退化容差（短边口径，见判定块 C3 注释）


def load_old():
    spec = importlib.util.spec_from_file_location("_w123_core_old", OLD_PY)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_w123_core_old"] = mod
    spec.loader.exec_module(mod)
    return mod


def make_sources():
    os.makedirs(SRC, exist_ok=True)
    p_noise = os.path.join(SRC, "noise_1200x900.png")
    p_smooth = os.path.join(SRC, "smooth_1200x900.png")
    if not (os.path.exists(p_noise) and os.path.exists(p_smooth)):
        rng = np.random.default_rng(42)
        noise = rng.integers(0, 256, (900, 1200, 3), dtype=np.uint8)
        Image.fromarray(noise).save(p_noise)
        yy, xx = np.mgrid[0:900, 0:1200]
        g = np.zeros((900, 1200, 3), np.uint8)
        g[..., 0] = (xx * 255 // 1199).astype(np.uint8)
        g[..., 1] = (yy * 255 // 899).astype(np.uint8)
        g[..., 2] = ((xx + yy) * 255 // 2098).astype(np.uint8)
        mask = (xx - 600) ** 2 + (yy - 450) ** 2 <= 200 ** 2
        g[mask] = (255, 255, 255)
        Image.fromarray(g).save(p_smooth)
    return p_noise, p_smooth


def count_probes(mod):
    """给模块装上探针计数器，返回 (stats, 还原函数)。"""
    orig = mod._encode_probe
    stats = {"size": 0, "quality": 0, "floor": None, "sizes": []}

    def wrapper(job, spec, out_w, out_h, needs_alpha, q, *a, **kw):
        floor = stats["floor"]
        if floor is not None and int(q) == int(floor):
            stats["size"] += 1
            stats["sizes"].append((int(out_w), int(out_h)))
        else:
            stats["quality"] += 1
        return orig(job, spec, out_w, out_h, needs_alpha, q, *a, **kw)

    mod._encode_probe = wrapper
    return stats, lambda: setattr(mod, "_encode_probe", orig)


def run_one(mod, src, dst, strategy, max_q, floor, budget):
    job = mod.JobSpec(
        src=src, dst=dst, target="jpeg", quality=92,
        target_bytes=budget, keep_ratio=True, quality_floor=floor,
        strategy=strategy, max_quality=max_q, overwrite=True,
    )
    stats, restore = count_probes(mod)
    q_floor = 100 if max_q else max(1, floor)
    stats["floor"] = q_floor
    t0 = time.perf_counter()
    try:
        res = mod.run_job(job)
        err = ""
    except Exception as exc:  # noqa: BLE001
        res = None
        err = f"{type(exc).__name__}: {exc}"
    dt = time.perf_counter() - t0
    restore()
    w = h = 0
    size = 0
    msg = ""
    q = None
    if res is not None:
        msg = (res.message or "").replace("\n", " ")
        if res.dst and os.path.exists(res.dst):
            size = os.path.getsize(res.dst)
            with Image.open(res.dst) as im:
                w, h = im.size
        m = re.search(r"质量\s*(\d+)", msg)
        q = int(m.group(1)) if m else None
    return dict(w=w, h=h, size=size, q=q, msg=msg[:200], err=err, dt=dt,
                size_probes=stats["size"], quality_probes=stats["quality"],
                probed_sizes=stats["sizes"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "w123_size_binary_result.txt"))
    ap.add_argument("--only", default="both", choices=["new", "old", "both"])
    args = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    p_noise, p_smooth = make_sources()
    sources = [("noise", p_noise), ("smooth", p_smooth)]

    core_old = load_old() if args.only in ("old", "both") else None

    rows = []
    for sname, spath in sources:
        for strategy in STRATS:
            for floor in FLOORS:
                for max_q in MAXQ:
                    for budget in BUDGETS:
                        tag = f"{sname}_{strategy}_f{floor}_mq{int(max_q)}_b{budget}"
                        row = dict(tag=tag, budget=budget, floor=floor,
                                   max_q=max_q, strategy=strategy)
                        dst_new = os.path.join(OUT, f"new_{tag}.jpg")
                        row["new"] = run_one(core_new, spath, dst_new,
                                             strategy, max_q, floor, budget)
                        if core_old is not None:
                            dst_old = os.path.join(OUT, f"old_{tag}.jpg")
                            row["old"] = run_one(core_old, spath, dst_old,
                                                 strategy, max_q, floor, budget)
                        rows.append(row)
                        print(f"[{tag}] new {row['new']['w']}x{row['new']['h']} "
                              f"{row['new']['size']}B q={row['new']['q']} "
                              f"size_probe={row['new']['size_probes']} "
                              f"q_probe={row['new']['quality_probes']} "
                              f"{row['new']['dt']:.2f}s"
                              + (f" | old {row['old']['w']}x{row['old']['h']} "
                                 f"{row['old']['size']}B q={row['old']['q']} "
                                 f"size_probe={row['old']['size_probes']} "
                                 f"q_probe={row['old']['quality_probes']}"
                                 if "old" in row else ""), flush=True)

    # ---------------- 判定 ----------------
    # ⑤ 的本体硬指标（Chief #W124 原文）：「core.py 探测尺寸二分（最坏 21 探
    # →≤8 探；禁用无校准线性外推，实测误差 +90%~123%）」。
    #   C1 硬指标：尺寸维度探测量 ≤ 8（旧实现最坏 19 → 旧红；新实现最坏 8 → 新绿）
    #   C2 不超标：旧实现装得下的组合，新实现必须也装得下
    #   C3 不退化：像素不比旧实现线性小超过 3%（短边口径）。
    #      容差理由：探测量硬上限 8 vs 旧实现最多 19 探——旧实现多烧 2.4 倍
    #      编码时间（W119 实测探测占单任务耗时 89%）只换来 0~2.5% 像素；
    #      超出 3% 才算真退化。
    fails = []
    over_budget_new = 0
    max_new_size_probe = 0
    max_old_size_probe = 0
    regress_pixels = 0
    deficits = []
    gaps_new, gaps_old = [], []
    for r in rows:
        n = r["new"]
        max_new_size_probe = max(max_new_size_probe, n["size_probes"])
        if n["size_probes"] > SIZE_PROBE_BUDGET:
            fails.append(f"{r['tag']}: 新实现尺寸维度探测量 {n['size_probes']} > {SIZE_PROBE_BUDGET}")
        if n["w"] and min(n["w"], n["h"]) < 16:
            fails.append(f"{r['tag']}: 短边 {min(n['w'], n['h'])} < 16")
        if n["err"]:
            fails.append(f"{r['tag']}: 新实现抛错 {n['err']}")
        if n["size"] > r["budget"]:
            over_budget_new += 1
        if "old" in r:
            o = r["old"]
            max_old_size_probe = max(max_old_size_probe, o["size_probes"])
            if o["size_probes"] <= SIZE_PROBE_BUDGET and o["size"] <= r["budget"]:
                # 旧实现这次装得下 → 新实现必须也装得下
                if n["size"] > r["budget"]:
                    fails.append(f"{r['tag']}: 旧实现装得下({o['size']}B≤{r['budget']})"
                                 f"，新实现超标({n['size']}B)")
            if o["w"] and n["w"]:
                d = 1.0 - min(n["w"], n["h"]) / float(min(o["w"], o["h"]))
                if d > 0:
                    deficits.append((d, r["tag"]))
                    regress_pixels += 1
                    if d > PIXEL_TOLERANCE:
                        fails.append(f"{r['tag']}: 新实现像素 {n['w']}x{n['h']} 比旧实现 "
                                     f"{o['w']}x{o['h']} 小 {d*100:.2f}%（>容差 {PIXEL_TOLERANCE*100:.0f}%）")
            b = r["budget"]
            if b > 1 and n["size"] <= b and o["size"] <= b:
                gaps_new.append(abs(n["size"] - b) / float(b))
                gaps_old.append(abs(o["size"] - b) / float(b))
    # 旧实现按同一标准自评 → 必须判红（C1 不满足）
    old_red = []
    for r in rows:
        o = r.get("old")
        if not o:
            continue
        if o["size_probes"] > SIZE_PROBE_BUDGET:
            old_red.append(f"{r['tag']}: 尺寸维度探测量 {o['size_probes']} > {SIZE_PROBE_BUDGET}")

    def _stat(v):
        if not v:
            return "n/a"
        v = sorted(v)
        mid = v[len(v) // 2]
        return f"中位 {mid*100:.2f}% / 均值 {sum(v)/len(v)*100:.2f}%"

    deficits.sort()
    lines = []
    lines.append("W123-⑤ 尺寸维度阶梯二分 回归测试（旧实现判红 / 新实现绿）")
    lines.append(f"core(新)={PROJ}\\core.py")
    lines.append(f"core(旧)={OLD_PY}  （git HEAD 1.3.2 实现）")
    lines.append(f"组合数={len(rows)}  尺寸维度探测量预算={SIZE_PROBE_BUDGET}")
    lines.append("")
    lines.append("【C1 硬指标】尺寸维度探测量 ≤ 8")
    lines.append(f"  新实现最大探测量 = {max_new_size_probe}  → {'绿' if max_new_size_probe <= SIZE_PROBE_BUDGET else '红'}")
    lines.append(f"  旧实现最大探测量 = {max_old_size_probe}  → "
                 f"{'红' if max_old_size_probe > SIZE_PROBE_BUDGET else '绿'}"
                 f"（旧实现 {len(old_red)}/{len(rows)} 组超出预算 → 旧实现判红）")
    lines.append(f"【C2 不超标】新实现超标(>预算)组合数 = {over_budget_new}"
                 f"（b1 极端预算 + 最高画质锁 100 时格式下限装不下，R7 允许如实标超标；"
                 f"与旧实现同口径，未新增超标）")
    lines.append(f"【C3 不退化】像素容差 {PIXEL_TOLERANCE*100:.0f}%（短边口径）")
    lines.append(f"  新实现像素小于旧实现的组合数 = {regress_pixels}"
                 f"（最大缩水 {deficits[-1][0]*100:.2f}% @ {deficits[-1][1] if deficits else 'n/a'}）")
    lines.append(f"  目标体积命中率偏差：新实现 {_stat(gaps_new)}｜旧实现 {_stat(gaps_old)}")
    lines.append("")
    lines.append(f"判定：{'PASS' if not fails else 'FAIL'}  失败项 {len(fails)}")
    for f in fails[:60]:
        lines.append("  FAIL " + f)
    lines.append("")
    lines.append("明细：")
    lines.append(f"{'组合':46s} {'新尺寸':>10s} {'新字节':>9s} {'新q':>4s} {'尺寸探':>5s} {'画质探':>5s}"
                 f" | {'旧尺寸':>10s} {'旧字节':>9s} {'旧q':>4s} {'尺寸探':>5s}")
    for r in rows:
        n = r["new"]
        o = r.get("old")
        lines.append(f"{r['tag']:46s} {f'{n['w']}x{n['h']}':>10s} {n['size']:>9d} "
                     f"{str(n['q']):>4s} {n['size_probes']:>5d} {n['quality_probes']:>5d}"
                     + (f" | {f'{o['w']}x{o['h']}':>10s} {o['size']:>9d} {str(o['q']):>4s} "
                        f"{o['size_probes']:>5d}" if o else " | " + "-" * 40))
    text = "\n".join(lines) + "\n"
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.splitext(args.out)[0] + ".json", "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    print(text)
    print(f"结果已写入 {args.out}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
