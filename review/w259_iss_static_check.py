# -*- coding: utf-8 -*-
r"""W134 rev5 第 3 条：installer.iss「按格式勾选图片关联」的**静态**验证。

Chief 调整后本轮不再真实运行任何安装器，改静态口径：
  1. 纯文本断言：[Tasks] 定义 / [Registry] 每行的 ValueType 与 Tasks 表达式 /
     [UninstallRun] 兜底删除，全部按 Inno 6.7.3 的解析规则做文本级校验；
  2. /TASKS 参数解析模拟：把命令行 `/TASKS="a,b"` 解析成任务集合，
     按每行 `Tasks: "x or y"` 布尔表达式求值，推出「会写哪些键」，与预期比对；
  3. 逐条列出 iss 里的 task 表达式，供人工复核（写进 review\w134\iss_static_result.txt）。

用法：python review\w134_iss_static_check.py
输出：review\w134\iss_static_result.txt（同时打印 ASCII 摘要）
退出码：0=全通过，1=有 FAIL
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ISS = os.path.join(ROOT, "installer.iss")
OUT_DIR = os.path.join(HERE, "w259")
OUT = os.path.join(OUT_DIR, "iss_static_result.txt")

COMMON = ("png", "jpg", "jpeg", "webp", "gif", "bmp")
MORE = ("avif", "tif", "tiff", "jxl", "jp2", "j2k",
        "ppm", "pgm", "pbm", "dib", "ico")
EXTS = COMMON + MORE

LINES: list[str] = []
FAILS = [0]


def ck(name: str, cond: bool, detail: str = "") -> bool:
    ok = bool(cond)
    if not ok:
        FAILS[0] += 1
    LINES.append(("PASS  %s%s" % (name, (" :: " + detail) if detail else "")) if ok
                 else ("FAIL  %s :: %s" % (name, detail)))
    return ok


def load_sections(path: str) -> dict[str, list[str]]:
    """按 [Section] 切分；丢掉整行注释与空行（保留行号信息在原始行里）。"""
    secs: dict[str, list[str]] = {}
    cur = ""
    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.rstrip("\n").rstrip("\r")
            s = line.strip()
            if not s or s.startswith(";"):
                continue
            m = re.match(r"^\[([A-Za-z]+)\]$", s)
            if m:
                cur = m.group(1)
                secs.setdefault(cur, [])
                continue
            if s.startswith("#"):
                continue
            secs.setdefault(cur, []).append(s)
    return secs


def field(line: str, key: str) -> str:
    """取 `Key: value;` 的值（去掉首尾引号）。"""
    m = re.search(r'(?:^|;\s*)%s:\s*("([^"]*)"|[^;]*)' % re.escape(key), line)
    if not m:
        return ""
    return (m.group(2) if m.group(2) is not None else m.group(1)).strip()


def parse_tasks_expr(expr: str) -> list[str]:
    """Inno 6.7.3：`Tasks:` 是布尔表达式，本项目只用 `or`。
    返回操作数列表；遇到逗号/其它运算符则返回空列表（由调用方判红）。"""
    if not expr:
        return []
    if "," in expr:
        return []
    parts = [p.strip() for p in re.split(r"\bor\b", expr)]
    if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", p) for p in parts):
        return []
    return parts


def sel_from_arg(arg: str) -> set[str]:
    """模拟命令行 /TASKS="a,b"（逗号分隔的任务名集合）。"""
    return {p.strip() for p in arg.split(",") if p.strip()}


def eval_expr(parts: list[str], selected: set[str]) -> bool:
    return any(p in selected for p in parts)


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    if not os.path.exists(ISS):
        print("MISSING installer.iss")
        return 1
    secs = load_sections(ISS)
    LINES.append("FILE %s bytes=%d" % (ISS, os.path.getsize(ISS)))
    LINES.append("SECTIONS " + ",".join(sorted(secs)))

    # ---------------- 0. W259：版本号 1.4.3 静态核验 ----------------
    raw = open(ISS, "r", encoding="utf-8").read()
    ck("S0 #define AppVer \"1.4.3\"", '#define AppVer "1.4.3"' in raw)
    ck("S0 VersionInfoVersion=1.4.3.0", "VersionInfoVersion=1.4.3.0" in raw)
    ck("S0 VersionInfoProductVersion=1.4.3.0",
       "VersionInfoProductVersion=1.4.3.0" in raw)
    ck("S0 OutputBaseFilename=QingshiSetup-1.4.3",
       "OutputBaseFilename=QingshiSetup-1.4.3" in raw)
    ck("S0 iss 中不再含 1.4.1", "1.4.1" not in raw)

    # ---------------- 1. [Tasks] 定义 ----------------
    tasks: dict[str, dict] = {}
    for ln in secs.get("Tasks", []):
        if not ln.startswith("Name:"):
            continue
        name = field(ln, "Name")
        tasks[name] = {
            "desc": field(ln, "Description"),
            "group": field(ln, "GroupDescription"),
            "flags": field(ln, "Flags"),
        }
    assoc_tasks = [t for t in tasks if t.startswith("assoc_")]
    ck("S1 [Tasks] 共 19 条（desktopicon + associmg + 17 个格式）",
       len(tasks) == 19 and len(assoc_tasks) == 17 and "associmg" in tasks
       and "desktopicon" in tasks,
       "tasks=%d assoc=%d" % (len(tasks), len(assoc_tasks)))
    ck("S1 17 个格式任务名与扩展一一对应",
       sorted(t.replace("assoc_", "") for t in assoc_tasks) == sorted(EXTS),
       str(sorted(t.replace("assoc_", "") for t in assoc_tasks)))
    ck("S1 常见组 6 种 / 更多格式组 11 种 分组正确",
       all(tasks["assoc_" + e]["group"].startswith("关联图片格式（常见")
           for e in COMMON)
       and all(tasks["assoc_" + e]["group"].startswith("关联图片格式（更多格式")
               for e in MORE),
       "common=%s more=%s" % (tasks["assoc_png"]["group"], tasks["assoc_avif"]["group"]))
    ck("S1 全部格式任务 + associmg 默认不勾（Flags: unchecked，opt-in）",
       all("unchecked" in tasks["assoc_" + e]["flags"] for e in EXTS)
       and "unchecked" in tasks["associmg"]["flags"],
       str({t: tasks[t]["flags"] for t in ("associmg", "assoc_png", "assoc_ico")}))
    ck("S1 旧任务名 associmg 保留（老静默参数 /TASKS=associmg 仍可用）",
       "associmg" in tasks)

    # ---------------- 2. [Registry] 每行 ----------------
    reg = [ln for ln in secs.get("Registry", []) if ln.startswith("Root:")]
    hkcu = [ln for ln in reg if ln.startswith("Root: HKCU;")]
    ck("S2 [Registry] 87 条 HKCU 行（17×4 + Applications 2 + SupportedTypes 17）",
       len(hkcu) == 87, "hkcu=%d all=%d" % (len(hkcu), len(reg)))
    no_vt = [ln for ln in hkcu if "ValueType: string;" not in ln]
    ck("S2 87 条 HKCU 行全部带 ValueType: string（Inno 6.7.3 缺 ValueType 只建键不写值）",
       not no_vt, "missing=%d %s" % (len(no_vt), no_vt[:2]))
    no_tasks = [ln for ln in hkcu if "Tasks:" not in ln]
    ck("S2 87 条 HKCU 行全部挂 Tasks 表达式", not no_tasks,
       "missing=%d" % len(no_tasks))

    per_ext: dict[str, list[str]] = {e: [] for e in EXTS}
    app_lines: list[str] = []
    bad_expr: list[str] = []
    bad_token: list[str] = []
    comma_expr: list[str] = []
    expr_table: list[str] = []
    for ln in hkcu:
        sub = field(ln, "Subkey")
        vn = field(ln, "ValueName")
        expr = field(ln, "Tasks")
        parts = parse_tasks_expr(expr)
        if "," in expr:
            comma_expr.append(ln)
        if not parts:
            bad_expr.append(ln)
        else:
            unknown = [p for p in parts if p not in tasks]
            if unknown:
                bad_token.append((ln, unknown))
        # 归属到扩展名
        ext = None
        m = re.search(r"\\\.(%s)\\OpenWithProgids$" % "|".join(EXTS), sub)
        if m:
            ext = m.group(1)
        else:
            m = re.search(r"\\NkartImageEditor\.(%s)(\\|$)" % "|".join(EXTS), sub)
            if m:
                ext = m.group(1)
            elif sub.endswith("Applications\\QingshiImage.exe\\SupportedTypes"):
                ext = vn.lstrip(".")
                if ext not in EXTS:
                    ext = None
            elif sub.endswith("Applications\\QingshiImage.exe") or \
                    sub.endswith("Applications\\QingshiImage.exe\\shell\\open\\command"):
                app_lines.append(ln)
        if ext:
            per_ext[ext].append(ln)
        expr_table.append("  %-58s | %-26s | %s" % (sub[:58], vn[:26], expr))

    ck("S2 Tasks 表达式无逗号列表（Inno 6.7.3 报 Invalid token ','）",
       not comma_expr, "bad=%d %s" % (len(comma_expr), comma_expr[:1]))
    ck("S2 Tasks 表达式全部是 `a or b` 形式且可解析", not bad_expr,
       "bad=%d %s" % (len(bad_expr), bad_expr[:1]))
    ck("S2 Tasks 表达式里的任务名全部在 [Tasks] 中定义", not bad_token,
       "bad=%s" % bad_token[:2])

    ok_per_ext = True
    detail = []
    for e in EXTS:
        ls = per_ext[e]
        need = ("assoc_%s" % e)
        good = (len(ls) == 5
                and all(need in field(x, "Tasks") for x in ls)
                and all("associmg" in field(x, "Tasks") for x in ls))
        if not good:
            ok_per_ext = False
            detail.append("%s:%d" % (e, len(ls)))
    ck("S2 每个格式 5 行（OpenWithProgids + ProgID + DefaultIcon + command + SupportedTypes）"
       " 且都挂 `assoc_<ext> or associmg`", ok_per_ext, ",".join(detail))

    ck("S2 Applications\\QingshiImage.exe 两行挂全部 17 个格式 + associmg",
       len(app_lines) == 2
       and all(all(("assoc_%s" % e) in field(x, "Tasks") for e in EXTS)
               and "associmg" in field(x, "Tasks") for x in app_lines),
       "app_lines=%d" % len(app_lines))

    # ---------------- 3. [UninstallRun] 兜底 ----------------
    un = [ln for ln in secs.get("UninstallRun", []) if ln.startswith("Filename:")]
    ck("S3 [UninstallRun] 36 条（17 DelProgId + 17 DelOwP + DelApplications + 旧键兜底）",
       len(un) == 36, "n=%d" % len(un))
    ck("S3 卸载删除命令全部走 {#ClassesRoot}（冒烟不碰真实注册表）",
       all("{#ClassesRoot}" in ln for ln in un),
       "bad=%d" % len([ln for ln in un if "{#ClassesRoot}" not in ln]))
    ids = {field(ln, "RunOnceId") for ln in un}
    want = {"DelProgId_%s" % e for e in EXTS} | {"DelOwP_%s" % e for e in EXTS} \
        | {"DelApplications", "DelApplicationsLegacy"}
    ck("S3 RunOnceId 覆盖 17×2 + DelApplications 且不重复", ids == want,
       "missing=%s extra=%s" % (sorted(want - ids)[:4], sorted(ids - want)[:4]))

    # ---------------- 4. /TASKS 解析模拟 ----------------
    def written(arg: str) -> tuple[set[str], set[str], set[str], bool]:
        """返回 (ProgID 键集合, OpenWithProgids 值集合, SupportedTypes 值集合,
        Applications 键是否写)。"""
        sel = sel_from_arg(arg)
        progids, owp, stypes, app = set(), set(), set(), False
        for ln in hkcu:
            parts = parse_tasks_expr(field(ln, "Tasks"))
            if not eval_expr(parts, sel):
                continue
            sub = field(ln, "Subkey")
            vn = field(ln, "ValueName")
            m = re.search(r"\\NkartImageEditor\.(%s)(\\|$)" % "|".join(EXTS), sub)
            if m and sub.endswith(("NkartImageEditor.%s" % m.group(1),)):
                progids.add(m.group(1))
            m = re.search(r"\\\.(%s)\\OpenWithProgids$" % "|".join(EXTS), sub)
            if m:
                owp.add(m.group(1))
            if sub.endswith("Applications\\QingshiImage.exe\\SupportedTypes"):
                stypes.add(vn.lstrip("."))
            if sub.endswith("Applications\\QingshiImage.exe") or \
                    sub.endswith("Applications\\QingshiImage.exe\\shell\\open\\command"):
                app = True
        return progids, owp, stypes, app

    combos = [
        ("assoc_png,assoc_jpg", {"png", "jpg"}, True),
        ("assoc_avif", {"avif"}, True),
        ("associmg", set(EXTS), True),
        ("", set(), False),
        ("assoc_png,assoc_jpg,assoc_tiff,assoc_ico",
         {"png", "jpg", "tiff", "ico"}, True),
    ]
    for arg, want_exts, want_app in combos:
        p, o, s, a = written(arg)
        ck("S4 /TASKS=\"%s\" → 写 ProgID/OpenWithProgids/SupportedTypes 集合"
           % (arg or ""),
           p == want_exts and o == want_exts and s == want_exts and a == want_app,
           "progid=%s owp=%s stypes=%s app=%s want=%s"
           % (sorted(p), sorted(o), sorted(s), a, sorted(want_exts)))

    # ---------------- 5. 逐条表达式清单（供人工复核） ----------------
    LINES.append("")
    LINES.append("---- [Tasks] 定义（名称 | 分组 | Flags | 描述）----")
    for name in tasks:
        t = tasks[name]
        LINES.append("  %-14s | %-30s | %-10s | %s"
                     % (name, t["group"][:30], t["flags"] or "-", t["desc"]))
    LINES.append("")
    LINES.append("---- [Registry] 87 条的 Tasks 表达式（Subkey | ValueName | Tasks）----")
    LINES.extend(expr_table)

    LINES.append("")
    LINES.append("FAILS=%d" % FAILS[0])
    txt = "\n".join(LINES) + "\n"
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(txt)
    print("RESULT_FILE %s" % OUT)
    print("TASKS=%d REG_HKCU=%d UNINSTALL_RUN=%d FAILS=%d"
          % (len(tasks), len(hkcu), len(un), FAILS[0]))
    for ln in LINES:
        if ln.startswith("FAIL"):
            print(ln)
    return 1 if FAILS[0] else 0


if __name__ == "__main__":
    sys.exit(main())
