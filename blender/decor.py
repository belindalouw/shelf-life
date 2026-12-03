# Lamplit study decor, rendered: banker's lamp (on and off), brass candlestick, a stack of old books, an hourglass.
# Units are centimetres. Each piece is framed tightly, viewed from slightly above, transparent background, 3x.
# blender -b -P decor.py -- <outdir> <samples> [only,...]
import bpy, bmesh, math, sys
from mathutils import Vector

args = sys.argv[sys.argv.index("--")+1:]
OUT, SAMPLES = args[0], int(args[1])
ONLY = set(args[2].split(",")) if len(args) > 2 else None
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

def mat(name, col, rough=0.5, metal=0.0, coat=0.0, trans=0.0, ior=1.45, emit=None, estr=0.0, alpha=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal; b.inputs["Coat Weight"].default_value = coat
    b.inputs["Transmission Weight"].default_value = trans; b.inputs["IOR"].default_value = ior
    if emit: b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = estr
    return m
def noisy(name, c0, c1, scale=2.0, rough=0.5, metal=0.0, coat=0.0, stretch=(1, 1, 1)):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links; b = N["Principled BSDF"]
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = stretch
    L.new(tc.outputs["Object"], mp.inputs[0])
    n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = 8
    L.new(mp.outputs[0], n.inputs["Vector"])
    r = N.new("ShaderNodeValToRGB"); L.new(n.outputs["Fac"], r.inputs[0])
    r.color_ramp.elements[0].position = 0.3; r.color_ramp.elements[0].color = (*c0, 1)
    r.color_ramp.elements[1].position = 0.7; r.color_ramp.elements[1].color = (*c1, 1)
    L.new(r.outputs[0], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal; b.inputs["Coat Weight"].default_value = coat
    return m

BRASS = noisy("brass", (0.42, 0.27, 0.09), (0.70, 0.50, 0.20), 3, rough=0.28, metal=1.0)
DARKBRASS = noisy("dbrass", (0.22, 0.14, 0.05), (0.42, 0.28, 0.10), 4, rough=0.38, metal=1.0)
GREEN = mat("green glass", (0.010, 0.11, 0.035), rough=0.06, coat=1.0)
GREEN_ON = mat("green glass lit", (0.010, 0.11, 0.035), rough=0.06, coat=1.0, emit=(0.04, 0.50, 0.16), estr=0.22)
OPAL = mat("opal", (0.92, 0.90, 0.84), rough=0.3)
OPAL_ON = mat("opal on", (0.95, 0.92, 0.85), rough=0.3, emit=(1.0, 0.86, 0.62), estr=2.5)
BULB_ON = mat("bulb on", (1, 1, 1), emit=(1.0, 0.82, 0.55), estr=60)
BULB_OFF = mat("bulb off", (0.85, 0.85, 0.82), rough=0.1, trans=0.6)
WAX = mat("wax", (0.86, 0.80, 0.66), rough=0.45)
WICK = mat("wick", (0.02, 0.018, 0.015), rough=0.8)
GLASS = mat("glass", (0.97, 0.97, 0.95), rough=0.02, trans=1.0, ior=1.45)
SAND = noisy("sand", (0.55, 0.40, 0.22), (0.78, 0.62, 0.38), 40, rough=0.9)
WOOD = noisy("wood", (0.05, 0.025, 0.012), (0.14, 0.075, 0.035), 3, rough=0.35, coat=0.5, stretch=(1, 1, 6))
GILT = mat("gilt", (0.83, 0.62, 0.26), rough=0.3, metal=1.0)
PAGES = noisy("pages", (0.70, 0.62, 0.47), (0.86, 0.80, 0.66), 30, rough=0.8, stretch=(1, 1, 30))
def leather(name, c):
    return noisy(name, tuple(v*0.45 for v in c), tuple(v*0.8 for v in c), 14, rough=0.62, coat=0.1)

def sun(d, e, col, ang=10):
    l = bpy.data.lights.new("s", "SUN"); l.energy = e; l.color = col; l.angle = math.radians(ang)
    o = bpy.data.objects.new("s", l); sc.collection.objects.link(o)
    o.rotation_euler = Vector(d).normalized().to_track_quat("-Z", "Y").to_euler()
sun((0.32, 0.62, -0.72), 3.0, (1.0, 0.90, 0.76), 12)
sun((-0.5, 0.8, 0.2), 0.5, (0.80, 0.86, 1.0), 30)
sun((0.2, -0.6, -0.5), 0.9, (1.0, 0.85, 0.65), 40)       # a warm rim from behind
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
N, L = w.node_tree.nodes, w.node_tree.links
tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sp.inputs[0])
mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -1; mr.inputs["From Max"].default_value = 1
L.new(sp.outputs[2], mr.inputs["Value"])
cr = N.new("ShaderNodeValToRGB"); L.new(mr.outputs[0], cr.inputs[0])
cr.color_ramp.elements[0].color = (0.03, 0.025, 0.02, 1); cr.color_ramp.elements[1].color = (1.0, 0.88, 0.70, 1); cr.color_ramp.elements[1].position = 0.8
L.new(cr.outputs[0], N["Background"].inputs[0]); N["Background"].inputs[1].default_value = 0.7

cd = bpy.data.cameras.new("cam"); cd.type = "ORTHO"
cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
TILT = math.radians(8)
cam.rotation_euler = (math.radians(90) - TILT, 0, 0)
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True
sc.render.film_transparent = True; sc.cycles.film_transparent_glass = True
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"
sc.render.image_settings.file_format = "WEBP"; sc.render.image_settings.color_mode = "RGBA"; sc.render.image_settings.quality = 90

built = []
def obj(bm, m, name="o", smooth=True):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    if isinstance(m, list):
        for x in m: o.data.materials.append(x)
    else: o.data.materials.append(m)
    if smooth: me.shade_smooth(); me.set_sharp_from_angle(angle=math.radians(40))
    built.append(o); return o
def lathe(prof, m, seg=48, at=(0, 0, 0)):
    """prof: (radius, height) from bottom to top, spun round the vertical axis."""
    bm = bmesh.new(); rings = []
    for r, z in prof:
        rings.append([bm.verts.new((at[0] + r*math.cos(2*math.pi*k/seg), at[1] + r*math.sin(2*math.pi*k/seg), at[2] + z)) for k in range(seg)])
    for a, b in zip(rings, rings[1:]):
        for k in range(seg): bm.faces.new((a[k], a[(k+1) % seg], b[(k+1) % seg], b[k]))
    if prof[0][0] > 0: bm.faces.new(rings[0][::-1])
    if prof[-1][0] > 0: bm.faces.new(rings[-1])
    return obj(bm, m)
def rbox(cx, cy, cz, sx, sy, sz, m, bev=0.3, rot=0):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        x, y, z = v.co.x*sx, v.co.y*sy, v.co.z*sz
        c, s = math.cos(rot), math.sin(rot)
        v.co = Vector((cx + x*c - y*s, cy + x*s + y*c, cz + z))
    o = obj(bm, m, smooth=False)
    if bev:
        md = o.modifiers.new("b", "BEVEL"); md.width = bev; md.segments = 4; md.limit_method = "NONE"
        o.data.shade_smooth(); o.data.set_sharp_from_angle(angle=math.radians(50))
    return o
def cyl(x, y, z0, z1, r, m, seg=32):
    return lathe([(r, 0), (r, z1 - z0)], m, seg, (x, y, z0))
def ball(x, y, z, r, m):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=14, radius=r)
    for v in bm.verts: v.co += Vector((x, y, z))
    return obj(bm, m)
def rod(p0, p1, r, m, seg=20):
    p0, p1 = Vector(p0), Vector(p1); d = p1 - p0
    o = lathe([(r, 0), (r, d.length)], m, seg)
    o.rotation_euler = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_euler(); o.location = p0
    return o

def render(name, px_per_cm, extra=None):
    """Frame everything that renders, tightly, and write name.webp. Returns cm->viewBox mapping for overlays."""
    if ONLY and name not in ONLY: clear(); return
    bpy.context.view_layer.update()
    mw = cam.matrix_world.inverted()
    xs, ys = [], []
    for o in built:
        if o.hide_render or o.type != "MESH" or not o.visible_camera: continue
        dg = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
        for v in dg.to_mesh().vertices:
            p = mw @ (o.matrix_world @ v.co); xs.append(p.x); ys.append(p.y)
        dg.to_mesh_clear()
    pad = 0.6
    x0, x1, y0, y1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
    W, H = x1 - x0, y1 - y0
    mw0 = mw.copy()
    cam.location = cam.matrix_world @ Vector(((x0 + x1)/2, (y0 + y1)/2, 0))
    cam.location -= cam.matrix_world.to_quaternion() @ Vector((0, 0, -300))   # stand well back; nothing gets clipped
    cd.clip_end = 2000
    cd.ortho_scale = max(W, H)
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = round(W*px_per_cm), round(H*px_per_cm), 100
    sc.render.filepath = f"{OUT}/{name}.webp"
    bpy.ops.render.render(write_still=True)
    vb = (W*px_per_cm/3, H*px_per_cm/3)
    info = f"rendered {name} viewBox {vb[0]:.1f} x {vb[1]:.1f}"
    if extra:
        p = mw0 @ Vector(extra)
        info += f"  point at {(p.x - x0)*px_per_cm/3:.1f},{(y1 - p.y)*px_per_cm/3:.1f}"
    print(info, flush=True)
    clear()
def clear():
    for o in built: bpy.data.objects.remove(o, do_unlink=True)
    built.clear()
    for l in [o for o in sc.objects if o.type == "LIGHT" and o.name.startswith("lamp")]: bpy.data.objects.remove(l, do_unlink=True)

# ---------------------------------------------------------------- banker's lamp
def bankers(on):
    rbox(0, 0, 1.0, 17, 10.5, 2.0, BRASS, 0.7)
    rbox(0, 0, 2.5, 12.5, 7.0, 1.0, BRASS, 0.4)
    lathe([(1.6, 0), (1.6, 0.4), (0.9, 1.2), (0.6, 2.0), (0.6, 2.2)], BRASS, at=(0, 0, 3.0))
    cyl(0, 0, 5.0, 23.5, 0.55, BRASS)
    for z in (9, 16): lathe([(0.55, 0), (0.95, 0.5), (0.95, 0.9), (0.55, 1.4)], BRASS, at=(0, 0, z))
    # the bracket that carries the shade at both ends
    rod((-9.5, 0, 23.5), (9.5, 0, 23.5), 0.42, BRASS)
    for sx in (-1, 1):
        rod((sx*9.5, 0, 23.5), (sx*10.6, -0.6, 26.4), 0.42, BRASS); ball(sx*9.5, 0, 23.5, 0.6, BRASS)
    # the shade: a half cylinder of green cased glass, white inside, tipped toward the reader
    R, Lh, seg = 6.3, 11.0, 40
    bm = bmesh.new(); rows = []
    for i in range(seg + 1):
        a = math.radians(-8) + math.radians(196)*i/seg
        rows.append((bm.verts.new((-Lh, R*math.cos(a), R*math.sin(a))), bm.verts.new((Lh, R*math.cos(a), R*math.sin(a)))))
    for (a0, a1), (b0, b1) in zip(rows, rows[1:]): bm.faces.new((a0, a1, b1, b0))
    sh = obj(bm, [OPAL_ON if on else OPAL, GREEN_ON if on else GREEN], "shade")
    so = sh.modifiers.new("s", "SOLIDIFY"); so.thickness = 0.3; so.material_offset = 1; so.offset = 1
    sh.location = (0, 0, 25.6); sh.rotation_euler = (math.radians(16), 0, 0)
    for sx in (-1, 1):
        bm = bmesh.new(); pts = [bm.verts.new((0, (R + 0.35)*math.cos(math.radians(-10) + math.radians(200)*k/30), (R + 0.35)*math.sin(math.radians(-10) + math.radians(200)*k/30))) for k in range(31)]
        bm.faces.new(pts)
        r = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
        for v in [e for e in r["geom"] if isinstance(e, bmesh.types.BMVert)]: v.co.x = 0.35
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        cap = obj(bm, BRASS, "cap"); cap.location = (sx*(Lh + 0.05) - (0.35 if sx > 0 else 0), 0, 25.6); cap.rotation_euler = (math.radians(16), 0, 0)
    ball(0, -1.0, 25.4, 1.5, BULB_ON if on else BULB_OFF)
    if on:
        l = bpy.data.lights.new("lamp", "POINT"); l.energy = 5200; l.color = (1.0, 0.8, 0.55); l.shadow_soft_size = 1.2
        lo = bpy.data.objects.new("lamp", l); lo.location = (0, -1.4, 24.6); sc.collection.objects.link(lo)
    # pull chain on the right
    for k in range(13): ball(7.5, -4.2 + k*0.0, 21.9 - k*0.42, 0.17, DARKBRASS)
    lathe([(0.01, 0), (0.42, 0.25), (0.42, 0.75), (0.01, 1.0)], BRASS, at=(7.5, -4.2, 15.6))
bankers(True); render("lamp-on", 13.0)
bankers(False); render("lamp-off", 13.0)

# ---------------------------------------------------------------- candlestick
def candlestick():
    lathe([(0.01, 0), (5.2, 0), (5.4, 0.4), (5.2, 0.9), (4.0, 1.1), (1.6, 1.6), (1.2, 2.2), (1.7, 2.9), (1.2, 3.6), (0.95, 5.5),
           (1.4, 6.2), (0.95, 6.9), (1.0, 8.6), (1.9, 9.0), (2.4, 9.6), (2.4, 10.0), (1.5, 10.1), (0.01, 10.1)], BRASS)
    lathe([(1.25, 0), (1.25, 10.6), (1.1, 11.0), (0.6, 11.15), (0.01, 11.2)], WAX, at=(0, 0, 10.0))
    rod((0, 0, 21.0), (0.15, 0, 22.0), 0.09, WICK)
candlestick(); render("candlestick", 20.0, extra=(0.15, 0, 22.0))

# ---------------------------------------------------------------- a stack of old books, spines to the front
def tomes():
    spec = [(0, 26, 18, 4.2, (0.30, 0.05, 0.035), 0.03), (4.2, 23, 16.5, 3.6, (0.05, 0.16, 0.09), -0.06), (7.8, 21, 15, 3.0, (0.20, 0.10, 0.04), 0.05)]
    for z, L, D, T, col, rot in spec:
        lm = leather(f"lea{z}", col)
        rbox(0.4*math.sin(z), 0, z + T/2, L, D, T, lm, 0.5, rot)
        rbox(0.4*math.sin(z) + 0.3, 0.4, z + T/2, L - 0.5, D - 0.6, T - 0.7, PAGES, 0.05, rot)
        for gx in (-L/2 + 2.5, L/2 - 2.5, -L/2 + 6.0, L/2 - 6.0):
            c, s = math.cos(rot), math.sin(rot)
            x, y = gx*c - (-D/2)*s + 0.4*math.sin(z), gx*s + (-D/2)*c
            rbox(x, y - 0.06, z + T/2, 0.5, 0.2, T*0.92, GILT, 0.06, rot)
        c, s = math.cos(rot), math.sin(rot)
        rbox(0.4*math.sin(z) - (-D/2)*s, (-D/2)*c - 0.08, z + T/2, L*0.22, 0.16, T*0.42, DARKBRASS, 0.05, rot)
tomes(); render("tomes", 11.0)

# ---------------------------------------------------------------- hourglass
def hourglass():
    lathe([(4.6, 0), (4.8, 0.3), (4.8, 1.0), (4.3, 1.3)], WOOD); lathe([(4.3, 0), (4.8, 0.3), (4.8, 1.0), (4.6, 1.3)], WOOD, at=(0, 0, 18.7))
    for k in range(3):
        a = 2*math.pi*k/3 + 0.5
        x, y = 3.9*math.cos(a), 3.9*math.sin(a)
        lathe([(0.45, 0), (0.6, 0.6), (0.38, 1.6), (0.38, 15.8), (0.6, 16.8), (0.45, 17.4)], WOOD, at=(x, y, 1.3))
    prof = []
    for i in range(41):
        t = i/40; z = 1.3 + 17.4*t
        r = 0.32 + 3.1*abs(math.sin(math.pi*t*2))**0.85 if t not in (0, 1) else 2.6
        prof.append((r, z - 0) )
    prof = [(max(0.32, 0.32 + 3.1*(abs(math.sin(math.pi*min(1, max(0, (z - 1.3)/17.4)*2)))**0.85)), z) for r, z in prof]
    g = lathe(prof, GLASS, 48)
    so = g.modifiers.new("s", "SOLIDIFY"); so.thickness = 0.12
    lathe([(2.9, 0), (2.4, 1.2), (1.3, 2.4), (0.3, 3.2), (0.05, 3.3)], SAND, at=(0, 0, 1.5))
    lathe([(0.3, 0), (1.1, 1.0), (2.0, 2.0), (2.5, 2.7), (0.01, 2.75)], SAND, at=(0, 0, 9.4))
    rod((0, 0, 4.7), (0, 0, 10.05), 0.06, SAND)
hourglass(); render("hourglass", 15.0)
