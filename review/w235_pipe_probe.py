# -*- coding: utf-8 -*-
"""W235 探针：python 写 raw RGBA 帧进 ffmpeg stdin 是否会被阻塞。"""
import os
import sys
import time
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
mp4 = os.path.join(HERE, "w235_pipe_probe.mp4")
cmd = [sys.executable.replace("python.exe", "ffmpeg.exe")] if False else [
    "ffmpeg", "-y", "-loglevel", "error",
    "-f", "rawvideo", "-pix_fmt", "rgba", "-s", "1440x810", "-r", "20",
    "-i", "pipe:0",
    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
    "-preset", "veryfast", "-an", mp4]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
frame = bytes([0, 0, 0, 255]) * (1440 * 810)
print("frame bytes", len(frame), flush=True)
t0 = time.time()
for i in range(10):
    proc.stdin.write(frame)
    proc.stdin.flush()
    print("wrote", i, "%.2fs" % (time.time() - t0), flush=True)
proc.stdin.close()
print("closed", flush=True)
try:
    rc = proc.wait(timeout=15)
except Exception:
    proc.kill()
    rc = "timeout"
err = proc.stderr.read().decode("utf-8", "replace")[-500:]
print("rc", rc, "size", os.path.getsize(mp4) if os.path.exists(mp4) else 0)
print("err", err)
