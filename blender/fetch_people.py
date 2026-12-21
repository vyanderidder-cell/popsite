"""Télécharge des personnages animés CC0 (marche) pour peupler la rue et liste leur contenu.
blender.exe -b --factory-startup --python blender/fetch_people.py -- go"""
import os
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "assets", "people")
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 Devanture-render"}
SOURCES = [
    ("Soldier.glb", "https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/models/gltf/Soldier.glb"),
    ("Michelle.glb", "https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/models/gltf/Michelle.glb"),
    ("CesiumMan.glb", "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/main/Models/CesiumMan/glTF-Binary/CesiumMan.glb"),
]
for name, url in SOURCES:
    p = os.path.join(OUT, name)
    try:
        if not os.path.exists(p):
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(p, "wb") as f:
                f.write(r.read())
        print("[people] ok", name, os.path.getsize(p), flush=True)
        if name.endswith(".zip"):
            with zipfile.ZipFile(p) as z:
                z.extractall(os.path.join(OUT, name[:-4]))
    except Exception as e:  # noqa: BLE001
        print("[people] raté", name, e, flush=True)
for root, dirs, files in os.walk(OUT):
    for fn in files:
        fp = os.path.join(root, fn)
        print("[people] fichier", os.path.relpath(fp, OUT), os.path.getsize(fp), flush=True)
print("[people] FIN", flush=True)
import bpy  # noqa: E402
for fn in ("Soldier.glb", "Michelle.glb", "CesiumMan.glb"):
    fp = os.path.join(OUT, fn)
    if not os.path.exists(fp):
        continue
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=fp)
    new = [o for o in bpy.data.objects if o not in before]
    print("[people]", fn, [(o.name, o.type, tuple(round(d, 2) for d in o.dimensions)) for o in new][:8], flush=True)
print("[people] actions", [(a.name, tuple(a.frame_range)) for a in bpy.data.actions], flush=True)
