"""Build and render "Fern and the Fallen Star", a 5-page fairy storybook.

Run headless (does not touch any open Blender session):
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
      --python storybook/build_storybook.py

Creates one Blender scene per page in storybook/storybook.blend and renders
each to storybook/pages/<scene>.png.
"""
import math
import os
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
PAGES = os.path.join(HERE, "pages")
os.makedirs(PAGES, exist_ok=True)

RES = (1600, 1000)
SAMPLES = 64
ONLY = os.environ.get("ONLY")  # render just one scene while iterating

# ---------------------------------------------------------------- materials
_MATS = {}


def mat(name, color, rough=0.6, emit=None, strength=0.0, alpha=1.0, metal=0.0, spec=0.3):
    if name in _MATS:
        return _MATS[name]
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if "Specular IOR Level" in b.inputs:
        b.inputs["Specular IOR Level"].default_value = spec
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = "BLENDED"
        except Exception:
            pass
    _MATS[name] = m
    return m


def M():
    return dict(
        grass=mat("Grass", (0.05, 0.16, 0.09), 0.9),
        hill=mat("Hill", (0.04, 0.12, 0.10), 0.9),
        hill2=mat("HillFar", (0.05, 0.08, 0.16), 0.9),
        tuft=mat("Tuft", (0.07, 0.22, 0.10), 0.8),
        bark=mat("Bark", (0.12, 0.07, 0.04), 0.9),
        pine=mat("Pine", (0.03, 0.14, 0.12), 0.8),
        skin=mat("Skin", (1.0, 0.74, 0.62), 0.5),
        hair=mat("Hair", (0.95, 0.35, 0.62), 0.45),
        dress=mat("Dress", (0.35, 0.75, 0.70), 0.45),
        shoe=mat("Shoe", (0.55, 0.25, 0.55), 0.4),
        black=mat("Eye", (0.01, 0.01, 0.02), 0.2, spec=0.8),
        cheek=mat("Cheek", (1.0, 0.45, 0.5), 0.6),
        wing=mat("Wing", (0.6, 0.95, 1.0), 0.1, emit=(0.5, 0.9, 1.0), strength=1.5, alpha=0.45),
        gold=mat("Gold", (1.0, 0.75, 0.3), 0.25, metal=1.0),
        star=mat("Star", (1.0, 0.85, 0.3), 0.4, emit=(1.0, 0.8, 0.3), strength=8.0),
        stardim=mat("StarDim", (1.0, 0.85, 0.4), 0.4, emit=(1.0, 0.75, 0.3), strength=2.5),
        sparkle=mat("Sparkle", (1.0, 0.95, 0.7), 0.4, emit=(1.0, 0.9, 0.6), strength=12.0),
        skystar=mat("SkyStar", (1, 1, 1), 0.5, emit=(0.9, 0.95, 1.0), strength=6.0),
        moon=mat("Moon", (1, 1, 0.9), 0.5, emit=(1.0, 0.97, 0.85), strength=4.0),
        firefly=mat("Firefly", (0.8, 1.0, 0.5), 0.5, emit=(0.75, 1.0, 0.4), strength=10.0),
        stem=mat("Stem", (0.92, 0.86, 0.75), 0.7),
        cap=mat("Cap", (0.78, 0.08, 0.10), 0.45),
        dot=mat("Dot", (0.95, 0.93, 0.88), 0.6),
        door=mat("Door", (0.35, 0.18, 0.08), 0.7),
        window=mat("Window", (1.0, 0.8, 0.4), 0.5, emit=(1.0, 0.7, 0.3), strength=6.0),
        water=mat("Water", (0.02, 0.06, 0.16), 0.04, spec=1.0),
        stone=mat("Stone", (0.25, 0.26, 0.32), 0.8),
        lily=mat("Lily", (0.10, 0.35, 0.15), 0.5),
        flower=mat("Flower", (0.95, 0.65, 0.85), 0.5, emit=(0.9, 0.5, 0.8), strength=0.6),
        bluefl=mat("BlueFlower", (0.5, 0.65, 1.0), 0.5, emit=(0.4, 0.6, 1.0), strength=0.8),
    )


# ---------------------------------------------------------------- geometry
def _finish(scene, name, bm, material, smooth=True, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    me.materials.append(material)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.location, ob.rotation_euler, ob.scale = loc, rot, scale
    if parent:
        ob.parent = parent
    return ob


def sphere(scene, name, material, r=1.0, seg=32, ring=16, **kw):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=ring, radius=r)
    return _finish(scene, name, bm, material, **kw)


def cone(scene, name, material, r1, r2, depth, seg=32, **kw):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r1, radius2=r2, depth=depth)
    return _finish(scene, name, bm, material, **kw)


def rod(scene, name, material, a, b, r, r2=None, parent=None, seg=16):
    """Cylinder/cone running from point a to point b (in parent space)."""
    a, b = Vector(a), Vector(b)
    d = b - a
    ob = cone(scene, name, material, r, r if r2 is None else r2, d.length, seg=seg, parent=parent)
    ob.location = (a + b) / 2
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = d.to_track_quat("Z", "Y")
    return ob


def star_bm(bm, outer=0.5, inner=0.22, thick=0.14, matrix=Matrix()):
    ring = []
    for i in range(10):
        a = math.pi / 2 + i * math.pi / 5
        r = outer if i % 2 == 0 else inner
        ring.append(bm.verts.new(matrix @ Vector((r * math.cos(a), r * math.sin(a), 0))))
    top = bm.verts.new(matrix @ Vector((0, 0, thick)))
    bot = bm.verts.new(matrix @ Vector((0, 0, -thick)))
    for i in range(10):
        j = (i + 1) % 10
        bm.faces.new((top, ring[i], ring[j]))
        bm.faces.new((bot, ring[j], ring[i]))


def star(scene, name, material, size=1.0, face=True, loc=(0, 0, 0), rot=(0, 0, 0)):
    """Five-point star standing upright, its front facing -Y, with a little face."""
    bm = bmesh.new()
    star_bm(bm)
    ob = _finish(scene, name, bm, material, smooth=False, loc=loc, scale=(size,) * 3)
    ob.rotation_euler = (math.radians(90) + rot[0], rot[1], rot[2])
    if face:
        m = M()
        for s in (-1, 1):
            sphere(scene, f"{name}_eye", m["black"], 0.035, 12, 8, parent=ob, loc=(s * 0.09, 0.05, 0.11), scale=(1, 1.3, 0.6))
            sphere(scene, f"{name}_cheek", m["cheek"], 0.03, 12, 8, parent=ob, loc=(s * 0.15, -0.03, 0.09), scale=(1, 0.7, 0.4))
    return ob


def merged(scene, name, material, items, smooth=True):
    """items: list of (kind, matrix, size) merged into a single mesh."""
    bm = bmesh.new()
    for kind, mtx, size in items:
        if kind == "ico":
            bmesh.ops.create_icosphere(bm, subdivisions=2, radius=size, matrix=mtx)
        elif kind == "cone":
            bmesh.ops.create_cone(bm, cap_ends=True, segments=5, radius1=size, radius2=0.0, depth=size * 6, matrix=mtx)
        elif kind == "star":
            star_bm(bm, outer=size, inner=size * 0.42, thick=size * 0.25, matrix=mtx)
    return _finish(scene, name, bm, material, smooth=smooth)


# ---------------------------------------------------------------- scene setup
def new_scene(name):
    sc = bpy.data.scenes.new(name)
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            sc.render.engine = eng
            break
        except TypeError:
            continue
    sc.render.resolution_x, sc.render.resolution_y = RES
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = os.path.join(PAGES, name + ".png")
    ee = sc.eevee
    for attr, val in (("taa_render_samples", SAMPLES), ("use_raytracing", True), ("use_shadows", True)):
        if hasattr(ee, attr):
            setattr(ee, attr, val)
    try:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    sky(sc)
    add_bloom(sc)
    return sc


def sky(sc):
    w = bpy.data.worlds.new(sc.name + "_sky")
    try:
        w.use_nodes = True
    except Exception:
        pass
    nt = w.node_tree
    bg = nt.nodes.get("Background")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.16, 0.08, 0.28, 1)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (0.01, 0.02, 0.08, 1)
    nt.links.new(tc.outputs["Window"], sep.inputs[0])
    nt.links.new(sep.outputs["Y"], ramp.inputs[0])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    sc.world = w


def add_bloom(sc):
    """Soft glow on the bright bits via the compositor (Blender 5 node-group compositor)."""
    try:
        ng = bpy.data.node_groups.new(sc.name + "_comp", "CompositorNodeTree")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers")
        rl.scene = sc
        gl = ng.nodes.new("CompositorNodeGlare")
        out = ng.nodes.new("NodeGroupOutput")
        if "Type" in gl.inputs:
            gl.inputs["Type"].default_value = "Bloom"
        else:
            gl.glare_type = "BLOOM"
        for k, v in (("Threshold", 0.8), ("Strength", 0.6), ("Size", 0.6)):
            if k in gl.inputs:
                gl.inputs[k].default_value = v
        ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
        ng.links.new(gl.outputs["Image"], out.inputs[0])
        sc.compositing_node_group = ng
        sc.render.use_compositing = True
    except Exception as e:  # keep going without bloom
        print("bloom skipped:", e)


def camera(sc, loc, target, lens=35):
    cd = bpy.data.cameras.new(sc.name + "_cam")
    cd.lens = lens
    ob = bpy.data.objects.new(sc.name + "_cam", cd)
    sc.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y")
    sc.camera = ob
    return ob


def light(sc, name, kind, loc, energy, color=(1, 1, 1), rot=(0, 0, 0), size=0.2):
    ld = bpy.data.lights.new(name, kind)
    ld.energy = energy
    ld.color = color
    if kind == "SUN":
        ld.angle = math.radians(3)
    else:
        ld.shadow_soft_size = size
    ob = bpy.data.objects.new(name, ld)
    sc.collection.objects.link(ob)
    ob.location, ob.rotation_euler = loc, rot
    return ob


def night(sc, seed, moon=(-30, 70, 26), star_box=((-90, 90), (60, 80), (4, 55)), n_stars=160):
    m = M()
    rnd = random.Random(seed)
    light(sc, "Moonlight", "SUN", (0, 0, 10), 1.2, (0.6, 0.7, 1.0), rot=(math.radians(55), 0, math.radians(200)))
    light(sc, "Fill", "AREA", (0, -12, 6), 300, (0.5, 0.45, 0.9), rot=(math.radians(60), 0, 0), size=12)
    sphere(sc, "Moon", m["moon"], 5, loc=moon)
    items = []
    for _ in range(n_stars):
        p = Vector((rnd.uniform(*star_box[0]), rnd.uniform(*star_box[1]), rnd.uniform(*star_box[2])))
        items.append(("ico", Matrix.Translation(p), rnd.uniform(0.08, 0.3)))
    merged(sc, "SkyStars", m["skystar"], items)


def ground(sc, seed, hills=True, tufts=250, area=((-9, 9), (-4, 10))):
    m = M()
    rnd = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=150)
    _finish(sc, "Ground", bm, m["grass"])
    if hills:
        for i, (x, y, r, sz, key) in enumerate([
            (-30, 55, 30, 0.35, "hill2"), (25, 60, 34, 0.3, "hill2"), (0, 75, 40, 0.28, "hill2"),
            (-18, 28, 16, 0.3, "hill"), (20, 30, 18, 0.25, "hill"),
        ]):
            sphere(sc, f"Hill{i}", m[key], r, 48, 24, loc=(x, y, -r * sz * 0.2), scale=(1, 1, sz))
    items = []
    for _ in range(tufts):
        x, y = rnd.uniform(*area[0]), rnd.uniform(*area[1])
        for _k in range(3):
            mt = Matrix.Translation((x + rnd.uniform(-0.06, 0.06), y + rnd.uniform(-0.06, 0.06), 0.1)) @ \
                Matrix.Rotation(rnd.uniform(-0.4, 0.4), 4, "X") @ Matrix.Rotation(rnd.uniform(-0.4, 0.4), 4, "Y")
            items.append(("cone", mt, rnd.uniform(0.02, 0.035)))
    merged(sc, "Tufts", m["tuft"], items, smooth=False)
    for key, n in (("flower", 40), ("bluefl", 30)):
        f = [("ico", Matrix.Translation((rnd.uniform(*area[0]), rnd.uniform(*area[1]), 0.08)), 0.05) for _ in range(n)]
        merged(sc, key.title() + "s", m[key], f)


def fireflies(sc, seed, n, box):
    rnd = random.Random(seed)
    items = [("ico", Matrix.Translation([rnd.uniform(*r) for r in box]), rnd.uniform(0.025, 0.05)) for _ in range(n)]
    merged(sc, "Fireflies", M()["firefly"], items)


def pine(sc, name, loc, h=5.0, s=1.0):
    m = M()
    x, y, z = loc
    cone(sc, name + "_trunk", m["bark"], 0.18 * s, 0.12 * s, h * 0.4, 12, loc=(x, y, z + h * 0.2))
    for i in range(4):
        f = i / 4
        cone(sc, f"{name}_lv{i}", m["pine"], (1.3 - f * 0.9) * s, 0.0, h * 0.42, 10,
             loc=(x, y, z + h * (0.3 + f * 0.55)), smooth=False)


def toadstool(sc, name, loc, h=0.5, r=0.4, seed=0):
    m = M()
    x, y, z = loc
    cone(sc, name + "_stem", m["stem"], r * 0.38, r * 0.3, h, 16, loc=(x, y, z + h / 2))
    sq = 0.6
    sphere(sc, name + "_cap", m["cap"], r, 32, 16, loc=(x, y, z + h), scale=(1, 1, sq))
    rnd = random.Random(seed)
    items = []
    for i in range(9):
        th = rnd.uniform(0.25, 1.15)
        ph = i * 2.4 + rnd.uniform(-0.3, 0.3)
        p = Vector((r * math.sin(th) * math.cos(ph), r * math.sin(th) * math.sin(ph), r * math.cos(th) * sq))
        items.append(("ico", Matrix.Translation(Vector((x, y, z + h)) + p * 1.01) @ Matrix.Scale(1, 4), r * 0.09))
    merged(sc, name + "_dots", m["dot"], items)


def toadstool_house(sc, loc):
    m = M()
    x, y, z = loc
    toadstool(sc, "House", loc, h=1.6, r=1.35, seed=7)
    door = sphere(sc, "Door", m["door"], 0.25, 24, 12, loc=(x, y - 0.5, z + 0.35), scale=(1, 0.2, 1.4))
    sphere(sc, "Knob", m["gold"], 0.035, 12, 8, loc=(x + 0.12, y - 0.56, z + 0.35))
    sphere(sc, "Window", m["window"], 0.09, 24, 12, loc=(x + 0.3, y - 0.45, z + 0.62), scale=(1, 0.3, 1))
    light(sc, "WindowGlow", "POINT", (x + 0.3, y - 1.0, z + 0.45), 12, (1.0, 0.7, 0.35), size=0.2)


def sparkle_trail(sc, name, a, b, lift=1.5, n=26, seed=0, small=0.05, big=0.12):
    rnd = random.Random(seed)
    a, b = Vector(a), Vector(b)
    mid = (a + b) / 2 + Vector((0, 0, lift))
    items = []
    for i in range(n):
        t = i / (n - 1)
        p = (1 - t) ** 2 * a + 2 * (1 - t) * t * mid + t ** 2 * b
        p += Vector([rnd.uniform(-0.12, 0.12) for _ in range(3)])
        s = small + (big - small) * t
        items.append(("star", Matrix.Translation(p) @ Matrix.Rotation(math.radians(90), 4, "X")
                      @ Matrix.Rotation(rnd.uniform(0, 6.28), 4, "Z"), s))
    merged(sc, name, M()["sparkle"], items, smooth=False)


# ---------------------------------------------------------------- Fern the fairy
def fairy(sc, loc, turn=0.0, wand_up=True, arms="wand", glow=True):
    """Fern: origin at her waist, she faces -Y before `turn` (degrees about Z)."""
    m = M()
    root = bpy.data.objects.new("Fern", None)
    sc.collection.objects.link(root)
    root.location = loc
    root.rotation_euler = (0, 0, math.radians(turn))
    P = dict(parent=root)
    cone(sc, "Fern_dress", m["dress"], 0.30, 0.09, 0.62, 32, loc=(0, 0, -0.12), **P)
    sphere(sc, "Fern_collar", m["dress"], 0.1, 24, 12, loc=(0, 0, 0.18), scale=(1, 1, 0.6), **P)
    sphere(sc, "Fern_head", m["skin"], 0.2, 32, 16, loc=(0, 0, 0.36), **P)
    sphere(sc, "Fern_hair", m["hair"], 0.215, 32, 16, loc=(0, 0.06, 0.40), scale=(1.03, 1, 0.97), **P)
    sphere(sc, "Fern_bun", m["hair"], 0.1, 24, 12, loc=(0, 0.1, 0.62), **P)
    sphere(sc, "Fern_fringe", m["hair"], 0.08, 16, 8, loc=(-0.07, -0.15, 0.5), scale=(1.4, 0.6, 0.6), **P)
    for s in (-1, 1):
        sphere(sc, "Fern_eye", m["black"], 0.03, 16, 8, loc=(s * 0.07, -0.185, 0.355), scale=(1, 0.6, 1.25), **P)
        sphere(sc, "Fern_cheek", m["cheek"], 0.035, 16, 8, loc=(s * 0.12, -0.16, 0.29), scale=(1, 0.5, 0.7), **P)
        rod(sc, "Fern_leg", m["skin"], (s * 0.06, 0, -0.4), (s * 0.07, 0, -0.6), 0.03, parent=root)
        sphere(sc, "Fern_shoe", m["shoe"], 0.045, 16, 8, loc=(s * 0.07, -0.02, -0.62), scale=(1, 1.4, 0.8), **P)
        # wings
        sphere(sc, "Fern_wingU", m["wing"], 0.38, 32, 12, loc=(s * 0.3, 0.16, 0.28),
               rot=(0, s * math.radians(-35), 0), scale=(1, 0.05, 0.55), **P)
        sphere(sc, "Fern_wingL", m["wing"], 0.24, 32, 12, loc=(s * 0.22, 0.16, -0.08),
               rot=(0, s * math.radians(35), 0), scale=(1, 0.05, 0.5), **P)
    sh_l, sh_r = Vector((-0.1, 0, 0.14)), Vector((0.1, 0, 0.14))
    if arms == "wand":
        hand_r = Vector((0.3, -0.12, 0.42)) if wand_up else Vector((0.3, -0.1, 0.0))
        hand_l = Vector((-0.22, -0.08, -0.05))
    elif arms == "hug":
        hand_r, hand_l = Vector((0.12, -0.3, 0.02)), Vector((-0.12, -0.3, 0.02))
    else:  # "reach": both arms up
        hand_r, hand_l = Vector((0.28, -0.1, 0.5)), Vector((-0.28, -0.1, 0.5))
    for nm, a, b in (("R", sh_r, hand_r), ("L", sh_l, hand_l)):
        rod(sc, "Fern_arm" + nm, m["skin"], a, b, 0.028, parent=root)
        sphere(sc, "Fern_hand" + nm, m["skin"], 0.04, 12, 8, loc=b, **P)
    if arms == "wand":
        tip = hand_r + Vector((0.08, -0.05, 0.32))
        rod(sc, "Fern_wand", m["gold"], hand_r - Vector((0.02, 0, 0.05)), tip, 0.012, parent=root)
        bm = bmesh.new()
        star_bm(bm, 0.07, 0.03, 0.02)
        _finish(sc, "Fern_wandstar", bm, m["sparkle"], smooth=False, parent=root, loc=tip, rot=(math.radians(90), 0, 0))
    if glow:
        lo = bpy.data.lights.new("Fern_glow", "POINT")
        lo.energy, lo.color, lo.shadow_soft_size = 12, (0.6, 0.9, 1.0), 0.3
        g = bpy.data.objects.new("Fern_glow", lo)
        sc.collection.objects.link(g)
        g.parent = root
        g.location = (0, -0.6, 0.3)
    return root


def star_light(sc, loc, energy=60):
    light(sc, "StarGlow", "POINT", loc, energy, (1.0, 0.8, 0.45), size=0.3)


# ---------------------------------------------------------------- pages
def cover():
    sc = new_scene("cover")
    m = M()
    night(sc, 1)
    ground(sc, 1)
    pine(sc, "PineA", (-5, 6, 0), 6)
    pine(sc, "PineB", (5.5, 8, 0), 7)
    pine(sc, "PineC", (8, 14, 0), 6)
    toadstool(sc, "MushA", (-1.6, 0.6, 0), 0.35, 0.3, 2)
    toadstool(sc, "MushB", (1.9, 1.0, 0), 0.5, 0.42, 3)
    toadstool(sc, "MushC", (2.4, 0.4, 0), 0.25, 0.2, 4)
    fairy(sc, (-0.3, 0, 1.05), turn=-12, arms="hug")
    star(sc, "Starlet", m["star"], 0.55, loc=(-0.25, -0.45, 1.0), rot=(0, math.radians(-8), 0))
    star_light(sc, (-0.25, -1.0, 1.1), 40)
    sparkle_trail(sc, "Trail", (-3, 0.5, 0.4), (-0.7, -0.2, 1.4), lift=1.2, seed=3)
    fireflies(sc, 1, 30, ((-5, 5), (-1, 6), (0.3, 3)))
    camera(sc, (0, -5.2, 1.3), (0, 0, 1.75), lens=36)
    return sc


def page1():
    sc = new_scene("page1")
    night(sc, 11)
    ground(sc, 11, tufts=320)
    for i, (x, y, h) in enumerate([(-6, 8, 6), (-3.5, 12, 7), (6, 9, 6.5), (9, 14, 7)]):
        pine(sc, f"Pine{i}", (x, y, 0), h)
    toadstool_house(sc, (1.6, 2.0, 0))
    toadstool(sc, "MushA", (-1.8, 0.3, 0), 0.4, 0.32, 2)
    toadstool(sc, "MushB", (-2.5, 1.2, 0), 0.6, 0.45, 5)
    toadstool(sc, "MushC", (3.3, 1.0, 0), 0.3, 0.25, 6)
    fairy(sc, (-0.5, 0.2, 1.3), turn=10, wand_up=True)
    sparkle_trail(sc, "WandTrail", (-0.2, 0.0, 1.8), (-2.2, 0.8, 2.6), lift=0.6, n=18, seed=5, small=0.03, big=0.07)
    fireflies(sc, 11, 50, ((-5, 5), (-1, 6), (0.3, 3.5)))
    camera(sc, (0, -6.5, 1.8), (0.2, 0.8, 1.3), lens=32)
    return sc


def page2():
    sc = new_scene("page2")
    m = M()
    night(sc, 21)
    ground(sc, 21, tufts=300)
    for i, (x, y, h) in enumerate([(-7, 9, 6), (5, 11, 7), (9, 7, 6)]):
        pine(sc, f"Pine{i}", (x, y, 0), h)
    toadstool_house(sc, (-1.8, 1.6, 0))
    toadstool(sc, "MushA", (0.4, 2.6, 0), 0.4, 0.3, 9)
    s = star(sc, "Starlet", m["star"], 0.6, loc=(1.0, -0.2, 0.32), rot=(math.radians(-25), math.radians(15), 0))
    star_light(sc, (1.0, -0.7, 0.8), 80)
    # crater of scattered sparkles where it landed + a falling streak from the sky
    sparkle_trail(sc, "FallStreak", (7, 18, 12), (1.1, 0.0, 0.6), lift=2, n=40, seed=8, small=0.04, big=0.1)
    fairy(sc, (-0.4, -0.3, 1.2), turn=35, wand_up=False)
    fireflies(sc, 21, 30, ((-5, 5), (-1, 6), (0.3, 3.5)))
    camera(sc, (0.3, -6.2, 1.6), (0.2, 0.8, 1.0), lens=34)
    return sc


def page3():
    sc = new_scene("page3")
    m = M()
    night(sc, 31)
    ground(sc, 31, tufts=260, area=((-5, 5), (-2, 6)))
    pine(sc, "Pine0", (-4, 7, 0), 6)
    pine(sc, "Pine1", (4.5, 8, 0), 7)
    toadstool(sc, "MushA", (-1.6, 1.2, 0), 0.5, 0.4, 11)
    toadstool(sc, "MushB", (1.9, 1.6, 0), 0.35, 0.3, 12)
    s = star(sc, "Starlet", m["stardim"], 0.55, loc=(0.55, -0.1, 0.62), rot=(0, math.radians(8), math.radians(-25)))
    star_light(sc, (0.6, -0.6, 0.9), 35)
    fairy(sc, (-0.45, 0.0, 0.95), turn=30, wand_up=False)
    fireflies(sc, 31, 22, ((-3, 3), (-1, 4), (0.3, 2.5)))
    camera(sc, (0.15, -3.6, 1.05), (0.05, 0.0, 0.85), lens=45)
    return sc


def page4():
    sc = new_scene("page4")
    m = M()
    night(sc, 41)
    ground(sc, 41, tufts=200, area=((-10, 10), (-4, 4)))
    # pond
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=64, radius=1)
    _finish(sc, "Pond", bm, m["water"], loc=(0.5, 3.0, 0.02), scale=(5.5, 3.2, 1))
    rnd = random.Random(4)
    for i in range(7):
        a = rnd.uniform(0, 6.28)
        cone(sc, f"Lily{i}", m["lily"], 0.35, 0.35, 0.02, 24,
             loc=(0.5 + 4.2 * math.cos(a) * rnd.uniform(0.3, 1), 3 + 2.3 * math.sin(a) * rnd.uniform(0.3, 1), 0.04))
    for i in range(14):
        a = i / 14 * 6.28
        sphere(sc, f"Stone{i}", m["stone"], rnd.uniform(0.25, 0.45), 16, 8,
               loc=(0.5 + 5.6 * math.cos(a), 3 + 3.3 * math.sin(a), 0), scale=(1, 1, 0.5))
    pine(sc, "TallPine", (-2.6, 8, 0), 11, 1.2)
    pine(sc, "Pine1", (4.5, 9, 0), 7)
    pine(sc, "Pine2", (7.5, 7, 0), 6)
    fairy(sc, (0.6, 1.8, 2.6), turn=-60, wand_up=False, arms="hug")
    # in Fern's arms (her front faces roughly +X/-Y after the turn)
    hug = Vector((0.6, 1.8, 2.6)) + Matrix.Rotation(math.radians(-60), 3, "Z") @ Vector((0, -0.38, 0.02))
    star(sc, "Starlet", m["star"], 0.35, loc=hug, rot=(0, 0, math.radians(-40)))
    star_light(sc, hug + Vector((0, -0.5, 0.2)), 50)
    sparkle_trail(sc, "FlightTrail", (-4.5, 0.5, 1.2), hug + Vector((-0.5, 0.3, 0)), lift=1.0, n=34, seed=6, small=0.03, big=0.07)
    fireflies(sc, 41, 40, ((-6, 6), (0, 6), (0.3, 3)))
    camera(sc, (0.6, -5.5, 2.4), (0.4, 2.6, 2.3), lens=36)
    return sc


def page5():
    sc = new_scene("page5")
    m = M()
    night(sc, 51)
    ground(sc, 51, tufts=250)
    pine(sc, "Pine0", (-5, 6, 0), 6)
    pine(sc, "Pine1", (6, 9, 0), 7)
    toadstool_house(sc, (2.6, 3.0, 0))
    toadstool(sc, "MushA", (-1.8, 0.8, 0), 0.4, 0.32, 21)
    fairy(sc, (-0.6, 0.0, 1.1), turn=-15, arms="wand", wand_up=True)
    big = (2.4, 9, 7.2)
    star(sc, "HomeStar", m["star"], 1.0, loc=big, rot=(0, math.radians(10), 0))
    star_light(sc, (2.4, 7.5, 7.2), 400)
    sparkle_trail(sc, "SendTrail", (-0.2, -0.1, 1.85), (2.1, 8.5, 6.6), lift=2.5, n=60, seed=9, small=0.04, big=0.14)
    fireflies(sc, 51, 40, ((-5, 5), (-1, 6), (0.3, 3)))
    camera(sc, (0.2, -5.8, 1.0), (0.6, 2, 3.0), lens=28)
    return sc


def main():
    # start from an empty file; keep the default scene out of the way
    builders = [cover, page1, page2, page3, page4, page5]
    scenes = [b() for b in builders]
    for s in list(bpy.data.scenes):
        if s not in scenes:
            bpy.data.scenes.remove(s)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "storybook.blend"))
    for sc in scenes:
        if ONLY and sc.name not in ONLY.split(","):
            continue
        bpy.context.window_manager  # noqa
        bpy.ops.render.render(write_still=True, scene=sc.name)
        print("rendered", sc.render.filepath)


if __name__ == "__main__":
    main()
