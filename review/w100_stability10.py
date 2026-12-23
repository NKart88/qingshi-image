# W100 用例 10 连跑计时（红灯纪律：稳定后连跑 10 次 exit=0）
import subprocess
import sys
import time

ok = 0
fails = []
times = []
for i in range(1, 11):
    t0 = time.time()
    r = subprocess.run(
        [sys.executable, "-c", "import test_gui; test_gui.test_w100_dim_result()"],
        cwd=r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool",
    )
    dt = time.time() - t0
    times.append(round(dt, 1))
    if r.returncode == 0:
        ok += 1
    else:
        fails.append("run%d=%d" % (i, r.returncode))
    print("run%d exit=%d t=%.1fs" % (i, r.returncode, dt), flush=True)
print("OK=%d/10 FAILS=%s" % (ok, ",".join(fails)))
print("TIMES=" + ",".join(str(t) for t in times))
sys.exit(0 if ok == 10 else 1)
