# Renders carved walnut-and-gold bookcase pieces, front-on, with transparent backgrounds.
# 1 unit = 1 CSS pixel; images come out at 3x.
# blender -b -P carve.py -- <outdir> <samples> [only]
import bpy, bmesh, math, sys
from mathutils import Vector

args = sys.argv[sys.argv.index("--")+1:]
OUT, SAMPLES = args[0], int(args[1])
ONLY = args[2] if len(args) > 2 else None
K = 3

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# ---------- materials ----------
def principled(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    return m, m.node_tree.nodes, m.node_tree.links, m.node_tree.nodes["Principled BSDF"]

WAL, N, L, b = principled("walnut")
tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.25, 0.25, 0.06)
L.new(tc.outputs["Object"], mp.inputs[0])
wv = N.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 3.0; wv.inputs["Distortion"].default_value = 6; wv.inputs["Detail"].default_value = 4
L.new(mp.outputs[0], wv.inputs[0])
ramp = N.new("ShaderNodeValToRGB"); L.new(wv.outputs["Fac"], ramp.inputs[0])
ramp.color_ramp.elements[0].color = (0.030, 0.014, 0.007, 1); ramp.color_ramp.elements[1].color = (0.085, 0.042, 0.020, 1)
L.new(ramp.outputs[0], b.inputs["Base Color"])
b.inputs["Roughness"].default_value = 0.42
b.inputs["Coat Weight"].default_value = 0.5; b.inputs["Coat Roughness"].default_value = 0.12

GOLD, N, L, b = principled("gold")
b.inputs["Base Color"].default_value = (1.0, 0.70, 0.33, 1); b.inputs["Metallic"].default_value = 1.0; b.inputs["Roughness"].default_value = 0.27

# ---------- light: two suns and a sky that is bright overhead, so gold has something to reflect ----------
def sun(d, e, col):
    l = bpy.data.lights.new("s", "SUN"); l.energy = e; l.color = col; l.angle = math.radians(8)
    o = bpy.data.objects.new("s", l); sc.collection.objects.link(o)
    o.rotation_euler = Vector(d).normalized().to_track_quat("-Z", "Y").to_euler()
sun((0.35, 0.55, -0.75), 3.2, (1.0, 0.93, 0.82))
sun((-0.3, 0.8, 0.45), 0.7, (1.0, 0.75, 0.5))
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
N, L = w.node_tree.nodes, w.node_tree.links
tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sp.inputs[0])
mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -1; mr.inputs["From Max"].default_value = 1
L.new(sp.outputs[2], mr.inputs["Value"])
cr = N.new("ShaderNodeValToRGB"); L.new(mr.outputs[0], cr.inputs[0])
cr.color_ramp.elements[0].color = (0.02, 0.015, 0.012, 1); cr.color_ramp.elements[1].color = (0.9, 0.8, 0.65, 1)
L.new(cr.outputs[0], N["Background"].inputs[0]); N["Background"].inputs[1].default_value = 0.8

cd = bpy.data.cameras.new("cam"); cd.type = "ORTHO"
cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
cam.rotation_euler = (math.radians(90), 0, 0)

sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True
sc.render.film_transparent = True
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"
sc.render.image_settings.file_format = "WEBP"; sc.render.image_settings.color_mode = "RGBA"; sc.render.image_settings.quality = 88

# ---------- building blocks ----------
built = []
def keep(o, m, smooth=False, bevel=0):
    o.data.materials.append(m)
    if smooth:
        for p in o.data.polygons: p.use_smooth = True
    if bevel:
        md = o.modifiers.new("b", "BEVEL"); md.width = bevel; md.segments = 2; md.limit_method = "NONE"
    built.append(o); return o
def box(x0, x1, y0, y1, z0, z1, m=WAL, bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0+x1)/2, (y0+y1)/2, (z0+z1)/2))
    o = bpy.context.object; o.scale = (x1-x0, y1-y0, z1-z0); bpy.ops.object.transform_apply(scale=True)
    return keep(o, m, bevel=bevel)
def ball(x, y, z, r, m=GOLD, s=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=10, radius=r, location=(x, y, z))
    o = bpy.context.object; o.scale = s; return keep(o, m, smooth=True)
def rod_x(x0, x1, y, z, r, m=GOLD):
    bpy.ops.mesh.primitive_cylinder_add(vertices=18, radius=r, depth=x1-x0, location=((x0+x1)/2, y, z), rotation=(0, math.pi/2, 0))
    return keep(bpy.context.object, m, smooth=True)
def rod_z(x, y, z0, z1, r, m=GOLD):
    bpy.ops.mesh.primitive_cylinder_add(vertices=18, radius=r, depth=z1-z0, location=(x, y, (z0+z1)/2))
    return keep(bpy.context.object, m, smooth=True)
def ring(x, y, z, R, r, m=GOLD):
    bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, major_segments=28, minor_segments=10, location=(x, y, z), rotation=(math.pi/2, 0, 0))
    return keep(bpy.context.object, m, smooth=True)
def profile(pts, x0, x1, m=WAL):
    bm = bmesh.new(); prev = None
    for (y, z) in pts:
        a = bm.verts.new((x0, y, z)); c = bm.verts.new((x1, y, z))
        if prev: bm.faces.new((prev[0], prev[1], c, a))
        prev = (a, c)
    me = bpy.data.meshes.new("p"); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("p", me); sc.collection.objects.link(o)
    return keep(o, m, smooth=True)
def ogee(z0, z1, ya, yb, n=14):
    return [(ya + (yb-ya)*(1-math.cos(math.pi*t/n))/2, z0 + (z1-z0)*t/n) for t in range(n+1)]
def slab(poly, y0, y1, m=WAL):
    bm = bmesh.new()
    f = [bm.verts.new((x, y1, z)) for x, z in poly]; bm.faces.new(f)
    r = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    for v in [e for e in r["geom"] if isinstance(e, bmesh.types.BMVert)]: v.co.y = y0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new("s"); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("s", me); sc.collection.objects.link(o)
    return keep(o, m)
def tube(pts, r, m=GOLD):
    cu = bpy.data.curves.new("c", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = 4
    s = cu.splines.new("POLY"); s.points.add(len(pts)-1)
    for p, (x, y, z) in zip(s.points, pts): p.co = (x, y, z, 1)
    o = bpy.data.objects.new("c", cu); sc.collection.objects.link(o); o.data.materials.append(m); built.append(o); return o
def rosette(x, y, z, r, petals=8, m=GOLD):
    ball(x, y-0.4, z, r*0.55, m, (1, 0.7, 1))
    for i in range(petals):
        a = 2*math.pi*i/petals
        ball(x + math.cos(a)*r*0.95, y, z + math.sin(a)*r*0.95, r*0.42, m, (1, 0.6, 1))

def render(name, cx, cz, W, H):
    if ONLY and ONLY != name: clear(); return
    cam.location = (cx, -200, cz); cd.ortho_scale = max(W, H)
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = int(W*K), int(H*K), 100
    sc.render.filepath = f"{OUT}/nc-{name}.webp"
    bpy.ops.render.render(write_still=True); print("rendered", name)
    clear()
def clear():
    for o in built: bpy.data.objects.remove(o, do_unlink=True)
    built.clear()

# ---------- the cornice along the top (tiles every 60) ----------
box(-70, 130, 0, 4, 0, 30)
box(-70, 130, -2.6, 0, 0, 4)
for k in range(-24, 44): ball(k*3, -2.7, 2, 1.25)
box(-70, 130, -2, 0, 4, 12)
rod_x(-70, 130, -2.2, 4.4, 0.5); rod_x(-70, 130, -2.2, 11.6, 0.5)
for k in range(-3, 5):
    rosette(15 + 30*k, -2.6, 8, 2.6)
    ball(30*k, -2.4, 8, 0.8, GOLD, (5.5, 0.6, 1)); ball(30*k - 6.5, -2.4, 8, 0.7); ball(30*k + 6.5, -2.4, 8, 0.7)
box(-70, 130, -3, 0, 12, 18)
for k in range(-12, 22): box(3 + 6*k - 1.7, 3 + 6*k + 1.7, -5.2, -3, 12.5, 17.6, WAL, 0.3)
rod_x(-70, 130, -5.4, 18.3, 0.7)
profile(ogee(18.9, 26, -5.4, -9.6), -70, 130)
box(-70, 130, -10.6, 0, 26, 30, WAL, 0.5)
rod_x(-70, 130, -10.7, 26.6, 0.45)
for k in range(-28, 52): ball(k*2.5, -10.7, 28.3, 0.55)
render("cornice", 30, 15, 60, 30)

# ---------- the plinth along the bottom (tiles every 40) ----------
box(-50, 90, 0, 3, 0, 24)
box(-50, 90, -4, 0, 0, 15, WAL, 0.4)
for k in range(-2, 4):
    box(40*k + 4, 40*k + 36, -5, -3.5, 3, 12, WAL, 0.5)
    ball(40*k + 20, -5.3, 7.5, 1.6, GOLD, (2.2, 0.6, 1)); ball(40*k + 20, -5.4, 7.5, 0.9)
    rosette(40*k, -4.4, 7.5, 1.8, 6)
rod_x(-50, 90, -4.2, 15.3, 0.6)
profile(ogee(15.8, 21.2, -4.2, -2.2), -50, 90)
for k in range(-20, 37): ball(k*2.5, -2.5, 21.7, 0.8)
box(-50, 90, -2, 0, 22.5, 24)
render("base", 20, 12, 40, 24)

# ---------- pilaster shaft (tiles every 40 up and down) ----------
box(0, 5, -3, 0, -60, 100, WAL, 0.5); box(17, 22, -3, 0, -60, 100, WAL, 0.5)
box(5, 17, -1.4, 0, -60, 100)
rod_z(5.6, -1.6, -60, 100, 0.55); rod_z(16.4, -1.6, -60, 100, 0.55); rod_z(11, -1.7, -60, 100, 0.45)
for k in range(-2, 4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(11, -2.2, 20 + 40*k), rotation=(0, math.radians(45), 0))
    o = bpy.context.object; o.scale = (3.4, 1.2, 3.4); keep(o, GOLD, bevel=0.3)
    ball(11, -2.3, 40*k, 1.2); ball(11, -2.1, 40*k + 10, 0.65); ball(11, -2.1, 40*k + 30, 0.65)
render("shaft", 11, 20, 22, 40)

# ---------- pilaster capital ----------
rod_x(0, 22, -3.2, 1.2, 1.1)
box(1, 21, -3, 0, 2.4, 15.2, WAL, 0.4)
ball(5, -3.4, 7.2, 2, GOLD, (0.85, 0.5, 2.0)); ball(11, -3.6, 7.6, 2, GOLD, (0.95, 0.5, 2.2)); ball(17, -3.4, 7.2, 2, GOLD, (0.85, 0.5, 2.0))
ball(8, -3.5, 11.8, 1.6, GOLD, (0.7, 0.45, 1.3)); ball(14, -3.5, 11.8, 1.6, GOLD, (0.7, 0.45, 1.3))
ring(3.4, -3.6, 13.4, 2.1, 0.7); ring(18.6, -3.6, 13.4, 2.1, 0.7); ball(3.4, -3.6, 13.4, 0.8); ball(18.6, -3.6, 13.4, 0.8)
box(0, 22, -4.8, 0, 15.6, 19.6, WAL, 0.4)
rod_x(0, 22, -4.9, 19.9, 0.5)
box(0, 22, -3.6, 0, 20.3, 26, WAL, 0.3)
for k in range(8): ball(1.375 + 2.75*k, -3.7, 23.2, 0.75)
render("capital", 11, 13, 22, 26)

# ---------- pilaster foot ----------
box(0, 22, -4.6, 0, 0, 8, WAL, 0.5)
ball(11, -4.8, 4, 1.4, GOLD, (1.6, 0.6, 1.6))
rod_x(0, 22, -3.6, 9.3, 1.3)
box(0, 22, -2.8, 0, 10.5, 13)
rod_x(0, 22, -2.9, 13.8, 0.9, WAL)
rod_x(0, 22, -3.0, 15.1, 0.5)
box(0, 22, -3, 0, 15.6, 20, WAL, 0.3)
render("foot", 11, 10, 22, 20)

# ---------- the arch corners over each shelf ----------
def spandrel(mirror):
    S = 44
    fx = (lambda x: S - x) if mirror else (lambda x: x)
    arc = [(S + S*math.cos(math.radians(a)), S*math.sin(math.radians(a))) for a in range(180, 89, -5)]
    poly = [(fx(0), S)] + [(fx(x), z) for x, z in arc]
    if mirror: poly = poly[::-1]
    slab(poly, -3, 0)
    tube([(fx(S + (S+0.6)*math.cos(math.radians(a))), -3.1, (S+0.6)*math.sin(math.radians(a))) for a in range(184, 86, -3)], 0.9)
    tube([(fx(S + (S+5)*math.cos(math.radians(a))), -3.1, (S+5)*math.sin(math.radians(a))) for a in range(190, 80, -3)], 0.35)
    cx, cz = fx(9), 35
    ball(cx, -3.4, cz, 1.6)
    for a in (0, 90, 180, 270): ball(cx + math.cos(math.radians(a))*3.2, -3.2, cz + math.sin(math.radians(a))*3.2, 1.3, GOLD, (1.3 if a in (0, 180) else 0.6, 0.5, 0.6 if a in (0, 180) else 1.3))
    for a in (45, 135, 225, 315): ball(cx + math.cos(math.radians(a))*3.0, -3.2, cz + math.sin(math.radians(a))*3.0, 0.55)
spandrel(False); render("spandrel-l", 22, 22, 44, 44)
spandrel(True); render("spandrel-r", 22, 22, 44, 44)

# ---------- keystone ----------
slab([(2, 22), (24, 22), (18.5, 2), (7.5, 2)], -3.6, 0)
tube([(2.6, -3.7, 21.4), (18.1, -3.7, 2.6), (7.9, -3.7, 2.6), (23.4, -3.7, 21.4)], 0.01)  # placeholder removed below
built[-1].hide_render = True
for (a, c) in (((2.6, 21.6), (7.9, 2.5)), ((23.4, 21.6), (18.1, 2.5)), ((7.9, 2.5), (18.1, 2.5))):
    tube([(a[0], -3.7, a[1]), (c[0], -3.7, c[1])], 0.45)
rosette(13, -3.8, 13.5, 2.6, 8)
ball(13, -3.8, 5.6, 1.1, GOLD, (1, 0.6, 1.5))
render("keystone", 13, 11, 26, 22)
