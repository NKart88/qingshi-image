# -*- coding: utf-8 -*-
"""W235 探针：按 stage02 的路径逐步打点，确认阻塞点。"""
import os
import sys
import time
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w235_site_shots as S  # noqa: E402

from PySide6.QtGui import QPixmap, QImage  # noqa: E402

win = S.new_main(w=1440, h=810)
win._goto_page(0)
S.pump(14)
S.wait(300)
print("win %dx%d" % (win.width(), win.height()), flush=True)
mp4 = os.path.join(S.OUT, "02-probe.mp4")
cmd = ["ffmpeg", "-y", "-loglevel", "error",
       "-f", "rawvideo", "-pix_fmt", "rgba", "-s", "1440x810",
       "-r", "20", "-i", "-",
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
       "-preset", "medium", "-movflags", "+faststart", "-an", mp4]
errf = open(os.path.join(HERE, "w235_pipe_stage_probe_ff.log"), "wb")
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errf)
print("ffmpeg started", flush=True)
for i in range(8):
    print("frame", i, "start %.2f" % (time.time() % 100), flush=True)
    pm = QPixmap(1440, 810)
    win.render(pm)
    print("rendered", i, flush=True)
    im = pm.toImage().convertToFormat(QImage.Format_RGBA8888)
    print("toImage", i, len(im.constBits().tobytes()), flush=True)
    proc.stdin.write(im.constBits().tobytes())
    proc.stdin.flush()
    print("written", i, flush=True)
    t_end = time.time() + 0.05
    while time.time() < t_end:
        S.app.processEvents()
        time.sleep(0.002)
    print("waited", i, flush=True)
proc.stdin.close()
try:
    rc = proc.wait(timeout=15)
except Exception:
    proc.kill()
    rc = "timeout"
print("rc", rc, "size", os.path.getsize(mp4) if os.path.exists(mp4) else 0)
errf.close()
print(open(os.path.join(HERE, "w235_pipe_stage_probe_ff.log"),
           encoding="utf-8", errors="replace").read()[-500:])
win.close()
