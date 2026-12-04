# Scanned materials for the nook (MATS=scanned): real wood, oak, velvet, carpet pile and plaster from Poly Haven
# (CC0, textures/polyhaven/), in place of the procedural ones. Executed from nook.py just before the room's materials
# are made, so walnut(), plaster() and oak_floor() here replace nook.py's; beauty.py and gothic_look.py use
# velvet_scanned(), rug_pile() and vary_shine().
#
# Each material keeps to real-world values: albedo no darker than real stained wood or paint, roughness that varies
# across the surface (polished where hands go, duller in corners), and a rounded edge (Bevel shader) so every arris
# catches a line of light.
PH = os.path.join(os.path.dirname(os.path.abspath(sys.argv[sys.argv.index("-P")+1])), "textures", "polyhaven")

def ph_image(asset, kind):
    img = bpy.data.images.load(os.path.join(PH, asset, f"{asset}_{kind}_2k.jpg"), check_existing=True)
    if kind != "diff": img.colorspace_settings.name = "Non-Color"
    return img

def triplanar(M, asset, size, grain_axis="x", img_grain="u", kinds=("diff", "rough", "disp"), jitter=True, imgs=None):
    """Project a scan on all three axes and blend by the surface normal (no UVs needed). The image's grain direction
    (`img_grain`, along its u or v) is laid along `grain_axis` wherever that axis lies in the face; each object is
    offset by its own random amount so neighbouring boards don't repeat. Returns {kind: socket}."""
    N, L = M.N, M.L
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0])
    ax = {"x": sp.outputs["X"], "y": sp.outputs["Y"], "z": sp.outputs["Z"]}
    # each board its own patch of the scan: the object's random number, plus "objrand", written onto every piece before
    # the bake joins them into one object (where they would otherwise all share one number)
    if jitter:
        at = N.new("ShaderNodeAttribute"); at.attribute_name = "objrand"
        off = M.op("MULTIPLY", M.op("ADD", N.new("ShaderNodeObjectInfo").outputs["Random"], at.outputs["Fac"]), 17.3)
    else: off = 0.0
    nn = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Normal"], nn.inputs[0])
    w = {a: M.op("POWER", M.op("ABSOLUTE", nn.outputs[a.upper()]), 4.0) for a in "xyz"}
    wsum = M.op("ADD", M.op("ADD", w["x"], w["y"]), w["z"])
    imgs = imgs or {k: ph_image(asset, k) for k in kinds}
    out = {k: None for k in kinds}
    for p in "xyz":
        others = [a for a in "xyz" if a != p]
        g, o = (grain_axis, [a for a in others if a != grain_axis][0]) if grain_axis in others else others
        U, V = (g, o) if img_grain == "u" else (o, g)
        co = N.new("ShaderNodeCombineXYZ")
        L.new(M.op("ADD", M.op("DIVIDE", ax[U], size), off), co.inputs[0])
        L.new(M.op("ADD", M.op("DIVIDE", ax[V], size), M.op("MULTIPLY", off, 0.61) if jitter else 0.0), co.inputs[1])
        wp = M.op("DIVIDE", w[p], wsum)
        for k in kinds:
            t = N.new("ShaderNodeTexImage"); t.image = imgs[k]; t.interpolation = "Linear"; L.new(co.outputs[0], t.inputs["Vector"])
            s = N.new("ShaderNodeVectorMath"); s.operation = "SCALE"; L.new(t.outputs["Color"], s.inputs[0]); L.new(wp, s.inputs["Scale"])
            if out[k] is None: out[k] = s.outputs["Vector"]
            else:
                a = N.new("ShaderNodeVectorMath"); a.operation = "ADD"; L.new(out[k], a.inputs[0]); L.new(s.outputs["Vector"], a.inputs[1]); out[k] = a.outputs["Vector"]
    return out

def scalar(M, vec):                                   # a greyscale map's value (all channels are equal)
    s = M.N.new("ShaderNodeSeparateXYZ"); M.L.new(vec, s.inputs[0]); return s.outputs["X"]

def finish(M, height, strength, dist, bevel=0.004):
    """Rounded edges (Bevel) plus surface relief (Bump from the scan's height map)."""
    N, L = M.N, M.L
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = strength; bump.inputs["Distance"].default_value = dist
    L.new(height, bump.inputs["Height"])
    if bevel:
        bv = N.new("ShaderNodeBevel"); bv.inputs["Radius"].default_value = bevel; bv.samples = 6
        L.new(bv.outputs["Normal"], bump.inputs["Normal"])
    L.new(bump.outputs["Normal"], M.b.inputs["Normal"])

def tone(M, col, value, sat=1.0, hue=0.5, tint=None):
    h = M.N.new("ShaderNodeHueSaturation"); M.L.new(col, h.inputs["Color"])
    h.inputs["Value"].default_value = value; h.inputs["Saturation"].default_value = sat; h.inputs["Hue"].default_value = hue
    out = h.outputs["Color"]
    return M.mix(1.0, out, tint, "MULTIPLY") if tint else out

def polish(M, r_lo, r_hi, rough_map=None):
    """Roughness that varies: the scan's own, plus broad patches polished by hands and duller corners."""
    co = M.coords((1, 1, 1))
    patches = M.rng(M.noise(co, 1.4, 3, 0.55), 0.35, 0.7, -0.10, 0.10)
    base = M.rng(scalar(M, rough_map), 0.0, 1.0, r_lo, r_hi) if rough_map is not None else r_lo
    return M.op("ADD", base, patches)

# ---------------------------------------------------------------- the room's wood: one dark cabinet veneer, toned
# evening walnut: average albedo ~0.10; gothic ebonised oak ~0.045 (still real wood: the grain shows)
WOOD_V, WOOD_S = (0.24, 0.55) if GOTHIC else (0.52, 0.85)
def walnut(name, axis, tone_k=1.0, uv=None):
    M = Mat(name)
    t = triplanar(M, "dark_wood", 2.0, axis, "u")
    M.set("Base Color", tone(M, t["diff"], WOOD_V*tone_k, WOOD_S, 0.505))
    M.set("Roughness", polish(M, 0.28, 0.55, t["rough"]))
    M.b.inputs["Coat Weight"].default_value = 0.35; M.b.inputs["Coat Roughness"].default_value = 0.22
    finish(M, scalar(M, t["disp"]), 0.25, 0.0015)
    return M.m

# ---------------------------------------------------------------- the bookcase and the window seat: her darker wood
# (textures/wood/b, a deep walnut-brown with a fine grain), deepened; the rest of the room's woodwork stays walnut()
BOOK_WOOD = os.path.join(os.path.dirname(PH), "wood", "b")
def bookcase_wood(name, axis, tone_k=1.0):
    M = Mat(name)
    imgs = {}
    for k, f in (("diff", "Color.jpg"), ("rough", "Roughness.jpg"), ("disp", "Displacement.jpg")):
        img = bpy.data.images.load(os.path.join(BOOK_WOOD, f), check_existing=True)
        if k != "diff": img.colorspace_settings.name = "Non-Color"
        imgs[k] = img
    t = triplanar(M, None, 1.2, axis, "u", imgs=imgs)
    col = tone(M, t["diff"], float(os.environ.get("BOOKWOOD_V", 0.6))*tone_k, 0.95, 0.5)   # deepened (her pick)
    if os.environ.get("BOOKWOOD_AGE", "1") != "0":
        # (2026-12-04) aged and hand-rubbed: darker down in the grooves, flutes and the mouldings' hollows (a short
        # ambient occlusion), a touch warmer and paler on what stands proud, where hands have rubbed it
        ao = M.N.new("ShaderNodeAmbientOcclusion"); ao.samples = 8; ao.inputs["Distance"].default_value = 0.025
        M.L.new(col, ao.inputs["Color"])
        col = M.mix(M.rng(ao.outputs["AO"], 0.35, 1.0, 1.0, 0.0), col, (0.45, 0.38, 0.33), "MULTIPLY")
        col = M.mix(M.rng(ao.outputs["AO"], 0.9, 1.0, 0.0, 0.18), col, (1.25, 1.05, 0.85), "MULTIPLY")
    M.set("Base Color", col)
    M.set("Roughness", polish(M, 0.30, 0.55, t["rough"]))
    M.b.inputs["Coat Weight"].default_value = 0.35; M.b.inputs["Coat Roughness"].default_value = 0.22
    finish(M, scalar(M, t["disp"]), 0.2, 0.0012)
    return M.m
def bookcase_in_wood(names=("bookcase", "bench")):
    """Every walnut surface of the bookcase and the window seat (and nothing else) in bookcase_wood, keeping each
    one's grain axis."""
    made = {}
    for o in [o for n in names for o in groups.get(n, [])]:
        try: slots = list(o.material_slots)
        except ReferenceError: continue
        for sl in slots:
            m = sl.material
            if not (m and m.name.startswith("walnut")): continue
            ax = "x" if m.name.startswith("walnut_x") else "y" if m.name.startswith("walnut_y") else "z"
            back = m.name.startswith("walnut_back")
            if (ax, back) not in made: made[(ax, back)] = bookcase_wood(f"bookwood_{ax}{'_back' if back else ''}", ax, 0.8 if back else 1.0)
            sl.material = made[(ax, back)]

# ---------------------------------------------------------------- herringbone oak: the scan follows each block's grain
def oak_floor(name):
    M = Mat(name); N, L = M.N, M.L
    uvn = N.new("ShaderNodeUVMap"); uvn.uv_map = "grain"
    sp = N.new("ShaderNodeSeparateXYZ"); L.new(uvn.outputs["UV"], sp.inputs[0])
    co = N.new("ShaderNodeCombineXYZ")                 # the veneer's grain runs down the image: put it along the block
    L.new(M.op("DIVIDE", sp.outputs["Y"], 1.83), co.inputs[0]); L.new(M.op("DIVIDE", sp.outputs["X"], 1.83), co.inputs[1])
    imgs = {k: ph_image("oak_veneer_01", k) for k in ("diff", "rough", "disp")}
    tex = {}
    for k, img in imgs.items():
        t = N.new("ShaderNodeTexImage"); t.image = img; L.new(co.outputs[0], t.inputs["Vector"]); tex[k] = t.outputs["Color"]
    k = 0.5 if GOTHIC else 1.0
    col = tone(M, tex["diff"], 0.30*k, 0.9, 0.49, (0.80, 0.62, 0.48))     # smoked: browner and darker than raw oak
    var = M.attr("var")
    hsv = N.new("ShaderNodeHueSaturation"); L.new(col, hsv.inputs["Color"]); L.new(M.rng(var, 0, 1, 0.72, 1.22), hsv.inputs["Value"])
    M.set("Base Color", hsv.outputs["Color"])
    M.set("Roughness", polish(M, 0.32, 0.6, tex["rough"]))
    M.b.inputs["Coat Weight"].default_value = 0.2; M.b.inputs["Coat Roughness"].default_value = 0.3
    finish(M, scalar(M, tex["disp"]), 0.15, 0.001, bevel=0.0)
    return M.m

# ---------------------------------------------------------------- plaster: the scan, tinted to the wall's colour
def plaster(name, c0, c1, scale=1.0):
    M = Mat(name)
    t = triplanar(M, "plastered_wall_04", 1.6/scale, "x", "u", jitter=False)
    target = tuple((a + b)/2/0.545 for a, b in zip(c0, c1))   # the scan averages ~0.545 grey
    M.set("Base Color", M.mix(1.0, t["diff"], target, "MULTIPLY"))
    M.set("Roughness", polish(M, 0.78, 0.95, t["rough"]))
    finish(M, scalar(M, t["disp"]), 0.35, 0.003, bevel=0.0)
    return M.m

# ---------------------------------------------------------------- velvet: the scan's pile and crush, recoloured
def velvet_scanned(name, base, sheen_col):
    M = Mat(name)
    t = triplanar(M, "velour_velvet", 0.28, "x", "u")
    lum = M.N.new("ShaderNodeRGBToBW"); M.L.new(t["diff"], lum.inputs[0])
    pile = M.op("DIVIDE", lum.outputs[0], 0.292)                       # 1.0 on average, lighter where the nap is crushed
    streak = M.coords((float(EN("VEL_SX", 5)), 1.2, 5))
    crush = M.rng(M.noise(streak, 2.2, 6, 0.62, 1.4), 0.38, 0.66, 0.0, 1.0)
    col = M.mix(M.op("MULTIPLY", crush, 0.5), tuple(c*0.85 for c in base), tuple(c*1.5 for c in base))
    k = M.N.new("ShaderNodeVectorMath"); k.operation = "SCALE"; M.L.new(col, k.inputs[0]); M.L.new(pile, k.inputs["Scale"])
    lw = M.N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.2
    rim = M.op("MULTIPLY", M.op("POWER", lw.outputs["Facing"], 3.0), float(EN("VEL_RIM", 0.6)))
    col = M.mix(rim, k.outputs["Vector"], sheen_col)
    # where you sit, along the front of the seat, the nap is flattened and catches the light paler
    tc = M.N.new("ShaderNodeTexCoord"); sp = M.N.new("ShaderNodeSeparateXYZ"); M.L.new(tc.outputs["Object"], sp.inputs[0])
    seat = M.op("MULTIPLY", M.rng(sp.outputs["X"], SD - 0.20, SD, 0.0, 1.0), M.rng(sp.outputs["Z"], ST + 0.04, ST + 0.14, 0.0, 1.0))
    seat = M.op("MULTIPLY", seat, M.rng(M.noise(M.coords((3, 1, 3)), 3.0, 3, 0.5), 0.3, 0.7, 0.35, 0.8))
    col = M.mix(M.op("MULTIPLY", seat, float(EN("VEL_WEAR", 0.5))), col, tuple(min(1.0, c*1.9) for c in base))
    # lint: a few pale fibres and specks caught in the pile
    vor = M.N.new("ShaderNodeTexVoronoi"); M.L.new(M.coords((1, 1, 1)), vor.inputs["Vector"]); vor.inputs["Scale"].default_value = 260
    pick = M.op("GREATER_THAN", scalar(M, vor.outputs["Color"]), 0.985)
    lint = M.op("MULTIPLY", pick, M.rng(vor.outputs["Distance"], 0.05, 0.16, 1.0, 0.0))
    col = M.mix(M.op("MULTIPLY", lint, 0.7), col, (0.30, 0.28, 0.25))
    M.set("Base Color", col)
    M.set("Roughness", M.rng(scalar(M, t["rough"]), 0.0, 1.0, 0.62, 0.9)); M.set("Specular IOR Level", 0.1)
    M.b.inputs["Sheen Weight"].default_value = 0.25; M.b.inputs["Sheen Roughness"].default_value = 0.35
    M.b.inputs["Sheen Tint"].default_value = (*sheen_col, 1)
    finish(M, scalar(M, t["disp"]), 0.35, 0.0015, bevel=0.0)
    return M.m

# ---------------------------------------------------------------- carpet pile under a painted rug pattern
def rug_pile(M):
    """The scan's loop pile as height (0..1): darken the hollows with it and bump with it."""
    co = M.N.new("ShaderNodeCombineXYZ"); tc = M.N.new("ShaderNodeTexCoord"); sp = M.N.new("ShaderNodeSeparateXYZ")
    M.L.new(tc.outputs["Object"], sp.inputs[0])
    M.L.new(M.op("DIVIDE", sp.outputs["X"], 0.6), co.inputs[0]); M.L.new(M.op("DIVIDE", sp.outputs["Y"], 0.6), co.inputs[1])
    t = M.N.new("ShaderNodeTexImage"); t.image = ph_image("dirty_carpet", "disp"); M.L.new(co.outputs[0], t.inputs["Vector"])
    return t.outputs["Color"]

# ---------------------------------------------------------------- brass and gilt: fingerprints, tarnish, smudges
def vary_shine(names=("gold_trim", "candle_brass", "frame_gilt")):
    for n in names:
        m = bpy.data.materials.get(n)
        if not m: continue
        b = m.node_tree.nodes.get("Principled BSDF")
        if not b or b.inputs["Roughness"].is_linked: continue
        M = Mat.__new__(Mat); M.m, M.N, M.L, M.b = m, m.node_tree.nodes, m.node_tree.links, b
        r = b.inputs["Roughness"].default_value
        co = M.coords((1, 1, 1))
        smudge = M.rng(M.noise(co, 55, 4, 0.6), 0.45, 0.7, -0.12, 0.16)
        M.set("Roughness", M.op("ADD", r, smudge))
