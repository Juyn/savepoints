"""Pompon, reference render in Blender (Cycles, particle hair).

    blender -b --factory-startup --python pompon.py -- --mood joy --out /tmp/pompon.png [--size 900] [--samples 64] [--hue 270]

Z is up, the creature faces -Y (towards the camera). Built only from primitives so it stays editable.
"""
import bpy, bmesh, math, sys, argparse, colorsys
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument('--mood', default='joy', choices=['neutral', 'joy', 'sad'])
ap.add_argument('--out', default='/tmp/pompon.png')
ap.add_argument('--size', type=int, default=900)
ap.add_argument('--samples', type=int, default=64)
ap.add_argument('--hue', type=float, default=270)
ap.add_argument('--density', type=float, default=1.0, help='hair count multiplier (preview < 1)')
args = ap.parse_args(argv)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
BODY = Vector((1.0, 0.94, 1.1))          # body ellipsoid radii (x, depth, height)
EYES = [Vector((s * 0.36, 0, 0.28)) for s in (-1, 1)]


def hsl(h, s, l):
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360, l, s)
    # sRGB -> linear
    lin = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (lin(r), lin(g), lin(b), 1)


FUR_ROOT = hsl(args.hue, 0.70, 0.28)
FUR_TIP = hsl(args.hue + 8, 0.85, 0.60)
SKIN = hsl(args.hue, 0.55, 0.36)
HORN = hsl(args.hue - 10, 0.45, 0.42)


def surface(x, z, inset=0.0):
    """Point on the front of the body ellipsoid at (x, z), pushed in by `inset`."""
    t = 1 - (x / BODY.x) ** 2 - (z / BODY.z) ** 2
    y = -BODY.y * math.sqrt(max(t, 0.0))
    p = Vector((x, y, z))
    n = Vector((x / BODY.x ** 2, y / BODY.y ** 2, z / BODY.z ** 2)).normalized()
    return p - n * inset, n


def mat_principled(name, color, rough=0.5, coat=0.0, sss=0.0, emission=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = color
    b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = coat
    if sss:
        b.inputs['Subsurface Weight'].default_value = sss
        b.inputs['Subsurface Radius'].default_value = (0.05, 0.03, 0.02)
    return m


def mat_hair(name, root, tip):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    hair = nt.nodes.new('ShaderNodeBsdfHairPrincipled')
    hair.parametrization = 'COLOR'
    hair.inputs['Roughness'].default_value = 0.42
    hair.inputs['Radial Roughness'].default_value = 0.6
    hair.inputs['Coat'].default_value = 0.15
    info = nt.nodes.new('ShaderNodeHairInfo')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = root
    ramp.color_ramp.elements[1].color = tip
    ramp.color_ramp.elements[0].position = 0.1
    # a little per-strand variation
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
    mix.inputs['Factor'].default_value = 0.25
    vary = nt.nodes.new('ShaderNodeValToRGB')
    vary.color_ramp.elements[0].color = (0.75, 0.75, 0.8, 1)
    nt.links.new(info.outputs['Intercept'], ramp.inputs['Fac'])
    nt.links.new(info.outputs['Random'], vary.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], mix.inputs['A'])
    nt.links.new(vary.outputs['Color'], mix.inputs['B'])
    nt.links.new(mix.outputs['Result'], hair.inputs['Color'])
    nt.links.new(hair.outputs['BSDF'], out.inputs['Surface'])
    return m


skin = mat_principled('skin', SKIN, 0.7)
fur = mat_hair('fur', FUR_ROOT, FUR_TIP)


def add_fur(obj, count, length, weights=None, children=40, clump=0.35, kink=0.0):
    obj.data.materials.append(skin)
    obj.data.materials.append(fur)
    if weights is not None:
        vg = obj.vertex_groups.new(name='fur')
        for i, w in enumerate(weights):
            vg.add([i], w, 'REPLACE')
    mod = obj.modifiers.new('fur', 'PARTICLE_SYSTEM')
    ps = obj.particle_systems[0]
    s = ps.settings
    s.type = 'HAIR'
    s.count = int(count * args.density)
    s.hair_step = 6
    s.render_step = 5
    s.display_step = 3
    s.use_advanced_hair = True
    s.normal_factor = 1.0
    s.factor_random = 0.03
    s.tangent_factor = 0.0
    s.object_align_factor = (0, 0, 0)
    s.child_type = 'INTERPOLATED'
    s.child_percent = 4
    s.rendered_child_count = children
    s.child_length = 0.85
    s.child_length_threshold = 0.3
    s.clump_factor = clump
    s.clump_shape = -0.3
    s.roughness_1 = 0.015
    s.roughness_endpoint = 0.04
    s.roughness_2 = 0.06
    s.roughness_2_size = 1.0
    s.roughness_2_threshold = 0.6
    if kink:
        s.kink = 'CURL'; s.kink_amplitude = kink; s.kink_frequency = 2
    s.material_slot = 'fur'
    s.root_radius = 1.0
    s.tip_radius = 0.0
    s.radius_scale = 0.006
    s.use_close_tip = True
    s.hair_length = length          # set last: other settings reset it
    if weights is not None:
        ps.vertex_group_density = 'fur'
        ps.vertex_group_length = 'fur'
    return ps


def smooth(o, levels=2):
    m = o.modifiers.new('sub', 'SUBSURF'); m.levels = levels; m.render_levels = levels
    for p in o.data.polygons:
        p.use_smooth = True


def ellipsoid(name, loc, scale, segments=96, rings=64):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


# ---------------------------------------------------------------- expression
MOODS = {
    #           mouth width, smile curve, opening, teeth, lower lid, brow tilt, brow height
    'neutral': dict(w=0.30, curve=0.06, open=0.03, teeth=False, lower=0.0, brow=0.0, browz=0.0),
    'joy':     dict(w=0.50, curve=0.14, open=0.30, teeth=True, lower=0.45, brow=0.0, browz=0.06),
    'sad':     dict(w=0.30, curve=-0.10, open=0.05, teeth=False, lower=0.0, brow=0.6, browz=-0.02),
}
E = MOODS[args.mood]
MOUTH_Z = -0.22


def top_lip(u):        # u in [-1, 1]; corners rise when smiling
    return MOUTH_Z + E['curve'] * u * u * 0.9 + (0.02 if E['curve'] > 0 else -E['curve'] * (1 - u * u) * 0.6)


def bottom_lip(u):
    return top_lip(u) - E['open'] * (1 - u * u) ** 0.8 - 0.012


# ---------------------------------------------------------------- body + fur mask
body = ellipsoid('body', (0, 0, 0), BODY, 160, 110)
weights = []
for v in body.data.vertices:
    p = v.co
    w = 1.0
    if p.y < 0:
        for e in EYES:      # clear around the eyes
            d = math.hypot(p.x - e.x, p.z - e.z)
            w = min(w, max(0.0, min(1.0, (d - 0.26) / 0.12)))
        u = p.x / max(E['w'], 0.05)       # and around the mouth
        if abs(u) <= 1.25:
            uu = max(-1, min(1, u))
            top, bot = top_lip(uu) + 0.03, bottom_lip(uu) - 0.03
            if abs(u) <= 1:
                dz = 0 if bot <= p.z <= top else min(abs(p.z - top), abs(p.z - bot))
            else:
                dz = math.hypot((abs(u) - 1) * E['w'], p.z - (top + bot) / 2)
            w = min(w, max(0.0, min(1.0, dz / 0.09)))
        # shorter fur on the whole face area keeps it readable
        face = max(0.0, -p.y / BODY.y)
        w = min(w, 1.0 - 0.45 * max(0.0, (face - 0.6) / 0.4))
    weights.append(w)
add_fur(body, 9000, 0.26, weights, children=45, clump=0.3)

# ---------------------------------------------------------------- eyes
eye_mat = bpy.data.materials.new('eye')
eye_mat.use_nodes = True
nt = eye_mat.node_tree
bsdf = nt.nodes['Principled BSDF']
bsdf.inputs['Roughness'].default_value = 0.08
bsdf.inputs['Coat Weight'].default_value = 1.0
bsdf.inputs['Coat Roughness'].default_value = 0.02
tc = nt.nodes.new('ShaderNodeTexCoord')
sep = nt.nodes.new('ShaderNodeSeparateXYZ')
nt.links.new(tc.outputs['Object'], sep.inputs['Vector'])
comb = nt.nodes.new('ShaderNodeCombineXYZ')
nt.links.new(sep.outputs['X'], comb.inputs['X'])
nt.links.new(sep.outputs['Z'], comb.inputs['Y'])
length = nt.nodes.new('ShaderNodeVectorMath'); length.operation = 'LENGTH'
nt.links.new(comb.outputs['Vector'], length.inputs[0])
ramp = nt.nodes.new('ShaderNodeValToRGB')
el = ramp.color_ramp.elements
el[0].position, el[0].color = 0.0, (0.004, 0.006, 0.02, 1)
el[1].position, el[1].color = 0.53, (0.01, 0.08, 0.35, 1)
for pos, col in [(0.22, (0.004, 0.006, 0.02, 1)), (0.25, (0.06, 0.40, 1.0, 1)), (0.56, (0.85, 0.85, 0.82, 1)), (1.0, (0.92, 0.91, 0.88, 1))]:
    e = el.new(pos); e.color = col
ramp.color_ramp.interpolation = 'EASE'
div = nt.nodes.new('ShaderNodeMath'); div.operation = 'DIVIDE'; div.inputs[1].default_value = 0.27
nt.links.new(length.outputs['Value'], div.inputs[0])
nt.links.new(div.outputs['Value'], ramp.inputs['Fac'])
nt.links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
brow_mat = mat_principled('brow', hsl(args.hue, 0.5, 0.22), 0.6)

for side, e in zip((-1, 1), EYES):
    pos, n = surface(e.x, e.z, 0.12)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=48, radius=0.27, location=pos)
    eye = bpy.context.object
    eye.name = f'eye{side}'
    for p in eye.data.polygons: p.use_smooth = True
    eye.data.materials.append(eye_mat)
    # look slightly down towards the viewer: iris centre faces -Y
    eye.rotation_euler = (math.radians(-4), 0, side * math.radians(-6))
    if E['lower'] > 0:      # cheeks push the lower lids up when happy
        bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=48, radius=0.285, location=pos)
        lid = bpy.context.object
        bm = bmesh.new(); bm.from_mesh(lid.data)
        top = -0.285 + 0.285 * 2 * E['lower'] * 0.5      # lower=0.5 covers the bottom quarter
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z > top], context='VERTS')
        bm.to_mesh(lid.data); bm.free()
        lid.data.materials.append(skin)
        for p in lid.data.polygons: p.use_smooth = True
    # brow: a soft capsule above each eye
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.045, depth=0.24, location=(0, 0, 0))
    brow = bpy.context.object
    bm = bmesh.new(); bm.from_mesh(brow.data)
    bmesh.ops.bevel(bm, geom=[ed for ed in bm.edges], offset=0.04, segments=6, affect='EDGES', clamp_overlap=True)
    bm.to_mesh(brow.data); bm.free()
    for p in brow.data.polygons: p.use_smooth = True
    bp, bn = surface(e.x, e.z + 0.36 + E['browz'], -0.04)
    brow.location = bp
    brow.rotation_euler = (0, math.pi / 2 + side * E['brow'] * 0.45, 0)
    brow.data.materials.append(brow_mat)

# ---------------------------------------------------------------- mouth, teeth, tongue
mouth_mat = mat_principled('mouth', (0.035, 0.006, 0.03, 1), 0.6)
mouth_mat.node_tree.nodes['Principled BSDF'].inputs['Subsurface Weight'].default_value = 0.0
tooth_mat = mat_principled('tooth', (0.95, 0.93, 0.86, 1), 0.25, coat=0.4, sss=0.25)
tongue_mat = mat_principled('tongue', (0.85, 0.16, 0.25, 1), 0.35, sss=0.4)

N = 48
bm = bmesh.new()
tops, bots = [], []
for i in range(N + 1):
    u = -1 + 2 * i / N
    x = u * E['w']
    tops.append(bm.verts.new(surface(x, top_lip(u), -0.012)[0]))
    bots.append(bm.verts.new(surface(x, bottom_lip(u), -0.012)[0]))
for i in range(N):
    bm.faces.new((tops[i], tops[i + 1], bots[i + 1], bots[i]))
me = bpy.data.meshes.new('mouth'); bm.to_mesh(me); bm.free()
mouth = bpy.data.objects.new('mouth', me); scene.collection.objects.link(mouth)
me.materials.append(mouth_mat)
# a lip rim: thin dark tube along the top lip, so the grin reads as one line
curve = bpy.data.curves.new('lip', 'CURVE'); curve.dimensions = '3D'
sp = curve.splines.new('POLY'); sp.points.add(N)
for i in range(N + 1):
    u = -1 + 2 * i / N
    p = surface(u * E['w'], top_lip(u), -0.02)[0]
    sp.points[i].co = (*p, 1)
curve.bevel_depth = 0.014; curve.bevel_resolution = 4
lip = bpy.data.objects.new('lip', curve); scene.collection.objects.link(lip)
curve.materials.append(mat_principled('lipmat', hsl(args.hue, 0.5, 0.18), 0.5))

if E['teeth']:
    n_teeth = 9
    for i in range(n_teeth):
        u = -0.78 + 1.56 * (i + 0.5) / n_teeth
        size = 0.06 * (1.0 - 0.35 * abs(u))
        base, nrm = surface(u * E['w'], top_lip(u) - 0.004, -0.03)
        bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=size, radius2=0.004, depth=size * 2.1, location=(0, 0, 0))
        t = bpy.context.object
        smooth(t, 1)
        t.data.materials.append(tooth_mat)
        # point down, lean a bit outwards with the face normal
        t.rotation_euler = (math.pi, 0, 0)
        t.location = base + Vector((0, -0.006, -size * 1.0))
        t.rotation_euler.x += -0.25
    tongue_p, tn = surface(0, bottom_lip(0) + 0.07, -0.03)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=1, location=tongue_p)
    tg = bpy.context.object
    tg.scale = (E['w'] * 0.42, 0.06, 0.075)
    for p in tg.data.polygons: p.use_smooth = True
    tg.data.materials.append(tongue_mat)

# ---------------------------------------------------------------- horns
horn_mat = mat_principled('horn', HORN, 0.28, coat=0.7)
for side in (-1, 1):
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=0.2, radius2=0.0, depth=0.85, location=(0, 0, 0))
    h = bpy.context.object
    for v in h.data.vertices:
        z = v.co.z + 0.33
        v.co.x += side * 0.38 * z * z
        v.co.y += 0.05 * z * z
    smooth(h, 1)
    h.location = (side * 0.52, 0.08, 1.3)
    h.rotation_euler = (0, side * 0.38, 0)
    h.data.materials.append(horn_mat)

# ---------------------------------------------------------------- arms, feet, claws
claw_mat = mat_principled('claw', (0.92, 0.88, 0.95, 1), 0.3, coat=0.5)


def claws(center, direction, spread, size=0.05, n=3):
    for k in range(n):
        off = (k - (n - 1) / 2) * spread
        bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=size * 0.45, radius2=0.002, depth=size * 1.6)
        c = bpy.context.object
        smooth(c, 1)
        c.location = center + off
        c.rotation_euler = direction
        c.data.materials.append(claw_mat)


arm_raise = {'neutral': 0.15, 'joy': 0.9, 'sad': -0.2}[args.mood]
for side in (-1, 1):
    a = ellipsoid(f'arm{side}', (0, 0, 0), (0.21, 0.22, 0.32), 48, 32)
    a.rotation_euler = (0, side * (0.35 + arm_raise), 0)
    a.location = (side * (0.93 + 0.08 * arm_raise), -0.12, -0.12 + 0.18 * arm_raise)
    add_fur(a, 1400, 0.16, children=35, clump=0.35)
    tip = a.location + Vector((side * 0.05 + side * 0.25 * math.sin(arm_raise + 0.35) * 0.4, -0.12, -0.28 * math.cos(0.35 + arm_raise)))
    claws(tip, (math.radians(100 if arm_raise < 0.5 else 30), 0, side * 0.3), Vector((0.04, 0, 0)), 0.05)
for side in (-1, 1):
    f = ellipsoid(f'foot{side}', (side * 0.43, -0.2, -1.06), (0.3, 0.33, 0.17), 48, 32)
    add_fur(f, 1500, 0.13, children=35, clump=0.35)
    claws(Vector((side * 0.43, -0.53, -1.12)), (math.radians(80), 0, 0), Vector((0.08, 0, 0)), 0.06)

# ---------------------------------------------------------------- floor, light, camera
# no floor: the ground shadow is added when compositing (same as the real-time version)

world = bpy.data.worlds.new('world'); scene.world = world
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.82, 0.78, 1.0, 1)
world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.55


def area(name, loc, energy, size, color=(1, 1, 1), shadow=True):
    d = bpy.data.lights.new(name, 'AREA'); d.energy = energy; d.size = size; d.color = color
    d.use_shadow = shadow
    o = bpy.data.objects.new(name, d); scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()


area('key', (-3.5, -4.5, 4.5), 1400, 3.0, (1.0, 0.95, 0.9))
area('fill', (4, -3.5, 0.5), 350, 4.0, (0.9, 0.92, 1.0), shadow=False)
area('rim', (2.5, 3.5, 3.0), 1600, 2.0, (0.75, 0.88, 1.0))
area('rim2', (-3, 3, 1.5), 700, 2.0, (1.0, 0.85, 0.95))

cam_data = bpy.data.cameras.new('cam'); cam_data.lens = 85
cam = bpy.data.objects.new('cam', cam_data); scene.collection.objects.link(cam)
cam.location = (0, -10.5, 0.55)
cam.rotation_euler = (Vector((0, 0, -0.05)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
scene.camera = cam

r = scene.render
r.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = args.samples
scene.cycles.use_denoising = True
scene.cycles.use_adaptive_sampling = True
r.resolution_x = r.resolution_y = args.size
r.film_transparent = True
r.image_settings.file_format = 'PNG'
r.image_settings.color_mode = 'RGBA'
r.filepath = args.out
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Punchy'
bpy.ops.render.render(write_still=True)
print('RENDERED', args.out)
