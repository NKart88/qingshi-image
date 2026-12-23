from PIL import Image
import glob, os, time
p=r'C:\Users\82389\.dsh\attachments\v1\objects'
for f in sorted(glob.glob(p+r'\*\*'), key=os.path.getmtime):
    t=time.strftime('%H:%M:%S', time.localtime(os.path.getmtime(f)))
    if t < '10:56:00' or t > '11:08:00': continue
    try:
        im=Image.open(f)
        print(t, im.size, os.path.basename(f)[:16], os.path.getsize(f))
    except Exception as e:
        print(t,'ERR',e)
