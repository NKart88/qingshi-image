# -*- coding: utf-8 -*-
"""
命令行批量处理（脚本化调用入口）。

用法示例::

    python batch.py a.png b.png --target jpeg --out outdir
    python batch.py photos\\ --target jpeg --target-mb 9 --width 800 --height 800
    python batch.py big.png --target jpeg --split-count 3 --target-mb 9

设计要点（Chief #W27 ②）：

- **单张失败绝不中断整批**：每张图各自 try/except，坏文件、写不进的目录、
  磁盘满都只影响它自己；
- 失败原因打印**真实异常文本**（``Type: message``），不包一层「处理失败」，
  复用 core 里 ``probe_errors`` 抛真实原因的那套逻辑；
- 末尾固定打印 ``成功 N 张 / 失败 M 张 / 跳过 K 张`` + 失败明细；
- 退出码：``0`` 全部成功；``1`` 部分失败；``2`` 全部失败 / 没有可处理的输入。
  GUI 不走这个入口，所以不会弹错误框打断用户。
"""
from __future__ import annotations

import argparse
import os
import sys

import core

#: 支持作为输入的图片扩展名（小写、含点）
IMG_EXT = {".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".webp", ".bmp",
           ".tif", ".tiff", ".gif", ".avif", ".jxl", ".jp2", ".jfif"}


def collect(paths, recursive: bool = False):
    """把输入路径摊平成图片文件列表；不能处理的进 skipped（带原因）。"""
    files: list[str] = []
    skipped: list[tuple[str, str]] = []
    for p in paths:
        if os.path.isdir(p):
            if recursive:
                for root, _dirs, names in os.walk(p):
                    for n in sorted(names):
                        fp = os.path.join(root, n)
                        ext = os.path.splitext(n)[1].lower()
                        if ext in IMG_EXT:
                            files.append(fp)
                        else:
                            skipped.append((fp, f"不是支持的图片格式（{ext or '无扩展名'}）"))
            else:
                for n in sorted(os.listdir(p)):
                    fp = os.path.join(p, n)
                    if not os.path.isfile(fp):
                        continue
                    ext = os.path.splitext(n)[1].lower()
                    if ext in IMG_EXT:
                        files.append(fp)
                    else:
                        skipped.append((fp, f"不是支持的图片格式（{ext or '无扩展名'}）"))
        elif os.path.isfile(p):
            ext = os.path.splitext(p)[1].lower()
            if ext in IMG_EXT:
                files.append(p)
            else:
                skipped.append((p, f"不是支持的图片格式（{ext or '无扩展名'}）"))
        else:
            skipped.append((p, "路径不存在"))
    return files, skipped


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="batch.py",
        description="批量转换/压缩图片；单张失败不中断整批，按结果返回退出码。")
    ap.add_argument("inputs", nargs="+", help="图片文件或目录")
    ap.add_argument("--target", default="jpeg", help="目标格式键，如 jpeg/png/webp/jxl")
    ap.add_argument("--out", default=None, help="输出目录（默认与源文件同目录）")
    ap.add_argument("--quality", type=int, default=92, help="画质 1-100")
    ap.add_argument("--target-mb", type=float, default=0.0,
                    help="压到指定大小（MB）；0 = 不限制")
    ap.add_argument("--width", type=int, default=0, help="指定输出宽（0=自动）")
    ap.add_argument("--height", type=int, default=0, help="指定输出高（0=自动）")
    ap.add_argument("--stretch", action="store_true",
                    help="取消保持比例，按指定宽高拉伸填满")
    ap.add_argument("--max-edge", type=int, default=0, help="限制最长边（px）")
    ap.add_argument("--strategy", default="balanced",
                    choices=["balanced", "quality", "size"], help="画质策略")
    ap.add_argument("--quality-floor", type=int, default=0, help="画质下限")
    ap.add_argument("--max-quality", action="store_true", help="最高画质模式")
    ap.add_argument("--lossless", action="store_true", help="无损模式")
    ap.add_argument("--metadata", action="store_true", help="保留 EXIF")
    ap.add_argument("--split-count", type=int, default=0, help="切图块数（0=不切）")
    ap.add_argument("--split-axis", default="auto", choices=["auto", "w", "h"],
                    help="切图方向")
    ap.add_argument("--split-overlap", type=int, default=0, help="切图重叠像素")
    ap.add_argument("--overwrite", action="store_true", help="允许覆盖同名输出")
    ap.add_argument("--recursive", action="store_true", help="递归处理目录")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    if args.out:
        try:
            os.makedirs(args.out, exist_ok=True)
        except OSError as exc:
            print(f"[FAIL] 输出目录不可用（{args.out}）: {exc}", flush=True)
            return 2

    files, skips = collect(args.inputs, recursive=args.recursive)
    budget = int(round(args.target_mb * 1024 * 1024)) if args.target_mb > 0 else 0

    ok = 0
    failures: list[tuple[str, str]] = []

    for src in files:
        dst = core.default_output_path(src, args.target, args.out)
        # 绝不覆盖源文件（目标格式与源相同时）
        if os.path.abspath(dst) == os.path.abspath(src):
            stem = os.path.splitext(os.path.basename(src))[0]
            d = args.out or os.path.dirname(os.path.abspath(src))
            dst = os.path.join(d, f"{stem}_converted{core.format_ext(args.target)}")
        job = core.JobSpec(
            src=src, dst=dst, target=args.target, quality=args.quality,
            lossless=args.lossless, keep_metadata=args.metadata,
            overwrite=args.overwrite, target_bytes=budget,
            target_width=args.width, target_height=args.height,
            keep_ratio=not args.stretch, quality_floor=args.quality_floor,
            strategy=args.strategy, max_quality=args.max_quality,
            max_edge=args.max_edge,
            split_count=args.split_count, split_axis=args.split_axis,
            split_overlap=args.split_overlap,
        )
        try:
            res = core.run_job(job)
            if res.ok and res.dst and os.path.exists(res.dst) \
                    and os.path.getsize(res.dst) > 0:
                ok += 1
                print(f"[OK]   {src} -> {res.dst} ({res.dst_size:,} B)"
                      + (f"  {res.message}" if res.message else ""), flush=True)
            else:
                reason = (res.message or "").strip() or "没有生成输出文件"
                failures.append((src, reason))
                print(f"[FAIL] {src}: {reason}", flush=True)
        except Exception as exc:              # noqa: BLE001 —— 单张失败不中断整批
            reason = f"{type(exc).__name__}: {exc}"
            failures.append((src, reason))
            print(f"[FAIL] {src}: {reason}", flush=True)

    print("----", flush=True)
    print(f"成功 {ok} 张 / 失败 {len(failures)} 张 / 跳过 {len(skips)} 张",
          flush=True)
    for p, why in skips:
        print(f"[SKIP] {p}: {why}", flush=True)
    if failures:
        print("失败明细：", flush=True)
        for p, why in failures:
            print(f"  {p}: {why}", flush=True)

    if not files:
        # 一张可处理的图片都没有（全是跳过 / 路径不存在）→ 也按失败算，
        # 脚本化调用必须能判出来。
        print("没有可处理的图片输入", flush=True)
        return 2
    if not failures:
        return 0
    return 1 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
