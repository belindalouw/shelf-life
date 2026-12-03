# Lamplit study bookcase, after the user's reference photo: distressed black paint over walnut,
# fluted pilasters with acanthus capitals, an arched top with etched scrolls and a keystone,
# a plank back, black shelves, a belt ledge and a plinth. Pieces render front-on with transparent backgrounds.
# Fixed pieces: 1 unit = 1 CSS px, rendered at 3x. Arch pieces: quarter width Q = 100 units.
# blender -b -P study.py -- <outdir> <samples> [only]
import bpy, bmesh, math, sys, random
from mathutils import Vector

args = sys.argv[sys.argv.index("--")+1:]
OUT, SAMPLES = args[0], int(args[1])
ONLY = set(args[2].split(",")) if len(args) > 2 else None
TAU = 2*math.pi
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# ---------------------------------------------------------------- materials
class Mat:
    """A principled material whose procedural texture can repeat exactly along x, z, or both."""
    def __init__(self, name, tile=None, period=(60, 60), stretch=(1, 1, 1)):
        self.m = bpy.data.materials.new(name); self.m.use_nodes = True
        self.N, self.L = self.m.node_tree.nodes, self.m.node_tree.links
        self.b = self.N["Principled BSDF"]
        tc = self.N.new("ShaderNodeTexCoord"); sep = self.N.new("ShaderNodeSeparateXYZ")
        self.L.new(tc.outputs["Object"], sep.inputs[0])
        x, y, z = sep.outputs[0], sep.outputs[1], sep.outputs[2]
        self.x, self.z = x, z
        sx, sy, sz = stretch
        comb = self.N.new("ShaderNodeCombineXYZ")
        def circle(axis, P, s):
            R = P/TAU*s; a = self.op("MULTIPLY", axis, TAU/P)
            return self.op("MULTIPLY", self.op("COSINE", a), R), self.op("MULTIPLY", self.op("SINE", a), R)
        if tile is None:
            vals = (self.op("MULTIPLY", x, sx), self.op("MULTIPLY", y, sy), self.op("MULTIPLY", z, sz)); self.w = None
        elif tile == "x":
            c, s = circle(x, period[0], sx); vals = (c, s, self.op("MULTIPLY", z, sz)); self.w = self.op("MULTIPLY", y, sy)
        elif tile == "z":
            c, s = circle(z, period[1], sz); vals = (self.op("MULTIPLY", x, sx), c, s); self.w = self.op("MULTIPLY", y, sy)
        else:
            cx, sxx = circle(x, period[0], sx); cz, szz = circle(z, period[1], sz); vals = (cx, sxx, cz); self.w = szz
        for i, v in enumerate(vals): self.L.new(v, comb.inputs[i])
        self.vec = comb.outputs[0]
    def op(self, kind, a, b=None):
        n = self.N.new("ShaderNodeMath"); n.operation = kind
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: self.L.new(v, n.inputs[i])
        return n.outputs[0]
    def noise(self, scale, detail=6, rough=0.55, dist=0.0):
        n = self.N.new("ShaderNodeTexNoise")
        n.noise_dimensions = "4D" if self.w is not None else "3D"
        self.L.new(self.vec, n.inputs["Vector"])
        if self.w is not None: self.L.new(self.w, n.inputs["W"])
        n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough; n.inputs["Distortion"].default_value = dist
        return n.outputs["Fac"]
    def ramp(self, fac, stops):
        r = self.N.new("ShaderNodeValToRGB"); self.L.new(fac, r.inputs[0])
        els = r.color_ramp.elements
        while len(els) < len(stops): els.new(0.5)
        for e, (p, col) in zip(els, stops): e.position = p; e.color = (*col, 1)
        return r.outputs[0]
    def rng(self, v, a, b, c=0.0, d=1.0):
        n = self.N.new("ShaderNodeMapRange"); n.clamp = True
        self.L.new(v, n.inputs["Value"])
        n.inputs["From Min"].default_value = a; n.inputs["From Max"].default_value = b
        n.inputs["To Min"].default_value = c; n.inputs["To Max"].default_value = d
        return n.outputs["Result"]
    def mix(self, fac, a, b):
        n = self.N.new("ShaderNodeMix"); n.data_type = "RGBA"
        fi = [s for s in n.inputs if s.name == "Factor"][0]
        ai = [s for s in n.inputs if s.name == "A" and s.type == "RGBA"][0]
        bi = [s for s in n.inputs if s.name == "B" and s.type == "RGBA"][0]
        for sock, v in ((fi, fac), (ai, a), (bi, b)):
            if isinstance(v, tuple): sock.default_value = (*v, 1) if len(v) == 3 else v
            elif isinstance(v, (int, float)): sock.default_value = v
            else: self.L.new(v, sock)
        return [s for s in n.outputs if s.type == "RGBA"][0]
    def edge(self, radius):
        bv = self.N.new("ShaderNodeBevel"); bv.samples = 8; bv.inputs["Radius"].default_value = radius
        geo = self.N.new("ShaderNodeNewGeometry")
        dot = self.N.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
        self.L.new(bv.outputs["Normal"], dot.inputs[0]); self.L.new(geo.outputs["Normal"], dot.inputs[1])
        return self.op("SUBTRACT", 1.0, dot.outputs["Value"])
    def set(self, name, v):
        if isinstance(v, (int, float)): self.b.inputs[name].default_value = v
        else: self.L.new(v, self.b.inputs[name])

def paint(name, tile=None, period=(60, 60), unit=1.0, wear=1.0):
    """Black paint rubbed back to brown and gold on the edges, like the reference."""
    M = Mat(name, tile, period)
    mott = M.noise(0.07/unit, 8, 0.62)
    base = M.ramp(mott, [(0.25, (0.0062, 0.0056, 0.0050)), (0.75, (0.0175, 0.0150, 0.0126))])
    e = M.rng(M.edge(0.42*unit), 0.015, 0.20)
    brk = M.rng(M.noise(0.30/unit, 10, 0.72), 0.40, 0.64)
    w = M.op("MULTIPLY", e, brk)
    spots = M.rng(M.noise(0.11/unit, 12, 0.78), 0.69, 0.76)
    w = M.op("MAXIMUM", w, M.op("MULTIPLY", spots, 0.55))
    w = M.op("MINIMUM", M.op("MULTIPLY", w, wear), 1.0)
    rub = M.ramp(M.noise(0.6/unit, 4), [(0.3, (0.075, 0.042, 0.020)), (0.7, (0.25, 0.155, 0.065))])
    M.set("Base Color", M.mix(w, base, rub))
    M.set("Roughness", M.rng(M.noise(0.05/unit, 3), 0.3, 0.7, 0.36, 0.5))
    M.set("Coat Weight", 0.18); M.set("Coat Roughness", 0.25)
    return M.m

def woodcap(name, period=60):
    """The bare brown wood of the cornice top, as in the reference."""
    M = Mat(name, "x", (period, 60), stretch=(0.05, 1, 1.6))
    g = M.noise(0.85, 8, 0.6, dist=0.6)
    col = M.ramp(g, [(0.28, (0.050, 0.026, 0.013)), (0.72, (0.150, 0.088, 0.045))])
    e = M.rng(M.edge(0.4), 0.02, 0.2)
    M.set("Base Color", M.mix(M.op("MULTIPLY", e, 0.6), col, (0.26, 0.17, 0.09)))
    M.set("Roughness", 0.42); M.set("Coat Weight", 0.35); M.set("Coat Roughness", 0.2)
    return M.m

def bronze(name):
    M = Mat(name)
    n = M.noise(0.5, 6)
    M.set("Base Color", M.ramp(n, [(0.3, (0.20, 0.12, 0.05)), (0.7, (0.42, 0.28, 0.12))]))
    M.set("Metallic", 0.85); M.set("Roughness", M.rng(M.noise(0.25, 4), 0.3, 0.7, 0.32, 0.55))
    return M.m

def etch(name):
    M = Mat(name)
    M.set("Base Color", M.ramp(M.noise(0.4, 4), [(0.3, (0.11, 0.095, 0.075)), (0.7, (0.19, 0.165, 0.13))]))
    M.set("Roughness", 0.75)
    return M.m

def planks_mat(name, PX, PZ, pw):
    """Light, neutral boards. The page multiplies them with the chosen wood colour."""
    M = Mat(name, "xz", (PX, PZ), stretch=(1.0, 1, 0.045))
    grain = M.noise(0.55, 10, 0.62, dist=1.6)
    figure = M.noise(0.09, 4, 0.5)
    col = M.ramp(grain, [(0.30, (0.52, 0.47, 0.42)), (0.52, (0.70, 0.64, 0.57)), (0.75, (0.86, 0.80, 0.72))])
    col = M.mix(M.rng(figure, 0.35, 0.7, 0.0, 0.35), col, (0.55, 0.49, 0.43))
    idx = M.op("FLOOR", M.op("DIVIDE", M.x, pw))
    wn = M.N.new("ShaderNodeTexWhiteNoise"); wn.noise_dimensions = "1D"; M.L.new(idx, wn.inputs["W"])
    hsv = M.N.new("ShaderNodeHueSaturation"); M.L.new(col, hsv.inputs["Color"])
    M.L.new(M.rng(wn.outputs["Value"], 0, 1, 0.84, 1.1), hsv.inputs["Value"])
    M.set("Base Color", hsv.outputs["Color"])
    M.set("Roughness", 0.55)
    return M.m

def plain(name, col, rough=0.6, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    return m

def walnut(name):
    M = Mat(name, None, stretch=(0.08, 0.08, 1.0))
    g = M.noise(0.9, 8, 0.6, dist=1.2)
    M.set("Base Color", M.ramp(g, [(0.3, (0.030, 0.016, 0.009)), (0.7, (0.085, 0.048, 0.026))]))
    e = M.rng(M.edge(0.4), 0.02, 0.2)
    M.set("Roughness", 0.4); M.set("Coat Weight", 0.5); M.set("Coat Roughness", 0.15)
    return M.m

# ---------------------------------------------------------------- light, world, camera
def sun(d, e, col, ang=10):
    l = bpy.data.lights.new("s", "SUN"); l.energy = e; l.color = col; l.angle = math.radians(ang)
    o = bpy.data.objects.new("s", l); sc.collection.objects.link(o)
    o.rotation_euler = Vector(d).normalized().to_track_quat("-Z", "Y").to_euler()
sun((0.32, 0.62, -0.72), 3.4, (1.0, 0.90, 0.76), 14)      # warm key from the upper left, like the lamp
sun((-0.45, 0.85, 0.15), 0.55, (0.80, 0.86, 1.0), 30)     # cool fill from the window side
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
N, L = w.node_tree.nodes, w.node_tree.links
tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sp.inputs[0])
mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -1; mr.inputs["From Max"].default_value = 1
L.new(sp.outputs[2], mr.inputs["Value"])
cr = N.new("ShaderNodeValToRGB"); L.new(mr.outputs[0], cr.inputs[0])
cr.color_ramp.elements[0].color = (0.015, 0.013, 0.012, 1); cr.color_ramp.elements[1].color = (1.0, 0.86, 0.66, 1)
cr.color_ramp.elements[1].position = 0.85
L.new(cr.outputs[0], N["Background"].inputs[0]); N["Background"].inputs[1].default_value = 0.24

cd = bpy.data.cameras.new("cam"); cd.type = "ORTHO"
cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
cam.rotation_euler = (math.radians(90), 0, 0)

sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True
sc.render.film_transparent = True
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"
sc.render.image_settings.file_format = "WEBP"; sc.render.image_settings.color_mode = "RGBA"; sc.render.image_settings.quality = 90

# ---------------------------------------------------------------- building blocks
built = []
def keep(o, m=None, smooth=35, bevel=0, bevel_angle=None):
    if m is not None: o.data.materials.append(m)
    if smooth and o.type == "MESH":
        o.data.shade_smooth(); o.data.set_sharp_from_angle(angle=math.radians(smooth))
    if bevel:
        md = o.modifiers.new("b", "BEVEL"); md.width = bevel; md.segments = 3
        if bevel_angle: md.limit_method = "ANGLE"; md.angle_limit = math.radians(bevel_angle)
        else: md.limit_method = "NONE"
        md.harden_normals = False
    built.append(o); return o
def mesh_obj(bm, name="m"):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); return o
def box(x0, x1, y0, y1, z0, z1, m, bevel=0):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts: v.co = Vector(((x0+x1)/2 + v.co.x*(x1-x0), (y0+y1)/2 + v.co.y*(y1-y0), (z0+z1)/2 + v.co.z*(z1-z0)))
    return keep(mesh_obj(bm), m, bevel=bevel)
def ghost(o, shadow_only=True):
    """Seen by nothing but the light: it casts shadows onto what is rendered."""
    o.visible_camera = False; o.visible_glossy = False; o.visible_diffuse = shadow_only; return o
def catcher(x0, x1, z0, z1, y):
    bm = bmesh.new()
    vs = [bm.verts.new(c) for c in ((x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1))]; bm.faces.new(vs)
    o = mesh_obj(bm, "catch"); o.is_shadow_catcher = True; o.data.materials.append(plain("c", (0.5, 0.5, 0.5)))
    built.append(o); return o
def molding(pts, x0, x1, mats, miter=(True, True)):
    """pts: (depth toward the camera, height) from bottom to top. Ends are mitred like a real return."""
    bm = bmesh.new(); prev = None
    for d, z in pts:
        a = bm.verts.new((x0 - d if miter[0] else x0, -d, z)); c = bm.verts.new((x1 + d if miter[1] else x1, -d, z))
        if prev:
            f = bm.faces.new((prev[0], prev[1], c, a))
            f.material_index = mats[1](z) if callable(mats[1]) else 0
        prev = (a, c)
    o = mesh_obj(bm, "mold")
    for m in (mats[0] if isinstance(mats[0], list) else [mats[0]]): o.data.materials.append(m)
    return keep(o)
def extrude_z(pts, z0, z1, m):
    """pts: (x, depth) across; extruded upward."""
    bm = bmesh.new(); prev = None
    for x, d in pts:
        a = bm.verts.new((x, -d, z0)); c = bm.verts.new((x, -d, z1))
        if prev: bm.faces.new((prev[0], a, c, prev[1]))
        prev = (a, c)
    return keep(mesh_obj(bm, "ext"), m)
def slab(poly, y0, y1, m, bevel=0, bevel_angle=30):
    bm = bmesh.new()
    f = [bm.verts.new((x, y1, z)) for x, z in poly]; bm.faces.new(f)
    r = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    for v in [e for e in r["geom"] if isinstance(e, bmesh.types.BMVert)]: v.co.y = y0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return keep(mesh_obj(bm, "slab"), m, smooth=30, bevel=bevel, bevel_angle=bevel_angle)
def tube(pts, r, m):
    cu = bpy.data.curves.new("c", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = 2
    s = cu.splines.new("POLY"); s.points.add(len(pts)-1)
    for p, (x, y, z) in zip(s.points, pts): p.co = (x, y, z, 1)
    o = bpy.data.objects.new("c", cu); sc.collection.objects.link(o); o.data.materials.append(m); built.append(o); return o
def ball(x, y, z, r, m, s=(1, 1, 1)):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=r)
    for v in bm.verts: v.co = Vector((x + v.co.x*s[0], y + v.co.y*s[1], z + v.co.z*s[2]))
    o = mesh_obj(bm, "ball"); return keep(o, m, smooth=80)
def arc(cx, cz, r, a0, a1, n=12):
    return [(cx + r*math.cos(a0 + (a1-a0)*i/n), cz + r*math.sin(a0 + (a1-a0)*i/n)) for i in range(n+1)]

def render(name, x0, x1, z0, z1, K):
    if ONLY and name not in ONLY: clear(); return
    W, H = x1-x0, z1-z0
    cam.location = ((x0+x1)/2, -400, (z0+z1)/2); cd.ortho_scale = max(W, H)
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = round(W*K), round(H*K), 100
    cd.clip_end = 1000
    sc.render.filepath = f"{OUT}/{name}.webp"
    bpy.ops.render.render(write_still=True); print("rendered", name, flush=True)
    clear()
def clear():
    for o in built: bpy.data.objects.remove(o, do_unlink=True)
    built.clear()

K = 3

# ---------------------------------------------------------------- cornice (34 tall, 16 overhang)
def cornice_profile():
    p = [(3, 0), (3, 8.6), (3.6, 9)]
    p += [(3.6 + 1.1*math.sin(t), 10.3 - 1.3*math.cos(t)) for t in [i*math.pi/8 for i in range(9)]]
    p += [(10 - 6.4*math.cos(t), 11.6 + 12.4*math.sin(t)) for t in [i*(math.pi/2)/14 for i in range(1, 15)]]
    p += [(10.6, 24), (10.6, 25.6), (12.2, 25.6)]
    p += [(12.2 + 4.1*math.cos(t), 29.7 + 4.1*math.sin(t)) for t in [-math.pi/2 + i*math.pi/10 for i in range(1, 11)]]
    p += [(11, 34), (0, 34)]
    return p
CAP, PNT = woodcap("cap", 60), paint("paint-x60", "x", (60, 60))
molding(cornice_profile(), 0, 400, ([PNT, CAP], lambda z: 1 if z > 25.5 else 0))
render("cornice-l", -17, 13, 0, 34, K)
molding(cornice_profile(), 0, 400, ([PNT, CAP], lambda z: 1 if z > 25.5 else 0))
render("cornice", 13, 73, 0, 34, K)
molding(cornice_profile(), 0, 400, ([PNT, CAP], lambda z: 1 if z > 25.5 else 0))
render("cornice-r", 387, 417, 0, 34, K)

# ---------------------------------------------------------------- plinth (36 tall, 10 overhang)
def plinth_profile():
    p = [(6, 0), (6, 4)]
    p += [(6 + 4*math.cos(t), 8 + 4*math.sin(t)) for t in [-math.pi/2 + i*math.pi/12 for i in range(13)]]
    p += [(5, 12), (5, 13)]
    p += [(4.5 - 2*math.sin(t), 13 + 2.5*(1 - math.cos(t))) for t in [i*(math.pi/2)/8 for i in range(1, 9)]]
    p += [(2.5, 29), (3.0, 29)]
    p += [(3.0 + 2*math.sin(t), 31 - 2*math.cos(t)) for t in [i*(math.pi/2)/8 for i in range(9)]]
    p += [(5, 32.6), (3.6, 33.4), (2.4, 33.6), (2.4, 36), (0, 36)]
    return p
molding(plinth_profile(), 0, 400, (PNT, None)); box(-20, 420, 0, 3, 0, 36, PNT)
render("plinth-l", -10, 20, 0, 36, K)
molding(plinth_profile(), 0, 400, (PNT, None)); box(-20, 420, 0, 3, 0, 36, PNT)
render("plinth", 20, 80, 0, 36, K)
molding(plinth_profile(), 0, 400, (PNT, None)); box(-20, 420, 0, 3, 0, 36, PNT)
render("plinth-r", 380, 410, 0, 36, K)

# ---------------------------------------------------------------- belt ledge (16 tall, 8 overhang past the pilasters)
def belt_profile():
    p = [(3, 0), (3, 1.4)]
    p += [(7 - 4*math.cos(t), 1.4 + 5.6*math.sin(t)) for t in [i*(math.pi/2)/10 for i in range(11)]]
    p += [(7.6, 7)]
    p += [(7.6 + 1.4*math.sin(t), 11 - 4*math.cos(t)) for t in [i*math.pi/12 for i in range(13)]]
    p += [(7.0, 15.6), (5, 16), (0, 16)]
    return p
molding(belt_profile(), 0, 400, (PNT, None))
render("belt-l", -9, 15, 0, 16, K)
molding(belt_profile(), 0, 400, (PNT, None))
render("belt", 15, 75, 0, 16, K)
molding(belt_profile(), 0, 400, (PNT, None))
render("belt-r", 385, 409, 0, 16, K)

# ---------------------------------------------------------------- shelf board front (16 tall)
board = [(0, 0), (1.0, 0), (1.7, 0.7), (1.7, 14.4), (1.45, 15.3), (0.9, 15.85), (0, 16)]
molding(board, -100, 300, (PNT, None), miter=(False, False))
render("board", 0, 60, 0, 16, K)

# ---------------------------------------------------------------- pilaster shaft (24 wide, repeats every 60)
PZ = paint("paint-z60", "z", (60, 60))
def shaft_pts():
    p = [(0, 0), (0, 2.2), (0.8, 3.0), (3.6, 3.0)]
    for cx in (7.2, 12, 16.8):
        p += [(cx + 2.1*math.cos(math.pi - t), 3.0 - 1.5*math.sin(t)) for t in [i*math.pi/12 for i in range(13)]]
        p += [(cx + 2.4, 3.0)]
    p += [(20.4, 3.0), (23.2, 3.0), (24, 2.2), (24, 0)]
    return p
extrude_z(shaft_pts(), -60, 120, PZ)
render("shaft", 0, 24, 0, 60, K)

# ---------------------------------------------------------------- acanthus capital (24 x 22)
P1, BR = paint("paint-1"), bronze("bronze")
def leaf(cx, z0, h, wmax, y0, m):
    rows, cols = 26, 14
    bm = bmesh.new(); grid = []
    for i in range(rows+1):
        t = i/rows
        half = wmax*(math.sin(math.pi*min(1, t*1.05))**0.75)*(1 + 0.16*math.sin(7*math.pi*t)) + 0.15
        row = []
        for j in range(cols+1):
            s = -1 + 2*j/cols
            depth = 1.3*(1 - s*s)**0.6 + 1.6*max(0, t - 0.72)/0.28*(1 - abs(s)*0.4) - 0.55*abs(math.sin(3.5*math.pi*t))*s*s
            depth -= 0.35*math.exp(-(s/0.12)**2)*(1 - t)   # the centre vein
            row.append(bm.verts.new((cx + s*half, y0 - depth, z0 + h*t)))
        grid.append(row)
    for i in range(rows):
        for j in range(cols):
            bm.faces.new((grid[i][j], grid[i][j+1], grid[i+1][j+1], grid[i+1][j]))
    return keep(mesh_obj(bm, "leaf"), m, smooth=80)
box(0, 24, -3.6, 0, 3.0, 19.0, P1, 0.35)
molding([(4.0, 0), (4.6, 0.6), (4.8, 1.5), (4.6, 2.4), (4.0, 3.0), (3.6, 3.0)], 0, 24, (P1, None), miter=(False, False))
box(-0.6, 24.6, -4.8, 0, 19.0, 22.0, P1, 0.4)
leaf(12, 3.6, 13.6, 7.2, -3.6, BR)
for sx in (1, -1):
    ball(12 + sx*8.2, -4.6, 16.6, 1.5, BR, (1, 0.7, 1))
    ball(12 + sx*9.0, -4.3, 13.4, 1.0, BR, (0.9, 0.6, 1.3))
ghost(box(-10, 34, -19, 0, 22, 40, P1))                       # the cornice overhead, for its shadow
render("capital", 0, 24, 0, 22, K)

# ---------------------------------------------------------------- back planks (4 boards of 35, repeats 140 x 240)
PL = planks_mat("planks", 140, 240, 35)
for k in range(-1, 5):
    box(k*35 + 0.45, (k+1)*35 - 0.45, -1.3, 0, -40, 280, PL, 0.55)
box(-40, 180, 0, 2, -40, 280, plain("gap", (0.02, 0.015, 0.012)))
render("planks", 0, 140, 0, 240, K)

# ---------------------------------------------------------------- the arch (quarter width Q = 100; the full arch spans x 0..200)
KA = 4.6
def opening():
    """The arch's outline: brackets at the springing, then an elliptical curve to the crown."""
    ear = [(3, 0), (5.6, 0.6), (7.7, 2.2), (9.1, 4.4), (9.8, 6.3), (10, 8)]
    curve = [(100 + 90*math.cos(math.pi - math.pi*i/160), 8 + 80*math.sin(math.pi - math.pi*i/160)) for i in range(1, 160)]
    return ear + curve + [(200 - x, z) for x, z in ear[::-1]]
def inside(x, z, m=0):
    if x < m or x > 200 - m or z > 100 - m: return False
    if z < 8: return x < 3 - m or x > 197 + m
    return ((x - 100)/(90 + m))**2 + ((z - 8)/(80 + m))**2 > 1

def scroll_lines():
    """Etched vine scrolls for the left spandrel: a stem that follows the arch, curling tendrils and small leaves."""
    lines = []
    def guide(th):
        px, pz = 100 + 90*math.cos(th), 8 + 80*math.sin(th)
        nx, nz = math.cos(th)/90, math.sin(th)/80; nl = math.hypot(nx, nz); nx, nz = nx/nl, nz/nl
        tmax = 0
        while inside(px + nx*(tmax + 0.5), pz + nz*(tmax + 0.5)) and tmax < 80: tmax += 0.5
        return px, pz, nx, nz, tmax
    stem = []
    for i in range(80):
        th = math.pi - 0.14 - (math.pi/2 - 0.36)*i/79
        px, pz, nx, nz, tmax = guide(th)
        off = min(0.46*tmax, 15.0)
        stem.append((px + nx*off, pz + nz*off, tmax, off))
    lines.append([(x, z) for x, z, _, _ in stem])
    def curl(x, z, hx, hz, size, turn, decay=3.2, maxturn=2.3*math.pi):
        """A tendril whose radius shrinks as it winds, ending in a tight spiral."""
        pts = [(x, z)]; s = 0; total = 0
        while total < maxturn:
            r = size*math.exp(-s/(size*decay))
            if r < 0.45: break
            ds = min(0.35, r*0.3); x += hx*ds; z += hz*ds; s += ds
            a = turn*ds/r; total += abs(a)
            hx, hz = hx*math.cos(a) - hz*math.sin(a), hx*math.sin(a) + hz*math.cos(a)
            if not inside(x, z, 2.0): break
            pts.append((x, z))
        return pts
    def leafshape(x, z, hx, hz, ln, wd):
        px, pz = -hz, hx; pts = []
        for i in range(17):
            t = i/16; a = math.sin(math.pi*t)*wd*(1 - 0.3*t)
            pts.append((x + hx*ln*t + px*a, z + hz*ln*t + pz*a))
        for i in range(16, -1, -1):
            t = i/16; a = math.sin(math.pi*t)*wd*(1 - 0.3*t)
            pts.append((x + hx*ln*t - px*a, z + hz*ln*t - pz*a))
        return [p for p in pts if inside(p[0], p[1], 1.5)]
    side = 1
    for i in range(5, 76, 6):
        x, z, tmax, off = stem[i]; x2, z2 = stem[i+1][0], stem[i+1][1]
        tx, tz = x2 - x, z2 - z; tl = math.hypot(tx, tz); tx, tz = tx/tl, tz/tl
        ang = math.radians(50)*side          # side 1 turns toward the corner, -1 toward the arch
        hx, hz = tx*math.cos(ang) - tz*math.sin(ang), tx*math.sin(ang) + tz*math.cos(ang)
        room = (tmax - off) if side > 0 else off
        size = min(5.0, max(1.5, room*0.2))
        c = curl(x, z, hx, hz, size, -side, decay=1.7)
        if len(c) > 6: lines.append(c)
        la = -ang*0.85
        lx, lz = tx*math.cos(la) - tz*math.sin(la), tx*math.sin(la) + tz*math.cos(la)
        lroom = off if side > 0 else (tmax - off)
        lf = leafshape(x, z, lx, lz, min(7.5, max(3.2, lroom*0.42)), min(2.2, max(1.0, lroom*0.12)))
        if len(lf) > 10: lines.append(lf)
        side = -side
    # one large volute in the wide corner, joined to the stem by a long curve and leafed along it
    i = 38
    sx_, sz_, tmax, off = stem[i]
    th = math.pi - 0.14 - (math.pi/2 - 0.36)*i/79
    nx, nz = math.cos(th)/90, math.sin(th)/80; nl = math.hypot(nx, nz); nx, nz = nx/nl, nz/nl
    cxv, czv = sx_ + nx*(tmax - off)*0.55, sz_ + nz*(tmax - off)*0.55
    rmax = min(10.0, (tmax - off)*0.36)
    b = math.log(rmax/0.9)/(2.1*math.pi)
    phi0 = math.atan2(sz_ - czv, sx_ - cxv) - 2.1*math.pi + 0.9
    spiral = [(cxv + 0.9*math.exp(b*f)*math.cos(phi0 + f), czv + 0.9*math.exp(b*f)*math.sin(phi0 + f)) for f in [k*2.1*math.pi/90 for k in range(91)]]
    spiral = [p for p in spiral if inside(p[0], p[1], 1.5)]
    if len(spiral) > 20:
        ex, ez = spiral[-1]; px_, pz_ = spiral[-2]
        tx, tz = ex - px_, ez - pz_; tl = math.hypot(tx, tz); tx, tz = tx/tl, tz/tl
        j = i - 9; jx, jz = stem[j][0], stem[j][1]; kx, kz = stem[j+1][0], stem[j+1][1]
        ux, uz = kx - jx, kz - jz; ul = math.hypot(ux, uz); ux, uz = ux/ul, uz/ul
        d = math.hypot(ex - jx, ez - jz)*0.45
        bez = []
        for k in range(31):
            t = k/30
            p0, p1, p2, p3 = (jx, jz), (jx + ux*d, jz + uz*d), (ex - tx*d, ez - tz*d), (ex, ez)
            bez.append(tuple((1-t)**3*p0[q] + 3*(1-t)**2*t*p1[q] + 3*(1-t)*t*t*p2[q] + t**3*p3[q] for q in (0, 1)))
        lines.append(bez + spiral[::-1])
        for k, sgn in ((9, 1), (17, -1), (24, 1)):
            (x1, z1), (x2, z2) = bez[k], bez[k+1]
            tx2, tz2 = x2 - x1, z2 - z1; tl = math.hypot(tx2, tz2) or 1; tx2, tz2 = tx2/tl, tz2/tl
            la = math.radians(55)*sgn
            lf = leafshape(x1, z1, tx2*math.cos(la) - tz2*math.sin(la), tx2*math.sin(la) + tz2*math.cos(la), 4.6, 1.5)
            if len(lf) > 10: lines.append(lf)
    # a small rosette of leaves in the widest part of the corner
    cx, cz = 11, 89
    for a in range(0, 360, 60):
        r = math.radians(a)
        lf = leafshape(cx, cz, math.cos(r), math.sin(r), 4.2, 1.4)
        if len(lf) > 10: lines.append(lf)
    return lines

ET, PA = etch("etch"), paint("paint-arch", unit=1.4)
def arch_scene(shadow):
    o = slab([(0, 100)] + [(0, 0)] + opening() + [(200, 0), (200, 100)], -3, 0, PA, bevel=0.9, bevel_angle=40)
    if shadow:
        ghost(o); catcher(-10, 210, -6, 100, 16)
    else:
        for line in scroll_lines():
            for mirror in (False, True):
                pts = [((200 - x) if mirror else x, -3.0, z) for x, z in line]
                if len(pts) > 1: tube(pts, 0.3, ET)
    ghost(box(-24, 0, -6, 0, -20, 120, PA)); ghost(box(200, 224, -6, 0, -20, 120, PA))
    ghost(box(-40, 240, -26, 0, 100, 140, PA))
arch_scene(False); render("arch-l", 0, 100, 0, 100, KA)
arch_scene(False); render("arch-r", 100, 200, 0, 100, KA)
arch_scene(True); render("arch-shade-l", 0, 100, 0, 100, KA)
arch_scene(True); render("arch-shade-r", 100, 200, 0, 100, KA)

# the crown band, for screens wide enough that the two halves part (repeats every 40)
PB = paint("paint-band", "x", (40, 60), unit=1.4)
def band(shadow):
    o = slab([(-60, 100), (-60, 88), (260, 88), (260, 100)], -3, 0, PB, bevel=0.9, bevel_angle=40)
    if shadow: ghost(o); catcher(-60, 260, -6, 100, 16)
    ghost(box(-80, 280, -26, 0, 100, 140, PB))
band(False); render("arch-band", 0, 40, 0, 100, KA)
band(True); render("arch-band-shade", 0, 40, 0, 100, KA)

# keystone corbel
PK = paint("paint-key", unit=1.4)
box(90.5, 109.5, -7.0, -3, 89.5, 100, PK, 0.6)
slab([(93, 89.6), (107, 89.6), (106.4, 84), (105, 80.6), (102.6, 78.6), (100, 78), (97.4, 78.6), (95, 80.6), (93.6, 84)], -6.4, -3, PK, bevel=0.6, bevel_angle=30)
box(92.5, 107.5, -7.6, -6.6, 92, 97.5, PK, 0.35)
box(97.6, 102.4, -6.9, -6.0, 81.5, 88.5, PK, 0.3)
catcher(80, 120, 87, 100, -3.0)
ghost(box(60, 140, -26, 0, 100, 140, PK))
render("keystone", 88, 112, 74, 100, KA)

# ---------------------------------------------------------------- the window: arched, leaded diamonds, dark walnut (150 x 196)
WN, LEAD = walnut("walnut"), plain("lead", (0.035, 0.035, 0.037), 0.45, 0.6)
WW, WH, R = 150, 196, 75
def arch_poly(x0, x1, z0, ztop, n=48):
    r = (x1 - x0)/2; cx = (x0 + x1)/2; cz = ztop - r
    return [(x0, z0), (x1, z0)] + [(cx + r*math.cos(math.pi*i/n), cz + r*math.sin(math.pi*i/n)) for i in range(n+1)] + []
outer = slab(arch_poly(0, WW, -10, WH), -4, 0, WN, bevel=0.8, bevel_angle=40)
inner = slab(arch_poly(9, WW - 9, -20, WH - 9), -8, 4, WN)
bm = outer.modifiers.new("cut", "BOOLEAN"); bm.object = inner; bm.operation = "DIFFERENCE"; bm.solver = "EXACT"
inner.hide_render = True
outer.modifiers.move(len(outer.modifiers) - 1, 0)
# sash rails: centre mullion and a transom at the springing of the arch
box(WW/2 - 2, WW/2 + 2, -3.2, 0, -10, WH - 9, WN, 0.5)
box(9, WW - 9, -3.2, 0, WH - R - 2, WH - R + 2, WN, 0.5)
def glass_in(x, z, m=1.2):
    if x < 9 + m or x > WW - 9 - m: return False
    if abs(x - WW/2) < 2 + m: return False
    if abs(z - (WH - R)) < 2 + m: return False
    if z > WH - R: return math.hypot(x - WW/2, z - (WH - R)) < R - 9 - m
    return z > -10
for sgn in (1, -1):
    for k in range(-30, 30):
        x0 = k*15.0; pts = []; runs = []
        t = -30.0
        while t < 260:
            x = x0 + sgn*t*0.5774; z = t
            if glass_in(x, z): pts.append((x, -1.6, z))
            elif len(pts) > 1: runs.append(pts); pts = []
            else: pts = []
            t += 0.6
        if len(pts) > 1: runs.append(pts)
        for r in runs: tube(r, 0.42, LEAD)
m = 1.3
for xa, xb in ((9 + m, WW/2 - 2 - m), (WW/2 + 2 + m, WW - 9 - m)):
    zt = WH - R - 2 - m
    tube([(xa, -1.6, -10), (xa, -1.6, zt), (xb, -1.6, zt), (xb, -1.6, -10)], 0.5, LEAD)
    zb = WH - R + 2 + m; rr = R - 9 - m; cx = WW/2
    pts = []
    left = xa < cx
    x_in = cx - 2 - m if left else cx + 2 + m
    a_in = math.acos(min(1, abs(x_in - cx)/rr)); a0 = math.asin(min(1, (zb - (WH - R))/rr))
    if left: angs = [math.pi - a0 - (math.pi - a0 - (math.pi - a_in))*0 + 0 for _ in range(0)]
    if left:
        start, end = math.pi - a0, a_in if False else math.pi/2 + (math.pi/2 - a_in)
        seq = [start + (end - start)*i/40 for i in range(41)]
        pts = [(x_in, zb)] + [(xa, zb)] + [(cx + rr*math.cos(t), WH - R + rr*math.sin(t)) for t in seq] + [(x_in, zb)]
    else:
        start, end = a0, a_in
        seq = [start + (end - start)*i/40 for i in range(41)]
        pts = [(x_in, zb)] + [(xb, zb)] + [(cx + rr*math.cos(t), WH - R + rr*math.sin(t)) for t in seq] + [(x_in, zb)]
    tube([(x, -1.6, z) for x, z in pts], 0.5, LEAD)
render("window", 0, WW, 0, WH, K)
