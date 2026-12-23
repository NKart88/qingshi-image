import sys
sys.path.insert(0, r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool")
from design import tokens, tokens_light
for k in ("bg-sunken","fg-muted","fg-2","fg","bg-input-hover","brand","brand-hover","brand-pressed","line","fg-strong"):
    print(k, tokens.COLORS.get(k), "|", tokens_light.COLORS.get(k))
print("font-family:", tokens.FONTS["font-family"], "fw-medium:", tokens.FONTS["fw-medium"])
