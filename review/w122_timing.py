r"""W122：看图窗压缩计时脚本（改前/改后对比口径）。

用法：
    py -3 review\w122_timing.py --tag before            # 只跑 compress_to_size
    py -3 review\w122_timing.py --tag before --primitives   # 额外测解码/缩放/编码原语

口径与 Chief 的基线一致：
    src   = Downloads\金木樨线香40g.png
    job   = core.JobSpec(src=..., dst=<tmp>, target="jpeg",
                          target_bytes=9_000_000, keep_ratio=True,
                          strategy="balanced", quality=92)
输出（stdout）同时写 %TEMP%\nk_viewer_compress_timing.log。
"""
import argparse
import io
import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

SRC_DEFAULT = os.path.join(os.path.expanduser("~"), "Downloads", "金木樨线香40g.png")
# 兜底：Chief 口径那张 12244×5248 的 8K PNG 已不在 Downloads，
# 用同目录同尺寸的 8K PNG 顶替（尺寸一致，口径可比）。
SRC_FALLBACK = os.path.join(os.path.expanduser("~"), "Downloads", "图片节点 17 - 副本 (1).png")
TARGET_BYTES = 9_000_000


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="run")
    ap.add_argument("--primitives", action="store_true")
    ap.add_argument("--src", default="")
    ap.add_argument("--core", default="",
                    help="指定要加载的 core.py（改前/改后 A/B 对比用）")
    args = ap.parse_args()

    if args.core:
        import importlib.util
        _spec = importlib.util.spec_from_file_location("core", args.core)
        core = importlib.util.module_from_spec(_spec)
        sys.modules["core"] = core
        _spec.loader.exec_module(core)
    else:
        import core
    from PIL import Image

    src = args.src or (SRC_DEFAULT if os.path.exists(SRC_DEFAULT) else SRC_FALLBACK)
    if not os.path.exists(src):
        print(f"[W122] 源图不存在：{src}")
        return 2

    dst = os.path.join(os.environ.get("TEMP", "."),
                       f"w122_timing_{os.getpid()}.jpg")
    job = core.JobSpec(src=src, dst=dst, target="jpeg",
                       target_bytes=TARGET_BYTES, keep_ratio=True,
                       strategy="balanced", quality=92)

    lines: list[str] = []

    def log(msg: str) -> None:
        print(msg, flush=True)
        lines.append(msg)

    log(f"[W122] tag={args.tag} src={src}")
    log(f"[W122] src_size={os.path.getsize(src)} bytes")

    t0 = time.perf_counter()
    last = [t0]
    marks: list[str] = []

    def on_progress(pct, stage):
        now = time.perf_counter()
        marks.append(f"    +{now - t0:7.3f}s  {pct:5.1f}%  {stage}")
        last[0] = now

    res = core.compress_to_size(job, progress=on_progress)
    total = time.perf_counter() - t0
    log("[W122] progress marks:")
    for m in marks:
        log(m)
    log(f"[W122] TOTAL={total:.3f}s ok={res.ok} quality_msg={res.message}")
    log(f"[W122] dst_size={res.dst_size} width={res.width} height={res.height}")

    if args.primitives:
        t = time.perf_counter()
        with Image.open(src) as im:
            im.load()
            t_decode = time.perf_counter() - t
        log(f"[W122] PRIM decode={t_decode:.3f}s")
        t = time.perf_counter()
        with Image.open(src) as im:
            im = im.convert("RGB")
            im2 = im.resize((res.width, res.height), Image.LANCZOS)
            t_resize = time.perf_counter() - t
        log(f"[W122] PRIM resize={t_resize:.3f}s -> {im2.size}")
        t = time.perf_counter()
        buf = io.BytesIO()
        im2.save(buf, format="JPEG", quality=92)
        t_enc = time.perf_counter() - t
        log(f"[W122] PRIM encode_q92={t_enc:.3f}s bytes={buf.tell()}")

    try:
        os.remove(dst)
    except OSError:
        pass
    log_path = os.path.join(os.environ.get("TEMP", "."),
                            "nk_viewer_compress_timing.log")
    try:
        with open(log_path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        print(f"[W122] log={log_path}")
    except OSError as exc:
        print(f"[W122] 日志写入失败：{exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
