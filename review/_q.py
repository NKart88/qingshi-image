import sys
sys.path.insert(0, r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool")
from PySide6.QtWidgets import QApplication
app=QApplication(sys.argv)
import viewer as V
lines=V._bar_qss().splitlines()
for i,ln in enumerate(lines):
    if "border-radius: 8px" in ln:
        print("---",i)
        print("\n".join(lines[max(0,i-8):i+2]))
