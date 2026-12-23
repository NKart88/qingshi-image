import io, os, sys
os.chdir(os.path.join(os.path.dirname(__file__), ".."))
keys = ["选择文件夹", "进入批量", "emptyCard\"", "emptyDrop", "emptyBrand",
        "empty_shortcuts", "最近打开", "emptyRecent"]
for f in ["test_gui.py", "test.py", "app.py", "editor_ui.py",
          "review/w131_red_green.py"]:
    if not os.path.exists(f):
        continue
    s = io.open(f, encoding="utf-8", errors="replace").read().splitlines()
    for i, l in enumerate(s, 1):
        if any(k in l for k in keys) and "emptyCardBtn" not in l:
            print(f, i, l.strip()[:130])
