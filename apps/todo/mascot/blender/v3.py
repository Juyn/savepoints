import bpy as b, math as m, random as r, os
from mathutils import Vector as V

b.ops.wm.read_factory_settings(use_empty=True)
s = b.context.scene
s.render.engine = "CYCLES"
s.cycles.samples = 5
s.cycles.max_bounces = 0
s.cycles.use_denoising = False
s.render.resolution_x = s.render.resolution_y = 320
s.render.resolution_percentage = 100
s.render.film_transparent = True
s.view_settings.view_transform = "Standard"
s.world = b.data.worlds.new("sky")
s.world.color = (0.57,) * 3
b.ops.object.light_add(type="SUN", rotation=(0.68, -0.55, 0))
sun = b.context.object
sun.data.energy = 2.6
sun.data.use_shadow = False
b.ops.object.camera_add(location=(0, -9, 0), rotation=(m.pi / 2, 0, 0))
s.camera = b.context.object
s.camera.data.type = "ORTHO"
s.camera.data.ortho_scale = 3.68


def mat(c):
    a = b.data.materials.new(c)
    a.use_nodes = True
    n = a.node_tree.nodes.get("Principled BSDF")
    n.inputs[0].default_value = tuple((x / 255) ** 2.2 for x in bytes.fromhex(c)) + (1,)
    n.inputs["Specular IOR Level"].default_value = 0
    n.inputs["Emission Color"].default_value = n.inputs[0].default_value
    n.inputs["Emission Strength"].default_value = 0.41
    return a


fur, ink, pink, white, gold, foot, leaf, tongue = map(
    mat, "53dacf 271c42 ff8994 ffffff ffb42e 28b2b6 98ec38 ff5268".split()
)


def empty(parent=None):
    o = b.data.objects.new("Pistache", None)
    s.collection.objects.link(o)
    o.parent = parent
    return o


body = empty()
face = empty(body)


def ball(p, d, c, parent=body, a=0):
    b.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=18, location=p)
    o = b.context.object
    o.parent = parent
    o.scale = d
    o.rotation_euler.y = a
    o.data.materials.append(c)
    for f in o.data.polygons:
        f.use_smooth = True
    return o


ball((0, 0, 0), (1, 0.87, 0.96), fur)
r.seed(3)
vs = []
fs = []
values = []
for i in range(29000):
    z = r.uniform(-1, 1)
    u = r.random() * 6.283
    h = m.sqrt(1 - z * z)
    v = V((h * m.cos(u), h * m.sin(u), z))
    p = V((v.x, 0.87 * v.y, 0.96 * z))
    mask = (
        min(1, max(0, (v.x**2 + 1.6 * (z + 0.05) ** 2 - 0.31) * 3.8)) if v.y < 0 else 1
    )
    if mask < 0.01:
        continue
    wave = m.sin(22 * u + 5 * z + 2 * m.sin(9 * z))
    length = mask * r.uniform(0.055, 0.15) * (1 + 0.24 * wave)
    t = v.cross(V((0, 0, 1))).normalized() * r.uniform(0.009, 0.021)
    w = v.cross(t)
    drift = (
        V((0.042 * m.sin(z * 16 + u * 5) + r.uniform(-0.028, 0.028), 0.015, -0.088))
        * mask
    )
    q = p + v * length + drift
    mid = p + v * length * 0.64 + drift * 0.33
    k = len(vs)
    vs.extend(
        [
            p + t,
            p + w,
            p - t,
            p - w,
            mid + t * 0.62,
            mid + w * 0.62,
            mid - t * 0.62,
            mid - w * 0.62,
            q,
        ]
    )
    light = 0.79 + r.random() * 0.32 + 0.09 * wave
    values.extend([light * 0.64] * 4 + [light] * 4 + [light * 1.35])
    for j in range(4):
        a = k + j
        c = k + (j + 1) % 4
        fs.extend([(a, c, c + 4, a + 4), (a + 4, c + 4, k + 8)])
me = b.data.meshes.new("Duvet")
me.from_pydata(vs, [], fs)
o = b.data.objects.new("Duvet", me)
s.collection.objects.link(o)
o.parent = body
me.materials.append(fur)
att = me.attributes.new("fluff", "FLOAT", "POINT")
att.data.foreach_set("value", values)
tree = fur.node_tree
new = tree.nodes.new
link = tree.links.new
tex = new("ShaderNodeTexCoord")
grad = new("ShaderNodeTexGradient")
grad.gradient_type = "LINEAR"
sep = new("ShaderNodeSeparateXYZ")
link(tex.outputs["Object"], sep.inputs[0])
dot = new("ShaderNodeVectorMath")
dot.operation = "DOT_PRODUCT"
dot.inputs[1].default_value = (-0.23, -0.33, 0.64)
link(tex.outputs["Object"], dot.inputs[0])
add = new("ShaderNodeMath")
add.operation = "ADD"
add.inputs[1].default_value = 0.4
link(dot.outputs[1], add.inputs[0])
ramp = new("ShaderNodeValToRGB")
link(add.outputs[0], ramp.inputs[0])
cr = ramp.color_ramp
cr.elements[0].color = (0.006, 0.29, 0.35, 1)
cr.elements[1].color = (0.32, 1, 0.84, 1)
cr.elements.new(0.62).color = (0.035, 0.74, 0.66, 1)
emit = new("ShaderNodeEmission")
link(ramp.outputs[0], emit.inputs[0])
link(emit.outputs[0], tree.nodes.get("Material Output").inputs[0])
roots = []
iris = mat("675289")
pupil = mat("190f2c")
strand = fur.copy()
me.materials[0] = strand
nodes = strand.node_tree.nodes
attr = nodes.new("ShaderNodeAttribute")
attr.attribute_name = "fluff"
strand.node_tree.links.new(
    attr.outputs["Fac"], next(x for x in nodes if x.type == "EMISSION").inputs[1]
)
for j in [-1, 1]:
    ball((j * 0.44, 0, -0.91), (0.25, 0.32, 0.151), foot)
    root = empty(body)
    roots.append(root)
    root.location = (0, 0, 0.96)
    ball((0, 0, 0.24), (0.145, 0.105, 0.308 if j == 1 else 0.25), leaf, root)
    ball((0, -0.095, 0.19), (0.018, 0.012, 0.16), mat("daff86"), root)
    ball((j * 0.60, -0.795, -0.14), (0.142, 0.046, 0.078), pink, face)
arms = [ball((j, 0, 0), (0.18, 0.19, 0.246), foot) for j in [-1, 1]]


def arc(x, z, width, height, parent):
    for i in range(-10, 11):
        t = i / 10
        ball((x + t * width, -0.947, z + height * t * t), (0.029,) * 3, ink, parent)


groups = []
for state in range(4):
    g = empty(face)
    groups.append(g)
    for j in [-1, 1]:
        x = 0.37 * j
        if state == 3:
            arc(x, 0.16, 0.137, -0.117, g)
        else:
            x += 0.062 * (state == 1)
            z = 0.062 + 0.084 * (state == 1) - 0.055 * (state == 0)
            ball((x, -0.849, z), (0.202, 0.112, 0.235), ink, g)
            ball((x, -0.905, z - 0.024), (0.173, 0.084, 0.197), iris, g)
            ball((x, -0.942, z + 0.023), (0.154, 0.069, 0.17), pupil, g)
            for dx, dz, D in [(-0.067, 0.094, 0.059), (0.077, -0.055, 0.028)]:
                ball((x + dx, -1.01, z + dz), (D,) * 3, white, g)
            if state < 2:
                ball(
                    (j * 0.38, -0.854, 0.357 + 0.093 * (state == 1)),
                    (0.11, 0.031, 0.028),
                    ink,
                    g,
                    j * 0.41 if state == 0 else 0.34,
                )
    if state == 0:
        arc(0, -0.155, 0.09, -0.048, g)
    if state == 1:
        ball((0.05, -0.91, -0.127), (0.056, 0.035, 0.064), ink, g)
    if state == 2:
        arc(0, -0.196, 0.13, 0.083, g)
    if state == 3:
        ball((0, -0.9, -0.167), (0.174, 0.06, 0.153), ink, g)
        ball((0, -0.96, -0.24), (0.109, 0.018, 0.058), tongue, g)
        for j in [-1, 1]:
            for a in [0, 1.57]:
                ball(
                    (j * 1.25, 0, 0.68 + j * 0.21),
                    (0.046, 0.05, 0.156 if a == 0 else 0.112),
                    gold,
                    g,
                    a,
                )


def key(o, f):
    for p in ["scale", "location", "rotation_euler"]:
        o.keyframe_insert(data_path=p, frame=f)


s.render.fps = 12
s.frame_end = 48
for i in range(48):
    f = i + 1
    k = i // 12
    t = i * m.pi / 6
    u = m.sin(t)
    jump = (1 - m.cos(t)) / 2
    for l, g in enumerate(groups):
        g.scale = (1 if l == k else 0,) * 3
        key(g, f)
    bnc = [0.018 * u, 0.027 * u, 0.075 * jump, 0.44 * jump][k]
    a = [0.013 * u, 0.02 * u, 0.04 * u, -0.07 * m.cos(t)][k]
    body.location.z = -0.42 + bnc + a
    body.scale = (1 - a * 0.57, 1, 1 + a)
    body.rotation_euler.y = [0.04 * u, -0.15 + 0.055 * u, 0.09 * u, 0.17 * u][k]
    key(body, f)
    face.location.z = [-0.135, 0.025, 0.01, 0.05][k]
    key(face, f)
    for j, root in zip([-1, 1], roots):
        root.rotation_euler.y = j * (
            [1.37, 1.04 + j * 0.36, 0.88, 0.98 - 0.39 * jump][k]
            + 0.107 * m.sin(t - 0.65 * j)
        )
        key(root, f)
    for j, o in zip([-1, 1], arms):
        o.location = (
            j * (0.31 if k == 1 and j == 1 else 0.979),
            -1.08 if k == 1 and j == 1 else -0.29,
            [-0.39, -0.32, -0.17 + 0.12 * u, 0.19 + 0.29 * jump][k],
        )
        o.rotation_euler.y = j * [-0.36, -0.58, 1.25, 0.84 + 0.24 * u][k]
        key(o, f)
    if i % 12 == 0:
        s.timeline_markers.new(
            ["Petit blues", "Reflexion", "Sourire", "Victoire"][k], frame=f
        )
from pathlib import Path

out = Path(__file__).resolve().parent / "build"
out.mkdir(exist_ok=True)
s.render.filepath = "//frames/frame-"
s.frame_set(1)
b.context.preferences.filepaths.save_version = 0
b.ops.wm.save_as_mainfile(filepath=str(out / "Pistache-v3.blend"), compress=True)
