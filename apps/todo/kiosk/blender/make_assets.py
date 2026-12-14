"""Builds Pompon's baked assets with Blender, headless.

    blender -b -P apps/todo/kiosk/blender/make_assets.py -- [teeth] [fur]

Writes into apps/todo/kiosk/assets/:
  - teeth.png  1024x192, transparent: the upper row of teeth with gums, rendered in 3D (Cycles).
               drawMouth() slices it along the top lip, so it follows the smile.
  - fur.png    512x512, tileable, data (not colour):
               R = distance to the nearest strand centre (0 at the centre, 1 at the cell edge)
               G = strand length, clumped: neighbouring strands share a length, so the fur forms tufts
               B = per-strand random, for colour variation
               A = 1
               The fur shader samples it in triplanar projection instead of hashing a 3D grid.
Deterministic: same Blender version, same pixels.
"""
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "assets"))
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
WANT = set(args) or {"teeth", "fur"}


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.seed = 7
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.resolution_percentage = 100
    return scene


def ortho_camera(scene, scale, location=(0, -10, 0)):
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = scale
    cam = bpy.data.objects.new("cam", cam_data)
    cam.location = location
    cam.rotation_euler = (math.pi / 2, 0, 0)  # looks along +Y
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam


def principled(name, color, rough=0.4, sss=0.0, sss_radius=(0.3, 0.15, 0.1), coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = sss_radius
        b.inputs["Subsurface Scale"].default_value = 0.08
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.15
    return m


def smooth(obj, levels=2):
    for p in obj.data.polygons:
        p.use_smooth = True
    mod = obj.modifiers.new("subd", "SUBSURF")
    mod.levels = mod.render_levels = levels


# ---------------------------------------------------------------- teeth
def make_teeth():
    scene = reset()
    scene.render.resolution_x, scene.render.resolution_y = 1024, 192
    scene.cycles.samples = 96
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    ortho_camera(scene, 8.0, location=(0, -10, 0.2))  # 8 units wide, 1.5 high

    enamel = principled("enamel", (0.97, 0.95, 0.88), rough=0.28, sss=0.35, sss_radius=(0.9, 0.7, 0.5), coat=0.6)
    gum = principled("gum", (0.80, 0.30, 0.45), rough=0.45, sss=0.5, sss_radius=(1.0, 0.25, 0.2))

    # 8 rounded teeth along a gentle arc: the middle ones a bit bigger, two soft canines.
    n = 8
    span = 6.6
    heights = [0.80, 1.18, 0.92, 1.00, 1.02, 0.90, 1.20, 0.78]   # 1 and 6: canines
    widths = [0.66, 0.74, 0.80, 0.86, 0.86, 0.78, 0.74, 0.64]
    jitter = [0.02, -0.03, 0.01, 0.0, -0.01, 0.02, -0.02, 0.01]
    top = 0.80                       # gum line (z): a thin band of gum at the top of the image
    for i in range(n):
        u = (i + 0.5) / n - 0.5
        x = u * span
        y = (u * u) * 2.2            # arc: outer teeth further away
        h, w = heights[i], widths[i]
        canine = i in (1, 6)
        if canine:
            bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=w * 0.5, radius2=0.16, depth=h,
                                            location=(x, y, top - h * 0.5 + 0.05))
            obj = bpy.context.object
            obj.rotation_euler = (math.pi, 0, 0)  # tip down
            obj.scale = (1.0, 0.62, 1.0)
            smooth(obj, 2)
            bev = obj.modifiers.new("bev", "BEVEL")
            bev.width, bev.segments = 0.08, 4
            obj.modifiers.move(1, 0)
        else:
            bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, top - h * 0.5 + 0.08))
            obj = bpy.context.object
            obj.scale = (w * 0.9, 0.42, h + 0.16)
            bpy.ops.object.transform_apply(scale=True)
            bev = obj.modifiers.new("bev", "BEVEL")
            bev.width, bev.segments, bev.limit_method = 0.2, 5, "NONE"
            smooth(obj, 2)
        obj.rotation_euler[2] = -u * 0.5 + jitter[i]
        obj.rotation_euler[1] += jitter[i] * 2.0
        obj.data.materials.append(enamel)

    # gum: a long squashed capsule along the top, following the arc
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.5, depth=span + 0.9, location=(0, 0.3, top + 0.12))
    g = bpy.context.object
    g.rotation_euler = (0, math.pi / 2, 0)
    g.scale = (0.32, 0.9, 1.0)
    bpy.ops.object.transform_apply(rotation=True, scale=True)
    curve = g.modifiers.new("arc", "SIMPLE_DEFORM")
    curve.deform_method, curve.angle, curve.deform_axis = "BEND", math.radians(-55), "Z"
    bev = g.modifiers.new("bev", "BEVEL")
    bev.width, bev.segments = 0.12, 6
    smooth(g, 1)
    g.data.materials.append(gum)

    # light: big soft key from the top front, a cool fill, a warm rim
    def area(name, loc, rot, energy, size, color=(1, 1, 1)):
        d = bpy.data.lights.new(name, "AREA")
        d.energy, d.size, d.color = energy, size, color
        o = bpy.data.objects.new(name, d)
        o.location, o.rotation_euler = loc, rot
        scene.collection.objects.link(o)
    area("key", (-2, -6, 4), (math.radians(55), 0, math.radians(-20)), 1300, 6)
    area("fill", (4, -6, -1), (math.radians(95), 0, math.radians(30)), 250, 6, (0.85, 0.9, 1.0))
    area("rim", (0, 4, 3), (math.radians(-60), 0, 0), 300, 4, (1.0, 0.9, 0.85))
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.5, 0.65, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
    scene.world = world

    scene.render.filepath = os.path.join(OUT, "teeth.png")
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------- fur strand map
def make_fur(size=512, cells=44, clump_cells=7, seed=11):
    """Exact, tileable strand map, computed with numpy in Blender's Python and saved through Blender."""
    import numpy as np
    rng = np.random.default_rng(seed)

    def jittered(n, jitter):
        g = (np.stack(np.meshgrid(np.arange(n), np.arange(n), indexing="ij"), -1) + 0.5
             + (rng.random((n, n, 2)) - 0.5) * jitter)
        return g / n                                      # points in [0,1)^2, one per cell

    def nearest(points, n, px):
        """For each pixel: distance (in cell units) to the nearest point and its cell index, with wrap."""
        ci = np.floor(px * n).astype(int)                 # pixel's cell
        best = np.full(px.shape[:2], 9.0)
        idx = np.zeros(px.shape[:2] + (2,), int)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                c = (ci + (dx, dy)) % n
                p = points[c[..., 0], c[..., 1]]
                d = px - p
                d -= np.round(d)                          # wrap around: the map tiles
                dist = np.hypot(d[..., 0], d[..., 1]) * n
                closer = dist < best
                best = np.where(closer, dist, best)
                idx = np.where(closer[..., None], c, idx)
        return best, idx

    u = (np.arange(size) + 0.5) / size
    px = np.stack(np.meshgrid(u, u, indexing="ij"), -1)

    strands = jittered(cells, 0.9)
    s_rand = rng.random((cells, cells, 2))               # per strand: tint, own length
    clumps = jittered(clump_cells, 1.0)
    k_len = 0.62 + 0.38 * rng.random((clump_cells, clump_cells))

    dist, sidx = nearest(strands, cells, px)
    # the strand's clump: the clump nearest to the strand's root, not to the pixel, so a strand is never split
    roots = strands[sidx[..., 0], sidx[..., 1]]
    kdist, kidx = nearest(clumps, clump_cells, roots)
    own = s_rand[sidx[..., 0], sidx[..., 1]]
    edge = np.clip(kdist / 0.75, 0, 1)                    # 0 at the clump centre, 1 at its border
    length = k_len[kidx[..., 0], kidx[..., 1]] * (0.8 + 0.2 * own[..., 1]) * (1.0 - 0.3 * edge ** 2)

    r = np.clip(dist / 0.7, 0, 1)                         # ~1 at the cell edge
    img = np.stack([r, np.clip(length, 0, 1), own[..., 0], np.ones_like(r)], -1)

    im = bpy.data.images.new("fur", size, size, alpha=True, float_buffer=False)
    im.colorspace_settings.name = "Non-Color"
    # Blender images are stored bottom row first; the map tiles, so orientation only matters for consistency
    im.pixels.foreach_set(img.transpose(1, 0, 2).astype(np.float32).ravel())
    im.filepath_raw = os.path.join(OUT, "fur.png")
    im.file_format = "PNG"
    im.save()


os.makedirs(OUT, exist_ok=True)
if "teeth" in WANT:
    make_teeth()
if "fur" in WANT:
    reset()
    make_fur()
print("assets written to", OUT)
