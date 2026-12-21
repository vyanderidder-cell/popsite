# Porte fortifiée et église gothique détaillées (exécuté à la fin de ville.py, même espace de noms).
# Arcs brisés en vrais volumes, claveaux saillants, herse, vantaux ouverts, mâchicoulis, bannières, torches ;
# façade d'église avec portail à voussures, rosace à remplage et vitraux, gâble, contreforts à pinacles,
# tour-clocher avec abat-son, horloge et flèche à crochets.
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

# ---------------------------------------------------------------- matériaux
TAILLE = scanned("R-Taille", "taille", 2.6, tint=(0.92, 0.88, 0.82), bump=0.9, grime=0.35) \
    if TEX.get("taille") else PIERRE
EGL = scanned("R-Eglise", "eglise", 2.4, tint=(1.0, 0.95, 0.86), bump=0.8, grime=0.4) \
    if TEX.get("eglise") else PIERRE
FER_ = NEW.get("Fer", BOIS)


def _emit_mat(name, col, strength):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    si(b, "Base Color", (*col, 1))
    si(b, "Emission Color", (*col, 1))
    si(b, "Emission Strength", strength)
    si(b, "Roughness", 0.4)
    return m


FLAMME = _emit_mat("flamme-torche", (1.0, 0.45, 0.12), 30.0)

# vitrail : cellules de couleurs (rouge, bleu, or, vert) qui brillent de l'intérieur
VIT = bpy.data.materials.new("vitrail")
VIT.use_nodes = True
_vt = VIT.node_tree
_vb = _vt.nodes.get("Principled BSDF")
_vtc = _vt.nodes.new("ShaderNodeTexCoord")
_vor = _vt.nodes.new("ShaderNodeTexVoronoi")
si(_vor, "Scale", 3.2)
_vt.links.new(_vtc.outputs["Object"], _vor.inputs["Vector"])
_vsep = _vt.nodes.new("ShaderNodeSeparateColor")
_vt.links.new(_vor.outputs["Color"], _vsep.inputs[0])
_vr = _vt.nodes.new("ShaderNodeValToRGB")
_vr.color_ramp.interpolation = "CONSTANT"
_vcols = [(0.9, 0.12, 0.06), (0.1, 0.22, 0.95), (1.0, 0.62, 0.12), (0.15, 0.6, 0.25), (0.75, 0.1, 0.5),
          (1.0, 0.8, 0.35)]
_vr.color_ramp.elements[0].color = (*_vcols[0], 1)
_vr.color_ramp.elements[1].position = 1 / len(_vcols)
_vr.color_ramp.elements[1].color = (*_vcols[1], 1)
for _k in range(2, len(_vcols)):
    _e = _vr.color_ramp.elements.new(_k / len(_vcols))
    _e.color = (*_vcols[_k], 1)
_vt.links.new(_vsep.outputs[0], _vr.inputs["Fac"])
_vt.links.new(_vr.outputs["Color"], _vb.inputs["Base Color"])
_vt.links.new(_vr.outputs["Color"], _vb.inputs["Emission Color"])
si(_vb, "Emission Strength", 4.5)
si(_vb, "Roughness", 0.25)

BANN = bpy.data.materials.new("banniere")
BANN.use_nodes = True
_bt = BANN.node_tree
_bb2 = _bt.nodes.get("Principled BSDF")
_btc = _bt.nodes.new("ShaderNodeTexCoord")
_bsx = _bt.nodes.new("ShaderNodeSeparateXYZ")
_bt.links.new(_btc.outputs["Object"], _bsx.inputs[0])
_bmr = _bt.nodes.new("ShaderNodeMath")
_bmr.operation = "PINGPONG"
_bmr.inputs[1].default_value = 0.35
_bt.links.new(_bsx.outputs["X"], _bmr.inputs[0])
_bcr = _bt.nodes.new("ShaderNodeValToRGB")
_bcr.color_ramp.interpolation = "CONSTANT"
_bcr.color_ramp.elements[0].color = (0.45, 0.03, 0.03, 1)
_bcr.color_ramp.elements[1].position = 0.12
_bcr.color_ramp.elements[1].color = (0.5, 0.04, 0.035, 1)
_eg = _bcr.color_ramp.elements.new(0.0)
_eg.color = (0.85, 0.6, 0.15, 1)
_bt.links.new(_bmr.outputs[0], _bcr.inputs["Fac"])
_bt.links.new(_bcr.outputs["Color"], _bb2.inputs["Base Color"])
si(_bb2, "Roughness", 0.8)

HORL = _emit_mat("cadran", (0.95, 0.88, 0.7), 0.6)


# ---------------------------------------------------------------- outils
def box_m(bm, M, mi=0):
    r = bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    for f in {f for v in r["verts"] for f in v.link_faces}:
        f.material_index = mi


def pointed(cx, span, zs, n=22, ratio=1.0):
    """Arc brisé (équilatéral si ratio=1) de gauche à droite, en coordonnées (x, z)."""
    r = span * ratio
    off = r - span / 2
    a0 = math.pi
    a1 = math.pi - math.acos(off / r)
    left = [(cx + off + r * math.cos(a0 + (a1 - a0) * i / n), zs + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]
    right = [(2 * cx - x, z) for (x, z) in reversed(left)][1:]
    return left + right


def circle(cx, cz, r, n=48):
    return [(cx + r * math.cos(-2 * math.pi * i / n), cz + r * math.sin(-2 * math.pi * i / n)) for i in range(n + 1)]


def sweep(bm, pts, y, radial, depth, sign=1.0, mi=0, gap=0.0, every=1):
    """Bande (moulure, voussure) qui suit une courbe dans le plan x-z, épaisseur `radial`, saillie `depth`."""
    for i in range(0, len(pts) - 1, every):
        (x0, z0), (x1, z1) = pts[i], pts[min(i + every, len(pts) - 1)]
        tx, tz = x1 - x0, z1 - z0
        ln = math.hypot(tx, tz)
        if ln < 1e-4:
            continue
        th = math.atan2(tz, tx)
        nx, nz = -tz / ln, tx / ln
        cxm = (x0 + x1) / 2 + nx * sign * radial / 2
        czm = (z0 + z1) / 2 + nz * sign * radial / 2
        M = Matrix.Translation((cxm, y, czm)) @ Matrix.Rotation(-th, 4, "Y") @ Matrix.Diagonal(
            (max(0.02, ln - gap + 0.02), depth, radial, 1.0))
        box_m(bm, M, mi)


def arch_fill(bm, pts, y0, y1, ztop, mi=0):
    """Maçonnerie au-dessus d'un arc : prismes entre la courbe et ztop (le dessous forme la voûte)."""
    for (xa, za), (xb, zb) in zip(pts, pts[1:]):
        vs = [bm.verts.new(v) for v in (
            (xa, y0, za), (xb, y0, zb), (xb, y0, ztop), (xa, y0, ztop),
            (xa, y1, za), (xb, y1, zb), (xb, y1, ztop), (xa, y1, ztop))]
        for idx in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
            try:
                f = bm.faces.new([vs[k] for k in idx])
                f.material_index = mi
            except ValueError:
                pass


def finish(name, bm, mats):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return mesh_obj(name, bm, mats)


def arch_z(pts, x):
    """Hauteur de l'intrados à l'abscisse x."""
    best = None
    for (xa, za), (xb, zb) in zip(pts, pts[1:]):
        if min(xa, xb) - 1e-6 <= x <= max(xa, xb) + 1e-6 and abs(xb - xa) > 1e-6:
            z = za + (zb - za) * (x - xa) / (xb - xa)
            best = z if best is None else max(best, z)
    return best


def torch(bm_fer, x, y, z, face_dir=-1):
    cube(bm_fer, Vector((x, y + face_dir * 0.12, z - 0.35)), (0.08, 0.25, 0.08), mi=0)
    cyl(bm_fer, Vector((x, y + face_dir * 0.28, z)), 0.11, 0.34, segs=10, r2=0.16, mi=0)
    bmf = bmesh.new()
    cyl(bmf, Vector((x, y + face_dir * 0.28, z + 0.3)), 0.12, 0.38, segs=10, r2=0.0, mi=0)
    mesh_obj("flamme", bmf, [FLAMME])
    G["warm_light"](x, y + face_dir * 0.45, z + 0.35, 300, 0.15, (1.0, 0.5, 0.18))


# =================================================================== PORTE FORTIFIÉE
GY = TCY - TRY
GD = 3.3                     # demi-profondeur du châtelet
SPAN, ZS = 6.4, 4.4          # ouverture et hauteur des piédroits
GH = 14.5
fy, by_ = GY - GD, GY + GD
ap = pointed(0.0, SPAN, ZS, n=26)
apex = max(z for _, z in ap)

bm = bmesh.new()
for sx in (-1, 1):                                                    # piédroits massifs
    cube(bm, Vector((sx * (SPAN / 2 + 2.9), GY, GH / 2)), (5.8, 2 * GD, GH))
arch_fill(bm, ap, fy, by_, GH)                                        # voûte et tympan de maçonnerie
cube(bm, Vector((0, GY, 0.04)), (SPAN, 2 * GD, 0.08))
# cordon, mâchicoulis sur consoles et parapet crénelé saillant
cube(bm, Vector((0, fy - 0.08, 11.3)), (17.6, 0.25, 0.28))
for j in range(15):
    xx = -8.05 + j * 1.15
    cube(bm, Vector((xx, fy - 0.3, 12.55)), (0.34, 0.6, 0.55))
    cube(bm, Vector((xx, fy - 0.2, 12.05)), (0.3, 0.4, 0.45))
cube(bm, Vector((0, fy - 0.45, 13.55)), (17.8, 0.9, 1.5))
cube(bm, Vector((0, GY, GH + 0.1)), (17.4, 2 * GD, 0.25))
for j in range(12):
    xx = -8.2 + j * 1.48
    cube(bm, Vector((xx, fy - 0.75, 14.85)), (0.82, 0.32, 1.1))
    cube(bm, Vector((xx, by_ - 0.2, 15.1)), (0.82, 0.4, 1.1))
# piédroits en pierres de taille alternées (harpes) et claveaux saillants + clé
for face, sgn in ((fy, -1), (by_, 1)):
    for k in range(8):
        zz = 0.28 + k * 0.55
        w = 0.95 if k % 2 == 0 else 0.6
        for sx in (-1, 1):
            cube(bm, Vector((sx * (SPAN / 2 + w / 2), face + sgn * 0.06, zz)), (w, 0.16, 0.5))
    sweep(bm, ap, face + sgn * 0.08, 0.95, 0.2, gap=0.07, every=2)
    cube(bm, Vector((0, face + sgn * 0.12, apex + 0.55)), (0.75, 0.3, 1.25))
    sweep(bm, pointed(0.0, SPAN + 2.3, ZS, n=26), face + sgn * 0.05, 0.22, 0.14)   # larmier
# nervures dans le passage voûté
for yy in (GY - 1.6, GY + 1.6):
    sweep(bm, ap, yy, 0.32, 0.45, sign=-1.0)
# tours rondes qui flanquent la porte, avec cordons, archères et toits pointus
for sx in (-1, 1):
    tx, ty = sx * 10.6, GY - 0.6
    cyl(bm, Vector((tx, ty, 9.0)), 3.9, 18.0, segs=32)
    cyl(bm, Vector((tx, ty, 0.6)), 4.3, 1.2, segs=32, r2=3.9)
    for zz in (6.0, 12.5):
        cyl(bm, Vector((tx, ty, zz)), 4.02, 0.25, segs=32)
    cyl(bm, Vector((tx, ty, 18.4)), 4.35, 0.8, segs=32)
    for j in range(10):
        a = 2 * math.pi * j / 10
        cube(bm, Vector((tx + 4.25 * math.cos(a), ty + 4.25 * math.sin(a), 19.3)), (0.85, 0.5, 1.0), a + math.pi / 2)
    cyl(bm, Vector((tx, ty, 18.8 + 5.2)), 4.0, 10.4, segs=32, r2=0.05, mi=1)
mesh_obj_g = finish("porte-ville", bm, [TAILLE, TOIT])

# archères et fentes sombres sur les tours
bmd = bmesh.new()
for sx in (-1, 1):
    tx, ty = sx * 10.6, GY - 0.6
    for zz in (4.0, 9.5, 15.0):
        a = -math.pi / 2 - sx * 0.35
        cube(bmd, Vector((tx + 3.93 * math.cos(a), ty + 3.93 * math.sin(a), zz)), (0.16, 0.1, 1.4), a + math.pi / 2)
DARK = bpy.data.materials.new("ombre")
DARK.use_nodes = True
si(DARK.node_tree.nodes.get("Principled BSDF"), "Base Color", (0.01, 0.008, 0.006, 1))
mesh_obj("archeres", bmd, [DARK])

# herse relevée (fer), vantaux ouverts en chêne cloutés
bmh = bmesh.new()
hy = GY - 1.1
for k in range(19):
    xx = -SPAN / 2 + 0.18 + k * (SPAN - 0.36) / 18
    zt = (arch_z(ap, xx) or ZS) - 0.05
    zb = max(6.2, zt - 4.5)
    if zt - zb > 0.3:
        cube(bmh, Vector((xx, hy, (zt + zb) / 2)), (0.07, 0.07, zt - zb))
        cyl(bmh, Vector((xx, hy, zb - 0.14)), 0.05, 0.28, segs=6, r2=0.0)
for zz in [6.5 + 0.45 * k for k in range(9)]:
    xs = [x for x, z in ap if z >= zz]
    if len(xs) >= 2:
        cube(bmh, Vector(((min(xs) + max(xs)) / 2, hy, zz)), (max(xs) - min(xs) - 0.1, 0.06, 0.07))
mesh_obj("herse", bmh, [FER_])
bmw = bmesh.new()
bmi = bmesh.new()
for sx in (-1, 1):
    x_ = sx * (SPAN / 2 - 0.12)
    for k in range(9):
        cube(bmw, Vector((x_, GY + 0.2 + k * 0.34, 2.15)), (0.16, 0.33, 4.3))
    for zz in (0.8, 2.2, 3.6):
        cube(bmi, Vector((x_ - sx * 0.1, GY + 1.55, zz)), (0.04, 3.0, 0.12))
        for k in range(8):
            cyl(bmi, Vector((x_ - sx * 0.12, GY + 0.25 + k * 0.38, zz)), 0.035, 0.05, segs=6)
mesh_obj("vantaux", bmw, [BOIS])
mesh_obj("pentures", bmi, [FER_])

# bannières et torches sur la façade
bmb = bmesh.new()
for sx in (-1, 1):
    bx_ = sx * 6.1
    cube(bmb, Vector((bx_, fy - 0.1, 8.6)), (1.5, 0.04, 4.6))
    M = Matrix.Translation((bx_, fy - 0.1, 6.3)) @ Matrix.Rotation(math.radians(45), 4, "Y") @ Matrix.Diagonal((1.06, 0.04, 1.06, 1))
    box_m(bmb, M)
mesh_obj("bannieres", bmb, [BANN])
bmt = bmesh.new()
for sx in (-1, 1):
    torch(bmt, sx * 4.25, fy - 0.05, 3.3, -1)
    torch(bmt, sx * 4.25, by_ + 0.05, 3.3, 1)
for sx in (-1, 1):
    cube(bmt, Vector((sx * 6.1, fy - 0.25, 11.05)), (1.9, 0.08, 0.08))
mesh_obj("torches", bmt, [FER_])
G["warm_light"](0, GY, apex - 1.2, 120, 0.4, (1.0, 0.55, 0.25))
log("porte fortifiée détaillée")

# =================================================================== ÉGLISE GOTHIQUE
for o in list(bpy.data.objects):
    if o.type == "MESH" and o.data and o.data.name.startswith("eglise"):
        bpy.data.objects.remove(o)
for o in list(bpy.data.objects):
    if o.type == "MESH" and o.name.startswith("eglise"):
        bpy.data.objects.remove(o)

CH_FRONT = 121.0
F = CH_FRONT
NW, NL, NH = 13.0, 30.0, 13.5         # nef : largeur, longueur, hauteur des murs
FW, FH, GT = 15.0, 16.0, 24.5         # façade : largeur, hauteur, pointe du pignon
bm = bmesh.new()
# nef et mur de façade
cube(bm, Vector((0, F + NL / 2, NH / 2)), (NW, NL, NH))
cube(bm, Vector((0, F + 0.7, FH / 2)), (FW, 1.4, FH))
gab = [(-FW / 2, FH), (0, GT), (FW / 2, FH)]
for y0, y1 in ((F, F + 1.4),):
    vs = [bm.verts.new(v) for v in ((-FW / 2, y0, FH), (FW / 2, y0, FH), (0, y0, GT), (-FW / 2, y1, FH), (FW / 2, y1, FH), (0, y1, GT))]
    for idx in ((0, 1, 2), (3, 5, 4), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)):
        bm.faces.new([vs[k] for k in idx])
# rampants du pignon avec crochets, fleuron et croix
for (xa, za), (xb, zb) in zip(gab, gab[1:]):
    sweep(bm, [(xa, za), (xb, zb)], F - 0.1, 0.45, 0.5)
    for k in range(1, 9):
        t = k / 9
        cube(bm, Vector((xa + (xb - xa) * t, F - 0.15, za + (zb - za) * t + 0.45)), (0.3, 0.35, 0.35), 0.6)
cyl(bm, Vector((0, F + 0.6, GT + 0.4)), 0.3, 0.8, segs=12, r2=0.08)
# contreforts d'angle à ressauts + pinacles
for sx in (-1, 1):
    x_ = sx * (FW / 2 + 0.55)
    for (z0, z1, d) in ((0, 6.5, 2.4), (6.5, 12.0, 1.9), (12.0, 17.0, 1.4)):
        cube(bm, Vector((x_, F + 0.7 - d / 2 + 0.7, (z0 + z1) / 2)), (1.5, d, z1 - z0))
        cube(bm, Vector((x_, F + 0.7 - d / 2 + 0.7, z1 + 0.12)), (1.65, d + 0.15, 0.24))
    cyl(bm, Vector((x_, F + 0.3, 18.85)), 0.55, 3.2, segs=8, r2=0.0)
    for k in range(4):
        cube(bm, Vector((x_, F + 0.3, 17.65 + k * 0.7)), (1.05 - k * 0.22, 0.12, 0.12))
# contreforts le long de la nef
for sx in (-1, 1):
    for k in range(5):
        yy = F + 5 + k * 6
        cube(bm, Vector((sx * (NW / 2 + 0.6), yy, 5.5)), (1.2, 1.1, 11.0))
        cube(bm, Vector((sx * (NW / 2 + 0.35), yy, 11.8)), (0.7, 0.9, 1.6))
# cordons horizontaux de la façade
for zz in (4.6, 15.2):
    cube(bm, Vector((0, F - 0.08, zz)), (FW, 0.3, 0.26))
# portail : voussures concentriques qui avancent, colonnettes, tympan, gâble à crochets
PSP, PZS = 3.2, 3.4
for k in range(4):
    sp = PSP + k * 0.6
    yk = F - 0.15 - k * 0.22
    sweep(bm, pointed(0.0, sp, PZS, n=24), yk, 0.34, 0.44 + k * 0.1)
    for sx in (-1, 1):
        cyl(bm, Vector((sx * (sp / 2 + 0.17), yk, PZS / 2)), 0.15, PZS, segs=10)
        cube(bm, Vector((sx * (sp / 2 + 0.17), yk, PZS + 0.12)), (0.42, 0.42, 0.24))
        cube(bm, Vector((sx * (sp / 2 + 0.17), yk, 0.2)), (0.42, 0.42, 0.4))
psp = pointed(0.0, PSP, PZS, n=24)
arch_fill(bm, psp, F - 0.06, F + 0.4, max(z for _, z in psp) + 0.05)      # tympan
cube(bm, Vector((0, F - 0.12, PZS - 0.1)), (PSP, 0.3, 0.3))                # linteau
cyl(bm, Vector((0, F - 0.2, PZS / 2)), 0.2, PZS, segs=10)                 # trumeau
# rosace : anneau, rayons, petits oculi
RZ, RR = 11.4, 2.3
sweep(bm, circle(0, RZ, RR, 64), F - 0.12, 0.45, 0.4, sign=-1.0)
sweep(bm, circle(0, RZ, RR + 0.45, 64), F - 0.08, 0.2, 0.25, sign=-1.0)
sweep(bm, circle(0, RZ, 0.85, 32), F - 0.15, 0.18, 0.3, sign=-1.0)
for k in range(12):
    a = 2 * math.pi * k / 12
    p0, p1 = (0.85 * math.cos(a), RZ + 0.85 * math.sin(a)), ((RR - 0.1) * math.cos(a), RZ + (RR - 0.1) * math.sin(a))
    sweep(bm, [p0, p1], F - 0.15, 0.1, 0.3)
    c2 = (1.55 * math.cos(a + math.pi / 12), RZ + 1.55 * math.sin(a + math.pi / 12))
    sweep(bm, circle(c2[0], c2[1], 0.33, 16), F - 0.16, 0.08, 0.32, sign=-1.0)
# fenêtres hautes en lancettes de chaque côté de la rosace
LAN = []
for sx in (-1, 1):
    lx = sx * 5.0
    lp = pointed(lx, 1.2, 12.0, n=14)
    LAN.append(lp)
    sweep(bm, lp, F - 0.1, 0.22, 0.3)
    for s2 in (-1, 1):
        cube(bm, Vector((lx + s2 * 0.71, F - 0.1, 10.75)), (0.22, 0.3, 2.5))
    cube(bm, Vector((lx, F - 0.1, 9.4)), (1.65, 0.38, 0.18))
# tour-clocher derrière le pignon
TY = F + 6.0
TW, T0, T1 = 7.2, 16.0, 32.0
cube(bm, Vector((0, TY, (T0 + T1) / 2)), (TW, TW, T1 - T0))
for zz in (24.9, T1 - 0.2):
    cube(bm, Vector((0, TY, zz)), (TW + 0.5, TW + 0.5, 0.35))
for sx in (-1, 1):
    for sy in (-1, 1):
        cube(bm, Vector((sx * (TW / 2 + 0.15), TY + sy * (TW / 2 + 0.15), (T0 + T1) / 2)), (0.9, 0.9, T1 - T0))
        cyl(bm, Vector((sx * (TW / 2 + 0.2), TY + sy * (TW / 2 + 0.2), T1 + 1.6)), 0.5, 3.2, segs=8, r2=0.0)
# flèche octogonale à crochets + croix
SP_H = 8.5
cyl(bm, Vector((0, TY, T1 + SP_H / 2)), TW / 2 * 1.05, SP_H, segs=8, r2=0.08, mi=1)
for k in range(8):
    a = 2 * math.pi * (k + 0.5) / 8
    for j in range(1, 6):
        t = j / 6
        rr = TW / 2 * 1.05 * (1 - t) / math.cos(math.pi / 8)
        cube(bm, Vector((rr * math.cos(a), TY + rr * math.sin(a), T1 + SP_H * t)), (0.28, 0.28, 0.28), a)
cube(bm, Vector((0, TY, T1 + SP_H + 0.9)), (0.14, 0.14, 1.6))
cube(bm, Vector((0, TY, T1 + SP_H + 1.2)), (0.8, 0.14, 0.14))
# toit de la nef en ardoise (prisme)
rvs = [bm.verts.new(v) for v in ((-NW / 2 - 0.4, F + 1.4, NH), (NW / 2 + 0.4, F + 1.4, NH), (0, F + 1.4, NH + 9.0),
                                  (-NW / 2 - 0.4, F + NL + 0.4, NH), (NW / 2 + 0.4, F + NL + 0.4, NH), (0, F + NL + 0.4, NH + 9.0))]
for idx in ((0, 1, 2), (3, 5, 4), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)):
    f = bm.faces.new([rvs[k] for k in idx])
    f.material_index = 1
church = finish("eglise-gothique", bm, [EGL, TOIT])

# portes de chêne cloutées, vitraux, abat-son, horloge
bmw = bmesh.new()
bmi = bmesh.new()
for sx in (-1, 1):
    for k in range(5):
        cube(bmw, Vector((sx * (0.25 + k * 0.33), F - 0.05, (PZS - 0.25) / 2)), (0.31, 0.12, PZS - 0.25))
    for zz in (0.7, 1.9, 3.0):
        cube(bmi, Vector((sx * 0.95, F - 0.13, zz)), (1.5, 0.04, 0.1))
mesh_obj("portes-eglise", bmw, [BOIS])
mesh_obj("pentures-eglise", bmi, [FER_])
bmv = bmesh.new()
M = Matrix.Translation((0, F - 0.02, RZ)) @ Matrix.Rotation(math.pi / 2, 4, "X")
bmesh.ops.create_cone(bmv, cap_ends=True, cap_tris=False, segments=48, radius1=RR, radius2=RR, depth=0.08, matrix=M)
for lp in LAN:
    for (xa, za), (xb, zb) in zip(lp, lp[1:]):
        pass
    xs = [x for x, _ in lp]
    cube(bmv, Vector(((min(xs) + max(xs)) / 2, F - 0.02, 10.75)), (1.2, 0.06, 2.5))
    arch_fill(bmv, lp, F - 0.04, F + 0.02, max(z for _, z in lp))
mesh_obj("vitraux", bmv, [VIT])
bmab = bmesh.new()
for (fx, fy_, rot) in ((0, TY - TW / 2 - 0.02, 0.0), (0, TY + TW / 2 + 0.02, 0.0),
                       (-TW / 2 - 0.02, TY, math.pi / 2), (TW / 2 + 0.02, TY, math.pi / 2)):
    for s2 in (-1, 1):
        ox = s2 * 1.2
        cx2 = fx + (ox if rot == 0 else 0)
        cy2 = fy_ + (ox if rot != 0 else 0)
        cube(bmab, Vector((cx2, cy2, 29.6)), (1.3, 0.08, 3.4) if rot == 0 else (0.08, 1.3, 3.4))
        for k in range(6):
            cube(bmab, Vector((cx2, cy2 + (0 if rot == 0 else 0), 28.2 + k * 0.5)),
                 (1.3, 0.18, 0.08) if rot == 0 else (0.18, 1.3, 0.08))
mesh_obj("abat-son", bmab, [DARK])
bmc = bmesh.new()
M = Matrix.Translation((0, TY - TW / 2 - 0.06, 26.4)) @ Matrix.Rotation(math.pi / 2, 4, "X")
bmesh.ops.create_cone(bmc, cap_ends=True, cap_tris=False, segments=40, radius1=0.85, radius2=0.85, depth=0.08, matrix=M)
mesh_obj("cadran", bmc, [HORL])
bmc = bmesh.new()
sweep(bmc, circle(0, 26.4, 0.93, 40), TY - TW / 2 - 0.1, 0.18, 0.12, sign=-1.0)
for k in range(12):
    a = 2 * math.pi * k / 12
    cube(bmc, Vector((0.72 * math.cos(a), TY - TW / 2 - 0.12, 26.4 + 0.72 * math.sin(a))), (0.08, 0.05, 0.08))
M = Matrix.Translation((0.16, TY - TW / 2 - 0.13, 26.66)) @ Matrix.Rotation(math.radians(-30), 4, "Y") @ Matrix.Diagonal((0.05, 0.04, 0.6, 1))
box_m(bmc, M)
M = Matrix.Translation((-0.22, TY - TW / 2 - 0.13, 26.3)) @ Matrix.Rotation(math.radians(75), 4, "Y") @ Matrix.Diagonal((0.06, 0.04, 0.45, 1))
box_m(bmc, M)
mesh_obj("aiguilles", bmc, [FER_])

# éclairage de la façade : lumière chaude rasante + lueur derrière la rosace et dans le portail
bm_ct = bmesh.new()
for sx in (-1, 1):
    G["warm_light"](sx * 4.5, F - 3.0, 0.6, 900, 0.6, (1.0, 0.68, 0.38))
    torch(bm_ct, sx * 3.6, F - 0.15, 3.0, -1)
mesh_obj("torches-eglise", bm_ct, [FER_])
G["warm_light"](0, F + 2.5, RZ, 600, 1.2, (1.0, 0.6, 0.3))
G["warm_light"](0, F - 2.0, 3.0, 220, 0.4, (1.0, 0.62, 0.3))
G["CH_FRONT"] = CH_FRONT
log("église gothique détaillée")
