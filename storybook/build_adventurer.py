"""Rowan, an original young adventurer in the storybook style.

  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
      --python storybook/build_adventurer.py

Saves storybook/adventurer.blend and renders storybook/character/rowan_*.png.
"""
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_storybook as sb  # noqa: E402

HERE = sb.HERE
OUT = os.path.join(HERE, "character")
os.makedirs(OUT, exist_ok=True)
SAMPLES = int(os.environ.get("SAMPLES", "96"))


# ---------------------------------------------------------------- materials with a little surface texture
def tmat(name, color, rough=0.7, bump=0.0, scale=40.0, metal=0.0, sheen=0.0):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if "Sheen Weight" in b.inputs and sheen:
        b.inputs["Sheen Weight"].default_value = sheen
    if bump:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = scale
        nz.inputs["Detail"].default_value = 6
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def skin_mat():
    m = tmat("R_Skin", (0.78, 0.47, 0.35), 0.5, bump=0.05, scale=120)
    b = m.node_tree.nodes.get("Principled BSDF")
    if False:
        b.inputs["Subsurface Weight"].default_value = 0.25
        b.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
        b.inputs["Subsurface Scale"].default_value = 0.05
    return m


def hair_mat():
    """Auburn hair with fine combed-back strands (wave texture bump)."""
    m = tmat("R_Hair", (0.36, 0.11, 0.04), 0.4)
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "X"
    wv.inputs["Scale"].default_value = 45
    wv.inputs["Distortion"].default_value = 4
    wv.inputs["Detail"].default_value = 3
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.5
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    nt.links.new(wv.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def R():
    return dict(
        skin=skin_mat(),
        hair=hair_mat(),
        brow=tmat("R_Brow", (0.25, 0.09, 0.04), 0.6),
        eye=tmat("R_Eye", (0.12, 0.06, 0.03), 0.15),
        white=tmat("R_EyeWhite", (0.95, 0.95, 0.93), 0.2),
        lip=tmat("R_Lip", (0.75, 0.42, 0.38), 0.45),
        wool=tmat("R_Wool", (0.17, 0.27, 0.45), 0.95, bump=0.35, scale=70, sheen=0.0),
        shirt=tmat("R_Shirt", (0.30, 0.31, 0.24), 0.85, bump=0.1, scale=60),
        scarf=tmat("R_Scarf", (0.07, 0.19, 0.13), 0.7, bump=0.15, scale=50, sheen=0.0),
        leather=tmat("R_Leather", (0.32, 0.19, 0.10), 0.55, bump=0.25, scale=25),
        patch=tmat("R_Patch", (0.50, 0.38, 0.26), 0.6, bump=0.3, scale=30),
        dark=tmat("R_DarkLeather", (0.13, 0.07, 0.04), 0.5, bump=0.2, scale=25),
        pants=tmat("R_Pants", (0.24, 0.20, 0.15), 0.9, bump=0.15, scale=50),
        brass=tmat("R_Brass", (0.72, 0.56, 0.30), 0.3, metal=1.0),
        steel=tmat("R_Steel", (0.7, 0.7, 0.72), 0.25, metal=1.0),
        stitch=tmat("R_Stitch", (0.85, 0.75, 0.5), 0.7),
    )


# ---------------------------------------------------------------- helpers
def vest(sc, name, material, parent, z0=0.72, z1=1.16, r0=0.205, r1=0.245, ys=0.78, gap=0.075):
    """Open-fronted vest: a tapered tube with the front opening cut away."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=48, radius1=r0, radius2=r1, depth=z1 - z0)
    bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-4],
                              cuts=6, use_grid_fill=False)
    kill = []
    for f in bm.faces:
        c = f.calc_center_median()
        t = (c.z + (z1 - z0) / 2) / (z1 - z0)  # 0 bottom .. 1 top
        if c.y < 0 and abs(c.x) < gap + 0.07 * t:  # V that widens towards the collar
            kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.012)
    ob = sb._finish(sc, name, bm, material, parent=parent, loc=(0, 0, (z0 + z1) / 2), scale=(1, ys, 1))
    return ob


def tube(sc, name, material, pts, r, parent, seg=16):
    """Chain of rods with ball joints through pts."""
    for i in range(len(pts) - 1):
        sb.rod(sc, f"{name}{i}", material, pts[i], pts[i + 1], r, parent=parent, seg=seg)
    for i, p in enumerate(pts[1:-1]):
        sb.sphere(sc, f"{name}_j{i}", material, r, 16, 8, loc=p, parent=parent)


# ---------------------------------------------------------------- the character
def rowan(sc, loc=(0, 0, 0), turn=0.0):
    m = R()
    root = bpy.data.objects.new("Rowan", None)
    sc.collection.objects.link(root)
    root.location = loc
    root.rotation_euler = (0, 0, math.radians(turn))
    P = dict(parent=root)
    S, C, rod = sb.sphere, sb.cone, sb.rod

    # legs & boots
    for s in (-1, 1):
        tube(sc, "R_leg", m["pants"], [(s * 0.09, 0, 0.76), (s * 0.1, -0.01, 0.44), (s * 0.1, 0.0, 0.2)], 0.068, root)
        C(sc, "R_bootshaft", m["dark"], 0.078, 0.082, 0.26, 24, loc=(s * 0.1, 0, 0.16), **P)
        C(sc, "R_bootcuff", m["leather"], 0.088, 0.09, 0.04, 24, loc=(s * 0.1, 0, 0.29), **P)
        S(sc, "R_boot", m["dark"], 0.085, 24, 12, loc=(s * 0.1, -0.05, 0.05), scale=(1, 1.55, 0.7), **P)
    # torso: sweater, belt, vest
    C(sc, "R_hips", m["pants"], 0.19, 0.2, 0.14, 32, loc=(0, 0, 0.74), scale=(1, 0.78, 1), **P)
    C(sc, "R_sweater", m["wool"], 0.195, 0.235, 0.44, 32, loc=(0, 0, 0.96), scale=(1, 0.76, 1), **P)
    S(sc, "R_shoulders", m["wool"], 0.235, 32, 16, loc=(0, 0, 1.15), scale=(1.12, 0.74, 0.45), **P)
    vest(sc, "R_vest", m["leather"], root)
    for s in (-1, 1):  # shoulder yoke of the vest
        S(sc, "R_vestyoke", m["leather"], 0.13, 24, 12, loc=(s * 0.17, 0.02, 1.17), rot=(0, s * 0.35, 0),
          scale=(1.05, 1.2, 0.35), **P)
    S(sc, "R_pauldron", m["dark"], 0.15, 32, 16, loc=(0.27, 0.0, 1.16), rot=(0, 0.55, 0), scale=(1, 1.05, 0.42), **P)
    S(sc, "R_pauldron_rivet", m["brass"], 0.018, 12, 8, loc=(0.33, -0.12, 1.17), **P)
    # patches & stitches on the vest front
    for i, (x, z, w, h, r) in enumerate([(0.13, 0.86, 0.09, 0.11, 0.2), (-0.15, 0.95, 0.07, 0.08, -0.3)]):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1)
        sb._finish(sc, f"R_patch{i}", bm, m["patch"], smooth=False, parent=root,
                   loc=(x, -0.78 * math.sqrt(0.226 ** 2 - x * x) - 0.004, z), rot=(0, r, -x * 2.2), scale=(w, 0.008, h))
        for k in range(5):
            a = k / 5 * 6.28
            yy = -0.78 * math.sqrt(0.226 ** 2 - x * x) - 0.009
            rod(sc, "R_stitch", m["stitch"], (x + math.cos(a) * w * 0.4, yy, z + math.sin(a) * h * 0.4),
                (x + math.cos(a) * w * 0.6, yy, z + math.sin(a) * h * 0.6), 0.004, parent=root, seg=6)
    # belt with buckle
    C(sc, "R_belt", m["dark"], 0.205, 0.205, 0.055, 32, loc=(0, 0, 0.75), scale=(1, 0.8, 1), **P)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    sb._finish(sc, "R_buckle", bm, m["brass"], smooth=False, parent=root, loc=(0, -0.166, 0.75), scale=(0.06, 0.012, 0.05))
    # baldric: strap from left shoulder across to right hip, with a buckle
    rod(sc, "R_strap", m["dark"], (0.17, -0.11, 1.2), (-0.17, -0.155, 0.8), 0.018, parent=root)
    rod(sc, "R_strapback", m["dark"], (0.17, 0.11, 1.2), (-0.17, 0.155, 0.8), 0.018, parent=root)
    S(sc, "R_strapbuckle", m["brass"], 0.022, 12, 8, loc=(0.09, -0.16, 1.1), scale=(1, 0.5, 1.2), **P)
    # neck, collar, neckerchief
    C(sc, "R_neck", m["skin"], 0.062, 0.058, 0.16, 24, loc=(0, 0, 1.26), **P)
    for s in (-1, 1):
        S(sc, "R_collar", m["shirt"], 0.055, 16, 8, loc=(s * 0.055, -0.07, 1.215), rot=(0.6, 0, s * 0.6),
          scale=(1.0, 0.3, 0.7), **P)
    C(sc, "R_scarfwrap", m["scarf"], 0.075, 0.07, 0.05, 24, loc=(0, 0, 1.26), **P)
    S(sc, "R_scarfknot", m["scarf"], 0.035, 16, 8, loc=(0, -0.08, 1.23), scale=(1.2, 0.8, 1), **P)
    C(sc, "R_scarftail", m["scarf"], 0.07, 0.0, 0.2, 3, loc=(0, -0.155, 1.12), rot=(math.radians(180) + 0.12, 0, 0),
      scale=(1, 0.25, 1), smooth=False, **P)
    # arms in sweater sleeves, leather bracers, hands
    for s in (-1, 1):
        sh, el, wr = (s * 0.25, 0, 1.13), (s * 0.31, -0.01, 0.9), (s * 0.325, -0.04, 0.69)
        tube(sc, "R_arm", m["wool"], [sh, el, wr], 0.062, root)
        rod(sc, "R_bracer", m["leather"], (s * 0.317, -0.025, 0.8), (s * 0.325, -0.04, 0.7), 0.068, parent=root)
        S(sc, "R_hand", m["skin"], 0.055, 16, 8, loc=(s * 0.33, -0.05, 0.635), scale=(0.8, 0.9, 1.1), **P)
    # head
    H = Vector((0, 0, 1.45))
    S(sc, "R_head", m["skin"], 0.2, 48, 24, loc=H, scale=(0.88, 0.95, 1.08), **P)
    for s in (-1, 1):
        S(sc, "R_ear", m["skin"], 0.04, 16, 8, loc=H + Vector((s * 0.178, 0.01, 0.0)), scale=(0.4, 0.8, 1.1), **P)
        S(sc, "R_iris", m["eye"], 0.025, 24, 12, loc=H + Vector((s * 0.066, -0.168, 0.0)), scale=(0.9, 0.5, 1.15), **P)
        S(sc, "R_glint", m["white"], 0.007, 12, 8, loc=H + Vector((s * 0.066 + 0.008, -0.181, 0.012)), **P)
        S(sc, "R_brow", m["brow"], 0.038, 16, 8, loc=H + Vector((s * 0.07, -0.168, 0.058)), rot=(0, s * 0.15, 0),
          scale=(1.45, 0.3, 0.17), **P)
        S(sc, "R_cheek", m["lip"], 0.026, 16, 8, loc=H + Vector((s * 0.098, -0.148, -0.04)), scale=(1.2, 0.3, 0.6), **P)
    S(sc, "R_nose", m["skin"], 0.019, 16, 8, loc=H + Vector((0, -0.185, -0.03)), scale=(0.8, 1.0, 1.25), **P)
    smile = [H + Vector((x, -0.185 + abs(x) * 0.6, -0.095 + 20 * x * x)) for x in (-0.032, -0.016, 0.0, 0.016, 0.032)]
    for i in range(4):
        sb.rod(sc, "R_mouth", m["lip"], smile[i], smile[i + 1], 0.0045, parent=root, seg=8)
    # hair: swept-back cap, bun, loose strands framing the face
    hp = H + Vector((0, 0.03, 0.07))
    S(sc, "R_haircap", m["hair"], 0.205, 48, 24, loc=hp, scale=(0.95, 1.0, 1.0), **P)
    S(sc, "R_hairback", m["hair"], 0.17, 32, 16, loc=H + Vector((0, 0.06, -0.02)), scale=(0.95, 0.8, 1.0), **P)
    S(sc, "R_bun", m["hair"], 0.085, 32, 16, loc=H + Vector((0, 0.2, 0.05)), scale=(1.1, 0.9, 1), **P)
    sb.rod(sc, "R_buntie", m["dark"], H + Vector((0, 0.13, 0.05)), H + Vector((0, 0.15, 0.05)), 0.05, parent=root)
    rnd = random.Random(3)
    for s in (-1, 1):
        for k in range(1):
            top = H + Vector((s * (0.13 + 0.015 * k), -0.11 + 0.035 * k, 0.11))
            mid = H + Vector((s * (0.15 + 0.012 * k), -0.12 + 0.035 * k, -0.01))
            bot = H + Vector((s * (0.135 + 0.015 * k + rnd.uniform(-0.01, 0.01)), -0.11 + 0.035 * k, -0.13 + 0.03 * k))
            sb.rod(sc, "R_strand", m["hair"], top, mid, 0.007, 0.006, parent=root, seg=8)
            sb.rod(sc, "R_strand", m["hair"], mid, bot, 0.006, 0.0015, parent=root, seg=8)
            S(sc, "R_strandj", m["hair"], 0.007, 8, 6, loc=mid, **P)
    # sword on the back: scabbard from right hip up, hilt over the right shoulder (viewer's left)
    a, b = Vector((0.24, 0.22, 0.55)), Vector((-0.27, 0.22, 1.25))
    d = (b - a).normalized()
    sb.rod(sc, "R_scabbard", m["leather"], a, b, 0.038, 0.042, parent=root)
    sb.rod(sc, "R_chape", m["brass"], a - d * 0.03, a + d * 0.06, 0.04, parent=root)
    sb.rod(sc, "R_throat", m["brass"], b - d * 0.05, b, 0.046, parent=root)
    perp = d.cross(Vector((0, 1, 0))).normalized()
    g = b + d * 0.015
    sb.rod(sc, "R_guard", m["brass"], g - perp * 0.1, g + perp * 0.1, 0.016, parent=root)
    for s in (-1, 1):
        S(sc, "R_guardend", m["brass"], 0.024, 12, 8, loc=g + perp * 0.1 * s, **P)
    grip_end = b + d * 0.24
    sb.rod(sc, "R_grip", m["dark"], g, grip_end, 0.024, parent=root)
    for k in range(5):
        p = g + d * (0.03 + k * 0.045)
        sb.rod(sc, "R_wrap", m["leather"], p - d * 0.006, p + d * 0.006, 0.027, parent=root, seg=12)
    S(sc, "R_pommel", m["brass"], 0.045, 24, 12, loc=grip_end + d * 0.035, scale=(1, 1, 1), **P)
    return root


# ---------------------------------------------------------------- daytime glade
def day_world(sc):
    nt = sc.world.node_tree
    ramp = [n for n in nt.nodes if n.type == "VALTORGB"][0]
    ramp.color_ramp.elements[0].color = (0.85, 0.9, 0.85, 1)
    ramp.color_ramp.elements[1].color = (0.25, 0.48, 0.85, 1)
    ramp.color_ramp.elements[1].position = 0.9
    nt.nodes.get("Background").inputs["Strength"].default_value = 0.9


def glade(sc, seed=1):
    m = sb.M()
    m["grass"].node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.12, 0.3, 0.08, 1)
    rnd = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=150)
    sb._finish(sc, "Meadow", bm, sb.mat("DayGrass", (0.16, 0.36, 0.09), 0.9))
    leaf = sb.mat("Leaf", (0.13, 0.33, 0.08), 0.8)
    leaf2 = sb.mat("Leaf2", (0.22, 0.42, 0.1), 0.8)
    bark = sb.mat("DayBark", (0.22, 0.14, 0.08), 0.9)
    for i, (x, y, h) in enumerate([(-4, 6, 4), (3.5, 8, 5), (-1.5, 11, 4.5), (6, 4, 3.5), (-7, 9, 5)]):
        sb.cone(sc, f"Trunk{i}", bark, 0.22, 0.15, h, 12, loc=(x, y, h / 2))
        for k in range(6):
            o = Vector((rnd.uniform(-1, 1), rnd.uniform(-0.8, 0.8), rnd.uniform(-0.5, 0.8)))
            sb.sphere(sc, f"Crown{i}_{k}", leaf if k % 2 else leaf2, rnd.uniform(1.0, 1.6), 24, 12,
                      loc=Vector((x, y, h)) + o)
    items = []
    tuft = sb.mat("DayTuft", (0.2, 0.45, 0.1), 0.8)
    for _ in range(500):
        x, y = rnd.uniform(-5, 5), rnd.uniform(-2, 6)
        for _k in range(3):
            mt = Matrix.Translation((x + rnd.uniform(-0.05, 0.05), y + rnd.uniform(-0.05, 0.05), 0.08)) @ \
                Matrix.Rotation(rnd.uniform(-0.4, 0.4), 4, "X") @ Matrix.Rotation(rnd.uniform(-0.4, 0.4), 4, "Y")
            items.append(("cone", mt, rnd.uniform(0.015, 0.028)))
    sb.merged(sc, "DayTufts", tuft, items, smooth=False)
    fl = [("ico", Matrix.Translation((rnd.uniform(-5, 5), rnd.uniform(-2, 6), 0.07)), 0.035) for _ in range(60)]
    sb.merged(sc, "DayFlowers", sb.mat("Daisy", (0.95, 0.93, 0.8), 0.6), fl)
    sb.light(sc, "Sun", "SUN", (0, 0, 10), 2.6, (1.0, 0.93, 0.8), rot=(math.radians(50), 0, math.radians(-35)))
    sb.light(sc, "SkyFill", "AREA", (0, -6, 3), 70, (0.75, 0.85, 1.0), rot=(math.radians(70), 0, 0), size=6)
    sb.light(sc, "Rim", "AREA", (1.5, 3, 2.5), 120, (1.0, 0.9, 0.75), rot=(math.radians(-60), 0, math.radians(180)), size=2)


def shot(name, cam, target, lens, turn=-12):
    sc = sb.new_scene(name)
    sc.eevee.taa_render_samples = SAMPLES
    sc.render.filepath = os.path.join(OUT, name + ".png")
    for o in list(sc.collection.objects):
        pass
    day_world(sc)
    sc.view_settings.look = "AgX - Punchy"
    sc.view_settings.exposure = -0.5
    glade(sc)
    rowan(sc, turn=turn)
    sb.camera(sc, cam, target, lens)
    try:
        sc.compositing_node_group.nodes["Glare"].inputs["Strength"].default_value = 0.25
    except Exception:
        pass
    return sc


def main():
    scenes = [
        shot("rowan_full", (0.9, -3.6, 1.0), (0.05, 0, 0.88), 38),
        shot("rowan_portrait", (0.35, -1.45, 1.5), (0.0, 0, 1.42), 60),
        shot("rowan_back", (-1.6, 3.0, 1.2), (0, 0, 0.95), 40),
    ]
    for s in list(bpy.data.scenes):
        if s not in scenes:
            bpy.data.scenes.remove(s)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "adventurer.blend"))
    only = os.environ.get("ONLY")
    for sc in scenes:
        if only and sc.name not in only.split(","):
            continue
        bpy.ops.render.render(write_still=True, scene=sc.name)
        print("rendered", sc.render.filepath)


if __name__ == "__main__":
    main()
