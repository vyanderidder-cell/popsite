# Ville fortifiée autour de la grand-rue (exécuté par realistic.py, dans son espace de noms).
# Relief logique (vallée, colline du château, collines douces, montagnes lointaines), ruelles et
# pâtés de maisons, remparts à tours avec porte, château sur sa colline relié aux remparts,
# champs en patchwork, forêts en massifs.
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

VR = random.Random(77)
TCX, TCY, TRX, TRY = 0.0, 70.0, 70.0, 112.0      # ellipse des remparts (centre, demi-axes)
CAST = Vector((-40.0, 292.0))                      # sommet de la colline du château


def ell(x, y):
    return math.hypot((x - TCX) / TRX, (y - TCY) / TRY)


def _sm(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def relief(x, y):
    e = ell(x, y)
    out = _sm((e - 1.04) / 0.4)                    # 0 dans les murs, 1 dans la campagne
    n1 = noise.fractal(Vector((x * 0.0042, y * 0.0042, 2.3)), 0.5, 2.0, 3)
    h = out * (4.0 + 6.5 * n1 + max(0.0, e - 1.25) * 6.0)
    # montagnes lointaines, larges et douces
    r = math.hypot(x, y - 60)
    m = min(1.0, max(0.0, (r - 320) / 130))
    ridge = 1 - abs(noise.noise(Vector((x * 0.0034, y * 0.0034, 5.1))))
    h += (m ** 1.7) * 52 * (0.45 + 0.55 * ridge) * (0.9 + 0.2 * noise.noise(Vector((x * 0.012, y * 0.012, 1.0))))
    # colline du château (au nord-ouest, juste derrière les remparts)
    dc = math.hypot(x - CAST.x, (y - CAST.y) / 0.85)
    h += 24.0 * math.exp(-((dc / 44.0) ** 4.0)) * _sm((e - 0.98) / 0.15)
    return max(h, 0.0)


G["ground_h"] = relief
ground_h = relief

# ---------------------------------------------------------------- relief du sol
sol = bpy.data.objects.get("sol")
if sol:
    for v in sol.data.vertices:
        x, y = v.co.x + sol.location.x, v.co.y + sol.location.y
        v.co.z = relief(x, y) - sol.location.z - 0.05
    sol.data.update()
    log("relief ville refait")

# anciens cônes « sapin » : on repart de zéro
for o in list(bpy.data.objects):
    if o.name.startswith("sapin"):
        bpy.data.objects.remove(o)


def _forest_ok(x, y):
    e = ell(x, y)
    if e < 1.14:
        return False
    if math.hypot(x - CAST.x, (y - CAST.y) / 0.85) < 30:   # sommet du château dégagé
        return False
    f = noise.noise(Vector((x * 0.0075, y * 0.0075, 4.2)))
    h = relief(x, y)
    if h > 60:
        return VR.random() < 0.55
    if e < 1.8:
        return f > 0.32
    return f > 0.08 or (f > -0.25 and h > 12)


nt_ = 0
for i in range(30000):
    x, y = VR.uniform(-330, 330), VR.uniform(-140, 470)
    if _forest_ok(x, y):
        e_ = bpy.data.objects.new("sapin", None)
        e_.location = (x, y, relief(x, y) - 0.3)
        link(e_)
        nt_ += 1
        if nt_ >= 5200:
            break
for i in range(420):                                       # arbres isolés et haies dans les champs
    x, y = VR.uniform(-260, 260), VR.uniform(-120, 400)
    if ell(x, y) < 1.2:
        continue
    e_ = bpy.data.objects.new("sapin", None)
    e_.location = (x, y, relief(x, y) - 0.3)
    link(e_)
    nt_ += 1
log("emplacements d'arbres", nt_)


# ---------------------------------------------------------------- outils géométrie
def mesh_obj(name, bm, mats):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    o = bpy.data.objects.new(name, me)
    link(o)
    return o


def cube(bm, center, size, angle=0.0, mi=0):
    mat = Matrix.Translation(center) @ Matrix.Rotation(angle, 4, "Z") @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    r = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    for f in {f for v in r["verts"] for f in v.link_faces}:
        f.material_index = mi


def cyl(bm, center, radius, depth, segs=20, r2=None, mi=0):
    mat = Matrix.Translation(center)
    r = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius,
                              radius2=radius if r2 is None else r2, depth=depth, matrix=mat)
    for f in {f for v in r["verts"] for f in v.link_faces}:
        f.material_index = mi
        f.smooth = r2 is None


PIERRE, TOIT, BOIS = NEW["Pierre"], NEW["Toit"], NEW["Colombage"]
PAVE = bpy.data.materials.get("R-Pavés") or PIERRE


# ---------------------------------------------------------------- ruelles et pâtés de maisons
PROTO = G["PROTO"]
put = G["put"]
HOUSES = ["maison-a", "maison-b", "maison-c", "maison-d", "maison-e"]
SHOPS = ["boutique-a", "boutique-b"]
LANES = [-49.0, -26.0, 26.0, 49.0]
CROSS = [(20.0, 26.0), (72.0, 78.0)]
EW_Y = 158.0                                             # rue transversale derrière l'église
BG = []


def _ok(x0, x1, y0, y1, lim=0.94):
    return all(ell(x, y) < lim for x in (x0, x1) for y in (y0, y1))


def _house(pick, cx, cy, rot):
    o = put(pick, cx, cy, rot)
    o["bg"] = True
    BG.append(o)
    return o


for L in LANES:
    for side in (-1, 1):
        y = -46.0
        while y < 190:
            pick = VR.choice(HOUSES * 4 + SHOPS)
            W, D = ANCH[pick]["W"] + 0.05, ANCH[pick]["D"]
            if any(a - 0.5 < y + W and y < b + 0.5 for a, b in CROSS):
                y += 1.0
                continue
            cx = L + side * (2.7 + D / 2)
            cy = y + W / 2
            x0, x1 = cx - D / 2, cx + D / 2
            inner = L * side < 0 and abs(L) < 30
            if _ok(x0, x1, y, y + W) and not (inner and y + W > 140):
                _house(pick, cx, cy, math.radians(90) if side < 0 else math.radians(-90))
            y += W + VR.choice([0.0, 0.0, 0.0, 0.1, 0.25, 1.6])
# rue transversale derrière l'église (maisons des deux côtés, pignons sur rue)
for side in (-1, 1):
    x = -23.0
    while x < 23:
        pick = VR.choice(HOUSES * 3 + SHOPS)
        W, D = ANCH[pick]["W"] + 0.05, ANCH[pick]["D"]
        cx = x + W / 2
        cy = EW_Y + side * (2.7 + D / 2)
        if _ok(x, x + W, cy - D / 2, cy + D / 2):
            _house(pick, cx, cy, 0.0 if side > 0 else math.pi)
        x += W + VR.choice([0.0, 0.0, 0.15, 0.4])
log("maisons de fond", len(BG))

# pavés des ruelles + lanternes de ruelle
bm = bmesh.new()
for L in LANES:
    ys = [y for y in range(-46, 192, 2) if ell(L, y) < 0.97]
    if ys:
        cube(bm, Vector((L, (ys[0] + ys[-1]) / 2, 0.02)), (5.4, ys[-1] - ys[0], 0.08))
for (a, b) in CROSS:
    for xs in ((-62.0, -13.6), (3.4, 62.0)):
        cube(bm, Vector(((xs[0] + xs[1]) / 2, (a + b) / 2, 0.02)), (xs[1] - xs[0], b - a, 0.08))
cube(bm, Vector((0, EW_Y, 0.025)), (48, 5.4, 0.08))
mesh_obj("ruelles", bm, [PAVE])
nl = 0
for L in LANES:
    y = -40.0
    while y < 186:
        if ell(L, y) < 0.93:
            G["warm_light"](L + VR.choice((-1.9, 1.9)), y, 3.4, 110, 0.15, (1.0, 0.58, 0.26))
            nl += 1
        y += VR.uniform(11, 16)
log("lumières de ruelle", nl)


# ---------------------------------------------------------------- remparts, tours, porte
def wall_line(bm, pts, H=9.5, T=2.6, merlon=True):
    for p0, p1 in zip(pts[:-1], pts[1:]):
        d = p1 - p0
        ln = d.length
        if ln < 0.05:
            continue
        ang = math.atan2(d.y, d.x)
        mid = (p0 + p1) / 2
        z0 = min(relief(p0.x, p0.y), relief(p1.x, p1.y)) - 2.0
        top = max(relief(p0.x, p0.y), relief(p1.x, p1.y)) + H
        cube(bm, Vector((mid.x, mid.y, (z0 + top) / 2)), (ln + 0.35, T, top - z0))
        if merlon:
            nrm = Vector((-d.y, d.x)).normalized()
            k = int(ln / 1.7)
            for j in range(k):
                q = p0 + d * ((j + 0.5) / max(k, 1))
                for s in (-1, 1):
                    o = q + nrm * s * (T / 2 - 0.3)
                    cube(bm, Vector((o.x, o.y, top + 0.55)), (0.85, 0.5, 1.1), ang)


def tower(bm, x, y, r=3.4, H=15.0):
    z0 = relief(x, y) - 2.0
    h = relief(x, y) + H - z0
    cyl(bm, Vector((x, y, z0 + h / 2)), r, h, mi=0)
    cyl(bm, Vector((x, y, z0 + h + 0.35)), r + 0.45, 0.7, mi=0)
    rh = r * 2.3
    cyl(bm, Vector((x, y, z0 + h + 0.7 + rh / 2)), r + 0.7, rh, r2=0.05, mi=1)
    return z0 + h


bm = bmesh.new()
N = 72
ring = []
for i in range(N + 1):
    a = -math.pi / 2 + 2 * math.pi * i / N              # départ au sud (porte)
    ring.append(Vector((TCX + TRX * math.cos(a), TCY + TRY * math.sin(a))))
GATE_HALF = 7.2
segs = []
cur = []
for p in ring:
    if abs(p.x) < GATE_HALF and p.y < TCY:
        if cur:
            segs.append(cur)
            cur = []
        continue
    cur.append(p)
if cur:
    segs.append(cur)
for s in segs:
    wall_line(bm, s)
ntw = 0
for i in range(0, N, 4):
    p = ring[i]
    if abs(p.x) < GATE_HALF + 4 and p.y < TCY:
        continue
    top = tower(bm, p.x, p.y, 3.3, 14.0)
    if VR.random() < 0.6:
        G["warm_light"](p.x, p.y, top - 3.0, 160, 0.3, (1.0, 0.55, 0.22))
    ntw += 1
# porte sud : construite en détail dans monuments.py
gy = TCY - TRY
# murailles qui montent jusqu'au château
for (xa, xb) in ((-47.0, (-62.0, 268.0)), (-14.0, (-26.0, 264.0))):
    ya = TCY + TRY * math.sqrt(max(0.0, 1 - (xa / TRX) ** 2))
    pa, pb = Vector((xa, ya)), Vector(xb)
    pts = [pa.lerp(pb, t / 18) for t in range(19)]
    wall_line(bm, pts, H=8.5)
    tower(bm, pb.x, pb.y, 3.0, 12.0)
mesh_obj("remparts", bm, [PIERRE, TOIT])
log("remparts : tours", ntw)


# ---------------------------------------------------------------- château sur sa colline
def place_castle(cobj):
    cz = relief(CAST.x, CAST.y)
    cobj.location = (CAST.x, CAST.y, cz - 1.5)
    cobj.scale = (1.1, 1.1, 1.1)
    cobj.rotation_euler = (0, 0, math.radians(200))
    for k in range(8):
        G["warm_light"](CAST.x + VR.uniform(-16, 16), CAST.y + VR.uniform(-16, 4), cz + VR.uniform(6, 24),
                        700, 0.5, (1.0, 0.6, 0.3))
    log("château sur la colline z=", round(cz, 1))


G["place_castle"] = place_castle


# ---------------------------------------------------------------- champs en patchwork (shader du sol)
solm = bpy.data.materials.get("R-Sol")
if solm:
    nt = solm.node_tree
    b = nt.nodes.get("Principled BSDF")
    lk = b.inputs["Base Color"].links
    if lk:
        srcsock = lk[0].from_socket
        Nn, Ll = nt.nodes.new, nt.links.new
        geo = Nn("ShaderNodeNewGeometry")
        vor = Nn("ShaderNodeTexVoronoi")
        try:
            vor.voronoi_dimensions = "2D"
        except Exception:  # noqa: BLE001
            pass
        si(vor, "Scale", 0.022)
        si(vor, "Randomness", 0.85)
        Ll(geo.outputs["Position"], vor.inputs["Vector"])
        sep = Nn("ShaderNodeSeparateColor")
        Ll(vor.outputs["Color"], sep.inputs[0])
        ramp = Nn("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        cols = [(0.55, 0.85, 0.45), (1.35, 1.1, 0.55), (0.8, 0.58, 0.42), (0.85, 1.05, 0.6), (0.42, 0.62, 0.36),
                (1.15, 1.0, 0.62)]
        els = ramp.color_ramp.elements
        els[0].position = 0.0
        els[0].color = (*cols[0], 1)
        els[1].position = 1 / len(cols)
        els[1].color = (*cols[1], 1)
        for k in range(2, len(cols)):
            e = els.new(k / len(cols))
            e.color = (*cols[k], 1)
        Ll(sep.outputs[0], ramp.inputs["Fac"])
        # sillons
        wav = Nn("ShaderNodeTexWave")
        si(wav, "Scale", 0.9)
        si(wav, "Distortion", 0.3)
        Ll(geo.outputs["Position"], wav.inputs["Vector"])
        wm = Nn("ShaderNodeMapRange")
        si(wm, "To Min", 0.82)
        si(wm, "To Max", 1.0)
        Ll(wav.outputs["Fac"], wm.inputs["Value"])
        fc = Nn("ShaderNodeMix")
        fc.data_type = "RGBA"
        fc.blend_type = "MULTIPLY"
        fc.inputs[0].default_value = 1.0
        Ll(ramp.outputs["Color"], fc.inputs[6])
        Ll(wm.outputs["Result"], fc.inputs[7])
        # masque : hors des murs, en plaine, sous les forêts
        sxyz = Nn("ShaderNodeSeparateXYZ")
        Ll(geo.outputs["Position"], sxyz.inputs[0])
        ex = Nn("ShaderNodeMath"); ex.operation = "DIVIDE"; ex.inputs[1].default_value = TRX
        Ll(sxyz.outputs["X"], ex.inputs[0])
        ey0 = Nn("ShaderNodeMath"); ey0.operation = "SUBTRACT"; ey0.inputs[1].default_value = TCY
        Ll(sxyz.outputs["Y"], ey0.inputs[0])
        ey = Nn("ShaderNodeMath"); ey.operation = "DIVIDE"; ey.inputs[1].default_value = TRY
        Ll(ey0.outputs[0], ey.inputs[0])
        cmb = Nn("ShaderNodeCombineXYZ")
        Ll(ex.outputs[0], cmb.inputs["X"]); Ll(ey.outputs[0], cmb.inputs["Y"])
        vl = Nn("ShaderNodeVectorMath"); vl.operation = "LENGTH"
        Ll(cmb.outputs[0], vl.inputs[0])
        town = Nn("ShaderNodeMapRange"); si(town, "From Min", 1.02); si(town, "From Max", 1.12)
        Ll(vl.outputs["Value"], town.inputs["Value"])
        low = Nn("ShaderNodeMapRange"); si(low, "From Min", 30.0); si(low, "From Max", 18.0)
        Ll(sxyz.outputs["Z"], low.inputs["Value"])
        msk = Nn("ShaderNodeMath"); msk.operation = "MULTIPLY"
        Ll(town.outputs["Result"], msk.inputs[0]); Ll(low.outputs["Result"], msk.inputs[1])
        one = Nn("ShaderNodeMix"); one.data_type = "RGBA"
        one.inputs[6].default_value = (1, 1, 1, 1)
        Ll(msk.outputs[0], one.inputs[0]); Ll(fc.outputs[2], one.inputs[7])
        # dans les murs : terre battue plus sombre
        dk = Nn("ShaderNodeMapRange"); si(dk, "From Min", 0.95); si(dk, "From Max", 1.03)
        si(dk, "To Min", 0.5); si(dk, "To Max", 1.0)
        Ll(vl.outputs["Value"], dk.inputs["Value"])
        dmul = Nn("ShaderNodeMix"); dmul.data_type = "RGBA"; dmul.blend_type = "MULTIPLY"
        dmul.inputs[0].default_value = 1.0
        Ll(one.outputs[2], dmul.inputs[6])
        cdk = Nn("ShaderNodeCombineColor")
        for k in range(3):
            Ll(dk.outputs["Result"], cdk.inputs[k])
        Ll(cdk.outputs[0], dmul.inputs[7])
        fin = Nn("ShaderNodeMix"); fin.data_type = "RGBA"; fin.blend_type = "MULTIPLY"
        fin.inputs[0].default_value = 1.0
        Ll(srcsock, fin.inputs[6]); Ll(dmul.outputs[2], fin.inputs[7])
        Ll(fin.outputs[2], b.inputs["Base Color"])
        log("champs en patchwork")

# brume : couvre toute la ville vue d'en haut, pas seulement la grand-rue
for o in bpy.data.objects:
    if o.data and getattr(o.data, "materials", None) and o.data.materials and o.data.materials[0] \
            and o.data.materials[0].name.startswith("brume-basse"):
        o.location = (0, 70, 2.4)
        o.scale = (66, 110, 2.4)

# neige : seulement au-delà de ce que le relief atteint (collines boisées, pas de dunes blanches)
if solm:
    for n in solm.node_tree.nodes:
        if n.type == "MAP_RANGE" and abs(n.inputs["From Min"].default_value - 66.0) < 0.01:
            n.inputs["From Min"].default_value = 150.0
            n.inputs["From Max"].default_value = 170.0

# toits : un tiers en tuiles brun-rouge, le reste en ardoise (variété vue du ciel)
tm = NEW["Toit"]
tb = tm.node_tree.nodes.get("Principled BSDF")
tl = tb.inputs["Base Color"].links if tb else None
if tl:
    ts = tl[0].from_socket
    Nn, Ll = tm.node_tree.nodes.new, tm.node_tree.links.new
    oi = Nn("ShaderNodeObjectInfo")
    st = Nn("ShaderNodeMath"); st.operation = "GREATER_THAN"; st.inputs[1].default_value = 0.68
    Ll(oi.outputs["Random"], st.inputs[0])
    tint = Nn("ShaderNodeMix"); tint.data_type = "RGBA"
    tint.inputs[6].default_value = (1, 1, 1, 1)
    tint.inputs[7].default_value = (1.9, 1.05, 0.72, 1)
    Ll(st.outputs[0], tint.inputs[0])
    mul = Nn("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"
    mul.inputs[0].default_value = 1.0
    Ll(ts, mul.inputs[6]); Ll(tint.outputs[2], mul.inputs[7])
    Ll(mul.outputs[2], tb.inputs["Base Color"])
    log("toits variés")


# perspective atmosphérique : plus c'est loin, plus ça se fond dans une brume bleutée éclairée par la lune
HAZE_SKIP = ("R-Ciel", "lune", "R-Fenetre", "R-Vitrine", "verre-lampe", "brume", "balise", "gem", "halo")


def apply_haze(start=70.0, end=620.0, maxf=0.72, col=(0.10, 0.13, 0.23)):
    n = 0
    for m in bpy.data.materials:
        if not m.use_nodes or any(m.name.startswith(k) for k in HAZE_SKIP):
            continue
        nt = m.node_tree
        b = next((x for x in nt.nodes if x.type == "BSDF_PRINCIPLED"), None)
        if not b or "Emission Strength" not in b.inputs or b.inputs["Emission Strength"].links \
                or b.inputs["Emission Strength"].default_value > 0.001:
            continue
        cam_ = nt.nodes.new("ShaderNodeCameraData")
        mr = nt.nodes.new("ShaderNodeMapRange")
        si(mr, "From Min", start)
        si(mr, "From Max", end)
        si(mr, "To Min", 0.0)
        si(mr, "To Max", maxf)
        nt.links.new(cam_.outputs["View Distance"], mr.inputs["Value"])
        em = nt.nodes.new("ShaderNodeMath")
        em.operation = "MULTIPLY"
        em.inputs[1].default_value = 0.55
        nt.links.new(mr.outputs["Result"], em.inputs[0])
        b.inputs["Emission Color"].default_value = (*col, 1)
        nt.links.new(em.outputs[0], b.inputs["Emission Strength"])
        bl = b.inputs["Base Color"].links
        if bl:
            src_ = bl[0].from_socket
            inv = nt.nodes.new("ShaderNodeMath")
            inv.operation = "MULTIPLY_ADD"
            inv.inputs[1].default_value = -0.7
            inv.inputs[2].default_value = 1.0
            nt.links.new(mr.outputs["Result"], inv.inputs[0])
            dm = nt.nodes.new("ShaderNodeMix")
            dm.data_type = "RGBA"
            dm.blend_type = "MULTIPLY"
            dm.inputs[0].default_value = 1.0
            nt.links.new(src_, dm.inputs[6])
            cc = nt.nodes.new("ShaderNodeCombineColor")
            for k in range(3):
                nt.links.new(inv.outputs[0], cc.inputs[k])
            nt.links.new(cc.outputs[0], dm.inputs[7])
            nt.links.new(dm.outputs[2], b.inputs["Base Color"])
        n += 1
    log("brume de distance sur", n, "matériaux")


G["apply_haze"] = apply_haze


# =================================================================== V6 : on reste dans les rues
# trajet : porte sud -> grand-rue -> rue à droite -> place du marché -> ruelle -> rue à gauche -> grand-rue -> église
GAPS = [(19.6, 26.4), (71.6, 78.4)]          # ouvertures dans la rangée est de la grand-rue
SQ = (14.6, 37.4, 11.0, 35.0)                 # place du marché (x0, x1, y0, y1)
_proto_meshes = {pr.data for pr in G["PROTO"].values() if getattr(pr, "data", None)}


def _bb(o):
    cs = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return min(c.x for c in cs), max(c.x for c in cs), min(c.y for c in cs), max(c.y for c in cs)


_rm = 0
for o in list(bpy.data.objects):
    if o.type != "MESH" or o.data not in _proto_meshes:
        continue
    x0, x1, y0, y1 = _bb(o)
    if not o.get("bg") and o.location.x > 0 and x0 < 16 and any(y0 < b and y1 > a for a, b in GAPS):
        bpy.data.objects.remove(o)
        _rm += 1
    elif o.get("bg") and x0 < SQ[1] and x1 > SQ[0] and y0 < SQ[3] and y1 > SQ[2]:
        bpy.data.objects.remove(o)
        _rm += 1
for o in list(bpy.data.objects):                 # balises et lumières des maisons retirées
    inside = o.location.x > 2 and any(a - 2.5 < o.location.y < b + 2.5 for a, b in GAPS)
    if not inside:
        continue
    mats = [m.name for m in getattr(o.data, "materials", []) if m] if o.type == "MESH" else []
    if any(m.startswith(("balise", "rayon")) for m in mats) or (o.type == "LIGHT" and o.location.z > 5):
        bpy.data.objects.remove(o)
log("percées et place : objets retirés", _rm)

# --- la place du marché
fab = bpy.data.materials.new("toile-marche")
fab.use_nodes = True
_ft = fab.node_tree
_fb = _ft.nodes.get("Principled BSDF")
_wv = _ft.nodes.new("ShaderNodeTexWave")
si(_wv, "Scale", 1.6)
_tc = _ft.nodes.new("ShaderNodeTexCoord")
_ft.links.new(_tc.outputs["Object"], _wv.inputs["Vector"])
_cr = _ft.nodes.new("ShaderNodeValToRGB")
_cr.color_ramp.interpolation = "CONSTANT"
_cr.color_ramp.elements[0].color = (0.42, 0.05, 0.04, 1)
_cr.color_ramp.elements[1].position = 0.5
_cr.color_ramp.elements[1].color = (0.72, 0.62, 0.44, 1)
_ft.links.new(_wv.outputs["Fac"], _cr.inputs["Fac"])
_ft.links.new(_cr.outputs["Color"], _fb.inputs["Base Color"])
si(_fb, "Roughness", 0.85)
for _k in ("Sheen Weight", "Sheen"):
    if _k in _fb.inputs:
        _fb.inputs[_k].default_value = 0.4
        break
FER = NEW.get("Fer", BOIS)

bm = bmesh.new()
cx_, cy_ = (SQ[0] + SQ[1]) / 2, (SQ[2] + SQ[3]) / 2
cube(bm, Vector((cx_, cy_, 0.03)), (SQ[1] - SQ[0] + 2, SQ[3] - SQ[2] + 2, 0.08))       # pavés de la place
mesh_obj("place-paves", bm, [PAVE])

bm = bmesh.new()                                   # puits
wx, wy = cx_ + 4.5, cy_ - 2.0
cyl(bm, Vector((wx, wy, 0.5)), 1.35, 0.95, segs=28, mi=0)
cyl(bm, Vector((wx, wy, 0.98)), 1.45, 0.12, segs=28, mi=0)
for sx in (-1, 1):
    cube(bm, Vector((wx + sx * 1.15, wy, 1.75)), (0.2, 0.2, 2.4), mi=1)
cube(bm, Vector((wx, wy, 2.85)), (2.7, 0.16, 0.16), mi=1)
for sy in (-1, 1):
    cube(bm, Vector((wx, wy + sy * 0.55, 3.18)), (3.1, 1.25, 0.08), angle=0.0, mi=2)
cyl(bm, Vector((wx, wy, 2.3)), 0.22, 0.32, segs=12, mi=1)
mesh_obj("puits", bm, [PIERRE, BOIS, TOIT])

bm = bmesh.new()                                   # étals de marché
STALLS = [(cx_ - 6.5, cy_ + 6.0, 0.0), (cx_ - 7.0, cy_ - 5.5, 0.0), (cx_ + 5.5, cy_ + 7.0, math.pi / 2)]
for (sx_, sy_, ang) in STALLS:
    M = Matrix.Translation((sx_, sy_, 0)) @ Matrix.Rotation(ang, 4, "Z")
    for px in (-1.3, 1.3):
        for py in (-0.65, 0.65):
            cube(bm, M @ Vector((px, py, 1.15)), (0.11, 0.11, 2.3 if py < 0 else 1.9), ang, mi=0)
    cube(bm, M @ Vector((0, 0, 0.92)), (2.8, 1.4, 0.09), ang, mi=0)
    cube(bm, M @ Vector((0, 0, 0.45)), (2.6, 1.2, 0.05), ang, mi=0)
    for j in range(5):                                   # caisses et paniers sur l'étal
        cube(bm, M @ Vector((-1.0 + j * 0.5, VR.uniform(-0.3, 0.3), 1.08)), (0.38, 0.3, 0.22), ang, mi=0)
mesh_obj("etals", bm, [BOIS])
bm = bmesh.new()
for (sx_, sy_, ang) in STALLS:                       # auvents en toile rayée, inclinés
    M = Matrix.Translation((sx_, sy_, 2.15)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(-0.22, 4, "X")
    r = bmesh.ops.create_cube(bm, size=1.0, matrix=M @ Matrix.Diagonal((3.2, 1.9, 0.03, 1.0)))
mesh_obj("auvents", bm, [fab])

bm = bmesh.new()                                   # tonneaux et caisses empilés
for k in range(14):
    bx, by = VR.uniform(SQ[0] + 1.2, SQ[1] - 1.2), VR.choice((SQ[2] + 1.0, SQ[3] - 1.0, VR.uniform(SQ[2] + 1, SQ[3] - 1)))
    if abs(bx - 26) < 3.2 and SQ[2] + 1.5 < by < SQ[3] - 1.5:
        continue
    if abs(by - 23.3) < 2.6 and bx < 28.5:
        continue
    if any(math.hypot(bx - a_, by - b_) < 2.6 for a_, b_, _ in STALLS) or math.hypot(bx - wx, by - wy) < 2.4:
        continue
    if VR.random() < 0.55:
        cyl(bm, Vector((bx, by, 0.5)), 0.34, 0.92, segs=16, mi=0)
        cyl(bm, Vector((bx, by, 0.5)), 0.37, 0.92 * 0.85, segs=16, r2=0.37, mi=1)
    else:
        cube(bm, Vector((bx, by, 0.3)), (0.62, 0.62, 0.55), VR.uniform(0, 1.5), mi=0)
mesh_obj("tonneaux-place", bm, [BOIS, FER])

bm = bmesh.new()                                   # réverbères de la place
for (lx, ly) in ((SQ[0] + 1.0, SQ[2] + 1.0), (SQ[1] - 1.0, SQ[2] + 1.0), (SQ[0] + 1.0, SQ[3] - 1.0),
                 (SQ[1] - 1.0, SQ[3] - 1.0)):
    cyl(bm, Vector((lx, ly, 1.8)), 0.07, 3.6, segs=10, mi=0)
    cube(bm, Vector((lx, ly, 3.75)), (0.35, 0.35, 0.45), mi=0)
    G["warm_light"](lx, ly, 3.75, 450, 0.25, (1.0, 0.6, 0.3))
mesh_obj("reverberes-place", bm, [FER])
for (sx_, sy_, ang) in STALLS:
    G["warm_light"](sx_, sy_, 1.9, 170, 0.3, (1.0, 0.62, 0.32))
G["warm_light"](wx, wy, 2.6, 140, 0.3, (1.0, 0.6, 0.3))
log("place du marché prête")

# porte fortifiée et église gothique détaillées
exec(compile(open(os.path.join(HERE, "monuments.py"), encoding="utf-8").read(), "monuments.py", "exec"), globals())


# --- trajet caméra au niveau de la rue
def street_camera():
    cam = bpy.data.objects["cam"]
    tgt = bpy.data.objects["cible"]
    foc = bpy.data.objects["focus"]
    N = G["N_FRAMES"]
    chu = Vector((0.0, CH_FRONT + 3.0, 15.0))
    P = [(0, -50, 2.0), (0, -38, 2.05), (0.1, -20, 2.1), (0.2, 4, 2.15), (1.4, 16, 2.2), (5.6, 22.4, 2.25),
         (13, 23.1, 2.3), (21, 23.4, 2.6), (25.4, 27.5, 2.7), (26.2, 38, 2.3), (26.0, 52, 2.2), (25.8, 64, 2.2),
         (24.0, 72.8, 2.2), (17, 75.1, 2.2), (8.5, 75.2, 2.2), (2.6, 77.8, 2.3), (0.7, 84, 2.35), (0.7, 88.5, 2.35),
         (0.8, 92.0, 2.3)]
    pts = [Vector(p) for p in P]

    def cr(i, t):
        p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, len(pts) - 1)]
        return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)

    dense = [cr(i, k / 60) for i in range(len(pts) - 1) for k in range(60)] + [pts[-1]]
    L = [0.0]
    for a_, b_ in zip(dense, dense[1:]):
        L.append(L[-1] + (b_ - a_).length)
    tot = L[-1]

    def at(d):
        d = max(0.0, min(tot, d))
        lo, hi = 0, len(L) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if L[mid] < d:
                lo = mid
            else:
                hi = mid
        t = (d - L[lo]) / max(1e-6, L[hi] - L[lo])
        return dense[lo].lerp(dense[hi], t)

    cam.data.dof.aperture_fstop = 3.4
    for ob in (cam, tgt, foc):
        ob.animation_data_clear()
    for f in range(1, N + 1):
        s = (f - 1) / (N - 1)
        s = s * 0.86 + (s * s * (3 - 2 * s)) * 0.14
        d = s * tot
        c = at(d)
        look = at(d + 10.0) + Vector((0, 0, 0.55 + 1.6 * max(0.0, 1 - d / 30.0)))
        w = _sm((s - 0.86) / 0.14)
        t = look.lerp(chu, w)
        c = c + Vector((math.sin(f * 0.19) * 0.035, math.sin(f * 0.13 + 1) * 0.02, math.sin(f * 0.29) * 0.03))
        cam.location, tgt.location = c, t
        dv = t - c
        foc.location = c + dv.normalized() * min(dv.length, 18.0)
        for ob in (cam, tgt, foc):
            ob.keyframe_insert("location", frame=f)
    cam.data.lens = 27
    cam.data.keyframe_insert("lens", frame=int(N * 0.84))
    cam.data.lens = 19
    cam.data.keyframe_insert("lens", frame=N)
    log("caméra au niveau de la rue, trajet m", round(tot, 1))


G["street_camera"] = street_camera
