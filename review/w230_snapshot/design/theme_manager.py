# -*- coding: utf-8 -*-
"""双主题运行时装载（呈现层 · 2026-12-16）。

纯样式工具：选主题、把对应 build_qss 装到 QApplication、给卡片挂投影。
不含任何业务/算法逻辑，颜色真相来源仍是 theme.qss / theme_light.qss。

默认浅色（用户拍板「定为浅色，做双主题并存」），深色保留可切。

app.py 接线（最小改动）
----------------------
    from design import theme_manager as theme
    # main() 里把原 apply_global_theme(app) 内部改成：
    theme.apply(app, theme.saved(app))        # 读 QSettings，缺省 light
    # 每个卡片 / 模态建好后：
    theme.shadow(card_widget)                  # 可选 theme 参数，缺省用当前主题
"""
from __future__ import annotations

import os

LIGHT = "light"
DARK = "dark"
DEFAULT = LIGHT                       # 新用户默认浅色
_KEY = "ui/theme"                      # QSettings 键

_app = None
_current: str | None = None            # None = 尚未显式 apply，按 env/QSettings 惰性解析


def _env_theme() -> str | None:
    """W92 测试钉：NKART_THEME=light|dark 覆盖一切，让门禁基线确定（深色=旧现实）。"""
    v = os.environ.get("NKART_THEME")
    return v if v in (LIGHT, DARK) else None


def _test_mode() -> bool:
    # 与 app.py _restore_settings/_save_settings 同规约（NKART_NO_SETTINGS=1）：
    # 测试/截图既不读也不写用户注册表，主题判定只看 NKART_THEME 或缺省。
    return os.environ.get("NKART_NO_SETTINGS") == "1"


def modules():
    """按主题返回 (tokens_module,)。延迟 import 避免任一套缺文件时整体崩。"""
    if current() == DARK:
        from design import tokens as m
    else:
        from design import tokens_light as m
    return m


def saved(app) -> str:
    """从 QSettings 读主题；无记录或异常返回 DEFAULT。W92：NKART_THEME 覆盖优先，
    测试模式（NKART_NO_SETTINGS=1）不碰用户注册表，直接回缺省。"""
    env = _env_theme()
    if env:
        return env
    if _test_mode():
        return DEFAULT
    try:
        from PySide6.QtCore import QSettings
        val = QSettings().value(_KEY, DEFAULT)
        return val if val in (LIGHT, DARK) else DEFAULT
    except Exception:  # noqa: BLE001
        return DEFAULT


def fix_icon_urls(qss: str) -> str:
    """样式表里的勾号图标 URL 归一为绝对路径（源码运行与冻结 exe 通用）。

    - `url(nkart://icon/check)` 是 theme.qss 的原始写法，Qt 不认这个 scheme；
    - `url(design/icons/check.svg)` 是 build_theme.py 的相对写法，只在 cwd=项目根
      时可解析，冻结 exe 的 cwd 是安装目录，解析不到（勾号会丢）。
    两处都换成 design/icons 的绝对路径（打包时 icons 随 datas 进
    `_internal/design/icons`，__file__ 即便在 PYZ 虚拟路径下，dirname 也指向
    真实存在的 `_internal/design`）。"""
    icons = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons") \
        .replace("\\", "/")
    qss = qss.replace("url(nkart://icon/check)", f'url("{icons}/check.svg")')
    qss = qss.replace("url(design/icons/check_2x.svg)", f'url("{icons}/check_2x.svg")')
    qss = qss.replace("url(design/icons/check.svg)", f'url("{icons}/check.svg")')
    # W174 §A：下拉 / 步进 chevron 四枚同样走绝对路径（浅/深各两枚）
    for _n in ("chevron-down-light.svg", "chevron-up-light.svg",
               "chevron-down-dark.svg", "chevron-up-dark.svg"):
        qss = qss.replace(f"url(design/icons/{_n})", f'url("{icons}/{_n}")')
    return qss


def apply(app, theme: str | None = None) -> bool:
    """把当前主题样式表装到 QApplication。theme 为 None 时沿用上次。

    任一步失败返回 False，调用方保持旧样式即可（与 apply_global_theme 同策略）。
    W110①：成功换肤后通知 widget 级监听者重建自身样式表（QApplication 级
    样式表 Qt 自动换，widget 级 setStyleSheet 不会自动刷新）。
    """
    global _app, _current
    if theme in (LIGHT, DARK):
        _current = theme
    _app = app
    try:
        app.setStyleSheet(fix_icon_urls(modules().build_qss()))
    except Exception:  # noqa: BLE001
        return False
    _notify()
    return True


# ---- W110①：widget 级样式刷新监听（apply 成功后逐个回调） ----
_listeners: list = []


def register(cb) -> callable:
    """注册主题切换回调，返回注销函数。重复注册只留一份。"""
    if cb not in _listeners:
        _listeners.append(cb)

    def _unregister() -> None:
        try:
            _listeners.remove(cb)
        except ValueError:
            pass

    return _unregister


def _notify() -> None:
    """逐个回调监听者；单个失败不影响其余（回调对象可能已销毁）。"""
    for cb in list(_listeners):
        try:
            cb()
        except Exception:  # noqa: BLE001 — C++ 对象已删等，静默跳过
            pass


def current() -> str:
    """当前主题。未显式 apply 过时惰性解析：NKART_THEME → QSettings → 缺省。
    这样不调 apply 的测试（只走窗口级锁）也能拿到与 apply 一致的主题。"""
    global _current
    if _current is None:
        _current = saved(None)
    return _current


def persist(theme: str) -> None:
    """切主题后写回 QSettings（需 app 已建 QSettings 默认组织）。
    W92：测试模式不写用户注册表（与 _save_settings 同规约）。"""
    if _test_mode():
        return
    try:
        from PySide6.QtCore import QSettings
        QSettings().setValue(_KEY, theme)
    except Exception:  # noqa: BLE001
        pass


def toggle(app) -> str:
    """浅/深互切并持久化，返回切换后的主题名。"""
    nxt = DARK if current() == LIGHT else LIGHT
    apply(app, nxt)
    persist(nxt)
    return nxt


# W105⑧c 三档柔影：sm/md/lg（QSS 不支持 box-shadow，只能靠 QGraphicsDropShadowEffect）。
# 原 _SHADOW 里解包后从未使用的 spread 字段删除——QGraphicsDropShadowEffect 没有
# setSpread（Qt 就没有这个属性），留着只会误导。
# 浅：sm 12/2/8%、md 20/4/10%、lg 30/8/12%（blur / offset-y / 黑底 alpha 百分比）
# 深：sm 不用影（卡片底边由 QSS @line-lo 硬阴影承担）、md blur24/6/45%、lg blur28/10/55%
# 用法：②页普通参数卡 sm；hero/当前展开卡（同屏最多一张）md；lg 只给浮层。
_SHADOW = {
    LIGHT: {"sm": (12, (0, 2), (0, 0, 0, 20)),
            "md": (20, (0, 4), (0, 0, 0, 26)),
            "lg": (30, (0, 8), (0, 0, 0, 31))},
    DARK:  {"sm": None,
            "md": (24, (0, 6), (0, 0, 0, 115)),
            "lg": (28, (0, 10), (0, 0, 0, 140))},
}


def shadow(widget, theme: str | None = None, tier: str = "sm"):
    """给一个卡片/模态 QFrame/QGroupBox 挂主题适配的柔影。

    tier: "sm" | "md" | "lg"。深色 sm 返回 None 并摘掉已挂的影（不挂影）。
    """
    try:
        from PySide6.QtWidgets import QGraphicsDropShadowEffect
        from PySide6.QtGui import QColor
    except Exception:  # noqa: BLE001
        return None
    t = theme or current()
    spec = _SHADOW.get(t, _SHADOW[LIGHT]).get(tier)
    if spec is None:
        widget.setGraphicsEffect(None)
        return None
    blur, off, rgba = spec
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(blur)
    eff.setOffset(off[0], off[1])
    eff.setColor(QColor(*rgba))
    widget.setGraphicsEffect(eff)
    return eff
