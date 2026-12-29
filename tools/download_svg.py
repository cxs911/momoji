import os, json, os, urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "svg")
OUT = os.path.join(BASE, "assets", "svg")
os.makedirs(OUT, exist_ok=True)

pairs = []
for line in open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".workbuddy", "_extract", "svg_urls.txt"), encoding="utf-8"):
    line = line.strip()
    if not line:
        continue
    nid, url = line.split("\t")
    name = url.split("/")[-1].split("?")[0]
    pairs.append((nid, url, name))

def fetch(item):
    nid, url, name = item
    path = os.path.join(OUT, name)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
    with open(path, "wb") as f:
        f.write(data)
    return nid, "assets/svg/" + name, len(data)

with ThreadPoolExecutor(max_workers=8) as ex:
    res = list(ex.map(fetch, pairs))

svg_map = {nid: rel for nid, rel, _ in res}
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".workbuddy", "_extract", "svg_map.json"), "w", encoding="utf-8") as f:
    json.dump(svg_map, f, ensure_ascii=False, indent=2)

print("downloaded", len(res), "total bytes", sum(x[2] for x in res))
