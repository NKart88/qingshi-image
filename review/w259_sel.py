import sys, traceback
sys.path.insert(0, r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool")
import test_gui as t
names = ["test_w254_float_capsule_about","test_w255_bar_baseline","test_w250_float_icons","test_w242_info_panel_and_crop_pairs","test_w237_info_panel_no_jitter","test_w238_dirty_chip_radius","test_w238_theme_entries","test_w132_rev3_visual","test_w245_chip_follows_filename","test_w259_style_baseline"]
fails=[]
for n in names:
    try:
        getattr(t,n)(); print("PASS", n, flush=True)
    except Exception as e:
        fails.append((n, repr(e))); print("FAIL", n, repr(e), flush=True); traceback.print_exc()
print("SEL_SUMMARY", len(fails), fails)
