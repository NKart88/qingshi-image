from PIL import Image
import glob, os
for f in glob.glob('assets/brand/lockup-v-*.png'):
    im=Image.open(f)
    print(f, im.size, im.mode, os.path.getsize(f))
    if im.mode in ('RGBA','LA'):
        px=im.convert('RGBA')
        corners=[px.getpixel((0,0)),px.getpixel((im.width-1,0)),px.getpixel((0,im.height-1)),px.getpixel((im.width-1,im.height-1))]
        print(' corners',corners)
        print(' alpha min/max', min(px.getchannel('A').getdata()), max(px.getchannel('A').getdata()))
    else:
        print(' corner', im.getpixel((0,0)))
