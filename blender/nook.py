# Dark-academia reading nook at dusk: two walls, floor, ceiling, a built-in walnut bookcase on the left wall
# that runs into a walnut window bay on the right wall. The lighting is baked with Cycles into one texture per
# surface group, and the geometry is exported to GLB for Three.js (which shows the baked textures unlit).
#
#   blender -b -P nook.py -- <outdir> preview <samples>            # render a phone-sized check from the app camera
#   blender -b -P nook.py -- <outdir> beauty <samples> [scale]     # finished render: books, view, lamps on (beauty.py)
#   blender -b -P nook.py -- <outdir> bake <samples> [scale] [only] # bake + export room.glb and <group>.webp
#
# Blender axes: the left wall is the plane y=0 (room is y>0), the right wall is the plane x=0 (room is x>0),
# z is up, the corner the camera faces is the origin. 1 unit = 1 metre.
import bpy, bmesh, math, sys, os, random
from mathutils import Vector, Matrix
import time as _time
EN = os.environ.get
def retry_save(fn, tries=8):
    """Windows scanners briefly lock freshly written files; a save that hits one waits and tries again."""
    for k in range(tries):
        try: return fn()
        except RuntimeError:
            if k == tries - 1: raise
            print("save blocked, retrying", flush=True); _time.sleep(3)

DENOISE = EN("DENOISE", "1") != "0"
def denoise_bake(img, albedo=None):
    """Cycles never denoises a bake, so the light it leaves in a texture is grainy (worst on soft fabric: the pillows,
    the knit). Run the baked image through Open Image Denoise in the compositor of a throwaway camera-less scene and
    write the result back into img. `albedo` (the surface colour baked alone) keeps the stitches and prints sharp."""
    import tempfile, numpy as np
    w, h = img.size
    ds = bpy.data.scenes.new("denoise")
    ds.render.resolution_x, ds.render.resolution_y = w, h; ds.render.resolution_percentage = 100
    ds.render.use_compositing = True; ds.render.use_sequencer = False
    ng = bpy.data.node_groups.new("denoise", "CompositorNodeTree"); ds.compositing_node_group = ng
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    N = ng.nodes; d = N.new("CompositorNodeDenoise"); o = N.new("NodeGroupOutput")
    for sock, im in (("Image", img), ("Albedo", albedo)):
        if im: n = N.new("CompositorNodeImage"); n.image = im; ng.links.new(n.outputs[0], d.inputs[sock])
    ng.links.new(d.outputs[0], o.inputs[0])
    f = ds.render.image_settings; f.file_format = "OPEN_EXR"; f.color_depth = "32"; f.color_mode = "RGBA"
    p = os.path.join(tempfile.gettempdir(), "nook_denoise_%d.exr" % os.getpid())
    bpy.ops.render.render(scene=ds.name)
    retry_save(lambda: bpy.data.images["Render Result"].save_render(p, scene=ds))
    r = bpy.data.images.load(p); a = np.empty(w*h*4, np.float32); r.pixels.foreach_get(a)
    a[3::4] = 1.0; img.pixels.foreach_set(a)
    bpy.data.images.remove(r); os.remove(p); bpy.data.scenes.remove(ds); bpy.data.node_groups.remove(ng)

args = sys.argv[sys.argv.index("--")+1:]
OUT, MODE, SAMPLES = args[0], args[1], int(args[2])
SCALE = float(args[3]) if len(args) > 3 else 1.0
ONLY = set(args[4].split(",")) if len(args) > 4 else None
GOTHIC = os.environ.get("LOOK") == "gothic"   # dark academia, slightly gothic: moonlight, candles, ebonised wood (gothic_look.py)
if GOTHIC and os.environ.get("ROOM", "tall") == "tall" and os.environ.get("VAULT") == "1":   # the vault mock-up (VAULT below):
    # the moon swung round from -35 so through the tall window it falls on the seat, not up the bookcase; the glass
    # barely reflects the moonlit back wall (its ripples streaked the view); the castle plate is larger to fill the tall arch
    for k, v in dict(PLATE_SPAN="8.5", PLATE_Z0="-0.5", PLATE_Y0="-2.1", PLATE_SKYFILL="1", SUN_AZ="10", GLASS_R="0.05").items(): os.environ.setdefault(k, v)
if GOTHIC and MODE != "preview":
    for k, v in dict(SUN_W="14", SUN_EL="34", SUN_AZ="-35", SUN_C="0.55,0.66,1.0", SKY_W="150", SKY_C="0.42,0.52,0.95",
                     WALL_W="25" if os.environ.get("WALLS", "bookwood" if os.environ.get("MATS") == "scanned" else "") in ("wood", "bookwood") else "8",   # stone walls need less fill than dark panelling
                     EXPO="1.75", AGX_LOOK="AgX - Base Contrast",   # shadows lifted a touch, so it reads on a phone
                     PLATE_E="0.5", SCONCE_B="8", LED_E="9",
                     PLATE=os.path.join(os.path.dirname(os.path.abspath(sys.argv[sys.argv.index("-P")+1])), "..", "assets", "highpass", "plates", "emberfall_midnight.png")
                     ).items(): os.environ.setdefault(k, v)
if MODE != "preview":  # lamplit evening, for the beauty render and every bake: dim daylight, cool window light,
                       # the lamps carry the room (env still overrides; preview keeps the old dusk light for comparison)
    for k, v in dict(SUN_W="12", SKY_W="380", SKY_C="0.70,0.74,1.0", WALL_W="25", EXPO="1.5",
                     PLATE_E="0.55", LAMP_W="40", SCONCE_B="70").items(): os.environ.setdefault(k, v)
os.makedirs(OUT, exist_ok=True)
random.seed(11)
TAU = 2*math.pi

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# The gothic room is tall (ROOM=low keeps the old proportions): a high ceiling, tall windows in a plastered wall
# with splayed stone reveals, and the bookcase left at its old height with bare wall above it.
TALL = GOTHIC and os.environ.get("ROOM", "tall") == "tall"
# VAULT=1: a mock-up of the tall room under the bought Gothic rib vault (blender/Ceiling/), whose tracery arch becomes
# one big window in place of the two lancets (vault.py). The walls run up behind the vault; the flat ceiling sits above it.
VAULT = TALL and os.environ.get("VAULT") == "1"   # (its light and view are set up top)
VAULT_S, VAULT_SPRING = float(os.environ.get("VAULT_S", 0.72)), float(os.environ.get("VAULT_SPRING", 2.4))   # its scale, where it (and the window) springs
VAULT_DEEP = float(os.environ.get("VAULT_DEEP", 1.0))   # how far out the window wall is pushed: the alcove's depth (the seat inside it)
VAULT_SEAT = float(os.environ.get("VAULT_SEAT", 0.90))  # the window seat's depth (0.78 until 2026-12-01, when she had it widened); the bookcase comes forward into the alcove to meet its front
H, EXT = float(os.environ.get("CEIL_H", VAULT_SPRING + 3.9*VAULT_S + 0.3 if VAULT else 4.1 if TALL else 3.1)), 5.3   # ceiling height, how far the walls/floor run toward the viewer
# the vaulted room's bookcase rises to just under the vault's wall arch (4.3 m over its window end): three more shelves
TALLCASE = VAULT and os.environ.get("TALLCASE", "1") == "1"
BC_H = (4.05 if TALLCASE else 2.92) if VAULT else 3.1   # top of the bookcase (the vaulted room's has no cornice: the plate's top)
# a library that outgrows the bookcase gets more sections beside its far end; the vault is stretched so its far
# springer (and the low start of its rib) stands clear of them, and the room runs on along the bookcase wall past it
VAULT_DEPTH = float(os.environ.get("VAULT_DEPTH", 8.4 if TALLCASE else 4.1))   # where the vault's far columns stand
EXTRA_BAYS = int(os.environ.get("EXTRA_BAYS", 4)) if TALLCASE else 0          # how many more sections can go in
EXT_X = max(EXT, VAULT_DEPTH + 0.45) if TALLCASE else EXT                    # the room's length along the bookcase wall
FLUSH = VAULT              # the bookcase built in flush: nothing stands proud of the wall's face (y = BD), no cornice
WALL_T = 0.32                    # how thick the walls are behind their room faces (0.6 set the windows too deep)
SPL = 0.10 if TALL else 0.0      # the reveal splays out by this much at the room face (sides and arch)
SX0, SX1 = (-0.245 if TALL else -0.215), -0.16   # the tracery's outer and room faces (deeper behind when moulded)
BD = 0.34                  # bookcase depth (front plane y = BD)
BW = 2.8                   # bookcase length along the left wall
# Two Gothic windows on the right wall (along y): opening edges, sill, spring line, radius of the pointed arcs.
# O0/O1/YC name the window being built; the first window is the one the room was composed around.
WINDOWS = [(1.02, 2.15), (2.57, 3.70)]
O0, O1 = WINDOWS[0]; SILL = 0.555
YC = (O0+O1)/2; SPRING = float(os.environ.get("SPRING", 2.5 if TALL else 1.90)); RA = 0.80
BAY0, BAY1 = BD, WINDOWS[-1][1] + 0.32   # the walnut-lined window bay on the right wall, round both windows
def each_window(fn):
    global O0, O1, YC
    for O0, O1 in WINDOWS:
        YC = (O0+O1)/2; fn()
    O0, O1 = WINDOWS[0]; YC = (O0+O1)/2
CAM = Vector((float(os.environ.get("CAMX", 2.9)), float(os.environ.get("CAMY", 3.3)), float(os.environ.get("CAMZ", 1.48)))); LOOK = Vector((0.0, 1.0, 1.35)); VFOV = float(os.environ.get("VFOV", 64))
# the built-in window seat: from beside the side table to the far pilaster, under both windows
BENCH_Y0, BENCH_Y1 = BD, WINDOWS[1][0] - 0.08   # from the bookcase to the casing of the second window
if VAULT: BENCH_Y1 = BD + (2.021 + 2.109)*VAULT_S   # across the alcove (vault.py: the window's half span + half the bay)
SD, ST, CT = 0.56, 0.42, 0.125   # front face of the seat's carcass, top of the seat board, cushion thickness
if VAULT: SD = VAULT_SEAT - 0.014   # the seat runs from its back (x 0.016) to its front (SD + 0.03): VAULT_SEAT deep

# ================================================================ materials
class Mat:
    def __init__(self, name):
        self.m = bpy.data.materials.new(name); self.m.use_nodes = True
        self.N, self.L = self.m.node_tree.nodes, self.m.node_tree.links
        self.b = self.N["Principled BSDF"]
    def coords(self, scale, uv=None, loc=(0, 0, 0)):
        if uv:
            s = self.N.new("ShaderNodeUVMap"); s.uv_map = uv; out = s.outputs["UV"]
        else:
            s = self.N.new("ShaderNodeTexCoord"); out = s.outputs["Object"]
        mp = self.N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = scale
        mp.inputs["Location"].default_value = loc
        self.L.new(out, mp.inputs["Vector"]); return mp.outputs[0]
    def op(self, kind, a, b=None):
        n = self.N.new("ShaderNodeMath"); n.operation = kind
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: self.L.new(v, n.inputs[i])
        return n.outputs[0]
    def noise(self, vec, scale, detail=6, rough=0.55, dist=0.0):
        n = self.N.new("ShaderNodeTexNoise"); n.noise_dimensions = "3D"
        self.L.new(vec, n.inputs["Vector"])
        n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough; n.inputs["Distortion"].default_value = dist
        return n.outputs["Fac"]
    def wave(self, vec, scale, dist, axis="X"):
        n = self.N.new("ShaderNodeTexWave"); n.wave_type = "BANDS"; n.bands_direction = axis
        n.wave_profile = "SIN"
        self.L.new(vec, n.inputs["Vector"]); n.inputs["Scale"].default_value = scale
        n.inputs["Distortion"].default_value = dist; n.inputs["Detail"].default_value = 4
        n.inputs["Detail Scale"].default_value = 1.5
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
    def mix(self, fac, a, b, blend="MIX"):
        n = self.N.new("ShaderNodeMix"); n.data_type = "RGBA"; n.blend_type = blend
        fi = [s for s in n.inputs if s.name == "Factor"][0]
        ai = [s for s in n.inputs if s.name == "A" and s.type == "RGBA"][0]
        bi = [s for s in n.inputs if s.name == "B" and s.type == "RGBA"][0]
        for sock, v in ((fi, fac), (ai, a), (bi, b)):
            if isinstance(v, tuple): sock.default_value = (*v, 1) if len(v) == 3 else v
            elif isinstance(v, (int, float)): sock.default_value = v
            else: self.L.new(v, sock)
        return [s for s in n.outputs if s.type == "RGBA"][0]
    def attr(self, name):
        a = self.N.new("ShaderNodeAttribute"); a.attribute_name = name; return a.outputs["Fac"]
    def bump(self, h, strength, dist=0.002):
        b = self.N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = strength
        b.inputs["Distance"].default_value = dist
        self.L.new(h, b.inputs["Height"]); self.L.new(b.outputs["Normal"], self.b.inputs["Normal"])
    def set(self, name, v):
        if isinstance(v, (int, float)): self.b.inputs[name].default_value = v
        elif isinstance(v, tuple): self.b.inputs[name].default_value = (*v, 1)
        else: self.L.new(v, self.b.inputs[name])

WAL_DARK, WAL_MID, WAL_LIGHT = (0.016, 0.0088, 0.0055), (0.044, 0.025, 0.0150), (0.095, 0.056, 0.031)
if GOTHIC:   # ebonised oak: near black, the grain only just showing warm where the light catches it
    WAL_DARK, WAL_MID, WAL_LIGHT = (0.0045, 0.0032, 0.0025), (0.012, 0.0085, 0.006), (0.032, 0.021, 0.013)

def walnut(name, axis, tone=1.0, uv=None):
    """Dark oiled walnut. Long wavy grain along `axis`, a broad figure, fine pores."""
    M = Mat(name)
    s = [1.0, 1.0, 1.0]; s["xyz".index(axis)] = 0.05
    v = M.coords(s, uv)
    grain = M.noise(v, 46, 10, 0.64, 2.6)
    figure = M.noise(v, 3.2, 4, 0.5, 0.8)
    s2 = [1.0, 1.0, 1.0]; s2["xyz".index(axis)] = 0.12
    pores = M.noise(M.coords(s2, uv), 420, 2, 0.5)
    t = lambda c: tuple(x*tone for x in c)
    col = M.ramp(grain, [(0.30, t(WAL_DARK)), (0.55, t(WAL_MID)), (0.78, t(WAL_LIGHT))])
    col = M.mix(M.rng(figure, 0.35, 0.7, 0.0, 0.55), col, t(WAL_DARK))
    col = M.mix(M.rng(pores, 0.55, 0.75, 0.0, 0.35), col, (0.008, 0.004, 0.002))
    M.set("Base Color", col)
    M.set("Roughness", M.rng(figure, 0.2, 0.8, 0.34, 0.5))
    M.bump(pores, 0.08, 0.001)
    return M.m

def plaster(name, c0, c1, scale=1.0):
    """Hand-trowelled limewash: soft clouds of two tones and a faint trowel texture."""
    M = Mat(name)
    v = M.coords((1, 1, 1))
    cloud = M.noise(v, 1.6*scale, 8, 0.62, 0.4)
    fine = M.noise(v, 22*scale, 6, 0.6)
    col = M.ramp(cloud, [(0.32, c0), (0.70, c1)])
    col = M.mix(M.rng(fine, 0.4, 0.7, 0.0, 0.18), col, tuple(x*0.75 for x in c0))
    M.set("Base Color", col); M.set("Roughness", 0.85)
    M.bump(fine, 0.12, 0.003)
    return M.m

def oak_floor(name):
    """Smoked oak herringbone. Grain runs along each block's own UV ('grain'); 'var' tints each block."""
    M = Mat(name)
    v = M.coords((0.06, 1, 1), "grain")
    grain = M.noise(v, 55, 10, 0.62, 2.0)
    rays = M.noise(M.coords((0.4, 1, 1), "grain"), 160, 3, 0.5)
    k = 0.5 if GOTHIC else 1.0                         # the gothic room's boards are older and darker
    col = M.ramp(grain, [(0.30, (0.030*k, 0.017*k, 0.009*k)), (0.56, (0.075*k, 0.044*k, 0.023*k)), (0.80, (0.128*k, 0.080*k, 0.042*k))])
    var = M.attr("var")
    hsv = M.N.new("ShaderNodeHueSaturation"); M.L.new(col, hsv.inputs["Color"])
    M.L.new(M.rng(var, 0, 1, 0.72, 1.22), hsv.inputs["Value"])
    col = M.mix(M.rng(rays, 0.6, 0.8, 0, 0.3), hsv.outputs["Color"], (0.01, 0.006, 0.003))
    M.set("Base Color", col); M.set("Roughness", 0.5)
    M.bump(rays, 0.05, 0.001)
    return M.m

def emit(name, col, strength):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.remove(N["Principled BSDF"]); e = N.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*col, 1); e.inputs["Strength"].default_value = strength
    L.new(e.outputs[0], N["Material Output"].inputs["Surface"]); return m

def sky_mat(name):
    """Plain dusk gradient: indigo overhead fading to a low rose-amber glow. No picture yet."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.remove(N["Principled BSDF"]); e = N.new("ShaderNodeEmission")
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -0.4; mr.inputs["From Max"].default_value = 4.2
    L.new(sp.outputs[2], mr.inputs["Value"])
    r = N.new("ShaderNodeValToRGB"); L.new(mr.outputs[0], r.inputs[0]); els = r.color_ramp.elements
    stops = [(0.0, (0.42, 0.20, 0.12)), (0.22, (0.46, 0.24, 0.17)), (0.40, (0.20, 0.13, 0.22)),
             (0.62, (0.07, 0.07, 0.17)), (1.0, (0.02, 0.025, 0.07))]
    while len(els) < len(stops): els.new(0.5)
    for el, (p, c) in zip(els, stops): el.position = p; el.color = (*c, 1)
    L.new(r.outputs[0], e.inputs["Color"]); e.inputs["Strength"].default_value = float(os.environ.get("SKY_E", 2.2))
    L.new(e.outputs[0], N["Material Output"].inputs["Surface"]); return m

SCANNED = os.environ.get("MATS", "") == "scanned"   # scanned Poly Haven materials in place of the procedural ones
if SCANNED: exec(open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[sys.argv.index("-P")+1])), "materials.py"), encoding="utf-8").read())
WX, WY, WZ = walnut("walnut_x", "x"), walnut("walnut_y", "y"), walnut("walnut_z", "z")
WZ_BACK = walnut("walnut_back", "z", 0.8)
GREEN = plaster("green_plaster", (0.016, 0.034, 0.024), (0.030, 0.056, 0.040))
CEIL = plaster("ceiling_plaster", (0.17, 0.14, 0.105), (0.24, 0.20, 0.15), 0.8) if not GOTHIC else        plaster("ceiling_plaster", (0.030, 0.025, 0.020), (0.046, 0.038, 0.030), 0.8)
FLOOR = oak_floor("oak")
UNDER = Mat("underlay").m; UNDER.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.004, 0.003, 0.002, 1)
LED = emit("led", (1.0, 0.58, 0.28), float(os.environ.get("LED_E", 30.0)))
SKY = sky_mat("sky")

# ================================================================ geometry helpers
groups = {}                # group name -> list of objects (joined later)
def add(group, o):
    groups.setdefault(group, []).append(o); return o

def mesh_obj(bm, name):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); return o

def box(name, x0, x1, y0, y1, z0, z1, mat, bevel=0.0, group=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector(((x0+x1)/2 + v.co.x*(x1-x0), (y0+y1)/2 + v.co.y*(y1-y0), (z0+z1)/2 + v.co.z*(z1-z0)))
    o = mesh_obj(bm, name); o.data.materials.append(mat)
    if bevel:
        md = o.modifiers.new("bv", "BEVEL"); md.width = bevel; md.segments = 2; md.limit_method = "ANGLE"
    if group: add(group, o)
    return o

def arch_outline(u0, u1, zb, zs, seg=40):
    """Closed outline (u, z): bottom edge, sides up to the spring line, semicircle on top."""
    r = (u1-u0)/2; uc = (u0+u1)/2
    pts = [(u0, zb), (u1, zb), (u1, zs)]
    for i in range(1, seg):
        a = math.pi*i/seg; pts.append((uc + r*math.cos(a), zs + r*math.sin(a)))
    pts.append((u0, zs)); return pts

def pointed_outline(u0, u1, zb, zs, r, seg=24):
    """Closed (u, z) outline of a pointed (Gothic) arch: straight jambs to zs, then two arcs of radius r whose
    centres sit on the spring line at u0+r and u1-r. Offsetting u0/u1 and r by the same d gives a concentric arch."""
    uc = (u0+u1)/2; h = math.sqrt(r*r - (u0+r-uc)**2)
    a_top = math.atan2(h, uc-(u1-r))              # angle of the apex seen from either arc centre
    pts = [(u0, zb), (u1, zb)] if zb < zs - 1e-6 else []
    pts.append((u1, zs))
    for i in range(1, seg):                       # right side: arc centred at u1-r... mirrored below
        a = a_top*i/seg; pts.append((u1-r + r*math.cos(a), zs + r*math.sin(a)))
    pts.append((uc, zs+h))
    for i in range(seg-1, 0, -1):                 # left side: arc centred at u0+r
        a = math.pi - a_top*i/seg; pts.append((u0+r + r*math.cos(a), zs + r*math.sin(a)))
    pts.append((u0, zs)); return pts

def circle_outline(uc, zc, r, seg=48):
    return [(uc + r*math.cos(TAU*i/seg), zc + r*math.sin(TAU*i/seg)) for i in range(seg)]

def opening(d=0.0):
    """The window opening grown by d all round (d<0 shrinks it, raising the bottom)."""
    return pointed_outline(O0-d, O1+d, SILL-d, SPRING, RA+d)

def prism(name, pts, wall, d0, d1, mat):
    """Extrude a (u, z) outline. wall 'R' = plane x (u is y, depth along x); 'L' = plane y (u is x, depth along y)."""
    bm = bmesh.new()
    def P(u, z, d): return Vector((d, u, z)) if wall == "R" else Vector((u, d, z))
    a = [bm.verts.new(P(u, z, d0)) for u, z in pts]; b = [bm.verts.new(P(u, z, d1)) for u, z in pts]
    bm.faces.new(a[::-1]); bm.faces.new(b)
    n = len(pts)
    for i in range(n):
        j = (i+1) % n; bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = mesh_obj(bm, name); o.data.materials.append(mat); return o

def cut(o, cutter, solver="EXACT"):
    md = o.modifiers.new("cut", "BOOLEAN"); md.object = cutter; md.operation = "DIFFERENCE"; md.solver = solver
    return o

def apply_all(o):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear(); old = o.data; o.data = me; bpy.data.meshes.remove(old)

cutters = []
def cutter(o):
    cutters.append(o); o.hide_render = True; return o

def fluted(name, wall, u0, u1, d0, d1, z0, z1, mat, flutes=3, group=None):
    """A pilaster with vertical flutes cut into its face."""
    p = box(name, *( (d0, d1, u0, u1) if wall == "R" else (u0, u1, d0, d1) ), z0, z1, mat, 0.003)
    w = (u1-u0); fw = w*0.13; gap = (w - flutes*fw)/(flutes+1)
    for i in range(flutes):
        a = u0 + gap + i*(fw+gap)
        c = box(name+"_f", *( (d1-0.006, d1+0.01, a, a+fw) if wall == "R" else (a, a+fw, d1-0.006, d1+0.01) ),
                z0+0.09, z1-0.09, mat)
        cutter(c); md = p.modifiers.new("f", "BOOLEAN"); md.object = c; md.operation = "DIFFERENCE"; md.solver = "EXACT"
        p.modifiers.move(len(p.modifiers)-1, 0)
    if group: add(group, p)
    return p

# ================================================================ shell: walls
# Left wall (plane y=0) and right wall (plane x=0), 0.32 thick behind their planes. The tall room's window wall is
# thick masonry, its plastered face standing where the panelling's face was (x = FACE), with no panel bay on it.
# Each wall's room face stops exactly at the corner: a face running on inside the other wall bakes a light seam there.
FACE = 0.016 if TALL else 0.0
# VAULT: the bookcase (built at x 0..BW) is brought forward into the alcove by BOOK_DX, its end meeting the seat's front
BOOK_DX = FACE - VAULT_DEEP + VAULT_SEAT if VAULT else 0.0
if VAULT:   # the bookcase built in: the wall's face comes forward to the bookcase front, beside it and above it
    _b0, _b1 = BOOK_DX, BW + BOOK_DX
    lw = add("walls", box("left_wall", _b0, _b1, -0.32, 0.0, 0.0, H+0.05, GREEN))
    if TALLCASE:   # beside the bookcase, below its top, the wall comes in section-wide pieces (each baked on its own,
        # lwseg0..2): a library that outgrows the shelves gets more sections there, and the page takes the piece away
        STEP = (BW - 4*0.05)/3 + 0.05
        for k in range(EXTRA_BAYS):
            add(f"lwseg{k}", box("left_wall", _b1 + k*STEP, _b1 + (k + 1)*STEP, -0.32, BD, 0.0, BC_H, GREEN))
        add("walls", box("left_wall", _b1 + EXTRA_BAYS*STEP, EXT_X, -0.32, BD, 0.0, BC_H, GREEN))
        add("walls", box("left_wall", _b1, EXT_X, -0.32, BD, BC_H, H+0.05, GREEN))
    else: add("walls", box("left_wall", _b1, EXT, -0.32, BD, 0.0, H+0.05, GREEN))
    add("walls", box("left_wall", _b0, _b1, 0.0, BD, BC_H, H+0.05, GREEN))
    add("walls", box("left_wall", FACE - VAULT_DEEP - WALL_T, _b0, -0.32, BD, 0.0, H+0.05, GREEN))   # the alcove's side
else: lw = add("walls", box("left_wall", FACE, EXT, -0.32, 0.0, 0.0, H+0.05, GREEN))
rw = add("walls", box("right_wall", -WALL_T, FACE, 0.0 if TALL else -0.32, EXT, 0.0, H+0.05, GREEN))

def splayed(d=0.0):
    """The opening at the room face of a splayed reveal, grown by d: wider by SPL each side and up the arch, the sill
    level (same point count as opening(), so the two can be lofted into one another)."""
    return pointed_outline(O0-d-SPL, O1+d+SPL, SILL-d, SPRING, RA+d+SPL)
def loft(name, sections, mat):
    """A closed solid through (x, outline) sections on the window wall; every outline has the same number of points."""
    bm = bmesh.new()
    rings = [[bm.verts.new(Vector((x, u, z))) for u, z in pts] for x, pts in sections]
    bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
    for a, b in zip(rings, rings[1:]):
        for i in range(len(a)):
            j = (i+1) % len(a); bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = mesh_obj(bm, name); o.data.materials.append(mat); return o
def reveal(d, x_out, x_in):
    """Through the wall: straight from outside to the tracery, then splaying out to the room face (and on, to x_in)."""
    s = [(x_out, opening(d)), (SX1, opening(d)), (FACE, splayed(d))]
    return s + [(x_in, splayed(d))] if x_in > FACE + 1e-6 else s

if TALL and not VAULT:
  def window_surround():
    LT = 0.03                                           # the reveal's stone lining, through the full wall
    cut(rw, cutter(loft("opening_cut", reveal(LT, -WALL_T-0.3, FACE+0.3), WZ)))
    lining = loft("lining", reveal(LT, -WALL_T, FACE), WZ)
    cut(lining, cutter(loft("lining_cut", reveal(0.0, -WALL_T-0.3, FACE+0.3), WZ))); add("walls", lining)
    # a dressed stone surround on the plaster round the splayed opening, standing on the sill
    CW = 0.08
    ring = prism("casing", pointed_outline(O0-SPL-CW, O1+SPL+CW, SILL+0.005, SPRING, RA+SPL+CW), "R", FACE-0.01, FACE+0.025, WY)
    cut(ring, cutter(prism("casing_cut", pointed_outline(O0-SPL, O1+SPL, SILL-0.1, SPRING, RA+SPL), "R", -0.2, 0.2, WY)))
    md = ring.modifiers.new("bv", "BEVEL"); md.width = 0.006; md.segments = 2; md.limit_method = "ANGLE"
    add("walls", ring)
    # the sill: one deep slab through the reveal to the tracery, its nosing and horns out on the room face
    box("stool", SX0-0.03, FACE+0.06, O0-SPL-CW-0.02, O1+SPL+CW+0.02, SILL+0.005, SILL+0.045, WY, 0.008, "walls")
    box("apron", FACE, FACE+0.026, O0-SPL-CW, O1+SPL+CW, SILL-0.13, SILL+0.005, WY, 0.004, "walls")
  each_window(window_surround)

# Window bay: a walnut panel wall from the bookcase to the far pilaster, the opening cut through it.
if not TALL: bay = add("walls", box("bay_panel", 0.0, 0.016, BAY0, BAY1, 0.0, H, WZ))
def window_surround():
  opening_c = cutter(prism("opening_cut", opening(), "R", -0.6, 0.3, WZ))
  cut(rw, opening_c); cut(bay, opening_c)
  # casing (architrave) following the pointed arch
  CW = 0.08
  ring = prism("casing", pointed_outline(O0-CW, O1+CW, SILL+0.005, SPRING, RA+CW), "R", 0.016, 0.046, WY)
  ring_in = cutter(prism("casing_cut", pointed_outline(O0, O1, SILL-0.1, SPRING, RA), "R", -0.1, 0.2, WY))
  cut(ring, ring_in); add("walls", ring)
  md = ring.modifiers.new("bv", "BEVEL"); md.width = 0.004; md.segments = 2; md.limit_method = "ANGLE"
  # walnut lining round the inside of the opening, through the full wall depth
  lining = prism("lining", opening(), "R", -0.33, 0.016, WZ)
  cut(lining, cutter(prism("lining_cut", opening(-0.018), "R", -0.5, 0.2, WZ))); add("walls", lining)
  # a fluted pilaster on the far side of the bay (the bookcase closes the near side), plinth block, capital
  for a, b in ((O1+0.1, O1+0.32),):   # pilaster on the far side of each window
      fluted("bay_pilaster", "R", a+0.012, b-0.012, 0.016, 0.044, 0.16, 2.74, WZ, 3, "walls")
      box("bay_plinth", 0.016, 0.054, a+0.004, b-0.004, 0.0, 0.2, WZ, 0.004, "walls")
      box("bay_capital", 0.016, 0.058, a+0.002, b-0.002, 2.72, 2.80, WY, 0.004, "walls")
  # stool (inner sill), apron and the raised panel under the window
  box("stool", -0.215, 0.075, O0-0.12, O1+0.14, SILL+0.005, SILL+0.04, WY, 0.005, "walls")
  if O0 > BENCH_Y1:   # no seat under this window: the panelling under it shows
      box("under_rail_b", 0.016, 0.038, O0-0.08, O1+0.08, 0.14, 0.20, WY, 0.003, "walls")
      for a, b in ((O0-0.08, O0-0.02), (O1+0.02, O1+0.08)):
          box("under_stile", 0.016, 0.038, a, b, 0.20, SILL-0.12, WZ, 0.003, "walls")
      box("under_field", 0.016, 0.030, O0+0.02, O1-0.02, 0.24, SILL-0.16, WY, 0.006, "walls")
  box("apron", 0.016, 0.040, O0-0.08, O1+0.08, SILL-0.12, SILL+0.005, WY, 0.003, "walls")
if not TALL:
    each_window(window_surround)
    # a frieze rail across the bay above the arch
    box("bay_frieze", 0.016, 0.036, BAY0, BAY1, 2.80, 2.86, WY, 0.003, "walls")

# Wainscot on the plaster runs: backing, rails, stiles, chair rail.
def wainscot(wall, u0, u1):
    def B(name, a, b, d0, d1, z0, z1, mat, bev=0.003):
        if wall == "L": return box(name, a, b, d0, d1, z0, z1, mat, bev, "walls")
        return box(name, d0, d1, a, b, z0, z1, mat, bev, "walls")
    horiz = WX if wall == "L" else WY
    B("ws_back", u0, u1, 0.0, 0.012, 0.14, 0.88, WZ_BACK, 0)
    B("ws_rail_lo", u0, u1, 0.012, 0.034, 0.14, 0.22, horiz)
    B("ws_rail_hi", u0, u1, 0.012, 0.034, 0.78, 0.86, horiz)
    B("ws_chair", u0, u1, 0.0, 0.05, 0.86, 0.91, horiz, 0.006)
    B("ws_chair_b", u0, u1, 0.0, 0.035, 0.91, 0.93, horiz, 0.003)
    n = max(1, round((u1-u0)/0.56)); step = (u1-u0)/n
    for i in range(n+1):
        a = u0 + i*step - 0.035; a = max(u0, min(u1-0.07, a))
        B("ws_stile", a, a+0.07, 0.012, 0.034, 0.22, 0.78, WZ)
    for i in range(n):
        a = u0 + i*step + 0.07; b = u0 + (i+1)*step - 0.07
        B("ws_field", a, b, 0.012, 0.024, 0.28, 0.72, WZ, 0.008)
    B("baseboard", u0, u1, 0.0, 0.03, 0.0, 0.14, horiz, 0.004)
    B("base_cap", u0, u1, 0.0, 0.04, 0.12, 0.145, horiz, 0.004)
wainscot("L", BW, EXT)
wainscot("R", BAY1, EXT)


# ================================================================ the window seat
# A built-in walnut seat from the bookcase to the second window (panelled front, plain ends level with the seat),
# one emerald velvet cushion with gold piping and a stack of books.
def velvet(name, dark, light):
    M = Mat(name); v = M.coords((1, 1, 1))
    crush = M.noise(v, 16, 6, 0.62, 1.6)               # crushed pile catching the light in patches
    fine = M.noise(v, 380, 2, 0.5)
    col = M.ramp(crush, [(0.32, dark), (0.72, light)])
    geo = M.N.new("ShaderNodeNewGeometry")
    col = M.mix(M.rng(geo.outputs["Pointiness"], 0.5, 0.58, 0.0, 0.3), col, tuple(min(1, c*1.5) for c in light))
    M.set("Base Color", col); M.set("Roughness", 0.95); M.set("Specular IOR Level", 0.15)
    M.bump(M.op("ADD", fine, M.op("MULTIPLY", crush, 0.5)), 0.12, 0.002)
    return M.m

def damask(name, ground, motif):
    M = Mat(name); v = M.coords((1, 1, 1))
    vor = M.N.new("ShaderNodeTexVoronoi"); M.L.new(v, vor.inputs["Vector"]); vor.inputs["Scale"].default_value = 20
    vor.inputs["Randomness"].default_value = 0.35
    d = vor.outputs["Distance"]
    flower = M.op("MAXIMUM", M.rng(d, 0.16, 0.12, 0.0, 1.0), M.rng(M.op("ABSOLUTE", M.op("SUBTRACT", d, 0.36)), 0.035, 0.015, 0.0, 1.0))
    weave = M.noise(M.coords((1, 1, 1)), 520, 2, 0.5)
    col = M.mix(flower, ground, motif)
    col = M.mix(M.rng(weave, 0.4, 0.65, 0.0, 0.25), col, tuple(c*0.6 for c in ground))
    M.set("Base Color", col); M.set("Roughness", 0.7)
    M.bump(M.op("ADD", M.op("MULTIPLY", flower, 0.6), M.op("MULTIPLY", weave, 0.3)), 0.25, 0.0015)
    return M.m

def knit(name, col0, col1):
    """Chunky cream cable knit: twisted cables down the throw and a fine stitch texture."""
    M = Mat(name)
    cab = M.wave(M.coords((1, 1, 1)), 16, 7.0, "Y")
    st = M.noise(M.coords((1, 1, 1)), 260, 3, 0.6)
    h = M.op("ADD", M.op("MULTIPLY", cab, 0.7), M.op("MULTIPLY", st, 0.5))
    col = M.ramp(h, [(0.25, col0), (0.8, col1)])
    M.set("Base Color", col); M.set("Roughness", 0.95)
    M.bump(h, 0.6, 0.004)
    return M.m

def cloth(name, col):
    M = Mat(name); n = M.noise(M.coords((1, 1, 1)), 300, 3, 0.6)
    M.set("Base Color", M.mix(M.rng(n, 0.4, 0.7, 0.0, 0.3), col, tuple(c*0.55 for c in col))); M.set("Roughness", 0.75)
    M.bump(n, 0.1, 0.001); return M.m

VELVET = velvet("velvet_emerald", (0.002, 0.018, 0.009), (0.010, 0.060, 0.030))
VELVET_DK = velvet("velvet_pine", (0.003, 0.016, 0.009), (0.013, 0.058, 0.032))
VELVET_OX = velvet("velvet_oxblood", (0.030, 0.004, 0.004), (0.11, 0.018, 0.014))
DAMASK = damask("damask_gold", (0.20, 0.13, 0.035), (0.055, 0.040, 0.016))
GOLD = Mat("gold_trim"); GOLD.set("Base Color", (0.36, 0.24, 0.075)); GOLD.set("Roughness", 0.45); GOLD = GOLD.m
KNIT = knit("knit_cream", (0.30, 0.26, 0.20), (0.62, 0.55, 0.43))
PAGES = Mat("pages"); _w = PAGES.wave(PAGES.coords((1, 1, 1)), 900, 0.0, "Z")
PAGES.set("Base Color", PAGES.mix(PAGES.rng(_w, 0.3, 0.7, 0.0, 0.35), (0.62, 0.55, 0.40), (0.42, 0.36, 0.25))); PAGES.set("Roughness", 0.9); PAGES = PAGES.m

def soft_box(name, x0, x1, y0, y1, z0, z1, mat, r=0.03, sub=1, group="bench"):
    o = box(name, x0, x1, y0, y1, z0, z1, mat)
    md = o.modifiers.new("bv", "BEVEL"); md.width = r; md.segments = 3; md.limit_method = "NONE"
    if sub: ss = o.modifiers.new("ss", "SUBSURF"); ss.levels = ss.render_levels = sub
    return add(group, o)

def puffy(name, x0, x1, y0, y1, z0, z1, mat, puff=0.026, r=0.045, group="bench"):
    """A stuffed cushion: the top domes up (falling away to the edges), the sides round out at mid-height."""
    o = box(name, x0, x1, y0, y1, z0, z1, mat)
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=14, use_grid_fill=True)
    xc, yc, hx, hy = (x0+x1)/2, (y0+y1)/2, (x1-x0)/2, (y1-y0)/2
    for v in bm.verts:
        p = v.co; t = (p.z - z0)/(z1 - z0)
        fx = max(0.0, 1 - ((p.x - xc)/hx)**2)
        ey = max(0.0, abs(p.y - yc) - (hy - 0.22)); fy = max(0.0, 1 - (ey/0.22)**2)
        bulge = 4*t*(1-t)
        p.z += puff*(fx**0.6)*(fy**0.6)*t
        if abs(abs(p.x - xc) - hx) < 1e-5: p.x += 0.012*bulge*(1 if p.x > xc else -1)
        if abs(abs(p.y - yc) - hy) < 1e-5: p.y += 0.012*bulge*(1 if p.y > yc else -1)
    bm.to_mesh(o.data); bm.free()
    for f in o.data.polygons: f.use_smooth = True
    md = o.modifiers.new("bv", "BEVEL"); md.width = r; md.segments = 4; md.limit_method = "ANGLE"; md.angle_limit = math.radians(40)
    ss = o.modifiers.new("ss", "SUBSURF"); ss.levels = ss.render_levels = 2
    return add(group, o)

def rope(name, pts, r, mat, seg=8, closed=True):
    """Loft a circle along a path of Vectors (piping, cord)."""
    pts = [Vector(p) for p in pts]; n = len(pts); bm = bmesh.new(); rings = []
    T0 = (pts[1]-pts[0]).normalized(); ref = Vector((0, 0, 1)) if abs(T0.z) < 0.9 else Vector((1, 0, 0))
    N = T0.cross(ref).normalized()
    for k, p in enumerate(pts):
        a, b = (pts[(k+1) % n], pts[k-1]) if closed else (pts[min(k+1, n-1)], pts[max(k-1, 0)])
        T = (a - b).normalized(); N = (N - T*N.dot(T)).normalized(); Bv = T.cross(N)
        rings.append([bm.verts.new(p + r*(N*math.cos(TAU*i/seg) + Bv*math.sin(TAU*i/seg))) for i in range(seg)])
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for a, b in pairs:
        for i in range(seg): bm.faces.new((a[i], a[(i+1) % seg], b[(i+1) % seg], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = mesh_obj(bm, name); o.data.materials.append(mat); return o

def round_rect(x0, x1, y0, y1, z, rc, n=5):
    pts = []
    for cx, cy, a0 in ((x1-rc, y1-rc, 0), (x0+rc, y1-rc, 90), (x0+rc, y0+rc, 180), (x1-rc, y0+rc, 270)):
        for i in range(n+1):
            a = math.radians(a0 + 90*i/n); pts.append((cx + rc*math.cos(a), cy + rc*math.sin(a), z))
    return pts

def pillow(name, w, h, t, mat, trim, M, n=20, pinch=0.06):
    """A square pillow with pinched corners and a piped seam, built flat (width x, height y, front +z), then placed by M."""
    bm = bmesh.new(); F = {}; Bk = {}
    g = lambda q: max(0.0, 1 - abs(q)**2.4)**0.5
    def xy(u, v): return (u*w/2*(1 - pinch*(1-v*v)), v*h/2*(1 - pinch*(1-u*u)))
    for i in range(n+1):
        for j in range(n+1):
            u, v = -1 + 2*i/n, -1 + 2*j/n; x, y = xy(u, v); z = t*g(u)*g(v)
            F[i, j] = bm.verts.new((x, y, z))
            Bk[i, j] = F[i, j] if i in (0, n) or j in (0, n) else bm.verts.new((x, y, -z*0.8))
    for i in range(n):
        for j in range(n):
            bm.faces.new((F[i, j], F[i+1, j], F[i+1, j+1], F[i, j+1]))
            bm.faces.new((Bk[i, j+1], Bk[i+1, j+1], Bk[i+1, j], Bk[i, j]))
    # faces are wound outward by construction (front +z, back -z); recalc_face_normals gets the thin, pinched
    # edges wrong and turns the front inward, so the front would be culled as unseen
    p = mesh_obj(bm, name); p.data.materials.append(mat)
    border = [xy(-1 + 2*i/n, -1) for i in range(n)] + [xy(1, -1 + 2*j/n) for j in range(n)] + \
             [xy(1 - 2*i/n, 1) for i in range(n)] + [xy(-1, 1 - 2*j/n) for j in range(n)]
    pipe = rope(name + "_piping", [(x, y, 0) for x, y in border], 0.0065, trim, 8)
    for o in (p, pipe): o.data.transform(M); add("bench", o)

def lean(c_bottom, w, h, a, yaw=0.0, roll=0.0):
    """Matrix for a pillow whose bottom edge sits at c_bottom, leaning back toward the window by a (radians)."""
    sa, ca = math.sin(a), math.cos(a)
    R = Matrix(((0, -sa, ca), (1, 0, 0), (0, ca, sa))).to_4x4()
    c = Vector(c_bottom) + Vector((h/2*sa, 0, h/2*ca))
    return Matrix.Translation(c) @ Matrix.Rotation(yaw, 4, "Z") @ R @ Matrix.Rotation(roll, 4, "Z")

YA, YB = BENCH_Y0 + 0.04, BENCH_Y1 - 0.04          # inside faces of the two end panels
# carcass: recessed toe kick, panelled front, seat board with a nosed edge
add("bench", box("bench_plinth", 0.05, SD-0.05, YA, YB, 0.0, 0.10, WZ_BACK))
add("bench", box("bench_front", SD-0.02, SD, YA, YB, 0.10, ST-0.035, WY))
add("bench", box("bench_rail_lo", SD, SD+0.018, YA, YB, 0.10, 0.15, WY, 0.003))
add("bench", box("bench_rail_hi", SD, SD+0.018, YA, YB, ST-0.08, ST-0.035, WY, 0.003))
nf = max(1, round((YB-YA)/0.62)); step = (YB-YA)/nf
for i in range(nf+1):
    a = min(max(YA, YA + i*step - 0.03), YB-0.06)
    add("bench", box("bench_stile", SD, SD+0.018, a, a+0.06, 0.15, ST-0.08, WZ, 0.003))
for i in range(nf):
    a, b = YA + i*step + 0.055, YA + (i+1)*step - 0.055
    add("bench", box("bench_field", SD, SD+0.012, a, b, 0.17, ST-0.10, WY, 0.008))
    k = bmesh.new(); bmesh.ops.create_uvsphere(k, u_segments=16, v_segments=10, radius=0.014)
    for v in k.verts: v.co = Vector((SD + 0.026 + v.co.x*0.9, (a+b)/2 + v.co.y, (0.17+ST-0.10)/2 + v.co.z))
    kn = mesh_obj(k, "bench_knob"); kn.data.materials.append(GOLD); add("bench", kn)
add("bench", box("bench_seat", 0.03, SD+0.03, YA, YB, ST-0.035, ST, WY, 0.006))
add("bench", box("bench_nosing", SD, SD+0.024, YA, YB, ST-0.06, ST-0.035, WY, 0.004))
# plain end panels, flush with the seat: no arms
for y0, y1 in ((BENCH_Y0, YA), (YB, BENCH_Y1)):
    add("bench", box("bench_end", 0.016, SD+0.03, y0, y1, 0.0, ST, WZ, 0.003))
# one long cushion, piped in gold along both edges
for y0, y1 in ((YA+0.004, YB-0.004),):
    x0, x1 = 0.05, SD+0.025
    puffy("cushion", x0, x1, y0, y1, ST, ST+CT, VELVET)
    k = 0.29*0.045                                      # piping sits where the rounded edges turn
    for z in (ST+CT-k, ST+k):
        add("bench", rope("cushion_piping", round_rect(x0+k, x1-k, y0+k, y1-k, z, 0.04), 0.0065, GOLD))
CTOP = ST + CT - 0.022                                 # where things sink into the cushion
# two pillows at the left end, against the wall: a big gold damask one and a smaller oxblood velvet one in front
pillow("pillow", 0.50, 0.48, 0.09, DAMASK, GOLD, lean((0.24, YA+0.30, CTOP), 0.50, 0.48, math.radians(17), math.radians(-7), math.radians(3)))
pillow("pillow", 0.40, 0.38, 0.08, VELVET_OX, GOLD, lean((0.31, YA+0.62, CTOP), 0.40, 0.38, math.radians(22), math.radians(9), math.radians(-6)))
# (the stack of books on the cushion is drawn by the page: the books you're reading now)


# ================================================================ wall decor, between the bookcase and the first window:
# a brass sconce with a linen shade, and two small gilt-framed paintings hung one above the other beneath it
DY = (BD + 0.06 + WINDOWS[0][0] - SPL - 0.08) / 2      # middle of the bare wall (bookcase pilaster to window casing)
WX0 = 0.016                                            # the panel wall's face

def painting(name, kind, y0=0.0, z0=0.0, w=1.0, h=1.0):
    """A small oil landscape at dusk, done with noise: kind 'hills' or 'sea'."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links; b = N["Principled BSDF"]
    # the painting's own 0..1 across and up, from world position (the decor is joined into one mesh before baking)
    tc0 = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.vector_type = "POINT"
    mp.inputs["Location"].default_value = (0, -y0/w, -z0/h); mp.inputs["Scale"].default_value = (1, 1/w, 1/h)
    L.new(tc0.outputs["Object"], mp.inputs["Vector"])
    class _T: outputs = {"Generated": mp.outputs[0]}
    tc = _T
    sp = N.new("ShaderNodeSeparateXYZ"); L.new(mp.outputs[0], sp.inputs[0])
    u, v = sp.outputs[1], sp.outputs[2]
    def math(op, a, c=None):
        n = N.new("ShaderNodeMath"); n.operation = op
        for i, x in enumerate((a, c)):
            if x is None: continue
            if isinstance(x, (int, float)): n.inputs[i].default_value = x
            else: L.new(x, n.inputs[i])
        return n.outputs[0]
    def noise(scale, det=4, rough=0.55):
        n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = det
        n.inputs["Roughness"].default_value = rough; L.new(tc.outputs["Generated"], n.inputs["Vector"]); return n.outputs["Fac"]
    def ramp(fac, stops):
        r = N.new("ShaderNodeValToRGB"); L.new(fac, r.inputs[0]); els = r.color_ramp.elements
        while len(els) < len(stops): els.new(0.5)
        for e, (p, c) in zip(els, stops): e.position = p; e.color = (*c, 1)
        return r.outputs[0]
    def mix(fac, a, c):
        n = N.new("ShaderNodeMix"); n.data_type = "RGBA"; L.new(fac, n.inputs[0]); L.new(a, n.inputs[6]); L.new(c, n.inputs[7]); return n.outputs[2]
    if kind == "hills":
        horizon = math("ADD", math("MULTIPLY", noise(2.2, 3), 0.22), 0.30)
        sky = ramp(v, [(0.35, (0.48, 0.17, 0.05)), (0.55, (0.36, 0.20, 0.10)), (0.95, (0.06, 0.07, 0.12))])
        land = ramp(noise(9, 6), [(0.3, (0.035, 0.04, 0.02)), (0.7, (0.10, 0.09, 0.04))])
    else:
        horizon = math("ADD", math("MULTIPLY", noise(1.0, 2), 0.04), 0.40)
        sky = ramp(v, [(0.38, (0.55, 0.26, 0.08)), (0.6, (0.22, 0.14, 0.16)), (0.98, (0.04, 0.05, 0.10))])
        land = ramp(math("ADD", math("MULTIPLY", noise(18, 3), 0.5), math("MULTIPLY", v, 1.2)), [(0.2, (0.02, 0.03, 0.045)), (0.6, (0.20, 0.12, 0.06))])
    below = math("LESS_THAN", v, horizon)
    col = mix(below, sky, land)
    brush = math("ADD", math("MULTIPLY", noise(60, 2, 0.7), 0.12), 0.30)            # brushwork and old varnish
    tint = N.new("ShaderNodeMix"); tint.data_type = "RGBA"; tint.blend_type = "MULTIPLY"; tint.inputs[0].default_value = 1.0
    L.new(col, tint.inputs[6]); tint.inputs[7].default_value = (0.92, 0.82, 0.62, 1)
    bri = N.new("ShaderNodeMix"); bri.data_type = "RGBA"; bri.blend_type = "MULTIPLY"; bri.inputs[0].default_value = 1.0
    L.new(tint.outputs[2], bri.inputs[6]); cv = N.new("ShaderNodeCombineColor")
    for k in range(3): L.new(brush, cv.inputs[k])
    L.new(cv.outputs[0], bri.inputs[7])
    L.new(bri.outputs[2], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = 0.6
    return m

SLIP = cloth("frame_slip", (0.05, 0.035, 0.02))
GILT = Mat("frame_gilt"); GILT.set("Base Color", (0.075, 0.045, 0.012)); GILT.set("Roughness", 0.4); GILT = GILT.m
def frame(name, zc, w, h, kind):
    y0, y1, z0, z1, fw = DY - w/2, DY + w/2, zc - h/2, zc + h/2, 0.035
    add("decor", box(name+"_back", WX0, WX0+0.012, y0, y1, z0, z1, SLIP))
    add("decor", box(name+"_art", WX0+0.012, WX0+0.016, y0+fw, y1-fw, z0+fw, z1-fw, painting(name+"_paint", kind, y0+fw, z0+fw, w-2*fw, h-2*fw)))
    for a, b2, c, d in ((y0, y1, z0, z0+fw), (y0, y1, z1-fw, z1), (y0, y0+fw, z0+fw, z1-fw), (y1-fw, y1, z0+fw, z1-fw)):
        add("decor", box(name+"_gilt", WX0+0.012, WX0+0.034, a, b2, c, d, GILT, 0.004))
    # a thin inner bead, catching the light
    for a, b2, c, d in ((y0+fw, y1-fw, z0+fw-0.004, z0+fw), (y0+fw, y1-fw, z1-fw, z1-fw+0.004),
                        (y0+fw-0.004, y0+fw, z0+fw, z1-fw), (y1-fw, y1-fw+0.004, z0+fw, z1-fw)):
        add("decor", box(name+"_bead", WX0+0.012, WX0+0.022, a, b2, c, d, GOLD))

frame("frame_hi", 1.58, 0.26, 0.32, "hills")
frame("frame_lo", 1.19, 0.26, 0.32, "sea")

# small turned pieces (cylinders along z or x)
def cyl(name, x, y, z0, z1, r0, r1, mat, verts=32, axis="Z", group="decor"):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts, radius1=r0, radius2=r1, depth=z1-z0)
    o = mesh_obj(bm, name); o.data.materials.append(mat)
    if axis == "X":
        o.rotation_euler = (0, math.radians(90), 0); o.location = (x + (z1-z0)/2 + z0, y, 0)
    else:
        o.location = (x, y, (z0+z1)/2)
    sm = o.modifiers.new("ws", "WEIGHTED_NORMAL") if False else None
    for p in o.data.polygons: p.use_smooth = True
    return add(group, o)
def cyl_x(name, x0, x1, y, z, r, mat):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=r, radius2=r, depth=x1-x0)
    o = mesh_obj(bm, name); o.data.materials.append(mat)
    o.rotation_euler = (0, math.radians(90), 0); o.location = ((x0+x1)/2, y, z)
    for p in o.data.polygons: p.use_smooth = True
    return add("decor", o)
# (2026-12-04) The sconce is her bought vintage brass wall lantern (decor/sconce, S01099.glb: one 500k-face scan
# with a 4k PBR set), decimated to LANTERN_FACES. lantern() hangs one: its backplate's centre at `at` on a wall
# whose face points along `face` (horizontal), `h` tall. The glass is the pale, non-metal part of the scan's
# texture; it glows warm. Also hung on the bookcase's pilasters above the ladder's rail (bookcase section below).
SCONCE_GLB = os.path.join(os.path.dirname(os.path.abspath(sys.argv[sys.argv.index("-P")+1])), "decor", "sconce", "x", "S01099.glb")
LANTERN_H = 1.17                                       # the scan's own height (glTF units)
_LANTERN = {}
def sconce_brass_like(name):
    """(2026-12-04) The lantern's brass for turned rods with no scan of their own (the shelf rail, the ladder's
    handrails): its metal pixels' colour (sRGB p20 0.36/0.27/0.12, median 0.48/0.38/0.21, p80 0.60/0.48/0.28),
    roughness 0.30-0.43 (median 0.36) and metallic 0.95, as a fine mottle like the scan's. The bake drops glossy, so
    there it is dielectric with a brass-tinted shine, as the lantern is (and named brass for the page's shine mask)."""
    M = Mat(name); co = M.coords((1, 1, 1))
    mot = M.rng(M.noise(co, 60, 5, 0.6), 0.35, 0.65)
    col = M.mix(mot, (0.107, 0.060, 0.013), (0.316, 0.195, 0.065))
    col = M.mix(M.rng(M.noise(co, 8, 3, 0.5), 0.5, 0.75, 0.0, 0.4), col, (0.20, 0.12, 0.036))
    M.set("Base Color", col)
    M.L.new(M.rng(M.noise(co, 140, 4, 0.6), 0.3, 0.7, 0.30, 0.43), M.b.inputs["Roughness"])
    if MODE == "beauty": M.set("Metallic", 0.95)
    else: M.set("Specular Tint", col)
    return M.m
RAIL_BRASS = None
def rail_brass():
    global RAIL_BRASS
    if RAIL_BRASS is None: RAIL_BRASS = sconce_brass_like("rail_brass")
    return RAIL_BRASS
def _lantern_master():
    if "me" in _LANTERN: return _LANTERN
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=SCONCE_GLB)
    new = [o for o in bpy.data.objects if o not in before]
    src = next(o for o in new if o.type == "MESH")
    md = src.modifiers.new("dec", "DECIMATE"); md.ratio = min(1.0, float(EN("LANTERN_FACES", 24000))/len(src.data.polygons))
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(src.evaluated_get(dg)); me.name = "sconce_lantern"
    me.transform(src.matrix_world)
    vs = [v.co for v in me.vertices]; ymax = max(v.y for v in vs)
    plate = [v for v in vs if v.y > ymax - 0.03]            # the backplate's back face
    piv = Vector(((min(v.x for v in plate) + max(v.x for v in plate))/2, ymax, (min(v.z for v in plate) + max(v.z for v in plate))/2))
    me.transform(Matrix.Translation(-piv))                  # origin: the backplate's centre, on the wall
    for p in me.polygons: p.use_smooth = True
    m = me.materials[0]; m.name = "sconce_brass"            # (nook.py SHINE: brass)
    N, L = m.node_tree.nodes, m.node_tree.links
    bsdf = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    col = bsdf.inputs["Base Color"].links[0].from_socket
    met = bsdf.inputs["Metallic"].links[0].from_socket if bsdf.inputs["Metallic"].links else None
    lum = N.new("ShaderNodeRGBToBW"); L.new(col, lum.inputs[0])
    r1 = N.new("ShaderNodeMapRange"); L.new(lum.outputs[0], r1.inputs[0]); r1.inputs[1].default_value = float(EN("LANTERN_L0", 0.22)); r1.inputs[2].default_value = float(EN("LANTERN_L1", 0.45))
    glow = r1.outputs[0]
    if met:
        r2 = N.new("ShaderNodeMapRange"); L.new(met, r2.inputs[0]); r2.inputs[1].default_value = 0.6; r2.inputs[2].default_value = 0.25
        mul = N.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; L.new(glow, mul.inputs[0]); L.new(r2.outputs[0], mul.inputs[1]); glow = mul.outputs[0]
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.66, 0.34, 1)
    L.new(glow, bsdf.inputs["Emission Strength"])
    _LANTERN["plate_w"] = 2*max(abs(v.co.x) for v in me.vertices if v.co.y > -0.03)
    if MODE != "beauty" and met:                            # (preview/beauty keep the scan's metal)
        L.remove(bsdf.inputs["Metallic"].links[0]); bsdf.inputs["Metallic"].default_value = 0.0
        L.new(col, bsdf.inputs["Specular Tint"])
    vs = [v.co for v in me.vertices]; ymin = min(v.y for v in vs)
    ctr = Vector((0.0, ymin + (max(v.x for v in vs) - min(v.x for v in vs))/2, (min(v.z for v in vs) + max(v.z for v in vs))/2))
    _LANTERN.update(me=me, piv=piv, ctr=ctr)     # ctr: the middle of the glass (a round body: as deep as it is wide)
    for o in new: bpy.data.objects.remove(o, do_unlink=True)
    return _LANTERN
def lantern(name, at, face, h=0.40, group="decor"):
    """The brass lantern, its backplate centred on `at`, facing along `face`; returns the object (added to group)."""
    M = _lantern_master()
    o = bpy.data.objects.new(name, M["me"].copy()); sc.collection.objects.link(o)
    f = Vector(face).normalized(); yaw = math.atan2(f.y, f.x) + math.pi/2     # the scan looks along -y
    o.matrix_world = Matrix.Translation(at) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Scale(h/LANTERN_H, 4)
    return add(group, o) if group else o
def lantern_centre(at, face, h=0.40):
    """Where the lantern's light sits: in the glass, out from the plate."""
    M = _lantern_master(); f = Vector(face).normalized(); yaw = math.atan2(f.y, f.x) + math.pi/2
    return Matrix.Translation(at) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Scale(h/LANTERN_H, 4) @ M["ctr"]
SZ = float(EN("SCONCE_Z", 2.20))                       # the side wall's lantern: its backplate's centre
SCONCE_H = 0.40
lantern("sconce_lantern", (WX0, DY, SZ), (1, 0, 0), SCONCE_H)

if not TALL: box("bay_base", 0.016, 0.046, BENCH_Y1, BAY1, 0.0, 0.14, WY, 0.004, "walls")
# Crown moulding: three stepped bands. The bookcase gets a deeper version of the same profile.
def crown(wall, u0, u1, base, steps=((H-0.18, H-0.13, 0.05), (H-0.13, H-0.07, 0.09), (H-0.07, H, 0.13)), frieze=None):
    for i, (z0, z1, d) in enumerate(steps):
        e = 0.001*i
        if wall == "L": box("crown", u0, u1, base, base+d, z0+e, z1, WX, 0.004, "walls")
        else: box("crown", base, base+d, u0, u1, z0+e, z1, WY, 0.004, "walls")
    if frieze:
        z0, z1, d = frieze
        if wall == "L": box("crown_frieze", u0, u1, base, base+d, z0, z1, WX, 0.002, "walls")
        else: box("crown_frieze", base, base+d, u0, u1, z0, z1, WY, 0.002, "walls")
PANEL = 0.016
if VAULT: pass             # no cornice: the walls run on up to the vault
elif TALL:   # the bookcase stops well short of the high ceiling: one cornice runs round both walls, mitred in the corner
    _st = ((H-0.18, H-0.13, 0.04), (H-0.13, H-0.07, 0.08), (H-0.07, H, 0.12))
    crown("L", FACE, EXT, 0.0, steps=_st, frieze=(H-0.26, H-0.18, 0.01))
    crown("R", 0.0, EXT, FACE, steps=_st, frieze=(H-0.26, H-0.18, 0.01))
else:
    crown("L", BW, EXT, 0.0)
    # the window wall's crown meets the bookcase cornice in the corner, so it takes the cornice's exact profile (frieze
    # and all), stepped out from the panelling's face as the cornice steps out from the bookcase front: the mitres close
    crown("R", BD+0.025, EXT, 0.0, steps=((2.92, 2.97, PANEL+0.04), (2.97, 3.03, PANEL+0.08), (3.03, H, PANEL+0.12)),
          frieze=(2.84, 2.92, PANEL+0.01))

# ================================================================ floor: smoked-oak herringbone
def herringbone():
    bL, bW, gap = 0.60, 0.10, 0.0016
    bm = bmesh.new()
    guv = bm.loops.layers.uv.new("grain"); buv = bm.loops.layers.uv.new("bake")
    var = bm.verts.layers.float.new("var")
    rot = Matrix.Rotation(math.radians(45), 3, "Z")
    blocks = []
    for k in range(-60, 60):
        for m in range(-12, 12):
            sh = Vector((m*bL, -m*bL, 0))
            blocks.append((Vector((k*bW, k*bW, 0)) + sh, (bL, bW), 0))
            blocks.append((Vector((k*bW + bL, k*bW + bW - bL, 0)) + sh, (bW, bL), 1))
    for org, (sx, sy), kind in blocks:
        corners = [org + Vector((gap/2, gap/2, 0)), org + Vector((sx-gap/2, gap/2, 0)),
                   org + Vector((sx-gap/2, sy-gap/2, 0)), org + Vector((gap/2, sy-gap/2, 0))]
        w = [rot @ c for c in corners]
        xs = [c.x for c in w]; ys = [c.y for c in w]
        if max(xs) < (FACE - VAULT_DEEP - 0.05 if VAULT else -0.05) or min(xs) > EXT_X+0.1 or max(ys) < -0.05 or min(ys) > EXT+0.1: continue
        t = random.random(); off = Vector((random.random()*3, random.random()*3))
        vs = [bm.verts.new((c.x, c.y, 0.0)) for c in w]
        for v in vs: v[var] = t
        f = bm.faces.new(vs)
        for i, l in enumerate(f.loops):
            lc = corners[i] - org
            g = Vector((lc.x, lc.y)) if kind == 0 else Vector((lc.y, lc.x))
            l[guv].uv = g + off
            l[buv].uv = (l.vert.co.x/EXT*0.98+0.01, l.vert.co.y/EXT*0.98+0.01)
    o = mesh_obj(bm, "floor"); o.data.materials.append(FLOOR)
    # 'var' as a point attribute the material can read
    o.data.uv_layers.active = o.data.uv_layers["bake"]
    return o
_fl = add("floor", herringbone())
if EXT_X > EXT + 0.01:   # the long room's far floor, past where the room views reach: its own small bake (floorext)
    _fx = _fl.copy(); _fx.data = _fl.data.copy(); _fx.name = "floorext"; sc.collection.objects.link(_fx)
    for _o, _far in ((_fl, True), (_fx, False)):
        _bm = bmesh.new(); _bm.from_mesh(_o.data)
        bmesh.ops.delete(_bm, geom=[f for f in _bm.faces if (f.calc_center_median().x > EXT) == _far], context="FACES")
        _bm.to_mesh(_o.data); _bm.free()
    add("floorext", _fx)
box("floor_under", FACE - VAULT_DEEP - 0.1 if VAULT else -0.1, EXT_X+0.1, -0.1, EXT+0.1, -0.03, -0.0015, UNDER)   # baked under the gaps, not exported

# ================================================================ ceiling
_bm = bmesh.new()
_vs = [_bm.verts.new(c) for c in ((-0.2, -0.2, H), (-0.2, EXT+0.1, H), (EXT_X+0.1, EXT+0.1, H), (EXT_X+0.1, -0.2, H))]
_bm.faces.new(_vs)   # one downward-facing face, so nothing else claims its texels
_c = mesh_obj(_bm, "ceiling"); _c.data.materials.append(CEIL); add("ceiling", _c)

# ================================================================ bookcase (left wall, x 0..BW, y 0..BD)
# (2026-12-04) The cupboard doors under the ledge, panelled like a library's: a frame of stiles and rails round a
# fielded (raised, bevelled) panel in a moulded surround, and a brass
# knob with a rosette on each door at the pair's meeting edge. prefix "bc" (nook.py) or "bx" (props.py bayext).
KNOB = Mat("knob_brass"); KNOB.set("Base Color", (0.40, 0.25, 0.06)); KNOB.set("Specular Tint", (0.40, 0.25, 0.06)); KNOB.set("Roughness", 0.3); KNOB = KNOB.m
def cab_door(prefix, a, b, d, mat_z=None, mat_x=None, z0=0.135, z1=None):
    mz, mx = mat_z or WZ, mat_x or WX
    z1 = z1 if z1 is not None else LEDGE[0] - 0.026
    F = BD - 0.006                         # the frame's face (FLUSH: just behind the wall's face)
    P = []
    sw, rb, rt = 0.055, 0.075, 0.055                              # stile, bottom and top rail widths
    P.append(box(prefix + "_door", a, b, BD-0.03, F - 0.012, z0, z1, mz, 0.002))                    # the panel ground
    P.append(box(prefix + "_door_stile", a, a+sw, F-0.012, F, z0, z1, mz, 0.003))
    P.append(box(prefix + "_door_stile", b-sw, b, F-0.012, F, z0, z1, mz, 0.003))
    P.append(box(prefix + "_door_rail", a+sw, b-sw, F-0.012, F, z0, z0+rb, mx, 0.003))
    P.append(box(prefix + "_door_rail", a+sw, b-sw, F-0.012, F, z1-rt, z1, mx, 0.003))
    for pz0, pz1 in ((z0+rb, z1-rt),):          # (a short top panel too, until later on 2026-12-04)
        u0, u1 = a+sw, b-sw
        # the moulding round the opening: a small bead standing off the frame's inner edge
        for name, xa, xb, za, zb, m in (("_door_mould", u0, u0+0.012, pz0, pz1, mz), ("_door_mould", u1-0.012, u1, pz0, pz1, mz),
                                        ("_door_mould", u0, u1, pz0, pz0+0.012, mx), ("_door_mould", u0, u1, pz1-0.012, pz1, mx)):
            P.append(box(prefix + name, xa, xb, F-0.012, F+0.002, za, zb, m, 0.004))
        # the fielded panel: a raised centre, its edges bevelled down to the ground
        ins = 0.034
        P.append(box(prefix + "_door_field", u0+ins, u1-ins, F-0.012, F-0.002, pz0+ins, pz1-ins, mz, 0.009))
    # the knob, at the meeting edge, a third of the way down
    kx = (b - sw/2) if d == 0 else (a + sw/2); kz = z1 - (z1 - z0)*0.36
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=0.019, radius2=0.017, depth=0.004)
    ro = mesh_obj(bm, prefix + "_door_rose"); ro.data.materials.append(KNOB)
    ro.rotation_euler = (math.radians(-90), 0, 0); ro.location = (kx, F + 0.002, kz)
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.006, radius2=0.0075, depth=0.02)
    st = mesh_obj(bm, prefix + "_door_knob"); st.data.materials.append(KNOB)
    st.rotation_euler = (math.radians(-90), 0, 0); st.location = (kx, F + 0.014, kz)
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=0.0145)
    for v in bm.verts: v.co.y *= 0.78
    kn = mesh_obj(bm, prefix + "_door_knob"); kn.data.materials.append(KNOB); kn.location = (kx, F + 0.031, kz)
    for o in (ro, st, kn):
        for p_ in o.data.polygons: p_.use_smooth = True
    P += [ro, st, kn]
    return P
CASE_DZ = BC_H - 2.92 if VAULT else 0.0      # the tall bookcase: its top (plate, arches, capitals) raised by this much
CASE_TOP = 2.92 + CASE_DZ
add("bookcase", box("bc_back", 0.0, BW, 0.0, 0.016, 0.12, CASE_TOP, WZ_BACK))
# vertical V-groove boards on the back
for i in range(1, int(BW/0.14)):
    x = i*0.14
    add("bookcase", box("bc_groove", x-0.002, x+0.002, 0.016, 0.0175, 0.12, CASE_TOP, UNDER))
add("bookcase", box("bc_plinth", 0.0, BW, 0.016, BD-0.025, 0.0, 0.12, WX, 0.003))
add("bookcase", box("bc_toe", 0.0, BW, BD-0.025, BD-0.012, 0.0, 0.10, WX, 0.002))
UP_W = 0.05
bays = 3; inner = (BW - (bays+1)*UP_W)/bays
ups = [i*(UP_W+inner) for i in range(bays+1)]
SHELVES = [1.21, 1.55, 1.89, 2.23] + ([2.57, 2.91, 3.25] if TALLCASE else [])
LEDGE = (0.82, 0.865)
PIL = 0.022                # how thick the applied pilasters are; FLUSH sets them (and the uprights behind) back into the face
for x in ups:
    if FLUSH:   # the pilaster stands where the upright's front was: the upright stops behind it, so its flutes read
        add("bookcase", box("bc_upright", x, x+UP_W, 0.016, BD, 0.12, LEDGE[1], WZ, 0.003))
        add("bookcase", box("bc_upright", x, x+UP_W, 0.016, BD-PIL, LEDGE[1], CASE_TOP, WZ, 0.003))
    else: add("bookcase", box("bc_upright", x, x+UP_W, 0.016, BD, 0.12, CASE_TOP, WZ, 0.003))
add("bookcase", box("bc_ledge", 0.0, BW+0.012, 0.016, BD + (0.0 if FLUSH else 0.035), *LEDGE, WX, 0.005))
add("bookcase", box("bc_ledge_b", 0.0, BW+0.004, 0.016, BD + (-0.013 if FLUSH else 0.022), LEDGE[0]-0.02, LEDGE[0], WX, 0.003))
add("bookcase", box("bc_top", 0.0, BW, 0.016, BD, CASE_TOP - 0.07, CASE_TOP, WX))
for bi in range(bays):
    x0 = ups[bi] + UP_W; x1 = x0 + inner
    # shelves with a thicker front lip, LED strip tucked under each lip
    for z in SHELVES:
        add("bookcase", box("bc_shelf", x0, x1, 0.016, BD-0.02, z-0.028, z, WX, 0.002))
        add("bookcase", box("bc_lip", x0, x1, BD-0.03, BD-0.008, z-0.045, z, WX, 0.003))
    # lower cabinet: a raised-panel door per bay, split in two
    dw = (x1-x0)/2
    for d in range(2):
        a = x0 + d*dw + 0.004; b = a + dw - 0.008
        for o in cab_door("bc", a, b, d): add("bookcase", o)
    add("bookcase", box("bc_cab_back", x0, x1, 0.016, BD-0.03, 0.12, LEDGE[0], WZ_BACK))
# ---------------------------------------------------------------- the case's architecture (2026-12-04, her reference)
# Gothic Revival, in the window tracery's language: a moulded surround round each arch (a bead at the opening, a cove,
# a flat band, a stepped edge), the spandrels between the arches sunk and darker with a small turned boss, a stepped
# cornice along the top (flat frieze, bead, cove, projecting ledge), capitals with a carved block on a necking bead,
# and heavier plinths. Shared by the bookcase (below) and the added sections (props.py bayext): they take a prefix,
# wood by grain (mz, mx) and return their objects. Bookcase coordinates (x along the case, y out, z up).
ARCH_ZP = 2.44 + CASE_DZ               # the face plate's bottom (the capitals' top)
ARCH_ZS = 2.46 + CASE_DZ               # the arches' spring line
ARCH_B = 0.26                          # their rise (a segmental, elliptical head)
PF = BD if FLUSH else BD + 0.024       # the plate's face
CORNICE_H = 0.12                       # the cornice runs down from the plate's top by this much
def sweep(name, P, N, D, prof, mat, closed_path=False):
    """Loft the closed (rho, d) outline `prof` along the points P: each vertex at P + rho*N + d*D. Ends capped."""
    bm = bmesh.new(); rings = []
    for p, n in zip(P, N):
        rings.append([bm.verts.new(Vector(p) + r*Vector(n) + d*Vector(D)) for r, d in prof])
    m = len(prof)
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed_path else [])
    for a, b in pairs:
        for i in range(m): bm.faces.new((a[i], a[(i+1) % m], b[(i+1) % m], b[i]))
    if not closed_path: bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = mesh_obj(bm, name); o.data.materials.append(mat)
    for f in o.data.polygons: f.use_smooth = True
    md = o.modifiers.new("ws", "WEIGHTED_NORMAL"); md.keep_sharp = True
    return o
def _arc(c, r, a0, a1, n):
    return [(c[0] + r*math.cos(math.radians(a0 + (a1 - a0)*i/n)), c[1] + r*math.sin(math.radians(a0 + (a1 - a0)*i/n))) for i in range(n + 1)]
# the arch surround's profile: (out from the opening's edge, out of the plate's face), a closed outline
ARCH_PROF = ([(0.0, 0.0)] + _arc((0.007, 0.008), 0.007, 180, 0, 8)                   # the bead at the opening
             + [(0.016, 0.010)] + _arc((0.018, 0.024), 0.014, 270, 360, 6)[1:]       # a fillet, then the cove up
             + [(0.032, 0.026), (0.044, 0.026), (0.044, 0.016), (0.050, 0.016), (0.056, 0.004), (0.058, 0.0)])
ARCH_W = 0.058
# the cornice's profile: (up from its foot, out of the plate's face)
CORNICE_PROF = ([(0.0, 0.0), (0.0, 0.012)] + [(0.040 - 0.006*math.cos(math.pi*i/8), 0.012 + 0.006*math.sin(math.pi*i/8)) for i in range(9)]
                + [(0.049, 0.018)] + [(0.049 + 0.036*math.sin(math.pi/2*i/8), 0.054 - 0.036*math.cos(math.pi/2*i/8)) for i in range(1, 9)]
                + [(0.085, 0.074), (0.108, 0.074)] + _arc((0.108, 0.066), 0.008, 90, 0, 4)[1:] + [(CORNICE_H, 0.06), (CORNICE_H, 0.0)])
def arch_pts(x0, x1, n=48):
    """The opening's edge from the left foot over the head to the right foot, with outward normals."""
    a, cx = (x1 - x0)/2, (x0 + x1)/2
    P, N = [Vector((x0, PF, ARCH_ZP)), Vector((x0, PF, ARCH_ZS))], [Vector((-1, 0, 0))]*2
    for i in range(1, n):
        t = math.pi*(1 - i/n)
        P.append(Vector((cx + a*math.cos(t), PF, ARCH_ZS + ARCH_B*math.sin(t))))
        N.append(Vector((math.cos(t)/a, 0, math.sin(t)/ARCH_B)).normalized())
    P += [Vector((x1, PF, ARCH_ZS)), Vector((x1, PF, ARCH_ZP))]; N += [Vector((1, 0, 0))]*2
    return P, N
def arch_mould(prefix, x0, x1, mat):
    P, N = arch_pts(x0, x1)
    return sweep(prefix + "_arch_mould", P, N, (0, 1, 0), ARCH_PROF, mat)
def cornice(prefix, xa, xb, mat):
    zb = CASE_TOP - CORNICE_H
    return sweep(prefix + "_cornice", [(xa, PF, zb), (xb, PF, zb)], [(0, 0, 1)]*2, (0, 1, 0), CORNICE_PROF, mat)
def spandrel_cuts(prefix, plate, centres, half, dark, bosses_at, boss_mat):
    """Sink the spandrels between neighbouring arches (centres: every arch centre that bounds a spandrel on this
    plate, ends included) 6 mm into the plate, the sunk face in `dark`; a small turned boss in each at bosses_at
    (x positions). Returns the bosses."""
    R = ARCH_W + 0.012; ZT = CASE_TOP - CORNICE_H - 0.012
    out = []
    def offset_outline(cx):
        P, N = arch_pts(cx - half, cx + half, 40)
        pts = [((p + n*R).x, (p + n*R).z) for p, n in zip(P, N)]
        return [(pts[0][0], ARCH_ZP - 0.2)] + pts[1:-1] + [(pts[-1][0], ARCH_ZP - 0.2)]
    for c0, c1 in zip(centres, centres[1:]):
        pk = box(prefix + "_spandrel", c0, c1, PF - 0.006, PF + 0.02, ARCH_ZP - 0.1, ZT, dark)
        for c in (c0, c1):
            e = prism(prefix + "_spandrel_e", offset_outline(c), "L", PF - 0.1, PF + 0.1, dark)
            md = pk.modifiers.new("e", "BOOLEAN"); md.object = e; md.operation = "DIFFERENCE"; md.solver = "EXACT"
            dg = bpy.context.evaluated_depsgraph_get()
            me = bpy.data.meshes.new_from_object(pk.evaluated_get(dg)); pk.modifiers.clear(); old = pk.data; pk.data = me
            bpy.data.meshes.remove(old); bpy.data.objects.remove(e, do_unlink=True)
        if not pk.data.vertices: bpy.data.objects.remove(pk, do_unlink=True); continue
        cutter(pk)
        md = plate.modifiers.new("s", "BOOLEAN"); md.object = pk; md.operation = "DIFFERENCE"; md.solver = "EXACT"
        try: md.material_mode = "TRANSFER"
        except Exception: pass
        xm = (c0 + c1)/2
        if any(abs(xm - b) < 1e-3 for b in bosses_at):
            zb = ZT - 0.07
            bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=0.019)
            for v in bm.verts: v.co.y *= 0.45
            o = mesh_obj(bm, prefix + "_boss"); o.data.materials.append(boss_mat); o.location = (xm, PF - 0.006, zb)
            for f in o.data.polygons: f.use_smooth = True
            out.append(o)
            bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=0.027, radius2=0.024, depth=0.004)
            o = mesh_obj(bm, prefix + "_boss_ring"); o.data.materials.append(boss_mat)
            o.rotation_euler = (math.radians(-90), 0, 0); o.location = (xm, PF - 0.004, zb)
            for f in o.data.polygons: f.use_smooth = True
            out.append(o)
    return out
def _bar(name, p0, p1, r, mat, seg=12):
    p0, p1 = Vector(p0), Vector(p1); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r, radius2=r, depth=(p1 - p0).length)
    o = mesh_obj(bm, name); o.data.materials.append(mat)
    o.matrix_world = Matrix.Translation((p0 + p1)/2) @ (p1 - p0).to_track_quat("Z", "Y").to_matrix().to_4x4()
    for f in o.data.polygons: f.use_smooth = True
    return o
def pilaster_dress(prefix, a, b, mz, mx):
    """A pilaster's capital (necking bead, bell with a carved, chamfered block, abacus) and its heavier plinth
    (block, chamfered step, torus bead); a..b its width."""
    F = PF; cx = (a + b)/2; O = []
    zc = 2.38 + CASE_DZ
    O.append(_bar(prefix + "_neck", (a - 0.002, F + 0.001, zc - 0.006), (b + 0.002, F + 0.001, zc - 0.006), 0.006, mx, 12))
    O.append(box(prefix + "_cap", a - 0.004, b + 0.004, F - 0.03, F + 0.012, zc, zc + 0.04, mx, 0.004))
    O.append(box(prefix + "_cap_block", cx - 0.03, cx + 0.03, F + 0.008, F + 0.022, zc + 0.006, zc + 0.034, mx, 0.0065))
    O.append(box(prefix + "_cap2", a - 0.014, b + 0.014, F - 0.04, F + 0.022, zc + 0.04, ARCH_ZP, mx, 0.004))
    L1 = LEDGE[1]
    O.append(box(prefix + "_pbase", a - 0.012, b + 0.012, F - 0.03, F + 0.016, L1, L1 + 0.10, mx, 0.004))
    O.append(box(prefix + "_pbase_step", a - 0.006, b + 0.006, F - 0.03, F + 0.010, L1 + 0.10, L1 + 0.118, mx, 0.006))
    O.append(_bar(prefix + "_pbase_torus", (a - 0.002, F + 0.002, L1 + 0.124), (b + 0.002, F + 0.002, L1 + 0.124), 0.0065, mx, 12))
    return O
def spandrel_wood():
    if "bookcase_wood" in globals(): return bookcase_wood("bookwood_spandrel", "z", 0.42)
    m = Mat("walnut_spandrel_dark"); m.set("Base Color", (0.012, 0.007, 0.004)); m.set("Roughness", 0.6); return m.m

# applied fluted pilasters on the uprights, with capitals and bases (FLUSH: each set back so its front is the wall's face)
# (2026-12-04) as wide as the lantern's backplate (PIL_W), so the lantern sits on the wood; five flutes
PIL_W = _lantern_master()["plate_w"]*SCONCE_H/LANTERN_H + 0.014
for i, x in enumerate(ups):
    a = max(0.0, x + UP_W/2 - PIL_W/2); b = x + UP_W/2 + PIL_W/2
    def _fr(d): return (BD - d, BD) if FLUSH else (BD, BD + d)
    fluted("bc_pilaster", "L", a, b, *_fr(PIL), LEDGE[1], 2.40 + CASE_DZ, WZ, 5, "bookcase")
    for o in pilaster_dress("bc", a, b, WZ, WX): add("bookcase", o)        # capital and plinth (casetop above)
# arched face plate across the top of the bays
ARCH_SH = max(0.0, PIL_W/2 - UP_W/2)           # how far the widened pilasters stand into each opening
plate = box("bc_plate", 0.0, BW, *((BD-0.03, BD) if FLUSH else (BD-0.006, BD+0.024)), 2.44 + CASE_DZ, CASE_TOP, WX)
for bi in range(bays):
    x0 = ups[bi] + UP_W; x1 = x0 + inner
    x0, x1 = x0 + ARCH_SH, x1 - ARCH_SH      # (2026-12-04) springing from the pilasters' edges, as wide as the opening between them
    ar = prism("bc_arch_cut", [(x0, 2.30 + CASE_DZ), (x1, 2.30 + CASE_DZ)] + [((x0+x1)/2 + (x1-x0)/2*math.cos(math.pi*i/40),
               2.46 + CASE_DZ + 0.26*math.sin(math.pi*i/40)) for i in range(1, 40)], "L", BD-0.2, BD+0.2, WX)
    # the outline above starts at the right bottom: put the right spring point in so the arch is closed
    cutter(ar); md = plate.modifiers.new("a", "BOOLEAN"); md.object = ar; md.operation = "DIFFERENCE"; md.solver = "EXACT"
    add("bookcase", arch_mould("bc", x0, x1, WX))
# the spandrels sunk and darker, a boss in each between two arches; the cornice along the top (FLUSH: it had none)
STEP_C = UP_W + inner
_cs = [ups[bi] + UP_W + inner/2 for bi in range(bays)]
for o in spandrel_cuts("bc", plate, [_cs[0] - STEP_C] + _cs + [_cs[-1] + STEP_C], inner/2 - ARCH_SH, spandrel_wood(),
                       [u + UP_W/2 for u in ups[1:]], WX):
    add("bookcase", o)
if FLUSH: add("bookcase", cornice("bc", 0.0, BW, WX))
md = plate.modifiers.new("bv", "BEVEL"); md.width = 0.004; md.segments = 2; md.limit_method = "ANGLE"
add("bookcase", plate)
# bookcase cornice (deeper version of the room crown); FLUSH has none: the wall comes down to the plate's top
if not FLUSH:
    for i, (z0, z1, d) in enumerate(((2.92, 2.97, 0.04), (2.97, 3.03, 0.08), (3.03, BC_H, 0.12))):
        add("bookcase", box("bc_cornice", 0.0, BW+d-0.02, 0.0, BD+0.024+d, z0+0.001*i, z1, WX, 0.004))
    add("bookcase", box("bc_frieze", 0.0, BW+0.01, BD+0.024, BD+0.034, 2.84, 2.92, WX, 0.002))

# ---------------------------------------------------------------- the library ladder's brass rail (the tall bookcase)
# A brass rod the length of the bookcase, standing off its face on a bracket at every upright, level with the lip of
# the 2.91 shelf so it lines up with the woodwork, not across the books; the ladder (props.py) hooks over it.
def rod(name, p0, p1, r, mat, seg=18, group="bookcase"):
    p0, p1 = Vector(p0), Vector(p1); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r, radius2=r, depth=(p1 - p0).length)
    o = mesh_obj(bm, name); o.data.materials.append(mat)
    o.matrix_world = Matrix.Translation((p0 + p1)/2) @ (p1 - p0).to_track_quat("Z", "Y").to_matrix().to_4x4()
    for f in o.data.polygons: f.use_smooth = True
    return add(group, o) if group else o
RAIL_Z, RAIL_Y, RAIL_R = 2.89, BD + 0.055, 0.0125      # (bookcase coordinates: vault_decor carries it with the bookcase)
if TALLCASE:
    rod("bc_rail", (0.03, RAIL_Y, RAIL_Z), (BW - 0.03, RAIL_Y, RAIL_Z), RAIL_R, rail_brass(), 24)
    for x in [0.03] + [u + UP_W/2 for u in ups[1:-1]] + [BW - 0.03]:
        rod("bc_rail_arm", (x, BD - 0.002, RAIL_Z), (x, RAIL_Y, RAIL_Z), 0.007, rail_brass(), 12)
        rod("bc_rail_rose", (x, BD - 0.002, RAIL_Z), (x, BD + 0.008, RAIL_Z), 0.024, rail_brass(), 24)
    for x in (0.03, BW - 0.03):                            # ball finials on the ends
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=0.02)
        f = mesh_obj(bm, "bc_rail_end"); f.data.materials.append(rail_brass()); f.location = (x + (-0.012 if x < 1 else 0.012), RAIL_Y, RAIL_Z)
        for p_ in f.data.polygons: p_.use_smooth = True
        add("bookcase", f)
# (2026-12-04) The brass lantern on the wood between the sections: on each pilaster past the first (the first has
# the side wall's), above the ladder's rail and clear of the ladder's top (3.02), under the capitals (3.51).
BC_SCONCE_Z, BC_SCONCE_H = float(EN("BC_SCONCE_Z", 3.30)), SCONCE_H   # above the rail: bottom 3.07, clear of the ladder (top 3.02); top 3.47, under the capitals (level with the side wall's, 2.12, it hit the ladder)
BC_SCONCES = []
if TALLCASE and EN("BC_SCONCES", "1") != "0":
    for x in ups[1:]:
        at = (x + UP_W/2, BD + (0.0 if FLUSH else PIL) + 0.01, BC_SCONCE_Z)      # on the flutes' face
        lantern("bc_sconce", at, (0, 1, 0), BC_SCONCE_H, "bookcase")
        BC_SCONCES.append(at)

# ================================================================ window tracery (set in the reveal)
# Two cusped lancets under a quatrefoil in a ring, all inside a pointed frame.
MD0, MD1 = (SX0, SX1) if TALL else (SX0+0.008, SX1-0.008)   # the bars sit a touch back from the frame faces (flush when moulded)
FW, MW, BAR = (0.085, 0.075, 0.06) if TALL else (0.055, 0.04, 0.034)   # frame, mullion and tracery-bar widths
# The tall room's tracery is moulded: every edge round a light (each lancet, cusp, foil of the quatrefoil) steps back
# to the glass through the same profile. (u, v) from the light's edge on the front face: u across the face, v down
# into the light, both in units of TRACERY_W. In order from the flat front (the outer band, the widest layer, which is
# the bar's face itself): a deep groove, a roll moulding (a bead, a little undercut so it holds a highlight above a
# shadow), a shallow groove, the chamfered step angled to the glass, and the splayed reveal down to it.
TRACERY_W = 0.026
_bead = [(0.68 + 0.14*math.cos(math.radians(a)), 0.16 - 0.14*math.sin(math.radians(a))) for a in (-20, 20, 55, 90, 125, 160, 200)]
TRACERY_PROFILE = ([(1.00, 0.00), (0.96, 0.02), (0.94, 0.30), (0.89, 0.36), (0.85, 0.30), (0.83, 0.14)]   # deep groove
                   + _bead                                                                                # roll
                   + [(0.53, 0.22), (0.50, 0.31), (0.46, 0.31), (0.43, 0.18), (0.40, 0.14)]           # shallow groove
                   + [(0.10, 0.55), (0.04, 0.70), (0.00, 1.00)])                                       # chamfer, splay
def mould_lights(o):
    """Cut TRACERY_PROFILE into every edge where the tracery's front face (x = SX1) meets the side of a light, and
    nowhere else (not round the outside of the frame, which meets the stone reveal)."""
    apply_all(o)
    inner = opening(-0.01)
    def inside(y, z):                                   # within the frame's outline: a light's edge, not the outside
        c = False
        for (y1, z1), (y2, z2) in zip(inner, inner[1:] + inner[:1]):
            if (z1 > z) != (z2 > z) and y < y1 + (z - z1)*(y2 - y1)/(z2 - z1): c = not c
        return c
    from mathutils.bvhtree import BVHTree
    bm = bmesh.new(); bm.from_mesh(o.data); bm.normal_update()
    # the boolean leaves the front as a few large concave faces wrapped round the lights; once the bevel moves their edges
    # they triangulate straight across the openings and fill them. Split them into convex pieces first.
    bmesh.ops.connect_verts_concave(bm, faces=[f for f in bm.faces if f.normal.x > 0.9 and all(abs(v.co.x - SX1) < 1e-4 for v in f.verts)])
    bm.normal_update()
    tree = BVHTree.FromBMesh(bm)
    w = bm.edges.layers.float.get("bevel_weight_edge") or bm.edges.layers.float.new("bevel_weight_edge"); n = 0
    rim = {}                                              # edge -> the normal of its light's side (pointing into the light)
    for e in bm.edges:
        if not all(abs(v.co.x - SX1) < 1e-4 for v in e.verts): continue
        walls = [f for f in e.link_faces if abs(f.normal.x) < 0.3]
        if not walls: continue
        m = (e.verts[0].co + e.verts[1].co)/2
        if not inside(m.y, m.z): continue
        # how much stone lies behind this edge, across the face to the next light (or the frame's outside): the profile
        # takes a share of it, so a bar keeps a flat face between its two mouldings, and it dies out towards a cusp's point
        into = Vector((0.0, -walls[0].normal.y, -walls[0].normal.z)).normalized()
        hit = tree.ray_cast(Vector((SX1 - 0.004, m.y, m.z)) + into*0.0005, into, 0.5)
        t = hit[3] if hit[0] is not None else 0.5
        e[w] = min(1.0, max(0.0, t - 0.018)*0.42/TRACERY_W); rim[e] = walls[0].normal.copy()
    # sharp points of stone (a cusp's tip, where a foil meets a jamb): two mouldings can't turn them (their mitre would
    # shoot far past the point), so the profile dies out over the last few centimetres before each one
    from mathutils.kdtree import KDTree
    ends = {}
    for e in rim:
        for v in e.verts: ends.setdefault(v, []).append(e)
    tips = []
    for v, es in ends.items():
        if len(es) != 2: continue
        d1 = es[0].other_vert(v).co - v.co; d2 = es[1].other_vert(v).co - v.co; d1.x = d2.x = 0.0
        if d1.length < 1e-7 or d2.length < 1e-7: continue
        b = d1.normalized() + d2.normalized()
        if math.degrees(d1.angle(d2)) < 115 and b.length > 1e-6 and b.dot(rim[es[0]] + rim[es[1]]) < 0: tips.append(v.co.copy())
    if tips:
        kd = KDTree(len(tips))
        for k, c in enumerate(tips): kd.insert(c, k)
        kd.balance()
        for e in rim:
            dist = kd.find((e.verts[0].co + e.verts[1].co)/2)[2]
            f = min(1.0, max(0.0, (dist - 0.006)/0.05)); e[w] *= f*f*(3 - 2*f)
    n = sum(1 for e in rim if e[w] > 0)
    print(f"tracery: {len(tips)} sharp points the moulding dies out towards", flush=True)
    bm.to_mesh(o.data); bm.free()
    md = o.modifiers.new("mould", "BEVEL"); md.limit_method = "WEIGHT"; md.width = TRACERY_W; md.segments = len(TRACERY_PROFILE) - 1   # one per profile point
    md.profile_type = "CUSTOM"; md.use_clamp_overlap = False; md.miter_outer = "MITER_ARC"
    p = md.custom_profile
    while len(p.points) > 2: p.points.remove(p.points[1])
    # on this mesh Blender runs the profile from (1, 0) on the front face to (0, 1) down the light's side (checked by
    # slicing the result: a deep groove meant for the face came out on the side the other way round)
    pts = [(1.0 - v, 1.0 - u) for u, v in TRACERY_PROFILE]
    for _ in range(len(pts) - 2): p.points.add(0.5, 0.5)
    for q, xy in zip(p.points, pts): q.location = xy
    p.use_sample_straight_edges = False; p.use_sample_even_lengths = False; p.update()
    apply_all(o)
    for f in o.data.polygons: f.use_smooth = True
    o.data.set_sharp_from_angle(angle=math.radians(30))
    print(f"moulded {n} edges of the tracery", flush=True)

def piece(name, outline, holes, d0=MD0, d1=MD1):
    o = prism(name, outline, "R", d0, d1, WZ)
    for k, h in enumerate(holes):
        c = cutter(prism(name+"_h", h, "R", -0.5, 0.2, WZ))
        md = o.modifiers.new("h%d" % k, "BOOLEAN"); md.object = c; md.operation = "DIFFERENCE"; md.solver = "EXACT"
    return o

def tracery():
  frame = piece("sash", opening(), [opening(-FW)], SX0, SX1)
  ui0, ui1 = O0+FW, O1-FW                  # inside of the frame
  wl = (ui1-ui0-MW)/2                       # width of each lancet light
  ZL = SPRING-0.12                          # the lancets spring a little below the main arch
  HL = 0.36; RL = (HL*HL + wl*wl/4)/wl      # lancet head rise and arc radius
  parts = [box("mullion", MD0, MD1, YC-MW/2, YC+MW/2, SILL, ZL+0.12, WZ)]
  for lu0 in (ui0, YC+MW/2):
      lu1 = lu0+wl; lc = (lu0+lu1)/2
      rs = wl*0.27                          # the two lower foils
      tw = wl*0.52; th = HL-0.11; ts = ZL+0.07
      top = pointed_outline(lc-tw/2, lc+tw/2, ZL-0.05, ts, (th*th + tw*tw/4)/tw)   # the pointed upper foil
      parts.append(piece("lancet_head", pointed_outline(lu0-BAR, lu1+BAR, ZL, ZL, RL+BAR),
                         [circle_outline(lu0+rs, ZL, rs), circle_outline(lu1-rs, ZL, rs), top,
                          [(lu0, ZL-0.2), (lu1, ZL-0.2), (lu1, ZL+0.01), (lu0, ZL+0.01)]]))
  # The ring is sized and placed so that it bears on both sides of the main arch and on both lancet heads
  # (overlapping each by OV so the union fuses them), like the tracery it copies. The quatrefoil is cut from its disc.
  OV = 0.012
  Ri, dc = RA-FW, (O0+RA) - YC              # inner arch radius, and how far each arc centre sits off the middle
  dl, Rl = MW/2 + RL, RL + BAR              # lancet band arc: centre offset from the middle, outer radius
  def ring_at(ro):
      zc = SPRING + math.sqrt(max(0.0, (Ri+OV-ro)**2 - dc*dc))         # touching the main arch
      return zc, math.hypot(dl, zc-ZL) - (Rl + ro - OV)                 # > 0: still clear of the lancets
  lo_, hi_ = 0.05, Ri - dc
  for _ in range(60):
      mid = (lo_+hi_)/2
      if ring_at(mid)[1] > 0: lo_ = mid
      else: hi_ = mid
  RO = (lo_+hi_)/2; ZC = ring_at(RO)[0]; RC = RO - BAR
  print(f"tracery ring: outer r {RO:.3f} at z {ZC:.3f}", flush=True)
  k = RC/0.18; rf, df = 0.08*k, 0.09*k
  parts.append(piece("quatrefoil", circle_outline(YC, ZC, RO, 64),
                     [circle_outline(YC+df, ZC, rf), circle_outline(YC-df, ZC, rf), circle_outline(YC, ZC+df, rf),
                      circle_outline(YC, ZC-df, rf), circle_outline(YC, ZC, 0.075*k)]))
  for p_ in parts:
      md = frame.modifiers.new("u", "BOOLEAN"); md.object = p_; md.operation = "UNION"; md.solver = "EXACT"
      cutter(p_)
  if TALL: mould_lights(frame)
  else: md = frame.modifiers.new("bv", "BEVEL"); md.width = 0.003; md.segments = 2; md.limit_method = "ANGLE"
  add("sash", frame)
glass_parts = []
if VAULT: exec(open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[sys.argv.index("-P")+1])), "vault.py"), encoding="utf-8").read())
else: each_window(tracery)

# glass (not baked; Three.js gives it a faint reflection) and the sky outside (baked as plain emission)
if not VAULT: each_window(lambda: glass_parts.append(prism("glass", opening(-0.01), "R", SX0+0.025, SX0+0.027, UNDER)))
glass = glass_parts[0]
if len(glass_parts) > 1:
    bpy.ops.object.select_all(action="DESELECT")
    for g in glass_parts: g.select_set(True)
    bpy.context.view_layer.objects.active = glass; bpy.ops.object.join(); glass.name = glass.data.name = "glass"
SKY_YZ = ((-3.5, 8.0, -0.4, 12.0) if MODE == "beauty" else (-1.5, 5.5, -0.4, 6.6)) if VAULT else (-0.8, 6.2, -0.4, 6.2)   # baked: what the window shows from the room
sky = box("sky", *((WIN_X - WALL_T - 0.6, WIN_X - WALL_T - 0.58) if VAULT else (-1.6, -1.58)), *SKY_YZ, SKY); add("sky", sky)
sky.visible_shadow = False                # the low sun shines through it

# ================================================================ lights
def area(name, loc, look, size, power, col, shape="RECTANGLE", sy=None):
    l = bpy.data.lights.new(name, "AREA"); l.energy = power; l.color = col; l.shape = shape
    l.size = size; l.size_y = sy or size
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return o
def point(name, loc, power, col, radius):
    l = bpy.data.lights.new(name, "POINT"); l.energy = power; l.color = col; l.shadow_soft_size = radius
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = loc; return o

# No lamps: the room is lit only through the window. A low dusk sun throws the tracery across the
# bookcase and floor; a broad, cool skylight fills the window and bounces round the room.
def sun(name, elev, azim, strength, col, angle):
    l = bpy.data.lights.new(name, "SUN"); l.energy = strength; l.color = col; l.angle = math.radians(angle)
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o)
    e, a = math.radians(elev), math.radians(azim)
    d = Vector((math.cos(e)*math.cos(a), math.cos(e)*math.sin(a), -math.sin(e)))   # direction the light travels
    o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler(); return o
EN = os.environ.get
sun("sun", float(EN("SUN_EL", 18)), float(EN("SUN_AZ", -40)), float(EN("SUN_W", 45)), tuple(float(c) for c in EN("SUN_C", "1.0,0.50,0.22").split(",")), 1.2)
if VAULT:   # one light behind the whole arch, as strong as the two lancets' lights together (VAULT_SKY scales it)
    area("dusk", (WIN_X-WALL_T-0.3, VY, (WIN_Z0 + WIN_Z1)/2), (1.6, VY, 0.6), WIN_Y1 - WIN_Y0, float(EN("SKY_W", 1200))*2*float(EN("VAULT_SKY", 1.0)), tuple(float(c) for c in EN("SKY_C", "1.0,0.86,0.70").split(",")), "RECTANGLE", WIN_Z1 - WIN_Z0)
    # the lamp and the candles' warmth carried up into the vault, faintly, so its ribs read in the dark (VAULT_GLOW watts)
    if float(EN("VAULT_GLOW", 30)) > 0:
        _g = area("vault_glow", (2.3, VY, 1.3), (2.3, VY, 7.0), 1.6, float(EN("VAULT_GLOW", 30)), (1.0, 0.70, 0.45))
        _g.data.spread = math.radians(150)
else:
    each_window(lambda: area("dusk", (-WALL_T-0.3, YC, 2.1) if TALL else (-0.7, YC, 1.7), (1.4, YC, 0.6), 1.4, float(EN("SKY_W", 1200)), tuple(float(c) for c in EN("SKY_C", "1.0,0.86,0.70").split(",")), "RECTANGLE", 3.2 if TALL else 2.6))
# A soft warm fill from the room side onto the window wall: that wall faces into the room and otherwise only gets
# bounce, so it read as a dark band round the windows.
if float(EN("WALL_W", 120)) > 0:
    _f = area("fill", (2.6, 1.9, 2.0), (0.0, 1.9, 1.3), 2.4, float(EN("WALL_W", 120)), (1.0, 0.84, 0.66), "RECTANGLE", 1.6)
    _f.data.spread = math.radians(float(EN("WALL_SPREAD", 45)))   # a soft beam onto the wall, not the bookcase

point("sconce", lantern_centre((WX0, DY, SZ), (1, 0, 0), SCONCE_H), float(EN("SCONCE_W", 25)), (1.0, 0.62, 0.32), 0.03)
for _at in BC_SCONCES:      # (named bc_: vault_decor carries them with the bookcase)
    point("bc_sconce_light", lantern_centre(_at, (0, 1, 0), BC_SCONCE_H), float(EN("BC_SCONCE_W", 18)), (1.0, 0.62, 0.32), 0.03)

# closing walls/ceiling behind the viewer so bounce light behaves like a real room (not exported)
back_m = plaster("back", (0.10, 0.08, 0.06), (0.14, 0.11, 0.08))
box("back_x", EXT_X, EXT_X+0.2, -0.3, EXT+0.2, 0.0, H+0.05, back_m)
box("back_y", -0.3, EXT_X+0.2, EXT, EXT+0.2, 0.0, H+0.05, back_m)

w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.002, 0.002, 0.003, 1)

# ================================================================ render settings
sc.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
for kind in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = kind; prefs.get_devices()
        if any(d.type == kind for d in prefs.devices): break
    except Exception as e: print("no", kind, e)
for d in prefs.devices: d.use = d.type != "CPU"
sc.cycles.device = "GPU"
sc.cycles.samples = SAMPLES
sc.cycles.max_bounces = 8; sc.cycles.diffuse_bounces = 5; sc.cycles.glossy_bounces = 3
sc.cycles.sample_clamp_indirect = 3.0
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = os.environ.get("AGX_LOOK", "AgX - Medium High Contrast")
sc.view_settings.exposure = float(os.environ.get("EXPO", 1.5))

glass.hide_render = True
def finalize():
    for o in cutters: bpy.data.objects.remove(o, do_unlink=True)

PROPS_PY = os.path.join(os.path.dirname(os.path.abspath(sys.argv[sys.argv.index("-P")+1])), "props.py")
if MODE == "beauty": os.environ.setdefault("PROPS", "table_rickety,lamp_banker,mug_coffee" + (",ladder" if TALLCASE else ""))   # the app's defaults
if MODE in ("preview", "beauty"): exec(open(PROPS_PY, encoding="utf-8").read())   # optional furniture, see props.py
if MODE in ("preview", "beauty"):
    cd = bpy.data.cameras.new("cam"); cd.sensor_fit = "VERTICAL"; cd.angle_y = math.radians(VFOV)
    cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
    LOOK.z = float(os.environ.get("LOOKZ", LOOK.z)); LOOK.x = float(os.environ.get("LOOKX", LOOK.x)); LOOK.y = float(os.environ.get("LOOKY", LOOK.y))
    cam.location = CAM; cam.rotation_euler = (LOOK - CAM).to_track_quat("-Z", "Y").to_euler()
    glass.hide_render = True
    sc.render.resolution_x, sc.render.resolution_y = 540, 1170
    sc.render.resolution_x, sc.render.resolution_y = int(float(os.environ.get("RES_X", 540))*SCALE), int(float(os.environ.get("RES_Y", 1170))*SCALE)
    sc.cycles.use_denoising = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = os.path.join(OUT, "preview.png")
    if MODE == "beauty": exec(open(os.path.join(os.path.dirname(PROPS_PY), "beauty.py"), encoding="utf-8").read())
    if VAULT: vault_decor()     # the sconce and pictures onto the alcove's side wall (vault.py)
    if SCANNED and EN("BOOKWOOD", "dark") == "dark": bookcase_in_wood()   # the bookcase in her darker wood (materials.py)
    if os.environ.get("PROBE"): exec(open(os.environ["PROBE"], encoding="utf-8").read()); sys.exit(0)   # dev: inspect the built scene, no render
    bpy.ops.render.render(write_still=True)
    sys.exit(0)

# ================================================================ bake
RES = {"decor": 2048, "bench": 4096, "walls": 4096, "bookcase": 4096, "floor": 4096, "ceiling": 1024, "sash": 2048, "sky": 2048, "rug": 2048,   # sky now holds the castle view
       "vault": 4096, "floorext": 1024, **{f"lwseg{k}": 1024 for k in range(8)}}
if VAULT: RES["sky"] = 4096                 # the tall window shows far more of the view

def join(name, objs):
    for o in objs: apply_all(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1: bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active; o.name = name; o.data.name = name
    return o

# What shines, for the page (2026-12-03): the bake keeps only diffuse light, so velvet, brass and varnish came out
# matt. A small mask per piece says where: R velvet sheen, G metal highlight, B gloss (varnish, leather, glaze).
# The page adds a view-dependent term from it (shineMat in nook.template.html). Matched on material names.
SHINE = [("velvet", (1, 0, 0)), ("gold_trim", (0, 0.8, 0)), ("brass_worn", (0, 0.65, 0)), ("brass", (0, 1, 0)), ("gilt", (0, 0.9, 0)), ("bronze", (0, 0.8, 0)),
         ("iron", (0, 0.3, 0)), ("leather", (0, 0, 0.6)), ("glaze", (0, 0, 0.8)), ("lacquer", (0, 0, 0.9)), ("mahog", (0, 0, 0.8)),
         ("walnut", (0, 0, 0.6)), ("bookwood", (0, 0, 0.6)), ("bx_wood", (0, 0, 0.6)), ("lampwood", (0, 0, 0.7)),
         ("ladder_wood", (0, 0, 0.45)), ("hg_wood", (0, 0, 0.7)), ("chair_table", (0, 0, 0.6)), ("oak", (0, 0, 0.3)),
         ("wax", (0, 0, 0.3)), ("oldwood", (0, 0, 0.1))]
def shine_of(name):
    n = name.lower()
    return next((c for k, c in SHINE if k in n), None)
def bake_mask(o, res, path):
    """Bake o's shine mask (SHINE) into its 'bake' UVs and save it as raw data; False if nothing on it shines."""
    mats = list(o.data.materials)
    if not any(m and shine_of(m.name) for m in mats): return False
    img = bpy.data.images.new("mask_" + o.name, res, res, float_buffer=True); img.colorspace_settings.name = "Non-Color"
    tmp = {}
    for i, m in enumerate(mats):
        c = shine_of(m.name) if m else None; c = c or (0, 0, 0)
        if c not in tmp:
            t = bpy.data.materials.new("shine_%g_%g_%g" % c); t.use_nodes = True; nt = t.node_tree
            for x in list(nt.nodes): nt.nodes.remove(x)
            e = nt.nodes.new("ShaderNodeEmission"); e.inputs["Color"].default_value = (*c, 1); e.inputs["Strength"].default_value = 1.0
            out = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(e.outputs[0], out.inputs["Surface"])
            n = nt.nodes.new("ShaderNodeTexImage"); n.image = img; nt.nodes.active = n; tmp[c] = t
        o.data.materials[i] = tmp[c]
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    s0 = sc.cycles.samples; sc.cycles.samples = 4
    bpy.ops.object.bake(type="EMIT", margin=4, use_clear=True)
    sc.cycles.samples = s0
    for i, m in enumerate(mats): o.data.materials[i] = m
    for t in tmp.values(): bpy.data.materials.remove(t)
    img.filepath_raw = path; img.file_format = "WEBP"; retry_save(img.save)
    bpy.data.images.remove(img)
    return True

def planar_uv(o, axes, lo, hi):
    me = o.data
    for l in list(me.uv_layers):
        if l.name != "bake": pass
    uv = me.uv_layers.get("bake") or me.uv_layers.new(name="bake")
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = ((co[axes[0]]-lo)/(hi-lo)*0.98+0.01, (co[axes[1]]-lo)/(hi-lo)*0.98+0.01)
    me.uv_layers.active = uv

# where the viewer can stand: the reading chair's spot, and in front of the bookcase (the shelf view walks along it)
EYES = [CAM] + [Vector((x + BOOK_DX, y, z)) for x in (0.2, 0.47, 0.93, 1.4, 1.87, 2.33, 2.6) for y in (1.1, 2.4) for z in (1.15, 2.15)]
def cull_unseen(o):
    """Faces turned away from every place the viewer can stand can never be seen."""
    bm = bmesh.new(); bm.from_mesh(o.data); mw = o.matrix_world; R = mw.to_3x3()
    def unseen(f):
        n, c = R @ f.normal, mw @ f.calc_center_median()
        return all(n.dot(e - c) < -1e-4 for e in EYES)
    dead = [f for f in bm.faces if unseen(f)]
    bmesh.ops.delete(bm, geom=dead, context="FACES"); bm.to_mesh(o.data); bm.free()
    print(f"culled {len(dead)} faces from {o.name}", flush=True)

def smart_uv(o, res=None, margin_px=6):
    """With `res` (the texture's size), islands sit margin_px texels apart: the old scaled 0.004 margin round
    thousands of small islands left most of a texture empty (the vault used 19% of its 4096, the bookcase 31%)."""
    me = o.data
    uv = me.uv_layers.get("bake") or me.uv_layers.new(name="bake"); me.uv_layers.active = uv
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, scale_to_bounds=False)
    if res: bpy.ops.uv.pack_islands(margin_method="FRACTION", margin=margin_px/res, rotate=True)
    else: bpy.ops.uv.pack_islands(margin=0.004, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")

# the new look (beauty.py): the view, the lamps, velvet, the tufted seat, pillows, throw and the framed prints
if MODE in ("bake", "props", "shelflight", "thumbs"):   # (thumbs: the seat's card shows the styled bench)
    exec(open(os.path.join(os.path.dirname(PROPS_PY), "beauty.py"), encoding="utf-8").read())
    if VAULT: vault_decor()                 # the seat, the bookcase and the wall decor to their places in the alcove (vault.py)
# The vaulted room's seat is chosen in the page (the window bench or the armchair, props.py), so the bench is not
# part of the room: the room is baked with an empty alcove, whole (nothing culled behind a bench), and the bench,
# cushion, pillows and throw become one piece of furniture.
if SCANNED and EN("BOOKWOOD", "dark") == "dark": bookcase_in_wood()   # the bookcase in her darker wood (materials.py)
SEAT_PROPS = VAULT and MODE in ("bake", "props", "shelflight", "thumbs")
SEAT_BENCH = []
if SEAT_PROPS:
    for o in groups.pop("bench", []):
        try: o.name
        except ReferenceError: continue
        if MODE == "bake": bpy.data.objects.remove(o, do_unlink=True)
        else: o.hide_render = True; SEAT_BENCH.append(o)
baked = {}
for name, objs in groups.items():
    baked[name] = join(name, objs)
apply_all(glass)
finalize()
floor = baked["floor"]
planar_uv(floor, (0, 1), FACE - VAULT_DEEP - 0.1 if VAULT else -0.1, EXT+0.1)  # overwrites herringbone 'bake' (covers the underlay too)
planar_uv(baked["ceiling"], (0, 1), -0.2, EXT_X+0.1)
if "floorext" in baked: planar_uv(baked["floorext"], (0, 1), -0.1, EXT_X+0.1)
planar_uv(baked["sky"], (1, 2), min(SKY_YZ[0], SKY_YZ[2]), max(SKY_YZ[1], SKY_YZ[3]))
for name in [n for n in ("walls", "bookcase", "sash", "bench", "decor", "rug", "vault") + tuple(f"lwseg{k}" for k in range(8)) if n in baked]:
    cull_unseen(baked[name]); smart_uv(baked[name], int(RES[name]*SCALE))
if MODE in ("props", "thumbs", "shelflight"): exec(open(PROPS_PY, encoding="utf-8").read())   # furniture bakes / thumbnails

sc.render.bake.margin = 16
sc.render.bake.use_pass_direct = True; sc.render.bake.use_pass_indirect = True
sc.render.bake.use_pass_diffuse = True; sc.render.bake.use_pass_glossy = False
sc.render.bake.use_pass_transmission = True; sc.render.bake.use_pass_emit = True
sc.render.image_settings.file_format = "WEBP"; sc.render.image_settings.quality = 84
sc.render.image_settings.color_mode = "RGB"

for name, o in baked.items():
    if ONLY and name not in ONLY: continue
    res = int(RES[name]*SCALE)
    img = bpy.data.images.new("bake_"+name, res, res, float_buffer=True)
    for slot in o.material_slots:
        m = slot.material; n = m.node_tree.nodes.new("ShaderNodeTexImage"); n.image = img
        for x in m.node_tree.nodes: x.select = False
        n.select = True; m.node_tree.nodes.active = n
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    import time; t = time.time()
    bpy.ops.object.bake(type="COMBINED", margin=16, use_clear=True)
    print(f"baked {name} {res}px in {time.time()-t:.1f}s", flush=True)
    if DENOISE:
        alb = bpy.data.images.new("alb_"+name, res, res, float_buffer=True)
        for slot in o.material_slots:
            for x in slot.material.node_tree.nodes:
                if x.type == "TEX_IMAGE" and x.image == img: x.image = alb
        s0 = sc.cycles.samples; sc.cycles.samples = 16
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, margin=16, use_clear=True)
        sc.cycles.samples = s0
        for slot in o.material_slots:
            for x in slot.material.node_tree.nodes:
                if x.type == "TEX_IMAGE" and x.image == alb: x.image = img
        denoise_bake(img, alb); bpy.data.images.remove(alb)
        print(f"denoised {name}", flush=True)
    retry_save(lambda: img.save_render(os.path.join(OUT, name+".webp"), scene=sc))
    for slot in o.material_slots:
        m = slot.material; nt = m.node_tree
        for x in [x for x in nt.nodes if x.type == "TEX_IMAGE" and x.image == img]: nt.nodes.remove(x)
    os.makedirs(os.path.join(OUT, "props"), exist_ok=True)   # (the page picks it up with the props' files)
    if bake_mask(o, 1024, os.path.join(OUT, "props", f"room_{name}_spec.webp")): print(f"shine mask for {name}", flush=True)

# ================================================================ export geometry
# keep only the 'bake' UV map, drop materials (Three.js assigns the baked textures by mesh name)
glass.data.uv_layers.new(name="bake")
exp = list(baked.values()) + [glass]
for o in exp:
    me = o.data
    for l in [l for l in me.uv_layers if l.name != "bake"]: me.uv_layers.remove(l)
    for a in [a for a in me.attributes if a.name in ("var", "objrand")]: me.attributes.remove(a)
    me.materials.clear()
bpy.ops.object.select_all(action="DESELECT")
for o in exp: o.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "room.glb"), export_format="GLB", use_selection=True,
                          export_materials="NONE", export_apply=True, export_texcoords=True, export_normals=False,
                          export_yup=True)
print("exported", flush=True)
