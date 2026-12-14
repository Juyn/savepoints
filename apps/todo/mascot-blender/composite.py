"""Put a transparent Pompon render on a soft background with a ground shadow: python3 composite.py in.png out.png"""
import sys
from PIL import Image, ImageDraw, ImageFilter

src = Image.open(sys.argv[1]).convert('RGBA')
w, h = src.size
bg = Image.new('RGBA', (w, h), (243, 237, 255, 255))
shadow = Image.new('L', (w, h), 0)
ImageDraw.Draw(shadow).ellipse((w * 0.27, h * 0.80, w * 0.73, h * 0.86), fill=110)
shadow = shadow.filter(ImageFilter.GaussianBlur(w * 0.02))
bg.paste((40, 30, 70, 255), (0, 0), shadow)
bg.alpha_composite(src)
bg.convert('RGB').save(sys.argv[2])
