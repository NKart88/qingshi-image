from PIL import Image, ExifTags, JpegImagePlugin
import PIL

print("PIL", PIL.__version__)
im = Image.new("RGB", (64, 48), (200, 30, 30))
im.save("review/_probe_q90.jpg", quality=90)
im2 = Image.open("review/_probe_q90.jpg")
print("layer", im2.layer)
print("quant keys", list(im2.quantization.keys()))
print("q0", list(im2.quantization[0])[:16])
print("sampling", JpegImagePlugin.get_sampling(im2))
print("info keys", list(im2.info.keys()))
e = Image.Exif()
print([m for m in dir(e) if "ifd" in m.lower()])
print("IFD attrs", [a for a in dir(ExifTags) if "IFD" in a])
print("IFD", getattr(ExifTags, "IFD", None))
if hasattr(ExifTags, "IFD"):
    print(list(ExifTags.IFD))
print("_ifds", getattr(e, "_ifds", "none"))
print("exif file", open("review/_probe_q90.jpg", "rb").read(20))
