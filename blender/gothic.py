# Lamplit study, carved: the black bookcase re-cut in deep relief after the user's gothic reference.
# Acanthus scrolls and a bead moulding round the arch, a carved cartouche that the brass card pull sits on,
# vines down the pilasters, leaf capitals, rosette feet, pointed finials, brass shelf plates and figured walnut boards.
# Reuses the scene, materials and building blocks of study.py (same lighting, so the pieces match).
# blender -b -P gothic.py -- <outdir> <samples> [only,...]
import math, random
exec(open("study.py", encoding="utf-8").read().split("\nK = 3\n")[0])
random.seed(11)

# ---------------------------------------------------------------- materials
def carved(name, tile=None, period=(60, 60), unit=1.0, grain=(1, 1, 0.08)):
    """Dark, ebonised wood: grain in the flat, black in the hollows, worn brown on the high points of the carving."""
    M = Mat(name, tile, period, stretch=grain)
    g = M.noise(0.8/unit, 8, 0.62, dist=0.9)
    col = M.ramp(g, [(0.3, (0.0095, 0.0068, 0.0050)), (0.72, (0.030, 0.020, 0.0135))])
    ao = M.N.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 1.8*unit; ao.samples = 8
    hollow = M.rng(M.op("SUBTRACT", 1.0, ao.outputs["AO"]), 0.0, 0.55)
    col = M.mix(hollow, col, (0.0012, 0.0009, 0.0007))
    e = M.op("MULTIPLY", M.rng(M.edge(0.32*unit), 0.02, 0.2), M.rng(M.noise(0.28/unit, 10, 0.7), 0.36, 0.62))
    worn = M.ramp(M.noise(0.5/unit, 4), [(0.3, (0.060, 0.042, 0.027)), (0.7, (0.150, 0.100, 0.062))])
    M.set("Base Color", M.mix(M.op("MULTIPLY", e, 0.9), col, worn))
    M.set("Roughness", M.rng(M.noise(0.05/unit, 3), 0.3, 0.7, 0.4, 0.56))
    M.set("Coat Weight", 0.22); M.set("Coat Roughness", 0.28)
    return M.m

def brass_mat(name):
    M = Mat(name)
    M.set("Base Color", M.ramp(M.noise(0.4, 6), [(0.3, (0.34, 0.22, 0.08)), (0.7, (0.64, 0.46, 0.19))]))
    M.set("Metallic", 1.0); M.set("Roughness", M.rng(M.noise(0.2, 4), 0.3, 0.7, 0.26, 0.42))
    return M.m

def walnut_boards(name, PX, PZ, pw, neutral=False):
    """Flat-sawn walnut: growth rings cut at a slight angle make the cathedral figure; each board is different.
    Repeats exactly every PX across and PZ up."""
    M = Mat(name, "xz", (PX, PZ), stretch=(1.0, 1, 0.05))
    N, L, op = M.N, M.L, M.op
    idx = op("FLOOR", op("DIVIDE", M.x, pw))
    def per_board(seed, lo, hi):
        wn = N.new("ShaderNodeTexWhiteNoise"); wn.noise_dimensions = "2D"
        cv = N.new("ShaderNodeCombineXYZ"); L.new(idx, cv.inputs[0]); cv.inputs[1].default_value = seed
        L.new(cv.outputs[0], wn.inputs["Vector"])
        return M.rng(wn.outputs["Value"], 0, 1, lo, hi)
    # the log's axis, relative to this board: a little off centre, wandering in and out of the board as it rises
    cx = op("ADD", op("MULTIPLY", op("ADD", idx, 0.5), pw), per_board(1.3, -9, 9))
    # each board is cut from a log whose axis runs slightly away from the board as it rises, so the rings
    # cross it as nested arches; boards end in a butt joint at a different height on each board
    zz = op("FRACT", op("ADD", op("DIVIDE", M.z, PZ), per_board(2.7, 0, 1)))
    wob = op("ADD", per_board(5.9, 3, 8), op("MULTIPLY", per_board(6.5, 30, 46), zz))
    joint = op("ADD", op("LESS_THAN", zz, 0.0035), op("GREATER_THAN", zz, 0.9965))
    sway = op("MULTIPLY", op("SINE", op("ADD", op("MULTIPLY", M.z, 6.2832*2/PZ), per_board(9.1, 0, 6.283))), per_board(9.7, 1.5, 4.0))
    dx = op("SUBTRACT", op("SUBTRACT", M.x, cx), sway)   # the figure sways from side to side as it rises
    r = op("SQRT", op("ADD", op("MULTIPLY", dx, dx), op("MULTIPLY", wob, wob)))
    r = op("ADD", op("ADD", r, op("MULTIPLY", M.noise(0.02, 2, 0.4), 4.0)), op("MULTIPLY", M.noise(0.12, 2, 0.4), 0.35))
    # rings are unevenly spaced and unevenly dark, as in real growth
    def along_r(scale, seed):
        cv = N.new("ShaderNodeCombineXYZ"); L.new(op("MULTIPLY", r, scale), cv.inputs[0]); L.new(op("ADD", op("MULTIPLY", idx, 7.3), seed), cv.inputs[1])
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.0; nz.inputs["Detail"].default_value = 3
        L.new(cv.outputs[0], nz.inputs["Vector"]); return nz.outputs["Fac"]
    rings = op("FRACT", op("ADD", op("MULTIPLY", r, 0.36), op("MULTIPLY", along_r(0.09, 0.0), 2.2)))
    late = op("MULTIPLY", op("POWER", M.rng(rings, 0.4, 1.0), 1.4), M.rng(along_r(0.4, 3.1), 0.25, 0.75, 0.45, 1.15))                         # latewood: the darker band of each ring
    pores = M.rng(M.noise(1.4, 10, 0.7), 0.42, 0.78)        # fine pores streaked along the grain
    tone = op("ADD", op("MULTIPLY", late, 0.55), op("MULTIPLY", pores, 0.42))
    tone = op("ADD", tone, op("MULTIPLY", per_board(8.8, -0.12, 0.12), 1.0))
    tone = op("ADD", tone, op("MULTIPLY", M.noise(0.05, 3), 0.25))
    tone = op("ADD", tone, op("MULTIPLY", M.rng(M.noise(0.6, 6, 0.6), 0.55, 0.8), 0.35))   # darker mineral streaks
    tone = op("ADD", tone, op("MULTIPLY", joint, 2.0))
    if neutral:
        stops = [(0.15, (0.80, 0.75, 0.68)), (0.55, (0.62, 0.57, 0.50)), (0.95, (0.40, 0.36, 0.31))]
    else:
        stops = [(0.1, (0.160, 0.082, 0.038)), (0.48, (0.074, 0.036, 0.016)), (0.92, (0.024, 0.011, 0.005))]
    M.set("Base Color", M.ramp(tone, stops))
    M.set("Roughness", 0.62)
    return M.m

# ---------------------------------------------------------------- carving tools
def stem(pts, r0, r1, surf, m, sink=0.35):
    """A rounded stem standing proud of a surface, tapering from r0 to r1."""
    cu = bpy.data.curves.new("st", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 1.0; cu.bevel_resolution = 3; cu.use_fill_caps = True
    s = cu.splines.new("POLY"); s.points.add(len(pts) - 1); n = len(pts)
    for i, (p, (x, z)) in enumerate(zip(s.points, pts)):
        r = r0 + (r1 - r0)*i/max(1, n - 1)
        p.co = (x, surf(x, z) - r*(1 - sink), z, 1); p.radius = r
    o = bpy.data.objects.new("st", cu); sc.collection.objects.link(o); o.data.materials.append(m); built.append(o); return o
def leaf(bx, bz, ang, Ln, Wd, surf, relief, m, lobes=3, curl=0.7, bend=0.0, rows=22, cols=10):
    """A carved acanthus leaf: cupped, lobed, a groove down the midrib and a tip that curls toward the viewer."""
    mids = []; x, z = bx, bz
    for i in range(rows + 1):
        a = ang + bend*i/rows; mids.append((x, z, a))
        x += math.cos(a)*Ln/rows; z += math.sin(a)*Ln/rows
    bm = bmesh.new(); grid = []
    for i, (mx, mz, a) in enumerate(mids):
        t = i/rows
        w = Wd*(math.sin(math.pi*min(1.0, t*1.05 + 0.03))**0.7)*(1 + 0.22*math.cos(2*math.pi*lobes*t)) + 0.04
        px, pz = -math.sin(a), math.cos(a)
        row = []
        for j in range(cols + 1):
            s_ = -1 + 2*j/cols
            h = relief*(0.22 + 0.78*(1 - s_*s_)**0.5)*(1 - 0.3*t) + curl*relief*max(0.0, t - 0.62)/0.38
            h -= 0.32*relief*math.exp(-(s_/0.14)**2)*(1 - t)
            vx, vz = mx + px*s_*w, mz + pz*s_*w
            row.append(bm.verts.new((vx, surf(vx, vz) - h, vz)))
        grid.append(row)
    for i in range(rows):
        for j in range(cols): bm.faces.new((grid[i][j], grid[i][j+1], grid[i+1][j+1], grid[i+1][j]))
    return keep(mesh_obj(bm, "leaf"), m, smooth=80)
def spiral(cx, cz, r_out, r_in, turns, a0, cw=1, n=90):
    out = []
    for i in range(n + 1):
        f = i/n; r = r_out*(r_in/r_out)**f; a = a0 + cw*2*math.pi*turns*f
        out.append((cx + r*math.cos(a), cz + r*math.sin(a)))
    return out
def bez(p0, p1, p2, p3, n=40):
    return [tuple((1-t)**3*p0[k] + 3*(1-t)**2*t*p1[k] + 3*(1-t)*t*t*p2[k] + t**3*p3[k] for k in (0, 1)) for t in [i/n for i in range(n + 1)]]
def rosette(cx, cz, r, surf, m, petals=8, relief=None):
    relief = relief or r*0.3
    for k in range(petals):
        a = 2*math.pi*k/petals + 0.2
        leaf(cx + math.cos(a)*r*0.22, cz + math.sin(a)*r*0.22, a, r*0.82, r*0.3, surf, relief, m, lobes=1, curl=0.35)
    ball(cx, surf(cx, cz) - relief*0.6, cz, r*0.26, m, (1, 0.7, 1))
def lathe(prof, m, at=(0, 0, 0), seg=40, rot=0.0):
    bm = bmesh.new(); rings = []
    for r, z in prof:
        rings.append([bm.verts.new((at[0] + r*math.cos(rot + 2*math.pi*k/seg), at[1] + r*math.sin(rot + 2*math.pi*k/seg), at[2] + z)) for k in range(seg)])
    for a, b in zip(rings, rings[1:]):
        for k in range(seg): bm.faces.new((a[k], a[(k+1) % seg], b[(k+1) % seg], b[k]))
    if prof[0][0] > 0: bm.faces.new(rings[0][::-1])
    if prof[-1][0] > 0: bm.faces.new(rings[-1])
    return keep(mesh_obj(bm, "lathe"), m, smooth=50)
def arclen(pts):
    out, d = [0.0], 0.0
    for (a, b), (c, e) in zip(pts, pts[1:]): d += math.hypot(c - a, e - b); out.append(d)
    return out
def beads(pts, every, r, surf, m, lift=0.55):
    L = arclen(pts); nxt = every/2; k = 0
    for (x, z), d in zip(pts, L):
        if d >= nxt: ball(x, surf(x, z) - r*lift, z, r, m, (1, 0.75, 1)); nxt += every

K = 3

# ---------------------------------------------------------------- cornice, carved leaf frieze in the cove (34 tall, 17 overhang)
def cornice_profile():
    p = [(3, 0), (3, 8.6), (3.6, 9)]
    p += [(3.6 + 1.1*math.sin(t), 10.3 - 1.3*math.cos(t)) for t in [i*math.pi/8 for i in range(9)]]
    p += [(10 - 6.4*math.cos(t), 11.6 + 12.4*math.sin(t)) for t in [i*(math.pi/2)/14 for i in range(1, 15)]]
    p += [(10.6, 24), (10.6, 25.6), (12.2, 25.6)]
    p += [(12.2 + 4.1*math.cos(t), 29.7 + 4.1*math.sin(t)) for t in [-math.pi/2 + i*math.pi/10 for i in range(1, 11)]]
    p += [(11, 34), (0, 34)]
    return p
def cove(x, z):
    t = math.asin(max(0.0, min(1.0, (z - 11.6)/12.4)))
    return -(10 - 6.4*math.cos(t)) if z >= 11.6 else -3.6
WX = carved("carved-x60", "x", (60, 60), grain=(0.08, 1, 1))
def cornice():
    molding(cornice_profile(), 0, 400, (WX, None))
    for k in range(-2, 42):
        x = 5 + 10*k
        leaf(x, 12.2, math.pi/2, 10.6, 3.4, cove, 0.9, WX, lobes=2, curl=0.9)
        if k % 2 == 0: ball(x + 5, -10.6, 25.0, 0.7, WX, (1, 0.7, 1))
cornice(); render("cornice-l", -17, 13, 0, 34, K)
cornice(); render("cornice", 13, 73, 0, 34, K)
cornice(); render("cornice-r", 387, 417, 0, 34, K)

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
for name, a, b in (("plinth-l", -10, 20), ("plinth", 20, 80), ("plinth-r", 380, 410)):
    molding(plinth_profile(), 0, 400, (WX, None)); render(name, a, b, 0, 36, K)

# ---------------------------------------------------------------- shelf board front (16 tall)
board = [(0, 0), (1.0, 0), (1.7, 0.7), (1.7, 14.4), (1.45, 15.3), (0.9, 15.85), (0, 16)]
molding(board, -100, 300, (WX, None), miter=(False, False))
stem([(x, 1.6) for x in range(-100, 301, 2)], 0.55, 0.55, lambda x, z: -1.7, WX)   # a carved bead along the lower edge
render("board", 0, 60, 0, 16, K)

# ---------------------------------------------------------------- pilaster: a vine carved down a sunk panel (24 wide, repeats every 60)
WZ = carved("carved-z60", "z", (60, 60), grain=(1, 1, 0.08))
SUNK = lambda x, z: -1.8
def shaft():
    extrude_z([(0, 0), (0, 2.6), (0.6, 3.4), (3.2, 3.4), (3.6, 3.0), (3.9, 2.0), (4.3, 1.8), (19.7, 1.8), (20.1, 2.0), (20.4, 3.0), (20.8, 3.4),
               (23.4, 3.4), (24, 2.6), (24, 0)], -70, 130, WZ)
    vx = lambda z: 12 + 4.0*math.sin(2*math.pi*z/60)
    stem([(vx(z/2), z/2) for z in range(-130, 261)], 1.1, 1.1, SUNK, WZ)
    for k in range(-1, 3):
        z0 = 60*k
        leaf(vx(z0 + 15) - 0.5, z0 + 15, math.radians(118), 9.0, 3.1, SUNK, 1.4, WZ, lobes=2, bend=0.7)
        leaf(vx(z0 + 45) + 0.5, z0 + 45, math.radians(62), 9.0, 3.1, SUNK, 1.4, WZ, lobes=2, bend=-0.7)
        stem(spiral(17.6, z0 + 7.5, 1.7, 0.45, 1.2, math.radians(100), -1), 0.42, 0.3, SUNK, WZ)
        stem(spiral(6.4, z0 + 37.5, 1.7, 0.45, 1.2, math.radians(80), 1), 0.42, 0.3, SUNK, WZ)
        for zz, xx in ((z0 + 2, vx(z0 + 2) + 2.2), (z0 + 32, vx(z0 + 32) - 2.2)): ball(xx, -2.3, zz, 0.75, WZ, (1, 0.8, 1))
shaft(); render("shaft", 0, 24, 0, 60, K)

# ---------------------------------------------------------------- capital: carved acanthus bracket (24 x 22)
W1 = carved("carved-1", grain=(1, 1, 0.08))
box(0, 24, -3.6, 0, 3.0, 19.0, W1, 0.35)
molding([(4.0, 0), (4.6, 0.6), (4.8, 1.5), (4.6, 2.4), (4.0, 3.0), (3.6, 3.0)], 0, 24, (W1, None), miter=(False, False))
box(-0.6, 24.6, -4.8, 0, 19.0, 22.0, W1, 0.4)
FACE = lambda x, z: -3.6
leaf(12, 3.6, math.pi/2, 13.4, 5.6, FACE, 1.7, W1, lobes=3, curl=1.1)
for sx in (1, -1):
    leaf(12 + sx*5.2, 3.8, math.pi/2 + sx*0.32, 10.5, 3.2, FACE, 1.2, W1, lobes=2, curl=0.9, bend=sx*0.25)
    stem(spiral(12 + sx*8.0, 15.6, 2.6, 0.6, 1.3, math.radians(270 if sx > 0 else 270), sx), 0.6, 0.45, FACE, W1)
ghost(box(-10, 34, -19, 0, 22, 40, W1))
render("capital", 0, 24, 0, 22, K)

# ---------------------------------------------------------------- foot of each pilaster: a block with a carved rosette (24 x 30)
box(-0.8, 24.8, -4.6, 0, 0, 4.2, W1, 0.5)
box(0, 24, -3.4, 0, 4.2, 26, W1, 0.35)
box(3.2, 20.8, -3.42, -2.6, 7.4, 22.8, W1, 0.0)
rosette(12, 15.1, 7.2, lambda x, z: -2.6, W1, petals=8, relief=1.3)
box(-0.6, 24.6, -4.2, 0, 26, 30, W1, 0.4)
render("foot", 0, 24, 0, 30, K)

# ---------------------------------------------------------------- finial for the cornice ends (18 x 42)
lathe([(6.6, 0), (6.6, 2.0), (5.6, 2.6), (5.6, 5.0), (6.2, 5.6), (6.2, 6.4), (3.4, 7.2), (2.6, 8.6), (3.6, 9.8), (4.4, 11.0)], W1, (0, 0, 0), seg=4, rot=math.pi/4)
lathe([(4.4, 0), (0.5, 22.5), (0.01, 23.0)], W1, (0, 0, 11.0), seg=4, rot=math.pi/4)
for z, sgn in ((15.0, 1), (15.0, -1), (21.0, 1), (21.0, -1), (27.0, 1), (27.0, -1)):
    hw = 4.4*(1 - (z - 11)/22.5)
    leaf(sgn*hw*0.9, z, math.pi/2 - sgn*0.9, 3.6, 1.2, lambda x, zz: -hw*0.5, 0.7, W1, lobes=1, curl=1.2, bend=sgn*0.9)
lathe([(0.01, 0), (1.6, 0.6), (2.3, 2.0), (1.6, 3.4), (0.01, 4.0)], W1, (0, 0, 33.6), seg=24)
for sgn in (1, -1): leaf(0, 35.4, math.pi/2 + sgn*0.7, 3.4, 1.1, lambda x, z: -1.6, 0.6, W1, lobes=1, curl=1.0)
render("finial", -9, 9, 0, 42, K)

# ---------------------------------------------------------------- brass plate for the middle of each shelf (16 x 12)
BR = brass_mat("brass")
shield = [(-7.6, 10.4), (-3.2, 10.9), (0, 11.8), (3.2, 10.9), (7.6, 10.4), (7.3, 6.4), (5.2, 2.8), (0, 0.4), (-5.2, 2.8), (-7.3, 6.4)]
slab(shield, -1.2, 0, BR, bevel=0.45, bevel_angle=40)
rosette(0, 6.2, 3.4, lambda x, z: -1.2, BR, petals=6, relief=0.6)
for sx in (-1, 1): ball(sx*5.6, -1.3, 8.6, 0.6, BR, (1, 0.5, 1))
render("escutcheon", -8, 8, 0, 12, 4)

# ---------------------------------------------------------------- figured walnut boards (4 boards of 35; repeats 140 across, 480 up)
for neutral, name in ((False, "planks-walnut"), (True, "planks")):
    PL = walnut_boards(name, 140, 480, 35, neutral)
    for k in range(-1, 5): box(k*35 + 0.45, (k + 1)*35 - 0.45, -1.3, 0, -40, 520, PL, 0.55)
    box(-40, 180, 0, 2, -40, 520, plain("gap", (0.012, 0.008, 0.006)))
    render(name, 0, 140, 0, 480, K)

# ---------------------------------------------------------------- the arch (Q = 100 units; full arch spans x 0..200)
KA = 4.6
WA = carved("carved-arch", unit=1.4, grain=(1, 1, 0.1))
PANEL = lambda x, z: -3.0
def opening():
    ear = [(3, 0), (5.6, 0.6), (7.7, 2.2), (9.1, 4.4), (9.8, 6.3), (10, 8)]
    curve = [(100 + 90*math.cos(math.pi - math.pi*i/160), 8 + 80*math.sin(math.pi - math.pi*i/160)) for i in range(1, 160)]
    return ear + curve + [(200 - x, z) for x, z in ear[::-1]]
def ell(th, off):
    px, pz = 100 + 90*math.cos(th), 8 + 80*math.sin(th)
    nx, nz = math.cos(th)/90, math.sin(th)/80; l = math.hypot(nx, nz)
    return px + nx/l*off, pz + nz/l*off
def room_at(th, off0=12.0):
    """Free space beyond the moulding, measured outward from the arch at angle th."""
    t = off0
    while t < 90:
        x, z = ell(th, t + 0.5)
        if x < 2.5 or z > 97.5: break
        t += 0.5
    return t - off0
def archivolt(m, half=None):
    rng = [math.pi - math.pi*i/320 for i in range(1, 320)]
    for off, r in ((4.2, 2.1), (10.6, 0.6)):
        stem([ell(t, off) for t in rng], r, r, PANEL, m, sink=0.45)
    beads([ell(t, 8.0) for t in rng], 3.2, 1.0, PANEL, m)
def spandrel_carving(m, mirror=False):
    fx = (lambda p: (200 - p[0], p[1])) if mirror else (lambda p: p)
    S = lambda pts: [fx(p) for p in pts]
    def L(x, z, ang, *a, **k):
        if mirror: x, ang = 200 - x, math.pi - ang; k["bend"] = -k.get("bend", 0.0)
        return leaf(x, z, ang, *a, **k)
    # the great volute in the widest part of the corner
    th = math.radians(133); free = room_at(th)
    cx, cz = ell(th, 12 + free*0.5); R = min(free*0.5 - 0.3, 16.0)
    vol = spiral(cx, cz, R, R*0.2, 1.35, math.radians(215), -1, 120)
    stem(S(vol), 2.1, 1.2, PANEL, m)
    rosette(*fx((vol[-1][0], vol[-1][1])), R*0.4, PANEL, m, petals=7, relief=1.8)
    for f, sp in ((0.04, 1.0), (0.15, 0.95), (0.26, 0.9), (0.37, 0.8), (0.48, 0.7)):
        i = int(f*120); (x0, z0), (x1, z1) = vol[i], vol[i + 1]
        tx, tz = x1 - x0, z1 - z0; tl = math.hypot(tx, tz); tx, tz = tx/tl, tz/tl
        ang = math.atan2(-tx, tz) if True else 0          # outward from the spiral
        ox, oz = x0 - cx, z0 - cz; ang = math.atan2(oz, ox) + 0.5
        L(x0, z0, ang, R*0.78*sp, R*0.3*sp, PANEL, 2.0*sp, m, lobes=3, curl=1.1, bend=-0.9)
    # a tail down toward the springing, ending in a small curl
    tail_th = math.radians(166); tf = room_at(tail_th)
    ex, ez = ell(tail_th, 12 + tf*0.5)
    sx_, sz_ = vol[0]
    down = bez((sx_, sz_), (sx_ - 4, sz_ - 12), (ex - 2, ez + 10), (ex, ez), 50)
    stem(S(down), 1.9, 1.2, PANEL, m)
    curl = spiral(ex + 3.2, ez, 3.2, 0.7, 1.25, math.pi, 1, 50); stem(S(curl), 1.2, 0.7, PANEL, m)
    for t, side in ((0.12, 1), (0.3, -1), (0.48, 1), (0.66, -1), (0.82, 1)):
        i = int(t*50); (x0, z0), (x1, z1) = down[i], down[i + 1]
        a = math.atan2(z1 - z0, x1 - x0) + side*0.75
        L(x0, z0, a, 8.6, 3.0, PANEL, 1.6, m, lobes=3, curl=1.0, bend=-side*0.55)
    # a tail along the top toward the centre, where the cartouche takes it up
    top_th = math.radians(116); uf = room_at(top_th)
    ux, uz = ell(top_th, 12 + uf*0.55)
    top = bez((cx + R*0.3, cz + R*0.95), (cx + R*1.2, cz + R*1.3), (ux - 10, uz + 1.5), (ux, uz), 50)
    stem(S(top), 1.8, 1.1, PANEL, m)
    curl2 = spiral(ux, uz - 2.4, 2.4, 0.55, 1.15, math.pi/2, -1, 50); stem(S(curl2), 0.8, 0.5, PANEL, m)
    for t, side in ((0.2, 1), (0.42, -1), (0.62, 1), (0.82, -1)):
        i = int(t*50); (x0, z0), (x1, z1) = top[i], top[i + 1]
        a = math.atan2(z1 - z0, x1 - x0) + side*0.85
        L(x0, z0, a, 7.4, 2.6, PANEL, 1.4, m, lobes=3, curl=1.0, bend=-side*0.55)
    # a leaf hanging from each bracket at the springing
    L(5.0, 7.6, -math.pi/2, 7.0, 2.6, PANEL, 1.3, m, lobes=2, curl=1.0)

def arch_scene(shadow):
    o = slab([(0, 100)] + [(0, 0)] + opening() + [(200, 0), (200, 100)], -3, 0, WA, bevel=0.9, bevel_angle=40)
    start = len(built)
    archivolt(WA); spandrel_carving(WA); spandrel_carving(WA, mirror=True)
    if shadow:
        ghost(o)
        for b in built[start:]: ghost(b)
        catcher(-10, 210, -6, 100, 16)
    ghost(box(-24, 0, -6, 0, -20, 120, WA)); ghost(box(200, 224, -6, 0, -20, 120, WA))
    ghost(box(-40, 240, -26, 0, 100, 140, WA))
arch_scene(False); render("arch-l", 0, 100, 0, 100, KA)
arch_scene(False); render("arch-r", 100, 200, 0, 100, KA)
arch_scene(True); render("arch-shade-l", 0, 100, 0, 100, KA)
arch_scene(True); render("arch-shade-r", 100, 200, 0, 100, KA)

# the crown band with its mouldings, for screens wide enough that the two halves part (repeats every 40)
WB = carved("carved-band", "x", (40, 60), unit=1.4, grain=(0.1, 1, 1))
def band(shadow):
    o = slab([(-60, 100), (-60, 88), (260, 88), (260, 100)], -3, 0, WB, bevel=0.9, bevel_angle=40)
    start = len(built)
    for zz, r in ((92.2, 2.1), (98.6, 0.6)): stem([(x, zz) for x in range(-60, 261, 2)], r, r, PANEL, WB, sink=0.45)
    for k in range(-15, 66): ball(k*40/12 + 40/24, -3.55, 96.0, 1.0, WB, (1, 0.75, 1))
    if shadow:
        ghost(o)
        for b in built[start:]: ghost(b)
        catcher(-60, 260, -6, 100, 16)
    ghost(box(-80, 280, -26, 0, 100, 140, WB))
band(False); render("arch-band", 0, 40, 0, 100, KA)
band(True); render("arch-band-shade", 0, 40, 0, 100, KA)

# ---------------------------------------------------------------- the cartouche at the crown that the brass card pull is mounted on
FRONT = lambda x, z: -5.0
def cartouche():
    slab([(77, 99.5)] + [(123, 99.5), (123, 64)] + arc(116, 64, 7, 0, -90, 8)[1:] + [(104, 56.5), (100, 54.5), (96, 56.5)] + arc(84, 64, 7, -90, -180, 8)[1:],
         -5.0, -3.0, WA, bevel=0.7, bevel_angle=40) if False else None
    poly = [(77, 99.5), (123, 99.5), (123, 64)]
    poly += [(116 + 7*math.cos(math.radians(a)), 64 + 7*math.sin(math.radians(a))) for a in range(-10, -91, -16)]
    poly += [(104, 56.6), (100, 54.6), (96, 56.6)]
    poly += [(84 + 7*math.cos(math.radians(a)), 64 + 7*math.sin(math.radians(a))) for a in range(-90, -171, -16)]
    poly += [(77, 64)]
    slab(poly, -5.0, -3.0, WA, bevel=0.7, bevel_angle=40)
    for mirror in (False, True):
        fx = (lambda x: 200 - x) if mirror else (lambda x: x)
        P = lambda pts: [(fx(x), z) for x, z in pts]
        sgn = -1 if mirror else 1
        sc_ = bez((77, 97.5), (69, 99.5), (61, 93), (62.5, 85), 40)
        stem(P(sc_), 2.1, 1.5, FRONT, WA)
        vol = spiral(66.6, 82.4, 4.4, 0.9, 1.25, math.radians(190), 1, 70)
        stem(P(vol), 1.5, 0.8, FRONT, WA)
        ball(fx(vol[-1][0]), -5.6, vol[-1][1], 1.0, WA, (1, 0.7, 1))
        a = math.pi - 0.35 if not mirror else 0.35
        leaf(fx(76.5), 92.5, a, 11.0, 3.4, FRONT, 1.4, WA, lobes=3, curl=1.1, bend=sgn*-0.5)
        a2 = math.radians(235) if not mirror else math.radians(-55)
        leaf(fx(76.0), 70.0, a2, 9.0, 3.0, FRONT, 1.2, WA, lobes=2, curl=1.0, bend=sgn*0.5)
        leaf(fx(86.0), 99.0, math.pi - 0.08 if not mirror else 0.08, 9.5, 2.4, FRONT, 0.9, WA, lobes=2, curl=0.7, bend=sgn*0.2)
    leaf(100, 58.0, -math.pi/2, 15.5, 5.0, FRONT, 1.7, WA, lobes=3, curl=1.2)
    for sgn in (1, -1): leaf(100 + sgn*4.0, 59.0, -math.pi/2 + sgn*0.62, 10.5, 3.4, FRONT, 1.3, WA, lobes=2, curl=1.0, bend=sgn*0.45)
    ball(100, -5.4, 41.0, 1.6, WA, (1, 0.8, 1.2))
    # its shadow falls on the arch round it (the arch itself is drawn separately)
    a = slab([(0, 100)] + [(0, 0)] + opening() + [(200, 0), (200, 100)], -3, 0, WA); a.is_shadow_catcher = True; a.visible_shadow = False
cartouche(); render("cartouche", 56, 144, 34, 100, KA)
