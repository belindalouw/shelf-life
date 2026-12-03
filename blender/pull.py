# A brass card-catalogue label holder with a pull knob, after the user's reference photo.
# Renders the holder (with a blank card) and the knob separately, framed identically, so the page can "tug" the knob.
# Units are CSS px at phone size; the holder is 136 wide. Rendered at 4x.
# blender -b -P pull.py -- <outdir> <samples>
import bpy, bmesh, math, sys
from mathutils import Vector

args = sys.argv[sys.argv.index("--")+1:]
OUT, SAMPLES = args[0], int(args[1])
K = 4
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

def noisy(name, c0, c1, scale, rough=0.4, metal=0.0, ao_dark=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links; b = N["Principled BSDF"]
    tc = N.new("ShaderNodeTexCoord")
    n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = 10; n.inputs["Roughness"].default_value = 0.62
    L.new(tc.outputs["Object"], n.inputs["Vector"])
    r = N.new("ShaderNodeValToRGB"); L.new(n.outputs["Fac"], r.inputs[0])
    r.color_ramp.elements[0].position = 0.3; r.color_ramp.elements[0].color = (*c0, 1)
    r.color_ramp.elements[1].position = 0.7; r.color_ramp.elements[1].color = (*c1, 1)
    col = r.outputs[0]
    if ao_dark:
        ao = N.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 2.5; ao.samples = 8
        mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"
        fi = [s for s in mx.inputs if s.name == "Factor"][0]
        ai = [s for s in mx.inputs if s.name == "A" and s.type == "RGBA"][0]
        bi = [s for s in mx.inputs if s.name == "B" and s.type == "RGBA"][0]
        inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
        L.new(ao.outputs["AO"], inv.inputs[1]); L.new(inv.outputs[0], fi)
        L.new(col, ai); bi.default_value = (*ao_dark, 1)
        col = [s for s in mx.outputs if s.type == "RGBA"][0]
    L.new(col, b.inputs["Base Color"])
    rn = N.new("ShaderNodeTexNoise"); rn.inputs["Scale"].default_value = scale*0.5
    L.new(tc.outputs["Object"], rn.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = rough - 0.08; mr.inputs["To Max"].default_value = rough + 0.12
    L.new(rn.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs["Result"], b.inputs["Roughness"])
    b.inputs["Metallic"].default_value = metal
    return m

BRASS = noisy("brass", (0.36, 0.23, 0.08), (0.66, 0.47, 0.19), 0.35, rough=0.3, metal=1.0, ao_dark=(0.10, 0.06, 0.02))
DARK = noisy("slot", (0.05, 0.03, 0.012), (0.10, 0.06, 0.025), 1.0, rough=0.5, metal=1.0)
PAPER = noisy("card", (0.74, 0.67, 0.52), (0.90, 0.85, 0.72), 0.08, rough=0.85)

def sun(d, e, col, ang=10):
    l = bpy.data.lights.new("s", "SUN"); l.energy = e; l.color = col; l.angle = math.radians(ang)
    o = bpy.data.objects.new("s", l); sc.collection.objects.link(o)
    o.rotation_euler = Vector(d).normalized().to_track_quat("-Z", "Y").to_euler()
sun((0.32, 0.62, -0.72), 3.2, (1.0, 0.90, 0.76), 12)
sun((-0.45, 0.85, 0.15), 0.6, (0.80, 0.86, 1.0), 30)
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
N, L = w.node_tree.nodes, w.node_tree.links
tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sp.inputs[0])
mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -1; mr.inputs["From Max"].default_value = 1
L.new(sp.outputs[2], mr.inputs["Value"])
cr = N.new("ShaderNodeValToRGB"); L.new(mr.outputs[0], cr.inputs[0])
cr.color_ramp.elements[0].color = (0.03, 0.025, 0.02, 1); cr.color_ramp.elements[1].color = (1.0, 0.86, 0.66, 1); cr.color_ramp.elements[1].position = 0.8
L.new(cr.outputs[0], N["Background"].inputs[0]); N["Background"].inputs[1].default_value = 0.6

cd = bpy.data.cameras.new("cam"); cd.type = "ORTHO"; cd.clip_end = 2000
cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
TILT = math.radians(8)
cam.rotation_euler = (math.radians(90) - TILT, 0, 0)
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True
sc.render.film_transparent = True
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"
sc.render.image_settings.file_format = "WEBP"; sc.render.image_settings.color_mode = "RGBA"; sc.render.image_settings.quality = 92

def obj(bm, m, name="o", smooth=40):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); o.data.materials.append(m)
    if smooth: me.shade_smooth(); me.set_sharp_from_angle(angle=math.radians(smooth))
    return o
def bevel(o, w, seg=3, angle=40):
    md = o.modifiers.new("b", "BEVEL"); md.width = w; md.segments = seg; md.limit_method = "ANGLE"; md.angle_limit = math.radians(angle)
    return o
def slab(poly, y0, y1, m, bev=0.0):
    bm = bmesh.new()
    f = [bm.verts.new((x, y1, z)) for x, z in poly]; bm.faces.new(f)
    r = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    for v in [e for e in r["geom"] if isinstance(e, bmesh.types.BMVert)]: v.co.y = y0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = obj(bm, m, "slab", 30)
    if bev: bevel(o, bev)
    return o
def rrect(x0, x1, z0, z1, r, n=6):
    pts = []
    for cx, cz, a0 in ((x1 - r, z1 - r, 0), (x0 + r, z1 - r, 90), (x0 + r, z0 + r, 180), (x1 - r, z0 + r, 270)):
        pts += [(cx + r*math.cos(math.radians(a0 + 90*i/n)), cz + r*math.sin(math.radians(a0 + 90*i/n))) for i in range(n + 1)]
    return pts
def ellipse(cx, cz, rx, rz, n=36, a0=0, a1=360):
    return [(cx + rx*math.cos(math.radians(a0 + (a1 - a0)*i/n)), cz + rz*math.sin(math.radians(a0 + (a1 - a0)*i/n))) for i in range(n if a1 - a0 >= 360 else n + 1)]
def ball(x, y, z, r, m, s=(1, 1, 1)):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=18, radius=r)
    for v in bm.verts: v.co = Vector((x + v.co.x*s[0], y + v.co.y*s[1], z + v.co.z*s[2]))
    return obj(bm, m, "ball", 80)
def lathe_y(prof, m, at, seg=48, cap=True):
    """prof: (radius, depth toward the camera) spun round an axis that points at the camera."""
    bm = bmesh.new(); rings = []
    for r, d in prof:
        rings.append([bm.verts.new((at[0] + r*math.cos(2*math.pi*k/seg), at[1] - d, at[2] + r*math.sin(2*math.pi*k/seg))) for k in range(seg)])
    for a, b in zip(rings, rings[1:]):
        for k in range(seg): bm.faces.new((a[k], a[(k+1) % seg], b[(k+1) % seg], b[k]))
    if cap: bm.faces.new(rings[-1])
    return obj(bm, m, "lathe", 50)
holder = []
def keep(o): holder.append(o); return o
def screw(x, z, y=-3.0, r=1.7):
    holder.append(ball(x, y, z, r, BRASS, (1, 0.45, 1)))
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    c, s_ = math.cos(math.radians(35)), math.sin(math.radians(35))
    for v in bm.verts:
        lx, lz = v.co.x*r*1.7, v.co.z*0.42
        v.co = Vector((x + lx*c - lz*s_, y - r*0.42 + v.co.y*0.5, z + lx*s_ + lz*c))
    return obj(bm, DARK, "slotcut", 0)


# the frame round the card, with ears at the sides and a crest on top
outer = keep(slab(rrect(-55, 55, -53, -7, 5), -3.0, 0, BRASS, 1.1))
cut = slab(rrect(-47, 47, -46, -14, 2.5), -6, 2, BRASS)
bo = outer.modifiers.new("cut", "BOOLEAN"); bo.object = cut; bo.operation = "DIFFERENCE"; bo.solver = "EXACT"
outer.modifiers.move(len(outer.modifiers) - 1, 0); cut.hide_render = True; cut.hide_viewport = True
for sx in (-1, 1):
    keep(slab(ellipse(sx*58.5, -30, 6.5, 10.5), -2.4, 0, BRASS, 0.8))
    keep(screw(sx*60, -30, -2.4))
keep(slab([(12, -7.5)] + ellipse(0, -8.5, 12, 9.5, 24, 0, 180) + [(-12, -7.5)], -2.4, 0, BRASS, 0.8))
keep(screw(0, -4.0, -2.4, 1.5))
for sx in (-1, 1):
    for z in (-10.5, -49.5): keep(screw(sx*51, z, -3.0, 1.45))
# the card, set back inside the frame
keep(slab(rrect(-47.6, 47.6, -46.6, -13.4, 1.5), -1.0, 0.2, PAPER))
# a scalloped bracket down to the knob's rose
keep(slab([(-24, -52), (24, -52), (19, -56), (14, -58.5), (11, -61), (-11, -61), (-14, -58.5), (-19, -56)], -2.0, 0, BRASS, 0.6))
rose = keep(slab(ellipse(0, -78, 17.5, 17.5, 48), -2.4, 0, BRASS, 0.9))
for sx in (-1, 1):
    keep(slab(ellipse(sx*20, -78, 5.5, 5.5, 24), -2.0, 0, BRASS, 0.6)); keep(screw(sx*21, -78, -2.0, 1.4))
keep(lathe_y([(13.6, 2.4), (13.0, 3.2), (12.4, 2.4)], BRASS, (0, 0, -78), cap=False))

# the knob: a neck and a round pull
knob = [lathe_y([(5.0, 2.0), (4.2, 4.0), (3.6, 7.0), (4.6, 9.0)], BRASS, (0, 0, -78))]
knob.append(ball(0, -18.0, -78, 11.5, BRASS))

# shadows fall on the case behind
bm = bmesh.new()
vs = [bm.verts.new(c) for c in ((-120, 0.3, -140), (120, 0.3, -140), (120, 0.3, 40), (-120, 0.3, 40))]; bm.faces.new(vs)
catch = obj(bm, PAPER, "catch", 0); catch.is_shadow_catcher = True

# frame both renders identically
bpy.context.view_layer.update()
mw = cam.matrix_world.inverted(); xs, ys = [], []
for o in holder + knob:
    dg = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    for v in dg.to_mesh().vertices:
        p = mw @ (o.matrix_world @ v.co); xs.append(p.x); ys.append(p.y)
    dg.to_mesh_clear()
pad = 3
x0, x1, y0, y1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad + 2
W, H = x1 - x0, y1 - y0
def to_pct(pt):
    p = mw @ Vector(pt); return (100*(p.x - x0)/W, 100*(y1 - p.y)/H)
c0, c1, kc = to_pct((-47, -0.4, -14)), to_pct((47, -0.4, -46)), to_pct((0, -18, -78))
print(f"SIZE {W:.1f} x {H:.1f} css px; card left {c0[0]:.2f}% top {c0[1]:.2f}% right {100 - c1[0]:.2f}% bottom {100 - c1[1]:.2f}%; knob centre {kc[0]:.2f}% {kc[1]:.2f}%", flush=True)
cam.location = cam.matrix_world @ Vector(((x0 + x1)/2, (y0 + y1)/2, 0))
cam.location -= cam.matrix_world.to_quaternion() @ Vector((0, 0, -400))
cd.ortho_scale = max(W, H)
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = round(W*K), round(H*K), 100

# 1: the holder, with the knob casting its shadow but not drawn
for o in knob: o.visible_camera = False
sc.render.filepath = f"{OUT}/pull.webp"; bpy.ops.render.render(write_still=True); print("rendered pull", flush=True)
# 2: the knob alone
for o in knob: o.visible_camera = True
for o in holder: o.visible_camera = False
catch.hide_render = True
sc.render.filepath = f"{OUT}/pull-knob.webp"; bpy.ops.render.render(write_still=True); print("rendered pull-knob", flush=True)
