"""Textures Poly Haven supplémentaires (CC0) : pierres de taille pour la porte, pierre d'église.
Ajoute les rôles « taille » et « eglise » dans blender/assets/manifest.json."""
import json
import os
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "assets")
API = "https://api.polyhaven.com"
UA = {"User-Agent": "Devanture-village-render/1.0"}


def log(*a):
    print("[v6]", *a, flush=True)


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def download(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r, open(tmp, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(tmp, path)
    log("ok", os.path.relpath(path, OUT), round(os.path.getsize(path) / 1e6, 1), "Mo")
    return path


def fetch_texture(aid, res="2k"):
    files = get_json(f"{API}/files/{aid}")
    out = {}
    for key, name, fmts in (("Diffuse", "diff", ("jpg", "png")), ("Rough", "rough", ("jpg", "png")),
                            ("Displacement", "disp", ("png", "jpg")), ("AO", "ao", ("jpg", "png"))):
        if key not in files:
            continue
        lvl = files[key].get(res) or files[key].get("1k") or next(iter(files[key].values()))
        for fm in fmts:
            if fm in lvl and "url" in lvl[fm]:
                out[name] = download(lvl[fm]["url"], os.path.join(OUT, "tex", aid, f"{name}.{fm}"))
                break
    return out


mp = os.path.join(OUT, "manifest.json")
man = json.load(open(mp, encoding="utf-8"))
for role, ids in (("taille", ["castle_brick_07", "medieval_blocks_03", "large_sandstone_blocks_01"]),
                  ("eglise", ["church_bricks_03", "church_bricks_02", "white_sandstone_blocks_02"])):
    for aid in ids:
        try:
            t = fetch_texture(aid)
            if "diff" in t:
                man["textures"][role] = {"id": aid, **t}
                log("rôle", role, "->", aid)
                break
        except Exception as e:  # noqa: BLE001
            log("raté", aid, e)
with open(mp, "w", encoding="utf-8") as f:
    json.dump(man, f, indent=1)
log("FIN")
