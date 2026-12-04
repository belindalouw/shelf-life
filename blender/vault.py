# VAULT=1 (with LOOK=gothic): a mock-up of the tall room under a Gothic rib vault, from the bought model in
# blender/Ceiling/ (a 3ds Max export, in metres). The model is one bay: four clustered columns carrying a
# quadripartite rib vault that springs at 3.71 m and peaks at 7.58 m, a three-light tracery window with a rose under
# each end arch, and a plain arch on each side.
#
# One bay of it covers the nook, at VAULT_S (0.72) of the model, springing low (VAULT_SPRING, 2.4 m) so the window's
# tracery shows in the app's view. The window is the bay's own wall arch, as in the model, so no wall shows between it
# and the vault. Its wall is pushed out (VAULT_DEEP, 1.0 m) into an alcove the width of the bay, from the bookcase wall
# (carried out to the window; the sconce and pictures hang on it) to a side wall under the bay's far arch. The window
# seat stands inside the alcove, its back against the window wall under a stone sill; the bookcase comes forward into
# the alcove to meet the seat's front (VAULT_SEAT), and the sconce and pictures hang on the wall between. Into the room the bay is stretched (VAULT_DEPTH) so its far columns stand behind the
# viewer. The ribs spring from capitals set into the walls (no shafts or corbels below); the one free corner keeps a
# whole pier. The mullions' plain shafts are shortened to fit the window under the low arch, bases and capitals kept.
# Executed from nook.py in place of the room's own windows (tracery, reveal, glass). Not ready for the bake yet.
_HERE = os.path.dirname(os.path.abspath(sys.argv[sys.argv.index("-P")+1]))
_old = {o.name for o in bpy.data.objects}
bpy.ops.wm.obj_import(filepath=os.path.join(_HERE, "Ceiling", "Gothic+Vaulted+Ceiling.obj"))
_vp = {o.name: o for o in bpy.data.objects if o.name not in _old and o.type == "MESH"}
for _n in ("Pointed_Arches_02", "Secondary_Pillars_02"):       # the far window would stand in the room behind the viewer
    bpy.data.objects.remove(_vp.pop(_n), do_unlink=True)
for _o in _vp.values():                                         # into model space: x along the window, +y out through it
    _o.data.transform(_o.matrix_world); _o.matrix_world = Matrix.Identity(4)

# the window arch, measured off the model: half its outer span, spring line, apex, and the tracery's inner face
_ws = [v.co.copy() for v in _vp["Pointed_Arches_01"].data.vertices]
VA = max(abs(p.x) for p in _ws); VS = min(p.z for p in _ws); VT = max(p.z for p in _ws); VIN = min(p.y for p in _ws)
VR = (VA*VA + (VT - VS)**2)/(2*VA)                              # radius of a two-centred arch through its outer edge
def _bounds(o):
    xs, ys, zs = zip(*[tuple(v.co) for v in o.data.vertices])
    return (min(xs), max(xs)), (min(ys), max(ys)), (min(zs), max(zs))
_c1 = _bounds(_vp["Main_Column_01"])
_CPX, _CPY = abs(sum(_c1[0])/2), abs(sum(_c1[1])/2)              # the columns' centres: half the bay along / across
_CTOP = _c1[2][1]                                                # top of the capitals, where the ribs spring

def _clip(o, co, no):
    """Cut the mesh along a plane and drop what lies behind it (against `no`)."""
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no, clear_inner=True)
    bm.to_mesh(o.data); bm.free()

def _cap(o, z):
    """Keep only what is above z (a capital), its cut closed flat."""
    bm = bmesh.new(); bm.from_mesh(o.data)
    r = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, z), plane_no=(0, 0, 1), clear_inner=True)
    cut = [e for e in r["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
    if cut: bmesh.ops.holes_fill(bm, edges=cut, sides=0)
    bm.to_mesh(o.data); bm.free()

def _copy(o, name):
    c = o.copy(); c.data = o.data.copy(); c.name = name; sc.collection.objects.link(c); return c

# ---- model -> room. Along the window and in height it shrinks by _S; it springs at _ZS. The window wall's room face is
# pushed out to _X0; into the room, past the window-side columns, the bay is stretched (_SD) so its far columns' centres
# land at _XF.
_S = VAULT_S; _ZS = VAULT_SPRING; _SILL = float(os.environ.get("VAULT_SILL", 0.83))
_X0 = FACE - VAULT_DEEP                                          # the window wall's face, out at the back of the alcove
VY = float(os.environ.get("VAULT_Y", BD + VA*_S))                # the window's centre: its left edge at the bookcase wall
_YR = VY + _CPX*_S                                               # the alcove's far side: the bay's far column line
_XF = VAULT_DEPTH                                                # (nook.py: further out for the tall bookcase's room to grow)
_YW = 2.0                                                        # model y of the wall columns' room face: true scale out to here
_SD = (_XF - _X0 - _S*(VIN - _YW))/(_YW + _CPY)
def _gx(y): return _X0 + _S*(VIN - y) if y >= _YW else _X0 + _S*(VIN - _YW) + _SD*(_YW - y)
def _gz(z): return _ZS + _S*(z - VS)
_MB, _MC = 0.45, 3.45                                            # the mullions' base top and capital bottom (model z)
def _wz(z):
    """Model height -> room for the window: bases and capitals at scale, the plain shafts between shortened."""
    if z <= _MB: return _SILL + _S*z
    if z >= _MC: return _gz(z)
    a, b = _SILL + _S*_MB, _gz(_MC)
    return a + (z - _MB)*(b - a)/(_MC - _MB)
def _map(o, cx=None, cy=None, zf=_gz):
    """Model -> room; with (cx, cy) the object keeps its own shape (at _S) about that centre."""
    if cx is None:
        for v in o.data.vertices: x, y, z = v.co; v.co = (_gx(y), VY + _S*x, zf(z))
    else:
        X, Y = _gx(cy), VY + _S*cx
        for v in o.data.vertices: x, y, z = v.co; v.co = (X - _S*(y - cy), Y + _S*(x - cx), zf(z))
    o.data.update()

# the far side's arch (the vault's rib on the columns' line at +x), as its underside: for the wall above it
_soff = {}
for v in _vp["Vaulted_Ceiling"].data.vertices:
    if abs(v.co.x - _CPX) < 0.12:
        k = round(v.co.y/0.05); _soff[k] = min(_soff.get(k, 99.0), v.co.z)
_arch = sorted((_gx(k*0.05), _gz(z) + 0.03) for k, z in _soff.items())

# ---- the window: the bay's tracery arch, its jambs (copies of one mullion shaft at the arch's feet)
_mp = _vp["Secondary_Pillars_01"]
_mw = (lambda xs: (min(xs) + max(xs))/2)([v.co.x for v in _mp.data.vertices if v.co.x > 0])
_mh = max(v.co.x for v in _mp.data.vertices) - _mw
_win = [_vp.pop("Pointed_Arches_01"), _vp.pop("Secondary_Pillars_01")]
for _sg in (1, -1):
    _j = _copy(_mp, "jamb"); _j.data.transform(Matrix.Translation((_sg*(VA - 0.08 + _mh - _mw), 0, 0)))
    _clip(_j, (_sg*(VA - 0.6), 0, 0), (_sg, 0, 0)); _win.append(_j)
for _o in _win: _map(_o, zf=_wz)

# ---- the columns: capitals set into the walls; the free corner (behind the viewer) a whole pier, floor to spring
for _n, _o in [(n, o) for n, o in _vp.items() if n.startswith("Main_Column")]:
    (x0, x1), (y0, y1), _ = _bounds(_o)
    if x0 > 0 and y1 < 0: _map(_o, (x0 + x1)/2, (y0 + y1)/2, lambda z: z*_ZS/_CTOP)
    else: _cap(_o, 3.44); _map(_o, (x0 + x1)/2, (y0 + y1)/2)
_map(_vp["Vaulted_Ceiling"])
print(f"vault: scale {_S}, springs {_ZS:.2f}, apex {_gz(VT):.2f}, crown {_gz(7.583):.2f}; alcove y {BD:.2f}..{_YR:.2f}, "
      f"x {_X0:.2f}..{FACE:.2f}; window y {VY - VA*_S:.2f}..{VY + VA*_S:.2f}, sill {_SILL:.2f}; far columns x {_XF:.2f} "
      f"(stretch {_SD/_S:.2f})", flush=True)

# all of it in stone: named as tracery, in the walnut the gothic pass turns into moulded limestone
for _o in list(_vp.values()) + _win:
    _o.name = "mullion"; _o.data.materials.clear(); _o.data.materials.append(WZ)
    add("vault", _o)

# ---- the alcove. The old wall's face is opened from the bookcase to the far column line; the window wall stands at the
# back, the window cut through it; the far side is a wall that carries the bay's far arch on across the room.
cut(rw, cutter(box("alcove_cut", -WALL_T - 0.1, FACE + 0.1, BD, _YR, -0.1, H + 0.3, WZ)))
# where the bookcase comes in, and all the old wall short of the alcove: the left wall's boxes fill it, and a piece left
# standing there put a face in the alcove side wall's plane (a stripe of wall beside the bookcase's end)
cut(rw, cutter(box("recess_cut", -WALL_T - 0.1, FACE + 0.1, -0.01, BD + 0.01, -0.1, H + 0.3, WZ)))
_ww = add("walls", box("right_wall", _X0 - WALL_T, _X0, BD - 0.32, _YR + 0.3, 0.0, H + 0.05, GREEN))
_d = 0.04*_S
_hole = pointed_outline(VY - _S*VA + _d, VY + _S*VA - _d, _SILL - 0.045, _ZS, _S*VR - _d)
cut(_ww, cutter(prism("opening_cut", _hole, "R", _X0 - WALL_T - 0.3, _X0 + 0.3, WZ)))
_fa = [p for p in _arch if FACE < p[0] < _XF]
_za = (lambda x: min(_arch, key=lambda p: abs(p[0] - x))[1])
add("walls", prism("right_wall", [(_X0 - 0.1, 0.0), (FACE, 0.0), (FACE, _za(FACE))] + _fa + [(_XF, _ZS), (EXT_X, _ZS), (EXT_X, H + 0.05), (_X0 - 0.1, H + 0.05)],
                   "L", _YR, _YR + 0.3, GREEN))
# the sill: a stone ledge through the wall's depth, just over the back of the seat
STOOL_TOP = _SILL
box("stool", _X0 - WALL_T + 0.02, _X0 + 0.06, BD, _YR, _SILL - 0.045, _SILL, WY, 0.008, "walls")
CANDLE_X = _X0 - 0.07                                            # the candles on it, between the glass and the room
BENCH_DX = _X0 - FACE                                            # the seat (built against the old wall) moves back by this
glass_parts.append(prism("glass", _hole, "R", _X0 + _S*(VIN - 2.52) - 0.022, _X0 + _S*(VIN - 2.52) - 0.02, UNDER))
# where the lights are: the dusk light behind the window, and the candles on the sill in its third light
WIN_X, WIN_Y0, WIN_Y1, WIN_Z0, WIN_Z1 = _X0, VY - _S*VA, VY + _S*VA, _SILL, _gz(VT)
CANDLE_Y = tuple(VY + _S*k for k in (1.02, 1.22, 1.72))

def vault_decor():
    """Run after the dressing (beauty.py): the seat with its cushion, pillows and throw moves back into the alcove; the
    bookcase with everything on its shelves comes forward to meet the seat's front; the sconce and the two pictures,
    built on the window wall at y=DY, move onto the alcove's side wall, turned to face along it, centred on the wall
    between the window wall and the bookcase."""
    T = Matrix.Translation(((_X0 + BOOK_DX)/2, BD, 0)) @ Matrix.Rotation(math.pi/2, 4, "Z") @ Matrix.Translation((-FACE, -DY, 0))
    B, K = Matrix.Translation((BENCH_DX, 0, 0)), Matrix.Translation((BOOK_DX, 0, 0))
    _bc = set()
    for o in groups.get("bookcase", []):
        try: _bc.add(o.name)
        except ReferenceError: pass
    def _shelved(o):   # the books and objects on the shelves: wholly inside the carcass, behind its ledge
        if o.type != "MESH": return False
        p = [o.matrix_world @ Vector(c) for c in o.bound_box]
        return (min(v.x for v in p) > -0.01 and max(v.x for v in p) < BW + 0.02 and min(v.y for v in p) > -0.01
                and max(v.y for v in p) < BD + 0.05 and min(v.z for v in p) > 0.05 and max(v.z for v in p) < BC_H)
    moves = []
    for o in bpy.data.objects:
        if o.parent is not None: continue
        n = o.name
        if n.startswith(("frame_hi", "frame_lo", "sconce", "wallcal")): moves.append((o, T))   # (wallcal: the calendar's stand-in, beauty.py)
        elif n.startswith(("bench", "cushion", "pillow", "throw", "tuft_button")): moves.append((o, B))
        elif n.startswith(("left_wall", "right_wall", "floor")): continue
        elif n in _bc or n.startswith(("bc_", "bk_")) or _shelved(o): moves.append((o, K))
    for o, M in moves: o.matrix_world = M @ o.matrix_world
    if EN("ALCOVE_PANELS", "1") != "0": alcove_panelling()

def alcove_panelling():
    """(2026-12-04) Panelling on the alcove's side wall (y = BD, from the window wall's face _X0 to the bookcase,
    BOOK_DX), framing the calendar and the lantern: a skirting, a low fielded panel under a chair rail, a tall
    opening round the calendar and the lantern (plain wall inside, a bead moulding round it, so the calendar hangs
    flat on the wall), and a short fielded panel above, under a capping rail. Stiles run up both ends."""
    if "bookcase_wood" in globals():
        MZ, MX = bookcase_wood("bookwood_panel_z", "z"), bookcase_wood("bookwood_panel_x", "x")
    else: MZ, MX = WZ, WX
    u0, u1, F = _X0, BOOK_DX, BD                      # the wall, along x, and its face
    T_ = 0.018                                        # how far the frame stands off the wall
    SW = 0.07                                         # stile width
    Z = dict(skirt=0.14, chair0=0.86, chair1=0.93, mid1=1.0, top0=2.58, top1=2.66, cap0=3.24, cap1=3.32)
    def B(name, xa, xb, ya, yb, za, zb, m, bv=0.003): return add("walls", box("alc_" + name, xa, xb, ya, yb, za, zb, m, bv))
    B("skirt", u0, u1, F, F + 0.022, 0.0, Z["skirt"], MX, 0.004)
    B("skirt_cap", u0, u1, F, F + 0.03, Z["skirt"] - 0.012, Z["skirt"] + 0.008, MX, 0.006)
    for xa in (u0, u1 - SW):
        B("stile", xa, xa + SW, F, F + T_, Z["skirt"], Z["cap0"], MZ)
    B("rail", u0 + SW, u1 - SW, F, F + T_, Z["skirt"], Z["skirt"] + 0.06, MX)
    B("chair", u0, u1, F, F + 0.034, Z["chair0"], Z["chair1"], MX, 0.008)                  # the chair rail
    B("chair_b", u0, u1, F, F + 0.024, Z["chair1"], Z["chair1"] + 0.02, MX, 0.004)
    B("rail", u0 + SW, u1 - SW, F, F + T_, Z["chair1"] + 0.02, Z["mid1"], MX)
    B("rail", u0 + SW, u1 - SW, F, F + T_, Z["top0"], Z["top1"], MX)
    B("cap", u0, u1, F, F + 0.036, Z["cap0"], Z["cap1"], MX, 0.008)                         # the capping rail
    B("cap_b", u0, u1, F, F + 0.026, Z["cap0"] - 0.022, Z["cap0"], MX, 0.004)
    def opening(za, zb, fielded):
        a, b = u0 + SW, u1 - SW
        for xa, xb, z0, z1, m in ((a, a + 0.014, za, zb, MZ), (b - 0.014, b, za, zb, MZ), (a, b, za, za + 0.014, MX), (a, b, zb - 0.014, zb, MX)):
            B("mould", xa, xb, F, F + T_ + 0.004, z0, z1, m, 0.005)                          # the bead round the opening
        if fielded:
            B("ground", a, b, F, F + 0.004, za, zb, MZ, 0.0)
            B("field", a + 0.045, b - 0.045, F, F + 0.014, za + 0.045, zb - 0.045, MZ, 0.011)
    opening(Z["skirt"] + 0.06, Z["chair0"], True)
    opening(Z["mid1"], Z["top0"], False)
    opening(Z["top1"], Z["cap0"] - 0.022, True)
