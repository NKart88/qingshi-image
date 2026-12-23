import io, re

def rep(src, dst, pairs):
    s = io.open(src, encoding="utf-8").read()
    for a, b in pairs:
        s = s.replace(a, b)
    io.open(dst, "w", encoding="utf-8", newline="\n").write(s)
    print("wrote", dst)

rep(r"review\w248_iss_static_check.py", r"review\w259_iss_static_check.py", [
    ('OUT_DIR = os.path.join(HERE, "w248")', 'OUT_DIR = os.path.join(HERE, "w259")'),
    ('W248：版本号 1.4.2 静态核验', 'W259：版本号 1.4.3 静态核验'),
    ('1.4.2', '1.4.3'),
])
rep(r"review\w248_pkg_smoke.py", r"review\w259_pkg_smoke.py", [
    ('W248 1.4.2 包内代码冒烟', 'W259 1.4.3 包内代码冒烟'),
    ('dist_142', 'dist_143'),
    ('w248_pkg_smoke.pyz', 'w259_pkg_smoke.pyz'),
    ('"design.theme_switch", "design.interaction",',
     '"design.theme_switch", "design.interaction", "design.titlebar",'),
    ('48 条断言', '52 条断言'),
])
rep(r"review\w248_real_launch.py", r"review\w259_real_launch.py", [
    ('W248 1.4.2 真实启动冒烟（dist_142 独立目录', 'W259 1.4.3 真实启动冒烟（dist_143 独立目录'),
    ('dist_142', 'dist_143'),
    ('W248_REAL_SMOKE', 'W259_REAL_SMOKE'),
])
