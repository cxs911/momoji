# -*- coding: utf-8 -*-
"""Generate a pixel-faithful single-HTML app from Ardot canvas node trees + layout bounds.

用法：
    python tools/generate_app.py

依赖：
    .workbuddy/_extract/  —— 画布节点树与布局数据（由 Ardot 导出）
输出：
    index.html            —— 应用本体
"""
import json, os, html, re

# 仓库根目录（tools/ 的上一级），可在任意机器上运行
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT = os.path.join(BASE, ".workbuddy", "_extract")
OUT = os.path.join(BASE, "index.html")

# ---------- Load canvas trees ----------
trees = {}
for batch in ["A", "B", "C"]:
    with open(os.path.join(EXT, "trees%s.jsonl" % batch), encoding="utf-8") as f:
        for line in f.read().splitlines()[1:]:
            if not line.strip():
                continue
            n = json.loads(line)
            trees[n["id"]] = n

# ---------- Load absolute layout bounds ----------
bounds = {}
for batch in ["A", "B", "C"]:
    data = json.load(open(os.path.join(EXT, "layouts%s.json" % batch), encoding="utf-8"))
    def collect(node):
        b = node.get("bounds")
        if b:
            bounds[node["id"]] = b
        for c in node.get("children", []):
            collect(c)
    for item in data:
        for screen in item:
            collect(screen)

svg_map = json.load(open(os.path.join(EXT, "svg_map.json"), encoding="utf-8"))
icon_ids = set(svg_map.keys())

with open(os.path.join(EXT, "screen_order.txt"), encoding="utf-8") as f:
    screen_order = [x.strip() for x in f if x.strip()]

# ---------- Helpers ----------
def rgb(c):
    return "#%02X%02X%02X" % (
        max(0, min(255, round(c.get("r", 0) * 255))),
        max(0, min(255, round(c.get("g", 0) * 255))),
        max(0, min(255, round(c.get("b", 0) * 255))),
    )

def fill_css(fills):
    if not fills:
        return ""
    f = fills[0]
    if f.get("visible") is False:
        return ""
    if f.get("type") == "SOLID":
        c = f.get("color", {})
        a = f.get("opacity", 1)
        hexv = rgb(c)
        if a < 1:
            r = int(hexv[1:3], 16); g = int(hexv[3:5], 16); b = int(hexv[5:7], 16)
            return "rgba(%d,%d,%d,%s)" % (r, g, b, round(a, 4))
        return hexv
    if f.get("type") == "GRADIENT_LINEAR":
        stops = f.get("gradientStops", [])
        parts = []
        for s in stops:
            col = s.get("color", {})
            hexv = rgb(col)
            al = col.get("a", 1)
            if al < 1:
                r = int(hexv[1:3], 16); g = int(hexv[3:5], 16); b = int(hexv[5:7], 16)
                colv = "rgba(%d,%d,%d,%s)" % (r, g, b, round(al, 4))
            else:
                colv = hexv
            parts.append("%s %d%%" % (colv, round(s.get("position", 0) * 100)))
        tr = f.get("gradientTransform", [[1, 0, 0], [0, 1, 0]])
        direction = "to right" if tr[0][0] >= 0 else "to left"
        return "linear-gradient(%s, %s)" % (direction, ", ".join(parts))
    return ""

def stroke_css(strokes):
    if not strokes:
        return ""
    s = strokes[0]
    if s.get("visible") is False:
        return ""
    col = s.get("color", {})
    a = s.get("opacity", 1)
    hexv = rgb(col)
    if a < 1:
        r = int(hexv[1:3], 16); g = int(hexv[3:5], 16); b = int(hexv[5:7], 16)
        hexv = "rgba(%d,%d,%d,%s)" % (r, g, b, round(a, 4))
    w = s.get("strokeWeight", 1)
    return "1px solid %s" % hexv if w is None else "%spx solid %s" % (w, hexv)

def weight(style):
    return {"Regular": 400, "Medium": 500, "Bold": 700, "Semi Bold": 600}.get(style, 400)

def num(v):
    if isinstance(v, (int, float)):
        return round(float(v), 3)
    return 0

# ---------- Render node tree ----------
def centered_button_text(n, p, b, pb):
    """Canvas flex-centers chip/button labels; export must center them inside the pill."""
    if n.get("type") != "TEXT" or p is None or not b or not pb:
        return False
    if pb["height"] > 56 or pb["width"] > 343:
        return False
    if len(p.get("children", [])) != 1:
        return False
    pn = p.get("name", "")
    nn = n.get("name", "")
    if nn.startswith("分类角标"):
        return False
    if pn.startswith(("日期 ", "步骤行", "食材行", "封面", "品牌", "模块", "标语")) or pn.endswith("输入"):
        return False
    if n.get("textAlignHorizontal") == "CENTER":
        return True
    return any(k in pn for k in ("标签", "工具", "按钮", "切换", "选中", "未选", "周期", "合集", "分类"))

# ---------- Food module data (categories, collections, cards) ----------
FOOD_DATA = {
    "2:279": {
        "cats": ["全部", "火锅", "炒菜", "漂亮饭", "小摊", "酒"],
        "cols": ["全部合集", "周末探店", "一人食", "待复刻"],
        "cards": [("小摊", "一人食"), ("漂亮饭", "周末探店"), ("火锅", "周末探店")],
        "card_target": "2:754", "new_target": "2:641",
    },
    "8:2": {
        "cats": ["全部", "家常菜", "汤羹", "快手菜", "烘焙", "早餐"],
        "cols": ["全部合集", "一人食", "待复刻", "周末探店"],
        "cards": [("家常菜", "一人食"), ("汤羹", "待复刻"), ("烘焙", "一人食")],
        "card_target": "2:698", "new_target": "2:698",
    },
}
FOOD_ATTR = {}
FOOD_HOT = {}
FOOD_SIDE = {}
for _sid, _d in FOOD_DATA.items():
    _attrs, _hot = {}, []
    for _i, _v in enumerate(_d["cats"]):
        _attrs["分类标签 %d" % _i] = 'data-cat-opt="%s"' % _v
        _hot.append(("分类标签 %d" % _i, "cat", _v))
    for _i, (_c, _o) in enumerate(_d["cards"]):
        _attrs["食录卡片 %d" % _i] = 'data-food-card="%d" data-food-cat="%s" data-food-col="%s"' % (_i, _c, _o)
        _hot.append(("食录卡片 %d" % _i, "go", _d["card_target"]))
    _mode = "探店记" if _sid == "2:279" else "自制谱"
    _hot += [
        ("分类标题", "toast", "分类单选 · 当前：" + _mode),
        ("新建分类", "toast", "新建自定义分类"),
        ("搜索框", "go", "2:818"),
        ("悬浮新建", "go", _d["new_target"]),
    ]
    FOOD_ATTR[_sid] = _attrs
    FOOD_HOT[_sid] = _hot
    FOOD_SIDE[_sid] = [(_v, sum(1 for _c, _o in _d["cards"] if _o == _v)) for _v in _d["cols"]]

def col_side_html(sid):
    """Custom collections now live in a collapsible right-edge sidebar (replaces the old bottom strip)."""
    entries = FOOD_SIDE.get(sid)
    if not entries:
        return ""
    items = []
    for cname, cnt in entries:
        if cname == "全部合集":
            continue
        items.append(
            '<button class="col-item" data-col-opt="%s"><i class="col-chk"></i>'
            '<span class="col-nm">%s</span><span class="col-cnt">%d 条</span></button>' % (cname, cname, cnt))
    return (
        '<div class="col-side" data-colside>'
        '<div class="col-mask" data-colclose></div>'
        '<aside class="col-panel" role="dialog" aria-label="自定义合集">'
        '<div class="col-head"><span class="col-h1">自定义合集</span>'
        '<button class="col-close" data-colclose aria-label="收起合集侧栏">'
        '<svg width="10" height="10" viewBox="0 0 10 10" fill="none"><path d="M3.5 1.2L7.3 5L3.5 8.8" stroke="#A98B7F" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
        '</button></div>'
        '<div class="col-sub">可跨分类多选收录，点选即筛选</div>'
        '<div class="col-list">'
        '<button class="col-item col-all opt-sel" data-colall><span class="col-nm">全部合集</span><span class="col-cnt">不筛选</span></button>'
        + "".join(items) +
        '</div>'
        '<div class="col-sum" data-colsum>未选合集 · 展示全部内容</div>'
        '<div class="col-foot">'
        '<button class="col-btn col-primary" data-colnew>＋ 新建合集</button>'
        '<button class="col-btn" data-colmng>管理合集</button>'
        '</div>'
        '</aside>'
        '<button class="col-tab" data-colopen aria-label="展开自定义合集侧栏">'
        '<svg class="col-chev" width="10" height="10" viewBox="0 0 10 10" fill="none"><path d="M6.5 1.2L2.7 5L6.5 8.8" stroke="#C97F94" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
        '<span class="col-tab-ch">合</span><span class="col-tab-ch">集</span>'
        '<b class="col-badge" data-colbadge hidden>0</b>'
        '</button>'
        '</div>')

def render_node(n, ox, oy, parts, cls_prefix, parent=None):
    nid = n["id"]
    b = bounds.get(nid)
    if not b:
        return
    x = round(b["x"] - ox, 3)
    y = round(b["y"] - oy, 3)
    w = num(b["width"])
    h = num(b["height"])
    name = n.get("name", "")
    typ = n.get("type", "FRAME")
    # Collections moved to the collapsible right sidebar; drop the legacy bottom strip
    if name == "自定义合集栏":
        return

    # Exported exact vector icons (SVG includes its own background / corner radius)
    if nid in icon_ids:
        parts.append('<img class="vec" alt="%s" src="%s" style="left:%spx;top:%spx;width:%spx;height:%spx">' % (
            html.escape(name, quote=True), svg_map[nid], x, y, w, h))
        return

    style = ["position:absolute", "left:%spx" % x, "top:%spx" % y]
    if typ == "TEXT":
        fs = n.get("fontSize", 12)
        fw = weight(n.get("fontName", {}).get("style", "Regular"))
        col = fill_css(n.get("fills", []))
        pb = bounds.get(parent["id"]) if parent else None
        if centered_button_text(n, parent, b, pb):
            style = [
                "position:absolute", "left:0px", "top:0px",
                "width:100%", "height:100%",
                "display:flex", "align-items:center", "justify-content:center",
                "text-align:center", "line-height:1.1",
                "font-size:%spx" % fs, "font-weight:%d" % fw,
            ]
            if col:
                style.append("color:%s" % col)
            txt = html.escape(n.get("characters") or "")
            parts.append('<div class="t btn-label" data-n="%s" style="%s">%s</div>' % (
                html.escape(name, quote=True), ";".join(style), txt))
            return
        style.append("width:%spx" % w)
        style.append("font-size:%spx" % fs)
        style.append("font-weight:%d" % fw)
        if col:
            style.append("color:%s" % col)
        align = n.get("textAlignHorizontal", "LEFT")
        style.append("text-align:%s" % {"LEFT": "left", "CENTER": "center", "RIGHT": "right"}.get(align, "left"))
        va = n.get("textAlignVertical", "TOP")
        if va == "CENTER":
            style.append("display:flex;align-items:center")
            style.append("justify-content:%s" % {"LEFT": "flex-start", "CENTER": "center", "RIGHT": "flex-end"}.get(align, "flex-start"))
            style.append("line-height:1.25")
        elif va == "BOTTOM":
            style.append("display:flex;align-items:flex-end")
            style.append("line-height:1.25")
        else:
            lh = n.get("lineHeight", {})
            if lh.get("unit") == "PIXELS" and lh.get("value"):
                style.append("line-height:%spx" % lh["value"])
            elif h > fs * 2.2 or "\n" in (n.get("characters") or ""):
                style.append("line-height:1.4")
            else:
                style.append("line-height:%spx" % max(h, fs))
        style.append("white-space:pre-wrap;word-break:break-word")
        txt = html.escape(n.get("characters") or "")
        parts.append('<div class="t" data-n="%s" style="%s">%s</div>' % (
            html.escape(name, quote=True), ";".join(style), txt))
        return

    style.append("width:%spx" % w)
    style.append("height:%spx" % h)
    bg = fill_css(n.get("fills", []))
    if bg:
        style.append("background:%s" % bg)
    st = stroke_css(n.get("strokes", []))
    if st:
        style.append("border:%s" % st)
    r = n.get("cornerRadius")
    if typ == "ELLIPSE":
        style.append("border-radius:50%")
    elif r:
        style.append("border-radius:%spx" % r)
    if n.get("clipsContent"):
        style.append("overflow:hidden")
    # isolated standalone shapes without children
    if typ in ("VECTOR", "RECTANGLE", "ELLIPSE") and not n.get("children"):
        parts.append('<div class="s" data-n="%s" style="%s"></div>' % (
            html.escape(name, quote=True), ";".join(style)))
        return
    sw_attr = ""
    if name in ("右上角内容切换", "周期切换"):
        sw_attr = ' data-sw="%s"' % ("food" if name == "右上角内容切换" else "period")
    opt_attr = ""
    OPT_NAMES = {"探店记选中": "探店记", "自制谱未选": "自制谱",
                 "探店记未选": "探店记", "自制谱选中": "自制谱",
                 "月选中": "月", "周未选": "周", "年未选": "年"}
    if name in OPT_NAMES:
        opt_attr = ' data-opt="%s"' % OPT_NAMES[name]
    food_attr = FOOD_ATTR.get(cls_prefix, {}).get(name, "")
    parts.append('<div class="f" data-n="%s"%s%s %s style="%s">' % (
        html.escape(name, quote=True), sw_attr, opt_attr, food_attr, ";".join(style)))
    for c in n.get("children", []):
        render_node(c, b["x"], b["y"], parts, cls_prefix, n)
    parts.append("</div>")

# ---------- Hotspots ----------
TABS = {
    "Tab 今日": "2:3", "Tab Todo": "2:102", "Tab 记账": "2:192",
    "Tab 食录": "2:279", "Tab 手账": "2:375", "Tab 统计": "2:462",
}
# screen -> list of (node_name, action, arg)
HOT = {
    "2:3": [
        ("日历入口", "go", "2:927"), ("设置入口", "go", "2:844"),
        ("去记录", "go", "2:641"), ("美食缩略框", "go", "2:641"),
        ("新建任务按钮", "go", "2:554"), ("悬浮加号", "go", "2:554"),
        ("待办标题", "go", "2:102"), ("收支标题", "go", "2:192"),
        ("健康四格", "toast", "健康打卡已记录"),
    ],
    "2:102": [
        ("搜索", "go", "2:818"), ("筛选", "toast", "筛选：全部 / 已完成 / 未完成 / 标星"),
        ("日期选择", "toast", "切换日期"),
        ("悬浮加号2", "go", "2:554"), ("批量管理", "toast", "进入批量管理"),
        ("任务行 0", "toast", "任务详情 / 勾选完成"),
        ("任务行 1", "toast", "任务详情 / 勾选完成"),
        ("任务行 2", "toast", "任务详情 / 勾选完成"),
        ("任务行 3", "toast", "任务详情 / 勾选完成"),
    ],
    "2:192": [
        ("账单搜索", "go", "2:818"), ("账本管理", "toast", "账本管理"),
        ("悬浮记一笔", "go", "2:595"), ("图表按钮", "go", "2:462"),
        ("导出按钮", "toast", "账单已导出"),
        ("账单 0", "toast", "账单详情"), ("账单 1", "toast", "账单详情"),
        ("账单 2", "toast", "账单详情"),
    ],
    "2:279": [("右上角内容切换", "switch", "shop")] + FOOD_HOT["2:279"],
    "8:2": [("右上角内容切换", "switch", "recipe")] + FOOD_HOT["8:2"],
    "2:375": [
        ("日历切换", "go", "2:927"), ("搜索", "go", "2:818"),
        ("搜索框", "go", "2:818"),
        ("手账卡片 0", "go", "2:783"), ("手账卡片 1", "go", "2:783"),
    ],
    "2:462": [
        ("周期切换", "switch", "period"),
        ("导出按钮", "toast", "报表已生成并导出"),
    ],
    "2:554": [
        ("右侧操作", "save", "任务已保存"),
        ("保存按钮", "save", "任务已保存"), ("取消按钮", "back", ""),
    ],
    "2:595": [
        ("右侧操作", "save", "账单已保存"),
        ("保存按钮", "save", "账单已保存"),
    ],
    "2:641": [
        ("右侧操作", "save", "探店记已保存"),
        ("保存按钮", "save", "探店记已保存"),
    ],
    "2:698": [
        ("右侧操作", "save", "菜谱已保存"),
        ("保存按钮", "save", "菜谱已保存"),
    ],
    "2:754": [
        ("右侧操作", "go", "2:641"),
        ("编辑按钮", "go", "2:641"), ("编辑文字", "go", "2:641"),
        ("删除按钮", "save", "已删除这条探店记"),
    ],
    "2:783": [
        ("右侧操作", "save", "手账已保存"),
    ],
    "2:818": [
        ("搜索框", "toast", "搜索 Todo、账单、食录、手账"),
        ("结果 Todo 0", "go", "2:3"), ("结果 账单 0", "go", "2:192"),
        ("结果 食录 0", "go", "2:754"), ("结果 手账 0", "go", "2:783"),
    ],
    "2:844": [
        ("关于行", "go", "2:1024"), ("应用锁", "go", "2:883"),
        ("主题", "toast", "主题模式：浅色 / 深色 / 护眼"),
        ("字号", "toast", "字号：标准 / 大号"),
        ("排序", "toast", "排序方式：时间 / 分类"),
        ("备份", "toast", "已导出本地备份文件"),
        ("导出", "toast", "已导出数据文件"),
        ("清空", "toast", "请先确认是否清空本地数据"),
        ("缓存", "toast", "图片缓存已清理"),
        ("提醒", "toast", "每日提醒已开启"),
    ],
    "2:883": [
        ("忘记密码", "toast", "演示解锁密码：1234"),
    ],
    "2:927": [
        ("日期 26", "go", "2:3"), ("当前月份", "toast", "2026 年 12 月"),
        ("上个月", "toast", "2026 年 11 月"), ("下个月", "toast", "2027 年 1 月"),
    ],
    "2:1024": [
        ("品牌名区", "go", "2:3"),
    ],
}

def build_hotspots(sid, ox, oy):
    out = []
    named = {}
    def walk(n):
        named.setdefault(n.get("name", ""), n)
        for c in n.get("children", []):
            walk(c)
    root = trees[sid]
    walk(root)
    # bottom tab bar
    for nm, target in TABS.items():
        n = named.get(nm)
        b = bounds.get(n["id"]) if n else None
        if b:
            out.append((b["x"] - ox, b["y"] - oy, b["width"], b["height"], "go", target, nm))
    # top nav back: bind precisely to the "返回" text node, never cover the right action
    back_node = named.get("返回")
    if back_node:
        bb = bounds.get(back_node["id"])
        if bb:
            out.append((bb["x"] - ox - 8, bb["y"] - oy - 12,
                        bb["width"] + 16, bb["height"] + 24, "back", "", "返回"))
    # screen-specific hotspots
    for nm, act, arg in HOT.get(sid, []):
        n = named.get(nm)
        if not n:
            continue
        b = bounds.get(n["id"])
        if not b:
            continue
        if act == "switch":
            # Split segmented control into individual option hotspots
            if arg == "shop":
                opts = [("探店记选中", "toast", "当前：探店记"), ("自制谱未选", "go", "8:2")]
            elif arg == "recipe":
                opts = [("探店记未选", "go", "2:279"), ("自制谱选中", "toast", "当前：自制谱")]
            elif arg == "food":
                opts = [("探店记选中", "switch", "food:探店记"), ("自制谱未选", "switch", "food:自制谱")]
            else:
                opts = [("月选中", "switch", "period:月"), ("周未选", "switch", "period:周"), ("年未选", "switch", "period:年")]
            def walk_opts(node):
                for c in node.get("children", []):
                    for onm, oact, oarg in opts:
                        if c.get("name") == onm:
                            cb = bounds.get(c["id"])
                            if cb:
                                out.append((cb["x"] - ox, cb["y"] - oy, cb["width"], cb["height"],
                                            oact, oarg, onm))
                    walk_opts(c)
            walk_opts(n)
        else:
            out.append((b["x"] - ox, b["y"] - oy, b["width"], b["height"], act, arg, nm))
    # brand cover: whole screen clickable
    if sid == "2:1024":
        out.append((0, 0, 375, 812, "go", "2:3", "进入应用"))
    # app lock keypad
    if sid == "2:883":
        for nm, n in named.items():
            if nm.startswith("按键 ") and nm != "按键 ":
                b = bounds.get(n["id"])
                if b:
                    out.append((b["x"] - ox, b["y"] - oy, b["width"], b["height"], "toast", "演示解锁密码：1234", nm))
    return out

# ---------- Build HTML ----------
screens_html = []
for sid in screen_order:
    root = trees[sid]
    rb = bounds[sid]
    ox, oy = rb["x"], rb["y"]
    parts = []
    for c in root.get("children", []):
        render_node(c, ox, oy, parts, sid, root)
    hs = build_hotspots(sid, ox, oy)
    hot_html = []
    for i, (x, y, w, h, act, arg, label) in enumerate(hs):
        # Slight padding around small icon targets for comfortable tapping
        if w <= 22 and h <= 22:
            x, y, w, h = x - 4, y - 4, w + 8, h + 8
        card_attr = ""
        cm = re.match(r"食录卡片 (\d+)$", label)
        if cm:
            card_attr = ' data-card-for="%s"' % cm.group(1)
        hot_html.append('<button class="hot"%s data-act="%s" data-arg="%s" title="%s" style="left:%spx;top:%spx;width:%spx;height:%spx"></button>' % (
            card_attr, act, html.escape(str(arg), quote=True), html.escape(label, quote=True),
            round(x, 3), round(y, 3), round(w, 3), round(h, 3)))
    screens_html.append('<section class="screen" id="sc-%s" data-id="%s" data-name="%s">%s%s%s</section>' % (
        sid, sid, html.escape(root.get("name", ""), quote=True), "".join(parts), "".join(hot_html), col_side_html(sid)))

nav_items = []
for sid in screen_order:
    nav_items.append('<button class="navchip" data-go="%s">%s</button>' % (sid, html.escape(trees[sid].get("name", ""))))

doc = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#E8A8B8">
<meta name="description" content="momoji · 今日、Todo、记账、食录、手账、统计，一个人的生活管理台账">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="apple-mobile-web-app-title" content="momoji">
<link rel="manifest" href="manifest.json">
<link rel="icon" type="image/png" sizes="192x192" href="icons/icon-192.png">
<link rel="apple-touch-icon" href="icons/icon-180.png">
<title>momoji</title>
<style>
*{box-sizing:border-box;margin:0;padding:0;-webkit-tap-highlight-color:transparent}
html,body{height:100%;background:#EFE6D8;font-family:"Noto Sans SC","PingFang SC","Microsoft YaHei",sans-serif;overflow:hidden;-webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale}
#viewport{position:fixed;inset:0;display:flex;align-items:center;justify-content:center}
#stage{position:relative;width:375px;height:812px;transform-origin:top left;background:#FFF8E8;box-shadow:0 18px 60px rgba(110,85,65,.22);border-radius:14px;overflow:hidden}
.screen{position:absolute;inset:0;width:375px;height:812px;display:none;overflow:hidden;background:#FFF8E8}
.screen.active{display:block}
.f,.s,.t,.vec{position:absolute}
.vec{display:block;pointer-events:none}
.t{pointer-events:none;color:#333}
.t.btn-label{white-space:nowrap;word-break:normal}
.hot{position:absolute;background:transparent;border:0;padding:0;cursor:pointer;z-index:9999}
.hot:hover{background:rgba(232,168,184,.10)}
.hot:active{background:rgba(232,168,184,.20)}
#toast{position:fixed;left:50%;bottom:28px;transform:translateX(-50%) translateY(20px);background:rgba(51,51,51,.90);color:#fff;font-size:13px;padding:10px 18px;border-radius:20px;opacity:0;pointer-events:none;transition:.22s;z-index:100000;white-space:nowrap}
#toast.show{opacity:1;transform:translateX(-50%) translateY(0)}
#navToggle{position:fixed;top:8px;left:8px;z-index:100001;background:#FFFAF0;color:#C97F94;border:1px solid #F2E7D8;border-radius:14px;padding:5px 9px;font-size:11px;font-weight:500;cursor:pointer;opacity:.76;box-shadow:0 3px 10px rgba(120,95,70,.08);display:none}
#navToggle:hover{opacity:1}
#navPanel{position:fixed;top:42px;left:8px;z-index:100001;width:210px;max-height:calc(100vh - 60px);overflow:auto;background:#FFFAF0;border:1px solid #F2E7D8;border-radius:14px;padding:10px;display:none;box-shadow:0 10px 30px rgba(120,95,70,.18)}
#navPanel.open{display:block}
.navchip{display:block;width:100%;text-align:left;background:transparent;border:0;border-radius:8px;padding:7px 10px;font-size:12px;color:#555;cursor:pointer;font-family:inherit}
.navchip:hover,.navchip.cur{background:#FDEEF5;color:#C97F94}
.sw-sel{background:#FFFFFF!important;box-shadow:0 1px 4px rgba(120,95,70,.10)}
.sw-sel>.t{color:#C97F94!important}
.sw-un{background:transparent!important;box-shadow:none!important}
.sw-un>.t{color:#888888!important}
.opt-sel{background:#FDEEF5!important}
.opt-sel>.t{color:#C97F94!important}
/* ---- 自定义合集 · 右侧可折叠侧栏 ---- */
.col-side{position:absolute;inset:0;z-index:10050;pointer-events:none}
.col-mask{position:absolute;inset:0;z-index:1;background:rgba(51,51,51,.32);opacity:0;transition:opacity .26s ease;pointer-events:none}
.col-panel{position:absolute;right:0;top:0;z-index:2;width:244px;height:812px;padding:64px 20px 18px;background:#FFFDF9;border-radius:20px 0 0 20px;box-shadow:-10px 0 30px rgba(110,85,65,.2);display:flex;flex-direction:column;transform:translateX(104%);transition:transform .28s cubic-bezier(.4,0,.2,1);pointer-events:none;font-family:inherit}
.col-side.open .col-mask{opacity:1;pointer-events:auto}
.col-side.open .col-panel{transform:translateX(0);pointer-events:auto}
.col-head{display:flex;align-items:center;justify-content:space-between;height:28px}
.col-h1{font-size:17px;font-weight:600;color:#333333;letter-spacing:.2px}
.col-close{width:28px;height:28px;border-radius:14px;border:0;background:#FBF0E4;display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0}
.col-close:active{background:#F6E7D6}
.col-sub{margin-top:6px;font-size:11px;color:#9A8E85;letter-spacing:.1px}
.col-list{margin-top:20px;display:flex;flex-direction:column;gap:8px}
.col-item{display:flex;align-items:center;width:100%;height:44px;padding:0 12px 0 14px;border-radius:14px;border:1px solid transparent;background:transparent;cursor:pointer;font-family:inherit;text-align:left}
.col-item[data-col-opt]{background:#FFFFFF;border-color:#F5EBDD;padding-left:12px;gap:10px}
.col-item[data-col-opt].opt-sel{background:#FDEEF5;border-color:#F3D6DF}
.col-chk{width:18px;height:18px;border-radius:9px;border:1.5px solid #EADCCB;background:#FFFFFF;display:flex;align-items:center;justify-content:center;flex:0 0 auto}
.col-item.opt-sel .col-chk{border-color:#E8A8B8;background:#E8A8B8}
.col-item.opt-sel .col-chk::after{content:"";width:9px;height:4.5px;border-left:1.8px solid #FFFFFF;border-bottom:1.8px solid #FFFFFF;transform:rotate(-45deg) translate(1px,-1px)}
.col-nm{flex:1;font-size:13px;color:#6B5A50;white-space:nowrap}
.col-item.opt-sel .col-nm{color:#C97F94;font-weight:600}
.col-all .col-nm{color:#8A7B70}
.col-all.opt-sel .col-nm{color:#C97F94;font-weight:600}
.col-cnt{font-size:10px;color:#B9ADA2;flex:0 0 auto}
.col-sum{margin-top:14px;font-size:11px;color:#C97F94}
.col-foot{margin-top:auto;display:flex;flex-direction:column;gap:8px}
.col-btn{height:42px;border-radius:14px;border:1px solid #F2E7D8;background:#FFFFFF;color:#8A7B70;font-size:13px;font-family:inherit;cursor:pointer;display:flex;align-items:center;justify-content:center}
.col-primary{background:#FDEEF5;border-color:#FDEEF5;color:#C97F94;font-weight:500}
.col-btn:active{filter:brightness(.97)}
.col-tab{position:absolute;right:0;top:352px;width:30px;height:96px;padding:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:5px;background:#FFFFFF;border:1px solid #F2E7D8;border-right:0;border-radius:15px 0 0 15px;box-shadow:-2px 3px 10px rgba(120,95,70,.16);cursor:pointer;pointer-events:auto;font-family:inherit;transition:opacity .2s,transform .2s}
.col-tab:active{transform:translateX(-1px)}
.col-side.open .col-tab{opacity:0;pointer-events:none}
.col-tab-ch{font-size:12px;font-weight:500;color:#C97F94;line-height:1.15}
.col-chev{display:block;margin-bottom:1px}
.col-badge{position:absolute;top:6px;left:-7px;min-width:16px;height:16px;padding:0 4px;border-radius:8px;background:#E8A8B8;color:#FFFFFF;font-size:10px;font-weight:600;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 5px rgba(232,168,184,.5);font-style:normal;box-sizing:border-box}
.col-badge[hidden]{display:none}
</style>
</head>
<body>
<div id="viewport"><div id="stage">
__SCREENS__
</div></div>
<button id="navToggle">__NAVCOUNT__ 屏导航</button>
<div id="navPanel">__NAV__</div>
<div id="toast"></div>
<script>
const screens = Array.from(document.querySelectorAll('.screen'));
const byId = {};
screens.forEach(s => byId[s.dataset.id] = s);
let history = [];
let toastTimer = null;

function toast(msg){
  const el = document.getElementById('toast');
  el.textContent = msg; el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 1800);
}
function fit(){
  const s = Math.min((window.innerWidth - 24) / 375, (window.innerHeight - 24) / 812);
  const st = document.getElementById('stage');
  st.style.transform = 'scale(' + s + ')';
  st.style.left = ((window.innerWidth - 375 * s) / 2) + 'px';
  st.style.top = ((window.innerHeight - 812 * s) / 2) + 'px';
  st.style.position = 'fixed';
  const sr = st.getBoundingClientRect();
  const nt = document.getElementById('navToggle');
  const np = document.getElementById('navPanel');
  const outside = window.innerWidth - sr.right;
  if(outside >= 82){
    nt.style.left = (sr.right + 8) + 'px';
    nt.style.top = (sr.top + 8) + 'px';
    nt.style.display = 'block';
    np.style.left = (sr.right + 8) + 'px';
    np.style.top = (sr.top + 44) + 'px';
  }else{
    nt.style.display = 'none';
    np.style.left = '8px';
    np.style.top = '8px';
  }
}
window.addEventListener('resize', fit);

function go(id, push){
  if(!byId[id]) return;
  if(currentId() !== id) document.querySelectorAll('.col-side.open').forEach(x => x.classList.remove('open'));
  if(push !== false && history[history.length-1] !== currentId()) history.push(currentId());
  screens.forEach(s => s.classList.toggle('active', s.dataset.id === id));
  location.hash = '#/' + id;
  document.querySelectorAll('.navchip').forEach(c => c.classList.toggle('cur', c.dataset.go === id));
}
function currentId(){
  const a = document.querySelector('.screen.active');
  return a ? a.dataset.id : '2:3';
}
const PARENT = {
  '2:554':'2:102', '2:595':'2:192', '2:641':'2:279', '2:698':'2:279',
  '2:754':'2:279', '2:783':'2:375', '2:927':'2:3', '2:818':'2:3',
  '2:844':'2:3', '2:883':'2:844', '2:1024':'2:3', '8:2':'2:3'
};
function back(){ go(history.pop() || PARENT[currentId()] || '2:3', false); }
function save(msg){ toast(msg); back(); }
function switchOption(val){
  const parts = val.split(':');
  const group = parts[0], opt = parts[1];
  const box = document.querySelector('.screen.active [data-sw="' + group + '"]');
  if(box){
    box.querySelectorAll('[data-opt]').forEach(el => {
      const on = el.dataset.opt === opt;
      el.classList.toggle('sw-sel', on);
      el.classList.toggle('sw-un', !on);
    });
  }
  toast(group === 'food' ? '已切换：' + opt : '统计周期：' + opt);
}
function applyFoodFilter(){
  const sc = document.querySelector('.screen.active');
  if(!sc) return;
  const catEl = sc.querySelector('[data-cat-opt].opt-sel');
  const cat = catEl ? catEl.dataset.catOpt : '全部';
  const cols = Array.from(sc.querySelectorAll('.col-item[data-col-opt].opt-sel')).map(x => x.dataset.colOpt);
  sc.querySelectorAll('[data-card-for]').forEach(h => {
    const card = sc.querySelector('[data-food-card="' + h.dataset.cardFor + '"]');
    let ok = !!card;
    if(ok && cat !== '全部') ok = card.dataset.foodCat === cat;
    if(ok && cols.length) ok = cols.some(x => (card.dataset.foodCol || '').split('|').includes(x));
    if(card) card.style.display = ok ? '' : 'none';
    h.style.display = ok ? '' : 'none';
  });
}
function pickCat(val){
  const sc = document.querySelector('.screen.active');
  sc.querySelectorAll('[data-cat-opt]').forEach(el => el.classList.toggle('opt-sel', el.dataset.catOpt === val));
  applyFoodFilter();
  toast('筛选：' + val);
}
function pickCol(val){
  const sc = document.querySelector('.screen.active');
  if(!sc) return;
  if(val === '全部合集'){
    sc.querySelectorAll('.col-item[data-col-opt]').forEach(el => el.classList.remove('opt-sel'));
  }else{
    const el = sc.querySelector('.col-item[data-col-opt="' + val + '"]');
    if(el) el.classList.toggle('opt-sel');
  }
  applyFoodFilter();
  updateColSide(sc);
  const chosen = Array.from(sc.querySelectorAll('.col-item[data-col-opt].opt-sel')).map(x => x.dataset.colOpt);
  toast(chosen.length ? '合集：' + chosen.join(' + ') : '合集：全部合集');
}
function updateColSide(sc){
  if(!sc) return;
  const chosen = Array.from(sc.querySelectorAll('.col-item[data-col-opt].opt-sel')).map(x => x.dataset.colOpt);
  const all = sc.querySelector('.col-all');
  if(all) all.classList.toggle('opt-sel', chosen.length === 0);
  const sum = sc.querySelector('[data-colsum]');
  if(sum) sum.textContent = chosen.length ? ('已选 ' + chosen.length + ' 个合集 · 再点取消') : '未选合集 · 展示全部内容';
  const badge = sc.querySelector('[data-colbadge]');
  if(badge){ badge.textContent = String(chosen.length); badge.hidden = chosen.length === 0; }
}

document.addEventListener('click', e => {
  const side = e.target.closest('[data-colside]');
  if(side){
    if(e.target.closest('[data-colopen]')){ side.classList.add('open'); return; }
    if(e.target.closest('[data-colclose]')){ side.classList.remove('open'); return; }
    if(e.target.closest('[data-colall]')){ pickCol('全部合集'); return; }
    const it = e.target.closest('.col-item[data-col-opt]');
    if(it){ pickCol(it.dataset.colOpt); return; }
    if(e.target.closest('[data-colnew]')){ toast('新建自定义合集'); return; }
    if(e.target.closest('[data-colmng]')){ toast('管理自定义合集'); return; }
  }
  const h = e.target.closest('.hot');
  if(h){
    const act = h.dataset.act, arg = h.dataset.arg;
    if(act === 'go') go(arg);
    else if(act === 'back') back();
    else if(act === 'save') save(arg);
    else if(act === 'toast') toast(arg);
    else if(act === 'switch') switchOption(arg);
    else if(act === 'cat') pickCat(arg);
    else if(act === 'col') pickCol(arg);
    return;
  }
  const c = e.target.closest('.navchip');
  if(c){ go(c.dataset.go); document.getElementById('navPanel').classList.remove('open'); }
});
document.getElementById('navToggle').onclick = () => document.getElementById('navPanel').classList.toggle('open');
window.addEventListener('hashchange', () => {
  const id = location.hash.replace('#/', '');
  if(byId[id]) go(id, false);
});
window.addEventListener('popstate', () => {
  const id = location.hash.replace('#/', '');
  if(byId[id]) go(id, false);
});
document.addEventListener('keydown', e => {
  if(e.key === 'Escape'){
    const open = document.querySelector('.col-side.open');
    if(open){ open.classList.remove('open'); return; }
    back();
  }
  if(e.key === 'n' || e.key === 'N') document.getElementById('navPanel').classList.toggle('open');
});
fit();
document.querySelectorAll('[data-colside]').forEach(s => updateColSide(s.closest('.screen')));
const init = location.hash.replace('#/', '');
go(byId[init] ? init : '2:3', false);

// 离线支持：注册 Service Worker（file:// 打开时忽略）
if('serviceWorker' in navigator && location.protocol.startsWith('http')){
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('sw.js').catch(() => {});
  });
}
</script>
</body>
</html>
"""
doc = doc.replace("__SCREENS__", "\n".join(screens_html))
doc = doc.replace("__NAV__", "\n".join(nav_items))
doc = doc.replace("__NAVCOUNT__", str(len(screen_order)))
with open(OUT, "w", encoding="utf-8") as f:
    f.write(doc)
print("generated", OUT, "screens", len(screen_order), "bytes", len(doc.encode("utf-8")))
