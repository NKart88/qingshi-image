# -*- coding: utf-8 -*-
"""
平台预设数据表 + 解析器（纯逻辑，无 Qt）。

架构约束（Chief #W14 二）：**代码与数据分离**——所有平台规范数字只放
``PLATFORMS`` 数据表，每个条目带出处注释（官方文档 URL + 更新时间），
后续加平台只改数据不改逻辑。**不要凭记忆写数字**（#W14 六 硬门槛 5）。

字段模板（#W14 二，统一）：
    key / 平台名 / 场景名 / 宽 / 高 / 比例 / 目标格式 / 最大字节 /
    最短边 / 白底要求(bool) / 提示(禁止项字符串)
    ——外加 source（出处 URL）/ updated（规范更新时间）两个溯源字段；
    hard（W50·P9：逐字段「硬/建议」标记，dict[字段名]=bool——
    True=硬要求（不满足平台拒，chip-err「硬」），False=建议值
    （只提示绝不拦截，chip-warn「建议」，见 design/功能规划.md:106、
    design/wireframes/电商预设.md:152）。无平台约束的字段不写 key。

最短边（min_edge）语义：源图**最短边**低于该值时给出提示（0 = 无要求）。
亚马逊的「最长边 ≥1600 才能启用缩放」不在这字段里（那是最长边规则，
模板没有该字段），原文写进 tip 展示给用户。
"""
from __future__ import annotations

# 【W50·A2：#W18 硬口径——MB 一律 10^6，电商预设 max_bytes 与平台
# 官方「十进制 MB」对齐（10MB=10,000,000，不再 10,485,760）】
MB = 1000 * 1000

# 分组顺序即 UI 展示顺序；自定义组由 app 层从用户设置注入（load_custom）。
GROUP_ORDER = ["通用", "亚马逊", "淘宝", "天猫", "京东", "拼多多",
               "快手小店", "小红书", "抖店", "自定义"]

PLATFORMS: dict[str, dict] = {
    # ---- 通用：不套用任何平台规范（无数字，不需出处） ----
    "generic": {
        "platform": "通用",
        "scene": "不套用平台规范",
        "width": 0,
        "height": 0,
        "ratio": "",
        "format": "",
        "max_bytes": 0,
        "min_edge": 0,
        "white_bg": False,
        "tip": "按当前界面配置导出，不套用平台规范",
        "source": "",
        "updated": "",
        "hard": {},   # 通用组无平台规范，无硬/建议字段（W50·P9）
    },

    # ---- 亚马逊 Amazon ----
    # 出处（W50·P3 拍板值）：https://sellercentral.amazon.com/help/hub/reference/external/G9FUUH87RBNXGKB7
    # 规范要点（Chief #W14 三核准，W50·P4 补齐口径）：背景纯白 RGB(255,255,255)，无阴影渐变纹理；
    # 商品占图 ≥85%；图片 ≥72dpi；最长边 ≥1000 为硬门槛、≥1600 才能启用缩放（不是 2000）；
    # 最长边 ≤10000；推荐 JPEG；Softline Zoom 已关闭；单张 ≤10MB；
    # 禁文字/水印/logo/边框/多余道具。
    "amazon_main_2000": {
        "platform": "亚马逊",
        "scene": "主图 MAIN",
        "width": 2000,
        "height": 2000,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 10 * MB,
        "min_edge": 0,
        "white_bg": True,
        "tip": ("背景纯白无阴影/渐变/纹理，商品占图≥85%；最长边≥1000 硬门槛、"
                "≥1600 才能启用缩放、≤10000；图片需 ≥72dpi；Softline Zoom 已关闭；"
                "禁文字/水印/logo/边框/多余道具"),
        "source": "https://sellercentral.amazon.com/help/hub/reference/external/G9FUUH87RBNXGKB7",
        "updated": "2025-02",
        "hard": {"white_bg": True, "max_bytes": True, "ratio": True,
                 "format": False, "width": False, "height": False},
    },
    "amazon_main_1600": {
        "platform": "亚马逊",
        "scene": "主图 MAIN",
        "width": 1600,
        "height": 1600,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 10 * MB,
        "min_edge": 0,
        "white_bg": True,
        "tip": ("背景纯白无阴影/渐变/纹理，商品占图≥85%；最长边≥1000 硬门槛、"
                "≥1600 才能启用缩放、≤10000；图片需 ≥72dpi；Softline Zoom 已关闭；"
                "禁文字/水印/logo/边框/多余道具"),
        "source": "https://sellercentral.amazon.com/help/hub/reference/external/G9FUUH87RBNXGKB7",
        "updated": "2025-02",
        "hard": {"white_bg": True, "max_bytes": True, "ratio": True,
                 "format": False, "width": False, "height": False},
    },

    # ---- 淘宝 / 天猫（用户 2026-12-22 13:51 指令；共 5 条） ----
    # 出处：用户 2026-12-22 指令（平台速查表）；卖家中心规则中心 https://rule.taobao.com/
    # 统一语义：默认不放大不拉伸，小于该尺寸的原图不会强行放大（放大走高级+二次确认）。
    "taobao_sq_800": {
        "platform": "淘宝",
        "scene": "1:1 主图（合规）",
        "width": 800,
        "height": 800,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 800,
        "white_bg": False,
        "tip": ("1:1 正方形主图合规底线 ≥800×800；默认不放大不拉伸，"
                "小于该尺寸的原图不会强行放大；建议白底、无牛皮癣无水印；"
                "单张体积建议 ≤3MB（非强制，未查到官方规定值）"),
        "source": "https://rule.taobao.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": True, "format": False,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },
    "taobao_34_750x1000": {
        "platform": "淘宝",
        "scene": "3:4 竖图（底线）",
        "width": 750,
        "height": 1000,
        "ratio": "3:4",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 750,
        "white_bg": False,
        "tip": ("3:4 竖图底线 ≥750×1000；默认不放大不拉伸，"
                "小于该尺寸的原图不会强行放大；建议白底、无牛皮癣无水印；"
                "单张体积建议 ≤3MB（非强制，未查到官方规定值）"),
        "source": "https://rule.taobao.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": True, "format": False,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },
    "taobao_sq_1440": {
        "platform": "淘宝",
        "scene": "1:1 主图（建议高清）",
        "width": 1440,
        "height": 1440,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 1440,
        "white_bg": False,
        "tip": ("1:1 正方形主图建议 ≥1440×1440（非硬门槛）；默认不放大不拉伸，"
                "小于该尺寸的原图不会强行放大；普通算法放大可能发虚，"
                "建议准备高清图；无损放大功能在路上；"
                "单张体积建议 ≤3MB（非强制，未查到官方规定值）"),
        "source": "https://rule.taobao.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": False, "format": False,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },
    "taobao_34_1440x1920": {
        "platform": "淘宝",
        "scene": "3:4 竖图（高清）",
        "width": 1440,
        "height": 1920,
        "ratio": "3:4",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 1440,
        "white_bg": False,
        "tip": ("3:4 竖图高清建议 ≥1440×1920（非硬门槛）；默认不放大不拉伸，"
                "小于该尺寸的原图不会强行放大；普通算法放大可能发虚，"
                "建议准备高清图；无损放大功能在路上；"
                "单张体积建议 ≤3MB（非强制，未查到官方规定值）"),
        "source": "https://rule.taobao.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": False, "format": False,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },
    "tmall_main_800": {
        "platform": "天猫",
        "scene": "主图 1:1",
        "width": 800,
        "height": 800,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 800,
        "white_bg": False,
        "tip": ("天猫主图 1:1 正方形 ≥800×800；默认不放大不拉伸，"
                "小于该尺寸的原图不会强行放大；建议白底、无牛皮癣无水印"),
        "source": "https://rule.tmall.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": True, "format": False,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },

    # ---- 京东（用户 2026-12-22 13:49/13:52 指令；2 条） ----
    # 出处：用户 2026-12-22 指令；商家帮助中心 https://help.jd.com/
    "jd_main_800": {
        "platform": "京东",
        "scene": "主图 1:1",
        "width": 800,
        "height": 800,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 800,
        "white_bg": False,
        "tip": ("京东主图 1:1 正方形 ≥800×800；默认不放大不拉伸，"
                "小于该尺寸的原图不会强行放大；建议白底、无牛皮癣无水印"),
        "source": "https://help.jd.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": True, "format": False,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },
    "jd_main_1000": {
        "platform": "京东",
        "scene": "主图 1:1（推荐，放大镜）",
        "width": 1000,
        "height": 1000,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 1000,
        "white_bg": False,
        "tip": ("京东主图推荐 ≥1000×1000（可启用放大镜，非硬门槛）；"
                "默认不放大不拉伸，小于该尺寸的原图不会强行放大；"
                "普通算法放大可能发虚，建议准备高清图；无损放大功能在路上"),
        "source": "https://help.jd.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": False, "format": False,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },

    # ---- 拼多多（用户 2026-12-22 指令；5 条） ----
    # 出处：用户 2026-12-22 指令（速查表 14:15 补充：白底 480 严格档、活动横图 750×352）；
    # 商家后台帮助中心 https://mms.pinduoduo.com/
    "pdd_main_800": {
        "platform": "拼多多",
        "scene": "主图 1:1",
        "width": 800,
        "height": 800,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 800,
        "white_bg": False,
        "tip": ("拼多多主图 1:1 正方形 ≥800×800（官方底线，建议 1000+）；"
                "默认不放大不拉伸，小于该尺寸的原图不会强行放大；"
                "建议白底、无牛皮癣无水印"),
        "source": "https://mms.pinduoduo.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": True, "format": False,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },
    "pdd_sq_1440": {
        "platform": "拼多多",
        "scene": "方图 1:1 高清",
        "width": 1440,
        "height": 1440,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 1440,
        "white_bg": False,
        "tip": ("拼多多方图 1:1 ≥1440×1440（用户原文写作「16:16」，按 1:1 理解）；"
                "默认不放大不拉伸，小于该尺寸的原图不会强行放大；"
                "普通算法放大可能发虚，建议准备高清图；无损放大功能在路上"),
        "source": "https://mms.pinduoduo.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": False, "format": False,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },
    "pdd_34_750x1000": {
        "platform": "拼多多",
        "scene": "竖图 3:4 长图",
        "width": 750,
        "height": 1000,
        "ratio": "3:4",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 750,
        "white_bg": False,
        "tip": ("拼多多 3:4 长图 ≥750×1000；默认不放大不拉伸，"
                "小于该尺寸的原图不会强行放大；建议白底、无牛皮癣无水印"),
        "source": "https://mms.pinduoduo.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": True, "format": False,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },
    "pdd_white_480": {
        "platform": "拼多多",
        "scene": "白底图 480×480（严格档）",
        "width": 480,
        "height": 480,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 480,
        "white_bg": True,
        "tip": ("拼多多白底图官方硬门槛 480×480：纯白/无logo/无文字/无模特/"
                "无阴影/无拼接/商品居中撑满；不达标不进首页/分类页流量池；"
                "默认不放大不拉伸，小于该尺寸的原图不会强行放大"),
        "source": "https://mms.pinduoduo.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": True, "white_bg": True,
                 "format": False, "width": False, "height": False,
                 "max_bytes": False},
    },
    "pdd_act_750x352": {
        "platform": "拼多多",
        "scene": "活动横图 750×352",
        "width": 750,
        "height": 352,
        "ratio": "750:352",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 352,
        "white_bg": False,
        "tip": ("拼多多活动横图 750×352（百亿补贴/9.9特卖素材位）；"
                "默认不放大不拉伸，小于该尺寸的原图不会强行放大"),
        "source": "https://mms.pinduoduo.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": True, "format": False,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },

    # ---- 快手小店（用户 2026-12-22 速查表新增；2 条） ----
    # 出处：用户 2026-12-22 指令；快手小店商家学习中心 https://school.kwaixiaodian.com/
    "ks_sq_800": {
        "platform": "快手小店",
        "scene": "主图 1:1",
        "width": 800,
        "height": 800,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 2 * MB,
        "min_edge": 800,
        "white_bg": False,
        "tip": ("快手小店 1:1 主图 800×800、≤2MB；建议白底、主体占比≥70%；"
                "默认不放大不拉伸，小于该尺寸的原图不会强行放大"),
        "source": "https://school.kwaixiaodian.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": True, "max_bytes": True,
                 "format": False, "width": False, "height": False,
                 "white_bg": False},
    },
    "ks_34_750x1000": {
        "platform": "快手小店",
        "scene": "3:4 竖图",
        "width": 750,
        "height": 1000,
        "ratio": "3:4",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 375,
        "white_bg": False,
        "tip": ("快手小店 3:4 竖图推荐 750×1000（官方底线 ≥375×500）；"
                "默认不放大不拉伸，小于该尺寸的原图不会强行放大"),
        "source": "https://school.kwaixiaodian.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": True, "format": False,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },

    # ---- 小红书（用户 2026-12-22 速查表新增；2 条） ----
    # 出处：用户 2026-12-22 指令；小红书商家学习中心 https://school.xiaohongshu.com/
    "xhs_sq_800": {
        "platform": "小红书",
        "scene": "主图 1:1",
        "width": 800,
        "height": 800,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 3 * MB,
        "min_edge": 800,
        "white_bg": False,
        "tip": ("小红书 1:1 主图 800×800、≤3MB；建议白底、无牛皮癣无水印；"
                "默认不放大不拉伸，小于该尺寸的原图不会强行放大"),
        "source": "https://school.xiaohongshu.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": True, "max_bytes": True,
                 "format": False, "width": False, "height": False,
                 "white_bg": False},
    },
    "xhs_34_750x1000": {
        "platform": "小红书",
        "scene": "3:4 竖图",
        "width": 750,
        "height": 1000,
        "ratio": "3:4",
        "format": "jpeg",
        "max_bytes": 3 * MB,
        "min_edge": 750,
        "white_bg": False,
        "tip": ("小红书 3:4 竖图 750×1000、≤3MB；建议白底、无牛皮癣无水印；"
                "默认不放大不拉伸，小于该尺寸的原图不会强行放大"),
        "source": "https://school.xiaohongshu.com/（用户 2026-12-22 指令）",
        "updated": "2026-12-22",
        "hard": {"ratio": True, "min_edge": True, "max_bytes": True,
                 "format": False, "width": False, "height": False,
                 "white_bg": False},
    },

    # ---- 抖店（抖音电商） ----
    # 出处：https://school.jinritemai.com/doudian/wap/article/101669
    #       https://school.jinritemai.com/doudian/wap/article/aHKu33ExA3nV
    # 规范要点（Chief #W14 三核准）：
    #   1:1 主图 ≥600×600、≤5MB、仅 png/jpg/jpeg、必须 1:1；
    #   3:4 主图 宽高比 ≥375×500（750×1000 最佳）、≤3MB、jpg/jpeg/png；
    #   3:4 导购图 ≥300×400、建议 600×800；
    #   商详图 宽 620–1290px、高 <2000px、≤5MB；
    #   明确禁止：无牛皮癣、无文字、无水印、无拼接、无变形拉伸。
    "doudian_sq_1500": {
        "platform": "抖店",
        "scene": "1:1 主图",
        "width": 1500,
        "height": 1500,
        "ratio": "1:1",
        "format": "jpeg",
        "max_bytes": 5 * MB,
        "min_edge": 600,
        "white_bg": False,
        "tip": ("仅 png/jpg/jpeg；必须 1:1；≥600×600、≤5MB；"
                "信息流建议 800+，部分类目首图需实物正面图且主图≥3张；"
                "无牛皮癣、无文字、无水印、无拼接、无变形拉伸"),
        "source": "https://school.jinritemai.com/doudian/wap/article/101669",
        "updated": "2026-12",   # W50·P3：2026-12-14 按出处页核准补录（原为空）
        "hard": {"ratio": True, "max_bytes": True, "format": True,
                 "min_edge": True, "width": False, "height": False,
                 "white_bg": False},
    },
    "doudian_34_750x1000": {
        "platform": "抖店",
        "scene": "3:4 主图",
        "width": 750,
        "height": 1000,
        "ratio": "3:4",
        "format": "jpeg",
        "max_bytes": 3 * MB,
        "min_edge": 375,
        "white_bg": False,
        "tip": ("宽高比 ≥375×500（750×1000 最佳）；jpg/jpeg/png、≤3MB；"
                "无牛皮癣、无文字、无水印、无拼接、无变形拉伸"),
        "source": "https://school.jinritemai.com/doudian/wap/article/101669",
        "updated": "2026-12",   # W50·P3：2026-12-14 按出处页核准补录（原为空）
        "hard": {"ratio": True, "max_bytes": True, "format": True,
                 "min_edge": True, "width": False, "height": False,
                 "white_bg": False},
    },
    "doudian_34_guide_600x800": {
        "platform": "抖店",
        "scene": "3:4 导购图",
        "width": 600,
        "height": 800,
        "ratio": "3:4",
        "format": "jpeg",
        "max_bytes": 0,
        "min_edge": 300,
        "white_bg": False,
        "tip": ("≥300×400、建议 600×800；jpg/jpeg/png；"
                "无牛皮癣、无文字、无水印、无拼接、无变形拉伸"),
        "source": "https://school.jinritemai.com/doudian/wap/article/aHKu33ExA3nV",
        "updated": "2026-12",   # W50·P3：2026-12-14 按出处页核准补录（原为空）
        "hard": {"ratio": True, "format": True, "min_edge": True,
                 "width": False, "height": False, "max_bytes": False,
                 "white_bg": False},
    },
    "doudian_detail_1290": {
        "platform": "抖店",
        "scene": "商详图",
        "width": 1290,
        "height": 2000,          # 高 2000 封顶（官方为 高 <2000px，Chief 核准按封顶填）
        "ratio": "",
        "format": "jpeg",
        "max_bytes": 5 * MB,
        "min_edge": 620,
        "white_bg": False,
        "tip": ("宽 620–1290px、高 <2000px、≤5MB；"
                "无牛皮癣、无文字、无水印、无拼接、无变形拉伸"),
        "source": "https://school.jinritemai.com/doudian/wap/article/101669",
        "updated": "2026-12",   # W50·P3：2026-12-14 按出处页核准补录（原为空）
        # 宽上限 1290 / 高 <2000 是建议值（超出平台自动裁剪，绝不拦截——
        # design/功能规划.md:106「抖店商详图 620–1290 为 hard=False」）；
        # 宽下限 620（min_edge）与 ≤5MB 是硬要求。
        "hard": {"min_edge": True, "max_bytes": True, "format": True,
                 "width": False, "height": False, "white_bg": False},
    },
}

# 允许白底要求的目标格式（白底 = 把透明压到白，这些格式都能表达背景色）。
# 「白底要求与格式不冲突」的校验口径见 validate()。
WHITE_OK_FORMATS = {"jpeg", "jpg", "png", "webp", "bmp", "tiff", "gif"}


class PresetError(ValueError):
    """预设 key 不存在或数据不合法。"""


def get(key: str) -> dict:
    """取一个预设条目的副本；不存在时报 PresetError。"""
    p = PLATFORMS.get(key)
    if p is None:
        raise PresetError(f"未知的平台预设：{key}")
    out = dict(p)
    out["key"] = key
    return out


def keys() -> list[str]:
    return list(PLATFORMS.keys())


def grouped(extra: dict[str, dict] | None = None) -> dict[str, list[str]]:
    """
    按 GROUP_ORDER 分组返回 {组名: [key, ...]}。
    ``extra``：app 层注入的自定义预设 {key: 条目}，归入「自定义」组。
    """
    out: dict[str, list[str]] = {g: [] for g in GROUP_ORDER}
    for key, p in PLATFORMS.items():
        out.setdefault(p["platform"], []).append(key)
    for key in (extra or {}):
        out["自定义"].append(key)
    return out


def ratio_tuple(p: dict) -> tuple[int, int]:
    """把 '1:1' / '3:4' 解析成 (w, h)；无比例返回 (0, 0)。"""
    r = (p.get("ratio") or "").strip()
    if not r:
        return 0, 0
    try:
        a, b = r.split(":")
        aw, bh = int(a), int(b)
        if aw <= 0 or bh <= 0:
            return 0, 0
        return aw, bh
    except (ValueError, AttributeError):
        return 0, 0


def params_for(key: str, custom: dict | None = None) -> dict:
    """
    把预设翻译成「界面参数字典」（app 层接线用，不含任何 Qt）。

    返回字段：
        format        目标格式（"" = 不改界面现有选择）
        width/height  指定输出分辨率（0 = 不指定）
        max_bytes     目标体积（0 = 不启用）
        min_edge      最短边提示阈值（0 = 无）
        white_bg      是否强制白底
        fit_needed    目标比例与「是否需要比例适配」相关（有 width/height 即 True）
        tip/source/updated  展示与溯源
    """
    p = get(key) if key in PLATFORMS else (custom or {}).get(key)
    if p is None:
        raise PresetError(f"未知的平台预设：{key}")
    return {
        "key": key,
        "format": p.get("format") or "",
        "width": int(p.get("width") or 0),
        "height": int(p.get("height") or 0),
        "max_bytes": int(p.get("max_bytes") or 0),
        "min_edge": int(p.get("min_edge") or 0),
        "white_bg": bool(p.get("white_bg")),
        "fit_needed": bool(p.get("width") and p.get("height")),
        "tip": p.get("tip") or "",
        "source": p.get("source") or "",
        "updated": p.get("updated") or "",
        "scene": p.get("scene") or "",
        "platform": p.get("platform") or "",
    }


def validate() -> list[str]:
    """
    数据合法性检查，返回错误列表（空 = 全部合法）。
    test.py 的「预设数据合法性」用例直接跑这个：
    宽高为正、最大字节合理、白底要求与格式不冲突、格式必须是真实格式、
    比例字段可解析、出处必须带 URL。
    """
    errs: list[str] = []
    if not PLATFORMS:
        errs.append("PLATFORMS 为空")
    for key, p in PLATFORMS.items():
        w, h = int(p.get("width") or 0), int(p.get("height") or 0)
        mb = int(p.get("max_bytes") or 0)
        me = int(p.get("min_edge") or 0)
        # 通用组允许 0（不指定尺寸）；其余条目宽高必须为正
        if p.get("platform") != "通用" and (w <= 0 or h <= 0):
            errs.append(f"{key}: 宽高必须为正（{w}×{h}）")
        if w < 0 or h < 0:
            errs.append(f"{key}: 宽高不能为负（{w}×{h}）")
        if mb < 0 or (mb and mb < 1024) or mb > 100 * 1024 * 1024:
            errs.append(f"{key}: 最大字节不合理（{mb}）")
        if me < 0 or me > 100000:
            errs.append(f"{key}: 最短边不合理（{me}）")
        fmt = p.get("format") or ""
        if fmt and fmt not in WHITE_OK_FORMATS:
            errs.append(f"{key}: 目标格式 {fmt} 不在支持列表")
        if p.get("white_bg") and fmt and fmt not in WHITE_OK_FORMATS:
            errs.append(f"{key}: 白底要求与格式 {fmt} 冲突")
        if p.get("ratio") and ratio_tuple(p) == (0, 0):
            errs.append(f"{key}: 比例字段无法解析（{p.get('ratio')!r}）")
        src = p.get("source") or ""
        if p.get("platform") != "通用" and not src.startswith("http"):
            errs.append(f"{key}: 缺少出处 URL")
        if not (p.get("tip") or ""):
            errs.append(f"{key}: 缺少禁止项提示")
    return errs
