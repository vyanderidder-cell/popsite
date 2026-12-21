"""Devanture - version photoréaliste du plan-séquence (Cycles + textures scannées Poly Haven + HDRI).

Reprend la scène de cinematic.py (village, caméra, balises) puis remplace :
  matériaux -> textures scannées projetées (crépi, pierre, tuiles, pavés, bois, sol forestier)
  ciel      -> HDRI de nuit, lune réelle
  arbres    -> vrais arbres scannés, herbe, objets de rue
  moteur    -> Cycles GPU, débruitage, flou de mouvement
Prérequis : blender/fetch_assets.py (crée blender/assets/manifest.json).
Lancement : blender.exe -b --factory-startup --python blender/realistic.py -- preview|final
"""
import json
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RMODE = argv[0] if argv else "preview"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# ---------------------------------------------------------------- 1) scène de base (cinematic.py sans le rendu)
src = open(os.path.join(HERE, "cinematic.py"), encoding="utf-8").read()
cut = src.index('if MODE == "preview":\n    outdir')
V3 = os.path.join(ROOT, "assets", "models_v3", "anchors.json")
ANCH = {}
if os.path.exists(V3):
    ANCH = json.load(open(V3))
    src = src.replace('os.path.join(ROOT, "assets", "models", name + ".glb")',
                      'os.path.join(ROOT, "assets", "models_v3", name + ".glb")')
    src = src.replace("W, D, H = p.dimensions.x, p.dimensions.y, p.dimensions.z",
                      "W, D, H = (ANCH[pick]['W'] + 0.05, ANCH[pick]['D'], p.dimensions.z) if pick in ANCH else (p.dimensions.x, p.dimensions.y, p.dimensions.z)")
    src = src.replace("(-14, -34, 22), (-3, -16, 7.5)", "(-7, -36, 27), (0, -14, 8.8)")
    src = src.replace("(3.5, 101, 7.5)", "(1.2, 102, 6.8)")
    src = src.replace("TGT = [(0, 40, 4), (0, 48, 5),", "TGT = [(0, 72, 17), (0, 60, 9),")
    src = src.replace("(far ** 1.1) * 22 * (0.4 + n)", "(far ** 1.1) * 48 * (0.4 + n)")
    src = src.replace("x_subdivisions=220, y_subdivisions=220", "x_subdivisions=440, y_subdivisions=440")
    cut = src.index('if MODE == "preview":\n    outdir')
sys.argv = [sys.argv[0], "--", "final"]
G = {"__file__": os.path.join(HERE, "cinematic.py"), "__name__": "cinematic", "ANCH": ANCH}
exec(compile(src[:cut], "cinematic.py", "exec"), G)
log, si, setp, link, scene = G["log"], G["si"], G["setp"], G["link"], G["scene"]
N_FRAMES = G["N_FRAMES"]
random.seed(11)

MAN = {}
try:
    MAN = json.load(open(os.path.join(HERE, "assets", "manifest.json"), encoding="utf-8"))
except Exception as e:  # noqa: BLE001
    log("PAS DE MANIFESTE", e)
TEX = MAN.get("textures", {})
log("réaliste : textures", list(TEX), "hdri", (MAN.get("hdri") or {}).get("id"))


# ---------------------------------------------------------------- outils matériaux
def img(nt, path, noncolor=False, proj="BOX"):
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(path, check_existing=True)
    if noncolor:
        n.image.colorspace_settings.name = "Non-Color"
    n.projection = proj
    n.projection_blend = 0.3
    n.interpolation = "Cubic" if not noncolor else "Linear"
    return n


def coords(nt, size, seed_offset=True, coord="Object"):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    s = 1.0 / size
    mp.inputs["Scale"].default_value = (s, s, s)
    out = tc.outputs[coord]
    if seed_offset:
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        mul = nt.nodes.new("ShaderNodeVectorMath")
        mul.operation = "SCALE"
        mul.inputs["Scale"].default_value = 37.0
        nt.links.new(oi.outputs["Random"], mul.inputs[0])
        nt.links.new(mul.outputs[0], mp.inputs["Location"])
    nt.links.new(out, mp.inputs["Vector"])
    return mp.outputs["Vector"]


def scanned(name, role, size, tint=None, rough_mul=1.0, bump=0.35, coord="Object", wet=None, grime=0.0,
            tint_random=None):
    """Matériau Principled à partir d'une texture scannée (projection triplanaire, pas besoin d'UV)."""
    t = TEX.get(role)
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    if not t or "diff" not in t:
        log("texture manquante", role, "-> couleur unie")
        si(b, "Base Color", (*(tint or (0.5, 0.5, 0.5)), 1))
        si(b, "Roughness", 0.8)
        return m
    vec = coords(nt, size, coord=coord)
    d = img(nt, t["diff"])
    nt.links.new(vec, d.inputs["Vector"])
    col = d.outputs["Color"]
    if tint_random:
        # couleur différente par bâtiment : rampe de teintes choisie par l'aléatoire de l'objet
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        rp = nt.nodes.new("ShaderNodeValToRGB")
        rp.color_ramp.interpolation = "CONSTANT"
        els = rp.color_ramp.elements
        els[0].color = (*tint_random[0], 1)
        for i, c in enumerate(tint_random[1:], 1):
            e = els.new(i / len(tint_random))
            e.color = (*c, 1)
        nt.links.new(oi.outputs["Random"], rp.inputs["Fac"])
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.blend_type = "MULTIPLY"
        mx.inputs[0].default_value = 1.0
        nt.links.new(col, mx.inputs[6])
        nt.links.new(rp.outputs["Color"], mx.inputs[7])
        col = mx.outputs[2]
    elif tint:
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.blend_type = "MULTIPLY"
        mx.inputs[0].default_value = 1.0
        mx.inputs[7].default_value = (*tint, 1)
        nt.links.new(col, mx.inputs[6])
        col = mx.outputs[2]
    if grime > 0:
        # salissures : bas des murs plus sombre + taches
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Object"], sep.inputs[0])
        mr = nt.nodes.new("ShaderNodeMapRange")
        si(mr, "From Min", 0.0)
        si(mr, "From Max", 1.6)
        si(mr, "To Min", 1.0)
        si(mr, "To Max", 0.0)
        nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
        nz = nt.nodes.new("ShaderNodeTexNoise")
        si(nz, "Scale", 0.6)
        si(nz, "Detail", 10)
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        mxn = nt.nodes.new("ShaderNodeMath")
        mxn.operation = "MULTIPLY_ADD"
        mxn.inputs[1].default_value = grime
        nt.links.new(nz.outputs["Fac"], mxn.inputs[0])
        nt.links.new(mr.outputs["Result"], mxn.inputs[2])
        clamp = nt.nodes.new("ShaderNodeClamp")
        nt.links.new(mxn.outputs[0], clamp.inputs["Value"])
        dk = nt.nodes.new("ShaderNodeMix")
        dk.data_type = "RGBA"
        dk.blend_type = "MULTIPLY"
        dk.inputs[7].default_value = (0.32, 0.30, 0.27, 1)
        nt.links.new(clamp.outputs[0], dk.inputs[0])
        nt.links.new(col, dk.inputs[6])
        col = dk.outputs[2]
    rough_out = None
    if "rough" in t:
        r = img(nt, t["rough"], noncolor=True)
        nt.links.new(vec, r.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMath")
        mr.operation = "MULTIPLY"
        mr.inputs[1].default_value = rough_mul
        nt.links.new(r.outputs["Color"], mr.inputs[0])
        rough_out = mr.outputs[0]
    if wet is not None:
        # flaques : zones lisses et plus sombres (masque de bruit)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nz = nt.nodes.new("ShaderNodeTexNoise")
        si(nz, "Scale", wet)
        si(nz, "Detail", 6)
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        mask = nt.nodes.new("ShaderNodeMapRange")
        si(mask, "From Min", 0.5)
        si(mask, "From Max", 0.56)
        nt.links.new(nz.outputs["Fac"], mask.inputs["Value"])
        if rough_out is not None:
            lr = nt.nodes.new("ShaderNodeMix")
            lr.data_type = "FLOAT"
            lr.inputs[3].default_value = 0.03
            nt.links.new(mask.outputs["Result"], lr.inputs[0])
            nt.links.new(rough_out, lr.inputs[2])
            rough_out = lr.outputs[0]
        dk = nt.nodes.new("ShaderNodeMix")
        dk.data_type = "RGBA"
        dk.blend_type = "MULTIPLY"
        dk.inputs[7].default_value = (0.45, 0.45, 0.47, 1)
        nt.links.new(mask.outputs["Result"], dk.inputs[0])
        nt.links.new(col, dk.inputs[6])
        col = dk.outputs[2]
        wetmask = mask
    nt.links.new(col, b.inputs["Base Color"])
    if rough_out is not None:
        nt.links.new(rough_out, b.inputs["Roughness"])
    if "disp" in t and bump > 0:
        h = img(nt, t["disp"], noncolor=True)
        nt.links.new(vec, h.inputs["Vector"])
        bp = nt.nodes.new("ShaderNodeBump")
        si(bp, "Strength", bump)
        si(bp, "Distance", 0.02)
        nt.links.new(h.outputs["Color"], bp.inputs["Height"])
        if wet is not None:
            # l'eau aplatit le relief dans les flaques
            inv = nt.nodes.new("ShaderNodeMath")
            inv.operation = "SUBTRACT"
            inv.inputs[0].default_value = 1.0
            nt.links.new(wetmask.outputs["Result"], inv.inputs[1])
            ms = nt.nodes.new("ShaderNodeMath")
            ms.operation = "MULTIPLY"
            ms.inputs[1].default_value = bump
            nt.links.new(inv.outputs[0], ms.inputs[0])
            nt.links.new(ms.outputs[0], bp.inputs["Strength"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def glass_window(name, warm, base_strength, rand_strength, threshold):
    """Vitre : reflet sombre + intérieur éclairé aléatoirement (rideau suggéré par un dégradé)."""
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    si(b, "Base Color", (0.015, 0.017, 0.02, 1))
    si(b, "Roughness", 0.04)
    si(b, "Specular IOR Level", 0.7)
    si(b, "Emission Color", (*warm, 1))
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    si(nz, "Scale", 0.22)
    si(nz, "Detail", 0)
    # bruit par fenêtre : position + aléatoire objet
    add = nt.nodes.new("ShaderNodeVectorMath")
    add.operation = "ADD"
    nt.links.new(tc.outputs["Object"], add.inputs[0])
    nt.links.new(oi.outputs["Random"], add.inputs[1])
    nt.links.new(add.outputs[0], nz.inputs["Vector"])
    on = nt.nodes.new("ShaderNodeMath")
    on.operation = "GREATER_THAN"
    on.inputs[1].default_value = threshold
    nt.links.new(nz.outputs["Fac"], on.inputs[0])
    st = nt.nodes.new("ShaderNodeMath")
    st.operation = "MULTIPLY_ADD"
    st.inputs[1].default_value = rand_strength
    st.inputs[2].default_value = base_strength
    nt.links.new(nz.outputs["Fac"], st.inputs[0])
    tot = nt.nodes.new("ShaderNodeMath")
    tot.operation = "MULTIPLY"
    nt.links.new(on.outputs[0], tot.inputs[0])
    nt.links.new(st.outputs[0], tot.inputs[1])
    # résille de plomb en losanges
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    lines = []
    for op in ("ADD", "SUBTRACT"):
        mx = nt.nodes.new("ShaderNodeMath")
        mx.operation = op
        nt.links.new(sep.outputs["X"], mx.inputs[0])
        nt.links.new(sep.outputs["Z"], mx.inputs[1])
        sc = nt.nodes.new("ShaderNodeMath")
        sc.operation = "MULTIPLY"
        sc.inputs[1].default_value = 1 / 0.16
        nt.links.new(mx.outputs[0], sc.inputs[0])
        fr = nt.nodes.new("ShaderNodeMath")
        fr.operation = "FRACT"
        nt.links.new(sc.outputs[0], fr.inputs[0])
        lt = nt.nodes.new("ShaderNodeMath")
        lt.operation = "LESS_THAN"
        lt.inputs[1].default_value = 0.09
        nt.links.new(fr.outputs[0], lt.inputs[0])
        lines.append(lt)
    mxl = nt.nodes.new("ShaderNodeMath")
    mxl.operation = "MAXIMUM"
    nt.links.new(lines[0].outputs[0], mxl.inputs[0])
    nt.links.new(lines[1].outputs[0], mxl.inputs[1])
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(mxl.outputs[0], inv.inputs[1])
    em = nt.nodes.new("ShaderNodeMath")
    em.operation = "MULTIPLY"
    nt.links.new(tot.outputs[0], em.inputs[0])
    nt.links.new(inv.outputs[0], em.inputs[1])
    nt.links.new(em.outputs[0], b.inputs["Emission Strength"])
    rg = nt.nodes.new("ShaderNodeMix")
    rg.data_type = "FLOAT"
    rg.inputs[2].default_value = 0.04
    rg.inputs[3].default_value = 0.45
    nt.links.new(mxl.outputs[0], rg.inputs[0])
    nt.links.new(rg.outputs[0], b.inputs["Roughness"])
    return m


PASTELS = [(1.0, 0.93, 0.80), (0.96, 0.86, 0.72), (0.92, 0.90, 0.86), (1.0, 0.85, 0.74), (0.88, 0.85, 0.78),
           (0.98, 0.90, 0.68), (0.90, 0.80, 0.72)]
SHUTTERS = [(0.30, 0.42, 0.36), (0.26, 0.36, 0.48), (0.55, 0.20, 0.16), (0.72, 0.70, 0.64), (0.35, 0.30, 0.26)]

NEW = {
    "Mur": scanned("R-Mur", "mur", 2.2, tint_random=PASTELS, grime=0.35, bump=0.25),
    "Toit": scanned("R-Toit", "ardoise" if "ardoise" in TEX else "toit", 1.4,
                    tint=(0.36, 0.38, 0.44) if "ardoise" in TEX else (0.95, 0.78, 0.70), bump=0.7),
    "Pierre": scanned("R-PierreRDC", "pierre", 1.7, tint=(0.92, 0.88, 0.82), grime=0.4, bump=0.7),
    "Colombage": scanned("R-Colombage", "poutre" if "poutre" in TEX else "bois", 0.9,
                         tint=(0.42, 0.34, 0.28), bump=0.5, rough_mul=1.1),
    "Fer": scanned("R-Fer", "none", 1.0, tint=(0.025, 0.025, 0.028)),
    "Encadrement": scanned("R-Pierre", "pierre", 1.4, tint=(1.0, 0.97, 0.9), bump=0.4),
    "Volet": scanned("R-Volet", "bois", 1.2, tint_random=SHUTTERS, bump=0.3, rough_mul=0.9),
    "Porte": scanned("R-Porte", "bois", 1.0, tint=(0.55, 0.42, 0.32), bump=0.35),
    "Enseigne": scanned("R-Enseigne", "bois", 1.0, tint=(0.35, 0.30, 0.26), bump=0.2),
    "Fenetre": glass_window("R-Fenetre", (1.0, 0.46, 0.15), 0.6, 2.2, 0.42),
    "Vitrine": glass_window("R-Vitrine", (1.0, 0.52, 0.22), 0.45, 0.8, 0.15),
}
# l'église : pierre de taille partout
EGLISE_MUR = scanned("R-Eglise", "pierre", 2.0, tint=(0.95, 0.92, 0.86), grime=0.25, bump=0.5)

CH_ME = G["PROTO"]["eglise"].data
for me in {p.data for p in G["PROTO"].values()}:
    for i, mat in enumerate(me.materials):
        if not mat:
            continue
        base = mat.name.split(".")[0]
        if base in NEW:
            me.materials[i] = EGLISE_MUR if (me == CH_ME and base == "Mur") else NEW[base]

# bords chanfreinés (accroche la lumière comme un vrai bâti)
for o in bpy.data.objects:
    if o.type == "MESH" and o.name.split(".")[0] in G["PROTO"]:
        bv = o.modifiers.new("chanfrein", "BEVEL")
        bv.width = 0.025
        bv.segments = 2
        bv.limit_method = "ANGLE"
        setp(o.data, "use_auto_smooth", True)


def apply_scale(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)


for o in list(bpy.data.objects):
    nm = o.name.split(".")[0]
    if nm == "rue":
        apply_scale(o)
        o.data.materials.clear()
        o.data.materials.append(scanned("R-Pavés", "rue", 1.8, rough_mul=0.85, bump=0.8, wet=0.12))
    elif nm == "trottoir":
        apply_scale(o)
        o.data.materials.clear()
        o.data.materials.append(scanned("R-Trottoir", "trottoir", 1.6, bump=0.4, wet=0.25))
    elif nm == "sol":
        o.data.materials.clear()
        o.data.materials.append(scanned("R-Sol", "sol", 2.5, tint=(0.75, 0.8, 0.7), bump=0.5))

# ---------------------------------------------------------------- 2) ciel HDRI de nuit
hd = MAN.get("hdri")
if hd:
    w = scene.world
    nt = w.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_WORLD")
    for n in list(nt.nodes):
        if n is not out:
            nt.nodes.remove(n)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(200))
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(hd["path"])
    bg = nt.nodes.new("ShaderNodeBackground")
    si(bg, "Strength", 2.6)
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    # la caméra voit le dôme bleu étoilé + la lune ; l'éclairage vient de la photo HDRI
    log("hdri", hd["id"])


for m in bpy.data.materials:
    if m.name.startswith("lune"):
        si(m.node_tree.nodes["Principled BSDF"], "Emission Strength", 2.2)

# ---------------------------------------------------------------- 2b) ciel : nuages, voie lactée, halo de lune ; neige sur les sommets
def sky_v3():
    m = bpy.data.materials.new("R-Ciel")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    L = nt.links.new
    out = N("ShaderNodeOutputMaterial")
    em = N("ShaderNodeEmission")
    tc = N("ShaderNodeTexCoord")
    nrm = N("ShaderNodeVectorMath"); nrm.operation = "NORMALIZE"
    L(tc.outputs["Object"], nrm.inputs[0])
    d = nrm.outputs[0]
    sep = N("ShaderNodeSeparateXYZ"); L(d, sep.inputs[0])
    # dégradé heure bleue
    mr = N("ShaderNodeMapRange"); si(mr, "From Min", -0.02); si(mr, "From Max", 0.75)
    L(sep.outputs["Z"], mr.inputs["Value"])
    ramp = N("ShaderNodeValToRGB"); L(mr.outputs["Result"], ramp.inputs["Fac"])
    cr = ramp.color_ramp
    cr.elements[0].position = 0.0; cr.elements[0].color = (0.62, 0.36, 0.24, 1)
    cr.elements[1].position = 1.0; cr.elements[1].color = (0.004, 0.008, 0.028, 1)
    for pos, col in ((0.06, (0.30, 0.27, 0.40, 1)), (0.16, (0.08, 0.15, 0.36, 1)), (0.42, (0.02, 0.045, 0.13, 1))):
        e = cr.elements.new(pos); e.color = col
    sky = ramp.outputs["Color"]

    def add(a, b, fac=1.0, mode="ADD"):
        mx = N("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = mode
        mx.inputs[0].default_value = fac
        L(a, mx.inputs[6]); L(b, mx.inputs[7])
        return mx.outputs[2]

    def scl(x, v):
        mm = N("ShaderNodeVectorMath"); mm.operation = "SCALE"; mm.inputs["Scale"].default_value = v
        L(x, mm.inputs[0]); return mm.outputs[0]

    # étoiles (deux tailles), plus nombreuses en hauteur
    for sc, thr, br in ((260.0, 0.035, 3.0), (620.0, 0.03, 1.6)):
        vo = N("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = sc
        L(d, vo.inputs["Vector"])
        r = N("ShaderNodeValToRGB")
        r.color_ramp.elements[0].position = 0.0; r.color_ramp.elements[0].color = (br, br * 1.03, br * 1.15, 1)
        r.color_ramp.elements[1].position = thr; r.color_ramp.elements[1].color = (0, 0, 0, 1)
        L(vo.outputs["Distance"], r.inputs["Fac"])
        fade = N("ShaderNodeMapRange"); si(fade, "From Min", 0.05); si(fade, "From Max", 0.35)
        L(sep.outputs["Z"], fade.inputs["Value"])
        st = add(r.outputs["Color"], fade.outputs["Result"], 1.0, "MULTIPLY")
        sky = add(sky, st)
    # voie lactée : bande inclinée + nuages de poussière
    ax = N("ShaderNodeVectorMath"); ax.operation = "DOT_PRODUCT"
    ax.inputs[1].default_value = Vector((0.55, -0.35, 0.76)).normalized()
    L(d, ax.inputs[0])
    ab = N("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L(ax.outputs["Value"], ab.inputs[0])
    band = N("ShaderNodeMapRange"); si(band, "From Min", 0.0); si(band, "From Max", 0.22); si(band, "To Min", 1.0); si(band, "To Max", 0.0)
    L(ab.outputs[0], band.inputs["Value"])
    nz = N("ShaderNodeTexNoise"); si(nz, "Scale", 5.0); si(nz, "Detail", 12); si(nz, "Roughness", 0.65)
    L(d, nz.inputs["Vector"])
    dust = N("ShaderNodeValToRGB")
    dust.color_ramp.elements[0].position = 0.35; dust.color_ramp.elements[0].color = (0, 0, 0, 1)
    dust.color_ramp.elements[1].position = 0.75; dust.color_ramp.elements[1].color = (0.11, 0.10, 0.16, 1)
    L(nz.outputs["Fac"], dust.inputs["Fac"])
    mw = add(dust.outputs["Color"], band.outputs["Result"], 1.0, "MULTIPLY")
    hz = N("ShaderNodeMapRange"); si(hz, "From Min", 0.08); si(hz, "From Max", 0.4)
    L(sep.outputs["Z"], hz.inputs["Value"])
    sky = add(sky, add(mw, hz.outputs["Result"], 1.0, "MULTIPLY"))
    # halo de lune
    mdir = (G["moon_pos"] - Vector((0, 120, -20))).normalized()
    md = N("ShaderNodeVectorMath"); md.operation = "DOT_PRODUCT"; md.inputs[1].default_value = mdir
    L(d, md.inputs[0])
    pw = N("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 700.0
    cl = N("ShaderNodeClamp"); L(md.outputs["Value"], cl.inputs["Value"]); L(cl.outputs[0], pw.inputs[0])
    halo = N("ShaderNodeMath"); halo.operation = "MULTIPLY"; halo.inputs[1].default_value = 0.4
    L(pw.outputs[0], halo.inputs[0])
    hc = N("ShaderNodeCombineColor"); L(halo.outputs[0], hc.inputs[0]); L(halo.outputs[0], hc.inputs[1])
    hb = N("ShaderNodeMath"); hb.operation = "MULTIPLY"; hb.inputs[1].default_value = 1.25
    L(halo.outputs[0], hb.inputs[0]); L(hb.outputs[0], hc.inputs[2])
    sky = add(sky, hc.outputs[0])
    # nuages étirés, éclairés par la lune sur le dessus
    mp = N("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.6, 1.6, 5.5)
    L(d, mp.inputs["Vector"])
    cn = N("ShaderNodeTexNoise"); si(cn, "Scale", 2.2); si(cn, "Detail", 14); si(cn, "Roughness", 0.62); si(cn, "Distortion", 0.35)
    L(mp.outputs["Vector"], cn.inputs["Vector"])
    cm = N("ShaderNodeMapRange"); si(cm, "From Min", 0.5); si(cm, "From Max", 0.72)
    L(cn.outputs["Fac"], cm.inputs["Value"])
    band2 = N("ShaderNodeMapRange"); si(band2, "From Min", 0.02); si(band2, "From Max", 0.12)
    L(sep.outputs["Z"], band2.inputs["Value"])
    top = N("ShaderNodeMapRange"); si(top, "From Min", 0.55); si(top, "From Max", 0.3)
    L(sep.outputs["Z"], top.inputs["Value"])
    cmask = N("ShaderNodeMath"); cmask.operation = "MULTIPLY"
    L(cm.outputs["Result"], cmask.inputs[0]); L(band2.outputs["Result"], cmask.inputs[1])
    cmask2 = N("ShaderNodeMath"); cmask2.operation = "MULTIPLY"
    L(cmask.outputs[0], cmask2.inputs[0]); L(top.outputs["Result"], cmask2.inputs[1])
    ccol = N("ShaderNodeMix"); ccol.data_type = "RGBA"
    ccol.inputs[6].default_value = (0.035, 0.045, 0.075, 1)
    ccol.inputs[7].default_value = (0.20, 0.24, 0.34, 1)
    lit = N("ShaderNodeMath"); lit.operation = "POWER"; lit.inputs[1].default_value = 8.0
    L(cl.outputs[0], lit.inputs[0]); L(lit.outputs[0], ccol.inputs[0])
    fin = N("ShaderNodeMix"); fin.data_type = "RGBA"
    L(cmask2.outputs[0], fin.inputs[0]); L(sky, fin.inputs[6]); L(ccol.outputs[2], fin.inputs[7])
    L(fin.outputs[2], em.inputs["Color"])
    si(em, "Strength", 1.6)
    L(em.outputs[0], out.inputs["Surface"])
    return m


# la lune posée sur le dôme : son halo et le disque restent alignés quel que soit le point de vue
for o in bpy.data.objects:
    if o.type == "MESH" and o.data.materials and o.data.materials[0] and o.data.materials[0].name.startswith("lune"):
        c0 = Vector((0, 120, -20))
        o.location = c0 + (G["moon_pos"] - c0).normalized() * 590
        o.scale = (2.4, 2.4, 2.4)
for o in bpy.data.objects:
    if o.name.split(".")[0] == "ciel":
        o.data.materials.clear()
        o.data.materials.append(sky_v3())
        o.hide_render = False
        log("ciel V3")

solm = bpy.data.materials.get("R-Sol")
if solm:
    nt = solm.node_tree
    b = nt.nodes.get("Principled BSDF")
    lk = b.inputs["Base Color"].links
    if lk:
        srcsock = lk[0].from_socket
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        sp = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geo.outputs["Position"], sp.inputs[0])
        nzs = nt.nodes.new("ShaderNodeTexNoise"); si(nzs, "Scale", 0.08); si(nzs, "Detail", 6)
        nt.links.new(geo.outputs["Position"], nzs.inputs["Vector"])
        hh = nt.nodes.new("ShaderNodeMath"); hh.operation = "MULTIPLY_ADD"; hh.inputs[1].default_value = 18.0
        nt.links.new(nzs.outputs["Fac"], hh.inputs[0]); nt.links.new(sp.outputs["Z"], hh.inputs[2])
        sn = nt.nodes.new("ShaderNodeMapRange"); si(sn, "From Min", 66.0); si(sn, "From Max", 78.0)
        nt.links.new(hh.outputs[0], sn.inputs["Value"])
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"
        mx.inputs[7].default_value = (0.17, 0.19, 0.25, 1)
        nt.links.new(sn.outputs["Result"], mx.inputs[0]); nt.links.new(srcsock, mx.inputs[6])
        nt.links.new(mx.outputs[2], b.inputs["Base Color"])
        log("neige sur les sommets")

# ---------------------------------------------------------------- 2c) ville fortifiée, relief, champs (ville.py)
exec(compile(open(os.path.join(HERE, "ville.py"), encoding="utf-8").read(), "ville.py", "exec"), globals())

# ---------------------------------------------------------------- 3) vrais arbres, herbe, décor
def load_model(entry):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=entry["path"])
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        o.select_set(False)
    bpy.context.view_layer.objects.active = None
    col = bpy.data.collections.new("m-" + entry["id"])
    for o in new:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
    meshes = [o for o in new if o.type == "MESH"]
    if not meshes:
        return None, 1.0
    pts = [(o.matrix_world @ Vector(c)) for o in meshes for c in o.bound_box]
    zs = [p.z for p in pts]
    h = max(zs) - min(zs)
    col.instance_offset = ((min(p.x for p in pts) + max(p.x for p in pts)) / 2,
                           (min(p.y for p in pts) + max(p.y for p in pts)) / 2, min(zs))
    log("modèle", entry["id"], "objets", len(new), "hauteur", round(h, 2))
    return col, h


def instance(col, loc, rot, s):
    e = bpy.data.objects.new("inst", None)
    e.instance_type = "COLLECTION"
    e.instance_collection = col
    e.location = loc
    e.rotation_euler = (0, 0, rot)
    e.scale = (s, s, s)
    link(e)
    return e


models = MAN.get("models", {})
trees = []
for t in [m for m in models.get("arbres", []) if m["id"] != "fir_sapling"]:
    try:
        c, h = load_model(t)
        if c:
            trees.append((c, h))
    except Exception as e:  # noqa: BLE001
        log("arbre raté", t.get("id"), e)
if trees:
    swapped = 0
    for o in list(bpy.data.objects):
        if o.name.startswith("sapin"):
            if abs(o.location.x) < 12:
                bpy.data.objects.remove(o)
                continue
            c, h = random.choice(trees)
            s = random.uniform(7, 15) / max(h, 0.1)
            instance(c, o.location.copy(), random.uniform(0, 6.28), s)
            bpy.data.objects.remove(o)
            swapped += 1
    log("arbres remplacés", swapped)

grass = []
for t in models.get("herbe", []):
    try:
        c, h = load_model(t)
        if c:
            grass.append((c, h))
    except Exception as e:  # noqa: BLE001
        log("herbe ratée", t.get("id"), e)
if grass:
    ground_h = G["ground_h"]
    n = 0
    for i in range(9000):
        x = random.choice((-1, 1)) * random.uniform(11.5, 140)
        y = random.uniform(-90, 250)
        if ell(x, y) < 1.06:
            continue
        c, h = random.choice(grass)
        instance(c, (x, y, ground_h(x, y) - 0.05), random.uniform(0, 6.28), random.uniform(0.7, 1.4))
        n += 1
    for i in range(900):   # touffes au pied des façades et le long des trottoirs
        sx = random.choice((-1, 1))
        y = random.uniform(-25, 115)
        c, h = random.choice(grass)
        instance(c, (sx * random.uniform(4.75, 4.95), y, 0.17), random.uniform(0, 6.28), random.uniform(0.25, 0.5))
        n += 1
    log("touffes d'herbe", n)

PROPS = {}
for t in models.get("decor", []):
    if t["id"] in ("barrel_03", "wooden_crate_01", "potted_plant_02", "Lantern_01"):
        try:
            c, h = load_model(t)
            if c:
                PROPS[t["id"]] = (c, h)
        except Exception as e:  # noqa: BLE001
            log("décor raté", t.get("id"), e)
poutre_mat = NEW["Colombage"]
lant = 0
for o in list(bpy.data.objects):
    base = o.name.split(".")[0]
    if o.type != "MESH" or base not in ANCH:
        continue
    a = ANCH[base]
    M = o.matrix_world
    bgh = bool(o.get("bg"))
    if bgh and random.random() < 0.55:
        continue
    # lanterne suspendue au bras de fer + vraie lumière
    p = M @ Vector(a["lantern"])
    if "Lantern_01" in PROPS:
        c, h = PROPS["Lantern_01"]
        instance(c, p, random.uniform(0, 6.28), 0.55 / max(h, 0.05))
    G["warm_light"](p.x, p.y, p.z + 0.2, 90, 0.06, (1.0, 0.55, 0.2))
    lant += 1
    # tonneaux et caisses devant les boutiques
    if bgh:
        continue
    if a["shop"]:
        for k in range(random.randint(3, 6)):
            if "barrel_03" in PROPS:
                c, h = PROPS["barrel_03"]
                q = M @ Vector((-a["W"] / 2 + 0.5 + (k % 3) * 0.62, -a["D"] / 2 - 0.55 - (k // 3) * 0.6, 0.0))
                instance(c, (q.x, q.y, 0.17), random.uniform(0, 6.28), random.uniform(0.95, 1.05))
        for k in range(random.randint(1, 3)):
            if "wooden_crate_01" in PROPS:
                c, h = PROPS["wooden_crate_01"]
                q = M @ Vector((a["W"] / 2 - 0.4, -a["D"] / 2 - 0.5, 0.0))
                instance(c, (q.x, q.y, 0.17 + k * h), random.uniform(-0.3, 0.3), 1.0)
    elif random.random() < 0.5 and "potted_plant_02" in PROPS:
        c, h = PROPS["potted_plant_02"]
        q = M @ Vector((-a["W"] / 2 + 0.5, -a["D"] / 2 - 0.35, 0.0))
        instance(c, (q.x, q.y, 0.17), random.uniform(0, 6.28), 1.0)
log("lanternes", lant)

# bornes en bois le long de la chaussée
import bmesh  # noqa: E402
_bm = bmesh.new()
bmesh.ops.create_cone(_bm, cap_ends=True, segments=12, radius1=0.11, radius2=0.1, depth=0.85)
bmesh.ops.bevel(_bm, geom=list(_bm.edges), offset=0.02, segments=2, affect="EDGES")
BORNE = bpy.data.meshes.new("borne")
_bm.to_mesh(BORNE)
_bm.free()
BORNE.materials.append(poutre_mat)
bpy.context.view_layer.objects.active = None
for sx in (-1, 1):
    y = -20.0
    while y < 112:
        if sx > 0 and any(a - 1.0 < y < b + 1.0 for a, b in GAPS):
            y += 2.2
            continue
        b = bpy.data.objects.new("borne", BORNE)
        b.location = (sx * 3.32, y, 0.5)
        link(b)
        y += 2.2

# château sur sa butte, derrière l'église
ch_path = os.path.join(ROOT, "assets", "models_v3", "chateau.glb")
if os.path.exists(ch_path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=ch_path)
    cobj = [o for o in bpy.data.objects if o not in before and o.type == "MESH"][0]
    for i, mat in enumerate(cobj.data.materials):
        base = mat.name.split(".")[0] if mat else ""
        if base in NEW:
            cobj.data.materials[i] = NEW[base]
    place_castle(cobj)
    log("château placé")

# ---------------------------------------------------------------- 3b) passants (personnage animé, marche en boucle)
def add_people():
    path = os.path.join(HERE, "assets", "people", "Michelle.glb")
    walk_src = os.path.join(HERE, "assets", "people", "Soldier.glb")
    if not (os.path.exists(path) and os.path.exists(walk_src)):
        log("pas de personnages")
        return
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    except Exception:  # noqa: BLE001
        pass
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=walk_src)
    new = [o for o in bpy.data.objects if o not in before]
    walk = bpy.data.actions.get("Walk")
    if walk:
        walk.use_fake_user = True
    for o in new:
        o.select_set(False)
    bpy.context.view_layer.objects.active = None
    arm = next(o for o in new if o.type == "ARMATURE")
    meshes = [o for o in new if o.type == "MESH" and o.find_armature() == arm]
    for o in new:
        if o is not arm and o not in meshes:
            bpy.data.objects.remove(o)
    if arm.animation_data:
        arm.animation_data.action = None
        for t in list(arm.animation_data.nla_tracks):
            arm.animation_data.nla_tracks.remove(t)
    # vêtements : teinte différente par passant
    for me in meshes:
        for mat in me.data.materials:
            if not mat or not mat.use_nodes:
                continue
            nt = mat.node_tree
            b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not b or not b.inputs["Base Color"].links:
                continue
            srcs = b.inputs["Base Color"].links[0].from_socket
            hs = nt.nodes.new("ShaderNodeHueSaturation")
            oi = nt.nodes.new("ShaderNodeObjectInfo")
            hm = nt.nodes.new("ShaderNodeMapRange")
            si(hm, "To Min", 0.44)
            si(hm, "To Max", 0.58)
            nt.links.new(oi.outputs["Random"], hm.inputs["Value"])
            nt.links.new(hm.outputs["Result"], hs.inputs["Hue"])
            si(hs, "Saturation", 0.2)
            vm = nt.nodes.new("ShaderNodeMapRange")
            si(vm, "To Min", 0.16)
            si(vm, "To Max", 0.42)
            nt.links.new(oi.outputs["Random"], vm.inputs["Value"])
            nt.links.new(vm.outputs["Result"], hs.inputs["Value"])
            nt.links.new(srcs, hs.inputs["Color"])
            nt.links.new(hs.outputs["Color"], b.inputs["Base Color"])
    cycle = (walk.frame_range[1] - walk.frame_range[0]) if walk else 24.8

    def set_walk(a, off):
        ad = a.animation_data or a.animation_data_create()
        ad.action = None
        for t in list(ad.nla_tracks):
            ad.nla_tracks.remove(t)
        if not walk:
            return
        tr = ad.nla_tracks.new()
        st = tr.strips.new("marche", int(1 - off), walk)
        st.repeat = math.ceil((N_FRAMES + cycle) / cycle) + 1
        if hasattr(st, "action_slot") and hasattr(walk, "slots") and len(walk.slots):
            try:
                st.action_slot = walk.slots[0]
            except Exception:  # noqa: BLE001
                pass

    def posed_extent():
        bpy.context.scene.frame_set(12)
        dg = bpy.context.evaluated_depsgraph_get()
        pts = []
        for me in meshes:
            ev = me.evaluated_get(dg)
            mw = ev.matrix_world
            vs = ev.to_mesh().vertices
            for vi in range(0, len(vs), 7):
                pts.append(mw @ vs[vi].co)
            ev.to_mesh_clear()
        head = arm.pose.bones.get("mixamorig:Head")
        foot = arm.pose.bones.get("mixamorig:LeftFoot")
        hz = (arm.matrix_world @ head.head).z if head else 0
        fz = (arm.matrix_world @ foot.head).z if foot else 0
        return min(p.z for p in pts), max(p.z for p in pts), hz - fz

    set_walk(arm, 0)
    arm.rotation_mode = "XYZ"
    best = None
    for rx in (0.0, math.pi / 2, -math.pi / 2):
        arm.rotation_euler = (rx, 0, 0)
        zmn, zmx, up = posed_extent()
        log("orientation essai", round(math.degrees(rx)), "hauteur", round(zmx - zmn, 2), "tête-pied", round(up, 2))
        if best is None or up > best[1]:
            best = (rx, up, zmn)
    arm.rotation_euler = (best[0], 0, 0)
    zmin = posed_extent()[0]
    BASE_S = arm.scale.copy()
    BASE_R = (arm.rotation_quaternion.to_euler() if arm.rotation_mode == "QUATERNION" else arm.rotation_euler.copy())
    log("personnage", arm.name, "échelle", tuple(round(v, 3) for v in BASE_S), "rot", tuple(round(v, 2) for v in BASE_R),
        "bones", [b.name for b in arm.data.bones][:3], "walk", walk and walk.name)
    speed = 1.32 / cycle * 1.0          # mètres par image (pas ~1,3 m par cycle)
    rnd = random.Random(5)
    spots = []
    for k in range(26):
        lane = rnd.choice((-1, 1))
        side = rnd.random() < 0.75
        x = lane * (rnd.uniform(3.7, 4.3) if side else rnd.uniform(1.3, 2.4))
        y0 = rnd.uniform(-8, 112)
        dirn = rnd.choice((-1, 1))
        spots.append((x, y0, dirn))
    for k in range(9):                    # passants dans la ruelle et sur la place
        spots.append((26 + rnd.choice((-1, 1)) * rnd.uniform(0.7, 1.9), rnd.uniform(14, 70), rnd.choice((-1, 1))))
    n = 0
    arm.animation_data.action = None
    for t in list(arm.animation_data.nla_tracks):
        arm.animation_data.nla_tracks.remove(t)
    for i, (x, y0, dirn) in enumerate(spots):
        a2 = arm if i == 0 else arm.copy()
        if i:
            a2.data = arm.data
            link(a2)
            if a2.animation_data:
                a2.animation_data.action = None
                for t in list(a2.animation_data.nla_tracks):
                    a2.animation_data.nla_tracks.remove(t)
        for me in meshes:
            m2 = me if i == 0 else me.copy()
            if i:
                link(m2)
                m2.parent = a2
                for md in m2.modifiers:
                    if md.type == "ARMATURE":
                        md.object = a2
        s = rnd.uniform(0.95, 1.12)
        a2.scale = BASE_S * s
        a2.rotation_mode = "XYZ"
        a2.rotation_euler = (BASE_R.x, BASE_R.y, BASE_R.z + (math.pi if dirn > 0 else 0.0))
        if not a2.animation_data:
            a2.animation_data_create()
        z = 0.06 if abs(x) > 10 else (0.17 if abs(x) > 3.3 else 0.03)
        a2.location = (x, y0, z - zmin * s)
        a2.keyframe_insert("location", frame=1)
        a2.location = (x, y0 + dirn * speed * s * (N_FRAMES - 1), z - zmin * s)
        a2.keyframe_insert("location", frame=N_FRAMES)
        if a2.animation_data and a2.animation_data.action:
            for fc in getattr(a2.animation_data.action, "fcurves", []):
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"
        if walk:
            ad = a2.animation_data
            tr = ad.nla_tracks.new()
            off = rnd.uniform(0, cycle)
            st = tr.strips.new("marche", int(1 - off), walk)
            st.repeat = math.ceil((N_FRAMES + cycle) / cycle) + 1
            if hasattr(st, "action_slot") and hasattr(walk, "slots") and len(walk.slots):
                try:
                    st.action_slot = walk.slots[0]
                except Exception:  # noqa: BLE001
                    pass
        n += 1
    # la marche en place doit glisser sans patiner : interpolation linéaire déjà posée
    log("passants", n, "cycle", round(cycle, 1))


try:
    add_people()
except Exception as e:  # noqa: BLE001
    log("passants ratés", e)

street_camera()

try:
    apply_haze()
except Exception as e:  # noqa: BLE001
    log("brume de distance impossible", e)

# ---------------------------------------------------------------- 4) lumières plus physiques
for o in bpy.data.objects:
    if o.type == "LIGHT" and o.data.type == "POINT":
        o.data.energy *= 1.0
        o.data.shadow_soft_size = max(o.data.shadow_soft_size, 0.12)
        setp(o.data, "use_shadow", True)
    if o.type == "LIGHT" and o.data.type == "SUN":
        o.data.energy = 1.4
        o.data.color = (0.52, 0.66, 1.0)
# brume plus fine (Cycles est plus sensible au volume)
for m in bpy.data.materials:
    if m.name.startswith("brume-basse"):
        for n in m.node_tree.nodes:
            if n.type == "PRINCIPLED_VOLUME":
                si(n, "Density", 0.005)
                si(n, "Color", (0.55, 0.68, 1.0, 1))
if scene.world.node_tree:
    pass

# halo plus discret (Cycles produit de vraies hautes lumières)
grp = getattr(scene, "compositing_node_group", None)
if grp:
    for n in grp.nodes:
        if n.type == "GLARE":
            si(n, "Threshold", 1.6)
            si(n, "Strength", 0.22)
            si(n, "Size", 0.5)

# ---------------------------------------------------------------- 5) Cycles
scene.render.engine = "CYCLES"
cy = scene.cycles
prefs = bpy.context.preferences.addons["cycles"].preferences
dev = None
for t in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
    try:
        prefs.compute_device_type = t
        prefs.get_devices()
        ds = [d for d in prefs.devices if d.type == t]
        if ds:
            for d in prefs.devices:
                d.use = d.type == t
            dev = t
            break
    except Exception:  # noqa: BLE001
        continue
cy.device = "GPU" if dev else "CPU"
log("Cycles sur", cy.device, dev)
final = RMODE == "final"
cy.samples = 128 if final else 64
setp(cy, "use_adaptive_sampling", True)
setp(cy, "adaptive_threshold", 0.025 if final else 0.05)
setp(cy, "use_denoising", True)
setp(cy, "denoiser", "OPTIX" if dev == "OPTIX" else "OPENIMAGEDENOISE")
setp(cy, "max_bounces", 6)
setp(cy, "diffuse_bounces", 3)
setp(cy, "glossy_bounces", 3)
setp(cy, "transmission_bounces", 4)
setp(cy, "volume_bounces", 0)
setp(cy, "transparent_max_bounces", 8)
setp(cy, "caustics_reflective", False)
setp(cy, "caustics_refractive", False)
setp(cy, "blur_glossy", 1.0)
setp(cy, "volume_step_rate", 4.0)
setp(cy, "sample_clamp_indirect", 6.0)
setp(scene.render, "use_persistent_data", True)
setp(scene.render, "use_motion_blur", True)
setp(scene.render, "motion_blur_shutter", 0.3)
scene.view_settings.exposure = -0.1
for lk in ("AgX - Medium High Contrast", "AgX - Punchy", "Medium High Contrast"):
    if setp(scene.view_settings, "look", lk):
        break

r = scene.render
r.resolution_x, r.resolution_y = (1920, 1080) if final else (960, 540)
r.resolution_percentage = 100
if final:
    outdir = os.path.join(HERE, "frames_v7")
    os.makedirs(outdir, exist_ok=True)
    r.image_settings.file_format = "JPEG"
    setp(r.image_settings, "quality", 94)
    scene.frame_set(1)
    r.filepath = os.path.join(outdir, "f_####")
    setp(r, "use_overwrite", False)   # reprise possible si le rendu est coupé
    setp(r, "use_placeholder", True)
    bpy.ops.render.render(animation=True)
    log("images ok")
else:
    outdir = os.path.join(HERE, "preview_v3")
    os.makedirs(outdir, exist_ok=True)
    r.image_settings.file_format = "JPEG"
    setp(r.image_settings, "quality", 92)
    for f in (1, 40, 75, 110, 150, 190, 230, 270, 300):
        scene.frame_set(f)
        r.filepath = os.path.join(outdir, "p_%03d.jpg" % f)
        bpy.ops.render.render(write_still=True)
        log("aperçu", f)
log("FIN")
