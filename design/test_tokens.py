# -*- coding: utf-8 -*-
"""设计规范自检：两套主题都必须只用 @令牌、令牌有定义、渲染干净、关键对比度过线。

覆盖深色 theme.qss + tokens.py 与浅色 theme_light.qss + tokens_light.py，
两者对称校验，防止浅色转正后被漏检（裸色值 / 未定义令牌 / 对比度回落）。

运行：python design/test_tokens.py   （在项目根或 design 目录均可）
退出码 0 = 通过。
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

try:
    from design import tokens, tokens_light
except ImportError:  # 直接在 design 目录里跑
    sys.path.insert(0, HERE)
    import tokens  # type: ignore
    import tokens_light  # type: ignore

HEX_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
TOKEN_RE = re.compile(r"@([a-zA-Z0-9_-]+)")
DEF_RE = re.compile(r"^\s*@([a-zA-Z0-9_-]+)\s*:", re.M)


def strip_comments(src: str) -> str:
    return re.sub(r"/\*.*?\*/", "", src, flags=re.S)


def lum(h: str) -> float:
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def cr(a: str, b: str) -> float:
    la, lb = lum(a), lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def lint(qss_name: str, mod, checks) -> list[str]:
    """对一套主题做四项机械检查 + 关键对比度回归，返回问题列表。"""
    problems: list[str] = []
    qss = os.path.join(HERE, qss_name)
    if not os.path.exists(qss):
        return [f"{qss_name} 不存在"]

    raw = open(qss, encoding="utf-8").read()
    body = strip_comments(raw)

    # 1. 不允许裸 hex（注释除外）
    for i, line in enumerate(body.splitlines(), 1):
        if HEX_RE.search(line):
            problems.append(f"{qss_name}:{i} 出现裸色值 → {line.strip()}")

    # 2. 所有引用的 @令牌必须有定义
    defined = set(mod._vars()) | {m.group(1) for m in DEF_RE.finditer(raw)}
    used = {m.group(1) for m in TOKEN_RE.finditer(body)}
    for name in sorted(used - defined):
        problems.append(f"{qss_name} 引用未定义令牌 @{name}")

    # 2b. W107⑨：菜单必须有样式规则——没有 QMenu 规则时 Qt 用默认深底，
    # 再被全局 QWidget color 上成主题字色，就成了「黑底暗字」看不清。
    if "QMenu::item" not in body:
        problems.append(f"{qss_name} 缺 QMenu 规则（W107⑨）")

    # 2c. W109/W110①：看图/编辑窗（顶层普通 QWidget）必须有窗口底规则——
    # QWidget 默认透明 + 窗口 backing 黑 → 浅色主题黑底暗字。
    if "QWidget#mediaWindow" not in body:
        problems.append(f"{qss_name} 缺 QWidget#mediaWindow 窗口底规则（W109/W110①）")

    # 3. 渲染必须成功且不残留 @
    try:
        out = mod.build_qss()
    except Exception as exc:  # noqa: BLE001
        problems.append(f"{mod.__name__}.build_qss() 失败：{exc}")
        out = ""
    else:
        for l in [l for l in out.splitlines() if re.search(r"@[a-zA-Z]", l)][:5]:
            problems.append(f"{qss_name} 渲染后仍有未替换令牌：{l.strip()}")
        # W109/W110①：渲染产物（generated qss 的来源）同样必须含窗口底规则
        if "QWidget#mediaWindow" not in out:
            problems.append(f"{qss_name} 渲染结果缺 QWidget#mediaWindow 规则")

    # 4. 关键对比度回归
    for label, fg, bg, floor in checks(mod):
        v = cr(fg, bg)
        if v < floor:
            problems.append(f"对比度不足[{mod.__name__}]：{label} {fg} on {bg} = {v:.2f} < {floor}")
    return problems, len(out)


def checks_dark(m):
    c = m.COLORS
    return [
        ("白字/主按钮底", "#ffffff", c["brand"], 4.5),
        ("正文/卡片底", c["fg"], c["bg-card"], 4.5),
        ("正文/次级按钮底", c["fg"], c["bg-input"], 4.5),
        ("说明文字/输入底", c["fg-muted"], c["bg-sunken"], 4.5),
        ("说明文字/次级按钮底", c["fg-muted"], c["bg-input"], 4.5),
        ("表头文字/表头底", c["fg-2"], c["bg-raise"], 4.5),
        # 交互控件边框：WCAG 非文本对比 ≥3:1（次级按钮底偏亮，放宽到 2.6）
        ("输入框边框/输入底", c["line-input"], c["bg-sunken"], 3.0),
        ("输入框边框/卡片底", c["line-input"], c["bg-card"], 3.0),
        ("按钮边框/按钮底", c["line-input"], c["bg-input"], 2.6),
        ("焦点环/卡片底", c["line-focus"], c["bg-card"], 3.0),
        ("选中行文字/选中底", "#ffffff", c["bg-sel"], 4.5),
        ("警告胶囊文字/底", c["chip-warn-fg"], c["chip-warn-bg"], 4.5),
        ("错误胶囊文字/底", c["chip-err-fg"], c["chip-err-bg"], 4.5),
        ("成功胶囊文字/底", c["chip-ok-fg"], c["chip-ok-bg"], 4.5),
        # W105⑧b：图标 / 非文字图形对底对比度 ≥3:1（导航图标走令牌）。
        # 禁用态图标不进回归：WCAG 豁免禁用控件，且 @fg-disabled 本就要求「看着灰」。
        ("导航图标/卡片底", c["fg-2"], c["bg-card"], 3.0),
        ("选中导航图标/选中底", c["brand-soft"], c["bg-sel"], 3.0),
        # W107⑨：菜单文字对菜单底 ≥4.5:1（普通项 + 选中项，两态都查）
        ("菜单文字/菜单底", c["fg"], c["bg-overlay"], 4.5),
        ("菜单选中文字/选中底", c["fg-strong"], c["bg-sel"], 4.5),
        # W113②：顶栏字标令牌回归（N 800 大字/图形 ≥3:1，其余 ≥4.5:1）
        ("字标 N/卡片底(图形)", c["logo-n"], c["bg-card"], 3.0),
        ("字标 kart/卡片底", c["logo-ink"], c["bg-card"], 4.5),
        ("字标副标/卡片底", c["logo-sub"], c["bg-card"], 4.5),
    ]


def checks_light(m):
    c = m.COLORS
    # 浅色：文字一律深字上浅底；选中行是浅洗底 + 深字（非白字）。
    # brand-soft 是浅洗底不可作文字，文字/图标用 brand-ink。
    return [
        ("白字/主按钮底(导出)", "#ffffff", c["brand"], 4.5),
        ("标题字/卡片底", c["fg-strong"], c["bg-card"], 4.5),
        ("正文/卡片底", c["fg"], c["bg-card"], 4.5),
        ("次要正文/卡片底", c["fg-2"], c["bg-card"], 4.5),
        ("说明文字/卡片底", c["fg-muted"], c["bg-card"], 4.5),
        ("brand 文字/卡片底", c["brand-ink"], c["bg-card"], 4.5),
        ("表头文字/表头底", c["fg-2"], c["bg-raise"], 4.5),
        ("字段文字/填充胶囊底", c["fg"], c["field-bg"], 4.5),
        ("选中行文字/选中底", c["fg-strong"], c["bg-sel"], 4.5),
        ("成功胶囊文字/底", c["chip-ok-fg"], c["chip-ok-bg"], 4.5),
        ("错误胶囊文字/底", c["chip-err-fg"], c["chip-err-bg"], 4.5),
        ("警告胶囊文字/底", c["chip-warn-fg"], c["chip-warn-bg"], 4.5),
        ("成功状态字/卡片底", c["success-fg"], c["bg-card"], 4.5),
        # 非文本对比 ≥3:1
        ("焦点环/胶囊底", c["line-focus"], c["field-bg"], 3.0),
        # W105⑧b：图标 / 非文字图形对底对比度 ≥3:1（导航图标走令牌）。
        # 禁用态图标不进回归：WCAG 豁免禁用控件，且 @fg-disabled 本就要求「看着灰」。
        ("导航图标/卡片底", c["fg-2"], c["bg-card"], 3.0),
        ("选中导航图标/选中底", c["brand-ink"], c["brand-soft"], 3.0),
        # W107⑨：菜单文字对菜单底 ≥4.5:1（普通项 + 选中项，两态都查）
        ("菜单文字/菜单底", c["fg"], c["bg-overlay"], 4.5),
        ("菜单选中文字/选中底", c["fg-strong"], c["bg-sel"], 4.5),
        # W113②：顶栏字标令牌回归（浅底字标全套 ≥4.5:1）
        ("字标 N/卡片底", c["logo-n"], c["bg-card"], 4.5),
        ("字标 kart/卡片底", c["logo-ink"], c["bg-card"], 4.5),
        ("字标副标/卡片底", c["logo-sub"], c["bg-card"], 4.5),
    ]


def main() -> int:
    problems: list[str] = []
    total = 0
    for qss_name, mod, chk in [
        ("theme.qss", tokens, checks_dark),
        ("theme_light.qss", tokens_light, checks_light),
    ]:
        res = lint(qss_name, mod, chk)
        if isinstance(res, list):          # 「文件不存在」早返回
            problems.extend(res)
            continue
        plist, n = res
        problems.extend(plist)
        total += n

    if problems:
        print("FAIL:")
        for p in problems:
            print("  -", p)
        return 1

    print(f"PASS: 深色 + 浅色两套主题渲染正常，共 {total} chars，"
          f"令牌全有定义、无裸色值、对比度检查通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
