from PIL import Image
for n in ("lockup-v-light.png","lockup-v-dark.png"):
    im=Image.open("assets/brand/"+n).convert("RGBA")
    w,h=im.size
    print(n, im.size, "corners", [im.getpixel(p) for p in ((0,0),(w-1,0),(0,h-1),(w-1,h-1),(w//2,5),(w//2,h//2))])
    a=im.getchannel("A")
    print(" alpha extrema", a.getextrema(), "opaque ratio", round(sum(1 for v in a.getdata() if v>250)/(w*h),3))
