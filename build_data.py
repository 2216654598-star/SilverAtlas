"""Import only JSON literals from Gucia Library. Never evaluate downloaded JS."""
from pathlib import Path
import json, re
from collections import Counter

def build():
    text = Path("research/data.js.txt").read_text(encoding="utf8")
    categories = json.loads(re.search(r"^const categories = (.+);", text, re.M)[1])
    rows = json.loads(re.search(r"^\}\)\((\[.+\])\);", text, re.M)[1])
    scenes = json.loads(Path("research/indoor-data.js.txt").read_text(encoding="utf8").split(" = ",1)[1].strip().rstrip(";"))["scenes"]
    floors = {"map": {"name":"白银城 · 地表", "path":"map.webp", "size":[6144,4096]}}
    for scene in scenes:
        for f in scene["floors"]:
            floors[f["id"]] = {"name":scene["name"]+" "+f["label"],"path":"floors/"+f["id"]+".webp","size":[f["w"],f["h"]]}
    types = {it["id"]:[cat["name"],it["name"],it["icon"].split("/")[-1]] for cat in categories for it in cat["items"]}
    types["catalog_story"] = ["收藏品","街谈巷议","errand_talk.svg"]
    types["catalog_book"] = ["收藏品","典籍馆藏","collect_paper.svg"]
    pts = []
    for keys,cols,records in rows:
        for row in records:
            p = {k:row[i] for k,i in zip(keys,cols)}
            assert p["itemId"] in types and re.fullmatch("[A-Za-z0-9_-]+",p["id"])
            inside = p.get("indoor")
            if inside:
                p.update(layer=inside["f"],xy=[inside["x"],inside["y"]])
            else:
                y,x = p["pos"]
                p.update(layer="map",xy=[x,4096-y])
            w,h=floors[p["layer"]]["size"]
            assert 0<=p["xy"][0]<=w and 0<=p["xy"][1]<=h
            pts.append(p)
    assert len(set(p["id"] for p in pts))==len(pts)
    print(len(pts),Counter(p["layer"] for p in pts),Counter(p["itemId"] for p in pts))
    out = dict(source="Gucia Library © 2026 Hyperlayer · https://gucia-library.pages.dev/",version="9dbe5574b7fd8d50",layers=floors,types=types,points=pts)
    Path("assets/points.json").write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')),encoding="utf8")
if __name__=="__main__":
    build()

