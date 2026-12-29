# -*- coding: utf-8 -*-
"""生成 momoji 应用图标：豆沙粉底 + 最新 wink 表情，输出多尺寸 PNG 与 SVG。

用法：python tools/make_icons.py
输出：icons/*.png、icons/wink.svg
"""
import os, subprocess, shutil

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDGE = r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"

PINK = "#E8A8B8"

# 最新 wink 表情：56x56 坐标系（一只睁眼、一只眨眼、微笑）
WINK = (
    '<circle cx="14" cy="19" r="4.2" fill="#FFFFFF"/>'
    '<path d="M31 21C34 14.5 42 14.5 45 21" stroke="#FFFFFF" stroke-width="3.8" '
    'stroke-linecap="round" fill="none"/>'
    '<path d="M13 33C19 46 37 46 43 33" stroke="#FFFFFF" stroke-width="3.8" '
    'stroke-linecap="round" fill="none"/>'
)


def build_svg(size=80, scale=1.3, radius=20, padding=0.0):
    """生成带 viewBox 的完整图标 SVG 字符串。

    size   输出画布尺寸
    scale  表情放大倍数
    radius 圆角半径
    padding 四周留白比例（maskable 用）
    """
    face = 56 * scale
    tx = (size - face) / 2
    ty = (size - face) / 2
    inner = size - padding * 2
    s = inner / size
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="{sz}" height="{sz}" '
        'viewBox="0 0 {sz} {sz}">'
        '<rect width="{sz}" height="{sz}" rx="{r}" ry="{r}" fill="{pink}"/>'
        '<g transform="translate({tx},{ty}) scale({sc})">{wink}</g>'
        '</svg>'
    ).format(sz=size, r=radius, pink=PINK, tx=round(tx, 3), ty=round(ty, 3),
             sc=scale, wink=WINK)


def render(svg_text, size, out_path, bg="transparent"):
    tmp = os.path.join(BASE, "_icon_tmp")
    os.makedirs(tmp, exist_ok=True)
    page = os.path.join(tmp, "page.html")
    open(page, "w", encoding="utf-8").write(
        "<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
        "html,body{margin:0;padding:0;width:%dpx;height:%dpx;overflow:hidden;background:%s}"
        "svg{display:block;width:%dpx;height:%dpx}"
        "</style></head><body>%s</body></html>" % (size, size, bg, size, size, svg_text)
    )
    subprocess.run(
        [EDGE, "--headless", "--disable-gpu", "--hide-scrollbars",
         "--default-background-color=00000000", "--virtual-time-budget=1500",
         "--window-size=%d,%d" % (size, size), "--screenshot=" + out_path,
         "file:///" + page.replace("\\", "/")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    shutil.rmtree(tmp, ignore_errors=True)


def main():
    icon_dir = os.path.join(BASE, "icons")
    os.makedirs(icon_dir, exist_ok=True)

    # 标准图标（表情放大 1.3 倍，底色不变）
    std = build_svg(size=80, scale=1.3, radius=20)
    open(os.path.join(icon_dir, "wink.svg"), "w", encoding="utf-8").write(std)

    # maskable：四周留 12% 安全边距，避免被系统裁掉
    mask = build_svg(size=80, scale=1.05, radius=0)
    open(os.path.join(icon_dir, "wink-maskable.svg"), "w", encoding="utf-8").write(mask)

    for size in (180, 192, 512):
        render(std, size, os.path.join(icon_dir, "icon-%d.png" % size))
        print("icon-%d.png" % size, os.path.getsize(os.path.join(icon_dir, "icon-%d.png" % size)))
    render(mask, 512, os.path.join(icon_dir, "maskable-512.png"))
    print("maskable-512.png", os.path.getsize(os.path.join(icon_dir, "maskable-512.png")))


if __name__ == "__main__":
    main()
