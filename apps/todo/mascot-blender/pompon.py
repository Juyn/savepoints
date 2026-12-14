"""Pompon, photorealistic studio render in Blender (Cycles, particle hair).

    blender -b --factory-startup --python pompon.py -- --mood joy --out /tmp/pompon.png \
        [--size 1200] [--samples 160] [--hue 270] [--density 1.0] [--view hero|front] [--transparent]

Z is up, the creature faces -Y (towards the camera). Everything is built from code, so every
proportion, colour and expression is a parameter. Tested with Blender 5.3.
"""
import bpy, bmesh, math, sys, argparse, colorsys, random
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument('--mood', default='joy', choices=['neutral', 'joy', 'sad'])
ap.add_argument('--out', default='/tmp/pompon.png')
ap.add_argument('--size', type=int, default=1200)
ap.add_argument('--samples', type=int, default=160)
ap.add_argument('--hue', type=float, default=270)
ap.add_argument('--density', type=float, default=1.0, help='fur amount multiplier (previews: 0.1 to 0.3)')
ap.add_argument('--view', default='hero', choices=['hero', 'front'])
ap.add_argument('--transparent', action='store_true', help='no backdrop, transparent film')
ap.add_argument('--device', default='cpu', choices=['cpu', 'gpu'])
ap.add_argument('--seed', type=int, default=7)
args = ap.parse_args(argv)
random.seed(args.seed)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
TAU = math.tau

# ------------------------------------------------------------------ shape of the body
A, B, C = 1.0, 0.94, 1.1          # ellipsoid radii (x, depth, height)
PEAR = 0.10                       # wider at the bottom, like a plush toy that sits
EYE_R = 0.27
EYE_X, EYE_Z = 0.36, 0.30
MOUTH_Z = -0.22
FLOOR_Z = -1.27


def pear(p):
    k = 1 + PEAR * (-p.z / C)
    return Vector((p.x * k, p.y * k, p.z))


def implicit(p):
    """< 1 inside the body, 1 on its surface."""
    k = 1 + PEAR * (-p.z / C)
    return (p.x / (k * A)) ** 2 + (p.y / (k * B)) ** 2 + (p.z / C) ** 2


def normal_at(p):
    e = 1e-3
    g = Vector((implicit(p + Vector((e, 0, 0))) - implicit(p - Vector((e, 0, 0))),
                implicit(p + Vector((0, e, 0))) - implicit(p - Vector((0, e, 0))),
                implicit(p + Vector((0, 0, e))) - implicit(p - Vector((0, 0, e)))))
    return g.normalized()


def surface(x, z, out=0.0):
    """Point of the front of the body seen at (x, z), moved by `out` along the normal."""
    k = 1 + PEAR * (-z / C)
    t = 1 - (x / (k * A)) ** 2 - (z / C) ** 2
    p = Vector((x, -B * k * math.sqrt(max(t, 0.0)), z))
    n = normal_at(p)
    return p + n * out, n


def smoothstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ expression
MOODS = {
    'neutral': dict(w=0.34, curve=0.07, open=0.0, upper=0.14, lower=0.0, lid_tilt=0.0, brow=0.0, browz=0.0, arm=0.30, fangs=True),
    'joy':     dict(w=0.56, curve=0.15, open=0.34, upper=0.04, lower=0.22, lid_tilt=0.0, brow=0.0, browz=0.07, arm=2.2, fangs=False),
    'sad':     dict(w=0.30, curve=-0.11, open=0.0, upper=0.34, lower=0.0, lid_tilt=0.30, brow=0.55, browz=0.0, arm=0.12, fangs=False),
}
E = MOODS[args.mood]
OPEN = E['open'] > 0.05


def top_lip(u):        # u in [-1, 1]
    if OPEN:
        return MOUTH_Z + E['curve'] * u * u * 0.9 + 0.02
    return MOUTH_Z + E['curve'] * (u * u - 0.4)


def bottom_lip(u):
    return top_lip(u) - E['open'] * (1 - u * u) ** 0.8 - 0.012


# ------------------------------------------------------------------ colours and materials
def hsl(h, s, l):
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360, l, s)
    lin = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (lin(r), lin(g), lin(b), 1)


FUR_ROOT = hsl(args.hue - 4, 0.85, 0.22)
FUR_TIP = hsl(args.hue + 6, 0.90, 0.56)
SKIN = hsl(args.hue, 0.55, 0.16)


def color_sockets(node, kind='inputs'):
    return [s for s in getattr(node, kind) if s.type == 'RGBA']


def mix_color(nt, blend, a, b, fac):
    """Mix node on colours; a, b and fac are sockets or constants. Returns the output socket."""
    n = nt.nodes.new('ShaderNodeMix')
    n.data_type = 'RGBA'
    n.blend_type = blend
    ins = color_sockets(n)
    for sock, v in ((ins[0], a), (ins[1], b), (n.inputs[0], fac)):
        if hasattr(v, 'links'):
            nt.links.new(v, sock)
        else:
            sock.default_value = v
    return color_sockets(n, 'outputs')[0]


def principled(name, color=(1, 1, 1, 1), rough=0.5, coat=0.0, sss=0.0, sss_radius=(0.1, 0.05, 0.03), sss_scale=0.1, sheen=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = color
    b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = coat
    b.inputs['Coat Roughness'].default_value = 0.05
    b.inputs['Sheen Weight'].default_value = sheen
    if sss:
        b.inputs['Subsurface Weight'].default_value = sss
        b.inputs['Subsurface Radius'].default_value = sss_radius
        b.inputs['Subsurface Scale'].default_value = sss_scale
    return m, b


def bump(nt, bsdf, height_socket, strength=0.3, distance=0.01):
    n = nt.nodes.new('ShaderNodeBump')
    n.inputs['Strength'].default_value = strength
    n.inputs['Distance'].default_value = distance
    nt.links.new(height_socket, n.inputs['Height'])
    nt.links.new(n.outputs['Normal'], bsdf.inputs['Normal'])


def hair_material(name, root, tip, rough=0.32):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    hair = nt.nodes.new('ShaderNodeBsdfHairPrincipled')
    hair.parametrization = 'COLOR'
    hair.inputs['Roughness'].default_value = rough
    hair.inputs['Radial Roughness'].default_value = 0.55
    hair.inputs['Coat'].default_value = 0.0
    hair.inputs['Random Roughness'].default_value = 0.15
    info = nt.nodes.new('ShaderNodeHairInfo')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = root
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[1].color = tip
    ramp.color_ramp.elements[1].position = 0.95
    nt.links.new(info.outputs['Intercept'], ramp.inputs['Fac'])
    # every strand a slightly different shade, like real fur
    vary = nt.nodes.new('ShaderNodeValToRGB')
    vary.color_ramp.elements[0].color = (0.62, 0.62, 0.70, 1)
    vary.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)
    nt.links.new(info.outputs['Random'], vary.inputs['Fac'])
    col = mix_color(nt, 'MULTIPLY', ramp.outputs['Color'], vary.outputs['Color'], 1.0)
    nt.links.new(col, hair.inputs['Color'])
    nt.links.new(hair.outputs['BSDF'], out.inputs['Surface'])
    return m


skin, _ = principled('skin', SKIN, 0.55, sss=0.2, sss_scale=0.03, sheen=0.3)
fur = hair_material('fur', FUR_ROOT, FUR_TIP)
fur_dark = hair_material('fur_dark', hsl(args.hue - 6, 0.8, 0.10), hsl(args.hue, 0.8, 0.26))


def keratin_material(name, base, mid, tip, ridges=20, relief=0.10):
    """Horns and claws: colour gradient along the length (UV v), fine growth rings."""
    m, b = principled(name, rough=0.33, coat=0.35, sss=0.08, sss_scale=0.02)
    nt = m.node_tree
    uv = nt.nodes.new('ShaderNodeUVMap')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(uv.outputs['UV'], sep.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = base
    ramp.color_ramp.elements[1].color = tip
    e = ramp.color_ramp.elements.new(0.45); e.color = mid
    nt.links.new(sep.outputs['Y'], ramp.inputs['Fac'])
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 60
    noise.inputs['Detail'].default_value = 6
    col = mix_color(nt, 'MULTIPLY', ramp.outputs['Color'], noise.outputs['Color'], 0.18)
    nt.links.new(col, b.inputs['Base Color'])
    wave = nt.nodes.new('ShaderNodeMath'); wave.operation = 'SINE'
    mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.inputs[1].default_value = ridges * TAU
    add = nt.nodes.new('ShaderNodeMath'); add.operation = 'ADD'
    nmul = nt.nodes.new('ShaderNodeMath'); nmul.operation = 'MULTIPLY'; nmul.inputs[1].default_value = 9.0
    nt.links.new(sep.outputs['Y'], mul.inputs[0])
    nt.links.new(noise.outputs['Fac'], nmul.inputs[0])
    nt.links.new(mul.outputs[0], add.inputs[0])
    nt.links.new(nmul.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], wave.inputs[0])
    bump(nt, b, wave.outputs[0], relief, 0.004)
    return m


horn_mat = keratin_material('horn', hsl(args.hue - 10, 0.50, 0.10), hsl(args.hue - 12, 0.40, 0.34), hsl(args.hue - 25, 0.30, 0.80))
claw_mat = keratin_material('claw', hsl(args.hue - 12, 0.35, 0.22), hsl(args.hue - 16, 0.25, 0.55), hsl(40, 0.25, 0.86), ridges=8)


# ------------------------------------------------------------------ mesh helpers
def obj_from_bm(name, bm, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    return o


def ellipsoid(name, radii, offset=(0, 0, 0), seg=64, rings=40):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * radii[0], v.co.y * radii[1], v.co.z * radii[2])) + Vector(offset)
    return obj_from_bm(name, bm)


def loft_horn(name, length, r0, bend, rings=40, seg=32, power=0.85):
    """A horn growing along +Z and bending towards +X; UV v runs from base (0) to tip (1)."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new()
    radius_of_curve = length / max(bend, 1e-3)
    prev = None
    rows = []
    for i in range(rings + 1):
        t = i / rings
        ang = t * bend
        centre = Vector((radius_of_curve * (1 - math.cos(ang)), 0, radius_of_curve * math.sin(ang)))
        u_axis = Vector((math.cos(ang), 0, -math.sin(ang)))
        r = r0 * (1 - t) ** power + 0.0015
        rows.append([bm.verts.new(centre + (u_axis * math.cos(TAU * j / seg) + Vector((0, 1, 0)) * math.sin(TAU * j / seg)) * r)
                     for j in range(seg)])
    for i in range(rings):
        for j in range(seg):
            f = bm.faces.new((rows[i][j], rows[i][(j + 1) % seg], rows[i + 1][(j + 1) % seg], rows[i + 1][j]))
            for loop, (jj, ii) in zip(f.loops, ((j, i), (j + 1, i), (j + 1, i + 1), (j, i + 1))):
                loop[uv].uv = (jj / seg, ii / rings)
    cap = bm.faces.new(rows[rings][::-1])
    for loop in cap.loops:
        loop[uv].uv = (0.5, 1.0)
    return obj_from_bm(name, bm)


def tube(name, points, radius, material, cyclic=False, resolution=6):
    curve = bpy.data.curves.new(name, 'CURVE')
    curve.dimensions = '3D'
    sp = curve.splines.new('NURBS' if len(points) > 4 else 'POLY')
    sp.points.add(len(points) - 1)
    for pt, p in zip(sp.points, points):
        pt.co = (*p, 1)
    sp.use_cyclic_u = cyclic
    if not cyclic:
        sp.use_endpoint_u = True
    sp.order_u = 3
    curve.bevel_depth = radius
    curve.bevel_resolution = resolution
    curve.use_fill_caps = True
    curve.resolution_u = 4
    o = bpy.data.objects.new(name, curve)
    scene.collection.objects.link(o)
    curve.materials.append(material)
    return o


FUR_SEED = [0]


def add_fur(obj, parents, children, length, comb=(0, 0, -0.45), radius=0.0034, clump=0.45, frizz=1.0,
            density_group=None, length_group=None, material='fur'):
    mats = [s.name for s in obj.data.materials if s]
    for needed in ('skin', material):
        if needed not in mats:
            obj.data.materials.append(bpy.data.materials[needed])
    obj.modifiers.new('fur', 'PARTICLE_SYSTEM')
    ps = obj.particle_systems[-1]
    FUR_SEED[0] += 1
    ps.seed = args.seed + FUR_SEED[0]
    s = ps.settings
    k = math.sqrt(max(args.density, 0.001))
    s.type = 'HAIR'
    s.count = max(10, int(parents * k))
    s.hair_step = 7
    s.render_step = 3                        # 8 segments a strand: enough for short fur, and it keeps memory in check
    s.display_step = 3
    s.emit_from = 'FACE'
    s.distribution = 'RAND'
    s.use_emit_random = True
    s.use_even_distribution = True
    s.use_advanced_hair = True
    # Blender stores hair length as a velocity (hair_length = 4 x normal_factor), so the comb
    # direction and the randomness are velocities too: scale them with the length.
    unit = length / 4.0
    s.tangent_factor = 0.0
    s.object_align_factor = tuple(c * unit for c in comb)    # combed: gravity pulls the coat down
    s.factor_random = 0.22 * frizz * unit
    s.length_random = 0.35
    s.child_type = 'INTERPOLATED'
    s.child_percent = 3
    s.rendered_child_count = max(2, int(children * k))
    s.child_length = 1.0
    s.child_length_threshold = 0.35
    s.child_radius = 0.22
    s.clump_factor = clump
    s.clump_shape = 0.15
    s.roughness_1 = 0.012 * frizz
    s.roughness_1_size = 0.6
    s.roughness_endpoint = 0.05 * frizz
    s.roughness_end_shape = 1.5
    s.roughness_2 = 0.05 * frizz
    s.roughness_2_size = 1.5
    s.roughness_2_threshold = 0.5
    s.kink = 'WAVE'
    s.kink_amplitude = 0.012 * frizz
    s.kink_frequency = 3.0
    s.kink_amplitude_random = 0.6
    s.material_slot = material
    s.root_radius = 1.0
    s.tip_radius = 0.05
    s.radius_scale = radius
    s.use_close_tip = True
    s.hair_length = length                   # set last: other settings reset it
    if density_group:
        ps.vertex_group_density = density_group
    if length_group:
        ps.vertex_group_length = length_group
    return ps


# ------------------------------------------------------------------ body, with a real mouth cavity
bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=192, v_segments=128, radius=1.0)
for v in bm.verts:
    v.co = pear(Vector((v.co.x * A, v.co.y * B, v.co.z * C)))
body = obj_from_bm('body', bm)

N_LIP = 40
lip_u = [-1 + 2 * i / N_LIP for i in range(N_LIP + 1)]
outline = [(u * E['w'], top_lip(u)) for u in lip_u]
if OPEN:
    outline += [(u * E['w'], bottom_lip(u)) for u in reversed(lip_u)]
    back_y = surface(0, MOUTH_Z - E['open'] / 2)[0].y + 0.45
    cb = bmesh.new()
    front = [cb.verts.new((x, -2.4, z)) for x, z in outline]
    back = [cb.verts.new((x, back_y, z)) for x, z in outline]
    n = len(outline)
    for i in range(n):
        cb.faces.new((front[i], front[(i + 1) % n], back[(i + 1) % n], back[i]))
    cb.faces.new(front)
    cb.faces.new(back[::-1])
    bmesh.ops.triangulate(cb, faces=cb.faces[:])
    bmesh.ops.recalc_face_normals(cb, faces=cb.faces)
    cutter = obj_from_bm('cutter', cb, smooth=False)
    mod = body.modifiers.new('mouth', 'BOOLEAN')
    mod.operation = 'DIFFERENCE'
    mod.object = cutter
    mod.solver = 'EXACT'
    bpy.context.view_layer.objects.active = body
    body.select_set(True)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter)
    for p in body.data.polygons:
        p.use_smooth = True
    try:
        body.data.set_sharp_from_angle(angle=math.radians(50))
    except Exception:
        pass

flesh, flesh_bsdf = principled('flesh', (0.30, 0.02, 0.06, 1), 0.28, coat=0.5, sss=0.6, sss_radius=(0.3, 0.05, 0.03), sss_scale=0.08)
body.data.materials.clear()
body.data.materials.append(skin)
body.data.materials.append(fur)
body.data.materials.append(flesh)
for p in body.data.polygons:
    p.material_index = 2 if implicit(p.center) < 0.975 else 0

# where fur grows, and how long: nothing in the mouth or under the eyes, shorter around them
eye_centres = [surface(s * EYE_X, EYE_Z, -0.10)[0] for s in (-1, 1)]
mouth_pts = []
for i in range(len(outline)):
    a, b = Vector(outline[i]), Vector(outline[(i + 1) % len(outline)])
    if not OPEN and i == len(outline) - 1:
        break
    for k in range(4):
        mouth_pts.append(a.lerp(b, k / 4))
g_density = body.vertex_groups.new(name='density')
g_length = body.vertex_groups.new(name='length')
for v in body.data.vertices:
    p = v.co
    dens, length = 1.0, 1.0
    if implicit(p) < 0.985:
        dens = length = 0.0
    else:
        d_eye = min((p - c).length for c in eye_centres) - EYE_R
        if d_eye < 0.005:
            dens = 0.0
        length *= 0.10 + 0.90 * smoothstep(0.0, 0.26, d_eye)
        if p.y < 0:
            d_mouth = min(math.hypot(p.x - q.x, p.z - q.y) for q in mouth_pts)
            if not OPEN and d_mouth < 0.016:
                dens = 0.0
            length *= 0.14 + 0.86 * smoothstep(0.01, 0.20, d_mouth)
            facing = -normal_at(p).y
            length *= 1.0 - 0.30 * smoothstep(0.55, 0.95, facing)       # a neater face
        length *= 1.0 + 0.18 * smoothstep(0.75, 1.0, p.z / C)             # a tuft on top
    g_density.add([v.index], dens, 'REPLACE')
    g_length.add([v.index], min(1.0, length / 1.18), 'REPLACE')
add_fur(body, 15000, 70, 0.34, density_group='density', length_group='length')

# ------------------------------------------------------------------ mouth: lips, gums, teeth, tongue
lip_mat, _ = principled('lip', hsl(args.hue + 12, 0.55, 0.07), 0.45, coat=0.15, sss=0.3, sss_scale=0.03)
gum_mat, gum_bsdf = principled('gum', (0.55, 0.10, 0.16, 1), 0.25, coat=0.7, sss=0.6, sss_radius=(0.4, 0.1, 0.06), sss_scale=0.05)
tooth_mat, tooth_bsdf = principled('tooth', (0.93, 0.90, 0.80, 1), 0.18, coat=0.6, sss=0.5, sss_radius=(0.2, 0.16, 0.10), sss_scale=0.04)
tongue_mat, tongue_bsdf = principled('tongue', (0.80, 0.16, 0.24, 1), 0.3, coat=0.7, sss=0.7, sss_radius=(0.5, 0.12, 0.08), sss_scale=0.06)
nt = tongue_mat.node_tree
noise = nt.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 140; noise.inputs['Detail'].default_value = 2
bump(nt, tongue_bsdf, noise.outputs['Fac'], 0.25, 0.004)
nt = tooth_mat.node_tree       # slightly yellower near the gum
tc = nt.nodes.new('ShaderNodeUVMap'); sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['UV'], sep.inputs['Vector'])
ramp = nt.nodes.new('ShaderNodeValToRGB')
ramp.color_ramp.elements[0].color = (0.80, 0.68, 0.48, 1); ramp.color_ramp.elements[1].color = (0.95, 0.93, 0.86, 1)
ramp.color_ramp.elements[1].position = 0.45
nt.links.new(sep.outputs['Y'], ramp.inputs['Fac'])
nt.links.new(ramp.outputs['Color'], tooth_bsdf.inputs['Base Color'])


def tooth(base, length, radius, direction=-1, lean=0.0, twist=0.0):
    t = loft_horn('tooth', length, radius, 0.25, rings=16, seg=20, power=0.62)
    sub = t.modifiers.new('sub', 'SUBSURF'); sub.levels = sub.render_levels = 1
    t.data.materials.append(tooth_mat)
    t.location = base
    t.rotation_euler = ((math.pi if direction < 0 else 0) + lean, 0, twist)
    return t


if OPEN:
    tube('lip', [surface(x, z, 0.0)[0] for x, z in outline], 0.016, lip_mat, cyclic=True)
    inset = -0.075
    tube('gum_top', [surface(u * E['w'], top_lip(u) + 0.012, inset)[0] for u in lip_u[2:-2]], 0.042, gum_mat)
    n_teeth = 8
    for i in range(n_teeth):
        u = -0.80 + 1.60 * (i + 0.5) / n_teeth
        size = 0.062 * (1.0 - 0.28 * abs(u)) * random.uniform(0.92, 1.08)
        if i in (1, n_teeth - 2):
            size *= 1.28                                     # two bigger fangs
        base, _n = surface(u * E['w'], top_lip(u) - 0.004, inset)
        tooth(base, size * 2.3, size, -1, lean=random.uniform(-0.10, 0.02), twist=random.uniform(-0.3, 0.3) + (0 if u < 0 else math.pi))
    tube('gum_bottom', [surface(u * E['w'], bottom_lip(u) - 0.02, inset)[0] for u in lip_u[8:-8]], 0.040, gum_mat)
    for i in range(5):
        u = -0.42 + 0.84 * (i + 0.5) / 5
        size = 0.040 * random.uniform(0.9, 1.1)
        base, _n = surface(u * E['w'], bottom_lip(u) + 0.002, inset - 0.01)
        tooth(base, size * 1.7, size, 1, lean=random.uniform(-0.05, 0.10), twist=random.uniform(-0.3, 0.3))
    # tongue: resting on the floor of the mouth, tip towards the lip
    zc = bottom_lip(0) + 0.075
    ty = surface(0, zc)[0].y + 0.24
    tb = bmesh.new()
    bmesh.ops.create_uvsphere(tb, u_segments=48, v_segments=32, radius=1.0)
    for v in tb.verts:
        x, y, z = v.co.x * E['w'] * 0.46, v.co.y * 0.21, v.co.z * 0.075
        if z > 0:
            z -= 0.022 * math.exp(-(x / 0.035) ** 2) * (1 - max(0.0, -y / 0.21) ** 2 * 0.5)   # groove
        z += 0.02 * max(0.0, -y / 0.21)                                                      # tip slightly raised
        v.co = (x, y, z)
    tongue = obj_from_bm('tongue', tb)
    tongue.location = (0, ty, zc)
    tongue.data.materials.append(tongue_mat)
else:
    line = [surface(u * E['w'], top_lip(u), 0.002)[0] for u in lip_u]
    tube('mouth_line', line, 0.017, lip_mat)
    if E['fangs']:
        for s in (-1, 1):
            u = s * 0.52
            base, _n = surface(u * E['w'], top_lip(u) + 0.005, -0.012)
            tooth(base, 0.115, 0.046, -1, lean=-0.22, twist=0 if s < 0 else math.pi)

# ------------------------------------------------------------------ eyes: iris set back behind a glass cornea
cam_pos = Vector((-1.5, -9.7, 0.75)) if args.view == 'hero' else Vector((0, -9.9, 0.45))
IRIS = 0.56                    # iris radius, as a fraction of the eyeball's
PUPIL = 0.46                   # pupil radius, as a fraction of the iris's
cos_l = math.sqrt(1 - IRIS ** 2)

eye_mat, eye_bsdf = principled('eye', rough=0.3, sss=0.25, sss_radius=(0.3, 0.12, 0.08), sss_scale=0.03)
nt = eye_mat.node_tree
tc = nt.nodes.new('ShaderNodeTexCoord')
sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Object'], sep.inputs['Vector'])
flat = nt.nodes.new('ShaderNodeCombineXYZ')
nt.links.new(sep.outputs['X'], flat.inputs['X']); nt.links.new(sep.outputs['Z'], flat.inputs['Y'])
rlen = nt.nodes.new('ShaderNodeVectorMath'); rlen.operation = 'LENGTH'; nt.links.new(flat.outputs['Vector'], rlen.inputs[0])
rr = nt.nodes.new('ShaderNodeMath'); rr.operation = 'DIVIDE'; rr.inputs[1].default_value = EYE_R * IRIS
nt.links.new(rlen.outputs['Value'], rr.inputs[0])                    # 0 centre, 1 edge of the iris
direction = nt.nodes.new('ShaderNodeVectorMath'); direction.operation = 'NORMALIZE'
nt.links.new(flat.outputs['Vector'], direction.inputs[0])
streak_vec = nt.nodes.new('ShaderNodeVectorMath'); streak_vec.operation = 'SCALE'; streak_vec.inputs['Scale'].default_value = 9.0
nt.links.new(direction.outputs['Vector'], streak_vec.inputs[0])
fibres = nt.nodes.new('ShaderNodeTexNoise')
fibres.inputs['Scale'].default_value = 1.0; fibres.inputs['Detail'].default_value = 8; fibres.inputs['Roughness'].default_value = 0.7
nt.links.new(streak_vec.outputs['Vector'], fibres.inputs['Vector'])
fibre_ramp = nt.nodes.new('ShaderNodeValToRGB')
fibre_ramp.color_ramp.elements[0].position = 0.35; fibre_ramp.color_ramp.elements[0].color = (0.003, 0.03, 0.28, 1)
fibre_ramp.color_ramp.elements[1].position = 0.70; fibre_ramp.color_ramp.elements[1].color = (0.05, 0.42, 1.0, 1)
nt.links.new(fibres.outputs['Fac'], fibre_ramp.inputs['Fac'])
radial = nt.nodes.new('ShaderNodeValToRGB')           # lighter ring round the pupil, dark limbal ring
el = radial.color_ramp.elements
el[0].position, el[0].color = PUPIL, (1.0, 0.95, 0.80, 1)
el[1].position, el[1].color = 1.0, (0.10, 0.12, 0.25, 1)
e = el.new(0.62); e.color = (0.78, 0.80, 0.85, 1)
e = el.new(0.88); e.color = (0.55, 0.60, 0.75, 1)
nt.links.new(rr.outputs[0], radial.inputs['Fac'])
iris_col = mix_color(nt, 'MULTIPLY', fibre_ramp.outputs['Color'], radial.outputs['Color'], 1.0)
pupil_mask = nt.nodes.new('ShaderNodeMapRange'); pupil_mask.interpolation_type = 'SMOOTHSTEP'
pupil_mask.inputs['From Min'].default_value = PUPIL - 0.03; pupil_mask.inputs['From Max'].default_value = PUPIL + 0.02
nt.links.new(rr.outputs[0], pupil_mask.inputs['Value'])
with_pupil = mix_color(nt, 'MIX', (0.0, 0.0, 0.0, 1), iris_col, pupil_mask.outputs['Result'])
sclera_ramp = nt.nodes.new('ShaderNodeValToRGB')       # white of the eye, a bit pink towards the edge
sclera_ramp.color_ramp.elements[0].position = 1.0; sclera_ramp.color_ramp.elements[0].color = (0.86, 0.84, 0.80, 1)
sclera_ramp.color_ramp.elements[1].position = 1.8; sclera_ramp.color_ramp.elements[1].color = (0.80, 0.62, 0.60, 1)
div = nt.nodes.new('ShaderNodeMath'); div.operation = 'DIVIDE'; div.inputs[1].default_value = 2.0
nt.links.new(rr.outputs[0], div.inputs[0]); nt.links.new(div.outputs[0], sclera_ramp.inputs['Fac'])
sclera_mask = nt.nodes.new('ShaderNodeMapRange'); sclera_mask.interpolation_type = 'SMOOTHSTEP'
sclera_mask.inputs['From Min'].default_value = 0.985; sclera_mask.inputs['From Max'].default_value = 1.02
nt.links.new(rr.outputs[0], sclera_mask.inputs['Value'])
nt.links.new(mix_color(nt, 'MIX', with_pupil, sclera_ramp.outputs['Color'], sclera_mask.outputs['Result']), eye_bsdf.inputs['Base Color'])
nt.links.new(mix_color(nt, 'MIX', (0, 0, 0, 1), (1, 1, 1, 1), sclera_mask.outputs['Result']), eye_bsdf.inputs['Subsurface Weight'])
bump(nt, eye_bsdf, fibres.outputs['Fac'], 0.15, 0.004)

cornea = bpy.data.materials.new('cornea')
cornea.use_nodes = True
nt = cornea.node_tree
nt.nodes.clear()
out = nt.nodes.new('ShaderNodeOutputMaterial')
glass = nt.nodes.new('ShaderNodeBsdfGlass'); glass.inputs['Roughness'].default_value = 0.0; glass.inputs['IOR'].default_value = 1.376
clear = nt.nodes.new('ShaderNodeBsdfTransparent')
path = nt.nodes.new('ShaderNodeLightPath')
mix = nt.nodes.new('ShaderNodeMixShader')
nt.links.new(path.outputs['Is Shadow Ray'], mix.inputs['Fac'])     # light reaches the iris through the glass
nt.links.new(glass.outputs['BSDF'], mix.inputs[1]); nt.links.new(clear.outputs['BSDF'], mix.inputs[2])
nt.links.new(mix.outputs['Shader'], out.inputs['Surface'])

lid_mat, _ = principled('lid', hsl(args.hue, 0.6, 0.20), 0.5, sss=0.3, sss_scale=0.03, sheen=0.5)

for side, centre in zip((-1, 1), eye_centres):
    eb = bmesh.new()
    bmesh.ops.create_uvsphere(eb, u_segments=96, v_segments=96, radius=EYE_R)
    for v in eb.verts:
        x, y, z = v.co.x, -v.co.z, v.co.y            # pole to the front (-Y)
        r = math.hypot(x, z)
        if y < 0 and r < EYE_R * IRIS:               # iris: a slightly concave disc behind the cornea
            y = -EYE_R * cos_l + 0.035 * EYE_R * (1 - (r / (EYE_R * IRIS)) ** 2)
        v.co = (x, y, z)
    eye = obj_from_bm(f'eye{side}', eb)
    eye.data.materials.append(eye_mat)
    shell = ellipsoid(f'cornea{side}', (EYE_R * 1.012,) * 3, seg=96, rings=64)
    shell.data.materials.append(cornea)
    gaze = (cam_pos + Vector((side * 0.25, 0, 0.1)) - centre).normalized()
    for o in (eye, shell):
        o.location = centre
        o.rotation_euler = gaze.to_track_quat('-Y', 'Z').to_euler()

    def lid(name, fraction, upper):
        lb = bmesh.new()
        bmesh.ops.create_uvsphere(lb, u_segments=96, v_segments=64, radius=EYE_R * 1.05)
        limit = EYE_R * 1.05 * (1 - 2 * fraction)
        doomed = [v for v in lb.verts if (v.co.z < limit if upper else v.co.z > -limit)]
        bmesh.ops.delete(lb, geom=doomed, context='VERTS')
        o = obj_from_bm(name, lb)
        o.data.materials.append(lid_mat)
        sol = o.modifiers.new('solid', 'SOLIDIFY'); sol.thickness = 0.022; sol.offset = -1
        o.location = centre
        o.rotation_euler = (math.radians(-10 if upper else 8), side * E['lid_tilt'], 0)
        add_fur(o, 2500, 30, 0.07, comb=(0, 0, -0.2), radius=0.003, clump=0.3)
        return o

    if E['upper'] > 0.02:
        lid(f'lid_up{side}', E['upper'], True)
    if E['lower'] > 0.02:
        lid(f'lid_low{side}', E['lower'], False)

    # brow: a tuft of darker fur that stands out of the coat
    bx = side * (EYE_X + 0.02)
    bp, bn = surface(bx, EYE_Z + EYE_R + 0.12 + E['browz'], 0.09)
    brow = ellipsoid(f'brow{side}', (0.17, 0.035, 0.03), seg=32, rings=16)
    brow.location = bp
    brow.rotation_euler = (math.radians(-25), side * E['brow'] * 0.55, 0)   # > 0: inner ends up (worried)
    add_fur(brow, 2200, 30, 0.085, comb=(0, -0.3, 0.2), radius=0.0036, clump=0.5, material='fur_dark')

# ------------------------------------------------------------------ horns
for side in (-1, 1):
    h = loft_horn(f'horn{side}', 0.80, 0.175, 0.95, rings=48, seg=40)
    h.data.materials.append(horn_mat)
    if side < 0:
        h.scale.x = -1
    h.location = (side * 0.47, 0.06, 0.84)
    h.rotation_euler = (math.radians(6), side * math.radians(8), 0)

# ------------------------------------------------------------------ arms, feet, claws
def claw(parent, location, rotation, size, length):
    c = loft_horn('claw', length, size, 0.9, rings=14, seg=16, power=0.75)
    c.data.materials.append(claw_mat)
    c.parent = parent
    c.location = location
    c.rotation_euler = rotation
    return c


for side in (-1, 1):
    arm = ellipsoid(f'arm{side}', (0.19, 0.19, 0.34), offset=(0, 0, -0.27), seg=48, rings=32)
    add_fur(arm, 3200, 60, 0.15, comb=(0, 0, -0.15), clump=0.45)
    arm.location = (side * 0.84, -0.14, 0.02)
    arm.rotation_euler = (math.radians(-18 if E['arm'] < 1 else 12), -side * E['arm'], 0)
    for k in (-1, 0, 1):          # three little claws at the end of the paw
        claw(arm, (k * 0.09, -0.05 - 0.03 * (k == 0), -0.58), (math.pi - math.radians(12), 0, math.pi / 2 + k * 0.3), 0.07, 0.34)
for side in (-1, 1):
    foot = ellipsoid(f'foot{side}', (0.30, 0.36, 0.17), seg=48, rings=32)
    foot.location = (side * 0.45, -0.30, -1.08)
    foot.rotation_euler = (0, 0, side * math.radians(12))
    add_fur(foot, 3600, 60, 0.13, comb=(0, -0.2, -0.3), clump=0.45)
    for k in (-1, 0, 1):
        claw(foot, (k * 0.13, -0.31 + 0.03 * abs(k), -0.02), (math.radians(96), 0, math.pi / 2 + k * 0.2), 0.075, 0.34)

# ------------------------------------------------------------------ studio: backdrop, softboxes, camera
if not args.transparent:
    sb = bmesh.new()
    profile = [(-30.0, FLOOR_Z), (5.0, FLOOR_Z)]
    for i in range(1, 17):
        a = math.pi / 2 * i / 16
        profile.append((5.0 + 4.0 * math.sin(a), FLOOR_Z + 4.0 * (1 - math.cos(a))))
    profile.append((9.0, 30.0))
    left = [sb.verts.new((-40, y, z)) for y, z in profile]
    right = [sb.verts.new((40, y, z)) for y, z in profile]
    for i in range(len(profile) - 1):
        sb.faces.new((left[i], right[i], right[i + 1], left[i + 1]))
    backdrop = obj_from_bm('backdrop', sb)
    paper, _ = principled('paper', (0.80, 0.66, 0.50, 1), 0.9)
    backdrop.data.materials.append(paper)

world = bpy.data.worlds.new('world')
scene.world = world
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (1.0, 0.96, 0.92, 1)
world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.22


def softbox(name, loc, power, size, color=(1, 1, 1), target=(0, 0, 0.1)):
    d = bpy.data.lights.new(name, 'AREA')
    d.energy = power
    d.size = size
    d.color = color
    o = bpy.data.objects.new(name, d)
    scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()


softbox('key', (-5.0, -6.0, 5.5), 3200, 5.0, (1.0, 0.96, 0.90))
softbox('fill', (5.5, -5.0, 1.0), 700, 6.0, (0.90, 0.94, 1.0))
softbox('rim_right', (4.0, 5.0, 4.0), 4200, 2.5, (0.80, 0.90, 1.0))
softbox('rim_left', (-4.5, 4.5, 2.5), 2600, 2.5, (1.0, 0.86, 0.94))
softbox('top', (0.0, 1.0, 7.0), 1200, 4.0, (1.0, 0.98, 0.95))

cam_data = bpy.data.cameras.new('cam')
cam_data.lens = 85
cam = bpy.data.objects.new('cam', cam_data)
scene.collection.objects.link(cam)
cam.location = cam_pos
look = Vector((0.0, 0.0, 0.14))
cam.rotation_euler = (look - cam.location).to_track_quat('-Z', 'Y').to_euler()
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = (eye_centres[0] - cam.location).length - EYE_R
cam_data.dof.aperture_fstop = 1.3
scene.camera = cam

r = scene.render
r.engine = 'CYCLES'
cy = scene.cycles
cy.device = 'CPU'
if args.device == 'gpu':
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('OPTIX', 'CUDA', 'HIP', 'ONEAPI', 'METAL'):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == kind
                cy.device = 'GPU'
                break
        except Exception:
            continue
cy.samples = args.samples
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.02
cy.use_denoising = True
cy.max_bounces = 10
cy.transmission_bounces = 10
cy.transparent_max_bounces = 12
scene.cycles_curves.shape = 'RIBBONS'
scene.cycles_curves.subdivisions = 2
r.resolution_x = r.resolution_y = args.size
r.resolution_percentage = 100
r.film_transparent = args.transparent
r.image_settings.file_format = 'PNG'
r.image_settings.color_mode = 'RGBA' if args.transparent else 'RGB'
r.filepath = args.out
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Punchy'
bpy.ops.render.render(write_still=True)
print('RENDERED', args.out)
