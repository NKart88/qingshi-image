import sys, os, traceback
sys.path.insert(0, os.getcwd())
import test_gui as t
fail = 0
for name in ("test_w105_long_image_fit", "test_w134_rev5_editor_polish"):
    try:
        getattr(t, name)()
        print("PASS", name)
    except Exception:
        fail += 1
        print("FAIL", name)
        traceback.print_exc()
sys.exit(fail)
