import re
import pathlib

cb = {}
for f in pathlib.Path("app").rglob("*.py"):
    txt = f.read_text(encoding="utf-8")
    for m in re.finditer(r'callback_data\s*=\s*f?["\']([^"\']+)["\']', txt):
        cb.setdefault(m.group(1), set()).add(f.name)
    for m in re.finditer(r'F\.data\s*==\s*["\']([^"\']+)["\']', txt):
        cb.setdefault(m.group(1), set()).add("handler:" + f.name)

for k in sorted(cb):
    print(f"{k:35} {sorted(cb[k])}")

# duplicate handler checks
from collections import Counter
cs = Counter()
for f in pathlib.Path("app").rglob("*.py"):
    txt = f.read_text(encoding="utf-8")
    for m in re.finditer(r'F\.data\s*==\s*["\']([^"\']+)["\']', txt):
        cs[m.group(1)] += 1
print("\nDUPLICATE F.data == handlers:", [k for k, v in cs.items() if v > 1])
