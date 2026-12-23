import sys; sys.path.insert(0, ".")
import presets
ks = presets.keys()
print("count", len(ks)); print(ks); print(presets.GROUP_ORDER); print("validate errors:", len(presets.validate()))
for k, v in presets.grouped().items():
    print(k, len(v), v)
