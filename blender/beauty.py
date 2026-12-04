# Finished "beauty" render of the nook from the app camera: everything a bake can't keep.
# Executed from nook.py in MODE "beauty" (shares its globals), after the room, props and camera exist.
#
#   blender -b -P nook.py -- <outdir> beauty <samples> [scale]      env PROPS=table_rickety,lamp_banker,mug_coffee
#
# Adds: filler books on the shelves, a painted view outside the windows, real glass, the lamps switched on,
# depth of field and a moodier exposure. Writes <outdir>/beauty.png.
#
# The bake modes (bake, props, shelflight) run this too, before the room is joined and baked, so the live 3D
# nook in the app gets the same room. They skip what the page does itself or a bake can't hold: the filler books
# (the page shelves your own), the reflective glass (the page draws its own) and the camera's depth of field.
import random as _r
_r.seed(int(EN("BOOK_SEED", 7)))
BAKING = MODE != "beauty"
HERE = os.path.dirname(os.path.abspath(sys.argv[sys.argv.index("-P")+1]))

# ---------------------------------------------------------------- books
# Four binding families, each one material whose colour comes from a palette picked per book (Object Info
# Random), jittered, then worn: rubbed paler on the corners and edges (Pointiness), faded in patches.
def binding(name, stops, rough, grain, bump, sheen=0.0, coat=0.0):
    m = Mat(name); b = m.b
    oi = m.N.new("ShaderNodeObjectInfo")
    r = m.N.new("ShaderNodeValToRGB"); r.color_ramp.interpolation = "CONSTANT"; els = r.color_ramp.elements
    while len(els) < len(stops): els.new(0.5)
    for i, (el, c) in enumerate(zip(els, stops)): el.position = i/len(stops); el.color = (*c, 1)
    m.L.new(oi.outputs["Random"], r.inputs[0])
    # a second per-book number for brightness, from the object's location
    wn = m.N.new("ShaderNodeTexWhiteNoise"); wn.noise_dimensions = "3D"; m.L.new(oi.outputs["Location"], wn.inputs["Vector"])
    hsv = m.N.new("ShaderNodeHueSaturation"); m.L.new(r.outputs[0], hsv.inputs["Color"])
    m.L.new(m.rng(wn.outputs["Value"], 0, 1, 0.75, 1.2), hsv.inputs["Value"])
    hsv.inputs["Saturation"].default_value = 0.85
    co = m.coords((1.0, 1.0, 1.0))
    fade = m.rng(m.noise(co, 9, 3, 0.5), 0.55, 0.8, 0.0, 0.22)            # sun-faded, handled patches
    faded = m.mix(fade, hsv.outputs[0], (0.42, 0.36, 0.28))
    # rubbed, lighter spots where hands take books down (small, sparse patches; Pointiness is useless on
    # meshes this coarse, it lit every face)
    rub = m.rng(m.noise(co, 60, 6, 0.7), 0.66, 0.8, 0.0, 0.4)
    col = m.mix(rub, faded, (0.40, 0.33, 0.24))
    m.L.new(col, b.inputs["Base Color"])
    m.L.new(m.rng(m.noise(co, 40, 4, 0.6), 0.3, 0.7, rough-0.12, rough+0.12), b.inputs["Roughness"])
    if sheen: b.inputs["Sheen Weight"].default_value = sheen
    if coat: b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = 0.35
    m.bump(m.noise(co, grain, 8, 0.65), bump, 0.0005)
    return m.m
CLOTH = binding("bk_cloth", [(0.10, 0.018, 0.014), (0.016, 0.045, 0.028), (0.014, 0.020, 0.050), (0.13, 0.075, 0.035),
                             (0.20, 0.15, 0.09), (0.06, 0.020, 0.040), (0.030, 0.050, 0.055), (0.16, 0.10, 0.025)],
                0.8, 420, 0.35, sheen=0.4)
LEATHER = binding("bk_leather", [(0.075, 0.020, 0.010), (0.11, 0.050, 0.020), (0.030, 0.018, 0.012), (0.018, 0.035, 0.020),
                                 (0.15, 0.080, 0.035)], 0.5, 150, 0.5, coat=0.25)
PAPER = binding("bk_paper", [(0.45, 0.40, 0.30), (0.035, 0.035, 0.040), (0.30, 0.08, 0.045), (0.10, 0.16, 0.17),
                             (0.40, 0.28, 0.12), (0.22, 0.22, 0.20)], 0.45, 700, 0.08, coat=0.15)
VELLUM = binding("bk_vellum", [(0.50, 0.43, 0.31), (0.42, 0.36, 0.25), (0.36, 0.30, 0.21)], 0.6, 260, 0.2)
FAMILIES = [(CLOTH, 0.42), (LEATHER, 0.22), (PAPER, 0.28), (VELLUM, 0.08)]
GILT = Mat("gilt"); GILT.set("Base Color", (0.78, 0.55, 0.24)); GILT.set("Metallic", 1.0); GILT.set("Roughness", 0.38)
GILT.bump(GILT.noise(GILT.coords((1.0, 1.0, 1.0)), 900, 4, 0.6), 0.3, 0.0003)
INK = Mat("ink"); INK.set("Base Color", (0.015, 0.013, 0.012)); INK.set("Roughness", 0.55)
LABEL = Mat("label"); LABEL.set("Base Color", (0.05, 0.018, 0.010)); LABEL.set("Roughness", 0.45)
PAGES = Mat("pages"); PAGES.set("Base Color", (0.36, 0.30, 0.21)); PAGES.set("Roughness", 0.85)
PAGES.bump(PAGES.wave(PAGES.coords((1.0, 1.0, 1.0)), 900, 2, "Z"), 0.2, 0.0003)
FRONT = BD - 0.035                                  # spines stand just behind the shelf lip
LIGHT = {"bk_vellum"}

def family():
    t = _r.random()
    for m, p in FAMILIES:
        if t < p: return m
        t -= p
    return CLOTH

def strip(parts, x0, x1, z0, z1, mat, lift=0.0006):
    parts.append(box("bk_t", x0, x1, FRONT, FRONT+lift, z0, z1, mat))

def title(parts, x, w, z0, z1, mat, vertical):
    """Fake lettering: word-length dashes, either running up the spine or in short lines across it."""
    if vertical:                                   # thin book: title runs along the spine
        zc = z0; cx = x + w/2; tw = min(0.0045, w*0.28)
        while zc < z1:
            wl = _r.uniform(0.008, 0.028)
            if zc + wl > z1: break
            strip(parts, cx - tw/2, cx + tw/2, zc, zc + wl, mat); zc += wl + _r.uniform(0.004, 0.007)
    else:                                          # thick book: short lines across it
        zc = z1
        for _ in range(_r.randint(1, 3)):
            lw = w * _r.uniform(0.45, 0.8); th = _r.uniform(0.0035, 0.005)
            strip(parts, x + (w-lw)/2, x + (w+lw)/2, zc - th, zc, mat); zc -= th + 0.004
            if zc < z0: break

def one_book(x, z, w, h, d, tilt=0.0, mat=None):
    mat = mat or family(); n = mat.name
    parts = [box("bk", x, x+w, FRONT-d, FRONT, z, z+h, mat, min(0.006, w/4))]
    parts[0].modifiers["bv"].segments = 3
    # the page block on top, set in from the boards
    parts.append(box("bk_pg", x+0.0025, x+w-0.0025, FRONT-d+0.004, FRONT-0.007, z+h-0.002, z+h+0.0005, PAGES.m))
    deco = INK.m if n in LIGHT or (n == "bk_paper" and _r.random() < 0.4) else GILT.m
    vertical = w < 0.032
    if n == "bk_leather":                           # raised bands, and a dark title label between two of them
        bands = _r.choice((3, 4, 5)); top, bot = z + h*0.9, z + h*0.08
        for i in range(bands):
            zz = bot + (top-bot)*i/(bands-1)
            parts.append(box("bk_band", x+0.0015, x+w-0.0015, FRONT, FRONT+0.0025, zz-0.003, zz+0.003, mat, 0.0012))
            strip(parts, x+0.002, x+w-0.002, zz+0.004, zz+0.0055, GILT.m)
        z_lab1 = bot + (top-bot)*(bands-2)/(bands-1)
        z_lab0 = z_lab1 - (top-bot)/(bands-1)
        if _r.random() < 0.6:
            parts.append(box("bk_lab", x+0.002, x+w-0.002, FRONT, FRONT+0.0012, z_lab0+0.008, z_lab1-0.008, LABEL.m))
        title(parts, x, w, z_lab0+0.012, z_lab1-0.012, GILT.m, w <= 0.024)
    else:
        if n == "bk_paper" and _r.random() < 0.5:   # a printed colour block across the jacket
            bz = z + h*_r.uniform(0.55, 0.7)
            parts.append(box("bk_blk", x+0.0008, x+w-0.0008, FRONT, FRONT+0.0007, bz, bz + h*_r.uniform(0.08, 0.18),
                             _r.choice((INK.m, LABEL.m, GILT.m))))
        if n == "bk_cloth" and _r.random() < 0.5:   # gilt rules top and bottom
            for zz in (z + h*0.06, z + h*0.93):
                strip(parts, x+0.002, x+w-0.002, zz, zz+0.0018, GILT.m)
        title(parts, x, w, z + h*0.35, z + h*0.88, deco, vertical)
        strip(parts, x + w*0.25, x + w*0.75, z + h*0.05 + 0.006, z + h*0.05 + 0.012, deco)   # publisher's mark
    # nothing on a real shelf is square to it: a little yaw, and the spine set back a few millimetres
    back = _r.uniform(0.0, 0.012); yaw = math.radians(_r.uniform(-1.8, 1.8))
    piv = Vector((x + w/2, FRONT, z))
    M = Matrix.Translation((0, -back, 0)) @ Matrix.Translation(piv) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Translation(-piv)
    if tilt:
        tp = Vector((x if tilt > 0 else x+w, 0, z))
        M = Matrix.Translation(tp) @ Matrix.Rotation(-tilt, 4, "Y") @ Matrix.Translation(-tp) @ M
    for p in parts: p.matrix_world = M @ p.matrix_world
    return parts

def fill_shelf(x0, x1, z, clear):
    x = x0 + _r.uniform(0.0, 0.015)
    run = 0; run_mat = None; run_h = run_w = 0
    while x < x1 - 0.03:
        roll = _r.random()
        if run == 0 and roll < 0.05:                 # a gap
            x += _r.uniform(0.05, 0.12); continue
        if run == 0 and roll < 0.11 and x1 - x > 0.25:   # a short stack lying flat
            zz = z; sw = _r.uniform(0.16, 0.23)
            for _ in range(_r.randint(2, 4)):
                t = _r.uniform(0.022, 0.042); dd = _r.uniform(0.15, 0.21)
                o = box("bk", x, x+sw, FRONT-dd, FRONT, zz, zz+t, family(), 0.004)
                c = Vector((x+sw/2, FRONT-dd/2, 0))
                o.matrix_world = Matrix.Translation(c) @ Matrix.Rotation(math.radians(_r.uniform(-4, 4)), 4, "Z") @ Matrix.Translation(-c) @ o.matrix_world
                zz += t
            x += sw + 0.012; continue
        if run == 0 and roll < 0.24:                 # start a set: same binding, height and thickness
            run = _r.randint(3, 6); run_mat = family()
            run_h = min(clear - 0.02, _r.uniform(0.2, 0.27)); run_w = _r.uniform(0.024, 0.042)
        if run:
            w, h, mat = run_w * _r.uniform(0.95, 1.05), run_h, run_mat; run -= 1
        else:
            w = _r.uniform(0.014, 0.055); h = min(clear - 0.02, _r.uniform(0.17, 0.29)); mat = None
        d = _r.uniform(0.14, 0.21)
        if x + w > x1: break
        if not run and roll > 0.965 and x + w + 0.06 < x1:   # a book leaning over into a gap
            one_book(x + 0.06, z, w, h, d, math.radians(_r.uniform(12, 20)), mat); x += w + 0.13; continue
        one_book(x, z, w, h, d, 0.0, mat); x += w + _r.uniform(0.0006, 0.0025)

LEVELS = [LEDGE[1]] + SHELVES
for bi in (range(bays) if not BAKING else ()):
    x0 = ups[bi] + UP_W + 0.004; x1 = x0 + inner - 0.008
    for i, z in enumerate(LEVELS):
        top = LEVELS[i+1] - 0.03 if i+1 < len(LEVELS) else z + 0.32
        fill_shelf(x0, x1, z, top - z)

# ---------------------------------------------------------------- the view outside
PLATE = EN("PLATE", os.path.join(HERE, "..", "assets", "highpass", "plates", "emberfall_dusk.png"))
img = bpy.data.images.load(PLATE)
m = bpy.data.materials.new("view"); m.use_nodes = True
N, L = m.node_tree.nodes, m.node_tree.links
N.remove(N["Principled BSDF"]); e = N.new("ShaderNodeEmission")
tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping")
# the plate spans y -0.8..6.2 on the sky plane, keeping its aspect; horizon a little below eye height
SPAN = float(EN("PLATE_SPAN", 7.0)); HGT = SPAN * img.size[1] / img.size[0]; Z0 = float(EN("PLATE_Z0", -0.25))
Y0 = float(EN("PLATE_Y0", -0.8))   # where the plate's left edge falls along the window wall
mp.inputs["Location"].default_value = (0, -Y0/SPAN, -Z0/HGT)
mp.inputs["Scale"].default_value = (1, 1/SPAN, 1/HGT)
sep = N.new("ShaderNodeSeparateXYZ"); comb = N.new("ShaderNodeCombineXYZ")
L.new(tc.outputs["Object"], mp.inputs["Vector"]); L.new(mp.outputs[0], sep.inputs[0])
if EN("PLATE_SKYFILL", "0") == "1":
    # a window taller than the plate: above its top edge the sky goes on, folded back and forth out of the plate's
    # cloudy upper right (u 0.45..1, v 0.55..1, no castle in it), where stretching the top row would draw streaks
    def _m(op, a, b=None):
        n = N.new("ShaderNodeMath"); n.operation = op
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: L.new(v, n.inputs[i])
        return n.outputs[0]
    _u, _v = sep.outputs["Y"], sep.outputs["Z"]
    _above = _m("GREATER_THAN", _v, 1.0)
    _u2 = _m("ADD", 0.45, _m("MULTIPLY", _m("FRACT", _m("DIVIDE", _u, 0.55)), 0.55))
    _v2 = _m("SUBTRACT", 1.0, _m("PINGPONG", _m("SUBTRACT", _v, 1.0), 0.45))
    L.new(_m("ADD", _u, _m("MULTIPLY", _above, _m("SUBTRACT", _u2, _u))), comb.inputs["X"])
    L.new(_m("ADD", _v, _m("MULTIPLY", _above, _m("SUBTRACT", _v2, _v))), comb.inputs["Y"])
else:
    L.new(sep.outputs["Y"], comb.inputs["X"]); L.new(sep.outputs["Z"], comb.inputs["Y"])
tx = N.new("ShaderNodeTexImage"); tx.image = img; tx.extension = "EXTEND"
L.new(comb.outputs[0], tx.inputs["Vector"]); L.new(tx.outputs["Color"], e.inputs["Color"])
e.inputs["Strength"].default_value = float(EN("PLATE_E", 1.0))
L.new(e.outputs[0], N["Material Output"].inputs["Surface"])
sky.data.materials.clear(); sky.data.materials.append(m)
sky.location = (0, 0, 0)
# the sky box's object origin is the world origin (box() builds in world space), so Object coords = world coords

# ---------------------------------------------------------------- glass that reflects the room
# Thin "architectural" glass: see-through, with a Fresnel reflection on top. No refraction, so the slab's
# face direction doesn't matter (refractive glass with these normals turned into a mirror).
def window_glass():
  gm = bpy.data.materials.new("window_glass"); gm.use_nodes = True
  GN, GL = gm.node_tree.nodes, gm.node_tree.links
  GN.remove(GN["Principled BSDF"])
  # old drawn glass: a faint green cast, a reflection weaker than a mirror's and rippled by the uneven pane,
  # hazier where hands and weather have smudged it
  tr = GN.new("ShaderNodeBsdfTransparent"); tr.inputs["Color"].default_value = (0.86, 0.92, 0.86, 1)
  tc_g = GN.new("ShaderNodeTexCoord"); mp_g = GN.new("ShaderNodeMapping"); mp_g.inputs["Scale"].default_value = (6, 6, 1.6)
  GL.new(tc_g.outputs["Object"], mp_g.inputs["Vector"])
  wav = GN.new("ShaderNodeTexNoise"); wav.inputs["Scale"].default_value = 3.0; wav.inputs["Detail"].default_value = 3
  GL.new(mp_g.outputs[0], wav.inputs["Vector"])
  bmp = GN.new("ShaderNodeBump"); bmp.inputs["Strength"].default_value = float(EN("GLASS_WAVE", 0.5)); bmp.inputs["Distance"].default_value = 0.02
  GL.new(wav.outputs["Fac"], bmp.inputs["Height"])
  smudge = GN.new("ShaderNodeTexNoise"); smudge.inputs["Scale"].default_value = 14; smudge.inputs["Detail"].default_value = 6
  GL.new(tc_g.outputs["Object"], smudge.inputs["Vector"])
  rr = GN.new("ShaderNodeMapRange"); rr.inputs["From Min"].default_value = 0.4; rr.inputs["From Max"].default_value = 0.7
  rr.inputs["To Min"].default_value = 0.01; rr.inputs["To Max"].default_value = 0.12
  GL.new(smudge.outputs["Fac"], rr.inputs["Value"])
  gl = GN.new("ShaderNodeBsdfGlossy"); GL.new(rr.outputs["Result"], gl.inputs["Roughness"]); GL.new(bmp.outputs["Normal"], gl.inputs["Normal"])
  gl.inputs["Color"].default_value = (0.9, 0.95, 0.92, 1)
  fr = GN.new("ShaderNodeFresnel"); fr.inputs["IOR"].default_value = 1.52; GL.new(bmp.outputs["Normal"], fr.inputs["Normal"])
  k = GN.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = float(EN("GLASS_R", 0.45))
  GL.new(fr.outputs[0], k.inputs[0])
  mx = GN.new("ShaderNodeMixShader")
  GL.new(k.outputs[0], mx.inputs[0]); GL.new(tr.outputs[0], mx.inputs[1]); GL.new(gl.outputs[0], mx.inputs[2])
  GL.new(mx.outputs[0], GN["Material Output"].inputs["Surface"])
  gm = type("G", (), {"m": gm})
  glass.data.materials.clear(); glass.data.materials.append(gm.m)
  glass.hide_render = False; glass.visible_shadow = False
if not BAKING: window_glass()

# ---------------------------------------------------------------- lamps on
def lamp_glow():
    """The banker's lamp switched on: its opal underside glows. (props.py calls this again once it has built the
    lamps, in the props bake.)"""
    if "p_opal" in bpy.data.materials:
        op = bpy.data.materials["p_opal"].node_tree.nodes["Principled BSDF"]
        op.inputs["Emission Color"].default_value = (1.0, 0.78, 0.5, 1); op.inputs["Emission Strength"].default_value = 6.0
lamp_glow()
# the light under its shade (placement as in props.py, which the room bake hasn't loaded)
_LA, _TOP = (0.84, 0.58), 0.665
_yaw = math.atan2(CAM.y - _LA[1], CAM.x - _LA[0]) - 1.02
_p = Matrix.Translation((*_LA, _TOP)) @ Matrix.Rotation(_yaw, 4, "Z") @ Matrix.Scale(1.15, 4) @ Vector((0.02, 0, 0.29))
# the page leaves the lamp off the side table, so the live room is baked without its light
if not BAKING or EN("BAKE_LAMP", "0") == "1":
    point("banker", _p, float(EN("LAMP_W", 14)), (1.0, 0.66, 0.36), 0.03)
if "sconce" in bpy.data.objects:
    bpy.data.objects["sconce"].data.energy = float(EN("SCONCE_B", 45))

# ---------------------------------------------------------------- soft furnishings
# Velvet that reads as velvet: one even colour, the light caught by the pile at grazing angles (sheen), crushed
# only faintly. Woven linen for the gold pillow. Creases fanning out of the pillow corners. A chunky knitted
# throw dropped onto the seat with the cloth simulator, so it drapes over the front edge on its own.
from mathutils import noise as _noise

def velvet2(name, base, sheen_col):
    if SCANNED: return velvet_scanned(name, base, sheen_col)
    """Velvet: dark where the pile faces you, glowing where it turns away (rims of the cushion and the folds),
    with brushed, crushed patches that run along the length where the pile lies a different way."""
    M = Mat(name)
    streak = M.coords((float(EN("VEL_SX", 5)), 1.2, 5))                  # patches stretched along the seat (y)
    crush = M.rng(M.noise(streak, 2.2, 6, 0.62, 1.4), 0.38, 0.66, 0.0, 1.0)
    marks = M.rng(M.noise(M.coords((1, 1, 1)), 28, 4, 0.6, 2.5), 0.55, 0.75, 0.0, 1.0)   # small handprints, sitting marks
    flat = M.op("MAXIMUM", M.op("MULTIPLY", crush, 0.8), M.op("MULTIPLY", marks, 0.5))
    col = M.mix(flat, tuple(c*0.85 for c in base), tuple(c*1.6 for c in base))      # crushed pile reads lighter
    lw = M.N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.2
    rim = M.op("POWER", lw.outputs["Facing"], 3.0)
    rim = M.op("MULTIPLY", rim, M.op("ADD", 0.55, M.op("MULTIPLY", flat, 0.45)))
    col = M.mix(M.op("MULTIPLY", rim, float(EN("VEL_RIM", 0.6))), col, sheen_col)
    M.set("Base Color", col)
    M.set("Roughness", M.rng(flat, 0.0, 1.0, 0.85, 0.65)); M.set("Specular IOR Level", 0.1)
    M.b.inputs["Sheen Weight"].default_value = 0.2; M.b.inputs["Sheen Roughness"].default_value = 0.35
    M.b.inputs["Sheen Tint"].default_value = (*sheen_col, 1)
    pile = M.noise(M.coords((1, 1, 1)), 1100, 2, 0.5)
    M.bump(M.op("ADD", M.op("MULTIPLY", pile, 0.5), M.op("MULTIPLY", flat, 0.35)), 0.2, 0.0012)
    return M.m

def linen(name, col):
    """Slubby woven linen: crossed threads (warp and weft waves) and thicker slubs stretched along the weft."""
    M = Mat(name); v = M.coords((1, 1, 1))
    warp = M.wave(v, 260, 0.6, "X"); weft = M.wave(v, 260, 0.6, "Z")
    tw = M.coords((1, 18, 1))
    slub = M.rng(M.noise(tw, 30, 3, 0.5), 0.55, 0.75, 0.0, 1.0)
    h = M.op("ADD", M.op("MULTIPLY", warp, weft), M.op("MULTIPLY", slub, 0.6))
    M.set("Base Color", M.mix(M.rng(h, 0.2, 1.2, 0.0, 0.5), tuple(c*0.55 for c in col), col))
    M.set("Roughness", 0.85)
    M.b.inputs["Sheen Weight"].default_value = 0.12; M.b.inputs["Sheen Roughness"].default_value = 0.5
    M.bump(h, 0.35, 0.0012)
    return M.m

SWAP = {"velvet_emerald": velvet2("velvet2_emerald", (0.0025, 0.022, 0.011), (0.03, 0.15, 0.08)),
        "velvet_oxblood": velvet2("velvet2_oxblood", (0.045, 0.005, 0.004), (0.20, 0.04, 0.03)),
        "damask_gold": linen("linen_gold", (0.20, 0.12, 0.035))}
for o in list(bpy.data.objects):
    if o.type != "MESH": continue
    for slot in o.material_slots:
        if slot.material and slot.material.name in SWAP: slot.material = SWAP[slot.material.name]

# ---------------------------------------------------------------- the seat, restyled after the green-velvet reference
# A diamond-tufted cushion (buttons pulled down, the velvet puffing up between them, pleats running button to
# button) with a self-coloured welt instead of the gold piping, and a plump row of pillows against the window
# wall: dark tartan wool, burgundy velvet, mustard velvet.
VEL = SWAP["velvet_emerald"]
for o in bpy.data.objects:
    if o.name.startswith("cushion_piping"):
        for sl in o.material_slots: sl.material = VEL

def tuft_cushion(o):
    apply_all(o)
    ztop = ST + CT
    rows = [0.05 + (SD+0.025-0.05)*f for f in (0.34, 0.74)]          # two rows across the seat's depth
    STEP = float(EN("TUFT_STEP", 0.25))
    btn = []
    for ri, x in enumerate(rows):
        y = YA + 0.12 + (STEP/2 if ri else 0.0)
        while y < YB - 0.1: btn.append(Vector((x, y))); y += STEP
    # pleats: each button to its diagonal neighbours in the other row
    segs = [(a, b) for a in btn for b in btn if a.x < b.x and abs(a.y - b.y) < STEP*0.6]
    def seg_d(p, a, b):
        ab = b - a; t = max(0.0, min(1.0, (p - a).dot(ab)/ab.length_squared)); return (p - (a + ab*t)).length
    DEPTH = float(EN("TUFT_DEPTH", 0.05))
    for v in o.data.vertices:
        p = v.co
        if v.normal.z < 0.3 or p.z < ztop - 0.05: continue
        q = Vector((p.x, p.y)); w = min(1.0, (v.normal.z - 0.3)/0.4)
        d = 0.0
        for b in btn:
            r = (q - b).length
            if r < 0.12: d += DEPTH * math.exp(-(r/0.036)**2) + 0.02 * math.exp(-(r/0.085)**2)
        for a, b in segs:
            sd = seg_d(q, a, b)
            if sd < 0.03: d += 0.011 * math.exp(-(sd/0.009)**2)
        v.co.z = p.z - d*w + 0.02*w                                     # a little extra loft between tufts
    for f in o.data.polygons: f.use_smooth = True
    ss = o.modifiers.new("ss", "SUBSURF"); ss.levels = ss.render_levels = 1
    for b in btn:                                                        # velvet-covered buttons, sunk in the dimple
        k = bmesh.new(); bmesh.ops.create_uvsphere(k, u_segments=16, v_segments=8, radius=0.011)
        for vv in k.verts: vv.co = Vector((b.x + vv.co.x, b.y + vv.co.y, ztop - DEPTH*0.62 + vv.co.z*0.45))
        kb = mesh_obj(k, "tuft_button"); kb.data.materials.append(VEL)
        for f in kb.data.polygons: f.use_smooth = True

CUSHION_SP6 = EN("CUSHION", "sp6") == "sp6"                     # the bought green one (bought_cushion, below)
CUSH_TOP = ST + CT + 0.035                                       # the seat's top, for the throw and the pillows
cush = bpy.data.objects.get("cushion")
if cush and EN("TUFT", "1") != "0" and not CUSHION_SP6:
    # densify first so the dimples have vertices to pull
    sd0 = cush.modifiers.new("dense", "SUBSURF"); sd0.levels = sd0.render_levels = 1; sd0.subdivision_type = "SIMPLE"
    cush.modifiers.move(len(cush.modifiers)-1, 0)
    tuft_cushion(cush)

def bought_cushion():
    """The bought window-seat cushion (decor/window seat cushions, Seat_Pillows_Set_6: the dark green tufted one) in
    place of the velvet one: two end to end along the seat, each sized to half of it."""
    global CUSH_TOP
    D = os.path.join(os.path.dirname(PROPS_PY), "decor", "window seat cushions", "x")
    for o in [o for o in bpy.data.objects if o.name.startswith(("cushion", "tuft_button"))]: bpy.data.objects.remove(o, do_unlink=True)
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=os.path.join(D, "Seat_Pillows_Set_6.obj"))
    src = next(o for o in bpy.data.objects if o not in before and o.type == "MESH")
    keep = next(i for i, sl in enumerate(src.material_slots) if sl.material and sl.material.name.startswith("SP6_02"))
    bm = bmesh.new(); bm.from_mesh(src.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index != keep], context="FACES")
    for f in bm.faces: f.material_index = 0
    bm.to_mesh(src.data); bm.free()
    src.data.materials.clear()
    m = bpy.data.materials.new("cushion_green"); m.use_nodes = True; nt = m.node_tree; bs = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(os.path.join(D, "Map__89_Composite.jpg"), check_existing=True)
    uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = src.data.uv_layers[0].name if src.data.uv_layers else "UVMap"
    nt.links.new(uv.outputs[0], t.inputs[0]); nt.links.new(t.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.9; bs.inputs["Sheen Weight"].default_value = 0.6; bs.inputs["Sheen Roughness"].default_value = 0.35
    # in the room's dark emerald velvet (she asked, 2026-11-29); CUSHION_COL=bought keeps the set's own sea-green
    src.data.materials.append(VEL if EN("CUSHION_COL", "emerald") == "emerald" else m)
    for l in list(src.data.uv_layers)[1:]: src.data.uv_layers.remove(l)
    if src.data.uv_layers: src.data.uv_layers[0].name = "UVMap"; uv.uv_map = "UVMap"
    vs = [src.matrix_world @ v.co for v in src.data.vertices]
    lo = Vector([min(v[i] for v in vs) for i in range(3)]); hi = Vector([max(v[i] for v in vs) for i in range(3)])
    ext = hi - lo; c = (lo + hi)/2
    # the file lays it with its length along x: turned so the length runs along the seat (y), its depth across it
    x0, x1 = 0.05, SD + 0.025; y0, y1 = YA + 0.004, YB - 0.004
    H = 0.17; gap = 0.006; L = (y1 - y0 - gap)/2
    mw0 = src.matrix_world.copy()                      # (the importer's axis turn lives on the object: keep it, under ours)
    halves = []
    for k in range(2):
        o = src if k == 0 else src.copy()
        if k: o.data = src.data.copy(); sc.collection.objects.link(o)
        yc = y0 + L/2 + k*(L + gap)
        o.matrix_world = (Matrix.Translation(((x0 + x1)/2, yc, ST)) @ Matrix.Rotation(math.pi/2, 4, "Z")
                          @ Matrix.Diagonal((L/ext.x, (x1 - x0)/ext.y, H/ext.z, 1)) @ Matrix.Translation((-c.x, -c.y, -lo.z)) @ mw0)
        halves.append(o)
    for o in halves:
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        for f in o.data.polygons: f.use_smooth = True
    bpy.ops.object.select_all(action="DESELECT")
    for o in halves: o.select_set(True)
    bpy.context.view_layer.objects.active = halves[0]; bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active; o.name = o.data.name = "cushion"
    CUSH_TOP = ST + H
if CUSHION_SP6: bought_cushion()

def tartan(name):
    """Dark wool tartan: bottle-green ground, wide navy bands, a thin oxblood line and a fine mustard one,
    woven both ways (the overlaps darker), with a hairy wool surface."""
    M = Mat(name); co = M.coords((1, 1, 1))
    sp = M.N.new("ShaderNodeSeparateXYZ"); M.L.new(co, sp.inputs[0])
    S = float(EN("PLAID_S", 9.0))                                        # repeats per metre
    def axis(sock):
        f = M.op("FRACT", M.op("MULTIPLY", sock, S))
        wide = M.rng(f, 0.40, 0.415, 1.0, 0.0)                           # navy band
        red = M.rng(M.op("ABSOLUTE", M.op("SUBTRACT", f, 0.62)), 0.02, 0.03, 1.0, 0.0)
        gold = M.rng(M.op("ABSOLUTE", M.op("SUBTRACT", f, 0.86)), 0.005, 0.009, 1.0, 0.0)
        c = M.mix(wide, (0.009, 0.024, 0.014), (0.005, 0.008, 0.020))
        c = M.mix(red, c, (0.12, 0.012, 0.014))
        return M.mix(gold, c, (0.30, 0.20, 0.05)), wide
    cy, wy = axis(sp.outputs["Y"]); cz, wz = axis(sp.outputs["Z"])
    col = M.mix(0.5, cy, cz)
    col = M.mix(M.op("MULTIPLY", wy, wz), col, (0.006, 0.010, 0.020))   # band crossings
    fuzz = M.noise(co, 700, 4, 0.7)
    col = M.mix(M.rng(fuzz, 0.3, 0.8, 0.0, 0.15), col, (0.06, 0.06, 0.05))
    if SCANNED:                                      # the yarn and weave of a real wool cloth, its light and dark threads
        t = triplanar(M, "poly_wool_herringbone", 0.27, "y", "u")
        lum = M.N.new("ShaderNodeRGBToBW"); M.L.new(t["diff"], lum.inputs[0])
        k = M.N.new("ShaderNodeVectorMath"); k.operation = "SCALE"; M.L.new(col, k.inputs[0])
        M.L.new(M.rng(lum.outputs[0], 0.15, 0.55, 0.62, 1.3), k.inputs["Scale"]); col = k.outputs["Vector"]
        weave = scalar(M, t["disp"])
    else:
        weave = M.wave(M.coords((1, 1, 1)), 900, 0.4, "Y")
    M.set("Base Color", col); M.set("Roughness", 0.95)
    M.b.inputs["Sheen Weight"].default_value = 0.35; M.b.inputs["Sheen Roughness"].default_value = 0.45
    M.b.inputs["Sheen Tint"].default_value = (0.35, 0.35, 0.32, 1)           # the halo of wool fibres at grazing angles
    M.bump(M.op("ADD", M.op("MULTIPLY", weave, 0.8), M.op("MULTIPLY", fuzz, 0.25)), 0.45, 0.0012)
    return M.m

def sim_pillow(name, w, h, mat, M, fill=None):
    """A pillow sewn from two squares of cloth with a narrow gusset, then stuffed: the cloth simulator inflates the
    flat bag, so the corners pinch into soft ears and creases run in from them, the way a real pillow fills out."""
    fill = float(EN("PILLOW_FILL", 1.05)) if fill is None else fill
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co = Vector((v.co.x*w, v.co.y*h, v.co.z*0.012))
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=30, use_grid_fill=True)
    o = mesh_obj(bm, name); o.data.materials.append(mat)
    cm = o.modifiers.new("cloth", "CLOTH"); cs_ = cm.settings
    cs_.quality = 8; cs_.mass = 0.3; cs_.air_damping = 1.0
    cs_.tension_stiffness = cs_.compression_stiffness = 80; cs_.shear_stiffness = 5; cs_.bending_stiffness = 0.05
    cs_.use_pressure = True; cs_.uniform_pressure_force = fill; cs_.effector_weights.gravity = 0.0
    cm.point_cache.frame_start, cm.point_cache.frame_end = 1, 30
    for f in range(1, 31): sc.frame_set(f)
    apply_all(o); sc.frame_set(1)
    # the stuffing settles: a little fuller at the bottom, where it rests on the seat
    for v in o.data.vertices:
        t = (0.5 - v.co.y/h)                              # 1 at the bottom edge, 0 at the top
        v.co.z *= 1.0 + 0.12*max(0.0, t)
    o.data.transform(M)
    for p in o.data.polygons: p.use_smooth = True
    ss = o.modifiers.new("ss", "SUBSURF"); ss.levels = ss.render_levels = 1
    return o

def bought_pillows():
    """The bought pillow set (blender/decor/pillows, Pillow_Set_012): each pillow turned into the frame lean() expects
    (x across, y up its face, z out of it toward the room), then leant on the seat. Its own colour and normal maps."""
    import numpy as np
    D = os.path.join(os.path.dirname(PROPS_PY), "decor", "pillows")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=os.path.join(D, "Pillow_Set_012__corona.fbx"))
    got = {o.name[:8]: o for o in bpy.data.objects if o not in before and o.type == "MESH"}
    for o in [o for o in bpy.data.objects if o not in before and o.type != "MESH"]: bpy.data.objects.remove(o, do_unlink=True)
    CT2 = CTOP - 0.006
    co = bpy.data.objects.get("cushion")                         # its surface as rendered (modifiers applied)
    cush_pts = []
    if co:
        dg = bpy.context.evaluated_depsgraph_get(); ev = co.evaluated_get(dg); me = ev.to_mesh()
        cush_pts = [co.matrix_world @ v.co for v in me.vertices]; ev.to_mesh_clear()
    # which pillow, where its bottom edge rests (x out from the window, y along the seat), lean, yaw, roll (degrees)
    # (2026-12-04: the floral one 14 cm further along the seat, both turned 24 degrees more toward the room; was y +0.44, yaw 18, 14)
    LAYOUT = [("Pillow05", (0.19, YA + 0.34), 13, float(EN("PILLOW_YAW_CREAM", 42)), 2),     # cream, scalloped: at the back by the bookcase
              ("Pillow04", (0.32, YA + 0.58), 22, float(EN("PILLOW_YAW_FLORAL", 38)), -3)]  # the floral print, in front of the cream one
              # (Pillow01 the striped lumbar and Pillow03 the green ruffled one taken off: she asked, 2026-12-03)
    for n, at, a, yaw, roll in LAYOUT:
        o = got[n]
        mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        P_ = np.array([v.co[:] for v in o.data.vertices]); c = P_.mean(0)
        val, vec = np.linalg.eigh(np.cov((P_ - c).T))           # axes of least to most spread
        ez = Vector(vec[:, 0]); e1, e2 = Vector(vec[:, 2]), Vector(vec[:, 1])
        ey = e1 if abs(e1.z) > abs(e2.z) else e2                # up its face: the in-face axis nearer world up
        if ey.z < 0: ey = -ey
        if ez.dot(Vector((0, -1, 0))) < 0: ez = -ez             # its face was toward -y in the set's file
        ex = ey.cross(ez)
        R = Matrix((ex, ey, ez)).to_4x4()                       # rows: world -> local
        o.data.transform(R @ Matrix.Translation(-Vector(c)))
        # a square pillow's two in-face axes spread alike, so the one above can be a diagonal (the floral one stood on
        # its corner, 2026-12-03): turn it in its face to the angle with the tightest box, upright
        xy = np.array([v.co[:2] for v in o.data.vertices])
        def _box(t): r = xy @ np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]]); return np.ptp(r[:, 0]) * np.ptp(r[:, 1])
        tb = min((math.radians(d) for d in range(-45, 45)), key=_box)
        o.data.transform(Matrix.Rotation(-tb, 4, "Z"))
        vs = [v.co for v in o.data.vertices]
        w = max(v.x for v in vs) - min(v.x for v in vs); h = max(v.y for v in vs) - min(v.y for v in vs)
        o.data.transform(lean((at[0], at[1], CT2 - 0.02), w, h, math.radians(a), math.radians(yaw), math.radians(roll)))
        # a stuffed pillow is firm: it rests on the cushion's puffed top where it stands, sunk only a little (the
        # simulated pillows sank much further, and these went in up to a hand's depth)
        zs = [v.co.z for v in o.data.vertices]; z0 = min(zs)
        foot = [v.co for v in o.data.vertices if v.co.z < z0 + 0.03]
        fx0, fx1 = min(p.x for p in foot), max(p.x for p in foot); fy0, fy1 = min(p.y for p in foot), max(p.y for p in foot)
        if cush_pts:
            under = sorted(p.z for p in cush_pts if fx0 - 0.01 < p.x < fx1 + 0.01 and fy0 - 0.01 < p.y < fy1 + 0.01)
            top = under[int(len(under)*0.9)] if under else ST + CT
        else: top = ST + CT
        o.data.transform(Matrix.Translation((0, 0, top - 0.012 - z0)))
        o.data.update()
        if not o.data.uv_layers: o.data.uv_layers.new(name="UVMap")
        for l in list(o.data.uv_layers)[1:]: o.data.uv_layers.remove(l)
        o.data.uv_layers[0].name = "UVMap"
        m = bpy.data.materials.new("pillow_" + n); m.use_nodes = True; nt = m.node_tree; bs = nt.nodes["Principled BSDF"]
        uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = "UVMap"
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(os.path.join(D, "x", "maps", f"{n}_Set012_Diffuse.png"), check_existing=True)
        nm = nt.nodes.new("ShaderNodeTexImage"); nm.image = bpy.data.images.load(os.path.join(D, "x", "maps", f"{n}_Set012_Normal.png"), check_existing=True)
        nm.image.colorspace_settings.name = "Non-Color"; nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.uv_map = "UVMap"
        uvo = uv.outputs[0]
        k = 1.0/float(EN("PRINT_SCALE", 1.7)) if n == "Pillow04" else 1.0
        if k != 1.0:
            # the floral print is tiny (a dozen sprigs across): on the page, the pillow a few dozen pixels wide, it
            # broke up into speckle. Blow it up inside each of the map's four quadrants (front, back and the two
            # gusset halves each own one), about their centres, so no quadrant borrows another's piece of the print.
            def mth(op, a, b):
                x = nt.nodes.new("ShaderNodeMath"); x.operation = op
                for i, v in enumerate((a, b)):
                    if isinstance(v, float): x.inputs[i].default_value = v
                    else: nt.links.new(v, x.inputs[i])
                return x.outputs[0]
            sp = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(uvo, sp.inputs[0]); cb = nt.nodes.new("ShaderNodeCombineXYZ")
            for ax in (0, 1):
                u2 = mth("MULTIPLY", sp.outputs[ax], 2.0)
                q = mth("FLOOR", u2, 0.0); f = mth("SUBTRACT", mth("FRACT", u2, 0.0), 0.5)
                nt.links.new(mth("MULTIPLY", mth("ADD", mth("ADD", q, 0.5), mth("MULTIPLY", f, k)), 0.5), cb.inputs[ax])
            uvo = cb.outputs[0]
        for x in (t, nm): nt.links.new(uvo, x.inputs[0])
        nt.links.new(t.outputs["Color"], bs.inputs["Base Color"]); nt.links.new(nm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bs.inputs["Normal"]); bs.inputs["Roughness"].default_value = 0.85
        bs.inputs["Sheen Weight"].default_value = 0.25
        o.data.materials.clear(); o.data.materials.append(m)
        for p in o.data.polygons: p.use_smooth = True
        o.name = o.data.name = "pillow_" + n.lower()
    for o in got.values():
        if not o.name.startswith("pillow_"): bpy.data.objects.remove(o, do_unlink=True)   # (the set has no others today)

if EN("PILLOWS", "set012") == "set012":
    for o in [o for o in bpy.data.objects if o.name.startswith("pillow")]: bpy.data.objects.remove(o, do_unlink=True)
    bought_pillows()
elif EN("RESTYLE_PILLOWS", "1") != "0":
    for o in [o for o in bpy.data.objects if o.name.startswith("pillow")]: bpy.data.objects.remove(o, do_unlink=True)
    BURG = velvet2("velvet2_burgundy", (0.026, 0.003, 0.008), (0.14, 0.02, 0.045))
    PLAID = tartan("tartan_green")
    CT2 = CTOP - 0.006
    for w, h, t, mat, at, a, yaw, roll in (
            # two pillows, turned toward the room (yaw toward the viewer) rather than square to the window wall
            (0.54, 0.50, 0.13, PLAID, (0.20, YA+0.28), 14, float(EN("PLAID_YAW", 20)), 2),
            (0.47, 0.45, 0.125, BURG,  (0.29, YA+0.62), 19, float(EN("BURG_YAW", 26)), -5)):
        Mx = lean((at[0], at[1], CT2), w, h, math.radians(a), math.radians(yaw), math.radians(roll))
        if EN("PILLOWS", "sim") == "sim":           # sunk a little into the velvet, as a stuffed pillow settles
            sim_pillow("pillow", w, h, mat, lean((at[0], at[1], CT2 - 0.022), w, h, math.radians(a), math.radians(yaw), math.radians(roll)))
        else: pillow("pillow", w, h, t, mat, mat, pinch=0.13, M=Mx)
    for o in bpy.data.objects:
        if o.name.startswith("pillow_piping"):
            for f in o.data.polygons: f.use_smooth = True

# pillow creases: subdivide, then push the surface along its normals in ridges radiating from each corner
def crease_pillow(o, pipe):
    ss = o.modifiers.new("ss", "SUBSURF"); ss.levels = ss.render_levels = 2
    apply_all(o)
    pv = [p.co.copy() for p in pipe.data.vertices]; c = sum(pv, Vector()) / len(pv)
    corners = []
    for p in sorted(pv, key=lambda p: -(p - c).length):          # four extreme points, well apart
        if all((p - q).length > 0.15 for q in corners): corners.append(p)
        if len(corners) == 4: break
    seed = Vector((_r.random()*9, _r.random()*9, _r.random()*9))
    me = o.data
    for v in me.vertices:
        p = v.co; d = 0.0
        for k in corners:
            r = (p - k).length
            if r > 0.17: continue
            ref = (c - k).normalized(); side = ref.cross(v.normal).normalized(); dv = (p - k).normalized()
            a = math.atan2(dv.dot(side), dv.dot(ref))                  # angle round the corner, in the pillow face
            d += 0.014 * math.cos(a * 9) * (1 - r/0.17)**1.5 * min(1, r/0.03)
        d += 0.010 * _noise.noise(p*4 + seed)                          # soft lumps of the filling
        v.co = p + v.normal * d
    for f in me.polygons: f.use_smooth = True

pipes = sorted([o for o in bpy.data.objects if o.name.startswith("pillow_piping")], key=lambda o: o.name)
pills = sorted([o for o in bpy.data.objects if o.name.startswith("pillow") and "piping" not in o.name], key=lambda o: o.name)
for o, pipe in zip(pills, pipes): crease_pillow(o, pipe)

# the throw: a knitted blanket tossed over the front of the seat, simulated
def knit3(name, col, length, width):
    """Chunky stockinette: every stitch a V of two plump legs of plied yarn, the wales (columns of V's) running down
    the length of the throw, the courses stacked; a hairy halo of fibres; each stitch a shade different, the yarn
    heathered, the hollows between stitches dark."""
    M = Mat(name); N, L = M.N, M.L
    uv = N.new("ShaderNodeUVMap"); uv.uv_map = "UVMap"
    sp = N.new("ShaderNodeSeparateXYZ"); L.new(uv.outputs["UV"], sp.inputs[0])
    # stitch size; was 0.034 x 0.026, which on the page (the throw ~100 px across) read as grain: 2026-12-04 bigger
    SW, SH = float(EN("STITCH_W", 0.058)), float(EN("STITCH_H", 0.044))
    A = M.op("MULTIPLY", sp.outputs["Y"], width/SW)            # across the wales
    Bc = M.op("MULTIPLY", sp.outputs["X"], length/SH)          # along them, a course per stitch
    a = M.op("SUBTRACT", M.op("FRACT", A), 0.5); b = M.op("SUBTRACT", M.op("FRACT", Bc), 0.5)
    legs = []
    hair0 = M.noise(M.coords((1, 1, 1)), 90, 2, 0.5)          # the plies wander a little
    for s in (-1.0, 1.0):
        tx, ty = s*0.387, 0.922                                # each leg leans out: the two make a V pointing down the wale
        da = M.op("SUBTRACT", a, s*0.22)
        along = M.op("ADD", M.op("MULTIPLY", da, tx), M.op("MULTIPLY", b, ty))
        across = M.op("ADD", M.op("MULTIPLY", da, ty), M.op("MULTIPLY", b, -tx))
        d2 = M.op("ADD", M.op("POWER", M.op("DIVIDE", along, 0.58), 2.0), M.op("POWER", M.op("DIVIDE", across, 0.245), 2.0))
        leg = M.op("SQRT", M.op("MAXIMUM", M.op("SUBTRACT", 1.0, d2), 0.0))
        ply = M.op("ADD", 0.92, M.op("MULTIPLY", M.op("SINE", M.op("ADD", M.op("MULTIPLY", along, 30.0), M.op("ADD", M.op("MULTIPLY", across, 12.0), M.op("MULTIPLY", hair0, 3.0)))), 0.08))
        legs.append(M.op("MULTIPLY", leg, ply))
    h = M.op("MAXIMUM", legs[0], legs[1])
    co = M.coords((1, 1, 1))
    hair = M.noise(co, 1400, 4, 0.75)                          # stray fibres
    cell = N.new("ShaderNodeCombineXYZ"); L.new(M.op("FLOOR", A), cell.inputs[0]); L.new(M.op("FLOOR", Bc), cell.inputs[1])
    wn = N.new("ShaderNodeTexWhiteNoise"); wn.noise_dimensions = "3D"; L.new(cell.outputs[0], wn.inputs["Vector"])
    heather = M.noise(co, 160, 3, 0.6)
    base = M.mix(M.rng(heather, 0.35, 0.7, 0.0, 0.5), col, tuple(c*0.82 for c in col))
    hv = N.new("ShaderNodeHueSaturation"); L.new(base, hv.inputs["Color"]); L.new(M.rng(wn.outputs["Value"], 0, 1, 0.9, 1.07), hv.inputs["Value"])
    # the hollows: deep shadow in the render (where the stitches stand up for real); in the bake, which can't hold the
    # relief, only a soft shade, so the gaps don't read as printed dashes
    c = M.mix(M.rng(h, 0.0, 0.35 if BAKING else 0.55, 1.0, 0.0), hv.outputs["Color"], tuple(c*(0.62 if BAKING else 0.28) for c in col))
    M.set("Base Color", c); M.set("Roughness", 1.0)
    M.b.inputs["Sheen Weight"].default_value = 0.7; M.b.inputs["Sheen Roughness"].default_value = 0.55
    M.b.inputs["Sheen Tint"].default_value = (1.0, 0.97, 0.92, 1)
    height = M.op("ADD", h, M.op("MULTIPLY", hair, 0.12))
    M.bump(height, 1.0, float(EN("KNIT_BUMP", 0.02 if BAKING else 0.012)))   # the bake gets a deeper bump instead
    if not BAKING:                                   # in the finished render the stitches stand up for real
        dsp = N.new("ShaderNodeDisplacement"); dsp.inputs["Scale"].default_value = float(EN("KNIT_DISP", 0.007)); dsp.inputs["Midlevel"].default_value = 0.3
        L.new(height, dsp.inputs["Height"]); L.new(dsp.outputs["Displacement"], N["Material Output"].inputs["Displacement"])
        try: M.m.displacement_method = "BOTH"
        except AttributeError: M.m.cycles.displacement_method = "BOTH"
    return M.m

def knit2(name, col):
    M = Mat(name)
    uv = M.N.new("ShaderNodeUVMap"); uv.uv_map = "UVMap"
    sp = M.N.new("ShaderNodeSeparateXYZ"); M.L.new(uv.outputs["UV"], sp.inputs[0])
    COLS, ROWS = float(EN("KNIT_COLS", 26)), float(EN("KNIT_ROWS", 36))   # stitches across and down the throw
    f = M.op("FRACT", M.op("MULTIPLY", sp.outputs["X"], COLS))
    off = M.op("ABSOLUTE", M.op("SUBTRACT", f, 0.5))                       # 0 mid-column, 0.5 at the groove
    vv = M.op("ADD", M.op("MULTIPLY", sp.outputs["Y"], ROWS), M.op("MULTIPLY", off, 1.3))   # chevron: the V of each stitch
    ridge = M.op("POWER", M.op("ADD", M.op("MULTIPLY", M.op("SINE", M.op("MULTIPLY", vv, TAU)), 0.5), 0.5), 0.6)
    bulge = M.op("SUBTRACT", 1.0, M.op("POWER", M.op("MULTIPLY", off, 2.0), 2.0))
    fuzz = M.noise(M.coords((1, 1, 1)), 600, 4, 0.7)
    h = M.op("ADD", M.op("MULTIPLY", ridge, bulge), M.op("MULTIPLY", fuzz, 0.25))
    M.set("Base Color", M.mix(M.rng(h, 0.1, 0.9, 0.0, 1.0), tuple(c*0.55 for c in col), col))
    M.set("Roughness", 0.95)
    M.b.inputs["Sheen Weight"].default_value = 0.35; M.b.inputs["Sheen Roughness"].default_value = 0.6
    M.b.inputs["Sheen Tint"].default_value = (1.0, 0.95, 0.88, 1)
    M.bump(h, 1.0, 0.012)
    return M.m

if EN("THROW", "1") != "0":
    TW, TL = 1.0, float(EN("THROW_L", 0.95 + (SD - 0.56)))                       # along the seat (y), and from the back of the seat out over its edge (x)
    Y0 = float(EN("THROW_Y", 1.83)); TW = float(EN("THROW_W", 0.52)); X0 = 0.04   # past the reading stack the page puts on the seat
    bm = bmesh.new(); bm.loops.layers.uv.new("UVMap")   # create_grid only fills an existing UV layer
    bmesh.ops.create_grid(bm, x_segments=int(TL/0.016), y_segments=int(TW/0.016), size=0.5, calc_uvs=True)
    for v in bm.verts:                       # unit grid -> throw size, folded into soft waves so it lands creased
        u, w = v.co.x + 0.5, v.co.y + 0.5
        x, y = X0 + u*TL, Y0 + w*TW
        z = ST + CT + 0.05 + (0.07*math.sin(w*TAU*2.6 + 0.7) + 0.03*math.sin(u*TAU*1.7 + w*5)) * min(1.0, 0.1 + u*1.6) + 0.02*_noise.noise(Vector((u*4, w*4, 3.1)))
        y = Y0 + TW*(w + 0.035*math.sin(w*TAU*2.6 + 0.7))   # gathered, so it has slack to fold
        v.co = Vector((x, y, z))
    throw = mesh_obj(bm, "throw")
    # the back strip is tucked in against the wall: pinned, so the overhang can't drag it off the seat
    vg = throw.vertex_groups.new(name="pin")
    vg.add([v.index for v in throw.data.vertices if v.co.x < X0 + 0.14], 1.0, "REPLACE")
    throw.rotation_euler.z = math.radians(float(EN("THROW_YAW", 7)))
    piv = Vector((X0 + TL/2, Y0 + TW/2, 0)); throw.location = piv - Matrix.Rotation(throw.rotation_euler.z, 3, "Z") @ piv
    throw.data.materials.append(knit3("knit_oatmeal", (0.30, 0.22, 0.13), TL, TW) if EN("KNIT", "v") == "v" else knit2("knit_oatmeal", (0.30, 0.21, 0.12)))
    # everything it can land on
    for o in bpy.data.objects:
        if o.type == "MESH" and (o.name.startswith(("cushion_piping", "bench", "pillow")) or o.name == "floor" or o.name.startswith("herring")):
            c = o.modifiers.new("col", "COLLISION"); o.collision.thickness_outer = 0.008; o.collision.cloth_friction = 12
    # the tufted cushion is far too dense to collide against (the throw jitters and springs back up):
    # a plain rounded block of the same size stands in for it during the simulation
    proxy = box("cushion_proxy", 0.05, SD+0.025, YA, YB, ST, CUSH_TOP + 0.01, UNDER); proxy.hide_render = True
    pm = proxy.modifiers.new("bv", "BEVEL"); pm.width = 0.04; pm.segments = 3; pm.limit_method = "NONE"
    proxy.modifiers.new("col", "COLLISION"); proxy.collision.thickness_outer = 0.012; proxy.collision.cloth_friction = 12
    fl = box("throw_floor", 0.0, 3.0, 0.0, 3.5, -0.05, 0.0, UNDER); fl.hide_render = True
    fl.modifiers.new("col", "COLLISION"); fl.collision.cloth_friction = 15
    cm = throw.modifiers.new("cloth", "CLOTH"); s = cm.settings; cs = cm.collision_settings
    s.quality = 10; s.mass = 0.6; s.air_damping = 2.0; s.vertex_group_mass = "pin"
    s.tension_stiffness = s.compression_stiffness = 20; s.shear_stiffness = 8; s.bending_stiffness = float(EN("THROW_BEND", 1.5))
    cs.collision_quality = 6; cs.distance_min = 0.008
    cs.use_self_collision = True; cs.self_distance_min = 0.007; cs.self_friction = 8
    FR = int(EN("THROW_FRAMES", 70))
    sc.frame_start, sc.frame_end = 1, FR; cm.point_cache.frame_start, cm.point_cache.frame_end = 1, FR
    import time as _t; t0 = _t.time()
    print("colliders:", [o.name for o in bpy.data.objects if any(m.type == "COLLISION" for m in o.modifiers)][:30], flush=True)
    for f in range(1, FR+1):
        sc.frame_set(f)
        if f in (1, 5, 15, 40, FR):
            _ev = throw.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            _zs = [(throw.matrix_world @ v.co) for v in _ev.vertices]
            print("frame", f, "z", round(min(p.z for p in _zs), 3), round(max(p.z for p in _zs), 3), "x", round(min(p.x for p in _zs), 2), round(max(p.x for p in _zs), 2), flush=True)
    _z = [v.co.z for v in throw.data.vertices]
    print(f"throw z {min(_z):.2f}..{max(_z):.2f}", "loc", tuple(throw.location), "world z", min((throw.matrix_world @ v.co).z for v in throw.data.vertices), flush=True)
    print(f"throw simulated: {FR} frames in {_t.time()-t0:.0f}s", flush=True)
    apply_all(throw)                         # freeze the draped shape
    for o in bpy.data.objects:
        for md in [m for m in o.modifiers if m.type == "COLLISION"]: o.modifiers.remove(md)
    bpy.data.objects.remove(fl, do_unlink=True)
    bpy.data.objects.remove(proxy, do_unlink=True)
    sd = throw.modifiers.new("thick", "SOLIDIFY"); sd.thickness = 0.012; sd.offset = 0
    ss = throw.modifiers.new("ss", "SUBSURF"); ss.levels = ss.render_levels = 1 if BAKING else 2   # fine enough to displace
    for f in throw.data.polygons: f.use_smooth = True
    sc.frame_set(1)

# ---------------------------------------------------------------- the two pictures under the sconce
# Rebuilt after the gilt-frame reference: a carved gilt moulding with a beaded inner lip, a wide bottle-green mat
# (weighted at the bottom), a thin gold fillet, a cream inner border, and an antique hand-coloured botanical
# print (painted by botanical.py).
def loft(name, rects, mat, sharp=True):
    """Join a sequence of rectangles (y0, y1, z0, z1, x) on the panel wall into one mitred surface."""
    bm = bmesh.new(); loops = []
    for y0, y1, z0, z1, x in rects:
        loops.append([bm.verts.new((x, y, z)) for y, z in ((y0, z0), (y1, z0), (y1, z1), (y0, z1))])
    for a, b in zip(loops, loops[1:]):
        for i in range(4):
            j = (i+1) % 4; bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces: f.smooth = sharp          # mats are flat card; mouldings are shaded smooth
    if sharp:                                    # the mitres stay crisp, the profile stays smooth
        for a, b in zip(loops, loops[1:]):
            for i in range(4): bm.edges.get((a[i], b[i])).smooth = False
    o = mesh_obj(bm, name); o.data.materials.append(mat); return o

def gilt_mat():
    M = Mat("gilt_leaf"); co = M.coords((1, 1, 1))
    ao = M.N.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.006; ao.samples = 8
    wear = M.rng(M.noise(co, 140, 5, 0.6), 0.55, 0.75, 0.0, 1.0)
    gold = M.mix(wear, (0.80, 0.58, 0.26), (0.62, 0.40, 0.15))
    col = M.mix(M.rng(ao.outputs["AO"], 0.35, 0.95, 1.0, 0.0), gold, (0.10, 0.06, 0.025))   # dark in the recesses
    M.set("Base Color", col); M.set("Metallic", 1.0)
    M.set("Roughness", M.rng(M.noise(co, 60, 4, 0.6), 0.3, 0.7, 0.22, 0.42))
    M.bump(M.noise(co, 600, 3, 0.6), 0.08, 0.0004)
    return M.m

def paper_mat(name, col, fib=0.15):
    M = Mat(name); co = M.coords((1, 1, 1))
    n = M.noise(co, 500, 6, 0.65)
    M.set("Base Color", M.mix(M.rng(n, 0.3, 0.7, 0.0, fib), col, tuple(c*0.8 for c in col))); M.set("Roughness", 0.92)
    M.bump(n, 0.06, 0.0003); return M.m

def print_mat(path):
    m = bpy.data.materials.new(os.path.basename(path)); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links; b = N["Principled BSDF"]
    t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(path); t.interpolation = "Cubic"
    L.new(t.outputs["Color"], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = 0.85
    return m

# (2026-11-30) The page hangs the Ex Libris wall calendar (nook/calendar/wallcalendar.js) where these two pictures
# hung, so with WALLCAL (on unless WALLCAL=0) they go and a stand-in board takes their place: see below
WALLCAL = EN("WALLCAL", "1") != "0"
if EN("FRAMES", "1") != "0" or WALLCAL:
    for o in [o for o in bpy.data.objects if o.name.startswith(("frame_hi", "frame_lo"))]:
        bpy.data.objects.remove(o, do_unlink=True)
if EN("FRAMES", "1") != "0" and not WALLCAL:
    GL = gilt_mat()
    MAT_GREEN = paper_mat("mat_green", (0.010, 0.026, 0.018))
    MAT_CREAM = paper_mat("mat_cream", (0.44, 0.39, 0.30), 0.1)
    BEVEL_CORE = paper_mat("mat_core", (0.62, 0.58, 0.48), 0.05)
    ART = os.path.join(HERE, "art")
    # moulding profile: (inset from the outer edge, height off the wall) - rounded outer, a cove, the bead ridge
    PROF = [(0.0, 0.0), (0.0, 0.013), (0.0015, 0.0185), (0.0045, 0.0215), (0.0085, 0.0228), (0.0125, 0.0215),
            (0.0150, 0.0185), (0.0168, 0.0160), (0.0185, 0.0152), (0.0200, 0.0158), (0.0225, 0.0160), (0.0240, 0.0145),
            (0.0248, 0.0110), (0.0250, 0.0060)]
    MW = 0.025
    def gilt_frame(name, zc, w, h, art, seed):
        y0, y1, z0, z1 = DY - w/2, DY + w/2, zc - h/2, zc + h/2
        X = WX0 + 0.002
        add("decor", box(name+"_back", X - 0.002, X + 0.0005, y0 + 0.004, y1 - 0.004, z0 + 0.004, z1 - 0.004, UNDER))
        add("decor", loft(name+"_moulding", [(y0+d, y1-d, z0+d, z1-d, X + x) for d, x in PROF], GL))
        # beads along the inner lip
        bm = bmesh.new(); r = 0.0019; step = 0.0047; dI = 0.0212; xb = X + 0.0168
        yi0, yi1, zi0, zi1 = y0 + dI, y1 - dI, z0 + dI, z1 - dI
        def run(a, b2, fixed, along_y):
            n = int(abs(b2 - a)/step)
            for k in range(n):
                t = a + (k + 0.5)*(b2 - a)/n
                c = Vector((xb, t, fixed)) if along_y else Vector((xb, fixed, t))
                g = bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=r)
                for v in g["verts"]: v.co = Vector((v.co.x*0.8, v.co.y*0.75, v.co.z)) + c
        run(yi0, yi1, zi0, True); run(yi0, yi1, zi1, True); run(zi0, zi1, yi0, False); run(zi0, zi1, yi1, False)
        beads = mesh_obj(bm, name+"_beads"); beads.data.materials.append(GL)
        for f in beads.data.polygons: f.use_smooth = True
        add("decor", beads)
        # the mat stack, from the moulding's inner edge in to the print
        iy0, iy1, iz0, iz1 = y0 + MW, y1 - MW, z0 + MW, z1 - MW
        pw = float(EN("PRINT_W", 0.118)); ph = pw * 1.4
        cy = DY; cz = (iz0 + iz1)/2 + 0.006                 # the window sits a little high: the bottom margin is wider
        CB, FIL = 0.010, 0.0028
        oy0, oy1, oz0, oz1 = cy - pw/2 - CB - FIL, cy + pw/2 + CB + FIL, cz - ph/2 - CB - FIL, cz + ph/2 + CB + FIL
        xm = X + 0.0085                                      # face of the green mat (under the moulding's lip)
        add("decor", loft(name+"_mat", [(iy0-0.004, iy1+0.004, iz0-0.004, iz1+0.004, xm), (oy0-0.002, oy1+0.002, oz0-0.002, oz1+0.002, xm),
                                         (oy0, oy1, oz0, oz1, xm - 0.002)], MAT_GREEN, False))
        add("decor", loft(name+"_matcore", [(oy0, oy1, oz0, oz1, xm - 0.002), (oy0, oy1, oz0, oz1, xm - 0.0035)], BEVEL_CORE, False))
        # gold fillet: a thin raised slip just inside the green
        fy0, fy1, fz0, fz1 = oy0 + 0.0003, oy1 - 0.0003, oz0 + 0.0003, oz1 - 0.0003
        add("decor", loft(name+"_fillet", [(fy0, fy1, fz0, fz1, xm - 0.0035), (fy0, fy1, fz0, fz1, xm - 0.0015),
                                           (fy0 + FIL, fy1 - FIL, fz0 + FIL, fz1 - FIL, xm - 0.0015),
                                           (fy0 + FIL, fy1 - FIL, fz0 + FIL, fz1 - FIL, xm - 0.0045)], GL))
        # the cream inner border, then the print itself
        cy0, cy1, cz0, cz1 = oy0 + FIL, oy1 - FIL, oz0 + FIL, oz1 - FIL
        add("decor", loft(name+"_cream", [(cy0, cy1, cz0, cz1, xm - 0.0045), (cy0 + CB, cy1 - CB, cz0 + CB, cz1 - CB, xm - 0.0045),
                                          (cy0 + CB, cy1 - CB, cz0 + CB, cz1 - CB, xm - 0.0058)], MAT_CREAM, False))
        bm = bmesh.new(); uv = bm.loops.layers.uv.new("UVMap"); xp = xm - 0.0058
        vs = [bm.verts.new((xp, y, z)) for y, z in ((cy - pw/2, cz - ph/2), (cy + pw/2, cz - ph/2), (cy + pw/2, cz + ph/2), (cy - pw/2, cz + ph/2))]
        f = bm.faces.new(vs)
        if f.normal.x < 0: f.normal_flip()
        for l in f.loops: l[uv].uv = ((l.vert.co.y - (cy - pw/2))/pw, (l.vert.co.z - (cz - ph/2))/ph)
        pr = mesh_obj(bm, name+"_print"); pr.data.materials.append(print_mat(os.path.join(ART, art))); add("decor", pr)
    gilt_frame("frame_hi", 1.585, 0.27, 0.34, "botanical_1.png", 1)
    gilt_frame("frame_lo", 1.19, 0.27, 0.34, "botanical_2.png", 2)

# ---------------------------------------------------------------- the wall calendar's stand-in
# A plain dark board of the calendar's outline and thickness (wallcalendar.js WALL_CAL and outline(); its nail where
# the page puts it), on the wall where the pictures hung, so the wall is baked with the calendar's shadow and the
# light it takes from the sconce. It's in no bake group: it lights and shadows, but is never exported (the page
# draws the real calendar over it). Built on the window wall like the pictures; vault_decor moves it with them.
if WALLCAL:
    CAL_W, CAL_H, CAL_D, CAL_NAIL, CAL_DROP = 0.46, 0.70, 0.022, 1.96, 0.08   # (nail 1.88, then 1.80, until later on 2026-12-04; 0.34 x 0.52, its nail at 1.70, until 2026-12-01)
    _K = CAL_W/0.34                                       # (wallcalendar.js K: the arch keeps its shape)
    def _cal_outline(n=24):
        w, r, ys, sh, H_ = CAL_W/2, 0.018*_K, CAL_H - 0.062*_K, CAL_H - 0.044*_K, CAL_H
        def quad(p0, c, p1):
            return [((1-t)**2*p0[0] + 2*(1-t)*t*c[0] + t*t*p1[0], (1-t)**2*p0[1] + 2*(1-t)*t*c[1] + t*t*p1[1]) for t in (k/n for k in range(1, n+1))]
        pts = [(-w + r, 0.0), (w - r, 0.0)] + quad((w - r, 0), (w, 0), (w, r)) + [(w, ys)]
        pts += quad((w, ys), (w, sh - 0.002*_K), (w - 0.016*_K, sh)) + quad((w - 0.016*_K, sh), (0, 2*H_ - sh), (-w + 0.016*_K, sh))
        pts += quad((-w + 0.016*_K, sh), (-w, sh - 0.002*_K), (-w, ys)) + [(-w, r)] + quad((-w, r), (-w, 0), (-w + r, 0))
        return pts[:-1]
    z0 = CAL_NAIL - CAL_DROP - CAL_H
    bm = bmesh.new(); ring = _cal_outline()
    back = [bm.verts.new((WX0 + 0.0005, DY + u, z0 + v)) for u, v in ring]
    front = [bm.verts.new((WX0 + CAL_D, DY + u, z0 + v)) for u, v in ring]
    bm.faces.new(back); bm.faces.new(front[::-1])
    for i in range(len(ring)):
        j = (i + 1) % len(ring); bm.faces.new((back[i], back[j], front[j], front[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _cal = mesh_obj(bm, "wallcal_standin")
    _cm = Mat("wallcal_wood"); _cm.set("Base Color", (0.028, 0.018, 0.012)); _cm.set("Roughness", 0.6); _cal.data.materials.append(_cm.m)

# ---------------------------------------------------------------- the dark-academia / gothic pass (LOOK=gothic)
if GOTHIC: exec(open(os.path.join(HERE, "gothic_look.py"), encoding="utf-8").read())

# ---------------------------------------------------------------- handing the new pieces to the room bake
if BAKING:
    # objects replaced above are gone: drop them from the groups; the new pieces join the bench and the decor
    def alive(o):
        try: return bpy.data.objects.get(o.name) == o
        except ReferenceError: return False
    for g in groups.values(): g[:] = [o for o in g if alive(o)]
    have = {o.name for g in groups.values() for o in g}
    for o in bpy.data.objects:
        if o.type != "MESH" or o.name in have: continue
        if o.name.startswith(("throw", "tuft_button", "pillow", "cushion")): groups["bench"].append(o)
        elif o.name.startswith(("frame_hi", "frame_lo")): groups["decor"].append(o)
    # keep the page light: the tufted cushion and the throw are far denser than a phone needs (the bake holds the detail)
    def slim(o, ratio):
        md = o.modifiers.new("dec", "DECIMATE"); md.ratio = ratio
    c = bpy.data.objects.get("cushion")
    if c:
        for md in [m for m in c.modifiers if m.type == "SUBSURF"]: c.modifiers.remove(md)
        slim(c, float(EN("CUSHION_KEEP", 0.2 if CUSHION_SP6 else 0.08)))
    t = bpy.data.objects.get("throw")
    if t:
        for md in [m for m in t.modifiers if m.type == "SUBSURF"]: t.modifiers.remove(md)
        slim(t, 0.5)
    for o in bpy.data.objects:
        if o.name.startswith("pillow") and "piping" not in o.name: slim(o, 0.35)
    _rr = random.Random(29)                          # see triplanar() in materials.py
    for g in groups.values():
        for o in g:
            if o.type != "MESH": continue
            a = o.data.attributes.get("objrand") or o.data.attributes.new("objrand", "FLOAT", "POINT")
            a.data.foreach_set("value", [_rr.random()]*len(a.data))
    print("bench parts:", len(groups["bench"]), "decor parts:", len(groups["decor"]), flush=True)
else:
    # ------------------------------------------------------------ camera: depth of field
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = (Vector((0.6 + (BENCH_DX if VAULT else 0.0), 1.35, 0.75)) - CAM).length    # the cushions on the window seat
    cam.data.dof.aperture_fstop = float(EN("FSTOP", 2.8))

if SCANNED: vary_shine()                       # fingerprints and smudges on the brass and gilt
sc.cycles.use_denoising = True
sc.render.filepath = os.path.join(OUT, "beauty.png")

# keep the window's fill lights out of the picture itself; they only light the room
for o in bpy.data.objects:
    if o.type == "LIGHT" and o.data.type == "AREA": o.visible_camera = False; o.visible_glossy = False
