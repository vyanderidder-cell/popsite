"""Devanture - plan-séquence cinématique du village de nuit (Blender 5.x, EEVEE).

Lancement (arrière-plan) :
  blender.exe -b --factory-startup --python blender/cinematic.py -- preview   # 5 images de test
  blender.exe -b --factory-startup --python blender/cinematic.py -- final     # vidéo + affiche

Sorties :
  blender/preview/p_###.png            (mode preview)
  assets/video/voyage.mp4              (mode final, toutes les images clés -> défilement fluide)
  assets/video/poster.jpg              (mode final)
"""
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
MODE = argv[0] if argv else "preview"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
N_FRAMES = 300
FPS = 24
random.seed(7)


def log(*a):
    print("[devanture]", *a, flush=True)


def setp(o, name, val):
    try:
        setattr(o, name, val)
        return True
    except Exception as e:  # noqa: BLE001
        log("ignoré", name, "->", str(e)[:80])
        return False


def si(node, name, val):
    try:
        node.inputs[name].default_value = val
    except Exception as e:  # noqa: BLE001
        log("entrée ignorée", name, str(e)[:60])


# ------------------------------------------------------------------ scène vide
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
scene = bpy.context.scene
scene.frame_start, scene.frame_end = 1, N_FRAMES
scene.render.fps = FPS
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    if setp(scene.render, "engine", eng):
        break
log("moteur", scene.render.engine, "blender", bpy.app.version_string)


def new_mat(name, color, rough=0.8, metal=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    b = m.node_tree.nodes.get("Principled BSDF")
    si(b, "Base Color", (*color, 1))
    si(b, "Roughness", rough)
    si(b, "Metallic", metal)
    if emit is not None:
        si(b, "Emission Color", (*emit, 1))
        si(b, "Emission Strength", strength)
    return m


def link(obj):
    scene.collection.objects.link(obj)
    return obj


# ------------------------------------------------------------------ ciel + brume
def build_world():
    w = bpy.data.worlds.new("nuit")
    scene.world = w
    try:
        w.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mr = nt.nodes.new("ShaderNodeMapRange")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    sr = nt.nodes.new("ShaderNodeValToRGB")
    mul = nt.nodes.new("ShaderNodeMix")
    add = nt.nodes.new("ShaderNodeMix")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    si(mr, "From Min", -0.05)
    si(mr, "From Max", 0.9)
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    cr = ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.55, 0.30, 0.20, 1)
    cr.elements[1].position = 1.0
    cr.elements[1].color = (0.008, 0.016, 0.05, 1)
    e = cr.elements.new(0.12)
    e.color = (0.16, 0.30, 0.55, 1)
    e = cr.elements.new(0.38)
    e.color = (0.04, 0.09, 0.22, 1)
    # étoiles
    nt.links.new(tc.outputs["Generated"], nz.inputs["Vector"])
    si(nz, "Scale", 520)
    si(nz, "Detail", 0)
    nt.links.new(nz.outputs["Fac"], sr.inputs["Fac"])
    sc = sr.color_ramp
    sc.elements[0].position = 0.735
    sc.elements[0].color = (0, 0, 0, 1)
    sc.elements[1].position = 0.775
    sc.elements[1].color = (3.2, 3.4, 4.0, 1)
    # ciel + étoiles (étoiles masquées près de l'horizon)
    add.data_type = "RGBA"
    add.blend_type = "ADD"
    si(add, "Factor", 1.0)
    nt.links.new(ramp.outputs["Color"], add.inputs[6])
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    si(mul, "Factor", 1.0)
    nt.links.new(sr.outputs["Color"], mul.inputs[6])
    nt.links.new(mr.outputs["Result"], mul.inputs[7])
    nt.links.new(mul.outputs[2], add.inputs[7])
    si(bg, "Color", (0.010, 0.018, 0.042, 1))
    si(bg, "Strength", 1.0)
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    # brume volumétrique globale
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    si(vol, "Density", 0.0038)
    si(vol, "Anisotropy", 0.42)
    si(vol, "Color", (0.62, 0.72, 1.0, 1))
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])


build_world()


def sky_dome():
    """Dôme de ciel émissif (dégradé heure bleue + étoiles), invisible pour les ombres."""
    bpy.ops.mesh.primitive_uv_sphere_add(radius=620, segments=64, ring_count=32, location=(0, 120, -20))
    d = bpy.context.active_object
    d.name = "ciel"
    for k in ("visible_shadow", "visible_diffuse", "visible_glossy"):
        setp(d, k, False)
    m = bpy.data.materials.new("ciel")
    try:
        m.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mr = nt.nodes.new("ShaderNodeMapRange")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    sr = nt.nodes.new("ShaderNodeValToRGB")
    add = nt.nodes.new("ShaderNodeMix")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    si(mr, "From Min", 15.0)
    si(mr, "From Max", 500.0)
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    cr = ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.55, 0.30, 0.22, 1)
    cr.elements[1].position = 1.0
    cr.elements[1].color = (0.004, 0.009, 0.03, 1)
    for pos, col in ((0.07, (0.24, 0.26, 0.46, 1)), (0.18, (0.06, 0.14, 0.34, 1)), (0.45, (0.018, 0.045, 0.13, 1))):
        e = cr.elements.new(pos)
        e.color = col
    nz = nt.nodes.new("ShaderNodeTexVoronoi")
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    si(nz, "Scale", 0.09)
    nt.links.new(nz.outputs["Distance"], sr.inputs["Fac"])
    sc = sr.color_ramp
    sc.elements[0].position = 0.0
    sc.elements[0].color = (3.0, 3.2, 3.8, 1)
    sc.elements[1].position = 0.035
    sc.elements[1].color = (0, 0, 0, 1)
    add.data_type = "RGBA"
    add.blend_type = "ADD"
    si(add, "Factor", 1.0)
    nt.links.new(ramp.outputs["Color"], add.inputs[6])
    nt.links.new(sr.outputs["Color"], add.inputs[7])
    nt.links.new(add.outputs[2], em.inputs["Color"])
    si(em, "Strength", 1.7)
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    d.data.materials.append(m)


sky_dome()


# ------------------------------------------------------------------ sol, collines, rue
def ground_h(x, y):
    d = abs(x)
    base = max(0.0, (d - 70) / 170.0)
    far = max(0.0, (math.hypot(x, y - 60) - 330) / 160.0)
    n = noise.fractal(Vector((x * 0.012, y * 0.012, 3.1)), 0.55, 2.0, 5) * 0.5 + 0.5
    h = (base ** 1.2) * 26 * (0.35 + n * 1.3) + (far ** 1.1) * 22 * (0.4 + n)
    h += (noise.noise(Vector((x * 0.05, y * 0.05, 1.7))) * 0.5 + 0.5) * 0.35 * min(1, d / 30)
    return h


def terrain():
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=220, y_subdivisions=220, size=900, location=(0, 60, -0.05))
    g = bpy.context.active_object
    g.name = "sol"
    me = g.data
    for v in me.vertices:
        x, y = v.co.x, v.co.y + 60
        d = abs(x)
        base = max(0.0, (d - 70) / 170.0)
        far = max(0.0, (math.hypot(x, y - 60) - 330) / 160.0)
        n = noise.fractal(Vector((x * 0.012, y * 0.012, 3.1)), 0.55, 2.0, 5) * 0.5 + 0.5
        h = (base ** 1.2) * 26 * (0.35 + n * 1.3) + (far ** 1.1) * 22 * (0.4 + n)
        # petits reliefs doux près du village
        h += (noise.noise(Vector((x * 0.05, y * 0.05, 1.7))) * 0.5 + 0.5) * 0.35 * min(1, d / 30)
        v.co.z = h
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    mat = new_mat("sol", (0.02, 0.03, 0.036), rough=0.96)
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    nzt = nt.nodes.new("ShaderNodeTexNoise")
    si(nzt, "Scale", 1.6)
    si(nzt, "Detail", 8)
    bump = nt.nodes.new("ShaderNodeBump")
    si(bump, "Strength", 0.6)
    nt.links.new(nzt.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    g.data.materials.append(mat)


terrain()


def forest():
    me = bpy.data.meshes.new("sapin")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=7, radius1=1.0, radius2=0.0, depth=1.0)
    for v in bm.verts:
        v.co.z += 0.5
    bm.to_mesh(me)
    bm.free()
    me.materials.append(new_mat("sapin", (0.012, 0.03, 0.03), rough=0.9))
    n = 0
    for i in range(1400):
        x = random.uniform(-160, 160)
        y = random.uniform(-90, 260)
        if abs(x) < 17 and y < 150:
            continue
        if abs(x) < 9:
            continue
        cl = noise.noise(Vector((x * 0.03, y * 0.03, 9.0)))
        if cl < -0.05:
            continue
        o = bpy.data.objects.new("sapin", me)
        sc = random.uniform(0.8, 1.4)
        o.location = (x, y, ground_h(x, y) - 0.35)
        o.scale = (1.6 * sc, 1.6 * sc, random.uniform(6, 10) * sc)
        link(o)
        n += 1
    log("arbres", n)


forest()


def box(name, loc, size, mat):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = bpy.context.active_object
    o.name = name
    o.scale = (size[0] / 2, size[1] / 2, size[2] / 2)
    o.data.materials.append(mat)
    return o


def street():
    mat = new_mat("pave", (0.075, 0.068, 0.066), rough=0.22)
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    si(vor, "Scale", 2.4)
    bump = nt.nodes.new("ShaderNodeBump")
    si(bump, "Strength", 0.5)
    si(bump, "Distance", 0.05)
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.025, 0.022, 0.024, 1)
    ramp.color_ramp.elements[1].color = (0.12, 0.105, 0.10, 1)
    nt.links.new(vor.outputs["Distance"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    r = box("rue", (0, 60, 0.0), (6.6, 230, 0.06), mat)
    # rigoles lumineuses (flaques) : plus lisse au centre
    puddle = new_mat("flaque", (0.02, 0.025, 0.035), rough=0.04)
    for i in range(0):
        px = random.uniform(-2.2, 2.2)
        py = random.uniform(-8, 118)
        s = random.uniform(1.2, 3.2)
        bpy.ops.mesh.primitive_circle_add(vertices=24, radius=s, fill_type="NGON", location=(px, py, 0.034))
        c = bpy.context.active_object
        c.scale = (random.uniform(0.6, 1.0), random.uniform(1.4, 3.0), 1)
        c.data.materials.append(puddle)
    trot = new_mat("trottoir", (0.115, 0.105, 0.098), rough=0.55)
    for sx in (-1, 1):
        box("trottoir", (sx * 4.05, 60, 0.07), (1.7, 230, 0.2), trot)


street()


# ------------------------------------------------------------------ bâtiments (modèles Blender du projet)
def window_emission(m, kind):
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    if not b:
        return
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    ma = nt.nodes.new("ShaderNodeMath")
    ma.operation = "MULTIPLY_ADD"
    ma.inputs[1].default_value = 1.7 if kind == "Fenetre" else 0.6
    ma.inputs[2].default_value = 0.8 if kind == "Fenetre" else 0.9
    gt = nt.nodes.new("ShaderNodeMath")
    gt.operation = "GREATER_THAN"
    gt.inputs[1].default_value = 0.2 if kind == "Fenetre" else 0.05
    mu = nt.nodes.new("ShaderNodeMath")
    mu.operation = "MULTIPLY"
    nt.links.new(oi.outputs["Random"], ma.inputs[0])
    nt.links.new(oi.outputs["Random"], gt.inputs[0])
    nt.links.new(ma.outputs[0], mu.inputs[0])
    nt.links.new(gt.outputs[0], mu.inputs[1])
    nt.links.new(mu.outputs[0], b.inputs["Emission Strength"])
    si(b, "Emission Color", (1.0, 0.52, 0.18, 1) if kind == "Fenetre" else (1.0, 0.62, 0.3, 1))


def tune_materials(obj):
    for m in obj.data.materials:
        if not m:
            continue
        base = m.name.split(".")[0]
        try:
            m.use_nodes = True
        except Exception:  # noqa: BLE001
            pass
        if base in ("Fenetre", "Vitrine"):
            window_emission(m, base)
        elif base == "Enseigne":
            b = m.node_tree.nodes.get("Principled BSDF")
            si(b, "Emission Color", (1.0, 0.82, 0.55, 1))
            si(b, "Emission Strength", 0.22)


def load_proto(name):
    path = os.path.join(ROOT, "assets", "models", name + ".glb")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
    for o in new:
        if o.type != "MESH":
            bpy.data.objects.remove(o)
    if len(meshes) > 1:
        bpy.ops.object.select_all(action="DESELECT")
        for m in meshes:
            m.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        bpy.ops.object.join()
    p = meshes[0]
    bpy.ops.object.select_all(action="DESELECT")
    p.select_set(True)
    bpy.context.view_layer.objects.active = p
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    tune_materials(p)
    for c in list(p.users_collection):
        c.objects.unlink(p)
    return p


def fallback_proto(name, w, d, h):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= w
        v.co.y *= d
        v.co.z = (v.co.z + 0.5) * h
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(new_mat("Mur", (0.7, 0.62, 0.5)))
    o = bpy.data.objects.new(name, me)
    return o


PROTO = {}
for nm, dims in (("maison-a", (5, 7, 9)), ("maison-b", (4.5, 6.5, 7)), ("maison-c", (6, 7, 8)),
                 ("maison-d", (4.2, 7, 10)), ("maison-e", (5, 7, 7.5)),
                 ("boutique-a", (5, 7, 10)), ("boutique-b", (6, 7, 7.5)), ("eglise", (10, 20, 22))):
    try:
        PROTO[nm] = load_proto(nm)
        log("modèle chargé", nm, tuple(round(x, 1) for x in PROTO[nm].dimensions))
    except Exception as e:  # noqa: BLE001
        log("MODÈLE ABSENT", nm, str(e)[:80], "-> bloc de secours")
        PROTO[nm] = fallback_proto(nm, *dims)

HOUSES = ["maison-a", "maison-b", "maison-c", "maison-d", "maison-e"]
SHOPS = ["boutique-a", "boutique-b"]
PINS = []        # emplacements des balises « sans site »
WARM = (1.0, 0.62, 0.28)


def put(name, x, y, rot, tag=None):
    proto = PROTO[name]
    o = bpy.data.objects.new(name, proto.data)
    o.matrix_world = Matrix.Translation((x, y, 0.1)) @ Matrix.Rotation(rot, 4, "Z")
    link(o)
    return o


def warm_light(x, y, z, power, radius=0.35, color=WARM):
    ld = bpy.data.lights.new("l", "POINT")
    ld.energy = power
    ld.color = color
    ld.shadow_soft_size = radius
    setp(ld, "use_shadow", False)
    lo = bpy.data.objects.new("l", ld)
    lo.location = (x, y, z)
    link(lo)
    return lo


def row(side):
    y = -30.0
    k = 0
    while y < 112:
        pick = SHOPS[k % 2] if (k % 3 == 1) else random.choice(HOUSES)
        p = PROTO[pick]
        W, D, H = p.dimensions.x, p.dimensions.y, p.dimensions.z
        rot = math.radians(90) if side < 0 else math.radians(-90)
        cx = side * (4.9 + D / 2)
        cy = y + W / 2
        o = put(pick, cx, cy, rot)
        fx = side * 4.9
        if pick in SHOPS:
            warm_light(side * 3.0, cy, 1.7, 220, 0.5, (1.0, 0.7, 0.4))
            if cy > 8 and random.random() < 0.6:
                PINS.append((cx, cy, H, True))
        else:
            if random.random() < 0.5:
                warm_light(side * 3.2, cy, 2.0, 60, 0.4)
            if cy > 8 and random.random() < 0.07:
                PINS.append((cx, cy, H, False))
        y += W + random.choice([0.0, 0.0, 0.15, 0.3, 2.8])
        k += 1


row(-1)
row(1)

# église au bout de la rue + deux maisons qui ferment la place
ch = PROTO["eglise"]
CH_D = ch.dimensions.y
CH_Y = 121 + CH_D / 2
put("eglise", 0, CH_Y, 0)
log("église y=", round(CH_Y, 1), "haut=", round(ch.dimensions.z, 1))


# ------------------------------------------------------------------ lampadaires
lamp_mat = new_mat("fer", (0.02, 0.02, 0.022), rough=0.5, metal=0.8)
glass_mat = new_mat("verre-lampe", (1, 0.8, 0.5), rough=0.2, emit=(1.0, 0.72, 0.38), strength=40)
for i, y in enumerate(range(-24, 118, 13)):
    sx = -1 if i % 2 == 0 else 1
    x = sx * 3.55
    bpy.ops.mesh.primitive_cylinder_add(radius=0.055, depth=4.4, vertices=10, location=(x, y, 2.3))
    bpy.context.active_object.data.materials.append(lamp_mat)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.2, segments=14, ring_count=8, location=(x - sx * 0.35, y, 4.5))
    bpy.context.active_object.data.materials.append(glass_mat)
    warm_light(x - sx * 0.35, y, 4.45, 330, 0.22, (1.0, 0.68, 0.34))


# ------------------------------------------------------------------ balises « commerce sans site »
amber = new_mat("balise", (1, 0.5, 0.1), rough=0.3, emit=(1.0, 0.56, 0.14), strength=22)
beam = new_mat("rayon", (1, 0.5, 0.1), rough=0.3, emit=(1.0, 0.6, 0.2), strength=4)
MARKERS = []
for (px, py, ph, shop) in PINS:
    bpy.ops.mesh.primitive_cylinder_add(radius=0.018, depth=26, vertices=8, location=(px, py, ph + 13.5))
    bpy.context.active_object.data.materials.append(beam)
    bpy.ops.mesh.primitive_ico_sphere_add(radius=0.62, subdivisions=1, location=(px, py, ph + 3.2))
    gem = bpy.context.active_object
    gem.scale = (0.8, 0.8, 1.35)
    gem.data.materials.append(amber)
    for p in gem.data.polygons:
        p.use_smooth = False
    bpy.ops.mesh.primitive_torus_add(major_radius=1.25, minor_radius=0.028, major_segments=48, minor_segments=8,
                                     location=(px, py, ph + 3.2))
    ring = bpy.context.active_object
    ring.data.materials.append(amber)
    MARKERS.append((gem, ring, ph + 3.2, random.uniform(0, 6.28)))
    warm_light(px, py, ph + 3.2, 380, 0.6, (1.0, 0.55, 0.2))
log("balises", len(PINS))


# ------------------------------------------------------------------ lune, lumière d'ambiance, projecteur d'église
moon_pos = Vector((-50, 400, 88))
moon_mat = new_mat("lune", (0.9, 0.95, 1), emit=(0.85, 0.92, 1.0), strength=5)
bpy.ops.mesh.primitive_uv_sphere_add(radius=10, segments=48, ring_count=24, location=moon_pos)
bpy.context.active_object.data.materials.append(moon_mat)
_mn = moon_mat.node_tree
_mb = _mn.nodes["Principled BSDF"]
_mt = _mn.nodes.new("ShaderNodeTexNoise")
si(_mt, "Scale", 2.2)
si(_mt, "Detail", 6)
_mr = _mn.nodes.new("ShaderNodeValToRGB")
_mr.color_ramp.elements[0].position = 0.38
_mr.color_ramp.elements[0].color = (0.55, 0.6, 0.7, 1)
_mr.color_ramp.elements[1].position = 0.62
_mr.color_ramp.elements[1].color = (0.92, 0.95, 1.0, 1)
_mn.links.new(_mt.outputs["Fac"], _mr.inputs["Fac"])
_mn.links.new(_mr.outputs["Color"], _mb.inputs["Emission Color"])

sd = bpy.data.lights.new("lune-lumière", "SUN")
sd.energy = 1.9
sd.color = (0.5, 0.64, 1.0)
sd.angle = math.radians(2.5)
so = bpy.data.objects.new("lune-lumière", sd)
dirv = (Vector((0, 60, 0)) - moon_pos).normalized()
so.rotation_euler = Vector((0.45, 0.35, -0.82)).normalized().to_track_quat("-Z", "Y").to_euler()
link(so)

spot = bpy.data.lights.new("projo-église", "SPOT")
spot.energy = 7000
spot.color = (1.0, 0.8, 0.55)
spot.spot_size = math.radians(34)
spot.spot_blend = 0.6
spot.shadow_soft_size = 0.4
setp(spot, "use_shadow", False)
spo = bpy.data.objects.new("projo-église", spot)
spo.location = (0, 108, 0.6)
spo.rotation_euler = (Vector((0, CH_Y - 4, 12)) - Vector((0, 108, 0.6))).to_track_quat("-Z", "Y").to_euler()
link(spo)

# nappe de brume basse sur la rue
fog_mat = bpy.data.materials.new("brume-basse")
try:
    fog_mat.use_nodes = True
except Exception:  # noqa: BLE001
    pass
fn = fog_mat.node_tree
fn.nodes.clear()
fo = fn.nodes.new("ShaderNodeOutputMaterial")
fv = fn.nodes.new("ShaderNodeVolumePrincipled")
si(fv, "Density", 0.016)
si(fv, "Anisotropy", 0.5)
si(fv, "Color", (0.62, 0.74, 1.0, 1))
fn.links.new(fv.outputs["Volume"], fo.inputs["Volume"])
bpy.ops.mesh.primitive_cube_add(location=(0, 62, 2.2))
fg = bpy.context.active_object
fg.scale = (22, 78, 2.2)
fg.data.materials.append(fog_mat)
fg.display_type = "WIRE"

# poussières lumineuses
mote_mesh = bpy.data.meshes.new("mote")
bm = bmesh.new()
bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.028)
bm.to_mesh(mote_mesh)
bm.free()
mote_mesh.materials.append(new_mat("poussière", (1, 0.9, 0.7), emit=(1.0, 0.85, 0.6), strength=14))
for i in range(170):
    mo = bpy.data.objects.new("mote", mote_mesh)
    x, y, z = random.uniform(-9, 9), random.uniform(-6, 115), random.uniform(0.5, 8)
    mo.location = (x, y, z)
    link(mo)
    mo.keyframe_insert("location", frame=1)
    mo.location = (x + random.uniform(-0.8, 0.8), y + random.uniform(-0.6, 0.6), z + random.uniform(0.2, 1.1))
    mo.keyframe_insert("location", frame=N_FRAMES)


# ------------------------------------------------------------------ caméra
cam_d = bpy.data.cameras.new("cam")
cam_d.lens = 27
cam_d.sensor_width = 36
cam_d.clip_end = 1500
cam = link(bpy.data.objects.new("cam", cam_d))
scene.camera = cam
tgt = link(bpy.data.objects.new("cible", None))
foc = link(bpy.data.objects.new("focus", None))
con = cam.constraints.new("TRACK_TO")
con.target = tgt
con.track_axis = "TRACK_NEGATIVE_Z"
con.up_axis = "UP_Y"
cam_d.dof.use_dof = True
cam_d.dof.focus_object = foc
cam_d.dof.aperture_fstop = 2.2

CAM = [(-24, -40, 30), (-14, -34, 22), (-3, -16, 7.5), (0.6, 4, 3.0), (-0.8, 38, 2.5), (0.5, 72, 2.9),
       (0, 90, 3.6), (3.5, 101, 7.5)]
TGT = [(0, 40, 4), (0, 48, 5), (0, 60, 5), (0.5, 78, 4.5), (0, 100, 5.5), (0, 121, 8), (0, 124, 11),
       (-1.5, CH_Y, ch.dimensions.z * 0.62)]


def spline(pts, u):
    n = len(pts) - 1
    u = max(0.0, min(n - 1e-6, u))
    i = int(u)
    t = u - i
    p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, n)]
    out = []
    for a in range(3):
        out.append(0.5 * ((2 * p1[a]) + (-p0[a] + p2[a]) * t + (2 * p0[a] - 5 * p1[a] + 4 * p2[a] - p3[a]) * t * t
                          + (-p0[a] + 3 * p1[a] - 3 * p2[a] + p3[a]) * t ** 3))
    return Vector(out)


def pose(f):
    s = (f - 1) / (N_FRAMES - 1)
    s = s * 0.8 + (s * s * (3 - 2 * s)) * 0.2
    u = s * (len(CAM) - 1)
    c = spline(CAM, u)
    t = spline(TGT, u * (len(TGT) - 1) / (len(CAM) - 1))
    amp = 0.2 + 0.8 * min(1.0, max(0.0, (u - 2.2) / 1.5)) * (1 - min(1.0, max(0.0, (u - 6.2) / 1.0)))
    c += Vector((math.sin(f * 0.19) * 0.05, math.sin(f * 0.13 + 1.0) * 0.04, math.sin(f * 0.29) * 0.045)) * amp
    t += Vector((math.sin(f * 0.11 + 2) * 0.12, 0, math.sin(f * 0.17) * 0.1)) * amp
    return c, t


def animate(frames):
    for f in frames:
        c, t = pose(f)
        cam.location = c
        tgt.location = t
        d = (t - c)
        foc.location = c + d.normalized() * min(d.length, 24.0)
        for ob in (cam, tgt, foc):
            ob.keyframe_insert("location", frame=f)
        for gem, ring, z0, ph in MARKERS:
            gem.rotation_euler.z = f * 0.045 + ph
            gem.location.z = z0 + math.sin(f * 0.09 + ph) * 0.25
            ring.rotation_euler.z = -f * 0.03 + ph
            ring.location.z = gem.location.z
            for ob in (gem, ring):
                ob.keyframe_insert("rotation_euler", frame=f)
                ob.keyframe_insert("location", frame=f)


if MODE == "preview":
    PREVIEW = [1, 55, 110, 150, 200, 238]
    animate(PREVIEW)
else:
    animate(range(1, N_FRAMES + 1))

# ------------------------------------------------------------------ rendu
r = scene.render
if MODE == "preview":
    r.resolution_x, r.resolution_y = 960, 540
    samples = 14
else:
    r.resolution_x, r.resolution_y = 1920, 1080
    samples = 48
r.resolution_percentage = 100
ev = scene.eevee
setp(ev, "taa_render_samples", samples)
setp(ev, "use_raytracing", True)
setp(ev, "use_shadows", True)
setp(ev, "volumetric_samples", 56)
setp(ev, "volumetric_tile_size", "2")
setp(ev, "volumetric_end", 260.0)
setp(ev, "use_volumetric_shadows", True)
setp(scene.view_settings, "view_transform", "AgX")
for lk in ("AgX - Punchy", "Punchy"):
    if setp(scene.view_settings, "look", lk):
        break
scene.view_settings.exposure = 0.15
setp(scene.render, "use_motion_blur", True)
setp(ev, "motion_blur_shutter", 0.5) if hasattr(ev, "motion_blur_shutter") else None
setp(scene.render, "motion_blur_shutter", 0.22)


def glare():
    try:
        scene.use_nodes = True
        nt = scene.node_tree
        nt.nodes.clear()
        rl = nt.nodes.new("CompositorNodeRLayers")
        gl = nt.nodes.new("CompositorNodeGlare")
        co = nt.nodes.new("CompositorNodeComposite")
        gl.glare_type = "FOG_GLOW"
        gl.quality = "HIGH"
        gl.threshold = 0.8
        gl.size = 8
        nt.links.new(rl.outputs["Image"], gl.inputs["Image"])
        nt.links.new(gl.outputs["Image"], co.inputs["Image"])
        log("glare (compositeur) actif")
        return
    except Exception as e:  # noqa: BLE001
        log("glare v4 impossible:", str(e)[:70])
    try:
        grp = bpy.data.node_groups.new("Compo", "CompositorNodeTree")
        grp.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = grp.nodes.new("CompositorNodeRLayers")
        gl = grp.nodes.new("CompositorNodeGlare")
        go = grp.nodes.new("NodeGroupOutput")
        log("entrées glare:", [i.name for i in gl.inputs])
        for v in ("BLOOM", "Bloom", "FOG_GLOW", "Fog Glow"):
            try:
                gl.inputs["Type"].default_value = v
                log("glare type", v)
                break
            except Exception as e:  # noqa: BLE001
                log("type refusé", v, str(e)[:50])
        si(gl, "Threshold", 1.0)
        si(gl, "Strength", 0.55)
        si(gl, "Size", 0.6)
        si(gl, "Quality", "High")
        grp.links.new(rl.outputs["Image"], gl.inputs["Image"])
        grp.links.new(gl.outputs["Image"], go.inputs[0])
        scene.compositing_node_group = grp
        log("glare (groupe v5) actif")
    except Exception as e:  # noqa: BLE001
        log("glare v5 impossible:", str(e)[:70])


glare()

if MODE == "preview":
    outdir = os.path.join(HERE, "preview")
    os.makedirs(outdir, exist_ok=True)
    r.image_settings.file_format = "PNG"
    for f in PREVIEW:
        scene.frame_set(f)
        r.filepath = os.path.join(outdir, "p_%03d.png" % f)
        bpy.ops.render.render(write_still=True)
        log("image", f, "ok")
else:
    outdir = os.path.join(ROOT, "assets", "video")
    os.makedirs(outdir, exist_ok=True)
    scene.frame_set(1)
    r.image_settings.file_format = "JPEG"
    setp(r.image_settings, "quality", 90)
    r.filepath = os.path.join(outdir, "poster.jpg")
    bpy.ops.render.render(write_still=True)
    log("affiche ok")
    scene.frame_set(1)
    r.image_settings.file_format = "JPEG"
    setp(r.image_settings, "quality", 94)
    fdir = os.path.join(HERE, "frames")
    os.makedirs(fdir, exist_ok=True)
    r.filepath = os.path.join(fdir, "f_####")
    bpy.ops.render.render(animation=True)
    log("images ok")
log("FIN")
