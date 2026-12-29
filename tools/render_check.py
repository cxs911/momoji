# -*- coding: utf-8 -*-
import os, subprocess, sys
from PIL import Image, ImageDraw

BASE = r"D:/workbuddy/2026-06-26-12-28-54"
EXT = os.path.join(BASE, ".workbuddy", "_extract")
APP = os.path.join(BASE, "momoji_app")
EDGE = r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
OUT = os.path.join(EXT, "check")
os.makedirs(OUT, exist_ok=True)

order = [x.strip() for x in open(os.path.join(EXT, "screen_order.txt"), encoding="utf-8") if x.strip()]
src = open(os.path.join(APP, "index.html"), encoding="utf-8").read()
old = "go(byId[init] ? init : '2:3', false);"
assert old in src

targets = sys.argv[1:] if len(sys.argv) > 1 else order[:6]
imgs = []
for sid in targets:
    tmp = os.path.join(APP, "_render_tmp.html")
    patch = "#stage{position:fixed!important;left:0!important;top:0!important;transform:none!important;box-shadow:none!important;border-radius:0!important}"
    html = src.replace(old, "go('%s', false);" % sid).replace("</style>", patch + "</style>")
    open(tmp, "w", encoding="utf-8").write(html)
    png = os.path.join(OUT, sid.replace(":", "_") + ".png")
    subprocess.run([
        EDGE, "--headless", "--disable-gpu", "--hide-scrollbars",
        "--window-size=375,812", "--screenshot=" + png,
        "file:///" + tmp.replace("\\", "/")
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    im = Image.open(png).convert("RGB").crop((0, 0, 375, 812))
    imgs.append((sid, im))
os.remove(os.path.join(APP, "_render_tmp.html"))

# build contact sheet 3 columns
cols = 3
cw, ch = 375, 812
rows = (len(imgs) + cols - 1) // cols
sheet = Image.new("RGB", (cols * cw, rows * (ch + 28)), "#EFE6D8")
d = ImageDraw.Draw(sheet)
for i, (sid, im) in enumerate(imgs):
    cx = (i % cols) * cw
    cy = (i // cols) * (ch + 28)
    sheet.paste(im, (cx, cy + 28))
    d.rectangle((cx, cy, cx + cw, cy + 28), fill="#FFFAF0")
    d.text((cx + 8, cy + 8), sid, fill="#333333")
sheet.save(os.path.join(OUT, "sheet.png"))
print("saved", os.path.join(OUT, "sheet.png"), len(imgs))
