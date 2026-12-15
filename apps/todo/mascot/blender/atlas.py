from pathlib import Path
import os

os.chdir(Path(__file__).resolve().parent)
Path("build").mkdir(exist_ok=True)
from PIL import Image
import json, base64

a = Image.new("RGBA", (2816, 2304))
d = {}
for i, n in enumerate(
    ["turn" + str(i) for i in range(12)]
    + ["eye", "hand", "shoe", "blush", "star", "leaf0", "leaf1"]
):
    im = Image.open("build/" + n + ".png")
    box = im.getbbox()
    print(n, box)
    if i < 12:
        x = i % 4 * 704
        y = i // 4 * 704
        box = (164, 164, 860, 860)
    else:
        x = (i - 12) * 220
        y = 2112
        box = tuple(v + (-3 if j < 2 else 3) for j, v in enumerate(box))
    im = im.crop(box)
    a.paste(im, (x, y))
    d[n] = [x, y, *im.size]
a.save("build/a.webp", quality=93, method=4)
open("build/data", "w").write(
    "const rects="
    + json.dumps(d)
    + '\nconst atlas="data:image/webp;base64,'
    + base64.b64encode(open("build/a.webp", "rb").read()).decode()
    + '"\n'
)
module = Path("atlas-runtime.js").read_text() + "\n" + Path("build/data").read_text()
Path("build/mascot.js").write_text(module)
