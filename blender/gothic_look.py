# The dark-academia / gothic pass for the nook: dark oak beams across the ceiling, a worn rug, and pillar candles on
# the second window's sill. Executed from beauty.py (so both the beauty render and the bakes get it) when LOOK=gothic.
# nook.py switches the rest with the same flag: moonlight through the windows and the midnight castle outside,
# ebonised wood, a dark ceiling and older floorboards, and (unless ROOM=low) the tall room: a 4.1 m beamed ceiling,
# taller windows with splayed, weathered stone reveals, and plastered, painted walls
# (WALLS=stone for coursed ashlar, WALLS=wood for the panelling; WALL_PAINT=r,g,b for another paint colour).

# ---------------------------------------------------------------- ceiling beams
# heavy oak beams running out from the window wall. Each stops at the face of the crown moulding and rests on a
# corbel, so beam and moulding meet cleanly instead of cutting through each other.
CROWN_FACE = PANEL + 0.12                                    # how far the window wall's crown stands out (nook.py)
BEAM_D, BEAM_W = 0.17, 0.17
for yb in (() if VAULT else (0.95, 2.05, 3.15, 4.25)):   # (none under the vault)
    add("walls", box("beam", CROWN_FACE + 0.002, EXT, yb - BEAM_W/2, yb + BEAM_W/2, H - BEAM_D, H, WX, 0.01))
    # the corbel: a block standing proud of the panelling under the beam end, its foot chamfered back to the wall
    add("walls", box("corbel", PANEL, CROWN_FACE + 0.03, yb - BEAM_W/2 + 0.012, yb + BEAM_W/2 - 0.012, H - BEAM_D - 0.13, H - BEAM_D + 0.002, WY, 0.008))
    add("walls", box("corbel_foot", PANEL, CROWN_FACE - 0.03, yb - BEAM_W/2 + 0.025, yb + BEAM_W/2 - 0.025, H - BEAM_D - 0.21, H - BEAM_D - 0.13, WY, 0.008))

# ---------------------------------------------------------------- the rug
RUG = dict(x0=0.425, x1=2.575, y0=0.735, y1=2.965)   # (1.68 x 1.74 m until 2026-12-01; she had it larger, about the same middle)
def rug_mat():
    """An old Persian: a lobed medallion on a lattice field, a patterned border between guard stripes. Hand-woven
    (the lines wander), abrash (dye lots in bands), and faded and thinned where it's walked on."""
    M = Mat("rug"); r = RUG
    sx, sy = r["x1"] - r["x0"], r["y1"] - r["y0"]
    v0 = M.coords((1/sx, 1/sy, 1), loc=(-r["x0"]/sx, -r["y0"]/sy, 0))
    wob = M.noise(M.coords((1, 1, 1)), 6, 3, 0.5)
    v = M.N.new("ShaderNodeVectorMath"); v.operation = "ADD"; M.L.new(v0, v.inputs[0])
    off = M.N.new("ShaderNodeCombineXYZ"); M.L.new(M.op("MULTIPLY", M.op("SUBTRACT", wob, 0.5), 0.008), off.inputs[0]); M.L.new(M.op("MULTIPLY", M.op("SUBTRACT", wob, 0.5), 0.006), off.inputs[1])
    M.L.new(off.outputs[0], v.inputs[1]); v = v.outputs[0]
    sp = M.N.new("ShaderNodeSeparateXYZ"); M.L.new(v, sp.inputs[0])
    u, w = sp.outputs["X"], sp.outputs["Y"]
    cu, cv = M.op("SUBTRACT", u, 0.5), M.op("MULTIPLY", M.op("SUBTRACT", w, 0.5), sy/sx)      # centred, in rug-width units
    du, dv = M.op("ABSOLUTE", M.op("SUBTRACT", u, 0.5)), M.op("ABSOLUTE", M.op("SUBTRACT", w, 0.5))
    edge = M.op("MINIMUM", M.op("SUBTRACT", 0.5, du), M.op("SUBTRACT", 0.5, dv))
    within = lambda a, b: M.op("MULTIPLY", M.op("GREATER_THAN", edge, a), M.op("LESS_THAN", edge, b))
    RED, RED2, IND, OCH, IVO, BRN = (0.17, 0.030, 0.022), (0.115, 0.020, 0.016), (0.016, 0.020, 0.045), (0.32, 0.18, 0.045), (0.30, 0.23, 0.15), (0.035, 0.016, 0.009)
    # field: a diamond lattice (two crossed sine waves) with small rosettes in the cells
    K = 64.0                                                  # small, dense: from the chair it reads as texture
    s1 = M.op("SINE", M.op("MULTIPLY", M.op("ADD", u, w), K)); s2 = M.op("SINE", M.op("MULTIPLY", M.op("SUBTRACT", u, w), K))
    lat = M.op("LESS_THAN", M.op("ABSOLUTE", M.op("MULTIPLY", s1, s2)), 0.05)
    ros = M.op("GREATER_THAN", M.op("MULTIPLY", s1, s2), 0.9)
    col = M.mix(M.op("MULTIPLY", lat, 0.8), RED, IND)
    col = M.mix(M.op("MULTIPLY", ros, 0.6), col, OCH)
    # the medallion: lobed outline (eight lobes), indigo inside with an ivory ring and a red heart
    rr = M.N.new("ShaderNodeVectorMath"); rr.operation = "LENGTH"
    cvec = M.N.new("ShaderNodeCombineXYZ"); M.L.new(cu, cvec.inputs[0]); M.L.new(M.op("MULTIPLY", cv, 1.25), cvec.inputs[1]); M.L.new(cvec.outputs[0], rr.inputs[0])
    rad = rr.outputs["Value"]
    th = M.op("ARCTAN2", cv, cu)
    lobe = M.op("ADD", 0.205, M.op("MULTIPLY", M.op("COSINE", M.op("MULTIPLY", th, 8.0)), 0.022))
    col = M.mix(M.op("LESS_THAN", rad, lobe), col, IND)
    col = M.mix(M.op("MULTIPLY", M.op("GREATER_THAN", rad, M.op("SUBTRACT", lobe, 0.012)), M.op("LESS_THAN", rad, lobe)), col, OCH)
    col = M.mix(M.op("MULTIPLY", M.op("GREATER_THAN", rad, 0.10), M.op("LESS_THAN", rad, 0.112)), col, IVO)
    heart = M.op("ADD", 0.05, M.op("MULTIPLY", M.op("COSINE", M.op("MULTIPLY", th, 6.0)), 0.015))
    col = M.mix(M.op("LESS_THAN", rad, heart), col, RED2)
    # border: an ivory guard, an indigo main band with a running ochre meander, a red guard, a dark selvedge
    along = M.op("ADD", M.op("MULTIPLY", M.op("GREATER_THAN", du, dv), w), M.op("MULTIPLY", M.op("LESS_THAN", du, dv), u))
    mean = M.op("GREATER_THAN", M.op("SINE", M.op("ADD", M.op("MULTIPLY", along, 150.0), M.op("MULTIPLY", edge, 120.0))), 0.6)
    col = M.mix(within(0.036, 0.118), col, IND)
    col = M.mix(M.op("MULTIPLY", M.op("MULTIPLY", within(0.05, 0.104), mean), 0.65), col, OCH)
    col = M.mix(within(0.118, 0.128), col, IVO)
    col = M.mix(within(0.024, 0.036), col, RED2)
    col = M.mix(M.op("LESS_THAN", edge, 0.024), col, BRN)
    # abrash: the dye lots show as soft bands across the weave
    co = M.coords((1, 1, 1))
    abr = M.noise(M.coords((0.6, 7.0, 1.0)), 3.0, 2, 0.5)
    col = M.mix(M.rng(abr, 0.35, 0.7, 0.0, 0.35), col, (0.035, 0.011, 0.010), "MULTIPLY")
    # wear: faded and thinned in patches and down the path to the seat, the knots showing
    worn = M.op("MAXIMUM", M.rng(M.noise(co, 1.8, 4, 0.6), 0.5, 0.75, 0.0, 0.55), M.rng(M.op("ABSOLUTE", M.op("SUBTRACT", w, 0.45)), 0.2, 0.0, 0.0, 0.25))
    col = M.mix(worn, col, (0.17, 0.095, 0.06))
    pile = M.noise(co, 1100, 3, 0.7)
    col = M.mix(M.rng(pile, 0.3, 0.7, 0.0, 0.35), col, (0.012, 0.008, 0.006))
    hsv = M.N.new("ShaderNodeHueSaturation"); M.L.new(col, hsv.inputs["Color"]); hsv.inputs["Saturation"].default_value = float(EN("RUG_SAT", 1.0)); hsv.inputs["Value"].default_value = float(EN("RUG_VAL", 0.85))
    base_col = hsv.outputs["Color"]
    if SCANNED:                                      # real loop pile: darker in its hollows, and its relief in the bump
        pile_h = scalar(M, rug_pile(M))
        base_col = M.mix(M.rng(pile_h, 0.0, 0.6, 0.5, 0.0), base_col, (0.0, 0.0, 0.0))
        pile = M.op("ADD", M.op("MULTIPLY", pile_h, 1.2), M.op("MULTIPLY", pile, 0.3))
    M.set("Base Color", base_col); M.set("Roughness", 0.96)
    M.b.inputs["Sheen Weight"].default_value = 0.35; M.b.inputs["Sheen Roughness"].default_value = 0.5
    M.bump(M.op("ADD", M.op("MULTIPLY", pile, 1.0), M.op("MULTIPLY", worn, -0.3)), 0.3, 0.0008)
    return M.m
RUG_IMG = os.path.join(HERE, "art", "rug_persian.png")   # painted by rug.py
def rug_mat_painted():
    """The painted Persian (rug.py) laid on the rug, its colours toned to real wool, over the scanned loop pile."""
    M = Mat("rug"); r = RUG
    sx, sy = r["x1"] - r["x0"], r["y1"] - r["y0"]
    v = M.coords((1/sx, 1/sy, 1), loc=(-r["x0"]/sx, -r["y0"]/sy, 0))
    t = M.N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(RUG_IMG, check_existing=True); t.extension = "EXTEND"
    M.L.new(v, t.inputs["Vector"])
    col = tone(M, t.outputs["Color"], float(EN("RUG_VAL", 0.62)), float(EN("RUG_SAT", 0.9))) if SCANNED else t.outputs["Color"]
    co = M.coords((1, 1, 1)); fibre = M.noise(co, 1100, 3, 0.7)
    if SCANNED:
        pile_h = scalar(M, rug_pile(M))
        col = M.mix(M.rng(pile_h, 0.0, 0.6, 0.45, 0.0), col, (0.0, 0.0, 0.0))
        h = M.op("ADD", M.op("MULTIPLY", pile_h, 1.2), M.op("MULTIPLY", fibre, 0.3))
    else: h = fibre
    M.set("Base Color", col); M.set("Roughness", 0.96)
    M.b.inputs["Sheen Weight"].default_value = 0.35; M.b.inputs["Sheen Roughness"].default_value = 0.5
    M.bump(h, 0.3, 0.0008)
    return M.m
# the vaulted room's rug is chosen in the page (props.py makes each one, this painted one among them), so its bake and
# the furniture bake leave it out: the floor is baked bare beneath it. Renders (beauty) still lay this one.
RUG_PROPS = VAULT and MODE in ("bake", "props", "thumbs")
if not RUG_PROPS:
    add("rug", box("rug", RUG["x0"], RUG["x1"], RUG["y0"], RUG["y1"], 0.0, 0.007,
                     rug_mat_painted() if os.path.exists(RUG_IMG) else rug_mat(), 0.003))

# ---------------------------------------------------------------- candles on the second window's sill
def wax_mat():
    M = Mat("wax"); co = M.coords((1, 1, 1))
    M.set("Base Color", M.mix(M.rng(M.noise(co, 60, 4, 0.6), 0.4, 0.7, 0.0, 0.25), (0.78, 0.70, 0.55), (0.62, 0.52, 0.38)))
    M.set("Roughness", 0.45); M.b.inputs["Subsurface Weight"].default_value = 0.35
    M.b.inputs["Subsurface Radius"].default_value = (0.02, 0.012, 0.006)
    return M.m
WAX = wax_mat()
FLAME = emit("flame", (1.0, 0.62, 0.26), float(EN("FLAME_E", 60)))
IRON = Mat("iron"); IRON.set("Base Color", (0.02, 0.018, 0.016)); IRON.set("Metallic", 0.8); IRON.set("Roughness", 0.55); IRON = IRON.m
def candle(x, y, z, r, h, burnt=0.0):
    cyl("candle_plate", x, y, z, z + 0.006, r + 0.018, r + 0.016, IRON, 32)                  # an iron drip tray
    cyl("candle", x, y, z + 0.006, z + 0.006 + h, r, r*0.97, WAX, 32)
    top = z + 0.006 + h
    cyl("candle_well", x, y, top - 0.006 - burnt, top + 0.0005, r*0.75, r*0.85, WAX, 24)       # the melted cup at the top
    cyl("wick", x, y, top - 0.004, top + 0.008, 0.0008, 0.0006, IRON, 8)
    k = bmesh.new(); bmesh.ops.create_uvsphere(k, u_segments=12, v_segments=8, radius=0.006)
    for vv in k.verts: vv.co = Vector((x + vv.co.x*0.75, y + vv.co.y*0.75, top + 0.016 + vv.co.z*2.0))
    f = mesh_obj(k, "flame"); f.data.materials.append(FLAME); add("decor", f)
    point("candle_light", (x, y, top + 0.02), float(EN("CANDLE_W", 2.2)), (1.0, 0.58, 0.24), 0.008)
SX = CANDLE_X if VAULT else -0.07                                                   # in the window reveal, between the glass and the room
# under the vault they stand on the raised stone sill in the window's third light, clear of its shafts
_cy = CANDLE_Y if VAULT else (2.78, 2.93, 3.36)
for y, (r, h) in zip(_cy, ((0.030, 0.17), (0.026, 0.115), (0.028, 0.14))):
    candle(SX, y, STOOL_TOP if VAULT else SILL, r, h)

# a tall brass candlestick on the side table, behind the cup. Taken off the table on 2026-11-27 (her call): candlestick,
# flame and its light are gone from the bake. TABLE_STICK=1 brings all three back.
BRASS = Mat("candle_brass"); BRASS.set("Base Color", (0.55, 0.38, 0.14)); BRASS.set("Metallic", 1.0); BRASS.set("Roughness", 0.3); BRASS = BRASS.m
TX, TY, TT = 0.78, 0.80, 0.665
if EN("TABLE_STICK", "0") == "1":
    cyl("stick_base", TX, TY, TT, TT + 0.010, 0.040, 0.036, BRASS, 40)
    cyl("stick_dome", TX, TY, TT + 0.010, TT + 0.026, 0.034, 0.012, BRASS, 40)
    cyl("stick_stem", TX, TY, TT + 0.026, TT + 0.130, 0.008, 0.007, BRASS, 24)
    cyl("stick_knop", TX, TY, TT + 0.070, TT + 0.086, 0.014, 0.014, BRASS, 24)
    cyl("stick_cup", TX, TY, TT + 0.130, TT + 0.142, 0.022, 0.016, BRASS, 32)
    cyl("taper", TX, TY, TT + 0.140, TT + 0.270, 0.0105, 0.0095, WAX, 24)
    cyl("wick", TX, TY, TT + 0.268, TT + 0.278, 0.0007, 0.0005, IRON, 8)
    _k = bmesh.new(); bmesh.ops.create_uvsphere(_k, u_segments=12, v_segments=8, radius=0.0055)
    for _v in _k.verts: _v.co = Vector((TX + _v.co.x*0.75, TY + _v.co.y*0.75, TT + 0.286 + _v.co.z*2.0))
    _f = mesh_obj(_k, "flame"); _f.data.materials.append(FLAME); add("decor", _f)
    point("candle_light", (TX, TY, TT + 0.29), float(EN("CANDLE_W", 2.2))*float(EN("TABLE_CANDLE", 2.2)), (1.0, 0.58, 0.24), 0.008)   # the nearest flame: its warmth reaches the rug

# the cool window lights fall as moonlight does, down onto the seat and floor, not spread up across the ceiling
for _o in bpy.data.objects:
    if _o.type == "LIGHT" and _o.name.startswith("dusk"): _o.data.spread = math.radians(float(EN("MOON_SPREAD", 55)))

# ---------------------------------------------------------------- the windows in stone
# The tracery, its frame, the reveal through the wall, the surround and the sill are dressed limestone: pale and
# matt against the dark panelling, a little sooted and dirtier in the recesses, edges softened by wear.
# (WINDOW=wood keeps them walnut.)
STONE_PARTS = ("sash", "casing", "lining", "stool", "apron", "mullion", "lancet_head", "quatrefoil")
def stone_joints(M):
    """Blocks of the surround and reveal: courses up the jambs, voussoirs fanning round the arch from the spring line.
    Returns (joint mask 0..1, a shade for each block 0.86..1.12). Positions are world (y, z) on the window wall."""
    tc = M.N.new("ShaderNodeTexCoord"); sp = M.N.new("ShaderNodeSeparateXYZ"); M.L.new(tc.outputs["Object"], sp.inputs[0])
    y, z = sp.outputs["Y"], sp.outputs["Z"]
    mid = (WINDOWS[0][1] + WINDOWS[1][0])/2
    yc0, yc1 = sum(WINDOWS[0])/2, sum(WINDOWS[1])/2
    second = M.op("GREATER_THAN", y, mid)
    yc = M.op("ADD", yc0, M.op("MULTIPLY", second, yc1 - yc0))
    dy = M.op("ABSOLUTE", M.op("SUBTRACT", y, yc)); dz = M.op("SUBTRACT", z, SPRING)
    above = M.op("GREATER_THAN", dz, 0.0)
    C = 0.33                                                   # jamb courses
    course = M.op("DIVIDE", M.op("SUBTRACT", z, SILL), C)
    fj = M.op("FRACT", course)
    dist_j = M.op("MULTIPLY", M.op("MINIMUM", fj, M.op("SUBTRACT", 1.0, fj)), C)
    STEP = 15.0                                                # voussoirs every 15 degrees
    ang = M.op("MULTIPLY", M.op("ARCTAN2", dz, dy), 180.0/math.pi)
    a = M.op("DIVIDE", ang, STEP); fa = M.op("FRACT", a)
    r = M.op("SQRT", M.op("ADD", M.op("MULTIPLY", dy, dy), M.op("MULTIPLY", dz, dz)))
    dist_a = M.op("MULTIPLY", M.op("MULTIPLY", M.op("MINIMUM", fa, M.op("SUBTRACT", 1.0, fa)), math.radians(STEP)), r)
    side = M.op("GREATER_THAN", M.op("SUBTRACT", y, yc), 0.0)
    dist = M.op("ADD", M.op("MULTIPLY", above, dist_a), M.op("MULTIPLY", M.op("SUBTRACT", 1.0, above), dist_j))
    ids = M.op("ADD", M.op("MULTIPLY", above, M.op("ADD", M.op("FLOOR", a), M.op("ADD", M.op("MULTIPLY", side, 10.0), 20.0))),
               M.op("MULTIPLY", M.op("SUBTRACT", 1.0, above), M.op("FLOOR", course)))
    ids = M.op("ADD", ids, M.op("MULTIPLY", second, 50.0))
    if TALL:   # the deep reveal's jambs: each course is two or three stones deep, the joints along the depth staggered
        nn = M.N.new("ShaderNodeSeparateXYZ"); M.L.new(tc.outputs["Normal"], nn.inputs[0])
        jamb = M.op("MULTIPLY", M.op("GREATER_THAN", M.op("ABSOLUTE", nn.outputs["Y"]), 0.5), M.op("SUBTRACT", 1.0, above))
        jamb = M.op("MULTIPLY", jamb, M.op("LESS_THAN", sp.outputs["X"], FACE - 0.01))
        D = 0.27
        xs = M.op("ADD", M.op("DIVIDE", sp.outputs["X"], D), M.op("MULTIPLY", M.op("FRACT", M.op("MULTIPLY", M.op("FLOOR", course), 0.5)), 1.0))
        fx = M.op("FRACT", M.op("ADD", xs, 0.37))
        dist_x = M.op("MULTIPLY", M.op("MINIMUM", fx, M.op("SUBTRACT", 1.0, fx)), D)
        dist = M.op("MINIMUM", dist, M.op("ADD", dist_x, M.op("MULTIPLY", M.op("SUBTRACT", 1.0, jamb), 10.0)))
        ids = M.op("ADD", ids, M.op("MULTIPLY", jamb, M.op("MULTIPLY", M.op("FLOOR", M.op("ADD", xs, 0.37)), 3.0)))
    if TALL:   # old joints: wider, their width wandering, as the mortar has crumbled back
        dist = M.op("ADD", dist, M.op("MULTIPLY", M.op("SUBTRACT", M.noise(M.coords((1, 1, 1)), 14, 3, 0.5), 0.5), 0.004))
    joint = M.rng(dist, 0.0022, 0.0058, 1.0, 0.0) if TALL else M.rng(dist, 0.0018, 0.0038, 1.0, 0.0)
    wn = M.N.new("ShaderNodeTexWhiteNoise"); wn.noise_dimensions = "1D"; M.L.new(ids, wn.inputs["W"])
    shade = M.rng(wn.outputs["Value"], 0.0, 1.0, *((0.7, 1.18) if TALL else (0.86, 1.12)))
    return joint, shade, dist

def stone_mat(name="limestone", joints=False, fine=False):
    """fine: the moulded surround, whose fillets are a few millimetres wide: small edge rounding, little chipping."""
    M = Mat(name)
    if SCANNED:
        t = triplanar(M, "worn_rock_natural_01", 0.75 if TALL else 1.2, "z", "u")
        col = tone(M, t["diff"], float(EN("STONE_VAL", 0.30 if TALL else 0.34)), float(EN("STONE_SAT", 0.8 if TALL else 0.55)), 0.5)
        rough = M.rng(scalar(M, t["rough"]), 0.0, 1.0, 0.72, 0.95)
        height = scalar(M, t["disp"])
    else:
        co = M.coords((1, 1, 1))
        n1 = M.noise(co, 18, 8, 0.6); n2 = M.noise(co, 140, 4, 0.6)
        col = M.ramp(n1, [(0.3, (0.30, 0.26, 0.20)), (0.7, (0.42, 0.37, 0.29))])
        col = M.mix(M.rng(n2, 0.45, 0.7, 0.0, 0.25), col, (0.22, 0.19, 0.15))
        rough = 0.85; height = M.op("ADD", n1, M.op("MULTIPLY", n2, 0.4))
    jm = None
    if joints:                                       # each block its own shade, fine mortar joints between them
        jm, shade, jd = stone_joints(M)
        hv = M.N.new("ShaderNodeHueSaturation"); M.L.new(col, hv.inputs["Color"]); M.L.new(shade, hv.inputs["Value"]); col = hv.outputs["Color"]
        if TALL:   # each block's face worn round into its joints, dirt gathered along them
            height = M.op("ADD", height, M.op("MULTIPLY", M.op("POWER", M.rng(jd, 0.0, 0.02, 0.0, 1.0), 0.5), 1.4))
            col = M.mix(M.rng(jd, 0.0, 0.025, 0.55, 0.0), col, (0.05, 0.045, 0.038))
        col = M.mix(M.op("MULTIPLY", jm, 0.75), col, (0.05, 0.045, 0.04))
        height = M.op("SUBTRACT", height, M.op("MULTIPLY", jm, 0.6))
    # grime: soot and dust settle where the stone turns inward (ambient occlusion over a few centimetres)
    ao = M.N.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.04; ao.samples = 8
    col = M.mix(M.rng(ao.outputs["AO"], 0.3, 0.95, 0.55, 0.0), col, (0.07, 0.06, 0.05))
    streak = M.rng(M.noise(M.coords((4, 4, 0.5)), 3.0, 4, 0.6), 0.5, 0.75, 0.0, 0.25)   # faint weathering streaks
    col = M.mix(streak, col, (0.16, 0.14, 0.11))
    if TALL:   # old and worn: arrises rounded and chipped, soft beds pitted, damp runs, the last of an old limewash
        WEAR = float(EN("STONE_WEAR", 1.0)); co = M.coords((1, 1, 1))
        gn = M.N.new("ShaderNodeNewGeometry")
        bv0 = M.N.new("ShaderNodeBevel"); bv0.inputs["Radius"].default_value = 0.004 if fine else 0.014; bv0.samples = 8
        dp = M.N.new("ShaderNodeVectorMath"); dp.operation = "DOT_PRODUCT"
        M.L.new(bv0.outputs["Normal"], dp.inputs[0]); M.L.new(gn.outputs["Normal"], dp.inputs[1])
        edge = M.rng(dp.outputs["Value"], 0.995, 0.93, 0.0, 1.0)            # 1 on a worn arris, 0 on the flat
        chips = M.op("MULTIPLY", edge, M.rng(M.noise(co, 9, 5, 0.65), *((0.5, 0.6) if fine else (0.36, 0.5)), 0.0, 1.0))
        col = M.mix(M.op("MULTIPLY", chips, 0.6*WEAR), col, (0.09, 0.08, 0.066))       # broken out, dark in its hollow
        height = M.op("SUBTRACT", height, M.op("MULTIPLY", chips, 2.2*WEAR))
        mott = M.rng(M.noise(co, 1.6, 5, 0.6), 0.3, 0.7, 0.66, 1.12)                    # the stone's own clouding
        hv2 = M.N.new("ShaderNodeHueSaturation"); M.L.new(col, hv2.inputs["Color"]); M.L.new(mott, hv2.inputs["Value"]); col = hv2.outputs["Color"]
        pits = M.rng(M.noise(co, 70, 3, 0.7), 0.6, 0.74, 0.0, 1.0)                    # soft beds weathered out
        col = M.mix(M.op("MULTIPLY", pits, 0.6*WEAR), col, (0.045, 0.04, 0.035))
        height = M.op("SUBTRACT", height, M.op("MULTIPLY", pits, 0.8*WEAR))
        run = M.rng(M.noise(M.coords((9, 9, 0.25)), 2.5, 5, 0.6), 0.42, 0.66, 0.0, 0.75*WEAR)   # damp running down
        col = M.mix(run, col, (0.07, 0.064, 0.05))
        sx_ = M.N.new("ShaderNodeSeparateXYZ"); M.L.new(M.coords((1, 1, 1)), sx_.inputs[0])
        damp = M.op("MULTIPLY", M.rng(sx_.outputs["X"], SX1, SX1 + 0.24, 1.0, 0.0), M.rng(M.noise(co, 2.4, 5, 0.6), 0.3, 0.65, 0.25, 0.8))
        col = M.mix(M.op("MULTIPLY", damp, WEAR), col, (0.045, 0.052, 0.042))         # condensation off the glass: greyed, greenish
        sz_ = M.N.new("ShaderNodeSeparateXYZ"); M.L.new(M.coords((1, 1, 1)), sz_.inputs[0])
        low = M.op("MULTIPLY", M.rng(sz_.outputs["Z"], SILL, SILL + 0.9, 0.45, 0.0), M.rng(M.noise(co, 3.5, 5, 0.6), 0.3, 0.7, 0.4, 1.0))
        col = M.mix(M.op("MULTIPLY", low, WEAR), col, (0.075, 0.066, 0.052))         # handled and dusty low in the reveal
        tint = M.N.new("ShaderNodeMix"); tint.data_type = "RGBA"; tint.blend_type = "MULTIPLY"; tint.inputs[0].default_value = 1.0
        M.L.new(col, tint.inputs[6]); tint.inputs[7].default_value = (1.0, 0.93, 0.8, 1); col = tint.outputs[2]   # aged warm, not grey
        lime = M.op("MULTIPLY", M.rng(M.noise(co, 3.2, 6, 0.65), 0.62, 0.72, 0.0, 0.3*WEAR), M.rng(M.noise(co, 30, 3, 0.6), 0.35, 0.6, 0.3, 1.0))
        col = M.mix(lime, col, (0.46, 0.44, 0.39))                       # patches of old limewash, mostly worn away
        nz = M.N.new("ShaderNodeSeparateXYZ"); M.L.new(gn.outputs["Normal"], nz.inputs[0])
        rough = M.op("SUBTRACT", rough, M.op("MULTIPLY", M.rng(nz.outputs["Z"], 0.8, 0.97, 0.0, 1.0), 0.2))   # the sill, polished by hands
        # the stone's grain (faint bedding lines) and a few fine cracks
        grain = M.rng(M.noise(M.coords((1.0, 1.0, 14.0)), 6.0, 4, 0.6), 0.35, 0.65, 0.0, 0.18)
        col = M.mix(grain, col, (0.13, 0.12, 0.10))
        vc = M.N.new("ShaderNodeTexVoronoi"); vc.feature = "DISTANCE_TO_EDGE"; vc.inputs["Scale"].default_value = 3.0
        wv = M.N.new("ShaderNodeVectorMath"); wv.operation = "ADD"; M.L.new(co, wv.inputs[0])
        nw = M.N.new("ShaderNodeTexNoise"); nw.inputs["Scale"].default_value = 9; nw.inputs["Detail"].default_value = 5; M.L.new(co, nw.inputs["Vector"])
        sw = M.N.new("ShaderNodeVectorMath"); sw.operation = "SCALE"; sw.inputs["Scale"].default_value = 0.05; M.L.new(nw.outputs["Color"], sw.inputs[0])
        M.L.new(sw.outputs["Vector"], wv.inputs[1]); M.L.new(wv.outputs["Vector"], vc.inputs["Vector"])
        crack = M.op("MULTIPLY", M.rng(vc.outputs["Distance"], 0.0, 0.0025, 1.0, 0.0), M.rng(M.noise(co, 1.1, 3, 0.5), 0.62, 0.7, 0.0, 1.0))
        col = M.mix(M.op("MULTIPLY", crack, 0.8), col, (0.03, 0.027, 0.023))
        height = M.op("SUBTRACT", height, M.op("MULTIPLY", crack, 0.8))
    M.set("Base Color", col); M.set("Roughness", rough)
    bump = M.N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.85 if TALL else 0.4; bump.inputs["Distance"].default_value = 0.004 if TALL else 0.002
    M.L.new(height, bump.inputs["Height"])
    bv = M.N.new("ShaderNodeBevel"); bv.inputs["Radius"].default_value = 0.0015 if fine else (0.009 if TALL else 0.004); bv.samples = 6
    M.L.new(bv.outputs["Normal"], bump.inputs["Normal"]); M.L.new(bump.outputs["Normal"], M.b.inputs["Normal"])
    return M.m
JOINTED = ("casing", "lining", "stool", "apron")             # built of blocks; the tracery is carved in one piece
TRACERY = ("sash", "mullion", "lancet_head", "quatrefoil")
if EN("WINDOW", "stone") == "stone":
    STONE, STONE_J = stone_mat("limestone"), stone_mat("limestone_dressed", joints=True)
    STONE_M = stone_mat("limestone_moulded", fine=True) if TALL else STONE                  # the moulded tracery
    for o in bpy.data.objects:
        base = o.name.split(".")[0]
        if o.type != "MESH" or base not in STONE_PARTS: continue
        for sl in o.material_slots:
            if sl.material and sl.material.name.startswith("walnut"):
                sl.material = STONE_J if base in JOINTED else STONE_M if base in TRACERY else STONE

# ---------------------------------------------------------------- solid stone walls (WALLS=wood keeps the panelling)
# Coursed ashlar: courses the height of the window's jamb stones (so they line up with it), blocks of about 58 cm laid
# in running bond. Every block takes its own patch of the limestone scan and its own shade, its face rounds off into
# a recessed lime-mortar joint, its edges are chipped here and there, and soot gathers towards the ceiling.
# The bookcase, the window seat and the oak beams stay wood.
def ashlar_mat(name="ashlar"):
    M = Mat(name); N, L = M.N, M.L
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0])
    nn = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Normal"], nn.inputs[0])
    x, y, z = sp.outputs["X"], sp.outputs["Y"], sp.outputs["Z"]
    onR = M.op("GREATER_THAN", M.op("ABSOLUTE", nn.outputs["X"]), M.op("ABSOLUTE", nn.outputs["Y"]))   # the window wall
    u = M.op("ADD", M.op("MULTIPLY", onR, y), M.op("MULTIPLY", M.op("SUBTRACT", 1.0, onR), x))
    CH, BL = 0.33, float(EN("BLOCK_L", 0.58))
    course = M.op("DIVIDE", M.op("SUBTRACT", z, SILL), CH); c = M.op("FLOOR", course); fv = M.op("FRACT", course)
    wc = N.new("ShaderNodeTexWhiteNoise"); wc.noise_dimensions = "1D"; L.new(c, wc.inputs["W"])
    shift = M.op("ADD", M.op("MULTIPLY", M.op("FRACT", M.op("MULTIPLY", c, 0.5)), 1.0), M.op("MULTIPLY", wc.outputs["Value"], 0.35))
    bu = M.op("ADD", M.op("DIVIDE", u, BL), shift); b = M.op("FLOOR", bu); fu = M.op("FRACT", bu)
    du = M.op("MULTIPLY", M.op("MINIMUM", fu, M.op("SUBTRACT", 1.0, fu)), BL)
    dv = M.op("MULTIPLY", M.op("MINIMUM", fv, M.op("SUBTRACT", 1.0, fv)), CH)
    dist = M.op("MINIMUM", du, dv)
    bid = M.op("ADD", M.op("ADD", M.op("MULTIPLY", c, 131.0), b), M.op("MULTIPLY", onR, 7919.0))
    wb = N.new("ShaderNodeTexWhiteNoise"); wb.noise_dimensions = "1D"; L.new(bid, wb.inputs["W"])
    rnd = N.new("ShaderNodeSeparateColor"); L.new(wb.outputs["Color"], rnd.inputs[0])
    r1, r2, r3 = rnd.outputs[0], rnd.outputs[1], rnd.outputs[2]
    co = M.coords((1, 1, 1))
    if SCANNED:                                       # each block its own patch of the stone
        S = 1.1
        uv = N.new("ShaderNodeCombineXYZ")
        L.new(M.op("ADD", M.op("DIVIDE", u, S), M.op("MULTIPLY", r1, 7.0)), uv.inputs[0])
        L.new(M.op("ADD", M.op("DIVIDE", z, S), M.op("MULTIPLY", r2, 7.0)), uv.inputs[1])
        tex = {}
        for k in ("diff", "rough", "disp"):
            t = N.new("ShaderNodeTexImage"); t.image = ph_image("worn_rock_natural_01", k); L.new(uv.outputs[0], t.inputs["Vector"]); tex[k] = t.outputs["Color"]
        col = tone(M, tex["diff"], float(EN("WALL_STONE_VAL", 0.15)), float(EN("WALL_STONE_SAT", 0.4)), 0.5)
        rough = M.rng(scalar(M, tex["rough"]), 0.0, 1.0, 0.8, 0.97); disp = scalar(M, tex["disp"])
    else:
        n1 = M.noise(co, 14, 8, 0.6)
        col = M.ramp(n1, [(0.3, (0.17, 0.15, 0.12)), (0.7, (0.25, 0.22, 0.18))]); rough = 0.9; disp = n1
    hv = N.new("ShaderNodeHueSaturation"); L.new(col, hv.inputs["Color"]); L.new(M.rng(r3, 0.0, 1.0, 0.78, 1.16), hv.inputs["Value"])
    L.new(M.rng(r1, 0.0, 1.0, 0.485, 0.515), hv.inputs["Hue"]); col = hv.outputs["Color"]
    # the face: rounded off into the joint, chipped at some arrises
    chip = M.op("MULTIPLY", M.rng(M.noise(co, 22, 4, 0.6), 0.6, 0.72, 0.0, 1.0), M.rng(dist, 0.0, 0.025, 1.0, 0.0))
    face = M.op("SUBTRACT", M.op("POWER", M.rng(dist, 0.0, 0.03, 0.0, 1.0), 0.5), M.op("MULTIPLY", chip, 0.7))
    joint = M.rng(dist, 0.0028, 0.006, 1.0, 0.0)
    col = M.mix(M.op("MULTIPLY", chip, 0.35), col, (0.06, 0.055, 0.05))
    col = M.mix(joint, col, (0.085, 0.078, 0.066))                     # lime mortar, recessed and dusty
    soot = M.rng(z, H - 1.1, H, 0.0, 0.45)                             # candle soot towards the ceiling
    col = M.mix(soot, col, (0.03, 0.026, 0.022))
    ao = N.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.12; ao.samples = 8
    col = M.mix(M.rng(ao.outputs["AO"], 0.35, 0.95, 0.5, 0.0), col, (0.03, 0.027, 0.023))
    M.set("Base Color", col); M.set("Roughness", rough)
    height = M.op("ADD", M.op("MULTIPLY", face, 0.8), M.op("MULTIPLY", disp, 0.35))
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.7; bump.inputs["Distance"].default_value = 0.006
    L.new(height, bump.inputs["Height"]); L.new(bump.outputs["Normal"], M.b.inputs["Normal"])
    return M.m

# ---------------------------------------------------------------- plastered and painted walls (the tall room's default)
# Lime plaster laid by hand over thick masonry, then painted: the trowel's relief and the wall's slow undulations show
# through a flat, chalky paint that was brushed out unevenly; a few hairline cracks; dirtier low down and in the
# corners, sooted towards the ceiling and in a plume above the sconce. WALL_PAINT sets the colour (linear RGB).
def painted_plaster(name="painted_plaster"):
    M = Mat(name); N, L = M.N, M.L
    paint = tuple(float(c) for c in EN("WALL_PAINT", "0.12,0.095,0.066").split(","))
    co = M.coords((1, 1, 1))
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0])
    nn = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Normal"], nn.inputs[0])
    y, z = sp.outputs["Y"], sp.outputs["Z"]
    if SCANNED:
        t = triplanar(M, "plastered_wall_04", 1.4, "x", "u", jitter=False)
        lum = N.new("ShaderNodeRGBToBW"); L.new(t["diff"], lum.inputs[0])
        relief = M.op("POWER", M.op("DIVIDE", lum.outputs[0], 0.545), 0.7)        # the scan's light and shade, softened
        rough = M.rng(scalar(M, t["rough"]), 0.0, 1.0, 0.84, 0.96); disp = scalar(M, t["disp"])
    else:
        n = M.noise(co, 22, 6, 0.6); relief = M.rng(n, 0.3, 0.7, 0.88, 1.1); rough = 0.92; disp = n
    # limewash: broad clouds where the brush laid it thicker or thinner, a slight shift of hue between them
    cloud = M.noise(co, 0.9, 6, 0.6, 0.3)
    col = M.mix(M.rng(M.noise(co, 2.1, 4, 0.55), 0.3, 0.7, 0.0, 1.0), paint, (paint[0]*0.92, paint[1]*0.97, paint[2]*0.98))
    v = M.op("MULTIPLY", M.op("MULTIPLY", M.rng(cloud, 0.3, 0.7, 0.86, 1.13), M.rng(M.noise(co, 6, 3, 0.5), 0.3, 0.7, 0.95, 1.05)), relief)
    k = N.new("ShaderNodeVectorMath"); k.operation = "SCALE"; L.new(col, k.inputs[0]); L.new(v, k.inputs["Scale"]); col = k.outputs["Vector"]
    # hairline cracks, here and there
    vor = N.new("ShaderNodeTexVoronoi"); vor.feature = "DISTANCE_TO_EDGE"; vor.inputs["Scale"].default_value = 2.2
    wob = N.new("ShaderNodeVectorMath"); wob.operation = "ADD"; L.new(co, wob.inputs[0])
    nc = N.new("ShaderNodeTexNoise"); nc.inputs["Scale"].default_value = 7; nc.inputs["Detail"].default_value = 4; L.new(co, nc.inputs["Vector"])
    sc_ = N.new("ShaderNodeVectorMath"); sc_.operation = "SCALE"; sc_.inputs["Scale"].default_value = 0.06; L.new(nc.outputs["Color"], sc_.inputs[0])
    L.new(sc_.outputs["Vector"], wob.inputs[1]); L.new(wob.outputs["Vector"], vor.inputs["Vector"])
    crack = M.op("MULTIPLY", M.rng(vor.outputs["Distance"], 0.0, 0.006, 1.0, 0.0), M.rng(M.noise(co, 1.3, 3, 0.5), 0.6, 0.68, 0.0, 1.0))
    col = M.mix(M.op("MULTIPLY", crack, 0.7), col, (0.025, 0.02, 0.016))
    # dirt: low down where feet and furniture brush it, in the corners, soot towards the ceiling and above the sconce
    col = M.mix(M.op("MULTIPLY", M.rng(z, 0.0, 0.45, 1.0, 0.0), M.rng(M.noise(co, 3, 4, 0.6), 0.35, 0.7, 0.15, 0.5)), col, (0.03, 0.025, 0.02))
    ao = N.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.3; ao.samples = 8
    col = M.mix(M.rng(ao.outputs["AO"], 0.35, 0.95, 0.5, 0.0), col, (0.025, 0.021, 0.017))
    col = M.mix(M.rng(z, H - 1.6, H, 0.0, 0.4), col, (0.026, 0.022, 0.019))
    onR = M.op("GREATER_THAN", M.op("ABSOLUTE", nn.outputs["X"]), M.op("ABSOLUTE", nn.outputs["Y"]))
    plume = M.op("MULTIPLY", M.op("MULTIPLY", M.rng(M.op("ABSOLUTE", M.op("SUBTRACT", y, DY)), 0.02, 0.2, 1.0, 0.0), onR),
                 M.op("MULTIPLY", M.rng(z, SZ + 0.08, SZ + 0.3, 0.0, 1.0), M.rng(z, SZ + 0.35, SZ + 1.3, 1.0, 0.0)))
    col = M.mix(M.op("MULTIPLY", plume, M.rng(M.noise(co, 4, 4, 0.6), 0.3, 0.7, 0.25, 0.55)), col, (0.02, 0.017, 0.014))
    M.set("Base Color", col); M.set("Roughness", rough)
    # the trowel's relief, and the long waves of a hand-plastered wall
    h = M.op("ADD", M.op("ADD", disp, M.op("MULTIPLY", M.noise(co, 0.55, 3, 0.5), 3.0)), M.op("MULTIPLY", crack, -0.6))
    finish(M, h, 0.45, 0.004, bevel=0.0) if SCANNED else M.bump(h, 0.4, 0.004)
    return M.m

STONE_WALL = ("left_wall", "right_wall", "bay_panel")
STONE_TRIM = ("bay_pilaster", "bay_plinth", "bay_capital", "bay_frieze", "bay_base", "crown", "crown_frieze", "corbel", "corbel_foot")
PANELLING = ("ws_back", "ws_rail_lo", "ws_rail_hi", "ws_chair", "ws_chair_b", "ws_stile", "ws_field", "baseboard", "base_cap",
             "under_rail_b", "under_stile", "under_field")
# bookwood: the walls in the bookcase's own darker wood (she asked, 2026-12-03; needs MATS=scanned for bookcase_wood)
WALLS = EN("WALLS", "bookwood" if "bookcase_wood" in globals() else "plaster" if TALL else "stone")   # plaster | stone | wood (panelling) | bookwood
if WALLS in ("stone", "plaster", "bookwood"):
    WALL_MAT = ashlar_mat() if WALLS == "stone" else bookcase_wood("bookwood_wall", "z") if WALLS == "bookwood" else painted_plaster()
    TRIM = STONE if EN("WINDOW", "stone") == "stone" else stone_mat("limestone")
    for o in list(bpy.data.objects):
        if o.type != "MESH": continue
        base = o.name.split(".")[0]
        if base in PANELLING: bpy.data.objects.remove(o, do_unlink=True); continue
        if base in STONE_WALL: o.data.materials.clear(); o.data.materials.append(WALL_MAT)
        elif base in STONE_TRIM:
            for sl in o.material_slots:
                if sl.material and sl.material.name.startswith("walnut"): sl.material = TRIM
