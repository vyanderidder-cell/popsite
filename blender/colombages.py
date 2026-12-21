"""Maisons à colombages détaillées (style médiéval français) + château, exportées en .glb.

Lancement : blender.exe -b --factory-startup --python blender/colombages.py -- go
Sortie   : assets/models_v3/<nom>.glb (mêmes noms que la V1 : maison-a..e, boutique-a/b, eglise copiée)
           assets/models_v3/chateau.glb
Conventions : 1 unité = 1 m, Z en haut, façade sur rue vers -Y, origine au centre au sol.
Matériaux : Pierre (rez-de-chaussée), Mur (torchis), Colombage (poutres), Toit (ardoise),
            Fenetre (vitre plomb), Vitrine, Volet, Porte, Enseigne, Fer.
"""
import math
import os
import random
import shutil
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "assets", "models_v3")
os.makedirs(OUT, exist_ok=True)

MATS = ["Pierre", "Mur", "Colombage", "Toit", "Fenetre", "Vitrine", "Volet", "Porte", "Enseigne", "Fer"]
PIE, MUR, COL, TOIT, FEN, VIT, VOL, POR, ENS, FER = range(len(MATS))
COLORS = {"Pierre": (0.45, 0.42, 0.38), "Mur": (0.85, 0.8, 0.7), "Colombage": (0.12, 0.08, 0.05),
          "Toit": (0.12, 0.13, 0.15), "Fenetre": (0.05, 0.05, 0.06), "Vitrine": (0.05, 0.05, 0.06),
          "Volet": (0.2, 0.3, 0.25), "Porte": (0.2, 0.13, 0.08), "Enseigne": (0.3, 0.2, 0.1),
          "Fer": (0.03, 0.03, 0.03)}


def log(*a):
    print("[colombages]", *a, flush=True)


# ---------------------------------------------------------------- primitives
def box(bm, mat, c, s, rot=(0, 0, 0)):
    v = bmesh.ops.create_cube(bm, size=1.0)["verts"]
    T = Matrix.Translation(c) @ Euler(rot).to_matrix().to_4x4() @ Matrix.Diagonal((*s, 1.0))
    bmesh.ops.transform(bm, matrix=T, verts=v)
    for f in {f for x in v for f in x.link_faces}:
        f.material_index = mat
    return v


def beam(bm, a, b, w=0.16, d=0.12, mat=COL, axis_hint=Vector((0, 1, 0))):
    """Poutre de section w×d entre deux points a et b (d = épaisseur selon axis_hint)."""
    a, b = Vector(a), Vector(b)
    v = b - a
    L = v.length
    if L < 1e-4:
        return
    x = v.normalized()
    y = axis_hint.normalized()
    y = (y - x * x.dot(y)).normalized()
    z = x.cross(y)
    R = Matrix((x, y, z)).transposed().to_4x4()
    verts = bmesh.ops.create_cube(bm, size=1.0)["verts"]
    T = Matrix.Translation((a + b) / 2) @ R @ Matrix.Diagonal((L, d, w, 1.0))
    bmesh.ops.transform(bm, matrix=T, verts=verts)
    for f in {f for q in verts for f in q.link_faces}:
        f.material_index = mat


def prism_xz(bm, mat, pts, y0, y1):
    a = [bm.verts.new((x, y0, z)) for x, z in pts]
    b = [bm.verts.new((x, y1, z)) for x, z in pts]
    fs = [bm.faces.new(a), bm.faces.new(list(reversed(b)))]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        fs.append(bm.faces.new((a[i], a[j], b[j], b[i])))
    for f in fs:
        f.material_index = mat


def prism_yz(bm, mat, pts, x0, x1):
    a = [bm.verts.new((x0, y, z)) for y, z in pts]
    b = [bm.verts.new((x1, y, z)) for y, z in pts]
    fs = [bm.faces.new(a), bm.faces.new(list(reversed(b)))]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        fs.append(bm.faces.new((a[i], a[j], b[j], b[i])))
    for f in fs:
        f.material_index = mat


def cyl(bm, mat, c, r, h, seg=16, r2=None, rot=(0, 0, 0)):
    v = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r,
                              radius2=r if r2 is None else r2, depth=h)["verts"]
    T = Matrix.Translation(c) @ Euler(rot).to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=T, verts=v)
    for f in {f for x in v for f in x.link_faces}:
        f.material_index = mat


# ---------------------------------------------------------------- éléments
def window_front(bm, cx, y, z0, w, h, rnd, shutters=False, arched=False):
    """Fenêtre à meneaux sur une façade (plan y, regarde -y)."""
    box(bm, FEN, (cx, y - 0.005, z0 + h / 2), (w, 0.02, h))
    fw = 0.09
    for s in (-1, 1):
        box(bm, COL, (cx + s * (w / 2 + fw / 2), y - 0.06, z0 + h / 2), (fw, 0.12, h + 0.02))
    box(bm, COL, (cx, y - 0.06, z0 + h + fw / 2), (w + 2 * fw, 0.12, fw))
    box(bm, COL, (cx, y - 0.09, z0 - 0.05), (w + 2 * fw + 0.14, 0.18, 0.09))   # appui
    if w > 0.7:
        box(bm, COL, (cx, y - 0.03, z0 + h / 2), (0.05, 0.05, h))                # meneau
    box(bm, COL, (cx, y - 0.03, z0 + h * 0.7), (w, 0.05, 0.05))                 # traverse
    if arched:
        n = 7
        r = w / 2
        pts = [(cx - r - fw, z0 + h), (cx + r + fw, z0 + h)]
        pts += [(cx + (r + fw) * math.cos(math.pi * i / n), z0 + h + (r + fw) * 0.6 * math.sin(math.pi * i / n))
                for i in range(1, n)]
        prism_xz(bm, COL, pts, y - 0.12, y)
    if shutters:
        sw = w / 2 + 0.03
        for s in (-1, 1):
            x0 = cx + s * (w / 2 + fw + sw / 2 + 0.03)
            box(bm, VOL, (x0, y - 0.04, z0 + h / 2), (sw, 0.05, h + 0.04))
            for k in range(3):   # barres et écharpes du volet
                box(bm, VOL, (x0, y - 0.075, z0 + 0.15 + k * (h - 0.3) / 2), (sw, 0.03, 0.07))


def timber_facade(bm, x0, x1, y, z0, z1, rnd, windows, braces=True, studs=0.88):
    """Pan de bois sur un plan y=const : sablière basse/haute, poteaux, décharges, croix de Saint-André."""
    hint = Vector((0, 1, 0))
    yy = y - 0.04
    beam(bm, (x0 - 0.02, yy, z0 + 0.1), (x1 + 0.02, yy, z0 + 0.1), 0.2, 0.14, axis_hint=hint)
    beam(bm, (x0 - 0.02, yy, z1 - 0.09), (x1 + 0.02, yy, z1 - 0.09), 0.18, 0.14, axis_hint=hint)
    n = max(2, round((x1 - x0) / studs))
    xs = [x0 + (x1 - x0) * i / n for i in range(n + 1)]
    win_bays = set(windows)
    zr = z0 + 0.95
    for i, x in enumerate(xs):
        beam(bm, (x, yy, z0 + 0.2), (x, yy, z1 - 0.18), 0.15 if 0 < i < n else 0.2, 0.12, axis_hint=hint)
    for i in range(n):
        a, b = xs[i], xs[i + 1]
        if i in win_bays:
            continue
        beam(bm, (a, yy + 0.01, zr), (b, yy + 0.01, zr), 0.12, 0.1, axis_hint=hint)   # entretoise
        if braces:
            kind = rnd.random()
            if kind < 0.35:      # croix de Saint-André sous l'entretoise
                beam(bm, (a, yy + 0.02, z0 + 0.2), (b, yy + 0.02, zr), 0.11, 0.09, axis_hint=hint)
                beam(bm, (b, yy + 0.02, z0 + 0.2), (a, yy + 0.02, zr), 0.11, 0.09, axis_hint=hint)
            elif kind < 0.7:     # décharge sur toute la hauteur
                if i < n / 2:
                    beam(bm, (a, yy + 0.02, z0 + 0.2), (b, yy + 0.02, z1 - 0.18), 0.12, 0.09, axis_hint=hint)
                else:
                    beam(bm, (b, yy + 0.02, z0 + 0.2), (a, yy + 0.02, z1 - 0.18), 0.12, 0.09, axis_hint=hint)
            else:                # losange
                xm, zm = (a + b) / 2, (zr + z1 - 0.18) / 2
                for p, q in (((a, zm), (xm, zr)), ((xm, zr), (b, zm)), ((b, zm), (xm, z1 - 0.18)), ((xm, z1 - 0.18), (a, zm))):
                    beam(bm, (p[0], yy + 0.02, p[1]), (q[0], yy + 0.02, q[1]), 0.09, 0.08, axis_hint=hint)
    for i in win_bays:
        a, b = xs[i], xs[i + 1]
        w = (b - a) - 0.2
        window_front(bm, (a + b) / 2, y, z0 + 0.75, w, min(1.25, z1 - z0 - 1.05), rnd,
                     shutters=rnd.random() < 0.3)
    return xs


def timber_side(bm, x, y0, y1, z0, z1, sgn):
    """Pan de bois simplifié sur un pignon latéral (plan x=const)."""
    hint = Vector((1, 0, 0))
    xx = x + sgn * 0.04
    beam(bm, (xx, y0, z0 + 0.1), (xx, y1, z0 + 0.1), 0.2, 0.12, axis_hint=hint)
    beam(bm, (xx, y0, z1 - 0.09), (xx, y1, z1 - 0.09), 0.18, 0.12, axis_hint=hint)
    n = max(2, round((y1 - y0) / 0.9))
    for i in range(n + 1):
        yy = y0 + (y1 - y0) * i / n
        beam(bm, (xx, yy, z0 + 0.2), (xx, yy, z1 - 0.18), 0.15, 0.1, axis_hint=hint)
    for i in range(0, n, 2):
        a = y0 + (y1 - y0) * i / n
        b = y0 + (y1 - y0) * (i + 1) / n
        beam(bm, (xx, a, z0 + 0.2), (xx, b, z1 - 0.18), 0.11, 0.09, axis_hint=hint)


def jetty_joists(bm, x0, x1, y_in, y_out, z):
    """Abouts de solives et consoles sous un encorbellement."""
    n = int((x1 - x0) / 0.42)
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / max(n, 1)
        box(bm, COL, (x, (y_in + y_out) / 2 - 0.05, z - 0.08), (0.13, (y_in - y_out) + 0.12, 0.16))
    for x in (x0 + 0.1, x1 - 0.1):   # consoles d'angle
        beam(bm, (x, y_in - 0.05, z - 0.95), (x, y_out + 0.05, z - 0.12), 0.16, 0.14, axis_hint=Vector((1, 0, 0)))


def slate_roof_ridge_y(bm, x0, x1, y0, y1, zb, pitch, ov=0.45, rnd=None):
    """Toit à deux pans, faîtage selon Y (pignon sur rue). Ardoises en rangs."""
    a = math.radians(pitch)
    W = x1 - x0
    hr = (W / 2) * math.tan(a)
    xc = (x0 + x1) / 2
    t = 0.14
    Lh = W / 2 + ov
    Ls = Lh / math.cos(a)
    L = (y1 - y0) + 2 * ov
    for s in (-1, 1):
        n = Vector((s * math.sin(a), 0, math.cos(a)))
        u = Vector((-s * math.cos(a), 0, math.sin(a)))
        eave = Vector((xc + s * Lh, (y0 + y1) / 2, zb + hr - Lh * math.tan(a)))
        c = eave + u * (Ls / 2) + n * (t / 2)
        box(bm, TOIT, c, (Ls, L, t), rot=(0, s * a, 0))
        rows = int(Ls / 0.26)
        for k in range(rows):
            p = eave + u * (0.1 + k * 0.26) + n * (t + 0.015)
            box(bm, TOIT, p, (0.05, L, 0.03), rot=(0, s * a, 0))
        # rives (planches) aux deux bouts
        for yy in (y0 - ov + 0.03, y1 + ov - 0.03):
            box(bm, COL, eave + u * (Ls / 2) + n * (t / 2) + Vector((0, yy - (y0 + y1) / 2, 0)),
                (Ls, 0.06, 0.32), rot=(0, s * a, 0))
    box(bm, TOIT, (xc, (y0 + y1) / 2, zb + hr + t / math.cos(a) - 0.02), (0.18, L + 0.06, 0.18),
        rot=(0, math.pi / 4, 0))
    return hr


def slate_roof_ridge_x(bm, x0, x1, y0, y1, zb, pitch, ov=0.45):
    a = math.radians(pitch)
    D = y1 - y0
    hr = (D / 2) * math.tan(a)
    yc = (y0 + y1) / 2
    t = 0.14
    Lh = D / 2 + ov
    Ls = Lh / math.cos(a)
    L = (x1 - x0) + 2 * 0.3
    for s in (-1, 1):
        n = Vector((0, s * math.sin(a), math.cos(a)))
        u = Vector((0, -s * math.cos(a), math.sin(a)))
        eave = Vector(((x0 + x1) / 2, yc + s * Lh, zb + hr - Lh * math.tan(a)))
        c = eave + u * (Ls / 2) + n * (t / 2)
        box(bm, TOIT, c, (L, Ls, t), rot=(-s * a, 0, 0))
        for k in range(int(Ls / 0.26)):
            p = eave + u * (0.1 + k * 0.26) + n * (t + 0.015)
            box(bm, TOIT, p, (L, 0.05, 0.03), rot=(-s * a, 0, 0))
    box(bm, TOIT, ((x0 + x1) / 2, yc, zb + hr + t / math.cos(a) - 0.02), (L + 0.06, 0.18, 0.18),
        rot=(math.pi / 4, 0, 0))
    # pignons latéraux en torchis + colombage
    for xx, sg in ((x0, -1), (x1, 1)):
        prism_yz(bm, MUR, [(y0, zb), (y1, zb), (yc, zb + hr)], xx - 0.01 * sg, xx + 0.01 * sg)
    return hr


def dormer(bm, cx, y_face, z0, w, pitch_main):
    """Lucarne sur le pan avant : caisson, petit toit à deux pans, fenêtre."""
    h = 1.3
    d = 1.6
    box(bm, MUR, (cx, y_face + d / 2, z0 + h / 2), (w, d, h))
    window_front(bm, cx, y_face, z0 + 0.25, w - 0.45, 0.8, None)
    for s in (-1, 1):
        beam(bm, (cx + s * (w / 2 - 0.05), y_face - 0.04, z0), (cx + s * (w / 2 - 0.05), y_face - 0.04, z0 + h),
             0.12, 0.1)
    a = math.radians(52)
    hr = (w / 2 + 0.15) * math.tan(a)
    for s in (-1, 1):
        n = Vector((s * math.sin(a), 0, math.cos(a)))
        u = Vector((-s * math.cos(a), 0, math.sin(a)))
        Lh = w / 2 + 0.2
        Ls = Lh / math.cos(a)
        eave = Vector((cx + s * Lh, y_face + d / 2 - 0.15, z0 + h + hr - Lh * math.tan(a)))
        box(bm, TOIT, eave + u * (Ls / 2) + n * 0.06, (Ls, d + 0.5, 0.12), rot=(0, s * a, 0))
    prism_xz(bm, MUR, [(cx - w / 2, z0 + h), (cx + w / 2, z0 + h), (cx, z0 + h + hr - 0.1)], y_face, y_face + d)


def shopfront(bm, W, y, rnd, gf_h):
    """Devanture de boutique : grande baie à petits bois, porte, auvent d'ardoise, enseigne potence."""
    bw = W * 0.55
    bx = -W / 2 + 0.35 + bw / 2
    box(bm, VIT, (bx, y - 0.01, 0.6 + 1.0), (bw, 0.02, 2.0))
    box(bm, COL, (bx, y - 0.08, 0.45), (bw + 0.3, 0.2, 0.3))           # allège
    box(bm, COL, (bx, y - 0.08, 2.68), (bw + 0.3, 0.16, 0.18))
    for s in (-1, 1):
        box(bm, COL, (bx + s * (bw / 2 + 0.08), y - 0.08, 1.55), (0.16, 0.16, 2.3))
    for k in range(1, 4):
        box(bm, COL, (bx - bw / 2 + bw * k / 4, y - 0.04, 1.6), (0.05, 0.06, 2.0))
    box(bm, COL, (bx, y - 0.04, 1.7), (bw, 0.06, 0.05))
    dx = W / 2 - 0.35 - 0.6
    box(bm, POR, (dx, y - 0.03, 1.15), (1.05, 0.06, 2.3))
    for k in range(5):
        box(bm, POR, (dx - 0.42 + k * 0.21, y - 0.07, 1.15), (0.03, 0.03, 2.25))
    n = 6
    pts = [(dx - 0.68, 2.3), (dx + 0.68, 2.3)] + [(dx + 0.68 * math.cos(math.pi * i / n), 2.3 + 0.4 * math.sin(math.pi * i / n)) for i in range(1, n)]
    prism_xz(bm, PIE, pts, y - 0.16, y + 0.01)
    # auvent
    a = math.radians(24)
    box(bm, TOIT, (bx, y - 0.62, gf_h - 0.25), (bw + 0.7, 1.35, 0.08), rot=(a, 0, 0))
    for s in (-1, 1):
        beam(bm, (bx + s * (bw / 2 + 0.2), y, gf_h - 1.25), (bx + s * (bw / 2 + 0.2), y - 1.1, gf_h - 0.45),
             0.12, 0.1, axis_hint=Vector((1, 0, 0)))
    # enseigne en potence fer forgé
    sx = -W / 2 + 0.25
    box(bm, FER, (sx, y - 0.6, gf_h + 0.55), (0.04, 1.15, 0.04))
    beam(bm, (sx, y, gf_h + 0.1), (sx, y - 0.9, gf_h + 0.55), 0.03, 0.03, mat=FER, axis_hint=Vector((1, 0, 0)))
    box(bm, FER, (sx, y - 0.3, gf_h + 0.47), (0.02, 0.02, 0.14))
    box(bm, FER, (sx, y - 0.95, gf_h + 0.47), (0.02, 0.02, 0.14))
    box(bm, ENS, (sx, y - 0.62, gf_h + 0.05), (0.06, 0.9, 0.62))


def chimney(bm, x, y, z0, z1):
    box(bm, PIE, (x, y, (z0 + z1) / 2), (0.6, 0.8, z1 - z0))
    box(bm, PIE, (x, y, z1 + 0.06), (0.72, 0.92, 0.12))
    for k in (-1, 1):
        cyl(bm, POR, (x, y + k * 0.18, z1 + 0.3), 0.09, 0.4, 10)


# ---------------------------------------------------------------- maison
def house(name, W, D, ups, ridge, rnd, shop=False, pitch=56):
    bm = bmesh.new()
    gf = 3.1 if shop else 2.8
    fl = 2.55
    j = 0.38
    y0 = -D / 2
    # rez-de-chaussée en pierre
    box(bm, PIE, (0, 0, gf / 2), (W, D, gf))
    box(bm, PIE, (0, -0.02, 0.2), (W + 0.08, D + 0.04, 0.4))   # soubassement
    for s in (-1, 1):   # chaînages d'angle
        for k in range(int(gf / 0.42)):
            box(bm, PIE, (s * (W / 2 - 0.2), y0 - 0.03, 0.21 + k * 0.42), (0.45 if k % 2 else 0.3, 0.06, 0.36))
    if shop:
        shopfront(bm, W, y0, rnd, gf)
    else:
        dx = rnd.choice((-1, 1)) * (W / 2 - 0.9)
        box(bm, POR, (dx, y0 - 0.03, 1.05), (1.0, 0.06, 2.1))
        for k in range(4):
            box(bm, FER, (dx, y0 - 0.07, 0.4 + k * 0.5), (0.9, 0.02, 0.05))
        n = 7
        pts = [(dx - 0.7, 2.1), (dx + 0.7, 2.1)] + [(dx + 0.7 * math.cos(math.pi * i / n), 2.1 + 0.55 * math.sin(math.pi * i / n)) for i in range(1, n)]
        prism_xz(bm, PIE, pts, y0 - 0.18, y0 + 0.01)
        window_front(bm, -dx * 0.75, y0, 1.0, 0.8, 1.1, rnd, shutters=True)
    z = gf
    yfront = y0
    for k in range(ups):
        yf = yfront - j
        z1 = z + fl
        # torchis
        box(bm, MUR, (0, (yf + D / 2) / 2, (z + z1) / 2), (W - 0.02, D / 2 - yf, fl))
        jetty_joists(bm, -W / 2, W / 2, yfront, yf, z)
        bays = max(3, round(W / 0.88))
        nwin = rnd.choice((1, 2, 2, 3))
        cand = [i for i in range(bays) if 0 < i < bays - 1] or list(range(bays))
        rnd.shuffle(cand)
        timber_facade(bm, -W / 2, W / 2, yf, z, z1, rnd, cand[:nwin])
        for sx in (-1, 1):
            timber_side(bm, sx * W / 2, yf, D / 2, z, z1, sx)
        z = z1
        yfront = yf
    # toit
    if ridge == "y":
        # pignon sur rue : triangle en pan de bois, avancé
        a = math.radians(pitch)
        hr = (W / 2) * math.tan(a)
        yf = yfront - 0.3
        jetty_joists(bm, -W / 2, W / 2, yfront, yf, z)
        prism_xz(bm, MUR, [(-W / 2, z), (W / 2, z), (0, z + hr)], yf, D / 2)
        hint = Vector((0, 1, 0))
        yy = yf - 0.04
        beam(bm, (-W / 2, yy, z + 0.1), (W / 2, yy, z + 0.1), 0.2, 0.14, axis_hint=hint)
        beam(bm, (0, yy, z + 0.1), (0, yy, z + hr - 0.2), 0.16, 0.12, axis_hint=hint)
        zc = z + hr * 0.45
        hw = (W / 2) * (1 - 0.45)
        beam(bm, (-hw, yy, zc), (hw, yy, zc), 0.14, 0.12, axis_hint=hint)
        for s in (-1, 1):
            beam(bm, (s * W * 0.25, yy, z + 0.15), (s * W * 0.25, yy, zc), 0.13, 0.1, axis_hint=hint)
            beam(bm, (s * W / 2, yy, z + 0.15), (s * W * 0.25, yy, zc), 0.11, 0.09, axis_hint=hint)
        window_front(bm, -W * 0.125 if W > 5.5 else 0, yf, z + 0.55, 0.65, 0.95, rnd, arched=True)
        if W > 5.5:
            window_front(bm, W * 0.125, yf, z + 0.55, 0.65, 0.95, rnd, arched=True)
        window_front(bm, 0, yf, zc + 0.35, 0.45, 0.55, rnd)
        slate_roof_ridge_y(bm, -W / 2, W / 2, yf, D / 2, z, pitch, ov=0.5)
        top = z + hr
    else:
        hr = slate_roof_ridge_x(bm, -W / 2, W / 2, yfront, D / 2, z, pitch, ov=0.5)
        # lucarnes sur le pan avant
        a = math.radians(pitch)
        nd = 1 if W < 6 else 2
        for i in range(nd):
            cx = 0 if nd == 1 else (-W / 4 + i * W / 2)
            dz = 0.55
            yface = yfront + dz / math.tan(a) + 0.15
            dormer(bm, cx, yface, z + dz, 1.35, pitch)
        top = z + hr
    chimney(bm, rnd.uniform(-W / 4, W / 4), D / 4, top - 2.2, top + 0.9)
    ANCH[name] = {"W": W, "D": D, "gf": gf, "shop": shop, "top": top,
                  "lantern": [W / 2 - 0.3, y0 - 0.66, gf - 0.62]}
    # lanterne-support (bras en fer pour lanterne, posée à l'étape de rendu)
    box(bm, FER, (W / 2 - 0.3, y0 - 0.35, gf - 0.25), (0.03, 0.7, 0.03))
    return finish(name, bm)


def finish(name, bm):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in MATS:
        mat = bpy.data.materials.get(m) or bpy.data.materials.new(m)
        mat.diffuse_color = (*COLORS[m], 1)
        me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def castle(rnd):
    bm = bmesh.new()
    towers = [(-22, -6, 4.2, 26), (14, -9, 3.6, 20), (20, 12, 4.0, 23), (-16, 14, 3.4, 19), (-2, 4, 5.5, 36)]
    for x, y, r, h in towers:
        cyl(bm, PIE, (x, y, h / 2), r, h, 28)
        cyl(bm, PIE, (x, y, h + 0.4), r + 0.45, 0.8, 28)          # mâchicoulis
        for k in range(14):                                       # créneaux
            t = 2 * math.pi * k / 14
            box(bm, PIE, (x + (r + 0.25) * math.cos(t), y + (r + 0.25) * math.sin(t), h + 1.25),
                (0.8, 0.8, 1.0), rot=(0, 0, t))
        cyl(bm, TOIT, (x, y, h + 0.9 + r * 1.4), r + 0.6, r * 2.8, 28, r2=0.05)
        for k in range(4):
            t = 2 * math.pi * (k + rnd.random()) / 4
            for lvl in (0.45, 0.7):
                box(bm, FEN, (x + r * math.cos(t), y + r * math.sin(t), h * lvl), (0.5, 0.5, 1.3), rot=(0, 0, t))
    for (x0, y0, _, _), (x1, y1, _, _) in zip(towers[:4], towers[1:4] + towers[:1]):
        L = math.hypot(x1 - x0, y1 - y0)
        ang = math.atan2(y1 - y0, x1 - x0)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        box(bm, PIE, (cx, cy, 7), (L, 2.4, 14), rot=(0, 0, ang))
        for k in range(int(L / 1.6)):
            t = -L / 2 + 0.8 + k * 1.6
            box(bm, PIE, (cx + t * math.cos(ang), cy + t * math.sin(ang), 14.5), (0.9, 2.5, 1.0), rot=(0, 0, ang))
    box(bm, PIE, (-2, 4, 12), (16, 12, 24))                       # logis
    box(bm, TOIT, (-2, 4, 27), (17, 9, 9), rot=(0, math.pi / 4, 0))
    for k in range(5):
        box(bm, FEN, (-8 + k * 3, -2.05, 16), (0.9, 0.2, 1.8))
    return finish("chateau", bm)


def export(o, path):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True, export_materials="EXPORT", export_cameras=False,
                              export_lights=False)
    log("exporté", os.path.basename(path), len(o.data.polygons), "faces")


for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
rnd = random.Random(21)
ANCH = {}
SPECS = [
    ("maison-a", 5.4, 7.5, 2, "y"), ("maison-b", 4.6, 7.0, 2, "x"), ("maison-c", 6.4, 8.0, 3, "x"),
    ("maison-d", 4.8, 7.5, 3, "y"), ("maison-e", 5.8, 7.5, 1, "y"),
    ("boutique-a", 6.0, 8.0, 2, "y", True), ("boutique-b", 6.8, 8.0, 1, "x", True),
]
for spec in SPECS:
    nm, W, D, ups, ridge = spec[:5]
    shop = len(spec) > 5
    o = house(nm, W, D, ups, ridge, rnd, shop=shop, pitch=rnd.uniform(52, 60))
    export(o, os.path.join(OUT, nm + ".glb"))
export(castle(rnd), os.path.join(OUT, "chateau.glb"))
import json
with open(os.path.join(OUT, "anchors.json"), "w") as f:
    json.dump(ANCH, f, indent=1)
src = os.path.join(ROOT, "assets", "models", "eglise.glb")
if os.path.exists(src):
    shutil.copy(src, os.path.join(OUT, "eglise.glb"))
# rendu de contrôle en gris (comme les "clay renders")
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
x = 0
for spec in SPECS:
    bpy.ops.import_scene.gltf(filepath=os.path.join(OUT, spec[0] + ".glb"))
    for ob in bpy.context.selected_objects:
        ob.location.x += x
    x += spec[1] + 0.3
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
bpy.context.scene.collection.objects.link(cam)
cam.location = (x / 2 - 3, -26, 9)
cam.rotation_euler = (math.radians(78), 0, 0)
cam.data.lens = 30
bpy.context.scene.camera = cam
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 3
sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(-30))
bpy.context.scene.collection.objects.link(sun)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y = 1600, 700
sc.world = bpy.data.worlds.new("w")
sc.world.color = (0.4, 0.45, 0.55)
sc.render.filepath = os.path.join(HERE, "controle-colombages.png")
bpy.ops.render.render(write_still=True)
log("FIN")
