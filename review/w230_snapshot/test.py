# -*- coding: utf-8 -*-
"""
核心测试脚本：验证格式转换、质量压缩、超大像素图处理。
运行：python test.py
"""
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import core
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "_test")


def make_samples():
    os.makedirs(WORK, exist_ok=True)
    src = os.path.join(WORK, "src.png")
    if not os.path.exists(src):
        im = Image.new("RGB", (800, 600))
        px = im.load()
        for y in range(600):
            for x in range(800):
                px[x, y] = ((x * 3) % 256, (y * 5) % 256, ((x + y) * 2) % 256)
        im.save(src)
    return src


def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} TB"


def run_case(src, target, **kw):
    out_dir = os.path.join(WORK, "out")
    os.makedirs(out_dir, exist_ok=True)
    dst = core.default_output_path(src, target, out_dir)
    job = core.JobSpec(src=src, dst=dst, target=target, **kw)
    t0 = time.time()
    res = core.run_job(job)
    ok = res.ok and os.path.exists(dst)
    size = os.path.getsize(dst) if os.path.exists(dst) else 0
    print(f"  {target:5s} {'OK ' if ok else 'FAIL'} "
          f"{human(res.src_size):>10} → {human(size):>10}  "
          f"backend={res.backend:<8} {time.time()-t0:5.2f}s  {res.message}")
    if res.width:
        try:
            with Image.open(dst) as im2:
                print(f"        输出尺寸 {im2.width}x{im2.height} 实际格式 {im2.format}")
        except Exception:
            print(f"        输出尺寸 {res.width}x{res.height}（Pillow 无法校验该格式）")
    return ok


def test_format_labels():
    """[0] 格式显示名与类型说明"""
    print("\n[0] 格式说明")
    ok = True
    for key, spec in core.FORMATS.items():
        label = core.format_label(key)
        desc = core.format_desc(key)
        ext = core.format_ext(key)
        plain = core.format_label(key, with_desc=False)
        good = (label == f"{spec['label']}（{desc}）"
                and plain == spec["label"]
                and desc == spec["desc"]
                and ext == spec["ext"])
        ok &= good
        print(f"  {key:5s} {'OK ' if good else 'FAIL'} "
              f"{label}  ext={ext}")
    print("  全部格式均带类型说明" if ok else "  存在缺失说明的格式")
    return ok


def test_formats(src):
    print("\n[1] 全格式转换")
    ok_all = True
    for t in ("png", "jpeg", "webp", "avif", "bmp", "tiff", "gif", "jxl", "jp2"):
        if not core.probe().formats.get(t):
            print(f"  {t:5s} SKIP (环境不支持)")
            continue
        ok_all &= run_case(src, t)
    return ok_all


def test_quality(src):
    print("\n[2] 质量参数对 JPEG 体积的影响")
    for q in (95, 90, 80, 60, 40):
        out_dir = os.path.join(WORK, f"q{q}")
        os.makedirs(out_dir, exist_ok=True)
        dst = os.path.join(out_dir, "o.jpg")
        res = core.run_job(core.JobSpec(src=src, dst=dst, target="jpeg", quality=q))
        size = os.path.getsize(dst)
        print(f"  quality={q:3d} → {human(size):>10}  {'OK' if res.ok else 'FAIL'}")


def test_alpha_fill():
    print("\n[3] PNG 透明区 → JPEG 填充")
    src = os.path.join(WORK, "alpha.png")
    im = Image.new("RGBA", (400, 300), (0, 0, 0, 0))
    for x in range(200):
        for y in range(300):
            im.putpixel((x, y), (255, 0, 0, 255))
    im.save(src)
    dst = os.path.join(WORK, "alpha_fill.jpg")
    res = core.run_job(core.JobSpec(src=src, dst=dst, target="jpeg",
                                    background="#FFFFFF"))
    with Image.open(dst) as o:
        print(f"  {'OK' if res.ok else 'FAIL'} 右半应为白色: "
              f"corner={o.getpixel((390, 10))} left={o.getpixel((10, 10))}")


def test_huge():
    print("\n[4] 超大像素图（20000x20000 = 4 亿像素）")
    src = os.path.join(WORK, "huge.png")
    if not os.path.exists(src):
        print("  生成 20000x20000 测试图…（约 1.2GB 原始内存）")
        im = Image.new("RGB", (20000, 20000), (30, 90, 180))
        from PIL import ImageDraw
        d = ImageDraw.Draw(im)
        for i in range(0, 20000, 2000):
            d.line([(i, 0), (i, 20000)], fill=(255, 255, 255), width=8)
        im.save(src, compress_level=1)
        del im
    size = os.path.getsize(src)
    print(f"  源文件 {human(size)}")
    for target in ("jpeg", "webp", "png"):
        dst = os.path.join(WORK, f"huge_out.{target}")
        t0 = time.time()
        res = core.run_job(core.JobSpec(src=src, dst=dst, target=target,
                                        quality=90, max_edge=0))
        dt = time.time() - t0
        out_size = os.path.getsize(dst) if os.path.exists(dst) else 0
        print(f"  {target:5s} {'OK ' if res.ok else 'FAIL'} "
              f"{human(out_size):>10}  {dt:6.1f}s  {res.message}")

    print("\n[5] 超大图 + 限制最长边 4096")
    dst = os.path.join(WORK, "huge_small.jpg")
    t0 = time.time()
    res = core.run_job(core.JobSpec(src=src, dst=dst, target="jpeg",
                                    quality=88, max_edge=4096))
    dt = time.time() - t0
    if os.path.exists(dst):
        with Image.open(dst) as o:
            print(f"  OK 输出 {o.width}x{o.height} {human(os.path.getsize(dst))} {dt:.1f}s")
    else:
        print(f"  FAIL {res.message}")


def test_cancel():
    print("\n[6] 取消任务")
    src = os.path.join(WORK, "huge.png")
    if not os.path.exists(src):
        print("  SKIP (无超大图)")
        return
    dst = os.path.join(WORK, "cancel.jpg")
    calls = {"n": 0}

    def prog(pct, stage):
        calls["n"] += 1
        if calls["n"] > 2:
            raise core.Cancelled()

    try:
        core.run_job(core.JobSpec(src=src, dst=dst, target="jpeg"), progress=prog)
        print("  FAIL 未抛出 Cancelled")
    except core.Cancelled:
        print("  OK Cancelled 正常抛出，.part 已清理: "
              f"{not os.path.exists(dst + '.part')}")


def test_pdf():
    print("\n[7] 图片转 PDF / 多页合并")
    out_dir = os.path.join(WORK, "pdf_out")
    os.makedirs(out_dir, exist_ok=True)

    # 单图 → PDF
    src = os.path.join(WORK, "src.png")
    dst = os.path.join(out_dir, "single.pdf")
    res = core.run_job(core.JobSpec(src=src, dst=dst, target="pdf"))
    pages = core.pdf_page_count(dst) if os.path.exists(dst) else 0
    ok = res.ok and os.path.exists(dst) and pages == 1
    print(f"  单图→PDF  {'OK ' if ok else 'FAIL'} "
          f"{human(os.path.getsize(dst)) if os.path.exists(dst) else '—':>10}  "
          f"页数={pages}  {res.message}")

    # 多图合并 → 多页 PDF
    imgs = []
    for i, (w, h) in enumerate(((400, 300), (300, 400), (500, 500))):
        p = os.path.join(WORK, f"pdf_src_{i}.png")
        im = Image.new("RGB", (w, h), (20 + i * 60, 90, 160))
        im.save(p)
        imgs.append(p)
    merged = os.path.join(out_dir, "merged.pdf")
    res2 = core.images_to_pdf(imgs, merged)
    pages2 = core.pdf_page_count(merged) if os.path.exists(merged) else 0
    ok2 = res2.ok and pages2 == 3
    print(f"  3图合并  {'OK ' if ok2 else 'FAIL'} "
          f"{human(os.path.getsize(merged)) if os.path.exists(merged) else '—':>10}  "
          f"页数={pages2}  {res2.message}")

    # A4 固定页面 + 铺满
    a4 = os.path.join(out_dir, "a4.pdf")
    res3 = core.images_to_pdf(imgs, a4, page_size="a4", page_mode="exact")
    pages3 = core.pdf_page_count(a4) if os.path.exists(a4) else 0
    ok3 = res3.ok and pages3 == 3
    print(f"  A4 铺满   {'OK ' if ok3 else 'FAIL'} "
          f"{human(os.path.getsize(a4)) if os.path.exists(a4) else '—':>10}  "
          f"页数={pages3}  {res3.message}")

    # A4 + fit + 400×400 小图：页面必须是 A4（≈595×842），不许退化成图尺寸。
    # 移植自 review\w46_fit_canvas.py A3（纯逻辑防回归用例；review 文件不动）。
    import re as _re
    small = os.path.join(WORK, "pdf_small_400.png")
    Image.new("RGB", (400, 400), (60, 200, 60)).save(small)
    fitp = os.path.join(out_dir, "a4_fit_small.pdf")
    res5 = core.images_to_pdf([small], fitp, page_size="a4", page_mode="fit")
    with open(fitp, "rb") as f:
        mb = [(float(m.group(3)), float(m.group(4)))
              for m in _re.finditer(
                  rb"/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]",
                  f.read())]
    ok5 = (res5.ok and len(mb) == 1
           and abs(mb[0][0] - 595) <= 1 and abs(mb[0][1] - 842) <= 1)
    print(f"  A4+fit小图 {'OK ' if ok5 else 'FAIL'} "
          f"MediaBox={mb} 期望≈(595, 842)  {res5.message}")
    assert ok5, f"A4+fit 小图 MediaBox 应为 ≈(595, 842)，实际 {mb}：{res5.message}"

    # 透明 PNG → PDF（透明区填白）
    tp = os.path.join(WORK, "alpha.png")
    Image.new("RGBA", (200, 150), (255, 0, 0, 128)).save(tp)
    ap = os.path.join(out_dir, "alpha.pdf")
    res4 = core.images_to_pdf([tp], ap, background="#FFFFFF")
    ok4 = res4.ok and os.path.exists(ap)
    print(f"  透明图→PDF {'OK ' if ok4 else 'FAIL'} "
          f"{human(os.path.getsize(ap)) if os.path.exists(ap) else '—':>10}  "
          f"{res4.message}")


# ==========================================================================
# W77 批2：Word (.docx) / Excel (.xlsx) 真 OOXML 转换（stdlib zipfile+xml）
# ==========================================================================

def _ooxml_check(zf, want_part, want_tag):
    """zip 内成员存在 + XML 良构；返回 ElementTree 树。"""
    import xml.etree.ElementTree as ET
    assert want_part in zf.namelist(), f"缺 {want_part}：{zf.namelist()}"
    root = ET.fromstring(zf.read(want_part))
    tag = want_tag.rsplit("}", 1)[-1]
    assert root.tag.rsplit("}", 1)[-1] == tag, \
        f"{want_part} 根节点应为 {tag}，实际 {root.tag}"
    return root


def test_ooxml_convert():
    import hashlib
    import xml.etree.ElementTree as ET
    import zipfile
    print("\n[7b] 图片转 Word/Excel（真 OOXML）")

    out_dir = os.path.join(WORK, "ooxml_out")
    os.makedirs(out_dir, exist_ok=True)
    imgs = [os.path.join(WORK, "src.png"),
            os.path.join(WORK, "pdf_src_0.png")]
    if not all(os.path.exists(p) for p in imgs):
        imgs = [os.path.join(WORK, "src.png")]

    def sha(p):
        with open(p, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    # --- Word：结构 + XML 良构 + 源文件不改 ---
    dst_docx = os.path.join(out_dir, "multi.docx")
    before = [sha(p) for p in imgs]
    res = core.images_to_docx(imgs, dst_docx)
    ok_doc = res.ok and os.path.exists(dst_docx)
    print(f"  多图→DOCX {'OK ' if ok_doc else 'FAIL'} "
          f"{human(os.path.getsize(dst_docx)) if os.path.exists(dst_docx) else '—':>10}  "
          f"{res.message}")
    assert ok_doc, f"images_to_docx 应成功：{res.message}"
    with zipfile.ZipFile(dst_docx) as zf:
        doc = _ooxml_check(zf, "word/document.xml",
                           "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}document")
        _ooxml_check(zf, "[Content_Types].xml", "Types")
        _ooxml_check(zf, "_rels/.rels", "Relationships")
        # 每个 r:embed 都有对应 relationship + media 实体
        embeds = [e.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
            for e in doc.iter() if e.tag.endswith("}blip")]
        rels = _ooxml_check(zf, "word/_rels/document.xml.rels", "Relationships")
        rid_map = {r.get("Id"): r.get("Target") for r in rels}
        assert len(embeds) == len(imgs), \
            f"document.xml 图数应={len(imgs)}，实际 {len(embeds)}"
        for rid in embeds:
            assert rid in rid_map, f"r:embed {rid} 无对应 relationship"
            assert f"word/{rid_map[rid]}" in zf.namelist(), \
                f"media 实体缺失：word/{rid_map[rid]}"
        media = [n for n in zf.namelist() if n.startswith("word/media/")]
        assert len(media) == len(imgs), f"media 数应={len(imgs)}，实际 {media}"
        assert not [n for n in zf.namelist() if n.endswith(".part")], \
            "包内不得有 .part 半成品"
    after = [sha(p) for p in imgs]
    assert before == after, "转 Word 不得改源文件"
    print(f"  DOCX 结构   OK  document.xml 良构 / {len(embeds)} 图 / "
          f"relationship 对齐 / 源 sha 不变")

    # --- Excel：结构 + 良构 + drawing 锚定 ---
    dst_xlsx = os.path.join(out_dir, "multi.xlsx")
    res2 = core.images_to_xlsx(imgs, dst_xlsx)
    ok_xls = res2.ok and os.path.exists(dst_xlsx)
    print(f"  多图→XLSX  {'OK ' if ok_xls else 'FAIL'} "
          f"{human(os.path.getsize(dst_xlsx)) if os.path.exists(dst_xlsx) else '—':>10}  "
          f"{res2.message}")
    assert ok_xls, f"images_to_xlsx 应成功：{res2.message}"
    with zipfile.ZipFile(dst_xlsx) as zf:
        _ooxml_check(zf, "xl/workbook.xml", "workbook")
        sheet = _ooxml_check(zf, "xl/worksheets/sheet1.xml", "worksheet")
        _ooxml_check(zf, "xl/styles.xml", "styleSheet")
        _ooxml_check(zf, "xl/drawings/drawing1.xml",
                     "{http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing}wsDr")
        dr = _ooxml_check(zf, "xl/worksheets/_rels/sheet1.xml.rels", "Relationships")
        dr_map = {r.get("Id"): r.get("Target") for r in dr}
        draws = [e for e in sheet.iter() if e.tag.endswith("}drawing")]
        assert draws and draws[0].get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id") == "rId1", \
            "sheet1 应有 drawing r:id=rId1"
        assert dr_map.get("rId1", "").endswith("drawings/drawing1.xml"), \
            f"sheet1 rels 应指向 drawing1：{dr_map}"
        drels = _ooxml_check(zf, "xl/drawings/_rels/drawing1.xml.rels", "Relationships")
        dmap = {r.get("Id"): r.get("Target") for r in drels}
        pics = [e for e in zf.namelist() if e.startswith("xl/media/")]
        blips = [e for e in _ooxml_check(
            zf, "xl/drawings/drawing1.xml",
            "{http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing}wsDr").iter()
            if e.tag.endswith("}blip")]
        assert len(blips) == len(imgs), \
            f"drawing blip 数应={len(imgs)}，实际 {len(blips)}"
        for b in blips:
            rid = b.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
            tgt = dmap.get(rid)
            assert tgt and os.path.basename(tgt) in [os.path.basename(p) for p in pics], \
                f"blip {rid} → {tgt} 无 media 实体"
        assert not [n for n in zf.namelist() if n.endswith(".part")], \
            "包内不得有 .part 半成品"
    assert [sha(p) for p in imgs] == before, "转 Excel 不得改源文件"
    print(f"  XLSX 结构   OK  workbook/sheet/drawing 良构 / "
          f"{len(blips)} 图锚定 / 源 sha 不变")

    # --- convert_output_path 命名红线 ---
    import shutil
    tdir = os.path.join(out_dir, "naming")
    os.makedirs(tdir, exist_ok=True)
    try:
        base = os.path.join(tdir, "a.png")
        Image.new("RGB", (10, 10)).save(base)
        p1 = core.convert_output_path(base, ".docx")
        assert os.path.basename(p1) == "a.docx", f"首次应用原名：{p1}"
        with open(p1, "wb") as f:
            f.write(b"x")
        p2 = core.convert_output_path(base, ".docx")
        assert "converted" in os.path.basename(p2) and p2 != p1, \
            f"已有产物应改名：{p2}"
        # 同扩展名（pdf→pdf）与源同路径 → 必须改名，绝不覆盖源
        pdf = os.path.join(tdir, "b.pdf")
        Image.new("RGB", (10, 10)).save(os.path.join(tdir, "b.png"))
        core.images_to_pdf([os.path.join(tdir, "b.png")], pdf)
        sha_pdf = sha(pdf)
        p3 = core.convert_output_path(pdf, ".pdf")
        assert os.path.abspath(p3) != os.path.abspath(pdf), \
            "同扩展名不得指向源文件本身"
        assert "converted" in os.path.basename(p3), f"同扩展名应改名：{p3}"
        with open(p3, "wb") as f:
            f.write(b"x")
        p4 = core.convert_output_path(pdf, ".pdf")
        assert p4 != p3 and "converted" in os.path.basename(p4), \
            f"连续冲突应递增：{p4}"
        assert sha(pdf) == sha_pdf, "红线：源 PDF 不得被改写"
        print(f"  命名红线    OK  原名→_converted→_converted_2 / 同扩展名不覆盖源")
    finally:
        shutil.rmtree(tdir, ignore_errors=True)

    # --- 失败不留半成品：目标目录不存在 → 抛错且无 .part ---
    bad = os.path.join(out_dir, "no_such_dir", "x.docx")
    try:
        core.images_to_docx([imgs[0]], bad)
        raise AssertionError("目录不存在应抛错")
    except (FileNotFoundError, OSError):
        pass
    leftovers = [f for f in os.listdir(out_dir) if f.endswith(".part")]
    assert not leftovers, f"失败后不应留 .part：{leftovers}"
    print("  失败清理    OK  无 .part 半成品")


# ==========================================================================
# 第 2 阶段：撤销栈 + 编辑引擎（纯逻辑层，无 Qt）
# ==========================================================================

def _ed_noise(w=120, h=90, seed=1):
    import numpy as np
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, (h, w, 3), dtype=np.uint8)


def _ck(name, cond, detail=""):
    print(f"  {'OK  ' if cond else 'FAIL'} {name}" + (f" — {detail}" if detail else ""))
    return bool(cond)


def test_undo():
    """撤销栈：≥30 步、中文提示、push 清空重做、超限丢最老。"""
    import undo as undo_mod
    st = undo_mod.UndoStack(limit=100)
    ok = True
    ok &= _ck("初始不可撤销", not st.can_undo and not st.can_redo)
    for i in range(35):
        st.push(undo_mod.Op(kind="crop", params={"i": i}))
    ok &= _ck("压入 35 步（要求 ≥30）", len(st) == 35 and st.can_undo)
    msg, op = st.undo()
    ok &= _ck("撤销中文提示", msg == "已撤销：裁剪", msg)
    ok &= _ck("撤销返回的 Op 正确", op.kind == "crop" and op.params["i"] == 34)
    msg2, _ = st.redo()
    ok &= _ck("重做中文提示", msg2 == "已重做：裁剪", msg2)
    st.push(undo_mod.Op(kind="flip_h"))
    ok &= _ck("新操作清空重做分支", not st.can_redo)
    st.clear()
    ok &= _ck("clear 后为空", len(st) == 0 and not st.can_undo)
    st3 = undo_mod.UndoStack(limit=3)
    for i in range(5):
        st3.push(undo_mod.Op(kind="rotate", params={"i": i}))
    ok &= _ck("超限丢最老", len(st3) == 3 and st3.ops[0].params["i"] == 2)
    ok &= _ck("空栈撤销返回 None", undo_mod.UndoStack().undo() == (None, None))
    return ok


def test_editor_geometry():
    """几何：裁剪 / 旋转 / 翻转 / 尺寸 / 画布。"""
    import editor as ed_mod
    ok = True
    base = Image.fromarray(_ed_noise(120, 90), "RGB")

    out = ed_mod.apply_op(base, __import__("undo").Op("crop", {
        "left": 10, "top": 10, "right": 60, "bottom": 50}))
    ok &= _ck("裁剪 120×90 → (10,10)-(60,50) = 50×40", out.size == (50, 40),
              str(out.size))

    out = ed_mod.apply_op(base, __import__("undo").Op("rotate90", {"angle": 90}))
    ok &= _ck("顺时针旋转 90° 尺寸互换", out.size == (90, 120), str(out.size))
    out2 = ed_mod.apply_op(out, __import__("undo").Op("rotate90", {"angle": 90}))
    arr0 = np.asarray(base)
    arr2 = np.asarray(out2)
    ok &= _ck("转两次 180°（与两次翻转等价）",
              np.array_equal(arr2, arr0[::-1, ::-1]))
    out3 = ed_mod.apply_op(base, __import__("undo").Op("rotate", {"angle": 30}))
    ok &= _ck("任意角度 30° → expand 后变大", out3.size[0] > 120
              and out3.size[1] > 90, str(out3.size))
    fh = ed_mod.apply_op(base, __import__("undo").Op("flip_h"))
    ok &= _ck("水平翻转 = 左右镜像",
              np.array_equal(np.asarray(fh), arr0[:, ::-1]))
    fv = ed_mod.apply_op(base, __import__("undo").Op("flip_v"))
    ok &= _ck("垂直翻转 = 上下镜像",
              np.array_equal(np.asarray(fv), arr0[::-1, :]))
    rs = ed_mod.apply_op(base, __import__("undo").Op("resize", {"width": 60}))
    ok &= _ck("等比缩放到宽 60", rs.size == (60, 45), str(rs.size))
    cv = ed_mod.apply_op(base, __import__("undo").Op(
        "canvas", {"width": 200, "height": 160, "color": "#FF0000"}))
    ok &= _ck("画布扩到 200×160", cv.size == (200, 160), str(cv.size))
    ok &= _ck("画布补边是红色", tuple(np.asarray(cv)[0, 0]) == (255, 0, 0),
              str(tuple(np.asarray(cv)[0, 0])))
    return ok


def test_editor_adjust():
    """调色：0 = 逐字节不变；各滑杆方向正确。"""
    import editor as ed_mod
    from undo import Op
    ok = True
    base = Image.fromarray(_ed_noise(96, 72), "RGB")
    arr0 = np.asarray(base).astype(np.float64)

    zero = ed_mod.apply_op(base, Op("adjust", {
        "brightness": 0, "contrast": 0, "saturation": 0, "temperature": 0,
        "tint": 0, "highlights": 0, "shadows": 0, "sharpness": 0}))
    ok &= _ck("全 0 → 逐字节不变",
              np.array_equal(np.asarray(zero), np.asarray(base)))

    b_up = np.asarray(ed_mod.apply_op(base, Op("adjust", {"brightness": 40})))
    b_dn = np.asarray(ed_mod.apply_op(base, Op("adjust", {"brightness": -40})))
    ok &= _ck("亮度 +40 变亮 / -40 变暗",
              b_up.mean() > arr0.mean() > b_dn.mean(),
              f"{b_up.mean():.1f} / {arr0.mean():.1f} / {b_dn.mean():.1f}")

    c_up = np.asarray(ed_mod.apply_op(base, Op("adjust", {"contrast": 60})))
    ok &= _ck("对比度 +60 → 标准差变大",
              c_up.std() > arr0.std(), f"{c_up.std():.1f} vs {arr0.std():.1f}")

    warm = np.asarray(ed_mod.apply_op(base, Op("adjust", {"temperature": 60})))
    ok &= _ck("色温 +60 → 红>蓝（相对原图）",
              (warm[:, :, 0].mean() - warm[:, :, 2].mean())
              > (arr0[:, :, 0].mean() - arr0[:, :, 2].mean()))
    cool = np.asarray(ed_mod.apply_op(base, Op("adjust", {"temperature": -60})))
    ok &= _ck("色温 -60 → 蓝>红（相对原图）",
              (cool[:, :, 2].mean() - cool[:, :, 0].mean())
              > (arr0[:, :, 2].mean() - arr0[:, :, 0].mean()))

    tint = np.asarray(ed_mod.apply_op(base, Op("adjust", {"tint": 60})))
    ok &= _ck("色调 +60 → 绿通道相对上升",
              (tint[:, :, 1].mean() - tint[:, :, 0].mean())
              > (arr0[:, :, 1].mean() - arr0[:, :, 0].mean()))

    hi = np.asarray(ed_mod.apply_op(base, Op("adjust", {"highlights": 60})))
    lum0 = arr0.mean(axis=2)
    hi_mask = lum0 > 180
    ok &= _ck("高光 +60 → 亮区变亮、暗区基本不动",
              hi[:, :, :][hi_mask].mean() > arr0[hi_mask].mean(),
              f"{hi[hi_mask].mean():.1f} vs {arr0[hi_mask].mean():.1f}")

    sh = np.asarray(ed_mod.apply_op(base, Op("adjust", {"shadows": 60})))
    sh_mask = lum0 < 80
    ok &= _ck("阴影 +60 → 暗区变亮",
              sh[sh_mask].mean() > arr0[sh_mask].mean(),
              f"{sh[sh_mask].mean():.1f} vs {arr0[sh_mask].mean():.1f}")

    soft = ed_mod.apply_op(base, Op("adjust", {"sharpness": -80}))
    ok &= _ck("锐度 -80 → 变模糊（相邻像素差变小）",
              np.abs(np.diff(np.asarray(soft).astype(int), axis=1)).mean()
              < np.abs(np.diff(arr0.astype(int), axis=1)).mean())
    sharp = ed_mod.apply_op(base, Op("adjust", {"sharpness": 80}))
    ok &= _ck("锐度 +80 → 变锐（相邻像素差变大）",
              np.abs(np.diff(np.asarray(sharp).astype(int), axis=1)).mean()
              > np.abs(np.diff(arr0.astype(int), axis=1)).mean())

    rgba = base.convert("RGBA")
    alpha0 = np.asarray(rgba)[:, :, 3]
    out = ed_mod.apply_op(rgba, Op("adjust", {"brightness": 30}))
    ok &= _ck("RGBA 调色保留透明通道",
              out.mode == "RGBA" and np.array_equal(
                  np.asarray(out)[:, :, 3], alpha0))
    return ok


def test_editor_filter_wb():
    """W63 P1：auto_wb 灰度世界白平衡（PIL Image 分支，历史 AttributeError）。"""
    import editor as ed_mod
    from undo import Op
    ok = True

    # 构造强偏色 RGB（红通道远高于蓝绿），直调 _op_filter 的 auto_wb 分支
    cast = np.zeros((60, 80, 3), dtype=np.uint8)
    cast[:, :, 0] = 200
    cast[:, :, 1] = 120
    cast[:, :, 2] = 60
    im = Image.fromarray(cast, "RGB")
    try:
        out = ed_mod.apply_op(im, Op("filter", {"name": "auto_wb"}))
        ok &= _ck("auto_wb 不抛异常（PIL Image → np.asarray）", True)
    except Exception as e:                       # 修复前：AttributeError: 'Image' object has no attribute 'astype'
        return _ck("auto_wb 不抛异常（PIL Image → np.asarray）", False, repr(e))

    arr = np.asarray(out).astype(np.float64)
    means = arr.reshape(-1, 3).mean(axis=0)
    ok &= _ck("灰度世界：三通道均值趋于相等",
              means.max() - means.min() < 12.0,
              f"R/G/B={means[0]:.1f}/{means[1]:.1f}/{means[2]:.1f}")
    ok &= _ck("auto_wb 输出尺寸/模式不变",
              out.size == im.size and out.mode == "RGB")

    # RGBA 输入：白平衡后须保留原 alpha
    rgba = im.convert("RGBA")
    alpha0 = np.asarray(rgba)[:, :, 3]
    out_rgba = ed_mod.apply_op(rgba, Op("filter", {"name": "auto_wb"}))
    ok &= _ck("RGBA auto_wb 保留透明通道",
              out_rgba.mode == "RGBA" and np.array_equal(
                  np.asarray(out_rgba)[:, :, 3], alpha0))

    # 回归护栏：同分支的 auto_contrast（PIL ImageOps 路径）仍可用
    ac = ed_mod.apply_op(im, Op("filter", {"name": "auto_contrast"}))
    ok &= _ck("auto_contrast 回归仍可用",
              ac.size == im.size and ac.mode == "RGB")
    return ok


def test_editor_draw():
    """画笔 / 橡皮 / 马赛克 / 模糊 / 文字 / 形状。"""
    import editor as ed_mod
    from undo import Op
    ok = True

    black = Image.new("RGB", (100, 100), (0, 0, 0))
    stroke = ed_mod.apply_op(black, Op("brush", {
        "points": [(10, 50), (90, 50)], "size": 16, "hardness": 1.0,
        "color": "#FFFFFF", "opacity": 1.0}))
    arr = np.asarray(stroke)
    ok &= _ck("画笔轨迹中点变白", tuple(arr[50, 50]) == (255, 255, 255),
              str(tuple(arr[50, 50])))
    ok &= _ck("画笔不污染远处像素", tuple(arr[5, 5]) == (0, 0, 0),
              str(tuple(arr[5, 5])))

    semi = ed_mod.apply_op(black, Op("brush", {
        "points": [(50, 50)], "size": 20, "hardness": 1.0,
        "color": "#FFFFFF", "opacity": 0.5}))
    v = int(np.asarray(semi)[50, 50, 0])
    ok &= _ck("不透明度 0.5 → 约一半亮度", 100 <= v <= 160, str(v))

    rgba = Image.new("RGBA", (60, 60), (10, 20, 30, 255))
    erased = ed_mod.apply_op(rgba, Op("brush", {
        "points": [(30, 30)], "size": 24, "hardness": 1.0, "erase": True}))
    a = int(np.asarray(erased)[30, 30, 3])
    ok &= _ck("橡皮擦把 alpha 擦掉", a < 40, f"alpha={a}")

    noisy = Image.fromarray(_ed_noise(120, 90, seed=7), "RGB")
    mos = ed_mod.apply_op(noisy, Op("mosaic", {
        "points": [(60, 45)], "size": 16, "hardness": 1.0}))
    # 取圆心附近**完全在圆内**的一小窗：块内应只剩同一种颜色。
    # 注意不能用整块 .std()——那是把 R/G/B 三个通道混在一起算的，
    # 通道值不同（128/132/124）时即使画面完全平坦也会算出 3.27。
    win = np.asarray(mos)[43:48, 58:63]
    n_color = np.unique(win.reshape(-1, 3), axis=0).shape[0]
    ok &= _ck("马赛克后局部块内只剩 1 种颜色", n_color == 1,
              f"unique={n_color}")
    ok &= _ck("马赛克后该窗颜色已不是原噪点",
              not np.array_equal(win, np.asarray(noisy)[43:48, 58:63]))
    ok &= _ck("马赛克不动远处", np.array_equal(
        np.asarray(mos)[:20, :20], np.asarray(noisy)[:20, :20]))

    bl = ed_mod.apply_op(noisy, Op("blur_brush", {
        "points": [(60, 45)], "size": 30, "radius": 6, "hardness": 1.0}))
    ok &= _ck("模糊涂抹局部变平滑", np.asarray(bl)[40:50, 55:65].astype(float).std()
              < np.asarray(noisy)[40:50, 55:65].astype(float).std())

    txt = ed_mod.apply_op(Image.new("RGB", (300, 120), (0, 0, 0)),
                          Op("text", {"text": "测试123", "x": 10, "y": 20,
                                      "size": 36, "color": "#FF0000"}))
    ok &= _ck("文字画出了红色像素",
              (np.asarray(txt)[:, :, 0] > 180).any()
              and (np.asarray(txt)[:, :, 1] < 80).any())

    shp = ed_mod.apply_op(Image.new("RGB", (200, 120), (255, 255, 255)),
                          Op("shape", {"kind": "rect", "x0": 20, "y0": 20,
                                       "x1": 160, "y1": 90, "width": 4,
                                       "color": "#0000FF"}))
    ok &= _ck("矩形描边画出蓝色",
              (np.asarray(shp)[:, :, 2] > 200).any())
    arrow = ed_mod.apply_op(Image.new("RGB", (200, 120), (255, 255, 255)),
                            Op("shape", {"kind": "arrow", "x0": 20, "y0": 60,
                                         "x1": 160, "y1": 60, "width": 4,
                                         "color": "#00FF00"}))
    ok &= _ck("箭头画出绿色", (np.asarray(arrow)[:, :, 1] > 200).any())
    return ok


def test_editor_session():
    """会话：操作栈 + 预览/全分辨率重放 + 撤销回到原图 + 保存。"""
    import editor as ed_mod
    ok = True
    ed = ed_mod.Editor(Image.fromarray(_ed_noise(160, 120), "RGB"))
    ok &= _ck("初始无操作", not ed.can_undo and ed.history == [])
    ed.apply("crop", label="裁剪", left=10, top=10, right=150, bottom=110)
    ed.apply("adjust", label="调色", brightness=30, contrast=10)
    ed.apply("flip_h", label="水平翻转")
    ok &= _ck("3 步入栈", len(ed.history) == 3 and ed.can_undo, str(ed.history))
    prev = ed.preview()
    ok &= _ck("预览是 ndarray HWC uint8",
              isinstance(prev, np.ndarray) and prev.ndim == 3
              and prev.dtype == np.uint8, str(prev.shape))
    ok &= _ck("预览尺寸 = 裁剪后尺寸（140×100）",
              prev.shape[1] == 140 and prev.shape[0] == 100, str(prev.shape))
    rendered = ed.render()
    ok &= _ck("全分辨率重放尺寸一致", rendered.size == (140, 100),
              str(rendered.size))
    msg = ed.undo()
    ok &= _ck("撤销提示是中文", msg == "已撤销：水平翻转", str(msg))
    ed.undo()
    ed.undo()
    ok &= _ck("撤到底回到原图",
              tuple(ed.preview().shape) == (120, 160, 3)
              and not ed.can_undo, str(ed.preview().shape))
    ok &= _ck("撤到底后与原图逐字节一致",
              np.array_equal(np.asarray(ed.full), np.asarray(
                  ed_mod.to_pil(ed.preview()))))
    msg = ed.redo()
    ok &= _ck("重做提示", msg == "已重做：裁剪", str(msg))

    out_png = os.path.join(WORK, "ed_out.png")
    info = ed.save(out_png)
    ok &= _ck("保存 PNG 成功且尺寸正确",
              os.path.exists(out_png) and info["width"] == 140
              and info["height"] == 100, str(info))
    out_jpg = os.path.join(WORK, "ed_out.jpg")
    info2 = ed.save(out_jpg, quality=90)
    ok &= _ck("另存 JPG 成功",
              os.path.exists(out_jpg) and info2["format"] == "JPEG",
              str(info2))
    return ok


def test_editor_proxy():
    """大图策略：>50MP 用代理预览（≤12MP），导出仍是全分辨率。"""
    import editor as ed_mod
    ok = True
    big = Image.new("RGB", (8000, 8000), (30, 60, 90))     # 64MP > 50MP
    ed = ed_mod.Editor(big)
    ok &= _ck("64MP 触发代理图", ed.is_proxied, str(ed.preview_size))
    px = ed.preview_size[0] * ed.preview_size[1]
    ok &= _ck("代理图 ≤ 12MP", px <= ed_mod.PROXY_MAX, f"{px/1e6:.1f}MP")
    ed.apply("rotate90", label="旋转 90°")
    ok &= _ck("代理上操作生效（尺寸互换）",
              ed.preview().shape[1] == ed.preview_size[0], "")
    full = ed.render()
    ok &= _ck("导出仍是全分辨率 8000×8000", full.size == (8000, 8000),
              str(full.size))
    small = ed_mod.Editor(Image.new("RGB", (400, 300), (1, 2, 3)))
    ok &= _ck("小图不建代理", not small.is_proxied, str(small.preview_size))
    return ok


def test_viewer_pure():
    """看图模块纯函数层（不开窗口）：多帧 / 信息 / 直方图 / QImage。"""
    import viewer as v
    ok = True
    os.makedirs(WORK, exist_ok=True)

    gif = os.path.join(WORK, "multi.gif")
    fr = [Image.new("RGB", (40, 30), (i * 40, 0, 0)) for i in range(3)]
    fr[0].save(gif, save_all=True, append_images=fr[1:], loop=0)
    got = v.load_frames(gif)
    ok &= _ck("GIF 读出 3 帧", len(got) == 3, str(len(got)))

    png = make_samples()
    info = v.image_info(png)
    ok &= _ck("image_info 尺寸 800×600",
              info.get("width") == 800 and info.get("height") == 600, str(info))
    ok &= _ck("image_info 格式与字节数",
              info.get("format") == "PNG" and info.get("size", 0) > 0,
              f"{info.get('format')} {info.get('size')}")
    ok &= _ck("image_info 记录帧数", info.get("frames") == 1, str(info.get("frames")))

    arr = np.asarray(Image.open(png).convert("RGB"))
    hist = v.histogram(arr)
    ok &= _ck("直方图四通道各 256 桶",
              all(len(hist.get(k) or []) == 256 for k in ("r", "g", "b", "luma")),
              str({k: len(hist.get(k) or []) for k in ("r", "g", "b", "luma")}))
    ok &= _ck("Luma 总和 = 像素数", sum(hist["luma"]) == 800 * 600,
              str(sum(hist["luma"])))

    qimg = v.to_qimage(Image.open(png).convert("RGB"))
    ok &= _ck("to_qimage 尺寸一致", (qimg.width(), qimg.height()) == (800, 600),
              f"{qimg.width()}x{qimg.height()}")

    gray = v.to_qimage(Image.new("L", (10, 8), 7))
    ok &= _ck("灰度图也能转 QImage", (gray.width(), gray.height()) == (10, 8),
              f"{gray.width()}x{gray.height()}")
    return ok


def test_presets():
    """平台预设数据合法性（W14 五）：validate 无错、参数字段齐全、未知 key 抛错。"""
    import presets
    ok = True
    errs = presets.validate()
    ok &= _ck("presets.validate() 无错误", errs == [], "; ".join(errs[:3]))
    p = presets.params_for("amazon_main_2000")
    ok &= _ck("amazon_main_2000 参数齐全",
              all(k in p for k in ("format", "width", "height", "max_bytes",
                                   "min_edge", "white_bg", "fit_needed")),
              str(sorted(p)))
    ok &= _ck("amazon_main_2000 尺寸 2000×2000 / 10MB / 白底",
              p["width"] == 2000 and p["height"] == 2000
              and p["max_bytes"] == 10 * 1000 * 1000 and p["white_bg"] is True)
    ok &= _ck("有尺寸的预设 fit_needed=True", p["fit_needed"] is True)
    g = presets.params_for("generic")
    ok &= _ck("generic 预设零参数不误标",
              g["fit_needed"] is False and g["max_bytes"] == 0)
    try:
        presets.get("no_such_preset")
        ok &= _ck("未知 key 抛 PresetError", False)
    except presets.PresetError:
        ok &= _ck("未知 key 抛 PresetError", True)
    gr = presets.grouped()
    ok &= _ck("分组含 通用/亚马逊/抖店/自定义",
              all(x in gr for x in ("通用", "亚马逊", "抖店", "自定义")),
              str(list(gr)))
    ok &= _ck("亚马逊组含 2 条", len(gr.get("亚马逊", [])) == 2, str(gr.get("亚马逊")))
    ok &= _ck("抖店组含 4 条", len(gr.get("抖店", [])) == 4, str(gr.get("抖店")))
    # 逐条独立断言：尺寸非负、字节 ≤100MB、白底不与格式冲突
    for key in presets.keys():
        q = presets.params_for(key)
        ok &= _ck(f"{key} 尺寸/字节合理",
                  q["width"] >= 0 and q["height"] >= 0
                  and 0 <= q["max_bytes"] <= 100 * 1024 * 1024,
                  f'{q["width"]}×{q["height"]} {q["max_bytes"]}')
        if q["white_bg"]:
            ok &= _ck(f"{key} 白底与格式不冲突",
                      q["format"] in presets.WHITE_OK_FORMATS, q["format"])
    assert ok


def test_w210_ecommerce_presets():
    """W207/W209/W210/W218 电商预设 16 条 + 默认不放大红线（纯函数级）。"""
    import presets
    import fit
    ok = True
    gr = presets.grouped()
    order = presets.GROUP_ORDER
    ok &= _ck("GROUP_ORDER 新平台顺序",
              order == ["通用", "亚马逊", "淘宝", "天猫", "京东", "拼多多",
                        "快手小店", "小红书", "抖店", "自定义"], str(order))
    ok &= _ck("淘宝组顺序：合规底线在前、高清建议在后",
              gr.get("淘宝", []) == ["taobao_sq_800", "taobao_34_750x1000",
                                     "taobao_sq_1440", "taobao_34_1440x1920"],
              str(gr.get("淘宝")))
    expect = {"淘宝": 4, "天猫": 1, "京东": 2, "拼多多": 5,
              "快手小店": 2, "小红书": 2}
    for g, n in expect.items():
        ok &= _ck(f"{g} 组 {n} 条", len(gr.get(g, [])) == n, str(gr.get(g)))
    new_total = sum(len(gr.get(g, [])) for g in expect)
    ok &= _ck("新增预设合计 16 条", new_total == 16, str(new_total))
    ok &= _ck("既有组保留（亚马逊2/抖店4/通用1）",
              len(gr.get("亚马逊", [])) == 2 and len(gr.get("抖店", [])) == 4
              and len(gr.get("通用", [])) == 1,
              f'亚马逊{len(gr.get("亚马逊", []))} 抖店{len(gr.get("抖店", []))} 通用{len(gr.get("通用", []))}')
    # 逐条：出处 URL + updated + 抖店补 tip
    for key in presets.keys():
        p = presets.get(key)
        if p["platform"] == "通用":
            continue
        if p["platform"] in expect:
            ok &= _ck(f"{key} 带 source/updated",
                      (p["source"] or "").startswith("http")
                      and p["updated"] == "2026-12-22",
                      f'{p["source"]} {p["updated"]}')
            ok &= _ck(f"{key} 说明含不放大语义",
                      "不放大" in (p["tip"] or ""), p["tip"])
    dd = presets.get("doudian_sq_1500")
    ok &= _ck("抖店 1:1 主图 tips 补信息流/实物正面图",
              "800" in dd["tip"] and "实物正面图" in dd["tip"], dd["tip"])
    # 关键尺寸抽检
    checks = {
        "taobao_sq_800": (800, 800, "1:1"),
        "taobao_sq_1440": (1440, 1440, "1:1"),
        "taobao_34_750x1000": (750, 1000, "3:4"),
        "taobao_34_1440x1920": (1440, 1920, "3:4"),
        "tmall_main_800": (800, 800, "1:1"),
        "jd_main_800": (800, 800, "1:1"),
        "jd_main_1000": (1000, 1000, "1:1"),
        "pdd_main_800": (800, 800, "1:1"),
        "pdd_sq_1440": (1440, 1440, "1:1"),
        "pdd_34_750x1000": (750, 1000, "3:4"),
        "pdd_white_480": (480, 480, "1:1"),
        "pdd_act_750x352": (750, 352, "750:352"),
        "ks_sq_800": (800, 800, "1:1"),
        "ks_34_750x1000": (750, 1000, "3:4"),
        "xhs_sq_800": (800, 800, "1:1"),
        "xhs_34_750x1000": (750, 1000, "3:4"),
    }
    for k, (w, h, r) in checks.items():
        p = presets.get(k)
        ok &= _ck(f"{k} 尺寸/比例",
                  (p["width"], p["height"], p["ratio"]) == (w, h, r),
                  f'{p["width"]}×{p["height"]} {p["ratio"]}')
    ok &= _ck("拼多多白底 480 严格档 white_bg=True",
              presets.get("pdd_white_480")["white_bg"] is True)
    ok &= _ck("拼多多方图 tip 注明用户原文 16:16",
              "16:16" in presets.get("pdd_sq_1440")["tip"])
    # 硬/建议：合规底线 hard=True，高清/推荐 hard=False
    ok &= _ck("淘宝 1:1 合规 800 为硬门槛",
              presets.get("taobao_sq_800")["hard"].get("min_edge") is True)
    ok &= _ck("淘宝 1:1 建议 1440 非硬",
              presets.get("taobao_sq_1440")["hard"].get("min_edge") is False)
    ok &= _ck("京东推荐 1000 非硬",
              presets.get("jd_main_1000")["hard"].get("min_edge") is False)
    # 默认不放大不拉伸红线：800×800 源图跑 1440/1920 高清预设 → 不放大
    for k in ("taobao_sq_1440", "taobao_34_1440x1920", "jd_main_1000",
              "pdd_sq_1440"):
        p = presets.get(k)
        w, h, enlarged = fit.clamp_no_upscale(800, 800, p["width"], p["height"])
        ok &= _ck(f"800 源图 × {k} → 不放大（输出仍 800×800）",
                  enlarged is True and (w, h) == (800, 800),
                  f"{w}×{h} enlarged={enlarged}")
    for k in ("taobao_sq_800", "tmall_main_800", "jd_main_800", "pdd_main_800",
              "ks_sq_800", "xhs_sq_800"):
        p = presets.get(k)
        w, h, enlarged = fit.clamp_no_upscale(800, 800, p["width"], p["height"])
        ok &= _ck(f"800 源图 × {k} → 原尺寸不标记放大",
                  enlarged is False and (w, h) == (800, 800),
                  f"{w}×{h} enlarged={enlarged}")
    assert ok


def test_w215_checker():
    """W215 主图体检（纯函数）：白底容差 / 最长边边界 / 比例 / 文字 / A 档时限。"""
    import checker
    from PIL import ImageDraw
    ok = True
    d = os.path.join(WORK, "w215")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)

    def _save(name, im):
        p = os.path.join(d, name)
        im.save(p)
        return p

    # 1) 纯白 PNG 1600×1600 → 白底 PASS / 最长边 PASS / 比例 PASS / 总 PASS
    p_white = _save("white_1600.png", Image.new("RGB", (1600, 1600), (255, 255, 255)))
    r = checker.check_image(p_white, ratio="1:1")
    ok &= _ck("纯白 1600×1600 → 总 PASS",
              r["verdict"] == "PASS" and r["white"]["status"] == "PASS"
              and r["long_edge"]["status"] == "PASS"
              and r["ratio"]["status"] == "PASS",
              f'{r["verdict"]} {r["icons"]}')
    ok &= _ck("白底占比 100%",
              abs(r["white"]["value"] - 1.0) < 1e-6, f'{r["white"]["value"]:.4f}')

    # 2) 透明 PNG 合白底（core._flatten 口径）：全透明 1600×1600 → 白底 PASS
    p_alpha = _save("alpha_1600.png",
                    Image.new("RGBA", (1600, 1600), (0, 0, 0, 0)))
    r = checker.check_image(p_alpha, ratio="1:1")
    ok &= _ck("透明底合白底 → 白底 PASS",
              r["white"]["status"] == "PASS" and r["white"]["value"] >= 0.98,
              f'{r["white"]["value"]:.4f}')

    # 3) 近白容差：通道值 248 且三通道一致 → 计入近白（≥248 且差≤3）
    p_248 = _save("near248_1600.png",
                  Image.new("RGB", (1600, 1600), (248, 248, 248)))
    r = checker.check_image(p_248, ratio="1:1")
    ok &= _ck("248 灰白（差 0）计入近白 → PASS",
              r["white"]["status"] == "PASS" and r["white"]["value"] >= 0.99,
              f'{r["white"]["value"]:.4f}')
    # 247 差 0 → 不计入近白 → FAIL
    p_247 = _save("near247_1600.png",
                  Image.new("RGB", (1600, 1600), (247, 247, 247)))
    r = checker.check_image(p_247, ratio="1:1")
    ok &= _ck("247 差 0 不计近白 → FAIL",
              r["white"]["status"] == "FAIL", f'{r["white"]["value"]:.4f}')
    # 通道差 4（255/251/251）→ 不计入近白 → FAIL
    p_diff = _save("diff4_1600.png",
                   Image.new("RGB", (1600, 1600), (255, 251, 251)))
    r = checker.check_image(p_diff, ratio="1:1")
    ok &= _ck("通道差 4 不计近白 → FAIL",
              r["white"]["status"] == "FAIL", f'{r["white"]["value"]:.4f}')
    # 通道差 3（255/252/252）→ 计入近白 → PASS
    p_diff3 = _save("diff3_1600.png",
                    Image.new("RGB", (1600, 1600), (255, 252, 252)))
    r = checker.check_image(p_diff3, ratio="1:1")
    ok &= _ck("通道差 3 计入近白 → PASS",
              r["white"]["status"] == "PASS", f'{r["white"]["value"]:.4f}')

    # 4) JPEG 噪声白底：近白噪声（252-255）+ 真实 JPEG 编解码 → 白底仍 PASS
    rng = np.random.default_rng(215)
    noise = rng.integers(0, 4, (1600, 1600, 1), dtype=np.uint8)
    arr = np.clip(255 - noise, 0, 255).astype(np.uint8)
    arr = np.repeat(arr, 3, axis=2)
    p_jpg = os.path.join(d, "noisy_white.jpg")
    Image.fromarray(arr, "RGB").save(p_jpg, quality=85)
    r = checker.check_image(p_jpg, ratio="1:1")
    ok &= _ck("JPEG 噪声白底 → 白底 PASS",
              r["white"]["status"] == "PASS" and r["white"]["value"] >= 0.98,
              f'{r["white"]["value"]:.4f}')

    # 5) 白底占比三带：<95 FAIL / 95-98 WARN / ≥98 PASS（512 代理不缩放）
    for name, rows, exp in (("band_97", 1, "WARN"), ("band_90", 20, "FAIL")):
        im = Image.new("RGB", (512, 512), (255, 255, 255))
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 511, rows - 1], fill=(0, 0, 0))
        p = _save(name + ".png", im)
        r = checker.check_image(p, ratio="1:1")
        ok &= _ck(f"白底带 {exp}",
                  r["white"]["status"] == exp,
                  f'{r["white"]["value"]:.3f} {r["white"]["status"]}')

    # 6) 最长边边界：999/1000/1599/1600 + 超上限 10000
    for side, exp in ((999, "FAIL"), (1000, "WARN"), (1599, "WARN"),
                      (1600, "PASS")):
        le = checker.check_long_edge(side, side)
        ok &= _ck(f"最长边 {side} → {exp}", le["status"] == exp, le["status"])
    le = checker.check_long_edge(10001, 10001)
    ok &= _ck("最长边 10001 > 10000 → WARN", le["status"] == "WARN", le["status"])
    # 可配阈值（presets min_edge）：800 分档
    le = checker.check_long_edge(800, 800, min_edge=800, best_edge=1000)
    ok &= _ck("阈值可配：800 对 min 800/best 1000 → WARN",
              le["status"] == "WARN", le["status"])
    le = checker.check_long_edge(999, 999, min_edge=1000, best_edge=1600)
    ok &= _ck("最长边 999 图 → FAIL",
              le["status"] == "FAIL", le["status"])

    # 7) 比例 1:1 与 3:4（±1% 容差）
    p_34 = _save("white_1080x1440.png",
                 Image.new("RGB", (1080, 1440), (255, 255, 255)))
    r = checker.check_image(p_34, ratio="3:4")
    ok &= _ck("1080×1440 对 3:4 → PASS", r["ratio"]["status"] == "PASS",
              r["ratio"]["reason"])
    r = checker.check_image(p_34, ratio="1:1")
    ok &= _ck("1080×1440 对 1:1 → FAIL", r["ratio"]["status"] == "FAIL",
              r["ratio"]["reason"])
    r = checker.check_image(p_34, require_white=False)
    ok &= _ck("require_white=False → 不做白底项", r["white"] is None)

    # 8) 文字检出（B 档，mock OCR 不拉引擎）：有字 WARN / 无字 PASS / 失败 WARN
    p_txt = _save("text_1600.png", Image.new("RGB", (1600, 1600), (255, 255, 255)))

    def _fake_ocr(path):
        return [([[100, 100], [600, 100], [600, 300], [100, 300]],
                 "SALE", 0.92)]

    tr = checker.check_text(p_txt, ocr=_fake_ocr)
    ok &= _ck("带字 → WARN 且值=1", tr["status"] == "WARN" and tr["value"] == 1,
              f'{tr["status"]} {tr["value"]}')
    tr = checker.check_text(p_txt, ocr=lambda p: [])
    ok &= _ck("不带字 → PASS 且值=0", tr["status"] == "PASS" and tr["value"] == 0,
              f'{tr["status"]} {tr["value"]}')
    tr = checker.check_text(
        p_txt, ocr=lambda p: [([[100, 100], [110, 100], [110, 110], [100, 110]],
                               "tiny", 0.9)])
    ok &= _ck("文字框面积 <0.1% → 忽略", tr["status"] == "PASS",
              f'{tr["status"]} {tr["value"]}')
    tr = checker.check_text(
        p_txt, ocr=lambda p: [([[100, 100], [600, 100], [600, 300], [100, 300]],
                               "low", 0.2)])
    ok &= _ck("置信度 <0.5 → 忽略", tr["status"] == "PASS",
              f'{tr["status"]} {tr["value"]}')

    def _boom(p):
        raise RuntimeError("engine fail")

    tr = checker.check_text(p_txt, ocr=_boom)
    ok &= _ck("OCR 异常 → WARN 只报不炸",
              tr["status"] == "WARN" and "文字检出失败" in tr["reason"],
              tr["reason"])

    r = checker.check_image(p_txt, ratio="1:1", with_text=True, ocr=_fake_ocr)
    ok &= _ck("check_image with_text 合并 verdict=WARN",
              r["verdict"] == "WARN" and r["text"]["value"] == 1,
              r["verdict"])

    # 9) 合并/图标/结果平铺字段
    ok &= _ck("merge_verdicts：FAIL 优先",
              checker.merge_verdicts(["PASS", "WARN", "FAIL"]) == "FAIL"
              and checker.merge_verdicts(["PASS", "WARN"]) == "WARN"
              and checker.merge_verdicts(["PASS"]) == "PASS")
    ok &= _ck("icon：✓/⚠/✗", checker.icon("PASS") == "✓"
              and checker.icon("WARN") == "⚠" and checker.icon("FAIL") == "✗")
    rr = checker.report_row(checker.check_image(p_txt, ratio="1:1"))
    ok &= _ck("report_row 字段齐（最长边/比例/白底/占比/文字数）",
              rr["long_edge"] == 1600 and rr["long_edge_status"] == "PASS"
              and rr["ratio_status"] == "PASS" and rr["white_status"] == "PASS"
              and rr["white_share"].endswith("%") and rr["text_count"] == "",
              str(rr))
    rr = checker.report_row(checker.check_image(p_txt, ratio="1:1",
                                                with_text=True, ocr=_fake_ocr))
    ok &= _ck("report_row with_text → text_count=1", rr["text_count"] == 1,
              str(rr["text_count"]))

    # 9b) B 档单张时限 ≤7s（真实 RapidOCR 引擎；先热身加载引擎不计时）
    try:
        checker.check_text(p_txt)          # 热身：加载引擎
        t0_b = time.time()
        tr_b = checker.check_text(p_txt)
        dt_b = time.time() - t0_b
        ok &= _ck("B 档单张 ≤7s（真实 RapidOCR，无字 1600 图）",
                  dt_b <= 7.0
                  and "失败" not in (tr_b.get("reason") or ""),
                  f"{dt_b:.2f}s {tr_b.get('status')} {tr_b.get('reason')}")
        print(f"  [W215] B档单张耗时 {dt_b:.2f}s（{tr_b.get('status')}）")
    except Exception as _bexc:  # noqa: BLE001
        ok &= _ck("B 档单张 ≤7s（真实 RapidOCR，无字 1600 图）", False,
                  f"异常 {type(_bexc).__name__}: {_bexc}")

    # 10) A 档 1000 张时限 ≤5 分钟
    big = os.path.join(d, "big1000")
    os.makedirs(big, exist_ok=True)
    base = Image.new("RGB", (640, 640), (255, 255, 255))
    for i in range(1000):
        base.save(os.path.join(big, f"p{i:04d}.jpg"), quality=60)
    t0 = time.time()
    bad = 0
    for i in range(1000):
        res = checker.check_image(os.path.join(big, f"p{i:04d}.jpg"),
                                  ratio="1:1")
        if res["white"]["status"] != "PASS" \
                or res["long_edge"]["value"] != 640 \
                or res["ratio"]["status"] != "PASS":
            bad += 1
    el = time.time() - t0
    ok &= _ck("A 档 1000 张 ≤5 分钟且结果一致",
              el <= 300.0 and bad == 0, f"{el:.1f}s bad={bad}")
    print(f"  [W215] A档 1000 张耗时 {el:.1f}s（{el / 1000 * 1000:.2f}ms/张）")
    assert ok


def test_fit_modes():
    """比例适配（W14 五）：三模式输出尺寸断言、等比、绝不非等比拉伸。"""
    from PIL import Image
    import fit
    ok = True
    sw, sh, tw, th = 400, 300, 300, 400          # 4:3 源 → 3:4 目标
    ok &= _ck("needs_fit 比例不同=True", fit.needs_fit(sw, sh, tw, th))
    ok &= _ck("needs_fit 比例相同=False", not fit.needs_fit(400, 300, 800, 600))
    # fit_size 与 apply_fit 的几何必须一致（同一套函数）
    for mode in ("edge", "blur", "crop"):
        w, h = fit.fit_size(sw, sh, tw, th, mode)
        ok &= _ck(f"fit_size[{mode}] 输出为正", w > 0 and h > 0, f"{w}×{h}")
        if mode in ("edge", "blur"):
            # 容纳画布：≥ 目标、只增不减、与目标等比
            ok &= _ck(f"fit_size[{mode}] 容纳≥目标且等比",
                      w >= tw and h >= th and fit.ratio_close(w, h, tw, th),
                      f"{w}×{h} vs {tw}×{th}")
        else:
            # 裁切：≤ 源、与目标等比
            ok &= _ck(f"fit_size[{mode}] 裁切≤源且等比",
                      w <= sw and h <= sh and fit.ratio_close(w, h, tw, th),
                      f"{w}×{h} vs {sw}×{sh}")
    im = Image.new("RGB", (sw, sh), (120, 60, 30))
    for mode in ("edge", "blur", "crop"):
        out = fit.apply_fit(mode, im, tw, th)
        ok &= _ck(f"apply_fit[{mode}] 产出等比",
                  fit.ratio_close(out.width, out.height, tw, th),
                  f"{out.width}×{out.height}")
        ok &= _ck(f"apply_fit[{mode}] 几何与 fit_size 一致",
                  (out.width, out.height) == fit.fit_size(sw, sh, tw, th, mode),
                  f"{out.size} vs {fit.fit_size(sw, sh, tw, th, mode)}")
    # 比例相同且目标不超源 → 原样返回；未知模式 → 原样返回（绝不走拉伸）
    ok &= _ck("同比例不超源原样返回",
              fit.apply_fit("edge", im, 200, 150).size == im.size)
    # 【W50·F8 改口径】同比例但目标超过源图 → 补边画布到目标，主体保持
    # 自然像素尺寸（旧口径「原样返回」会让引擎整体放大主体，400→800 实测
    # 主体 180→360，违反「绝不放大」——显式放大唯一通道是 N3 弹窗）。
    ok &= _ck("同比例放大走补边（不放大主体）",
              fit.apply_fit("edge", im, 800, 600).size == (800, 600))
    ok &= _ck("未知模式原样返回", fit.apply_fit("stretch", im, tw, th).size == im.size)
    assert ok


def test_no_upscale():
    """只缩不放（W14 五）：clamp_no_upscale 拦截断言。"""
    import fit
    ok = True
    # ① 目标两边都小 → 缩，不放大
    ok &= _ck("① 两边都小 → 缩",
              fit.clamp_no_upscale(1000, 800, 500, 400) == (500, 400, False))
    # ② 目标两边都大 → 拦住，返回源尺寸 + enlarged=True
    ok &= _ck("② 两边都大 → 拦",
              fit.clamp_no_upscale(1000, 800, 2000, 1600) == (1000, 800, True))
    # ③ 一边大一边小 → 也拦（任一边超过即视为放大）
    ok &= _ck("③ 一边大 → 拦",
              fit.clamp_no_upscale(1000, 800, 2000, 600) == (1000, 800, True))
    # ④ 目标恰等于源 → 不放大
    ok &= _ck("④ 相等 → 原尺寸",
              fit.clamp_no_upscale(1000, 800, 1000, 800) == (1000, 800, False))
    # ⑤ 目标非法（0 或负）→ 不放大，原尺寸
    ok &= _ck("⑤ 目标 0 → 不放大",
              fit.clamp_no_upscale(1000, 800, 0, 400) == (1000, 800, False))
    ok &= _ck("⑤b 目标负 → 不放大",
              fit.clamp_no_upscale(1000, 800, -5, -5) == (1000, 800, False))
    # ⑥ 小源图对大目标（典型：600×400 图给 1500×1500 平台）
    ok &= _ck("⑥ 小图大目标 → 拦",
              fit.clamp_no_upscale(600, 400, 1500, 1500) == (600, 400, True))
    assert ok


def test_batch_queue():
    """批量队列容错（W14 五）：领取/暂停/重试三处置/守卫/导出路径。"""
    import os
    import tempfile
    import batch_queue as bq
    ok = True
    # 领取与暂停
    q = bq.BatchQueue(max_attempts=2, retry_enabled=True)
    t = q.add(bq.Task(1, "a.png", dst="out\\a.jpg"))
    got = q.claim_next(set())
    ok &= _ck("claim_next 领到唯一等待任务", got is t and t.attempts == 1,
              f"attempts={t.attempts}")
    ok &= _ck("在跑的任务不被重复领取", q.claim_next({1}) is None)
    q.pause()
    q.add(bq.Task(2, "b.png"))
    ok &= _ck("暂停时 claim_next 返回 None", q.claim_next(set()) is None)
    q.resume()
    t2 = q.claim_next(set())
    ok &= _ck("恢复后可继续领取", t2 is not None and t2.row == 2, str(t2))
    # mark_done：完成 + 累计耗时 + 进度满 + dst 覆盖
    q.mark_done(t, dst="out\\a_final.jpg", elapsed=1.5)
    ok &= _ck("mark_done 状态/进度/耗时/落盘",
              t.state == bq.DONE and t.progress == 100.0 and t.elapsed == 1.5
              and t.dst == "out\\a_final.jpg")
    # mark_failed 三处置：retried → failed
    d1 = q.mark_failed(t2, "磁盘写不进去")
    ok &= _ck("首次失败且有额度 → retried",
              d1 == "retried" and t2.state == bq.WAITING, f"{d1}/{t2.state}")
    ok &= _ck("回等待中可再领", q.claim_next(set()) is t2 and t2.attempts == 2,
              f"attempts={t2.attempts}")
    d2 = q.mark_failed(t2, "磁盘写不进去")
    ok &= _ck("额度用尽 → failed", d2 == "failed" and t2.state == bq.FAILED, d2)
    # 损坏源 → skipped（不重试，哪怕还有额度）
    t3 = q.add(bq.Task(3, "bad.png"))
    q.claim_next(set())
    d3 = q.mark_failed(t3, "cannot identify image file")
    ok &= _ck("损坏源 → skipped", d3 == "skipped" and t3.state == bq.SKIPPED, d3)
    # retry_enabled=False → 一次即 failed
    q2 = bq.BatchQueue(max_attempts=3, retry_enabled=False)
    t4 = q2.add(bq.Task(4, "c.png"))
    q2.claim_next(set())
    ok &= _ck("关闭重试 → 首败即 failed",
              q2.mark_failed(t4, "临时错误") == "failed" and t4.state == bq.FAILED)
    # 【W69 A2】输出路径与源相同 → core 自动改名，绝不覆盖原图（overwrite=True 也拦）
    # 场景用 .jpg 源 + target=jpeg：生产里 dst 扩展名恒等于 target（app 拼
    # 路径带 format_ext），这正是「输出到原目录 + 覆盖同名 + 照片转 jpg」的
    # 经典撞法；改名保留 dst 扩展名 → same_converted.jpg。
    with tempfile.TemporaryDirectory() as td:
        s2 = os.path.join(td, "same.jpg")
        Image.new("RGB", (64, 48), (10, 20, 30)).save(s2, quality=90)
        with open(s2, "rb") as f:
            before = f.read()
        res = core.run_job(core.JobSpec(src=s2, dst=s2, target="jpeg", quality=90))
        auto = os.path.join(td, "same_converted.jpg")
        ok &= _ck("输出与源同路径 → 自动改名 _converted",
                  res.ok and os.path.exists(auto) and "改名" in (res.message or ""),
                  res.message)
        # 改名产物扩展名 == target 扩展名，且能正常解码（W73 批复补充）
        try:
            with Image.open(auto) as im:
                im.load()
                dec_ok = im.format == "JPEG" and im.size == (64, 48)
        except Exception:
            dec_ok = False
        ok &= _ck("改名产物扩展名==target 且可解码",
                  os.path.splitext(auto)[1] == ".jpg" and dec_ok, auto)
        with open(s2, "rb") as f:
            after = f.read()
        ok &= _ck("原图原封未动", before == after)
        # overwrite=True 也拦：原图任何时候都不许被写
        res2 = core.run_job(core.JobSpec(src=s2, dst=s2, target="jpeg",
                                         quality=90, overwrite=True))
        with open(s2, "rb") as f:
            after2 = f.read()
        ok &= _ck("overwrite=True 也拦（仍改名不覆盖）",
                  res2.ok and "改名" in (res2.message or "") and before == after2,
                  res2.message)
        auto2 = os.path.join(td, "same_converted_2.jpg")
        try:
            with Image.open(auto2) as im:
                im.load()
                dec2_ok = im.format == "JPEG"
        except Exception:
            dec2_ok = False
        ok &= _ck("overwrite 场景改名产物扩展名==target 且可解码",
                  os.path.exists(auto2) and dec2_ok, auto2)
    assert ok


def test_w2_alpha_detect():
    """W2 ③：默认目标格式的透明通道判定（app._src_has_alpha，纯函数层）。

    8 例：RGBA/调色板透明→PNG 路线；RGB/无透明调色板/JPEG→JPEG 路线；
    坏路径与非图片一律按无透明处理（保守走 JPEG，不炸）。
    """
    import tempfile
    from PIL import Image
    from app import _src_has_alpha

    d = tempfile.mkdtemp(prefix="w2alpha_")
    rgba = os.path.join(d, "rgba.png")
    Image.new("RGBA", (16, 16), (255, 0, 0, 128)).save(rgba)
    rgb_png = os.path.join(d, "rgb.png")
    Image.new("RGB", (16, 16), (10, 20, 30)).save(rgb_png)
    jpg = os.path.join(d, "rgb.jpg")
    Image.new("RGB", (16, 16), (10, 20, 30)).save(jpg, quality=90)
    pal = os.path.join(d, "pal.png")
    Image.new("P", (16, 16)).save(pal)
    pal_t = os.path.join(d, "pal_t.png")
    Image.new("P", (16, 16)).save(pal_t, transparency=0)
    webp = os.path.join(d, "a.webp")
    Image.new("RGBA", (16, 16), (0, 255, 0, 64)).save(webp)
    txt = os.path.join(d, "note.txt")
    with open(txt, "w", encoding="utf-8") as f:
        f.write("not an image")

    cases = [
        ("RGBA PNG → 有透明", rgba, True),
        ("RGB PNG → 无透明", rgb_png, False),
        ("JPEG → 无透明", jpg, False),
        ("调色板 PNG（无 transparency）→ 无透明", pal, False),
        ("调色板 PNG（带 transparency）→ 有透明", pal_t, True),
        ("RGBA WebP → 有透明", webp, True),
        ("不存在的路径 → 无透明", os.path.join(d, "gone.png"), False),
        ("非图片文件 → 无透明", txt, False),
    ]
    for name, path, want in cases:
        got = _src_has_alpha(path)
        assert got is want, f"{name}：期望 {want}，实际 {got}"
        print(f"  ok   {name}")


def test_w66_probe_fallback():
    """W66：探测临时目录回退链（输出目录被按进程拦截时不再打死任务）。"""
    print("\n--- W66：探测临时目录回退链 ---")
    import tempfile
    out_dir = os.path.join(WORK, "w66_out")
    os.makedirs(out_dir, exist_ok=True)
    real_mkdtemp = tempfile.mkdtemp

    # 1) 首选（输出目录）第一次被拒 → 自动回退到 LOCALAPPDATA\Nkart\tmp
    calls = []

    def flaky(prefix=None, dir=None, **kw):
        calls.append(dir)
        if len(calls) == 1:
            raise PermissionError(13, "拒绝访问", dir)
        return real_mkdtemp(prefix=prefix, dir=dir, **kw)

    tempfile.mkdtemp = flaky
    try:
        d1 = core.make_probe_dir(out_dir)
    finally:
        tempfile.mkdtemp = real_mkdtemp
    assert os.path.isdir(d1), f"回退目录应存在：{d1}"
    assert not os.path.normcase(d1).startswith(os.path.normcase(out_dir)), \
        f"回退位不应还在输出目录：{d1}"
    fb_root = os.path.normcase(os.path.join(
        os.environ.get("LOCALAPPDATA") or tempfile.gettempdir(),
        "Qingshi", "tmp"))
    assert os.path.normcase(d1).startswith(fb_root), \
        f"回退位应是 %LOCALAPPDATA%\\Qingshi\\tmp：{d1}"
    print(f"  首选被拒 → 回退 {d1} OK")
    shutil.rmtree(d1, ignore_errors=True)

    # 2) 全链失败 → RuntimeError，文案写清每个目录 + 建议
    def deny_all(prefix=None, dir=None, **kw):
        raise PermissionError(13, "拒绝访问", dir)

    tempfile.mkdtemp = deny_all
    msg = ""
    raised = False
    try:
        core.make_probe_dir(out_dir)
    except RuntimeError as exc:
        raised = True
        msg = str(exc)
    finally:
        tempfile.mkdtemp = real_mkdtemp
    assert raised, "全链失败应 raise RuntimeError"
    assert out_dir in msg, f"报错应含首选输出目录：{msg}"
    assert "Qingshi" in msg, f"报错应含回退目录：{msg}"
    assert os.path.normcase(tempfile.gettempdir()) in os.path.normcase(msg), \
        f"报错应含系统 TEMP：{msg}"
    assert "高级模式" in msg and "安全软件" in msg, \
        f"报错应含处置建议：{msg}"
    print("  全链失败报错文案 OK")

    # 3) 真实转换走回退链：探测目录建在回退位，目标体积跑通，finally 整目录回收
    src = make_samples()
    cap = core.probe()
    target = "jxl" if cap.formats.get("jxl") else "jpeg"
    dst = os.path.join(out_dir, f"w66_fallback.{target}")
    created = []

    def flaky2(prefix=None, dir=None, **kw):
        if os.path.normcase(str(dir)) == os.path.normcase(out_dir):
            raise PermissionError(13, "拒绝访问", dir)
        p = real_mkdtemp(prefix=prefix, dir=dir, **kw)
        created.append(p)
        return p

    job = core.JobSpec(src=src, dst=dst, target=target,
                       target_bytes=150_000)
    tempfile.mkdtemp = flaky2
    try:
        r = core.run_job(job)
    finally:
        tempfile.mkdtemp = real_mkdtemp
    assert r.ok, f"回退位真实转换应成功：{r.message}"
    assert r.dst_size <= 150_000, f"产物应 ≤ 目标：{r.dst_size}B"
    leftover = [p for p in created if os.path.isdir(p)]
    assert not leftover, f"finally 应回收探测目录：{leftover}"
    assert created, "应确实走过回退位建目录"
    print(f"  回退位 {target} 目标体积转换 + finally 回收 OK"
          f"（{human(r.dst_size)}）")


def test_cli_paths():
    """W98 命令行路径解析（纯函数）：Qt 干扰参数过滤 / 不存在与非图片友好
    归类 / 含空格中文路径 / 保序去重 / 目录放行 / 引号残留归一。"""
    print("\n--- W98：命令行打开文件解析（纯函数） ---")
    import tempfile
    from app import parse_cli_paths
    ok = True
    d = tempfile.mkdtemp(prefix="w98_cli_")
    f1 = os.path.join(d, "a b 中文.png")       # 含空格 + 中文
    f2 = os.path.join(d, "c.jpg")
    tx = os.path.join(d, "note.txt")
    for p in (f1, f2, tx):
        with open(p, "wb") as fh:
            fh.write(b"x")
    miss = os.path.join(d, "gone.png")
    args = ["-platform", "offscreen", "-style", "fusion",
            f1, tx, miss, f2, f1, ""]
    paths, skipped = parse_cli_paths(args)
    ok &= _ck("W98 保序去重只留图片文件", paths == [f1, f2], str(paths))
    ok &= _ck("W98 非图片扩展归入 skipped",
              (tx, "不是支持的图片格式") in skipped, str(skipped))
    ok &= _ck("W98 不存在路径归入 skipped",
              (miss, "不存在") in skipped, str(skipped))
    ok &= _ck("W98 Qt 开关及其取值静默忽略（不进提示）",
              not any(a in ("offscreen", "fusion", "-platform", "-style")
                      for a, _ in skipped), str(skipped))
    p_q, s_q = parse_cli_paths([f'"{f1}"'])    # 个别 shell 传引号残留
    ok &= _ck("W98 引号包路径可解析", p_q == [f1] and not s_q, f"{p_q} {s_q}")
    p_d, s_d = parse_cli_paths([d])            # 目录放行，收集交给 add_paths
    ok &= _ck("W98 目录参数放行", p_d == [d] and not s_d, f"{p_d} {s_d}")
    try:
        parse_cli_paths([None, "", "   "])
        ok &= _ck("W98 空/None 参数不抛异常", True)
    except Exception as exc:                    # noqa: BLE001
        ok &= _ck("W98 空/None 参数不抛异常", False, str(exc))
    assert ok


def test_w100_lock_ratio():
    """W100：锁比例联动取整 / 原图与输出尺寸文案（纯函数）。"""
    from app import linked_dim, src_size_text, out_size_text
    ok = True
    # 改宽 → 算高：1200×900 源，宽 640 → 高 480（4:3 精确）
    ok &= _ck("W100 宽→高 4:3",
              linked_dim("width", 640, 1200, 900) == 480)
    # 改高 → 算宽：900×1200 竖图，高 300 → 宽 225
    ok &= _ck("W100 高→宽 3:4",
              linked_dim("height", 300, 900, 1200) == 225)
    # 四舍五入：1000×3 源改宽 100 → 高 0.3 → 取 1（≥1 兜底）
    ok &= _ck("W100 舍入且 ≥1",
              linked_dim("width", 100, 1000, 3) == 1)
    # 1001×500，宽 100 → 高 49.95 → 50
    ok &= _ck("W100 四舍五入到 50",
              linked_dim("width", 100, 1001, 500) == 50)
    # 非法输入返回 0（保持现状，不联动）
    ok &= _ck("W100 非法输入返回 0",
              linked_dim("width", 0, 100, 100) == 0
              and linked_dim("height", 50, 0, 100) == 0
              and linked_dim("width", 50, -1, 100) == 0)
    # 原图尺寸文案
    ok &= _ck("W100 无图文案", src_size_text(None) == "原图 —")
    ok &= _ck("W100 单图文案", src_size_text((4000, 3000)) == "原图 4000 × 3000")
    ok &= _ck("W100 多图差异文案",
              src_size_text((4000, 3000), 2) == "原图 4000 × 3000（另有 2 张不同尺寸）")
    # 输出尺寸文案
    ok &= _ck("W100 输出两值", out_size_text(640, 480) == "输出 640 × 480")
    ok &= _ck("W100 输出宽指定", out_size_text(640, 0) == "输出 宽 640（高 自动）")
    ok &= _ck("W100 输出高指定", out_size_text(0, 480) == "输出 高 480（宽 自动）")
    ok &= _ck("W100 输出自动", out_size_text(0, 0) == "输出 自动")
    assert ok


def test_version_name():
    """W103⑤⑥⑦ + W148②/W164：版本 1.4.1 + 用户可见名「轻识图片批量处理器」。"""
    import app
    import brand
    ok = True
    ok &= _ck("W103⑤ APP_VERSION = 1.4.1",
              app.APP_VERSION == "1.4.1", app.APP_VERSION)
    ok &= _ck("W164 APP_NAME = 轻识图片批量处理器（brand.PRODUCT_NAME 单一来源）",
              app.APP_NAME == "轻识图片批量处理器"
              and app.APP_NAME == brand.PRODUCT_NAME, app.APP_NAME)
    ok &= _ck("W164 文件头注释已改名",
              "Nkart 图像编辑器" not in (app.__doc__ or "")
              and "轻识图片批量处理器" in (app.__doc__ or "")
              and "NKart Image" not in (app.__doc__ or ""),
              (app.__doc__ or "")[:60])
    ok &= _ck("W148② brand 常量齐全",
              brand.VERSION == "1.4.1" and brand.EMAIL
              and brand.URL.startswith("https://"), brand.VERSION)
    assert ok


def test_w121_failure_helpers():
    """W121 B1/B2：失败日志与写入被拒提示（纯函数层）。"""
    import app
    ok = True
    # B2：写入被拒判定
    ok &= _ck("W121 PermissionError 判定",
              app._is_write_denied(PermissionError(5, "Access is denied")))
    ok &= _ck("W121 winerror5 判定",
              app._is_write_denied(OSError(5, "Access is denied")))
    ok &= _ck("W121 拒绝访问文案判定",
              app._is_write_denied(RuntimeError("拒绝访问")))
    ok &= _ck("W121 非写拒不误判",
              not app._is_write_denied(ValueError("bad value")))
    # B2：阶段判定（filename2 → 重命名；.part → 临时；默认 → 目标）
    e1 = OSError(13, "denied")
    e1.filename2 = "C:/out/x.jpg"
    ok &= _ck("W121 阶段=重命名", app._denied_stage(e1)[0] == "重命名",
              app._denied_stage(e1))
    e2 = OSError(13, "denied")
    e2.filename = "C:/tmp/x.jpg.part"
    ok &= _ck("W121 阶段=临时", app._denied_stage(e2)[0] == "临时",
              app._denied_stage(e2))
    e3 = PermissionError(13, "denied")
    e3.filename = "C:/out/x.jpg"
    ok &= _ck("W121 阶段=目标", app._denied_stage(e3)[0] == "目标",
              app._denied_stage(e3))
    # B2：提示含可操作文案 + 阶段 + 路径 + 原始错误
    hint = app._write_denied_hint(PermissionError(13, "denied"),
                                  "C:/out/x.jpg")
    ok &= _ck("W121 提示含安全软件建议",
              hint is not None and "安全软件" in hint and "QingshiImage"
              in hint, hint)
    ok &= _ck("W121 提示含阶段与路径",
              hint is not None and "阶段" in hint and "C:/out/x.jpg" in hint,
              hint)
    ok &= _ck("W121 提示保留原始错误",
              hint is not None and "PermissionError" in hint, hint)
    ok &= _ck("W121 非写拒提示为 None",
              app._write_denied_hint(ValueError("x")) is None)
    # B1：_failure_detail 走写拒提示（日志侧 nkart logger 由 app 配置）
    try:
        raise PermissionError(5, "Access is denied")
    except PermissionError as exc:
        d = app._failure_detail("C:/in/a.png", "C:/out/a.jpg", exc, "写入")
    ok &= _ck("W121 _failure_detail 含提示",
              "安全软件" in d and "C:/out/a.jpg" in d, d)
    assert ok


def test_w133_reason_advice():
    """1.3.3 ③：失败原因的人话翻译 + 批次子目录判定（纯函数层）。"""
    import app
    ok = True
    # 写不进去（中文措辞）
    reason, advice = app._failure_reason_advice("写入被拒绝：目标文件正被占用")
    ok &= _ck("W133③ 写入被拒→人话原因",
              "写不进去" in reason and "安全软件" in advice, (reason, advice))
    # 写不进去（英文原文）
    reason, advice = app._failure_reason_advice(
        "PermissionError: [WinError 5] Access is denied")
    ok &= _ck("W133③ Access is denied→权限",
              "写不进去" in reason and "输出目录" in advice, (reason, advice))
    # 磁盘空间
    reason, advice = app._failure_reason_advice("OSError: [Errno 28] No space left")
    ok &= _ck("W133③ 磁盘空间", reason == "磁盘空间不够", reason)
    # FFmpeg 缺失
    reason, advice = app._failure_reason_advice("ffmpeg not found")
    ok &= _ck("W133③ FFmpeg 缺失→换 WebP",
              "FFmpeg" in reason and "WebP" in advice, (reason, advice))
    # 压不到目标体积
    reason, advice = app._failure_reason_advice("未能压到目标体积 200 KB")
    ok &= _ck("W133③ 压不到目标→调大目标",
              "目标体积" in reason and "调大" in advice, (reason, advice))
    # 原图损坏
    reason, advice = app._failure_reason_advice(
        "UnidentifiedImageError: cannot identify image file")
    ok &= _ck("W133③ 源图损坏", "损坏" in reason or "打不开" in reason, reason)
    # 未命中：原文首行照给，一个字不丢
    reason, advice = app._failure_reason_advice("某某奇怪错误 XYZ")
    ok &= _ck("W133③ 未命中→回退原文",
              reason == "某某奇怪错误 XYZ" and "任务详情" in advice,
              (reason, advice))
    # 空消息
    reason, advice = app._failure_reason_advice("")
    ok &= _ck("W133③ 空消息→原因不明", reason == "原因不明", reason)
    # 批次子目录判定
    ok &= _ck("W133③ 批次目录名判定（带时间戳）",
              app._is_batch_subdir("amazon_main_20261219_131523"))
    ok &= _ck("W133③ 批次目录名判定（仅日期）",
              app._is_batch_subdir("amazon_20261219"))
    ok &= _ck("W133③ 普通目录名不算批次目录",
              not app._is_batch_subdir("output"))
    ok &= _ck("W133③ 结尾非时间戳不算",
              not app._is_batch_subdir("amazon_main_2026121"))
    assert ok


def main():
    print("=" * 66)
    print("NKart Image · 核心测试")
    print("=" * 66)
    cap = core.probe()
    print(f"Pillow={cap.pillow_version}  ffmpeg={cap.ffmpeg}")
    print("可用格式:", ", ".join(k for k, v in cap.formats.items() if v))
    src = make_samples()
    test_format_labels()
    test_formats(src)
    test_quality(src)
    test_alpha_fill()
    test_huge()
    test_cancel()
    test_pdf()
    test_ooxml_convert()
    print("\n--- 第 2 阶段：撤销栈 / 编辑引擎 ---")
    test_undo()
    test_editor_geometry()
    test_editor_adjust()
    test_editor_filter_wb()
    test_editor_draw()
    test_editor_session()
    test_editor_proxy()
    print("\n--- 第 2 阶段：看图模块（纯函数层）---")
    test_viewer_pure()
    print("\n--- 第 3 阶段：平台预设 / 智能比例适配 / 队列容错 ---")
    test_presets()
    test_w210_ecommerce_presets()
    test_w215_checker()
    test_fit_modes()
    test_no_upscale()
    test_batch_queue()
    print("\n--- 第 4 阶段：W2 默认目标格式（按透明通道逐张判断）---")
    test_w2_alpha_detect()
    print("\n--- 第 5 阶段：W66 探测临时目录回退链 ---")
    test_w66_probe_fallback()
    print("\n--- 第 6 阶段：W98 命令行打开文件（纯函数解析）---")
    test_cli_paths()
    print("\n--- 第 7 阶段：W100 锁比例联动 / 尺寸文案（纯函数）---")
    test_w100_lock_ratio()
    print("\n--- 第 8 阶段：W103⑤⑥ 版本 1.3.2（W122）/ 改名（纯模块级）---")
    test_version_name()
    print("\n--- 第 9 阶段：W121 失败日志 / 写入被拒提示（纯函数）---")
    test_w121_failure_helpers()
    print("\n--- 第 10 阶段：W133③ 失败原因人话翻译 / 批次目录判定（纯函数）---")
    test_w133_reason_advice()
    print("\n" + "=" * 66)
    print("测试完成")
    print("=" * 66)


if __name__ == "__main__":
    main()
