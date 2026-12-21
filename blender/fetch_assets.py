"""Télécharge les ressources CC0 de Poly Haven (textures scannées, ciel HDRI, modèles) pour le rendu réaliste.
Lancement : blender.exe -b --factory-startup --python blender/fetch_assets.py
Sortie : blender/assets/... + blender/assets/manifest.json"""
import json
import os
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "assets")
API = "https://api.polyhaven.com"
UA = {"User-Agent": "Devanture-village-render/1.0"}
RES_TEX = "2k"


def log(*a):
    print("[assets]", *a, flush=True)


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


def pick(index, prefer, keywords, n=1, exclude=()):
    found = [p for p in prefer if p in index]
    if len(found) < n:
        for aid, meta in index.items():
            if aid in found or any(x in aid.lower() for x in exclude):
                continue
            hay = (aid + " " + meta.get("name", "") + " " + " ".join(meta.get("tags", [])) + " " +
                   " ".join(meta.get("categories", []))).lower()
            if any(k in hay for k in keywords):
                found.append(aid)
            if len(found) >= n:
                break
    return found[:n]


def first_url(node, fmts):
    for fm in fmts:
        if fm in node and "url" in node[fm]:
            return node[fm]["url"], fm
    return None, None


def fetch_texture(aid):
    files = get_json(f"{API}/files/{aid}")
    res = {}
    for key, out, fmts in (("Diffuse", "diff", ("jpg", "png")), ("Rough", "rough", ("jpg", "png")),
                           ("Displacement", "disp", ("png", "jpg")), ("AO", "ao", ("jpg", "png"))):
        if key not in files:
            continue
        lvl = files[key].get(RES_TEX) or files[key].get("1k") or next(iter(files[key].values()))
        url, fm = first_url(lvl, fmts)
        if url:
            res[out] = download(url, os.path.join(OUT, "tex", aid, f"{out}.{fm}"))
    return res


def fetch_hdri(aid, res="4k"):
    files = get_json(f"{API}/files/{aid}")
    lvl = files["hdri"].get(res) or files["hdri"].get("2k")
    url, fm = first_url(lvl, ("hdr", "exr"))
    return download(url, os.path.join(OUT, "hdri", f"{aid}.{fm}"))


def fetch_model(aid, res="1k"):
    files = get_json(f"{API}/files/{aid}")
    g = files.get("gltf", {})
    lvl = g.get(res) or g.get("2k") or (next(iter(g.values())) if g else None)
    if not lvl or "gltf" not in lvl:
        return None
    entry = lvl["gltf"]
    base = os.path.join(OUT, "models", aid)
    main = download(entry["url"], os.path.join(base, os.path.basename(entry["url"])))
    for rel, inc in entry.get("include", {}).items():
        download(inc["url"], os.path.join(base, *rel.split("/")))
    return main


TEXTURES = {
    "rue": (["cobblestone_floor_08", "cobblestone_floor_04", "cobblestone_square", "cobblestone_pavement", "cobblestone_01"], ["cobblestone"]),
    "trottoir": (["concrete_pavers", "granite_tile", "floor_pavement", "concrete_pavers_02"], ["paver", "pavement"]),
    "mur": (["beige_wall_001", "painted_plaster_wall", "plastered_wall_02", "rough_plaster", "white_plaster_02", "yellow_plaster"], ["plaster", "stucco"]),
    "pierre": (["castle_wall_slates", "medieval_blocks_02", "stone_wall", "castle_brick_07", "broken_wall"], ["stone wall", "stone_wall", "castle", "blocks"]),
    "toit": (["roof_tiles_14", "roof_tiles", "clay_roof_tiles", "roof_09", "roof_07", "red_slate_roof_tiles_01"], ["roof"]),
    "bois": (["brown_planks_05", "weathered_planks", "wood_planks", "brown_planks_04"], ["planks"]),
    "ardoise": (["roof_slates_02", "roof_slates_03", "grey_roof_tiles", "grey_roof_01"], ["slates"]),
    "poutre": (["medieval_wood", "rough_wood", "dark_planks", "old_planks_02"], ["rough_wood", "medieval"]),
    "sol": (["forest_ground_06", "forest_leaves_02", "leafy_grass", "aerial_grass_rock", "brown_mud_leaves_01"], ["forest_ground", "grass", "forest"]),
}

manifest = {"textures": {}, "hdri": None, "models": {"arbres": [], "herbe": [], "decor": []}}
try:
    tex_index = get_json(f"{API}/assets?type=textures")
    for role, (prefer, kw) in TEXTURES.items():
        ids = pick(tex_index, prefer, kw)
        if ids:
            try:
                manifest["textures"][role] = {"id": ids[0], **fetch_texture(ids[0])}
            except Exception as e:  # noqa: BLE001
                log("texture ratée", role, ids[0], e)
        else:
            log("aucune texture pour", role)
except Exception as e:  # noqa: BLE001
    log("index textures inaccessible", e)

try:
    hdri_index = get_json(f"{API}/assets?type=hdris")
    for aid in ("qwantani_moonrise_puresky", "kloppenheim_02_puresky", "qwantani_night_puresky", "moonlit_golf"):
        if aid in hdri_index:
            manifest["hdri"] = {"id": aid, "path": fetch_hdri(aid)}
            break
except Exception as e:  # noqa: BLE001
    log("hdri raté", e)

try:
    mod_index = get_json(f"{API}/assets?type=models")
    trees = [a for a, m in mod_index.items() if "trees" in [c.lower() for c in m.get("categories", [])]
             and not any(x in a.lower() for x in ("dead", "stump", "log", "branch", "palm", "bark", "potted"))]
    trees.sort(key=lambda a: (0 if any(k in a.lower() for k in ("fir", "pine", "spruce")) else 1, a))
    groups = {
        "arbres": trees[:3],
        "herbe": pick(mod_index, ["grass_medium_01", "grass_medium_02", "grass_bermuda_01"], ["grass"], 2,
                      exclude=("dry", "tuft_dead")),
        "decor": pick(mod_index, ["barrel_03", "Barrel_01", "wooden_crate_01", "wooden_bench_01", "Lantern_01",
                                  "boulder_01", "concrete_planter_01", "potted_plant_02"],
                      ["barrel", "crate", "bench", "planter"], 6),
    }
    for g, ids in groups.items():
        for aid in ids:
            try:
                p = fetch_model(aid)
                if p:
                    manifest["models"][g].append({"id": aid, "path": p})
            except Exception as e:  # noqa: BLE001
                log("modèle raté", aid, e)
except Exception as e:  # noqa: BLE001
    log("index modèles inaccessible", e)

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=1)
log("manifeste écrit :", {k: (len(v) if isinstance(v, (dict, list)) else bool(v)) for k, v in manifest.items()},
    {g: [m["id"] for m in v] for g, v in manifest["models"].items()}, list(manifest["textures"]))
log("FIN")
