import sys, os
sys.path.insert(0, os.getcwd())
import presets, fit
print("validate:", presets.validate())
g = presets.grouped()
print("groups:", {k: len(v) for k, v in g.items()})
print("total:", len(presets.keys()))
new = sum(len(g[k]) for k in ("淘宝","天猫","京东","拼多多","快手小店","小红书"))
print("new:", new)
for k in presets.keys():
    p = presets.get(k)
    if k == "generic":
        continue
    assert p["width"] > 0 and p["height"] > 0, k
    assert p["updated"] == "2026-12-22" or p["platform"] in ("亚马逊", "抖店"), k
    assert p["source"].startswith("http"), k
print("no-upscale 800->1440:", fit.clamp_no_upscale(800, 800, 1440, 1440))
print("no-upscale 800->1920:", fit.clamp_no_upscale(800, 800, 1440, 1920))
print("no-upscale 800->1440x1440 pdd:", fit.clamp_no_upscale(800, 800, 1440, 1440))
print("phrase ok:", all("不会强行放大" in presets.get(k)["tip"] for k in ("taobao_sq_1440","taobao_34_1440x1920","jd_main_1000","pdd_sq_1440","ks_sq_800","xhs_34_750x1000")))
