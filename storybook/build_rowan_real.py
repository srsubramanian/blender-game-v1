"""Rowan, realistic version: an MPFB2 human dressed as a young adventurer.

Needs the MPFB extension (from extensions.blender.org, repo "blender_org"). Run:
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
      --python storybook/build_rowan_real.py

Saves storybook/rowan_real.blend and renders storybook/character/rowan_real_*.png
(env: SAMPLES, ONLY=portrait,full,back).
"""
import math
import os
import random

import addon_utils
import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

addon_utils.enable("bl_ext.blender_org.mpfb", default_set=True, persistent=False)
from bl_ext.blender_org.mpfb.services.humanservice import HumanService  # noqa: E402
from bl_ext.blender_org.mpfb.services.locationservice import LocationService  # noqa: E402
from bl_ext.blender_org.mpfb.services.targetservice import TargetService  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "character")
os.makedirs(OUT, exist_ok=True)
ONLY = os.environ.get("ONLY")
SAMPLES = int(os.environ.get("SAMPLES", "160"))
HAIR_N = int(os.environ.get("HAIR_N", "14000"))
rnd = random.Random(7)
SC = bpy.context.scene


def link(ob):
    SC.collection.objects.link(ob)
    return ob


# ================================================================ materials
def principled(name, color, rough=0.5, **inputs):
    m = bpy.data.materials.new(name)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    for k, v in inputs.items():
        b.inputs[k.replace("_", " ")].default_value = v
    return m


def add_bump(m, kind="noise", scale=200.0, strength=0.1, distortion=2.0, coord="Object", extra=None):
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    if kind == "noise":
        t = nt.nodes.new("ShaderNodeTexNoise")
        t.inputs["Scale"].default_value = scale
        t.inputs["Detail"].default_value = 8
        out = t.outputs["Fac"]
    elif kind == "rib":  # knit ribs
        t = nt.nodes.new("ShaderNodeTexWave")
        t.wave_type = "BANDS"
        t.bands_direction = "X"
        t.inputs["Scale"].default_value = scale
        t.inputs["Distortion"].default_value = distortion
        t.inputs["Detail"].default_value = 2
        out = t.outputs["Fac"]
    nt.links.new(tc.outputs[coord], t.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = strength
    bp.inputs["Distance"].default_value = 0.002
    if extra is not None:  # second, finer noise layered in
        n2 = nt.nodes.new("ShaderNodeTexNoise")
        n2.inputs["Scale"].default_value = extra
        n2.inputs["Detail"].default_value = 10
        nt.links.new(tc.outputs[coord], n2.inputs["Vector"])
        mx = nt.nodes.new("ShaderNodeMath")
        mx.operation = "ADD"
        nt.links.new(out, mx.inputs[0])
        nt.links.new(n2.outputs["Fac"], mx.inputs[1])
        out = mx.outputs[0]
    nt.links.new(out, bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def cin(node, name):
    return next(x for x in node.inputs if x.name == name and x.type == "RGBA")


def cout(node):
    return next(x for x in node.outputs if x.type == "RGBA")


def skin_material():
    m = principled("Rowan_Skin", (0.76, 0.50, 0.38), 0.42,
                   **{"Subsurface Weight": 0.35, "Subsurface Scale": 0.012, "Specular IOR Level": 0.45})
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.18)
    add_bump(m, "noise", scale=900, strength=0.06, extra=180)
    # lips and a touch of warmth from MPFB's UV masks
    tex = LocationService.get_mpfb_data("textures")
    uv = nt.nodes.new("ShaderNodeUVMap")
    col = nt.nodes.new("ShaderNodeRGB")
    col.outputs[0].default_value = (0.76, 0.50, 0.38, 1)
    last = col.outputs[0]
    for fname, tint, amount in (("mpfb_lips.jpg", (0.62, 0.30, 0.28, 1), 0.75),
                                ("mpfb_eyelids.jpg", (0.66, 0.42, 0.36, 1), 0.35)):
        img = nt.nodes.new("ShaderNodeTexImage")
        img.image = bpy.data.images.load(os.path.join(tex, fname))
        img.image.colorspace_settings.name = "Non-Color"
        nt.links.new(uv.outputs["UV"], img.inputs["Vector"])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = amount
        nt.links.new(img.outputs["Color"], mul.inputs[0])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        nt.links.new(mul.outputs[0], mix.inputs["Factor"])
        nt.links.new(last, cin(mix, "A"))
        cin(mix, "B").default_value = tint
        last = cout(mix)
    # soft blotchy redness
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 40
    tcc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tcc.outputs["Object"], nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = 0.45
    ramp.inputs["From Max"].default_value = 0.75
    ramp.inputs["To Max"].default_value = 0.18
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Value"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(ramp.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(last, cin(mix, "A"))
    cin(mix, "B").default_value = (0.72, 0.40, 0.34, 1)
    nt.links.new(cout(mix), b.inputs["Base Color"])
    return m


def eye_material(r):
    """Sclera / brown iris / pupil laid out by angle from the eye's front (-Y) pole."""
    m = principled("Rowan_Eye", (0.9, 0.88, 0.85), 0.05, **{"Coat Weight": 1.0, "Coat Roughness": 0.0})
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    div = nt.nodes.new("ShaderNodeMath")
    div.operation = "MULTIPLY"
    div.inputs[1].default_value = -1.0 / r
    nt.links.new(sep.outputs["Y"], div.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.interpolation = "LINEAR"
    cr.elements[0].position, cr.elements[0].color = 0.70, (0.86, 0.82, 0.80, 1)
    cr.elements[1].position, cr.elements[1].color = 0.80, (0.17, 0.09, 0.04, 1)
    for pos, c in ((0.765, (0.75, 0.68, 0.64, 1)), (0.86, (0.33, 0.19, 0.08, 1)), (0.935, (0.20, 0.11, 0.05, 1)),
                   (0.945, (0.01, 0.01, 0.01, 1)), (1.0, (0.0, 0.0, 0.0, 1))):
        e = cr.elements.new(pos)
        e.color = c
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1200
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "MULTIPLY_ADD"
    add.inputs[1].default_value = 0.012
    nt.links.new(nz.outputs["Fac"], add.inputs[0])
    nt.links.new(div.outputs[0], add.inputs[2])
    nt.links.new(add.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    return m


def hair_material(name, melanin=0.5, redness=0.9, rough=0.32):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    h = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    try:
        h.parametrization = "MELANIN"
    except Exception:
        pass
    for k, v in (("Melanin", melanin), ("Melanin Redness", redness), ("Roughness", rough),
                 ("Radial Roughness", 0.35), ("Coat", 0.1), ("Random Roughness", 0.2)):
        if k in h.inputs:
            h.inputs[k].default_value = v
    nt.links.new(h.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    m.diffuse_color = (0.35, 0.12, 0.05, 1)
    return m


def mats():
    M = dict(
        skin=skin_material(),
        hair=hair_material("Rowan_Hair", 0.48, 0.92),
        brow=hair_material("Rowan_Brow", 0.8, 0.7, 0.45),
        scalp=principled("Rowan_Scalp", (0.20, 0.07, 0.03), 0.6),
        lash=principled("Rowan_Lash", (0.03, 0.02, 0.015), 0.6),
        wool=add_bump(principled("Rowan_Wool", (0.08, 0.13, 0.25), 0.9, **{"Sheen Weight": 0.25,
                                                                             "Sheen Roughness": 0.4}),
                      "rib", scale=260, strength=0.35, distortion=1.5, extra=None),
        shirt=add_bump(principled("Rowan_Shirt", (0.33, 0.33, 0.27), 0.85), "noise", 400, 0.1),
        scarf=add_bump(principled("Rowan_Scarf", (0.05, 0.14, 0.10), 0.65, **{"Sheen Weight": 0.5}),
                       "noise", 500, 0.08),
        leather=add_bump(principled("Rowan_Leather", (0.26, 0.15, 0.08), 0.48), "noise", 140, 0.25, extra=600),
        leather2=add_bump(principled("Rowan_LeatherLight", (0.42, 0.31, 0.21), 0.55), "noise", 160, 0.3,
                          extra=700),
        dark=add_bump(principled("Rowan_DarkLeather", (0.08, 0.05, 0.03), 0.45), "noise", 180, 0.2, extra=700),
        pants=add_bump(principled("Rowan_Pants", (0.17, 0.14, 0.10), 0.9), "noise", 350, 0.15),
        brass=add_bump(principled("Rowan_Brass", (0.75, 0.56, 0.30), 0.32, Metallic=1.0), "noise", 300, 0.05),
        steel=principled("Rowan_Steel", (0.6, 0.6, 0.62), 0.25, Metallic=1.0),
        thread=principled("Rowan_Thread", (0.72, 0.60, 0.38), 0.8),
    )
    return M


# ================================================================ human
def make_human():
    macro = TargetService.get_default_macro_info_dict()
    macro.update(gender=0.2, age=0.44, muscle=0.55, weight=0.42, proportions=0.75, height=0.55, cupsize=0.3,
                 firmness=0.55)
    macro["race"] = {"caucasian": 0.85, "asian": 0.08, "african": 0.07}
    body = HumanService.create_human(mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
                                     feet_on_ground=True, scale=0.1, macro_detail_dict=macro)
    body.name = "Rowan_body"
    for t, v in (("head-oval", 0.35), ("nose-scale-horiz-decr", 0.25), ("nose-point-width-decr", 0.2),
                 ("chin-prominent-incr", 0.15), ("mouth-scale-horiz-decr", 0.1),
                 ("r-cheek-bones-incr", 0.25), ("l-cheek-bones-incr", 0.25), ("eyebrows-angle-down", 0.15)):
        try:
            path = TargetService.target_full_path(t)
            if path:
                TargetService.load_target(body, path, weight=v)
            else:
                print("no target", t)
        except Exception as e:
            print("target skipped", t, e)
    rig = HumanService.add_builtin_rig(body, "default", import_weights=True)
    rig.name = "Rowan_rig"
    return body, rig


def rotate_bone_world(rig, name, axis, deg):
    pb = rig.pose.bones[name]
    head = pb.head.copy()
    R = Matrix.Rotation(math.radians(deg), 4, axis)
    pb.matrix = Matrix.Translation(head) @ R @ Matrix.Translation(-head) @ pb.matrix
    bpy.context.view_layer.update()


def pose(rig):
    # A-pose -> relaxed standing: arms down by the sides, a gentle elbow bend, head turned a touch
    rotate_bone_world(rig, "upperarm01.L", "Y", 40)
    rotate_bone_world(rig, "upperarm01.R", "Y", -40)
    for side in ("L", "R"):
        rotate_bone_world(rig, f"lowerarm01.{side}", "X", -14)
    rotate_bone_world(rig, "neck02", "Z", -8)
    rotate_bone_world(rig, "head", "Z", -6)
    rotate_bone_world(rig, "head", "X", -3)


def bake(body):
    for m in body.modifiers:
        if m.type == "MASK":
            m.show_viewport = m.show_render = False
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
    ob = link(bpy.data.objects.new("Rowan_static", me))
    for vg in body.vertex_groups:
        if vg.name not in ob.vertex_groups:
            ob.vertex_groups.new(name=vg.name)
    return ob


def weights(ob, names):
    idx = {ob.vertex_groups[n].index for n in names if n in ob.vertex_groups}
    w = [0.0] * len(ob.data.vertices)
    for v in ob.data.vertices:
        for g in v.groups:
            if g.group in idx:
                w[v.index] += g.weight
    return w


def sub_object(src, keep_vert, name, material=None, offset=0.0, smooth=True, keep_face=None):
    """Copy of the faces of src whose vertices all pass keep_vert(i, co) (and keep_face(center, normal))."""
    bm = bmesh.new()
    bm.from_mesh(src.data)
    bm.verts.ensure_lookup_table()
    bm.normal_update()
    dead_f = []
    for f in bm.faces:
        ok = all(keep_vert(v.index, v.co) for v in f.verts)
        if ok and keep_face:
            ok = keep_face(f.calc_center_median(), f.normal)
        if not ok:
            dead_f.append(f)
    bmesh.ops.delete(bm, geom=dead_f, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    if offset:
        bm.normal_update()
        for v in bm.verts:
            v.co += v.normal * offset
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    ob = link(bpy.data.objects.new(name, me))
    if material:
        me.materials.append(material)
    return ob


def garment(ob, thick, wrinkle=0.0, subd=2, wscale=0.08):
    if wrinkle:
        tex = bpy.data.textures.new(ob.name + "_wr", "CLOUDS")
        tex.noise_scale = wscale
        tex.noise_depth = 3
        d = ob.modifiers.new("wrinkles", "DISPLACE")
        d.texture = tex
        d.strength = wrinkle
        d.mid_level = 0.5
    s = ob.modifiers.new("thick", "SOLIDIFY")
    s.thickness = thick
    s.offset = 1.0
    s.use_even_offset = True
    sd = ob.modifiers.new("subd", "SUBSURF")
    sd.levels = 1
    sd.render_levels = subd
    return ob


# ================================================================ geometry helpers
def bm_object(name, bm, material, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    me.materials.append(material)
    return link(bpy.data.objects.new(name, me))


def sphere(name, material, r, loc, scale=(1, 1, 1), rot=(0, 0, 0), seg=48):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r)
    ob = bm_object(name, bm, material)
    ob.location, ob.scale, ob.rotation_euler = loc, scale, rot
    return ob


def rod(name, material, a, b, r, r2=None, seg=24, smooth=True):
    a, b = Vector(a), Vector(b)
    d = b - a
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2,
                          depth=d.length)
    ob = bm_object(name, bm, material, smooth)
    ob.location = (a + b) / 2
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = d.to_track_quat("Z", "Y")
    return ob


class Surface:
    """Nearest-point queries against an evaluated object."""

    def __init__(self, ob):
        dg = bpy.context.evaluated_depsgraph_get()
        self.bvh = BVHTree.FromObject(ob, dg)
        self.mw = ob.matrix_world.copy()

    def snap(self, p, off=0.0):
        loc, n, _i, _d = self.bvh.find_nearest(p)
        if loc is None:
            return Vector(p), Vector((0, 0, 1))
        return loc + n * off, n


def strap(name, material, surf, pts, width, off, thick=0.004, steps=60):
    """Flat leather strap following a path laid on a surface."""
    path = []
    for i in range(steps + 1):
        t = i / steps * (len(pts) - 1)
        k = min(int(t), len(pts) - 2)
        f = t - k
        p = pts[k].lerp(pts[k + 1], f)
        q, n = surf.snap(p, off)
        path.append((q, n))
    bm = bmesh.new()
    rows = []
    for i, (q, n) in enumerate(path):
        a = path[max(0, i - 1)][0]
        b = path[min(len(path) - 1, i + 1)][0]
        tdir = (b - a).normalized()
        side = tdir.cross(n).normalized() * width / 2
        rows.append((bm.verts.new(q - side), bm.verts.new(q + side)))
    for i in range(len(rows) - 1):
        bm.faces.new((rows[i][0], rows[i][1], rows[i + 1][1], rows[i + 1][0]))
    ob = bm_object(name, bm, material)
    s = ob.modifiers.new("thick", "SOLIDIFY")
    s.thickness = thick
    s.offset = 1
    b = ob.modifiers.new("bevel", "BEVEL")
    b.width = 0.0008
    return ob, path


def buckle(name, material, center, normal, along, w=0.03, h=0.036, r=0.0028):
    up = along.normalized()
    side = up.cross(normal).normalized()
    c = Vector(center) + normal * 0.004
    corners = [c + side * sx * w / 2 + up * sy * h / 2 for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for i in range(4):
        rod(f"{name}_{i}", material, corners[i], corners[(i + 1) % 4], r, seg=12)
    rod(f"{name}_pin", material, c - side * w / 2, c + up * 0.002, r * 0.7, seg=8)


# ================================================================ hair as curves
def make_curves(name, strands, radius_root, radius_tip, material):
    cv = bpy.data.hair_curves.new(name)
    cv.add_curves([len(s) for s in strands])
    flat = [c for s in strands for p in s for c in p]
    cv.position_data.foreach_set("vector", flat)
    rad = cv.attributes.get("radius") or cv.attributes.new("radius", "FLOAT", "POINT")
    rv = []
    for s in strands:
        n = len(s)
        for i in range(n):
            t = i / max(1, n - 1)
            rv.append(radius_root + (radius_tip - radius_root) * t ** 1.5)
    rad.data.foreach_set("value", rv)
    cv.materials.append(material)
    return link(bpy.data.objects.new(name, cv))


def comb_hair(surf, scalp_pts, bun, n, step=0.004):
    """Strands from scalp roots combed along the head to a bun."""
    strands = []
    for _ in range(n):
        root, nrm = rnd.choice(scalp_pts)
        root = root + Vector([rnd.uniform(-0.004, 0.004) for _ in range(3)])
        root, nrm = surf.snap(root, 0.0004)
        layer = rnd.uniform(0.0015, 0.0075)
        wob = Vector([rnd.uniform(-1, 1) for _ in range(3)]) * 0.0015
        p = root.copy()
        pts = [p.copy()]
        for i in range(120):
            to = bun - p
            if to.length < 0.026:
                break
            _q, nn = surf.snap(p, 0)
            tang = (to - nn * to.dot(nn)).normalized()
            p = p + tang * step + wob * (0.15 if i % 7 == 0 else 0)
            off = min(layer, 0.0008 + i * 0.0006)
            p, _ = surf.snap(p, off)
            pts.append(p.copy())
        # tuck into the bun
        pts.append(bun + (pts[-1] - bun).normalized() * 0.018)
        if len(pts) > 3:
            strands.append([tuple(q) for q in pts])
    return strands


def bun_strands(center, axis, n, R=0.026, r=0.016):
    axis = axis.normalized()
    u = axis.orthogonal().normalized()
    v = axis.cross(u)
    strands = []
    for _ in range(n):
        a0 = rnd.uniform(0, 6.283)
        sweep = rnd.uniform(2.0, 5.0)
        rr = rnd.uniform(0.4, 1.0) * r
        phi = rnd.uniform(0, 6.283)
        pts = []
        for k in range(26):
            a = a0 + sweep * k / 25
            ph = phi + 1.6 * k / 25
            ring = (u * math.cos(a) + v * math.sin(a))
            p = center + ring * (R + rr * math.cos(ph)) + axis * (rr * math.sin(ph) * 0.9)
            pts.append(tuple(p))
        strands.append(pts)
    return strands


def loose_lock(surf, root, end, n, spread=0.006, push=0.006):
    strands = []
    for _ in range(n):
        o = Vector([rnd.uniform(-1, 1) for _ in range(3)]) * spread
        r0, _ = surf.snap(root + o, 0.0006)
        e = end + o * 2.2 + Vector((0, 0, rnd.uniform(-0.01, 0.01)))
        pts = []
        for k in range(30):
            t = k / 29
            p = r0.lerp(e, t)
            p += Vector((0, 0, 0)) * t
            q, nn = surf.snap(p, 0)
            d = (p - q).length
            if (p - q).dot(nn) < push:  # keep the lock floating just off the face
                p = q + nn * (push * (0.3 + t))
            p.x += math.sin(t * 7 + o.x * 300) * 0.005 * t
            pts.append(tuple(p))
        strands.append(pts)
    return strands


def brow_strands(surf, eye_c, s, n=700):
    """Short hairs along an arched brow above the eye centre (s=+1 left, -1 right)."""
    strands = []
    for _ in range(n):
        t = rnd.random()
        x = s * (0.010 + 0.046 * t)
        z = eye_c.z + 0.016 + 0.011 * math.sin(math.pi * min(1, t * 1.25)) - 0.004 * t
        th = 0.0045 * (1.0 - 0.6 * t)
        p = Vector((x, eye_c.y - 0.03, z + rnd.uniform(-th, th)))
        root, nrm = surf.snap(p, 0.0002)
        dirv = Vector((s * (0.6 + 0.4 * t), 0, 0.55 - 0.9 * t)).normalized()
        dirv = (dirv - nrm * dirv.dot(nrm)).normalized()
        L = rnd.uniform(0.004, 0.007)
        pts = [tuple(root + dirv * L * k / 4 + nrm * 0.0007 * k / 4) for k in range(5)]
        strands.append(pts)
    return strands


# ================================================================ build
def build():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    M = mats()
    body, rig = make_human()
    pose(rig)
    st = bake(body)
    V = st.data.vertices
    in_body = set(i for i, w in enumerate(weights(st, ["body"])) if w > 0.5)

    def grp_center(g):
        ws = weights(st, [g])
        pts = [V[i].co for i, w in enumerate(ws) if w > 0.5]
        c = sum(pts, Vector()) / len(pts)
        rad = max((p - c).length for p in pts)
        return c, rad, pts

    eyeL, eyeLr, _ = grp_center("helper-l-eye")
    eyeR, eyeRr, _ = grp_center("helper-r-eye")
    neck_c, _, _ = grp_center("joint-neck")
    head_c, _, _ = grp_center("joint-head")

    # ---- skin
    skin = sub_object(st, lambda i, co: i in in_body and co.z > 0.3, "Rowan_skin", M["skin"])
    sd = skin.modifiers.new("subd", "SUBSURF")
    sd.levels, sd.render_levels = 1, 2
    bpy.context.view_layer.update()
    surf = Surface(skin)

    # ---- eyes (own eyeballs at the helper positions, looking along the head's facing)
    look = (Matrix.Rotation(math.radians(-14), 3, "Z") @ Vector((0, -1, 0))).normalized()
    for nm, c, r in (("L", eyeL, eyeLr), ("R", eyeR, eyeRr)):
        rr = r * 0.97
        e = sphere("Rowan_eye" + nm, eye_material(rr), rr, c)
        e.rotation_mode = "QUATERNION"
        e.rotation_quaternion = (-look).to_track_quat("Y", "Z")
    for g in ("helper-l-eyelashes-1", "helper-l-eyelashes-2", "helper-r-eyelashes-1", "helper-r-eyelashes-2"):
        ws = weights(st, [g])
        ids = {i for i, w in enumerate(ws) if w > 0.5}
        lash = sub_object(st, lambda i, co, ids=ids: i in ids, "Rowan_" + g, M["lash"])
        s = lash.modifiers.new("thick", "SOLIDIFY")
        s.thickness = 0.0004

    # ---- clothes, driven by rig weights
    w_torso = weights(st, ["spine01", "spine02", "spine03", "spine04", "spine05", "breast.L", "breast.R",
                           "clavicle.L", "clavicle.R", "neck01", "pelvis.L", "pelvis.R", "root"])
    w_shoulder = weights(st, ["shoulder01.L", "shoulder01.R"])
    w_arm = weights(st, ["upperarm01.L", "upperarm01.R", "upperarm02.L", "upperarm02.R",
                         "lowerarm01.L", "lowerarm01.R", "lowerarm02.L", "lowerarm02.R"])
    w_hand = weights(st, ["wrist.L", "wrist.R"] + [f"finger{a}-{b}.{s}" for a in range(1, 6) for b in (1, 2, 3)
                                                   for s in "LR"] + [f"metacarpal{a}.{s}" for a in range(1, 5)
                                                                     for s in "LR"])
    w_head = weights(st, ["head", "neck02", "neck03", "jaw"])
    waist_z = neck_c.z - 0.52
    print("neck", neck_c, "waist", waist_z)

    def sweater_v(i, co):
        return i in in_body and co.z > waist_z - 0.05 and w_hand[i] < 0.25 and w_head[i] < 0.3 and \
            (w_torso[i] + w_shoulder[i] + w_arm[i]) > 0.4 and co.z < neck_c.z - 0.015
    sweater = sub_object(st, sweater_v, "Rowan_sweater", M["wool"], offset=0.0035)
    garment(sweater, 0.004, wrinkle=0.004, wscale=0.05)

    # cuffs: thicker wool rings at the wrists
    def vest_v(i, co):
        return i in in_body and waist_z - 0.02 < co.z < neck_c.z - 0.035 and w_arm[i] < 0.2 and \
            (w_torso[i] + w_shoulder[i]) > 0.3

    def vest_f(c, n):
        open_w = 0.008 + 0.03 * max(0.0, (c.z - (waist_z + 0.12))) / 0.3
        return not (c.y < -0.02 and abs(c.x) < open_w)
    vest = sub_object(st, vest_v, "Rowan_vest", M["leather"], offset=0.011, keep_face=vest_f)
    garment(vest, 0.0035, wrinkle=0.003, wscale=0.12)
    bv = vest.modifiers.new("edge", "BEVEL")
    bv.width = 0.0006

    # leg tights helper makes the trousers; skin below mid-shin gets boots
    tw = weights(st, ["helper-tights"])
    trousers = sub_object(st, lambda i, co: tw[i] > 0.5 and co.z > 0.25 and co.z < waist_z + 0.03,
                          "Rowan_trousers", M["pants"], offset=0.006)
    garment(trousers, 0.003, wrinkle=0.006, wscale=0.06)
    for s in (-1, 1):  # boots: convex hull of each foot and shin, so no toes show
        bm = bmesh.new()
        for v in V:
            if v.index in in_body and v.co.z < 0.37 and v.co.x * s > 0:
                bm.verts.new(v.co)
        bmesh.ops.convex_hull(bm, input=bm.verts[:])
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.004)
        bm.normal_update()
        for v in bm.verts:
            v.co += v.normal * 0.006
        boot = bm_object(f"Rowan_boot{s}", bm, M["dark"])
        r = boot.modifiers.new("remesh", "REMESH")
        r.mode, r.voxel_size = "VOXEL", 0.006
        sm = boot.modifiers.new("smooth", "SMOOTH")
        sm.factor, sm.iterations = 1.0, 4
        garment(boot, 0.0, wrinkle=0.0015, wscale=0.1)
    cuffz = 0.36
    for s in (-1, 1):
        # boot cuff roll
        ring = [V[i].co for i in in_body if abs(V[i].co.z - cuffz) < 0.01 and V[i].co.x * s > 0]
        if ring:
            c = sum(ring, Vector()) / len(ring)
            rad = max(((p - c) * Vector((1, 1, 0))).length for p in ring)
            bm = bmesh.new()
            bmesh.ops.create_cone(bm, cap_ends=False, segments=32, radius1=rad + 0.012, radius2=rad + 0.015,
                                  depth=0.03)
            cuff = bm_object(f"Rowan_bootcuff{s}", bm, M["leather"])
            cuff.location = (c.x, c.y, cuffz + 0.005)
            garment(cuff, 0.004)

    # belt around the waist
    ring = [V[i].co for i in in_body if abs(V[i].co.z - (waist_z + 0.01)) < 0.012 and w_arm[i] < 0.1 and
            w_hand[i] < 0.1 and abs(V[i].co.x) < 0.2]
    bc = sum(ring, Vector()) / len(ring)
    pts = []
    for k in range(17):
        a = 2 * math.pi * k / 16
        d = Vector((math.sin(a), -math.cos(a), 0))
        far = bc + d * 0.3
        best = max((p for p in ring if (p - bc).normalized().dot(d) > 0.9), key=lambda p: (p - bc).length,
                   default=bc + d * 0.14)
        pts.append(Vector((best.x, best.y, bc.z)) + d * 0.012)
    belt, bpath = strap("Rowan_belt", M["dark"], surf, pts, 0.038, 0.02, thick=0.005)
    q, n = bpath[0]
    buckle("Rowan_beltbuckle", M["brass"], q + n * 0.012, n, Vector((0, 0, 1)), 0.042, 0.046, 0.0035)

    # neckerchief: a band round the neck, a knot and a hanging triangle
    w_neck = weights(st, ["neck01", "neck02"])
    scarf = sub_object(st, lambda i, co: i in in_body and neck_c.z - 0.05 < co.z < neck_c.z + 0.0 and
                       w_head[i] < 0.4, "Rowan_scarf", M["scarf"], offset=0.006)
    garment(scarf, 0.004, wrinkle=0.004, wscale=0.03)
    front, fn = surf.snap(neck_c + Vector((0, -0.08, -0.05)), 0.02)
    knot = sphere("Rowan_scarfknot", M["scarf"], 0.017, front, scale=(1.2, 0.8, 1.0))
    for s, ang in ((-1, 0.18), (1, -0.32)):  # two knotted ends hanging over the chest
        p, n = surf.snap(front + Vector((s * 0.012, 0, -0.05)), 0.022)
        end = sphere(f"Rowan_scarfend{s}", M["scarf"], 0.028, p, scale=(0.5, 0.1, 1.9), rot=(0.15, ang, 0))
        garment(end, 0.0, wrinkle=0.0015, wscale=0.02)
    # shirt collar flaps
    for s in (-1, 1):
        p, n = surf.snap(neck_c + Vector((s * 0.04, -0.07, -0.04)), 0.017)
        if False:
            sphere(f"Rowan_collar{s}", M["shirt"], 0.028, p, scale=(1.0, 0.12, 0.6), rot=(0.4, 0, s * -0.55))

    # pauldron on the left shoulder (viewer's right)
    sh, sn = surf.snap(Vector((0.17, -0.0, neck_c.z - 0.05)), 0.03)
    for k in range(3):
        pl = sphere(f"Rowan_pauldron{k}", M["leather"] if k != 1 else M["dark"], 0.075 - k * 0.006,
                    sh + Vector((0.012 * k, 0, -0.025 * k)), scale=(1.15, 1.1, 0.42), rot=(0, 0.55 + 0.12 * k, 0))
        garment(pl, 0.003)
    sphere("Rowan_rivet", M["brass"], 0.005, sh + Vector((0.035, -0.07, 0.01)))

    # patches & stitches on the vest front
    vsurf = Surface(vest)
    for k, (x, z, w, h) in enumerate([(0.075, waist_z + 0.14, 0.06, 0.07), (-0.08, waist_z + 0.24, 0.045, 0.05)]):
        bm = bmesh.new()
        grid = []
        for iy in range(7):
            row = []
            for ix in range(7):
                p = Vector((x + (ix / 6 - 0.5) * w, -0.3, z + (iy / 6 - 0.5) * h))
                q, n = vsurf.snap(p, 0.003)
                row.append(bm.verts.new(q))
            grid.append(row)
        for iy in range(6):
            for ix in range(6):
                bm.faces.new((grid[iy][ix], grid[iy][ix + 1], grid[iy + 1][ix + 1], grid[iy + 1][ix]))
        pt = bm_object(f"Rowan_patch{k}", bm, M["leather2"])
        garment(pt, 0.0015)
        for j in range(14):
            a = j / 14 * 6.283
            p = Vector((x + math.cos(a) * w * 0.44, -0.3, z + math.sin(a) * h * 0.44))
            q, n = vsurf.snap(p, 0.0055)
            tdir = Vector((-math.sin(a), 0, math.cos(a)))
            rod("Rowan_stitch", M["thread"], q - tdir * 0.002 - n * 0.002, q + tdir * 0.002 - n * 0.002,
                0.0007, seg=6)

    # baldric: right hip at the front, over the left shoulder, down the back
    shoulder_top = Vector((0.08, 0.0, neck_c.z - 0.02))
    p_front = [Vector((-0.12, -0.2, waist_z + 0.04)), Vector((-0.02, -0.2, waist_z + 0.2)),
               Vector((0.07, -0.2, neck_c.z - 0.08)), shoulder_top + Vector((0, 0, 0.05))]
    p_back = [shoulder_top + Vector((0, 0, 0.05)), Vector((0.06, 0.2, neck_c.z - 0.1)),
              Vector((-0.04, 0.2, waist_z + 0.2)), Vector((-0.12, 0.2, waist_z + 0.04))]
    vbsurf = vsurf
    strap("Rowan_strapF", M["dark"], vbsurf, p_front, 0.03, 0.007)
    strap("Rowan_strapB", M["dark"], vbsurf, p_back, 0.03, 0.007)
    q, n = vbsurf.snap(Vector((0.04, -0.3, waist_z + 0.31)), 0.011)
    buckle("Rowan_strapbuckle", M["brass"], q, n, Vector((0.45, 0, 1)), 0.034, 0.04, 0.003)

    # ---- sword slung on the back: hilt above the right shoulder (viewer's left)
    a = Vector((0.19, 0.16, waist_z - 0.2))
    b = Vector((-0.13, 0.14, neck_c.z + 0.02))
    d = (b - a).normalized()
    rod("Rowan_scabbard", M["leather"], a, b, 0.021, 0.026, seg=32)
    rod("Rowan_chape", M["brass"], a - d * 0.012, a + d * 0.05, 0.024, 0.025, seg=32)
    rod("Rowan_locket", M["brass"], b - d * 0.04, b, 0.028, seg=32)
    for k in range(3):
        c = a.lerp(b, 0.25 + 0.25 * k)
        rod("Rowan_scabbardband", M["dark"], c - d * 0.006, c + d * 0.006, 0.0275, seg=32)
    perp = d.cross(Vector((0, 1, 0))).normalized()
    g = b + d * 0.012
    rod("Rowan_guard", M["brass"], g - perp * 0.07, g + perp * 0.07, 0.0085, seg=16)
    for s in (-1, 1):
        sphere("Rowan_guardend", M["brass"], 0.012, g + perp * 0.072 * s, seg=24)
    grip_end = g + d * 0.15
    rod("Rowan_grip", M["dark"], g, grip_end, 0.0135, seg=24)
    for k in range(12):
        p = g + d * (0.01 + k * 0.0115)
        rod("Rowan_wire", M["leather"], p - d * 0.0035, p + d * 0.0035, 0.0142, seg=24)
    rod("Rowan_ferrule", M["brass"], grip_end - d * 0.004, grip_end + d * 0.01, 0.016, seg=24)
    pom = grip_end + d * 0.024
    rod("Rowan_pommel", M["brass"], pom - d * 0.012, pom + d * 0.012, 0.024, seg=48)
    sphere("Rowan_pommelboss", M["steel"], 0.009, pom - perp.cross(d) * 0.0, scale=(1, 1, 1))

    # ---- hair
    hc = head_c + Vector((0, 0.005, 0.02))
    UNTURN = Matrix.Rotation(math.radians(14), 3, "Z")

    def not_ear(co):
        lc = UNTURN @ (co - hc)
        if lc.length > 0.16:
            return False
        return not (abs(lc.x) > 0.072 and co.z < eyeL.z + 0.005)
    scalp = []
    sk = skin.data
    for v in sk.vertices:
        dv = (v.co - hc)
        if dv.length < 0.06:
            continue
        dn = (UNTURN @ dv).normalized()
        thr = -0.02 - 0.72 * dn.y - 0.12 * (1 - abs(dn.y)) * abs(dn.x)
        if dn.z > thr and v.co.z > head_c.z - 0.09 and not_ear(v.co):
            scalp.append((v.co.copy(), v.normal.copy()))
    print("scalp roots", len(scalp))
    # under-layer so no scalp shows through
    sset = {v.index for v in sk.vertices if any((v.co - s[0]).length < 1e-6 for s in scalp[:0])}
    cap_ids = set()
    for v in sk.vertices:
        dv = (v.co - hc)
        if dv.length < 0.06:
            continue
        dn = (UNTURN @ dv).normalized()
        thr = -0.02 - 0.72 * dn.y - 0.12 * (1 - abs(dn.y)) * abs(dn.x)
        if dn.z > thr + 0.02 and v.co.z > head_c.z - 0.08 and not_ear(v.co):
            cap_ids.add(v.index)
    cap = sub_object(skin, lambda i, co: i in cap_ids, "Rowan_haircap", M["scalp"], offset=0.0012)
    cs = cap.modifiers.new("subd", "SUBSURF")
    cs.levels, cs.render_levels = 1, 2
    back_dir = Vector((0, 1, 0.25)).normalized()
    bun_root, bun_n = surf.snap(hc + back_dir * 0.2, 0)
    bun = bun_root + bun_n * 0.022
    strands = comb_hair(surf, scalp, bun, HAIR_N)
    strands += bun_strands(bun, bun_n, int(HAIR_N * 0.18))
    # loose locks framing the face
    for s in (-1, 1):
        root = Vector((s * 0.062, head_c.y - 0.06, eyeL.z + 0.04))
        end = Vector((s * 0.072, head_c.y - 0.055, eyeL.z - 0.09))
        strands += loose_lock(surf, root, end, 45, spread=0.0035, push=0.006)
    # flyaways
    for _ in range(60):
        r0, n0 = rnd.choice(scalp)
        dvec = (n0 * 0.3 + Vector([rnd.uniform(-1, 1) for _ in range(3)])).normalized()
        L = rnd.uniform(0.006, 0.016)
        strands.append([tuple(r0 + n0 * 0.004 + dvec * L * k / 6 + Vector((0, 0, -0.002 * (k / 6) ** 2)))
                        for k in range(7)])
    make_curves("Rowan_hair", strands, 0.00022, 0.00008, M["hair"])
    brows = brow_strands(surf, eyeL, 1) + brow_strands(surf, eyeR, -1)
    make_curves("Rowan_brows", brows, 0.00018, 0.00005, M["brow"])
    hair_tie = rod("Rowan_hairtie", M["dark"], bun_root + bun_n * 0.004, bun_root + bun_n * 0.012, 0.016, seg=32)

    # hide working objects
    for o in (body, rig, st):
        o.hide_render = True
        o.hide_viewport = True
    return dict(head=head_c, neck=neck_c, eyes=(eyeL + eyeR) / 2, waist=waist_z)


# ================================================================ staging
def stage(info):
    SC.render.engine = "CYCLES"
    cy = SC.cycles
    cy.samples = SAMPLES
    cy.use_denoising = True
    cy.max_bounces = 8
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for dv in prefs.devices:
            dv.use = True
        cy.device = "GPU"
    except Exception as e:
        print("gpu", e)
    SC.view_settings.view_transform = "AgX"
    SC.view_settings.look = "AgX - Medium High Contrast"
    SC.view_settings.exposure = float(os.environ.get("EXPOSURE", "-1.4"))
    SC.render.image_settings.file_format = "PNG"
    # world: soft outdoor sky
    w = bpy.data.worlds.new("Sky")
    nt = w.node_tree
    bg = nt.nodes["Background"]
    sky = nt.nodes.new("ShaderNodeTexSky")
    try:
        sky.sun_elevation = math.radians(35)
        sky.sun_rotation = math.radians(210)
        sky.sun_intensity = 0.25
    except Exception:
        pass
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.06
    SC.world = w
    # ground and soft foliage backdrop
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=30)
    g = bm_object("Ground", bm, add_bump(principled("Ground", (0.12, 0.17, 0.07), 0.95), "noise", 30, 0.4))
    leaf = add_bump(principled("Foliage", (0.05, 0.13, 0.03), 0.7), "noise", 6, 1.0)
    leaf2 = add_bump(principled("FoliageLight", (0.13, 0.25, 0.05), 0.7), "noise", 6, 1.0)
    for k in range(70):
        ang = rnd.uniform(-1.3, 1.3)
        dist = rnd.uniform(14, 22)
        p = Vector((math.sin(ang) * dist, math.cos(ang) * dist, rnd.uniform(0.0, 3.5)))
        sphere(f"Bush{k}", leaf if k % 3 else leaf2, rnd.uniform(1.2, 2.6), p, seg=24)
    for k in range(40):
        ang = rnd.uniform(-2.0, 2.0)
        dist = rnd.uniform(5, 9)
        p = Vector((math.sin(ang + math.pi) * dist, math.cos(ang + math.pi) * dist, rnd.uniform(0.0, 3.0)))
        sphere(f"BushB{k}", leaf if k % 3 else leaf2, rnd.uniform(0.6, 1.4), p, seg=24)
    # lights: warm sun key, cool sky fill, rim
    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = 2.2
    sun.color = (1.0, 0.92, 0.8)
    sun.angle = math.radians(2.5)
    so = link(bpy.data.objects.new("Sun", sun))
    so.rotation_euler = (math.radians(52), 0, math.radians(-38))
    for nm, loc, e, col, size in (("Fill", (1.6, -2.2, 1.6), 60, (0.8, 0.88, 1.0), 2.5),
                                  ("Rim", (-1.2, 1.8, 2.1), 120, (1.0, 0.9, 0.75), 1.2)):
        ld = bpy.data.lights.new(nm, "AREA")
        ld.energy, ld.color, ld.size = e, col, size
        lo = link(bpy.data.objects.new(nm, ld))
        lo.location = loc
        lo.rotation_mode = "QUATERNION"
        lo.rotation_quaternion = (Vector((0, 0, 1.1)) - Vector(loc)).to_track_quat("-Z", "Y")


def shot(name, loc, target, lens, res, fstop=None, focus=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    if fstop:
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = fstop
        cd.dof.focus_distance = (Vector(focus or target) - Vector(loc)).length
    cam = link(bpy.data.objects.new(name, cd))
    cam.location = loc
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y")
    return cam, res


def main():
    info = build()
    stage(info)
    h, e = info["head"], info["eyes"]
    shots = {
        "portrait": shot("cam_portrait", e + Vector((0.32, -0.95, 0.02)), e + Vector((0.0, 0, -0.06)), 85,
                         (1200, 1500), fstop=2.2, focus=e),
        "full": shot("cam_full", (1.3, -3.9, 1.0), (0.0, 0, 0.83), 50, (1200, 1600), fstop=1.2),
        "back": shot("cam_back", (-1.5, 2.6, 1.25), (0.0, 0, 1.0), 50, (1200, 1500), fstop=4.0),
    }
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "rowan_real.blend"))
    for nm, (cam, res) in shots.items():
        if ONLY and nm not in ONLY.split(","):
            continue
        SC.camera = cam
        SC.render.resolution_x, SC.render.resolution_y = res
        SC.render.filepath = os.path.join(OUT, f"rowan_real_{nm}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", SC.render.filepath)


main()
