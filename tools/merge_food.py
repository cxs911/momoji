# -*- coding: utf-8 -*-
"""Merge updated food screens (2:279 + 8:2) into extracted canvas data."""
import json, os

EXT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".workbuddy", "_extract")

def load_lines(name):
    return [l for l in open(os.path.join(EXT, name), encoding="utf-8").read().splitlines() if l.strip()]

def save_lines(name, lines):
    open(os.path.join(EXT, name), "w", encoding="utf-8").write("\n".join(lines) + "\n")

food_trees = {json.loads(l)["id"]: l for l in load_lines("trees_food.jsonl")[1:]}
assert "2:279" in food_trees and "8:2" in food_trees

# 1. Trees
for batch in ["A", "B", "C"]:
    lines = load_lines("trees%s.jsonl" % batch)
    out = []
    for l in lines:
        n = json.loads(l)
        if n.get("id") == "2:279":
            out.append(food_trees["2:279"])
        else:
            out.append(l)
    if batch == "C" and not any(json.loads(l).get("id") == "8:2" for l in out):
        out.append(food_trees["8:2"])
    save_lines("trees%s.jsonl" % batch, out)

# 2. Layouts
food_layouts = json.load(open(os.path.join(EXT, "layouts_food.json"), encoding="utf-8"))
shop_layout = food_layouts[0][0]
recipe_layout = food_layouts[1][0]

for batch in ["A", "B", "C"]:
    p = os.path.join(EXT, "layouts%s.json" % batch)
    data = json.load(open(p, encoding="utf-8"))
    replaced = False
    for i, item in enumerate(data):
        for j, sc in enumerate(item):
            if sc["id"] == "2:279":
                data[i][j] = shop_layout
                replaced = True
    if batch == "C" and not any(sc["id"] == "8:2" for item in data for sc in item):
        data.append([recipe_layout])
    json.dump(data, open(p, "w", encoding="utf-8"), ensure_ascii=False)

# 3. SVG map: reuse identical exported icons for the duplicated food screen
svg_map = json.load(open(os.path.join(EXT, "svg_map.json"), encoding="utf-8"))
for new_id, old_id in [
    ("8:62", "2:347"), ("8:64", "2:351"), ("8:66", "2:356"),
    ("8:68", "2:361"), ("8:70", "2:366"), ("8:72", "2:372"),
]:
    svg_map[new_id] = svg_map[old_id]
json.dump(svg_map, open(os.path.join(EXT, "svg_map.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

# 4. Screen order
order = [x.strip() for x in open(os.path.join(EXT, "screen_order.txt"), encoding="utf-8") if x.strip()]
if "8:2" not in order:
    order.insert(order.index("2:279") + 1, "8:2")
open(os.path.join(EXT, "screen_order.txt"), "w", encoding="utf-8").write("\n".join(order) + "\n")
print("merged; screens", len(order), "svg", len(svg_map))
