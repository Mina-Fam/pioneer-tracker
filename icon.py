"""Draws icon.ico: a map pin over a factory line. Needs Pillow."""
from PIL import Image, ImageDraw
S = 1024; im = Image.new('RGBA', (S, S)); d = ImageDraw.Draw(im)
d.rounded_rectangle((40, 40, S - 40, S - 40), 200, fill='#1b1d2a', outline='#383c4d', width=24)
for x, h in ((190, 150), (330, 230), (470, 110), (610, 190), (750, 270)): d.rounded_rectangle((x, 840 - h, x + 90, 840), 18, fill='#3f455c')
d.polygon(((362, 440), (662, 440), (512, 720)), fill='#e8a66c'); d.ellipse((332, 170, 692, 530), fill='#e8a66c'); d.ellipse((432, 270, 592, 430), fill='#1b1d2a')
im.resize((256, 256), Image.LANCZOS).save('icon.ico', sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
