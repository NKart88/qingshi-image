from PIL import Image
import glob, os, time
p=r'C:\Users\82389\.dsh\attachments\v1\objects'
for f in sorted(glob.glob(p+r'\*\*'), key=os.path.getmtime):
    t=time.strftime('%H:%M:%S', time.localtime(os.path.getmtime(f)))
    if t < '11:05:00' or t > '11:40:00': continue
    try:
        im=Image.open(f)
        print(t, im.size, os.path.basename(f)[:16], os.path.getsize(f))
    except Exception: pass
