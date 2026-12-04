# Swappable furniture and decor for the reading nook. Executed from nook.py (shares its globals: Mat, box,
# mesh_obj, walnut, sc, CAM, groups/baked, join, smart_uv, ...).
#
#   blender -b -P nook.py -- <outdir> preview <samples> [scale]    with env PROPS=chair_boucle,table_rickety,...
#   blender -b -P nook.py -- <outdir> props <samples>               bakes every variant, exports props.glb,
#                                                                    shadow masks, contact decals and thumbnails
#
# Every piece is modelled in its own local space (floor or tabletop at z=0, front facing +x) and placed with an
# object transform, so 'Object' texture coordinates stay attached to the piece after joining.
import json, time
import numpy as np

# ---------------------------------------------------------------- placement (Blender world)
TOP = 0.665                                   # both tables put their top surface at this height
CHAIR_AT = (0.80, 0.96); CHAIR_YAW = math.atan2(2.75-CHAIR_AT[1], 2.75-CHAIR_AT[0])   # facing the viewer
# the side table stands in front of the near end of the window seat, by the bookcase
TABLE_AT = (0.92, 0.64)
LAMP_AT = (0.84, 0.58); LAMP_YAW = math.atan2(CAM.y-LAMP_AT[1], CAM.x-LAMP_AT[0]) - 1.02   # shade three-quarters on
HG_AT = (0.80, 0.60)                                                                       # the hourglass (reading timer)
MUG_AT = (1.03, 0.75); MUG_YAW = math.atan2(CAM.y-MUG_AT[1], CAM.x-MUG_AT[0]) - 1.57      # handle to the side

def M_at(x, y, z=0.0, yaw=0.0):
    return Matrix.Translation((x, y, z)) @ Matrix.Rotation(yaw, 4, "Z")

# ---------------------------------------------------------------- mesh helpers (local coordinates)
def lathe(name, prof, mat, seg=48, off=(0, 0, 0)):
    """Spin a (r, z) profile about z. A point with r=0 closes the surface on the axis."""
    bm = bmesh.new(); rings = []
    for r, z in prof:
        if r < 1e-6: rings.append([bm.verts.new((off[0], off[1], off[2]+z))])
        else: rings.append([bm.verts.new((off[0]+r*math.cos(TAU*i/seg), off[1]+r*math.sin(TAU*i/seg), off[2]+z))
                            for i in range(seg)])
    for a, b in zip(rings, rings[1:]):
        if len(a) == 1 and len(b) == 1: continue
        for i in range(seg):
            j = (i+1) % seg
            if len(a) == 1: bm.faces.new((a[0], b[j], b[i]))
            elif len(b) == 1: bm.faces.new((a[i], a[j], b[0]))
            else: bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = mesh_obj(bm, name); o.data.materials.append(mat); return o

def tube(name, pts, radii, mat, seg=12, caps=True, sy=1.0):
    """Loft circles along a polyline of Vectors (parallel-transported frames). sy squashes the section."""
    pts = [Vector(p) for p in pts]
    if isinstance(radii, (int, float)): radii = [radii]*len(pts)
    bm = bmesh.new(); rings = []
    T0 = (pts[1]-pts[0]).normalized()
    ref = Vector((0, 0, 1)) if abs(T0.z) < 0.9 else Vector((1, 0, 0))
    N = T0.cross(ref).normalized()
    for k, p in enumerate(pts):
        T = (pts[min(k+1, len(pts)-1)] - pts[max(k-1, 0)]).normalized()
        N = (N - T*N.dot(T)).normalized(); B = T.cross(N)
        rings.append([bm.verts.new(p + radii[k]*(N*math.cos(TAU*i/seg) + B*sy*math.sin(TAU*i/seg)))
                      for i in range(seg)])
    for a, b in zip(rings, rings[1:]):
        for i in range(seg): bm.faces.new((a[i], a[(i+1) % seg], b[(i+1) % seg], b[i]))
    if caps: bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = mesh_obj(bm, name); o.data.materials.append(mat); return o

def bezier(p0, p1, p2, p3, n=16):
    P = [Vector(p) for p in (p0, p1, p2, p3)]
    return [((1-t)**3)*P[0] + 3*((1-t)**2)*t*P[1] + 3*(1-t)*t*t*P[2] + t**3*P[3] for t in (i/(n-1) for i in range(n))]

def zprism(name, pts, z0, z1, mat):
    bm = bmesh.new()
    a = [bm.verts.new((x, y, z0)) for x, y in pts]; b = [bm.verts.new((x, y, z1)) for x, y in pts]
    bm.faces.new(a[::-1]); bm.faces.new(b)
    for i in range(len(pts)):
        j = (i+1) % len(pts); bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = mesh_obj(bm, name); o.data.materials.append(mat); return o

def soft(o, r=0.03, sub=1, seg=3):
    md = o.modifiers.new("bv", "BEVEL"); md.width = r; md.segments = seg; md.limit_method = "NONE"
    if sub: s = o.modifiers.new("ss", "SUBSURF"); s.levels = sub; s.render_levels = sub
    return o

def sbox(name, x0, x1, y0, y1, z0, z1, mat, r=0.03, sub=1):
    return soft(box(name, x0, x1, y0, y1, z0, z1, mat), r, sub)

def taper_leg(name, top, bot, wt, wb, mat):
    """Square leg from a wt-wide top centred at `top` to a wb-wide foot at `bot`."""
    bm = bmesh.new(); vs = []
    for c, w in ((bot, wb), (top, wt)):
        h = w/2; vs.append([bm.verts.new((c[0]+dx*h, c[1]+dy*h, c[2])) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    a, b = vs; bm.faces.new(a[::-1]); bm.faces.new(b)
    for i in range(4): bm.faces.new((a[i], a[(i+1) % 4], b[(i+1) % 4], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = mesh_obj(bm, name); o.data.materials.append(mat)
    md = o.modifiers.new("bv", "BEVEL"); md.width = 0.003; md.segments = 2
    return o

def place(objs, Mw):
    for o in objs: o.matrix_world = Mw
    return objs

# ---------------------------------------------------------------- materials
def tex_xyz(M):
    tc = M.N.new("ShaderNodeTexCoord"); sp = M.N.new("ShaderNodeSeparateXYZ"); M.L.new(tc.outputs["Object"], sp.inputs[0])
    return sp.outputs

def boucle(name):
    """Cream boucle: a nubbly loop texture, bump-shaded so the bake picks up its relief."""
    M = Mat(name); v = M.coords((1, 1, 1))
    curls = M.noise(v, 210, 5, 0.65, 2.2)
    vor = M.N.new("ShaderNodeTexVoronoi"); M.L.new(v, vor.inputs["Vector"]); vor.inputs["Scale"].default_value = 160
    loops = M.rng(vor.outputs["Distance"], 0.0, 0.6, 1.0, 0.0)
    h = M.op("ADD", M.op("MULTIPLY", curls, 0.6), M.op("MULTIPLY", loops, 0.4))
    cloud = M.noise(v, 4, 3, 0.5)
    col = M.ramp(h, [(0.35, (0.36, 0.29, 0.20)), (0.62, (0.60, 0.50, 0.36)), (0.85, (0.74, 0.64, 0.49))])
    col = M.mix(M.rng(cloud, 0.4, 0.7, 0.0, 0.12), col, (0.52, 0.45, 0.35))
    M.set("Base Color", col); M.set("Roughness", 1.0)
    M.bump(h, 0.9, 0.004)
    return M.m

def leather(name, tufted=False):
    """Dark, well-used brown leather. Pale wear where it is rubbed on edges; diamond tufting on the back."""
    M = Mat(name); v = M.coords((1, 1, 1))
    mott = M.noise(v, 5, 6, 0.62)
    pebble = M.noise(v, 700, 2, 0.5)
    col = M.ramp(mott, [(0.30, (0.020, 0.009, 0.004)), (0.70, (0.060, 0.027, 0.011))])
    geo = M.N.new("ShaderNodeNewGeometry")
    wear = M.rng(geo.outputs["Pointiness"], 0.5, 0.56, 0.0, 0.8)
    col = M.mix(wear, col, (0.15, 0.075, 0.032))
    h = pebble
    if tufted:
        xyz = tex_xyz(M); k = math.pi/0.075
        u = M.op("MULTIPLY", M.op("ADD", xyz[1], xyz[2]), k); w = M.op("MULTIPLY", M.op("SUBTRACT", xyz[1], xyz[2]), k)
        s = M.op("ABSOLUTE", M.op("MULTIPLY", M.op("SINE", u), M.op("SINE", w)))
        puff = M.op("SQRT", s)
        col = M.mix(M.rng(puff, 0.0, 0.35, 0.85, 0.0), col, (0.008, 0.004, 0.002))
        button = M.op("LESS_THAN", M.op("MAXIMUM", M.op("ABSOLUTE", M.op("SINE", u)), M.op("ABSOLUTE", M.op("SINE", w))), 0.16)
        col = M.mix(button, col, (0.012, 0.006, 0.003))
        h = M.op("ADD", M.op("MULTIPLY", puff, 1.0), M.op("MULTIPLY", pebble, 0.08))
        M.bump(h, 0.7, 0.012)
    else:
        crease = M.noise(M.coords((1, 1, 6)), 9, 3, 0.5)
        M.bump(M.op("ADD", pebble, M.op("MULTIPLY", crease, 0.4)), 0.25, 0.003)
    M.set("Base Color", col); M.set("Roughness", 0.45)
    return M.m

def stained(name, axis, ramp_stops, pores=True, bump=0.08):
    M = Mat(name)
    s = [1.0, 1.0, 1.0]; s["xyz".index(axis)] = 0.06
    v = M.coords(s)
    grain = M.noise(v, 50, 10, 0.64, 2.4); figure = M.noise(v, 3.0, 4, 0.5, 0.8)
    col = M.ramp(grain, ramp_stops)
    col = M.mix(M.rng(figure, 0.35, 0.7, 0.0, 0.45), col, ramp_stops[0][1])
    if pores:
        s2 = [1.0, 1.0, 1.0]; s2["xyz".index(axis)] = 0.12
        p = M.noise(M.coords(s2), 420, 2, 0.5)
        col = M.mix(M.rng(p, 0.55, 0.75, 0.0, 0.3), col, tuple(c*0.5 for c in ramp_stops[0][1]))
        M.bump(p, bump, 0.001)
    M.set("Base Color", col); M.set("Roughness", 0.45)
    return M.m

def mahogany(name, axis):
    return stained(name, axis, [(0.30, (0.030, 0.007, 0.003)), (0.56, (0.085, 0.022, 0.009)), (0.80, (0.16, 0.050, 0.020))])

def old_wood(name, axis):
    """Weathered, silvering oak with open cracks running with the grain and grime in the low spots."""
    M = Mat(name)
    s = [1.0, 1.0, 1.0]; s["xyz".index(axis)] = 0.05
    v = M.coords(s)
    grain = M.noise(v, 40, 10, 0.66, 3.0)
    cr = M.noise(M.coords([c*0.6 for c in s]), 14, 3, 0.5, 1.0)
    crack = M.op("LESS_THAN", M.op("ABSOLUTE", M.op("SUBTRACT", cr, 0.5)), 0.012)
    grime = M.noise(M.coords((1, 1, 1)), 7, 4, 0.6)
    col = M.ramp(grain, [(0.30, (0.070, 0.050, 0.032)), (0.55, (0.15, 0.115, 0.080)), (0.80, (0.25, 0.22, 0.18))])
    col = M.mix(M.rng(grime, 0.45, 0.75, 0.0, 0.6), col, (0.05, 0.035, 0.022))
    col = M.mix(crack, col, (0.012, 0.008, 0.005))
    M.set("Base Color", col); M.set("Roughness", 0.9)
    M.bump(M.op("ADD", grain, M.op("MULTIPLY", crack, -1.5)), 0.35, 0.002)
    return M.m

def flat(name, col, rough=0.6, noise=0.0, scale=40.0, dark=None):
    M = Mat(name)
    if noise:
        n = M.noise(M.coords((1, 1, 1)), scale, 5, 0.6)
        c = M.mix(M.rng(n, 0.4, 0.7, 0.0, noise), col, dark or tuple(x*0.55 for x in col))
        M.set("Base Color", c)
    else: M.set("Base Color", col)
    M.set("Roughness", rough); return M.m

def brass(name):
    M = Mat(name); n = M.noise(M.coords((1, 1, 1)), 30, 6, 0.6)
    col = M.mix(M.rng(n, 0.45, 0.75, 0.0, 0.7), (0.50, 0.34, 0.12), (0.17, 0.11, 0.04))
    M.set("Base Color", col); M.set("Roughness", 0.35); return M.m

def glaze_speckle(name):
    """Oatmeal stoneware: speckled cream glaze, bare clay foot."""
    M = Mat(name); v = M.coords((1, 1, 1)); xyz = tex_xyz(M)
    sp = M.noise(v, 900, 1, 0.5)
    col = M.mix(M.op("GREATER_THAN", sp, 0.68), (0.58, 0.52, 0.42), (0.06, 0.04, 0.025))
    col = M.mix(M.op("LESS_THAN", xyz[2], 0.0055), col, (0.30, 0.19, 0.12))
    M.set("Base Color", col); M.set("Roughness", 0.3); return M.m

def oxblood(name):
    M = Mat(name); v = M.coords((1, 1, 4)); n = M.noise(v, 8, 6, 0.6, 0.6)
    col = M.ramp(n, [(0.35, (0.09, 0.012, 0.010)), (0.70, (0.30, 0.050, 0.030))])
    M.set("Base Color", col); M.set("Roughness", 0.2); return M.m

def linen(name, z0, z1):
    """Pleated linen shade with a narrow dark trim at the top and bottom edges."""
    M = Mat(name); xyz = tex_xyz(M)
    weave = M.noise(M.coords((1, 1, 1)), 600, 2, 0.5)
    col = M.mix(M.rng(weave, 0.4, 0.6, 0.0, 0.25), (0.56, 0.48, 0.35), (0.40, 0.33, 0.23))
    band = M.op("MAXIMUM", M.op("LESS_THAN", xyz[2], z0+0.012), M.op("GREATER_THAN", xyz[2], z1-0.012))
    col = M.mix(band, col, (0.05, 0.03, 0.02))
    M.set("Base Color", col); M.set("Roughness", 0.9); M.bump(weave, 0.15, 0.001); return M.m

def coffee(name, r):
    M = Mat(name); xyz = tex_xyz(M)
    cm = M.N.new("ShaderNodeCombineXYZ"); M.L.new(xyz[0], cm.inputs[0]); M.L.new(xyz[1], cm.inputs[1])
    vl = M.N.new("ShaderNodeVectorMath"); vl.operation = "LENGTH"; M.L.new(cm.outputs[0], vl.inputs[0])
    n = M.noise(M.coords((1, 1, 1)), 90, 4, 0.6)
    edge = M.rng(M.op("ADD", vl.outputs["Value"], M.op("MULTIPLY", n, 0.006)), r*0.72, r*0.95, 0.0, 1.0)
    col = M.mix(edge, (0.022, 0.009, 0.004), (0.20, 0.10, 0.045))
    M.set("Base Color", col); M.set("Roughness", 0.15); return M.m

def glass_mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Transmission Weight"].default_value = 1.0; b.inputs["Roughness"].default_value = 0.02
    b.inputs["IOR"].default_value = 1.47; return m

# ---------------------------------------------------------------- the pieces
def chair_boucle():
    MB = boucle("p_boucle"); PL = flat("p_plinth", (0.012, 0.008, 0.006), 0.6)
    rb, front, th, hb, ha, z0, e = 0.335, 0.36, 0.17, 0.74, 0.60, 0.10, 0.035
    path = [((front - front*i/4, -rb), (0, -1), 0.0) for i in range(4)]
    for i in range(17):
        a = -math.pi/2 - math.pi*i/16
        path.append(((rb*math.cos(a), rb*math.sin(a)), (math.cos(a), math.sin(a)), max(0.0, -math.cos(a))))
    path += [((front*i/4, rb), (0, 1), 0.0) for i in range(1, 5)]
    bm = bmesh.new(); secs = []
    for (px, py), (nx, ny), back in path:
        h = ha + (hb-ha)*back**1.4
        ins = (px - nx*th/2, py - ny*th/2); out = (px + nx*th/2, py + ny*th/2)
        def at(t, z): return bm.verts.new((ins[0] + (out[0]-ins[0])*t, ins[1] + (out[1]-ins[1])*t, z))
        et = e/th
        secs.append([at(0, z0+e), at(et, z0), at(1-et, z0), at(1, z0+e), at(1, h-e), at(1-et, h), at(et*1.6, h-0.01), at(0, h-e*1.8)])
    for a, b in zip(secs, secs[1:]):
        for i in range(8): bm.faces.new((a[i], a[(i+1) % 8], b[(i+1) % 8], b[i]))
    bm.faces.new(secs[0][::-1]); bm.faces.new(secs[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    shell = mesh_obj(bm, "boucle_shell"); shell.data.materials.append(MB)
    s = shell.modifiers.new("ss", "SUBSURF"); s.levels = s.render_levels = 2
    seat = sbox("boucle_seat", -0.27, 0.42, -0.27, 0.27, 0.10, 0.45, MB, 0.06, 2)
    back = sbox("boucle_back", -0.27, -0.12, -0.24, 0.24, 0.40, 0.70, MB, 0.06, 2)
    back.data.transform(Matrix.Translation((-0.2, 0, 0.42)) @ Matrix.Rotation(math.radians(-12), 4, "Y") @ Matrix.Translation((0.2, 0, -0.42)))
    plinth = sbox("boucle_plinth", -0.25, 0.30, -0.25, 0.25, 0.0, 0.11, PL, 0.01, 0)
    return place([shell, seat, back, plinth], M_at(*CHAIR_AT, 0, CHAIR_YAW)), []

def chair_leather():
    LS = leather("p_leather"); LT = leather("p_leather_tuft", True); WD = mahogany("p_chair_feet", "z")
    parts = [sbox("club_body", -0.34, 0.38, -0.37, 0.37, 0.10, 0.40, LS, 0.03)]
    for s_ in (-1, 1):
        y0, y1 = sorted((s_*0.265, s_*0.39))
        parts.append(sbox("club_arm", -0.32, 0.38, y0, y1, 0.10, 0.57, LS, 0.03))
        roll = lathe("club_roll", [(0, 0), (0.065, 0), (0.07, 0.01), (0.07, 0.70), (0.065, 0.71), (0, 0.71)], LS, 32)
        roll.data.transform(Matrix.Translation((-0.32, s_*0.355, 0.585)) @ Matrix.Rotation(math.pi/2, 4, "Y"))
        face = lathe("club_scroll", [(0, 0), (0.073, 0), (0.078, 0.006), (0.078, 0.016), (0, 0.016)], LS, 32)
        face.data.transform(Matrix.Translation((0.385, s_*0.355, 0.585)) @ Matrix.Rotation(math.pi/2, 4, "Y"))
        parts += [roll, face]
    back = sbox("club_back", -0.40, -0.22, -0.39, 0.39, 0.10, 0.84, LT, 0.03)
    back.data.transform(Matrix.Translation((-0.31, 0, 0.1)) @ Matrix.Rotation(math.radians(-6), 4, "Y") @ Matrix.Translation((0.31, 0, -0.1)))
    top = lathe("club_toproll", [(0, 0), (0.058, 0), (0.063, 0.01), (0.063, 0.79), (0.058, 0.80), (0, 0.80)], LT, 32)
    top.data.transform(Matrix.Translation((-0.385, -0.40, 0.84)) @ Matrix.Rotation(-math.pi/2, 4, "X"))
    seat = sbox("club_seat", -0.22, 0.40, -0.262, 0.262, 0.37, 0.51, LS, 0.045, 2)
    parts += [back, top, seat]
    for x in (-0.29, 0.33):
        for y in (-0.32, 0.32):
            parts.append(lathe("club_foot", [(0, 0), (0.028, 0), (0.036, 0.02), (0.038, 0.05), (0.032, 0.085), (0.04, 0.10), (0, 0.10)],
                               WD, 24, (x, y, 0)))
    return place(parts, M_at(*CHAIR_AT, 0, CHAIR_YAW)), []

def table_rickety():
    rnd = random.Random(5)
    W = [old_wood("p_oldwood_x", "x"), old_wood("p_oldwood_y", "y"), old_wood("p_oldwood_z", "z")]
    IRON = flat("p_iron", (0.03, 0.025, 0.022), 0.5, 0.5, 300)
    PAPER = flat("p_shim", (0.62, 0.56, 0.44), 0.9, 0.3, 80)
    TWINE = flat("p_twine", (0.36, 0.27, 0.16), 0.9, 0.5, 400)
    parts = []
    for i in range(3):
        yc = -0.155 + 0.155*i; jx = rnd.uniform(-0.012, 0.012); dz = rnd.uniform(-0.002, 0.0015)
        p = box("rk_plank", -0.235+jx, 0.235+jx+rnd.uniform(-0.01, 0.01), yc-0.074, yc+0.074, TOP-0.025+dz, TOP+dz, W[0], 0.003)
        p.data.transform(Matrix.Translation((0, yc, TOP)) @ Matrix.Rotation(math.radians(rnd.uniform(-0.8, 0.8)), 4, "X") @ Matrix.Translation((0, -yc, -TOP)))
        parts.append(p)
        for x in (-0.2+jx, 0.2+jx):
            for dy in (-0.035, 0.035):
                parts.append(lathe("rk_nail", [(0, TOP-0.004), (0.0032, TOP-0.004), (0.0034, TOP+dz+0.0008), (0, TOP+dz+0.0012)], IRON, 10, (x, yc+dy, 0)))
    z0, z1 = 0.555, TOP-0.025
    parts += [box("rk_apron", -0.19, 0.19, -0.200, -0.182, z0, z1, W[0], 0.002), box("rk_apron", -0.19, 0.19, 0.182, 0.200, z0, z1, W[0], 0.002),
              box("rk_apron", -0.200, -0.182, -0.19, 0.19, z0, z1, W[1], 0.002), box("rk_apron", 0.182, 0.200, -0.19, 0.19, z0, z1, W[1], 0.002)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            short = (sx, sy) == (1, -1)
            bot_z = 0.013 if short else 0.0
            parts.append(taper_leg("rk_leg", (sx*0.19, sy*0.19, z1), (sx*0.215 + rnd.uniform(-0.006, 0.006), sy*0.212, bot_z), 0.042, 0.03, W[2]))
            if short:   # a folded paper shim under the short leg
                sh = box("rk_shim", sx*0.215-0.022, sx*0.215+0.024, sy*0.212-0.02, sy*0.212+0.022, 0.0, 0.013, PAPER, 0.002)
                sh.data.transform(Matrix.Translation((sx*0.215, sy*0.212, 0)) @ Matrix.Rotation(0.4, 4, "Z") @ Matrix.Translation((-sx*0.215, -sy*0.212, 0)))
                parts.append(sh)
    # H stretcher; one rail has split and is bound with twine
    parts += [box("rk_rail", -0.2, 0.2, -0.2, -0.18, 0.15, 0.175, W[0], 0.002), box("rk_rail", -0.2, 0.2, 0.18, 0.2, 0.15, 0.175, W[0], 0.002)]
    cross = box("rk_rail", -0.012, 0.012, -0.19, 0.19, 0.155, 0.172, W[1], 0.002)
    cross.data.transform(Matrix.Translation((0, 0, 0.163)) @ Matrix.Rotation(math.radians(2.2), 4, "X") @ Matrix.Translation((0, 0, -0.163)))
    parts.append(cross)
    for k in range(5):
        y = 0.02 + k*0.011
        ring = [(math.cos(TAU*i/14)*0.019, y + 0.003*math.sin(TAU*i/14), 0.163 + math.sin(TAU*i/14)*0.016) for i in range(15)]
        parts.append(tube("rk_twine", ring, 0.0022, TWINE, 6, False))
    return place(parts, M_at(*TABLE_AT, 0, math.radians(8))), []

def table_ornate():
    MH, MHZ, GILT = mahogany("p_mahog_x", "x"), mahogany("p_mahog_z", "z"), brass("p_gilt")
    lobes = [(0.255 + 0.016*abs(math.cos(6*TAU*i/240))**0.6) for i in range(240)]
    outline = [(r*math.cos(TAU*i/240), r*math.sin(TAU*i/240)) for i, r in enumerate(lobes)]
    top = zprism("orn_top", outline, TOP-0.025, TOP, MH)
    md = top.modifiers.new("bv", "BEVEL"); md.width = 0.004; md.segments = 3
    # gilt piecrust rim: a ring between the scalloped edge and a plain inner circle
    bm = bmesh.new(); n = len(outline)
    def ring(pts, z): return [bm.verts.new((x, y, z)) for x, y in pts]
    inner = [(0.236*math.cos(TAU*i/n), 0.236*math.sin(TAU*i/n)) for i in range(n)]
    ob, ot = ring(outline, TOP-0.001), ring(outline, TOP+0.008)
    ib, it = ring(inner, TOP-0.001), ring(inner, TOP+0.006)
    for i in range(n):
        j = (i+1) % n
        bm.faces.new((ob[i], ob[j], ot[j], ot[i])); bm.faces.new((ot[i], ot[j], it[j], it[i]))
        bm.faces.new((it[i], it[j], ib[j], ib[i])); bm.faces.new((ib[i], ib[j], ob[j], ob[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    rim = mesh_obj(bm, "orn_rim"); rim.data.materials.append(GILT)
    under = lathe("orn_collar", [(0, 0.605), (0.09, 0.605), (0.20, 0.628), (0.205, TOP-0.025), (0, TOP-0.025)], MHZ, 64)
    col = lathe("orn_column", [(0, 0.10), (0.060, 0.10), (0.068, 0.115), (0.056, 0.13), (0.064, 0.15), (0.078, 0.19), (0.074, 0.23),
                               (0.056, 0.265), (0.034, 0.29), (0.030, 0.305), (0.042, 0.315), (0.042, 0.33), (0.028, 0.34),
                               (0.025, 0.40), (0.028, 0.46), (0.024, 0.52), (0.040, 0.53), (0.040, 0.545), (0.030, 0.555),
                               (0.050, 0.585), (0.075, 0.600), (0.090, 0.607), (0, 0.607)], MHZ, 48)
    beads = lathe("orn_bead", [(0, 0.312), (0.043, 0.312), (0.046, 0.322), (0.043, 0.332), (0, 0.332)], GILT, 48)
    parts = [top, rim, under, col, beads]
    for k in range(3):
        a = math.radians(90 + 120*k); ca, sa = math.cos(a), math.sin(a)
        path = bezier((0.045, 0.20), (0.17, 0.215), (0.165, 0.035), (0.265, 0.03), 18)
        pts = [(p.x*ca, p.x*sa, p.y) for p in path]
        radii = [0.026 - 0.012*t + 0.004*math.sin(math.pi*t) for t in (i/17 for i in range(18))]
        parts.append(tube("orn_leg", pts, radii, MHZ, 14, True, 1.25))
        foot = lathe("orn_foot", [(0, 0), (0.022, 0.0), (0.026, 0.012), (0.018, 0.026), (0, 0.03)], MHZ, 20, (0.27*ca, 0.27*sa, 0))
        parts.append(foot)
    return place(parts, M_at(*TABLE_AT)), []

# The Ivanna side table: a bought model (3ds Max / Corona, in mm) in blender/decor/side table/ivanna/export. Its
# file gives two materials: a black lacquer top (glossy, near-black) and a dark antique-bronze stem and base (a metal).
# The bake leaves glossy light out, so both are given as diffuse colour here, the way brass() does it.
IVANNA_FBX = os.path.join(os.path.dirname(PROPS_PY), "decor", "side table", "ivanna", "export", "Ivanna_Side_Table__corona.fbx")

def lacquer_black(name):
    """Black lacquer, worn a shade warmer in soft clouds where hands have rested on it."""
    M = Mat(name); v = M.coords((1, 1, 1))
    cloud = M.noise(v, 9, 4, 0.55)
    col = M.ramp(cloud, [(0.35, (0.010, 0.0088, 0.0078)), (0.75, (0.024, 0.019, 0.015))])
    M.set("Base Color", col); M.set("Roughness", 0.15)
    M.bump(M.noise(v, 1400, 1, 0.5), 0.04, 0.0003)        # the file's fine noise bump
    return M.m

def bronze_antique(name):
    """Dark cast bronze: mottled patina, lighter where it has been rubbed."""
    M = Mat(name); v = M.coords((1, 1, 1))
    n = M.noise(v, 26, 6, 0.6); rub = M.noise(v, 6, 3, 0.5)
    col = M.ramp(n, [(0.30, (0.040, 0.030, 0.021)), (0.55, (0.090, 0.066, 0.045)), (0.80, (0.150, 0.108, 0.066))])
    col = M.mix(M.rng(rub, 0.55, 0.75, 0.0, 0.5), col, (0.22, 0.155, 0.090))
    M.set("Base Color", col); M.set("Roughness", 0.3)
    M.bump(M.noise(v, 900, 2, 0.5), 0.06, 0.0005)
    return M.m

def table_ivanna():
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=IVANNA_FBX)
    new = [o for o in bpy.data.objects if o not in before]
    o = [x for x in new if x.type == "MESH"][0]
    for x in new:
        if x is not o: bpy.data.objects.remove(x, do_unlink=True)
    o.data.transform(o.matrix_world); o.parent = None; o.matrix_world = Matrix.Identity(4); o.name = "iv_table"
    # stand it on the floor, centred, and scale it so its top is at TOP like the other tables (46 cm -> 66.5 cm)
    vs = [v.co for v in o.data.vertices]
    lo = Vector([min(c[i] for c in vs) for i in range(3)]); hi = Vector([max(c[i] for c in vs) for i in range(3)])
    s = TOP/(hi.z - lo.z)
    o.data.transform(Matrix.Scale(s, 4) @ Matrix.Translation((-(lo.x+hi.x)/2, -(lo.y+hi.y)/2, -lo.z)))
    # the file holds the unsmoothed cage: smooth it once (as it was rendered), then thin it to ~19k triangles
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    md = o.modifiers.new("ss", "SUBSURF"); md.levels = md.render_levels = 1
    bpy.ops.object.modifier_apply(modifier="ss")
    md = o.modifiers.new("dc", "DECIMATE"); md.ratio = 0.4
    bpy.ops.object.modifier_apply(modifier="dc")
    me = o.data
    for p in me.polygons: p.use_smooth = True
    # the material slot whose faces sit highest is the top
    zs = {}
    for p in me.polygons: zs.setdefault(p.material_index, []).append(p.center.z)
    top_i = max(zs, key=lambda i: sum(zs[i])/len(zs[i]))
    is_top = [p.material_index == top_i for p in me.polygons]
    me.materials.clear(); me.materials.append(lacquer_black("p_lacquer")); me.materials.append(bronze_antique("p_bronze"))
    for p, t in zip(me.polygons, is_top): p.material_index = 0 if t else 1
    return place([o], M_at(*TABLE_AT)), []

def lamp_banker():
    BR, GR, OP = brass("p_brass"), flat("p_green_glass", (0.008, 0.085, 0.035), 0.1, 0.4, 6, (0.004, 0.035, 0.016)), flat("p_opal", (0.62, 0.60, 0.52), 0.3)
    parts = [sbox("bk_base", -0.07, 0.07, -0.10, 0.10, 0.0, 0.022, BR, 0.006, 0),
             sbox("bk_step", -0.05, 0.03, -0.06, 0.06, 0.02, 0.032, BR, 0.004, 0),
             lathe("bk_stem", [(0, 0.03), (0.013, 0.03), (0.009, 0.045), (0.0065, 0.055), (0.0065, 0.27), (0.010, 0.28), (0.010, 0.292), (0, 0.292)], BR, 24, (-0.03, 0, 0)),
             tube("bk_arm", bezier((-0.03, 0, 0.285), (-0.03, 0, 0.32), (-0.01, 0, 0.335), (0.01, 0, 0.335), 8), 0.0055, BR, 12)]
    # the green shade: a D-section extruded along y, opal glass on its open underside, tilted forward
    R, cx, cz, L = 0.068, 0.02, 0.33, 0.13
    bm = bmesh.new(); ends = []
    for y in (-L, L):
        ends.append([bm.verts.new((cx + R*math.cos(math.pi*i/20), y, cz + R*0.62*math.sin(math.pi*i/20))) for i in range(21)])
    a, b = ends
    for i in range(20): bm.faces.new((a[i], a[i+1], b[i+1], b[i]))
    bm.faces.new(a[::-1]); bm.faces.new(b)
    under = bm.faces.new((a[0], b[0], b[20], a[20]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    shade = mesh_obj(bm, "bk_shade"); shade.data.materials.append(GR); shade.data.materials.append(OP)
    shade.data.polygons[-1].material_index = 1
    shade.data.transform(Matrix.Translation((cx, 0, cz)) @ Matrix.Rotation(math.radians(14), 4, "Y") @ Matrix.Translation((-cx, 0, -cz)))
    md = shade.modifiers.new("bv", "BEVEL"); md.width = 0.003; md.segments = 2
    for y in (-L-0.004, L+0.004):
        cap = lathe("bk_cap", [(0, 0), (0.008, 0), (0.008, 0.008), (0, 0.008)], BR, 16)
        cap.data.transform(Matrix.Translation((cx, y - 0.004, cz+0.008)) @ Matrix.Rotation(-math.pi/2, 4, "X"))
        parts.append(cap)
    chain = tube("bk_chain", [(0.07, 0.09, 0.315), (0.072, 0.09, 0.26), (0.073, 0.09, 0.24)], 0.0012, BR, 6)
    bead = lathe("bk_bead", [(0, -0.005), (0.004, -0.003), (0.004, 0.003), (0, 0.005)], BR, 12, (0.073, 0.09, 0.236))
    parts += [shade, chain, bead]
    return place(parts, M_at(*LAMP_AT, TOP, LAMP_YAW) @ Matrix.Scale(1.15, 4)), []

def lamp_jar():
    OX, BR, WD = oxblood("p_oxblood"), brass("p_brass2"), mahogany("p_lampwood", "z")
    SZ0, SZ1 = 0.30, 0.50
    LN = linen("p_linen", SZ0, SZ1); BULB = flat("p_bulb", (0.75, 0.72, 0.66), 0.3)
    parts = [lathe("jar_plinth", [(0, 0), (0.066, 0), (0.07, 0.008), (0.066, 0.02), (0, 0.02)], WD, 48),
             lathe("jar_body", [(0, 0.02), (0.045, 0.02), (0.05, 0.028), (0.07, 0.06), (0.088, 0.11), (0.085, 0.16), (0.065, 0.205),
                                (0.04, 0.23), (0.032, 0.245), (0.032, 0.255), (0, 0.255)], OX, 64),
             lathe("jar_neck", [(0, 0.255), (0.013, 0.255), (0.011, 0.30), (0.016, 0.302), (0.016, 0.33), (0, 0.33)], BR, 24),
             lathe("jar_bulb", [(0, 0.33), (0.012, 0.335), (0.03, 0.36), (0.028, 0.385), (0, 0.395)], BULB, 24),
             tube("jar_harp", [(-0.075, 0, 0.30)] + [(-0.075*math.cos(math.pi*i/12), 0, 0.46 + 0.04*math.sin(math.pi*i/12)) for i in range(13)] + [(0.075, 0, 0.30)],
                  0.0022, BR, 8),
             tube("jar_saddle", [(-0.075, 0, 0.30), (0.075, 0, 0.30)], 0.0025, BR, 8),
             lathe("jar_finial", [(0, 0.497), (0.006, 0.497), (0.012, 0.51), (0.008, 0.525), (0, 0.53)], BR, 16)]
    # pleated empire shade: an open zigzag frustum, given a little thickness
    n, rings = 44, 6; bm = bmesh.new(); rs = []
    for k in range(rings):
        t = k/(rings-1); z = SZ0 + (SZ1-SZ0)*t; r = 0.165 + (0.092-0.165)*t
        rs.append([bm.verts.new(((r*(1 + 0.035*(i % 2)))*math.cos(TAU*i/(2*n)), (r*(1 + 0.035*(i % 2)))*math.sin(TAU*i/(2*n)), z)) for i in range(2*n)])
    for a, b in zip(rs, rs[1:]):
        for i in range(2*n): bm.faces.new((a[i], a[(i+1) % (2*n)], b[(i+1) % (2*n)], b[i]))
    shade = mesh_obj(bm, "jar_shade"); shade.data.materials.append(LN)
    so = shade.modifiers.new("so", "SOLIDIFY"); so.thickness = 0.002; so.offset = 0
    parts.append(shade)
    return place(parts, M_at(*LAMP_AT, TOP, LAMP_YAW)), []

def mug_coffee():
    GL, CF = glaze_speckle("p_mug_glaze"), coffee("p_coffee", 0.04)
    body = lathe("mug_body", [(0, 0), (0.036, 0), (0.040, 0.003), (0.0435, 0.010), (0.045, 0.094), (0.0446, 0.098), (0.0418, 0.098),
                              (0.0405, 0.094), (0.0400, 0.080), (0, 0.080)], GL, 48)
    surf = lathe("mug_coffee", [(0, 0.0825), (0.0402, 0.0825), (0.0402, 0.0835), (0, 0.0835)], CF, 48)
    hpath = [(0.040 + 0.030*math.cos(math.radians(a)), 0, 0.052 + 0.031*math.sin(math.radians(a))) for a in range(-98, 99, 14)]
    handle = tube("mug_handle", hpath, 0.0068, GL, 12, True, 0.62)
    return place([body, surf, handle], M_at(*MUG_AT, TOP, MUG_YAW)), []

def mug_tea():
    TEA = flat("p_tea", (0.30, 0.085, 0.012), 0.1, 0.3, 30, (0.16, 0.035, 0.006))
    TAG, STR = flat("p_tag", (0.66, 0.60, 0.48), 0.9), flat("p_string", (0.55, 0.50, 0.42), 0.9)
    GLS = glass_mat("p_glass")
    tea = lathe("tea_liquid", [(0, 0.009), (0.0372, 0.009), (0.0372, 0.066), (0.0368, 0.068), (0, 0.0685)], TEA, 48)
    string = tube("tea_string", [(0.012, 0.004, 0.06), (0.03, 0.004, 0.08), (0.039, 0.004, 0.0905), (0.0425, 0.004, 0.0895),
                                 (0.0438, 0.004, 0.075), (0.0442, 0.004, 0.055)], 0.0007, STR, 5)
    tag = box("tea_tag", 0.0442, 0.0457, -0.007, 0.015, 0.024, 0.054, TAG)
    glass = lathe("tea_glass", [(0, 0), (0.037, 0), (0.040, 0.004), (0.040, 0.088), (0.0385, 0.090), (0.0375, 0.088), (0.0375, 0.008), (0, 0.008)], GLS, 48)
    hpath = [(-0.039 - 0.028*math.cos(math.radians(a)), 0, 0.048 + 0.027*math.sin(math.radians(a))) for a in range(-95, 96, 14)]
    gh = tube("tea_glass_handle", hpath, 0.0055, GLS, 12)
    parts = place([tea, string, tag], M_at(*MUG_AT, TOP, MUG_YAW + math.pi))
    fx = place([glass, gh], M_at(*MUG_AT, TOP, MUG_YAW + math.pi))
    return parts, fx

# the hourglass the page uses as a reading timer. Its glass bulbs are fx (the page draws glass and the sand, which runs
# while you read); HG_GLASS is the outer profile (z, r) of the lower bulb - the page mirrors it for the upper one.
HG_H = 0.17; HG_S = 1.2                    # modelled at 17 cm, shown a fifth bigger so it reads from the chair
HG_GLASS = [(0.016, 0.020), (0.020, 0.026), (0.030, 0.0285), (0.042, 0.028), (0.055, 0.024), (0.066, 0.017),
            (0.074, 0.010), (0.080, 0.0055), (0.085, 0.0042)]
def hourglass():
    WD, BR = mahogany("p_hg_wood", "z"), brass("p_hg_brass")
    GLS = glass_mat("p_hg_glass")
    cap = [(0, 0), (0.046, 0), (0.0485, 0.003), (0.0485, 0.007), (0.046, 0.0095), (0.043, 0.011), (0.041, 0.014), (0, 0.014)]
    parts = [lathe("hg_cap_lo", cap, WD, 48), lathe("hg_cap_hi", [(r, HG_H - z) for r, z in cap], WD, 48)]
    for r, z in ((0.0405, 0.0145), (0.0405, HG_H - 0.0145)):                       # brass collars where glass meets wood
        parts.append(lathe("hg_collar", [(0, z - 0.0015), (0.024, z - 0.0015), (0.024, z + 0.0015), (0, z + 0.0015)], BR, 32))
    spindle = [(0, 0.014), (0.0055, 0.014), (0.0055, 0.020), (0.0035, 0.026), (0.0042, 0.040), (0.0060, 0.060), (0.0042, 0.078),
               (0.0050, 0.085), (0.0042, 0.092), (0.0060, 0.110), (0.0042, 0.130), (0.0035, 0.144), (0.0055, 0.150),
               (0.0055, HG_H - 0.014), (0, HG_H - 0.014)]
    for k in range(3):
        a = TAU*k/3 + 0.5
        parts.append(lathe("hg_spindle", spindle, WD, 16, (0.036*math.cos(a), 0.036*math.sin(a), 0)))
    prof = [(0, HG_GLASS[0][0])] + [(r, z) for z, r in HG_GLASS] + [(r, HG_H - z) for z, r in reversed(HG_GLASS[:-1])] + [(0, HG_H - HG_GLASS[0][0])]
    glass = lathe("hg_glass", prof, GLS, 48)
    M = M_at(*HG_AT, TOP, 0.4) @ Matrix.Scale(HG_S, 4)
    return place(parts, M), place([glass], M)

# ---------------------------------------------------------------- rugs: the painted one and the bought collection
# (blender/decor/carpet). The collection's own files put its rectangular rugs on round meshes, so each rug is made
# here from its picture: a disc when the picture is round (dark corners), else a rectangle the picture's shape, its
# long side along the bookcase. All lie where the painted rug lay; the room is baked with no rug (gothic_look.py).
RUG_BOX = globals().get("RUG", dict(x0=0.425, x1=2.575, y0=0.735, y1=2.965))
RUG_C = ((RUG_BOX["x0"] + RUG_BOX["x1"])/2, (RUG_BOX["y0"] + RUG_BOX["y1"])/2)
RUG_DIR = os.path.join(os.path.dirname(PROPS_PY), "decor", "carpet", "x")
RUG_H = 0.007
def rug_pic_mat(name, path, val=0.80):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; bs = nt.nodes["Principled BSDF"]
    uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = "UVMap"
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(path, check_existing=True); t.extension = "EXTEND"
    hsv = nt.nodes.new("ShaderNodeHueSaturation"); hsv.inputs["Value"].default_value = val; hsv.inputs["Saturation"].default_value = 0.92
    nt.links.new(uv.outputs[0], t.inputs[0]); nt.links.new(t.outputs["Color"], hsv.inputs["Color"]); nt.links.new(hsv.outputs[0], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.96; bs.inputs["Sheen Weight"].default_value = 0.35; bs.inputs["Sheen Roughness"].default_value = 0.5
    return m
def rug_slab(name, outline, uv_of, mat):
    """A rug RUG_H thick: its top face (the picture, planar) and its edge down to the floor."""
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    top = [bm.verts.new((x, y, RUG_H)) for x, y in outline]; bot = [bm.verts.new((x, y, 0.0005)) for x, y in outline]
    f = bm.faces.new(top)
    for l in f.loops: l[uvl].uv = uv_of(l.vert.co.x, l.vert.co.y)
    n = len(outline)
    for i in range(n):
        j = (i + 1) % n; s = bm.faces.new((top[j], top[i], bot[i], bot[j]))
        for l in s.loops: l[uvl].uv = uv_of(l.vert.co.x, l.vert.co.y)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=[f])
    o = mesh_obj(bm, name); o.data.materials.append(mat); return o
def rug_bought(folder, n, long=2.35):      # (1.85 until 2026-12-01)
    path = os.path.join(RUG_DIR, folder, "Textures", f"Rug_Texture_{n}.png")
    img = bpy.data.images.load(path, check_existing=True); w, h = img.size
    px = np.empty(w*h*4, np.float32); img.pixels.foreach_get(px); px = px.reshape(h, w, 4)
    k = max(2, min(w, h)//40)
    corners = np.mean([px[:k, :k, :3].mean(), px[:k, -k:, :3].mean(), px[-k:, :k, :3].mean(), px[-k:, -k:, :3].mean()])
    cx, cy = RUG_C; mat = rug_pic_mat("rug_" + folder, path)
    if corners < 0.05:                                      # a round rug
        r = long*0.95/2; seg = 96
        outline = [(cx + r*math.cos(2*math.pi*i/seg), cy + r*math.sin(2*math.pi*i/seg)) for i in range(seg)]
        return [rug_slab("rug", outline, lambda x, y: ((x - cx)/(2*r) + 0.5, (y - cy)/(2*r) + 0.5), mat)]
    a, b = (long, long*h/w) if w >= h else (long, long*w/h)   # along x (the bookcase), out into the room
    outline = [(cx - a/2, cy - b/2), (cx + a/2, cy - b/2), (cx + a/2, cy + b/2), (cx - a/2, cy + b/2)]
    if w >= h: uv = lambda x, y: ((x - cx)/a + 0.5, (y - cy)/b + 0.5)
    else: uv = lambda x, y: ((y - cy)/b + 0.5, 1 - ((x - cx)/a + 0.5))   # the picture's long side turned to run along x
    return [rug_slab("rug", outline, uv, mat)]
def rug_persian():
    r = RUG_BOX
    if "rug_mat_painted" in globals():                     # the bake: the very rug the room had (gothic_look.py)
        return [box("rug", r["x0"], r["x1"], r["y0"], r["y1"], 0.0, RUG_H, rug_mat_painted(), 0.003)], []
    sx, sy = r["x1"] - r["x0"], r["y1"] - r["y0"]          # its card picture (gothic_look isn't loaded for those)
    outline = [(r["x0"], r["y0"]), (r["x1"], r["y0"]), (r["x1"], r["y1"]), (r["x0"], r["y1"])]
    mat = rug_pic_mat("rug_painted", os.path.join(os.path.dirname(PROPS_PY), "art", "rug_persian.png"), 0.62)
    return [rug_slab("rug", outline, lambda x, y: ((x - r["x0"])/sx, (y - r["y0"])/sy), mat)], []
RUGS = [("rug_persian", "Painted Persian", None),
        ("rug_heriz", "Heriz", ("Rug_No_52", 3)), ("rug_aubusson", "Black Aubusson", ("Rug_No_40", 1)),
        ("rug_medallion", "Burgundy medallion", ("Rug_No_45", 1)), ("rug_kashan", "Kashan", ("Rug_No_33", 1)),
        ("rug_garden", "Crimson garden", ("Rug_No_47", 3)), ("rug_trellis", "Gilt trellis", ("Rug_No_48", 1)),
        ("rug_agra", "Round Agra", ("Rug_No_50", 2)), ("rug_oushak", "Round Oushak", ("Rug_No_21", 3)),
        ("rug_kilim", "Indigo kilim", ("Rug_No_37", 3))]
def rug_fn(src):
    return rug_persian if src is None else (lambda: (rug_bought(*src), []))

# ---------------------------------------------------------------- the seat in the alcove: the window bench or the armchair
# The bench (nook.py, beauty.py: carcass, the bought green cushion, pillows, throw) is held out of the room bake
# (SEAT_BENCH) and baked here as one piece; the bought armchair (decor/arm chair, "Grandpa's armchair", with its own
# throw and pillow, and its little round table beside it for the reading stack) stands in the alcove instead, turned
# to the room. Where the reading stack and the open book go with each is written to props.json.
SEAT_AT = {}                                           # key -> {"stack": (x, y, z), "open": (x, y, z)}
def seat_bench():
    parts = [o for o in globals().get("SEAT_BENCH", []) if o.name in bpy.data.objects]
    for o in parts: o.hide_render = False
    if os.environ.get("SEAT_HI", "1") != "0": seat_detail(parts)
    o = join("bench_piece", parts)
    if "cull_unseen" in globals(): cull_unseen(o)
    top = globals().get("CUSH_TOP", ST + CT + 0.035)
    grow = (SD + 0.014 - 0.574)/2
    SEAT_AT["seat_bench"] = {"stack": (0.36 + BENCH_DX + grow, 1.70, top - 0.012), "open": (0.42 + BENCH_DX + grow, 1.44, top - 0.012)}
    return [o], []

BAKE_HI = {}                                           # key -> a detailed copy the piece's light is baked from
def seat_detail(parts):
    """The seat as the beauty render has it, to bake from (2026-12-03): the page's seat is decimated (the pillows to
    35%, the cushion to 20%, the throw to half, without its subdivision), and baking that low mesh lost the throw's
    chunky stitches and creased the pillows. This copy keeps every face, and the throw is subdivided twice with its
    stitches displaced for real. The bake reads its light onto the low piece (selected to active)."""
    hi = []
    for p in parts:
        c = p.copy(); c.data = p.data.copy(); bpy.context.scene.collection.objects.link(c)
        for md in [m for m in c.modifiers if m.type == "DECIMATE"]: c.modifiers.remove(md)
        if c.name.startswith("throw"):
            ss = next((m for m in c.modifiers if m.type == "SUBSURF"), None) or c.modifiers.new("ss", "SUBSURF")
            ss.levels = ss.render_levels = 2
            for i, slot in enumerate(c.material_slots):
                m = slot.material.copy(); nt = m.node_tree
                bump = next((n for n in nt.nodes if n.type == "BUMP"), None)
                if bump and bump.inputs["Height"].links:
                    dsp = nt.nodes.new("ShaderNodeDisplacement"); dsp.inputs["Scale"].default_value = float(os.environ.get("KNIT_DISP", 0.007))
                    dsp.inputs["Midlevel"].default_value = 0.3
                    nt.links.new(bump.inputs["Height"].links[0].from_socket, dsp.inputs["Height"])
                    nt.links.new(dsp.outputs["Displacement"], nt.nodes["Material Output"].inputs["Displacement"])
                    bump.inputs["Distance"].default_value = 0.012     # the render's (the bake's deeper bump stood in for the relief)
                    m.displacement_method = "BOTH"
                c.data.materials[i] = m
        hi.append(c)
    o = join("bench_hi", hi); o.hide_render = True
    BAKE_HI["seat_bench"] = o
    print(f"  seat detail: {len(o.data.polygons)} faces to bake from", flush=True)

def seat_uv(o, soft=("pillow_", "knit"), boost=2.5, margin_px=6, res=4096):
    """The window seat's bake UVs. smart_uv() cut the decimated pillows and throw into 450-1080 islands each, and
    its 0.004 margin round ~7000 islands left 92% of the 4096 texture empty (~300 px/m: the knit and the pillows
    came out blurred and patched with seams; 2026-12-03). Here the pillows and the throw keep their own UVs (the
    set's, the throw's grid) wherever those don't overlap, the faces the viewer sees best claiming them first;
    the rest is smart-projected. The soft pieces get `boost` times the texel density, islands sit margin_px apart."""
    import numpy as np
    me = o.data
    if "UVMap" not in me.uv_layers: smart_uv(o); return
    uv = me.uv_layers.get("bake") or me.uv_layers.new(name="bake"); me.uv_layers.active = uv
    mats = [s.material.name for s in o.material_slots]
    is_soft = [any(k in n for k in soft) for n in mats]
    bm = bmesh.new(); bm.from_mesh(me); own = bm.loops.layers.uv["UVMap"]
    keep = set()                                   # soft faces that keep their own UVs
    for mi in [i for i, s in enumerate(is_soft) if s]:
        fs = [f for f in bm.faces if f.material_index == mi]
        if not fs: continue
        fs.sort(key=lambda f: -f.normal.dot((CAM - f.calc_center_median()).normalized()))
        allp = np.array([p for f in fs for p in (l[own].uv[:] for l in f.loops)])
        lo = allp.min(0); span = max((allp.max(0) - lo).max(), 1e-9); N = 2048
        G = np.zeros((N, N), bool)
        for f in fs:
            pts = (np.array([l[own].uv[:] for l in f.loops]) - lo)/span*(N - 1)
            cells = []
            for i in range(1, len(pts) - 1):
                t = pts[[0, i, i + 1]]
                (x0, y0), (x1, y1) = np.floor(t.min(0)).astype(int), np.ceil(t.max(0)).astype(int)
                xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
                (ax, ay), (bx, by), (cx, cy) = t
                d1 = (xs-bx)*(ay-by)-(ax-bx)*(ys-by); d2 = (xs-cx)*(by-cy)-(bx-cx)*(ys-cy); d3 = (xs-ax)*(cy-ay)-(cx-ax)*(ys-ay)
                ins = ~(((d1 < 0) | (d2 < 0) | (d3 < 0)) & ((d1 > 0) | (d2 > 0) | (d3 > 0)))
                yy, xx = np.nonzero(ins); cells.append((np.clip(yy + y0, 0, N-1), np.clip(xx + x0, 0, N-1)))
            yy = np.concatenate([c[0] for c in cells]) if cells else np.zeros(0, int)
            xx = np.concatenate([c[1] for c in cells]) if cells else np.zeros(0, int)
            if not len(yy) or G[yy, xx].any(): continue   # (too small to test, or overlapping: smart-projected)
            G[yy, xx] = True; keep.add(f.index)
    bm.free()
    def area_uv(f, L):
        ls = f.loops; s = 0.0
        for i in range(1, len(ls) - 1):
            p, q, r = ls[0][L].uv, ls[i][L].uv, ls[i+1][L].uv; s += abs((q - p).cross(r - p))/2
        return s
    def density(bm, faces, L):                     # UV area per square metre
        return sum(area_uv(f, L) for f in faces)/max(sum(f.calc_area() for f in faces), 1e-12)
    def smart(sel):
        bm = bmesh.from_edit_mesh(me)
        for f in bm.faces: f.select = sel(f)
        bmesh.update_edit_mesh(me)
        bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, scale_to_bounds=False)
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    smart(lambda f: not is_soft[f.material_index])                                          # the hard parts
    bm = bmesh.from_edit_mesh(me); L = bm.loops.layers.uv["bake"]
    d0 = density(bm, [f for f in bm.faces if not is_soft[f.material_index]], L)
    smart(lambda f: is_soft[f.material_index] and f.index not in keep)                      # soft faces that overlapped
    bm = bmesh.from_edit_mesh(me); L = bm.loops.layers.uv["bake"]; own = bm.loops.layers.uv["UVMap"]
    rest = [f for f in bm.faces if is_soft[f.material_index] and f.index not in keep]
    if rest:
        k = boost*(d0/density(bm, rest, L))**0.5
        for f in rest:
            for l in f.loops: l[L].uv = l[L].uv*k + Vector((-3.0, 0.0))
    for mi in set(f.material_index for f in bm.faces if f.index in keep):                  # own UVs, scaled to match
        fs = [f for f in bm.faces if f.material_index == mi and f.index in keep]
        k = boost*(d0/density(bm, fs, own))**0.5
        for f in fs:
            for l in f.loops: l[L].uv = l[own].uv*k + Vector((3.0*(mi + 1), 0.0))
    for f in bm.faces: f.select = True
    bmesh.update_edit_mesh(me)
    bpy.ops.uv.pack_islands(margin_method="FRACTION", margin=margin_px/res, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    print(f"  seat uv: {len(keep)} soft faces on their own UVs, {len(rest)} smart-projected", flush=True)
def seat_armchair():
    D = os.path.join(os.path.dirname(PROPS_PY), "decor", "arm chair", "x")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=os.path.join(D, "_Armchair_Grandpa`s.FBX"))
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:                                       # world transforms into the meshes, no parents
        if o.type == "MESH":
            mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
    drop = [o for o in new if o.type != "MESH" or o.name.startswith(("Cigar", "Grandpa_s_Glass", "Grandpa_s_Ice"))]
    meshes = [o for o in new if o not in drop]
    for o in drop: bpy.data.objects.remove(o, do_unlink=True)   # the cigar, its box and smoke, the glass of whisky: not here
    for o in meshes:
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    def tex_mat(name, img, rough=0.6, sheen=0.0, val=1.0):
        m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; bs = nt.nodes["Principled BSDF"]
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(os.path.join(D, img), check_existing=True)
        uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = "UVMap"; nt.links.new(uv.outputs[0], t.inputs[0])
        hsv = nt.nodes.new("ShaderNodeHueSaturation"); hsv.inputs["Value"].default_value = val
        nt.links.new(t.outputs["Color"], hsv.inputs["Color"]); nt.links.new(hsv.outputs[0], bs.inputs["Base Color"])
        bs.inputs["Roughness"].default_value = rough; bs.inputs["Sheen Weight"].default_value = sheen
        return m, nt, bs, uv
    LEATHER = tex_mat("chair_leather", "Leather_Aged_01_diffuse.jpg", 0.5)[0]
    PLAID = tex_mat("chair_plaid", "Zoffany_Malin Plaid_diffuse.jpg", 0.9, 0.4, 0.85)[0]
    LINEN = tex_mat("chair_linen", "Zoffany_Malin Plain_diffuse.jpg", 0.9, 0.3, 0.85)[0]
    BRASS = brass("chair_brass")
    TABLE, nt, bs, uv = tex_mat("chair_table", "H1129_ST15.jpg", 0.45, 0.0, 0.8)   # dark mahogany, brass where the mask is white
    mk = nt.nodes.new("ShaderNodeTexImage"); mk.image = bpy.data.images.load(os.path.join(D, "Table Coffee_EICHHOLTZ Belgravia_mask.jpg"), check_existing=True)
    mk.image.colorspace_settings.name = "Non-Color"; nt.links.new(uv.outputs[0], mk.inputs[0])
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; nt.links.new(mk.outputs["Color"], mx.inputs["Factor"])
    nt.links.new(bs.inputs["Base Color"].links[0].from_socket, mx.inputs["A"]); mx.inputs["B"].default_value = (0.45, 0.30, 0.10, 1)
    nt.links.new(mx.outputs["Result"], bs.inputs["Base Color"])
    for o in meshes:
        n = o.name
        mat = PLAID if "Plaid" in n else LINEN if "Pillow" in n else TABLE if n.startswith("Table") else BRASS if n.startswith(("Leg", "Logo")) and n != "Logo_Leather" else LEATHER
        if not o.data.uv_layers: o.data.uv_layers.new(name="UVMap")
        for l in list(o.data.uv_layers)[1:]: o.data.uv_layers.remove(l)
        o.data.uv_layers[0].name = "UVMap"
        o.data.materials.clear(); o.data.materials.append(mat)
        for f in o.data.polygons: f.use_smooth = True
    table = next(o for o in meshes if o.name.startswith("Table"))
    chair = [o for o in meshes if o is not table]
    def box_of(objs):
        vs = [v.co for o in objs for v in o.data.vertices]
        return Vector([min(v[i] for v in vs) for i in range(3)]), Vector([max(v[i] for v in vs) for i in range(3)])
    body = [o for o in chair if "Body" in o.name] or chair
    blo, bhi = box_of(body)
    k = 0.98/(bhi.z - blo.z) if bhi.z - blo.z > 1.05 else 1.0   # an armchair stands under a metre
    c = (blo + bhi)/2
    # turned to face the reader in the room (its front faces -y in the file); its back a hand from the window wall,
    # halfway along the alcove; the little table clear of it on the bookcase side, by the wall with the frames
    X0w = globals().get("_X0", FACE - VAULT_DEEP)
    yaw = math.atan2(CAM.y - 1.75, CAM.x - (X0w + 0.5)) + math.pi/2
    R = Matrix.Rotation(yaw, 4, "Z") @ Matrix.Scale(k, 4) @ Matrix.Translation((-c.x, -c.y, -blo.z))
    for o in chair: o.data.transform(R)
    blo, bhi = box_of(body)
    for o in chair: o.data.transform(Matrix.Translation((X0w + 0.05 - blo.x, 1.75 - (blo.y + bhi.y)/2, 0))); o.data.update()
    blo, bhi = box_of(body)
    tlo, thi = box_of([table]); r = k*(thi.x - tlo.x)/2
    ty = max(BD + r + 0.03, blo.y - r - 0.04)
    T = Matrix.Translation((X0w + 0.05 + r + 0.03, ty, 0)) @ Matrix.Scale(k, 4) @ Matrix.Translation((-(tlo.x + thi.x)/2, -(tlo.y + thi.y)/2, -tlo.z))
    table.data.transform(T); table.data.update()
    tlo, thi = box_of([table]); clo, chi = box_of(chair)
    print(f"  armchair: scale {k:.2f}, body x {blo.x:.2f}..{bhi.x:.2f} y {blo.y:.2f}..{bhi.y:.2f}, with throw x {clo.x:.2f}..{chi.x:.2f} y {clo.y:.2f}..{chi.y:.2f} z ..{chi.z:.2f};"
          f" table x {tlo.x:.2f}..{thi.x:.2f} y {tlo.y:.2f}..{thi.y:.2f} top {thi.z:.3f}; window wall {X0w:.3f}", flush=True)
    # the seat cushion's top, a little in front of the chair's middle: straight down onto it
    dg = bpy.context.evaluated_depsgraph_get()
    front = Matrix.Rotation(yaw, 3, "Z") @ Vector((0, -1, 0))
    p0 = Vector(((blo.x + bhi.x)/2, (blo.y + bhi.y)/2, 0)) + front*0.08*k
    hit = sc.ray_cast(dg, Vector((p0.x, p0.y, 1.5)), Vector((0, 0, -1)))
    seat_z = hit[1].z if hit[0] and hit[1].z < 0.8 else 0.45
    SEAT_AT["seat_armchair"] = {"stack": ((tlo.x + thi.x)/2, (tlo.y + thi.y)/2, thi.z - 0.002), "open": (p0.x, p0.y, seat_z - 0.01),
                                "stack_r": (thi.x - tlo.x)/2}
    for o in meshes:
        md = o.modifiers.new("dec", "DECIMATE"); md.ratio = min(1.0, 9000/max(1, len(o.data.polygons)))
    return meshes, []

# ---------------------------------------------------------------- the rolling library ladder (the tall bookcase)
# Dark wood (the bookcase's), hooked over the brass rail (nook.py RAIL_*) with brass hooks, on brass casters, a brass
# handrail up each side. The page rolls it along the
# rail to the section you're looking at (room.ladder in props.json).
# where it stands when baked, and in the room view: at the upright between the second and third sections, past the
# side table (at the first it stood across the table and the lamp in the room view)
LADDER_X = float(os.environ.get("LADDER_X", BOOK_DX + ups[2] + UP_W/2 if "ups" in globals() else 1.7))
def beam(name, p0, p1, w, t, mat, bevel=0.004, segs=2):
    """A board w wide (across x) and t thick, from p0 to p1."""
    p0, p1 = Vector(p0), Vector(p1); d = p1 - p0; L = d.length
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co = Vector((v.co.x*w, v.co.y*t, (v.co.z + 0.5)*L))
    o = mesh_obj(bm, name); o.data.materials.append(mat)
    z = d.normalized(); x = Vector((1, 0, 0)); y = z.cross(x).normalized(); x = y.cross(z)
    o.matrix_world = Matrix.Translation(p0) @ Matrix((x, y, z)).transposed().to_4x4()
    if bevel: md = o.modifiers.new("bv", "BEVEL"); md.width = bevel; md.segments = segs
    return o
def brass_polished(name):
    """(2026-12-04) The handrails' brass: classic yellow-gold, hand-rubbed, deeper amber in patches, fine handling marks."""
    M = Mat(name); co = M.coords((1, 1, 1))
    amber = M.rng(M.noise(co, 9, 4, 0.55), 0.45, 0.75, 0.0, 0.55)
    col = M.mix(amber, (0.46, 0.30, 0.065), (0.29, 0.165, 0.035))
    M.set("Base Color", col); M.set("Specular Tint", col)       # (the bake keeps it dielectric: a gold, not white, shine)
    M.L.new(M.rng(M.noise(co, 220, 3, 0.7), 0.35, 0.7, 0.2, 0.32), M.b.inputs["Roughness"])
    return M.m
def brass_worn(name):
    """(2026-12-04) The feet's brass: warmer and softer, rubbed paler where shoes and hands catch it, darker in the hollows."""
    M = Mat(name); co = M.coords((1, 1, 1))
    rub = M.rng(M.noise(co, 40, 5, 0.6), 0.5, 0.72, 0.0, 0.6)
    col = M.mix(rub, (0.27, 0.16, 0.045), (0.40, 0.26, 0.075))
    col = M.mix(M.rng(M.noise(co, 14, 3, 0.5), 0.55, 0.8, 0.0, 0.5), col, (0.11, 0.06, 0.018))
    M.set("Base Color", col); M.set("Specular Tint", col)
    M.L.new(M.rng(M.noise(co, 90, 4, 0.6), 0.35, 0.7, 0.32, 0.5), M.b.inputs["Roughness"])
    return M.m
# (2026-12-04) Her bought caster (decor/casterwheel/casterwheel_EL.glb: one 650k-face scan, 4k PBR, an "EL" brass
# housing with its wheel between two cast side plates), decimated to CASTER_FACES. As in her photo of a real one, it
# stands against the stile's outer side face by its straight flat back (the lug at its top too), the stile running on
# down to just off the floor, the curved body standing out to the side, the wheel on the floor. Native: plates face +-y (squared up here: the scan sits a few degrees off), straight
# flange toward -x, curve toward +x. Metal is unlinked outside beauty mode, as the lantern's (the bake drops glossy).
CASTER_GLB = os.path.join(os.path.dirname(PROPS_PY), "decor", "casterwheel", "casterwheel_EL.glb")
CASTER_S = float(os.environ.get("CASTER_S", 1.1))      # scale: about 17 cm tall
CASTER_SINK = float(os.environ.get("CASTER_SINK", 0.006))   # into the leg: the screw heads on its back sit in the wood
_CASTER = {}
def _caster_master():
    if "me" in _CASTER: return _CASTER["me"]
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=CASTER_GLB)
    new = [o for o in bpy.data.objects if o not in before]
    src = next(o for o in new if o.type == "MESH")
    md = src.modifiers.new("dec", "DECIMATE"); md.ratio = min(1.0, float(os.environ.get("CASTER_FACES", 20000))/len(src.data.polygons))
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(src.evaluated_get(dg)); me.name = "ladder_caster"
    me.transform(src.matrix_world)
    pn = Vector()                                       # the plates' mean normal: square them to +-y
    for p in me.polygons:
        if abs(p.normal.y) > 0.7: pn += p.normal*p.area*(1 if p.normal.y > 0 else -1)
    me.transform(pn.normalized().rotation_difference(Vector((0, 1, 0))).to_matrix().to_4x4())
    for p in me.polygons: p.use_smooth = True
    m = me.materials[0]; m.name = "ladder_caster_brass"     # (nook.py SHINE: brass)
    N, L = m.node_tree.nodes, m.node_tree.links
    uvn = N.new("ShaderNodeUVMap"); uvn.uv_map = me.uv_layers[0].name   # (the bake adds its own UVs: keep the scan's)
    for t in [n for n in N if n.type == "TEX_IMAGE"]: L.new(uvn.outputs[0], t.inputs[0])
    bsdf = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    if MODE != "beauty" and bsdf.inputs["Metallic"].links:
        L.remove(bsdf.inputs["Metallic"].links[0]); bsdf.inputs["Metallic"].default_value = 0.0
        L.new(bsdf.inputs["Base Color"].links[0].from_socket, bsdf.inputs["Specular Tint"])
    for o in new: bpy.data.objects.remove(o, do_unlink=True)
    _CASTER["me"] = me
    return me
def caster(x, side, foot, dn, n, face):
    """The caster against a stile's outer side face (`side`: outward; the stile SW wide), its straight flat back
    edge flat on the leg and its curve out to the side, plates facing the room and the wall, centred on the
    stile's depth (`face`: half of it, along `n`), tilted with the stile (`dn` up it), wheel on the floor."""
    o = bpy.data.objects.new("ladder_caster", _caster_master().copy()); sc.collection.objects.link(o)
    X = side.normalized(); Z = dn.normalized(); Y = Z.cross(X)                 # (Y: the plates' normal, ~+-n)
    R = Matrix((X, Y, Z)).transposed().to_4x4() @ Matrix.Scale(CASTER_S, 4)
    vs = [R @ v.co for v in o.data.vertices]
    sx = side.x
    t = Vector((sx*((x*sx + 0.025 - CASTER_SINK) - min(v.x*sx for v in vs)), 0, 0))   # its flat back on the leg's side
    t += n*(foot.dot(n) - (min(v.dot(n) for v in vs) + max(v.dot(n) for v in vs))/2)   # centred on the leg's depth
    o.matrix_world = Matrix.Translation(t) @ R
    vz = min((o.matrix_world @ v.co).z for v in o.data.vertices)
    o.matrix_world = Matrix.Translation(-Z*(vz/Z.z)) @ o.matrix_world        # slid down the stile: wheel on the floor
    return o
def ladder():
    """(2026-12-04, after her reference) Walnut stiles and broad flat treads with softly rounded edges, each stile
    stepping down into a brass shoe that holds a small dark caster in a brass fork with a scroll bracket; polished
    brass handrails in front of the stiles, sweeping back into them at the bottom and flaring out at the top, held
    on standoffs with brass mounting plates on the wood; brass hooks over the rail."""
    WOOD = bookcase_wood("ladder_wood", "z") if "bookcase_wood" in globals() else walnut("ladder_wood", "z")
    BR = rail_brass() if "rail_brass" in globals() else brass_polished("ladder_brass")   # (the lantern's brass, as the shelf rail)
    BW_ = brass_worn("ladder_brass_worn")
    TY = Mat("ladder_tyre"); TY.set("Base Color", (0.022, 0.019, 0.017)); TY.set("Roughness", 0.75); TY = TY.m
    ry, rz = globals().get("RAIL_Y", BD + 0.055), globals().get("RAIL_Z", 2.89); rr = globals().get("RAIL_R", 0.0125)
    W, SW, ST_ = 0.46, 0.05, 0.032                         # outer width, stile width (x) and thickness
    SCAN = os.path.exists(CASTER_GLB)                      # her bought caster (else the modelled shoe and fork)
    WR, Z0 = 0.03, (0.02 if SCAN else 0.105)          # wheel radius; the stile's foot (just off the floor, beside its caster)
    bot_y, top_y, top_z = ry + 0.80, ry + 0.035, rz + 0.09
    parts = []
    def along(t, x):                                     # a point on a stile's centre line, t 0 (foot) .. 1 (top)
        return Vector((x, bot_y + (top_y - bot_y)*t, Z0 + (top_z - Z0)*t))
    d = along(1, 0) - along(0, 0); dn = d.normalized(); SL = d.length
    n = Vector((1, 0, 0)).cross(dn).normalized()           # out of the ladder's face, toward the room
    if n.y < 0: n = -n
    def ss(a, b, t): u = min(1.0, max(0.0, (t - a)/(b - a))); return u*u*(3 - 2*u)
    xs = [LADDER_X - W/2 + SW/2, LADDER_X + W/2 - SW/2]
    for x in xs:
        side = Vector((1 if x > LADDER_X else -1, 0, 0))
        parts.append(beam("ladder_stile", along(0, x), along(1, x), SW, ST_, WOOD, 0.007, 3))
        # its brass hook: up from the stile's top and over the rail, down its back
        hk = [Vector((x, ry, rz)) + Vector((0, (rr + 0.011)*math.cos(math.radians(a)), (rr + 0.011)*math.sin(math.radians(a)))) for a in range(-40, 215, 15)]
        hk = [along(0.985, x)] + hk
        parts.append(rope("ladder_hook", hk, 0.007, BR, 10, closed=False) or bpy.data.objects[-1])
        if SCAN: parts.append(caster(x, side, along(0, x), dn, n, ST_/2))   # (2026-12-04: in place of the shoe, fork and scroll below)
        # the foot: the stile steps down into a brass shoe (the shoe, then a collar), on a fork round the caster
        if not SCAN:
          parts.append(beam("ladder_shoe", along(0, x) - dn*0.012, along(0.045, x), SW + 0.008, ST_ + 0.008, BW_, 0.004, 2))
          parts.append(beam("ladder_shoe", along(0.045, x), along(0.052, x), SW + 0.012, ST_ + 0.012, BW_, 0.003, 2))
          foot = along(0, x) - dn*0.012
          wc = Vector((x, foot.y, WR))                       # the wheel's centre, right under the foot
          for k in (-1, 1):                                  # the fork's two cheeks, either side of the wheel
              c = Vector((0, k*0.013, 0))
              parts.append(beam("ladder_fork", wc + c - Vector((0, 0, 0.004)), foot + c + Vector((0, 0, 0.004)), 0.04, 0.004, BW_, 0.0015, 1))
          parts.append(rod("ladder_wheel", wc - Vector((0, 0.009, 0)), wc + Vector((0, 0.009, 0)), WR, TY, 24, None))
          parts.append(rod("ladder_hub", wc - Vector((0, 0.0105, 0)), wc + Vector((0, 0.0105, 0)), 0.013, BW_, 16, None))
          parts.append(rod("ladder_axle", wc - Vector((0, 0.019, 0)), wc + Vector((0, 0.019, 0)), 0.0045, BW_, 10, None))
          # the scroll bracket on the outer face: from the shoe, down and round in a curl toward the axle
          sc0 = foot + side*(SW/2 + 0.006) + Vector((0, 0, 0.05)); scr = []
          for i in range(26):
              u = i/25; ang = math.radians(100 + 330*u); r = 0.034*(1 - 0.72*u)
              scr.append(sc0 + Vector((0, -r*math.cos(ang)*0.9, -0.03*u - r*math.sin(ang)*0.75 + 0.02)))
          parts.append(rope("ladder_scroll", scr, 0.0035, BW_, 8, closed=False) or bpy.data.objects[-1])
        # its handrail: in front of the stile, a little inside it; it sweeps back into the stile's face at the
        # bottom and runs straight up to the top
        pts = []
        for i in range(85):
            t = 0.15 + (1.0 - 0.15)*i/84
            out = ST_/2 - 0.004 + (0.07 - ST_/2 + 0.004)*ss(0.15, 0.28, t)
            pts.append(along(t, x) + n*out - side*0.008)      # straight to the top (it flared out there until later on 2026-12-04)
        parts.append(rope("ladder_handrail", pts, 0.011, BR, 16, closed=False) or bpy.data.objects[-1])
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=9, radius=0.016)
        f = mesh_obj(bm, "ladder_finial"); f.data.materials.append(BR); f.location = pts[-1] + (pts[-1] - pts[-2]).normalized()*0.008; parts.append(f)
        # standoffs, each on a small brass mounting plate on the stile's face
        for t in (0.15, 0.47, 0.76):
            i = round((t - 0.15)/(0.85/84)); p = along(t, x); face = p + n*(ST_/2)
            hl = 0.03/SL
            parts.append(beam("ladder_plate", along(t - hl, x) + n*(ST_/2 + 0.002), along(t + hl, x) + n*(ST_/2 + 0.002), SW - 0.012, 0.004, BR, 0.0012, 1))
            if t > 0.2: parts.append(rod("ladder_standoff", face + n*0.003, pts[i], 0.0065, BR, 12, None))
    # the treads: broad flat boards between the stiles, level, every 28 cm up, the edges softly rounded
    z = 0.30
    while z < top_z - 0.25:
        t = (z - Z0)/(top_z - Z0); c = along(t, LADDER_X)
        parts.append(box("ladder_tread", xs[0] + SW/2 - 0.004, xs[1] - SW/2 + 0.004, c.y - 0.062, c.y + 0.062, z - 0.026, z, WOOD, 0.007))
        z += 0.28
    for o in parts:
        for f in o.data.polygons: f.use_smooth = o.name.startswith(("ladder_hook", "ladder_wheel", "ladder_hub", "ladder_axle", "ladder_handrail", "ladder_standoff", "ladder_finial", "ladder_scroll", "ladder_caster"))
    return parts, []

# ---------------------------------------------------------------- more sections, for a library that outgrows the shelves
# One more section of the tall bookcase (its shelves, its far upright and pilaster, its arch, its stretch of the brass
# rail), baked standing where the first one would go, beside the bookcase's far end (the wall piece there, lwseg0,
# taken away). The page copies it along to the left, a section's step apart, as many as the books need; past the
# room's end (EXT) it lays a strip of wall above each (wallext).
def bayext():
    WD = {}
    def wood(m):                                         # the bookcase's own dark wood, by grain
        if "bookcase_wood" not in globals() or m not in (WX, WZ, WZ_BACK): return m
        key = "x" if m is WX else "back" if m is WZ_BACK else "z"
        if key not in WD: WD[key] = bookcase_wood("bx_wood_" + key, "x" if key == "x" else "z", 0.8 if key == "back" else 1.0)
        return WD[key]
    hide = globals().get("baked", {}).get("lwseg0")                  # (the wall piece where it stands: joined, or not yet)
    for o in ([hide] if hide else []) + list(globals().get("groups", {}).get("lwseg0", [])):
        try: o.hide_render = True
        except ReferenceError: pass
    x0 = BW; x1 = x0 + inner; xe = x1 + UP_W              # bookcase coordinates (moved by BOOK_DX at the end)
    P_ = []
    def B_(name, a, b, c, d, e, f, m, bv=0.0): P_.append(box(name, a, b, c, d, e, f, wood(m), bv)); return P_[-1]
    B_("bx_back", x0, xe, 0.0, 0.016, 0.12, CASE_TOP, WZ_BACK)
    x = x0 + 0.14 - (x0 % 0.14)
    while x < xe - 0.01: B_("bx_groove", x-0.002, x+0.002, 0.016, 0.0175, 0.12, CASE_TOP, UNDER); x += 0.14
    B_("bx_plinth", x0, xe, 0.016, BD-0.025, 0.0, 0.12, WX, 0.003)
    B_("bx_toe", x0, xe, BD-0.025, BD-0.012, 0.0, 0.10, WX, 0.002)
    if FLUSH:
        B_("bx_upright", x1, xe, 0.016, BD, 0.12, LEDGE[1], WZ, 0.003); B_("bx_upright", x1, xe, 0.016, BD-PIL, LEDGE[1], CASE_TOP, WZ, 0.003)
    else: B_("bx_upright", x1, xe, 0.016, BD, 0.12, CASE_TOP, WZ, 0.003)
    B_("bx_ledge", x0, xe, 0.016, BD + (0.0 if FLUSH else 0.035), *LEDGE, WX, 0.005)
    B_("bx_ledge_b", x0, xe, 0.016, BD + (-0.013 if FLUSH else 0.022), LEDGE[0]-0.02, LEDGE[0], WX, 0.003)
    B_("bx_top", x0, xe, 0.016, BD, CASE_TOP - 0.07, CASE_TOP, WX)
    for z in SHELVES:
        B_("bx_shelf", x0, x1, 0.016, BD-0.02, z-0.028, z, WX, 0.002); B_("bx_lip", x0, x1, BD-0.03, BD-0.008, z-0.045, z, WX, 0.003)
    dw = (x1 - x0)/2
    for d in range(2):
        a = x0 + d*dw + 0.004; b = a + dw - 0.008
        P_.extend(cab_door("bx", a, b, d, wood(WZ), wood(WX)))      # (nook.py: panelled, with a brass knob)
    B_("bx_cab_back", x0, x1, 0.016, BD-0.03, 0.12, LEDGE[0], WZ_BACK)
    pw = globals().get("PIL_W", UP_W + 0.024); a, b = x1 + UP_W/2 - pw/2, x1 + UP_W/2 + pw/2      # (nook.py PIL_W)
    fr = (lambda d: (BD - d, BD)) if FLUSH else (lambda d: (BD, BD + d))
    pl = fluted("bx_pilaster", "L", a, b, *fr(PIL), LEDGE[1], 2.40 + CASE_DZ, wood(WZ), 5 if "PIL_W" in globals() else 3); P_.append(pl)
    P_.extend(pilaster_dress("bx", a, b, wood(WZ), wood(WX)))              # (nook.py casetop)
    plate = B_("bx_plate", x0, xe, *((BD-0.03, BD) if FLUSH else (BD-0.006, BD+0.024)), 2.44 + CASE_DZ, CASE_TOP, WX)
    sh = max(0.0, globals().get("PIL_W", UP_W)/2 - UP_W/2)             # the arch springs from the pilasters' edges (nook.py)
    ax0, ax1 = x0 + sh, x1 - sh
    ar = prism("bx_arch_cut", [(ax0, 2.30 + CASE_DZ), (ax1, 2.30 + CASE_DZ)] + [((ax0+ax1)/2 + (ax1-ax0)/2*math.cos(math.pi*i/40),
               2.46 + CASE_DZ + 0.26*math.sin(math.pi*i/40)) for i in range(1, 40)], "L", BD-0.2, BD+0.2, wood(WX))
    cutter(ar); md = plate.modifiers.new("a", "BOOLEAN"); md.object = ar; md.operation = "DIFFERENCE"; md.solver = "EXACT"
    P_.append(arch_mould("bx", ax0, ax1, wood(WX)))
    st, cb = UP_W + inner, (x0 + x1)/2
    P_.extend(spandrel_cuts("bx", plate, [cb - st, cb, cb + st], (ax1 - ax0)/2, spandrel_wood(), [x1 + UP_W/2], wood(WX)))
    if FLUSH: P_.append(cornice("bx", x0, xe, wood(WX)))
    md = plate.modifiers.new("bv", "BEVEL"); md.width = 0.004; md.segments = 2; md.limit_method = "ANGLE"
    if "RAIL_Y" in globals():
        P_.append(rod("bx_rail", (x0 - 0.01, RAIL_Y, RAIL_Z), (xe + 0.01, RAIL_Y, RAIL_Z), RAIL_R, rail_brass(), 24, None))
        P_.append(rod("bx_rail_arm", (x1 + UP_W/2, BD - 0.002, RAIL_Z), (x1 + UP_W/2, RAIL_Y, RAIL_Z), 0.007, rail_brass(), 12, None))
        P_.append(rod("bx_rail_rose", (x1 + UP_W/2, BD - 0.002, RAIL_Z), (x1 + UP_W/2, BD + 0.008, RAIL_Z), 0.024, rail_brass(), 24, None))
    if globals().get("BC_SCONCES"):                                  # the lantern on its far pilaster, as on the others
        P_.append(lantern("bx_sconce", (x1 + UP_W/2, BC_SCONCES[0][1], BC_SCONCE_Z), (0, 1, 0), BC_SCONCE_H, None))
    for o in P_: o.matrix_world = Matrix.Translation((BOOK_DX, 0, 0)) @ o.matrix_world
    return P_, []
def wallext():
    """A strip of the wall above the shelves, for sections that run on past the room's end."""
    st = globals().get("STEP", 0.9167)
    return [box("wx_wall", EXT, EXT + st, -0.32, BD, BC_H, H + 0.05, GREEN)], []

VARIANTS = [
    ("table", "table_rickety", "Rickety old table", table_rickety),
    ("table", "table_ornate", "Carved pedestal table", table_ornate),
    ("table", "table_ivanna", "Ivanna side table", table_ivanna),
    ("lamp", "lamp_banker", "Banker’s lamp", lamp_banker),
    ("lamp", "lamp_jar", "Ginger-jar lamp", lamp_jar),
    ("mug", "mug_coffee", "Steaming coffee", mug_coffee),
    ("mug", "mug_tea", "Glass of tea", mug_tea),
    ("timer", "hourglass", "Hourglass", hourglass),
] + ([("rug", k, label, rug_fn(src)) for k, label, src in RUGS] if globals().get("RUG_PROPS") or MODE == "thumbs" and VAULT else [])   + ([("seat", "seat_bench", "Window seat", seat_bench), ("seat", "seat_armchair", "Leather armchair", seat_armchair)] if globals().get("SEAT_PROPS") else [])   + ([("ladder", "ladder", "Library ladder", ladder), ("bayext", "bayext", "Another section", bayext)]   # (the long room covers every section:
     if globals().get("TALLCASE") else [])                                                                # wallext isn't needed)
# contact-shadow decal for each piece: (size of the square, height it lies at)
DECAL = {"chair": (1.5, 0.0012), "table": (1.0, 0.0012), "lamp": (0.30, TOP+0.0025), "mug": (0.2, TOP+0.0025), "timer": (0.18, TOP+0.0025),
         "rug": (2.3, 0.0012), "seat": (3.4, 0.0012), "ladder": (1.2, 0.0012), "bayext": (1.4, 0.0012), "wallext": (0.05, -0.5)}
SLOT_AT = {"timer": (*HG_AT, 0.4), "chair": (*CHAIR_AT, CHAIR_YAW), "table": (*TABLE_AT, 0.0), "lamp": (*LAMP_AT, LAMP_YAW), "mug": (*MUG_AT, MUG_YAW),
           "rug": (*RUG_C, 0.0), "seat": (FACE - VAULT_DEEP/2 if VAULT else 0.4, 1.8, 0.0),
           "ladder": (LADDER_X, globals().get("RAIL_Y", BD + 0.055) + 0.42, 0.0),
           "bayext": (BOOK_DX + BW + globals().get("inner", 0.87)/2, BD + 0.35, 0.0), "wallext": (EXT + 0.45, 0.0, 0.0)}

def build(key):
    for slot, k, label, fn in VARIANTS:
        if k == key: return fn()
    raise KeyError(key)

# ---------------------------------------------------------------- preview hook
if MODE in ("preview", "beauty"):
    for key in [k for k in os.environ.get("PROPS", "").split(",") if k]:
        build(key)

# ---------------------------------------------------------------- light on the shelves, for the page's books
# A grey card standing just behind where book spines go, baked in the room's light. The page lights each book
# from this, so the spines catch the same dusk and sun stripes as the walnut around them.
SHELF_LIGHT = dict(x0=BOOK_DX, x1=BOOK_DX + 2.8, z0=0.80, z1=2.50 + globals().get("CASE_DZ", 0.0), y=0.292)   # (brought forward, taller: VAULT)
if MODE == "shelflight":
    PD = os.path.join(OUT, "props"); os.makedirs(PD, exist_ok=True)
    s = SHELF_LIGHT; bm = bmesh.new()
    vs = [bm.verts.new((x, s["y"], z)) for x, z in ((s["x0"], s["z0"]), (s["x1"], s["z0"]), (s["x1"], s["z1"]), (s["x0"], s["z1"]))]
    f = bm.faces.new(vs[::-1] if Vector((0, 1, 0)).dot((vs[1].co - vs[0].co).cross(vs[3].co - vs[0].co)) < 0 else vs)
    uvl = bm.loops.layers.uv.new("bake")
    for l in f.loops: l[uvl].uv = ((l.vert.co.x - s["x0"])/(s["x1"]-s["x0"]), (l.vert.co.z - s["z0"])/(s["z1"]-s["z0"]))
    card = mesh_obj(bm, "shelf_card"); card.data.materials.append(flat("p_card", (0.4, 0.4, 0.4), 1.0))
    img = bpy.data.images.new("shelf_light", 1024, 512, float_buffer=True)
    nt = card.material_slots[0].material.node_tree; n = nt.nodes.new("ShaderNodeTexImage"); n.image = img; nt.nodes.active = n
    bk = sc.render.bake; bk.use_pass_direct = bk.use_pass_indirect = True; bk.use_pass_diffuse = bk.use_pass_emit = True
    bk.use_pass_glossy = False; bk.use_pass_transmission = True
    sc.cycles.samples = SAMPLES
    bpy.ops.object.select_all(action="DESELECT"); card.select_set(True); bpy.context.view_layer.objects.active = card
    bpy.ops.object.bake(type="COMBINED", margin=4, use_clear=True)
    sc.render.image_settings.file_format = "WEBP"; sc.render.image_settings.quality = 88; sc.render.image_settings.color_mode = "RGB"
    retry_save(lambda: img.save_render(os.path.join(PD, "shelf_light.webp"), scene=sc))
    print("baked shelf light", flush=True); sys.exit(0)

# ---------------------------------------------------------------- picker thumbnails (studio-lit, transparent)
if MODE == "thumbs":
    PD = os.path.join(OUT, "props"); os.makedirs(PD, exist_ok=True)
    for o in list(sc.objects): o.hide_render = True
    bg = sc.world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.05, 0.04, 0.035, 1); bg.inputs[1].default_value = 1.0
    sc.view_settings.exposure = float(os.environ.get("TEXPO", 0.0))
    sc.render.film_transparent = True
    sc.render.resolution_x = sc.render.resolution_y = 256; sc.render.resolution_percentage = 100
    sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True
    sc.render.image_settings.file_format = "WEBP"; sc.render.image_settings.color_mode = "RGBA"; sc.render.image_settings.quality = 88
    cd = bpy.data.cameras.new("tcam"); cd.angle = math.radians(26)
    cam = bpy.data.objects.new("tcam", cd); sc.collection.objects.link(cam); sc.camera = cam
    lights = []
    for nm, col in (("key", (1.0, 0.86, 0.70)), ("fill", (0.75, 0.80, 1.0)), ("rim", (1.0, 0.80, 0.60))):
        l = bpy.data.lights.new("t_" + nm, "AREA"); l.color = col
        o = bpy.data.objects.new("t_" + nm, l); sc.collection.objects.link(o); lights.append(o)
    Z = Vector((0, 0, 1))
    only = [k for k in os.environ.get("ONLY_THUMBS", "").split(",") if k]
    for slot, key, label, fn in VARIANTS:
        if only and key not in only: continue
        parts, fx = fn(); objs = parts + fx
        dg = bpy.context.evaluated_depsgraph_get(); pts = []
        for o in objs:
            ev = o.evaluated_get(dg); me = ev.to_mesh(); pts += [o.matrix_world @ v.co for v in me.vertices]; ev.to_mesh_clear()
        lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
        c = (lo + hi)/2; r = (hi - lo).length/2
        d = (c - CAM); d.z *= 1.4; d.normalize()
        dist = r/math.sin(cd.angle/2)*1.02
        cam.location = c - d*dist; cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        right = d.cross(Z).normalized()
        for o, v, k in ((lights[0], -d*0.6 - right*0.7 + Z*0.8, 55), (lights[1], -d*0.8 + right*0.9 + Z*0.15, 14),
                        (lights[2], d*0.9 + right*0.2 + Z*0.6, 40)):
            o.location = c + v.normalized()*r*3.2; o.data.size = r*1.6
            o.rotation_euler = (c - o.location).to_track_quat("-Z", "Y").to_euler()
            o.data.energy = k*(r*3.2)**2; o.hide_render = False
        sc.render.filepath = os.path.join(PD, key + "_thumb.webp")
        bpy.ops.render.render(write_still=True)
        for o in objs: o.hide_render = True
        print("thumb", key, flush=True)
    sys.exit(0)

# ---------------------------------------------------------------- bake everything
if MODE == "props":
    PD = os.path.join(OUT, "props"); os.makedirs(PD, exist_ok=True)
    sun_o, sky_o = bpy.data.objects["sun"], baked["sky"]
    dusks = [o for o in bpy.data.objects if o.name.startswith("dusk")]   # one skylight per window
    bk = sc.render.bake
    bk.margin = 8; bk.use_pass_glossy = False
    sc.render.image_settings.file_format = "WEBP"; sc.render.image_settings.quality = 86
    sc.render.image_settings.color_mode = "RGB"

    def bake_img(o, res, kind="COMBINED", passes=None, samples=None, hi=None):
        img = bpy.data.images.new("bk_%s_%d" % (o.name, res), res, res, float_buffer=True)
        added = []
        for slot in o.material_slots:
            nt = slot.material.node_tree; n = nt.nodes.new("ShaderNodeTexImage"); n.image = img
            for x in nt.nodes: x.select = False
            n.select = True; nt.nodes.active = n; added.append((nt, n))
        if samples: sc.cycles.samples = samples
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        if hi:                                           # light read off the detailed copy (seat_detail)
            hi.hide_render = False; hi.select_set(True)
            bk.use_selected_to_active = True; bk.use_cage = False
            bk.cage_extrusion = float(os.environ.get("HI_EXTRUDE", 0.03)); bk.max_ray_distance = float(os.environ.get("HI_RAY", 0.06))
            RAYS = ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_shadow", "visible_volume_scatter")
            for r in RAYS: setattr(o, r, False)          # the low piece lies over the detailed one: it mustn't shade it
        if kind == "COMBINED":
            bk.use_pass_direct = bk.use_pass_indirect = True; bk.use_pass_diffuse = bk.use_pass_emit = bk.use_pass_transmission = True
            bpy.ops.object.bake(type="COMBINED", margin=8, use_clear=True)
        else:
            bpy.ops.object.bake(type="DIFFUSE", pass_filter=passes, margin=8, use_clear=True)
        if hi:
            hi.hide_render = True; bk.use_selected_to_active = False
            for r in RAYS: setattr(o, r, True)
        for nt, n in added: nt.nodes.remove(n)
        return img

    def lum(img):
        a = np.empty(len(img.pixels), np.float32); img.pixels.foreach_get(a); a = a.reshape(-1, 4)
        return a[:, 0]*0.2126 + a[:, 1]*0.7152 + a[:, 2]*0.0722

    def save_gray(v, res, path):
        im = bpy.data.images.new("g_" + os.path.basename(path), res, res, alpha=False, float_buffer=False)
        im.colorspace_settings.name = "Non-Color"
        rgba = np.ones((res*res, 4), np.float32); rgba[:, 0] = rgba[:, 1] = rgba[:, 2] = np.clip(v, 0, 1)
        im.pixels.foreach_set(rgba.ravel()); im.filepath_raw = path; im.file_format = "WEBP"
        for k in range(6):                      # Windows scanners briefly lock fresh files
            try: im.save(); break
            except RuntimeError:
                if k == 5: raise
                time.sleep(2)

    def sun_ratio(o, res, path, samples=160):
        """Share of the light at each texel that is direct sun (0..1). The page darkens a texel by this much
        when a piece of furniture shadows it from the sun."""
        # both bakes denoised before the division: a ratio of two grainy bakes is grainier still, and the page
        # darkens shadowed fabric by it (that, not the colour bake, was the grain on the pillows and the throw)
        def lit(img):
            if DENOISE: denoise_bake(img)
            return lum(img)
        total = lit(bake_img(o, res, "DIFFUSE", {"DIRECT", "INDIRECT"}, samples))
        sky_o.hide_render = True
        for dl in dusks: dl.hide_render = True
        sun = lit(bake_img(o, res, "DIFFUSE", {"DIRECT"}, samples))
        sky_o.hide_render = False
        for dl in dusks: dl.hide_render = False
        save_gray(np.where(total > 1e-5, sun/np.maximum(total, 1e-5), 0.0), res, path)

    import time
    t0 = time.time()
    for name in ("floor", "walls", "bookcase"):
        sun_ratio(baked[name], 1024, os.path.join(PD, name + "_sun.webp"))
        print(f"sun share for {name} ({time.time()-t0:.0f}s)", flush=True)
    if os.environ.get("RECEIVERS_ONLY"): sys.exit(0)        # room re-baked: only its sun-share maps need redoing

    # build every piece, hidden; each is baked on its own in the room
    PROP_RES = {"chair": 2048, "table": 1024, "lamp": 1024, "mug": 512, "timer": 512, "rug": 1024, "seat": 4096, "ladder": 1024, "bayext": 2048, "wallext": 512}
    built = {}
    WHITE = flat("p_decal", (0.8, 0.8, 0.8), 1.0)
    for slot, key, label, fn in VARIANTS:
        parts, fx = fn()
        o = join("p_" + key, parts)
        for f in fx: apply_all(f)
        fxo = join("fx_" + key, fx) if fx else None
        seat_uv(o) if key == "seat_bench" else smart_uv(o, PROP_RES[slot])
        size, dz = DECAL[slot]; x, y, yaw = SLOT_AT[slot]
        bm = bmesh.new(); h = size/2
        vs = [bm.verts.new((dx*h, dy*h, 0)) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        f = bm.faces.new(vs); uvl = bm.loops.layers.uv.new("bake")
        for l in f.loops: l[uvl].uv = (l.vert.co.x/size + 0.5, l.vert.co.y/size + 0.5)
        d = mesh_obj(bm, "d_" + key); d.data.materials.append(WHITE); d.matrix_world = M_at(x, y, dz, yaw)
        built[key] = (slot, label, o, fxo, d)
        for ob in (o, fxo, d):
            if ob: ob.hide_render = True
    if "lamp_glow" in globals(): lamp_glow()         # the banker's lamp is switched on (beauty.py)
    for c in list(cutters):
        try: bpy.data.objects.remove(c, do_unlink=True)
        except (ReferenceError, RuntimeError): pass

    RES = PROP_RES
    manifest = {"sun": [], "variants": [],
                # where the bookcase and the seat stand (the vaulted room moves them): the page places books by these
                "room": {"book_dx": BOOK_DX, "seat_dx": globals().get("BENCH_DX", 0.0), "seat_d": SD + 0.014,
                         "ledge_y": BD + (0.0 if FLUSH else 0.035),
                         # the shelves books stand on (the ledge first), the bookcase's top, the shelf light's span
                         "shelves": [LEDGE[1]] + list(SHELVES), "top": globals().get("CASE_TOP", 2.92),
                         "light_z": [SHELF_LIGHT["z0"], SHELF_LIGHT["z1"]]}}
    if globals().get("TALLCASE"):
        manifest["room"]["ladder"] = {"x": LADDER_X}
        # more sections: where the first goes (bookcase coordinates + BOOK_DX), a section's step, where the room ends
        manifest["room"]["ext"] = {"x0": BOOK_DX + BW, "step": globals().get("STEP", 0.9167), "max": globals().get("EXTRA_BAYS", 0)}
    sd = bpy.data.objects["sun"].matrix_world.to_3x3() @ Vector((0, 0, -1))
    manifest["sun"] = [sd.x, sd.y, sd.z]
    # with each seat: where the reading stack and the open book lie (the page moves them when the seat changes)
    if SEAT_AT: manifest["room"]["seats"] = {k: {kk: (list(v) if isinstance(v, tuple) else v) for kk, v in d.items()} for k, d in SEAT_AT.items()}
    rest = built["table_rickety"][2]
    for key, (slot, label, o, fxo, d) in built.items():
        o.hide_render = False
        img = bake_img(o, RES[slot], "COMBINED", samples=SAMPLES, hi=BAKE_HI.get(key))
        if DENOISE:                                      # (nook.py denoise_bake: bakes come out grainy)
            alb = bake_img(o, RES[slot], "DIFFUSE", {"COLOR"}, 16, hi=BAKE_HI.get(key))
            denoise_bake(img, alb); bpy.data.images.remove(alb); sc.cycles.samples = SAMPLES
        retry_save(lambda: img.save_render(os.path.join(PD, key + ".webp"), scene=sc))
        bake_mask(o, min(RES[slot], 1024), os.path.join(PD, key + "_spec.webp"))   # what shines (nook.py SHINE)
        sun_ratio(o, 512, os.path.join(PD, key + "_sun.webp"), 128)
        # contact shadow: light reaching the decal with the piece there, over light without it (sun excluded,
        # the page casts sun shadows itself). Lamps and mugs are measured standing on a table.
        sun_o.hide_render = True
        if slot in ("lamp", "mug", "timer"): rest.hide_render = False
        d.hide_render = False
        with_ = lum(bake_img(d, 256, "DIFFUSE", {"DIRECT", "INDIRECT"}, 128))
        o.hide_render = True
        without = lum(bake_img(d, 256, "DIFFUSE", {"DIRECT", "INDIRECT"}, 128))
        d.hide_render = True; rest.hide_render = True; sun_o.hide_render = False
        save_gray(np.where(without > 1e-5, with_/np.maximum(without, 1e-5), 1.0), 256, os.path.join(PD, key + "_ao.webp"))
        manifest["variants"].append({"key": key, "slot": slot, "label": label, "fx": bool(fxo)})
        print(f"baked {key} ({time.time()-t0:.0f}s)", flush=True)

    # ---- export: one GLB with every piece (p_*), its glass (fx_*) and its contact decal (d_*)
    exp = []
    for key, (slot, label, o, fxo, d) in built.items():
        for ob in (o, fxo, d):
            if not ob: continue
            if ob is fxo: ob.data.uv_layers.new(name="bake")
            me = ob.data
            for l in [l for l in me.uv_layers if l.name != "bake"]: me.uv_layers.remove(l)
            me.materials.clear(); exp.append(ob)
    bpy.ops.object.select_all(action="DESELECT")
    for ob in exp: ob.hide_set(False); ob.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(PD, "props.glb"), export_format="GLB", use_selection=True,
                              export_materials="NONE", export_apply=True, export_texcoords=True, export_normals=False,
                              export_yup=True)
    json.dump(manifest, open(os.path.join(PD, "props.json"), "w"), indent=1)
    print(f"exported props ({time.time()-t0:.0f}s)", flush=True)
    sys.exit(0)
