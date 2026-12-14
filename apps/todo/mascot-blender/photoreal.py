"""Pompon, photo-realistic pass: builds the scene of pompon.py, then upgrades it before rendering.

    blender -b --factory-startup --python photoreal.py -- --mood joy --out /tmp/pompon-photo.png \
        [--size 1400] [--samples 512] [--hue 270] [--density 1.6] [--hdri studio.exr] [--cpu]

pompon.py is left untouched (it stays the reference the real-time version is tuned on). On top of it:
  - light: a bundled studio HDRI for reflections, a softer key, warm bounce from the floor
  - set: a seamless paper backdrop with a real floor, so the creature sits in it with contact shadows
  - camera: 100 mm lens, f/2.8, focus on the eyes (shallow depth of field like a product shot)
  - fur: denser, finer, clumped tufts with a little curl, darker roots, varied strand roughness
  - eyes: a clear refractive cornea over each eyeball, wet highlight from the HDRI
  - teeth, tongue, horns, claws: subsurface and micro-roughness instead of plastic
  - colour: AgX with base contrast, light glare and vignette in the compositor
Needs a GPU (OptiX/CUDA) for reasonable times: ~1 min at 1400 px, 512 samples on an RTX 3080.
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def opt(name, default, cast=str):
    if f'--{name}' in argv:
        return cast(argv[argv.index(f'--{name}') + 1])
    return default


HDRI = opt('hdri', 'studio.exr')
USE_CPU = '--cpu' in argv
# pompon.py parses its own arguments; drop ours so its argparse accepts the rest
own = {'--hdri'}
passthrough = []
skip = False
for i, a in enumerate(argv):
    if skip:
        skip = False
        continue
    if a in own:
        skip = True
        continue
    if a == '--cpu':
        continue
    passthrough.append(a)
if '--density' not in passthrough:
    passthrough += ['--density', '1.6']
if '--samples' not in passthrough:
    passthrough += ['--samples', '512']
if '--size' not in passthrough:
    passthrough += ['--size', '1400']
sys.argv = [sys.argv[0], '--'] + passthrough

# ---------------------------------------------------------------- build pompon.py's scene, without rendering
src = open(os.path.join(HERE, 'pompon.py')).read()
marker = 'bpy.ops.render.render(write_still=True)'
assert marker in src, 'pompon.py changed: cannot find its render call'
src = src.replace(marker, 'pass  # photoreal.py renders').replace("print('RENDERED', args.out)", '')
ns = {'__name__': 'pompon', '__file__': os.path.join(HERE, 'pompon.py')}
exec(compile(src, 'pompon.py', 'exec'), ns)
args = ns['args']
hsl = ns['hsl']
scene = bpy.context.scene
OBJ = bpy.data.objects

# ---------------------------------------------------------------- device
if not USE_CPU:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('OPTIX', 'CUDA'):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == kind
            scene.cycles.device = 'GPU'
            print('DEVICE', kind, [d.name for d in gpus])
            break

# ---------------------------------------------------------------- fur: denser, finer, tufted
for obj in OBJ:
    for ps in obj.particle_systems:
        s = ps.settings
        length = s.hair_length
        s.hair_step = 8
        s.render_step = 6
        s.rendered_child_count = max(s.rendered_child_count, 60)
        s.child_percent = 6
        s.clump_factor = 0.62
        s.clump_shape = 0.25
        s.use_clump_noise = True
        s.clump_noise_size = 0.6
        s.roughness_1 = 0.008
        s.roughness_1_size = 1.0
        s.roughness_endpoint = 0.02
        s.roughness_end_shape = 1.5
        s.roughness_2 = 0.025
        s.roughness_2_size = 0.4
        s.roughness_2_threshold = 0.75
        s.kink = 'CURL'
        s.kink_amplitude = 0.012
        s.kink_frequency = 3.0
        s.kink_shape = 0.4
        s.child_length = 0.8
        s.child_length_threshold = 0.25
        s.radius_scale = 0.0042
        s.root_radius = 1.0
        s.tip_radius = 0.05
        s.factor_random = 0.04
        # gravity-ish droop: a slight brush downwards keeps the silhouette soft, not a dandelion
        s.object_align_factor = (0, 0, -0.012)
        s.hair_length = length * 1.08

fur = bpy.data.materials['fur']
nt = fur.node_tree
hair = next(n for n in nt.nodes if n.bl_idname == 'ShaderNodeBsdfHairPrincipled')
hair.inputs['Roughness'].default_value = 0.32
hair.inputs['Radial Roughness'].default_value = 0.45
hair.inputs['Coat'].default_value = 0.25
hair.inputs['IOR'].default_value = 1.55
hair.inputs['Random Roughness'].default_value = 0.35
ramp = next(n for n in nt.nodes if n.bl_idname == 'ShaderNodeValToRGB' and abs(n.color_ramp.elements[0].position - 0.1) < 1e-3)
el = ramp.color_ramp.elements
el[0].position, el[0].color = 0.0, hsl(args.hue, 0.65, 0.16)        # dark, dense roots
mid = el.new(0.35)
mid.color = hsl(args.hue + 3, 0.72, 0.40)
el[-1].color = hsl(args.hue + 8, 0.80, 0.66)                         # light tips catch the light

# ---------------------------------------------------------------- eyes: refractive cornea
# a thin clear cap over the iris: transparent + Fresnel gloss. A full refractive sphere reflected the
# whole white set and washed the iris out; the cap keeps the wet highlight and the iris colour.
cornea = bpy.data.materials.new('cornea')
cornea.use_nodes = True
cnt = cornea.node_tree
cnt.nodes.clear()
c_out = cnt.nodes.new('ShaderNodeOutputMaterial')
c_mix = cnt.nodes.new('ShaderNodeMixShader')
c_tr = cnt.nodes.new('ShaderNodeBsdfTransparent')
c_gl = cnt.nodes.new('ShaderNodeBsdfGlossy')
c_gl.inputs['Roughness'].default_value = 0.02
c_fr = cnt.nodes.new('ShaderNodeFresnel')
c_fr.inputs['IOR'].default_value = 1.376
cnt.links.new(c_fr.outputs[0], c_mix.inputs[0])
cnt.links.new(c_tr.outputs[0], c_mix.inputs[1])
cnt.links.new(c_gl.outputs[0], c_mix.inputs[2])
cnt.links.new(c_mix.outputs[0], c_out.inputs['Surface'])
eye_mat = bpy.data.materials['eye']
eb = eye_mat.node_tree.nodes['Principled BSDF']
eb.inputs['Coat Weight'].default_value = 0.0          # the cornea does the wet look now
eb.inputs['Roughness'].default_value = 0.5
eb.inputs['Specular IOR Level'].default_value = 0.1   # under the cornea: no sheen of its own, pupils stay black
eb.inputs['Subsurface Weight'].default_value = 0.15
eb.inputs['Subsurface Radius'].default_value = (0.02, 0.01, 0.01)
# iris fibres: radial streaks and a darker limbal ring, mixed into pompon.py's eye colour ramp
ent = eye_mat.node_tree
ramp_eye = next(n for n in ent.nodes if n.bl_idname == 'ShaderNodeValToRGB')
sep_eye = next(n for n in ent.nodes if n.bl_idname == 'ShaderNodeSeparateXYZ')
div_eye = next(n for n in ent.nodes if n.bl_idname == 'ShaderNodeMath' and n.operation == 'DIVIDE')
ang = ent.nodes.new('ShaderNodeMath'); ang.operation = 'ARCTAN2'
ent.links.new(sep_eye.outputs['X'], ang.inputs[0]); ent.links.new(sep_eye.outputs['Z'], ang.inputs[1])
fib_vec = ent.nodes.new('ShaderNodeCombineXYZ')
scale_a = ent.nodes.new('ShaderNodeMath'); scale_a.operation = 'MULTIPLY'; scale_a.inputs[1].default_value = 9.0
ent.links.new(ang.outputs[0], scale_a.inputs[0])
scale_r = ent.nodes.new('ShaderNodeMath'); scale_r.operation = 'MULTIPLY'; scale_r.inputs[1].default_value = 3.0
ent.links.new(div_eye.outputs[0], scale_r.inputs[0])
ent.links.new(scale_a.outputs[0], fib_vec.inputs['X']); ent.links.new(scale_r.outputs[0], fib_vec.inputs['Y'])
noise = ent.nodes.new('ShaderNodeTexNoise')
noise.inputs['Scale'].default_value = 2.5
noise.inputs['Detail'].default_value = 8.0
noise.inputs['Distortion'].default_value = 0.3
ent.links.new(fib_vec.outputs[0], noise.inputs['Vector'])
# only inside the iris (0.22 .. 0.56 of the ramp): a mask from the same radius
mask = ent.nodes.new('ShaderNodeMapRange'); mask.clamp = True
mask.inputs['From Min'].default_value = 0.53; mask.inputs['From Max'].default_value = 0.5
ent.links.new(div_eye.outputs[0], mask.inputs['Value'])
streak = ent.nodes.new('ShaderNodeMix'); streak.data_type = 'RGBA'; streak.blend_type = 'OVERLAY'
ent.links.new(mask.outputs['Result'], streak.inputs['Factor'])
bright = ent.nodes.new('ShaderNodeValToRGB')
bright.color_ramp.elements[0].color = (0.05, 0.08, 0.25, 1)
bright.color_ramp.elements[1].color = (0.75, 0.9, 1.0, 1)
ent.links.new(noise.outputs['Fac'], bright.inputs['Fac'])
bsdf_eye = ent.nodes['Principled BSDF']
ent.links.new(ramp_eye.outputs['Color'], streak.inputs['A'])
ent.links.new(bright.outputs['Color'], streak.inputs['B'])
ent.links.new(streak.outputs['Result'], bsdf_eye.inputs['Base Color'])
# limbal ring: the outer edge of the iris darker
for pos, col in ((0.50, (0.01, 0.05, 0.22, 1)), (0.545, (0.02, 0.03, 0.08, 1))):
    e = ramp_eye.color_ramp.elements.new(pos); e.color = col
for e in ramp_eye.color_ramp.elements:         # deeper, more saturated iris; true black pupil
    if abs(e.position - 0.25) < 1e-3:
        e.color = (0.02, 0.20, 0.80, 1)
    elif e.position < 0.24:
        e.color = (0.0, 0.0, 0.002, 1)
bright.color_ramp.elements[0].color = (0.0, 0.01, 0.06, 1)
bright.color_ramp.elements[1].color = (0.55, 0.85, 1.0, 1)
noise.inputs['Scale'].default_value = 3.5

for obj in list(OBJ):
    if obj.name.startswith('eye') and obj.type == 'MESH':
        r = max(obj.dimensions) / 2
        bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=64, radius=r * 1.03, location=obj.location)
        c = bpy.context.object
        c.name = obj.name + '_cornea'
        c.rotation_euler = obj.rotation_euler
        # a slight bulge over the iris, towards the camera (-Y)
        bm_c = bmesh.new(); bm_c.from_mesh(c.data)
        bmesh.ops.delete(bm_c, geom=[v for v in bm_c.verts
                                     if v.co.y > 0 or math.hypot(v.co.x, v.co.z) / r > 0.62], context='VERTS')
        for v in bm_c.verts:          # a slight bulge over the iris, towards the camera (-Y)
            d = math.hypot(v.co.x, v.co.z) / r
            v.co.y -= r * 0.06 * max(0.0, 1 - d * d / 0.35)
        bm_c.to_mesh(c.data); bm_c.free()
        for p in c.data.polygons:
            p.use_smooth = True
        c.data.materials.append(cornea)
        c.visible_shadow = False

# ---------------------------------------------------------------- other materials: less plastic
def tune(name, **kw):
    m = bpy.data.materials.get(name)
    if not m:
        return
    b = m.node_tree.nodes['Principled BSDF']
    for k, v in kw.items():
        b.inputs[k].default_value = v


tune('tooth', **{'Roughness': 0.22, 'Subsurface Weight': 0.5, 'Subsurface Radius': (0.04, 0.03, 0.02),
                 'Coat Weight': 0.8, 'Coat Roughness': 0.05})
tune('tongue', **{'Roughness': 0.42, 'Subsurface Weight': 0.7, 'Subsurface Radius': (0.08, 0.02, 0.015),
                  'Coat Weight': 0.6, 'Coat Roughness': 0.12})
tune('horn', **{'Roughness': 0.38, 'Coat Weight': 0.5, 'Coat Roughness': 0.2})
tune('claw', **{'Roughness': 0.3, 'Subsurface Weight': 0.3})
tune('mouth', **{'Base Color': (0.012, 0.002, 0.012, 1), 'Roughness': 0.45, 'Coat Weight': 0.6, 'Coat Roughness': 0.08})

# ---------------------------------------------------------------- set: seamless backdrop with a floor
paper = bpy.data.materials.new('paper')
paper.use_nodes = True
pb = paper.node_tree.nodes['Principled BSDF']
pb.inputs['Base Color'].default_value = hsl(args.hue + 12, 0.38, 0.70)
pb.inputs['Roughness'].default_value = 0.9
FLOOR_Z = -1.23                       # under the feet (feet bottom ~ -1.23, claws ~ -1.2)
bpy.ops.mesh.primitive_plane_add(size=1)
bd = bpy.context.object
bd.name = 'backdrop'
me = bd.data
import bmesh
bm = bmesh.new()
# a floor that curves up into a wall, extruded along X
prof = []
R = 5.0
WALL = 11.0                           # far behind the rim lights, so their cut-off never shows on the paper
for i in range(0, 25):
    a = (i / 24) * (math.pi / 2)
    prof.append((WALL - R + R * math.sin(a), FLOOR_Z + R - R * math.cos(a)))
profile = [(-14.0, FLOOR_Z)] + prof + [(WALL, 16.0)]
rows = []
for x in (-24.0, 24.0):
    rows.append([bm.verts.new((x, y, z)) for y, z in profile])
for i in range(len(profile) - 1):
    bm.faces.new((rows[0][i], rows[1][i], rows[1][i + 1], rows[0][i + 1]))
bm.to_mesh(me)
bm.free()
for p in me.polygons:
    p.use_smooth = True
me.materials.append(paper)

# ---------------------------------------------------------------- light
world = scene.world
wn = world.node_tree
wn.nodes.clear()
out = wn.nodes.new('ShaderNodeOutputWorld')
bg = wn.nodes.new('ShaderNodeBackground')
env = wn.nodes.new('ShaderNodeTexEnvironment')
mapping = wn.nodes.new('ShaderNodeMapping')
coord = wn.nodes.new('ShaderNodeTexCoord')
hdri_dir = os.path.join(bpy.utils.system_resource('DATAFILES'), 'studiolights', 'world')
env.image = bpy.data.images.load(os.path.join(hdri_dir, HDRI))
mapping.inputs['Rotation'].default_value = (0, 0, math.radians(110))
wn.links.new(coord.outputs['Generated'], mapping.inputs['Vector'])
wn.links.new(mapping.outputs['Vector'], env.inputs['Vector'])
wn.links.new(env.outputs['Color'], bg.inputs['Color'])
bg.inputs['Strength'].default_value = 0.45
wn.links.new(bg.outputs['Background'], out.inputs['Surface'])

for name, energy, size in (('key', 1500, 4.0), ('fill', 120, 6.0), ('rim', 1500, 2.5), ('rim2', 650, 2.5)):
    o = OBJ.get(name)
    if o:
        o.data.energy = energy
        o.data.size = size
        o.data.use_shadow = True
for o in OBJ:
    if o.type == 'LIGHT':
        o.visible_camera = False          # rims behind the creature must light it, not show up as panels
# a big soft top light, like a studio softbox
d = bpy.data.lights.new('softbox', 'AREA')
d.energy, d.size, d.color = 700, 5.0, (1.0, 0.97, 0.94)
sb = OBJ.new('softbox', d)
scene.collection.objects.link(sb)
sb.location = (0.5, -1.5, 5.5)
sb.rotation_euler = (Vector((0, 0, 0)) - sb.location).to_track_quat('-Z', 'Y').to_euler()
sb.visible_camera = False

# ---------------------------------------------------------------- camera: product shot
cam = scene.camera
cam.data.lens = 100
cam.location = (0.35, -12.5, 0.15)
target = Vector((0, 0, -0.08))
cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
eye_empty = OBJ.new('focus', None)
scene.collection.objects.link(eye_empty)
eye_empty.location = (0, -0.85, 0.28)
cam.data.dof.use_dof = True
cam.data.dof.focus_object = eye_empty
cam.data.dof.aperture_fstop = 2.8
cam.data.dof.aperture_blades = 7
cam.data.sensor_width = 36

# ---------------------------------------------------------------- render settings
r = scene.render
r.film_transparent = False
scene.cycles.use_denoising = True
scene.cycles.denoiser = 'OPENIMAGEDENOISE'
scene.cycles.adaptive_threshold = 0.01
scene.cycles.max_bounces = 12
scene.cycles.transmission_bounces = 12
scene.cycles.diffuse_bounces = 4
scene.cycles.glossy_bounces = 6
scene.cycles.blur_glossy = 0.5
r.image_settings.color_mode = 'RGB'
r.resolution_x = int(args.size)
r.resolution_y = int(args.size * 1.0)
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0.0

# compositor: a touch of glare on the highlights (Blender 5 node-group compositor; skipped if the API differs)
try:
    ng = bpy.data.node_groups.new('photo', 'CompositorNodeTree')
    ng.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    scene.compositing_node_group = ng
    rl = ng.nodes.new('CompositorNodeRLayers')
    glare = ng.nodes.new('CompositorNodeGlare')
    for k, v in (('Type', 'Bloom'), ('Quality', 'High'), ('Threshold', 1.0), ('Strength', 0.25), ('Size', 0.6)):
        if k in glare.inputs:
            try:
                glare.inputs[k].default_value = v
            except Exception:
                pass
    out = ng.nodes.new('NodeGroupOutput')
    ng.links.new(rl.outputs['Image'], glare.inputs['Image'])
    ng.links.new(glare.outputs['Image'], out.inputs[0])
except Exception as e:
    print('COMPOSITOR SKIPPED', e)
    scene.compositing_node_group = None if hasattr(scene, 'compositing_node_group') else None

r.filepath = args.out
bpy.ops.render.render(write_still=True)
print('RENDERED', args.out)
