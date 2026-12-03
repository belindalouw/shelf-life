# Shelf decor: bought models (blender/decor/) made into small pieces that stand on the bookshelves between the books.
#   blender -b -P shelfdecor.py -- "<abs Windows path of nook/>" [samples] [key ...]
# Each piece is imported, its textures hooked up, turned and scaled to stand on a shelf (base at z=0, centred on x and
# y, its face to +y, the room), decimated, unwrapped once and baked to one texture: its own colour with its own shading
# (occlusion under a soft light from above, no room). The page lights it from the shelf-light map like the books, so a
# piece looks right wherever it is put. Writes nook/props/: shelfdecor.glb (one mesh s_<key> per piece),
# <key>_s.webp (its texture), <key>_thumb.webp (its card picture) and shelfdecor.json (keys, labels, sizes).
import bpy, bmesh, os, sys, math, json, glob
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "decor")
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else os.path.join(HERE, "..", "nook")
SAMPLES = int(argv[1]) if len(argv) > 1 else 128
ONLY = argv[2:]
PD = os.path.join(OUT, "props"); os.makedirs(os.path.join(PD, "_sd"), exist_ok=True)   # _sd/: each piece on its own, merged at the end

def P(*a): return os.path.join(D, *a)

# key, label, category, card line, source, target size: ("h", metres tall) or ("w", metres long), turn (deg about z)
ITEMS = [
    ("astrolabe", "Brass astrolabe", "shelf", "Rings of the heavens on a turned stand", P("astrolabe", "Astrolabe.fbx"), ("h", 0.235), 180),
    ("candles", "Candle holders", "shelf", "A pair of tall tapers in their dishes", P("Candles", "Candle_Holder_Set.blend"), ("h", 0.17), 180),
    ("clock", "Compass clock", "shelf", "A pocket watch hung over a compass", P("clock", "Antique+Desk+Compass+Clock.fbx"), ("h", 0.225), 180),
    ("orb_night", "Night-sky orb", "shelf", "A nebula caught in glass, on dark iron", P("magic spheres", "x", "1", "base_basic_pbr.glb"), ("h", 0.175), 180),
    ("orb_violet", "Starlit orb", "shelf", "Violet glass full of drifting stars", P("magic spheres", "x", "2", "base_basic_pbr.glb"), ("h", 0.17), 180),
    ("orb_opal", "Opal orb", "shelf", "Sea-glass blue on a gilt claw stand", P("magic spheres", "x", "3", "base_basic_pbr.glb"), ("h", 0.17), 180),
    ("orb_quartz", "Quartz orb", "shelf", "Clouded crystal on a carved stand", P("magic spheres", "x", "4", "base_basic_pbr.glb"), ("h", 0.17), 180),
    ("dragon", "Sleeping dragon", "shelf", "Bronze, curled asleep on its rock", P("dragon", "Bronze+dragon+sleeping+on+stone.stl"), ("h", 0.15), 180),
    ("bookend_queen", "Queen bookend", "shelf", "A black chess queen to hold a row upright", P("bookends", "x", "THRE2248.FBX"), ("h", 0.19), 180),
    ("bookend_king", "King bookend", "shelf", "Her king, to stand at the row's other end", P("bookends", "x", "THRE2248.FBX"), ("h", 0.19), 180),
    ("frame", "Gothic frame", "shelf", "Dawn over the castle, in skulls and dragons", P("picture frame", "x", "frame (306).glb"), ("h", 0.255), 180),
    ("vase", "Bronze vase", "shelf", "Tall and dark, its glaze worn at the lip", P("vase", "x", "VaseV2_FBX.FBX"), ("h", 0.21), 180),
    ("ivy", "Trailing ivy", "plant", "English ivy spilling from its pot", P("plants", "garden", "Vertical garden 121023 OBJ", "Vertical garden 121023.obj"), ("h", 0.22), 180),
    # (its FBX is too old a version for Blender's importer: the OBJ beside it. Not "hourglass": that's the reading
    # timer's key, props.py, and the pieces' files share nook/props/)
    ("sandglass", "Glass hourglass", "shelf", "Sand slipping between two glass bulbs", P("hourglass", "x", "obj", "sandglass_02.obj"), ("h", 0.20), 180),
]
TRIS = {"dragon": 14000, "ivy": 22000, "frame": 20000, "bookend_queen": 8000, "bookend_king": 8000}   # about this many triangles (others: 9000)
# pieces with clear glass: the faces of this material become a mesh of their own, g_<key>, with no texture (the page
# draws it as glass, over the piece); the rest is baked as usual, seen through it
GLASS = {"sandglass": "glass_Mat"}
GLASS_TRIS = 5000
OUTSIDE = {"sandglass"}                                        # modelled inside out: its faces turned to face outward (the page draws front faces only)
RES = {"candles": 512, "vase": 512}                            # texture size (others: 1024)
IVY_HANG = 0.20                                                # how far the ivy trails below the shelf it stands on
BODY_Z = {}                                                    # a piece whose trails hang below its foot: where its foot is

sc = bpy.context.scene
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    global sc; sc = bpy.context.scene

def load(path):
    before = set(bpy.data.objects)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".blend":
        with bpy.data.libraries.load(path) as (src, dst): dst.objects = src.objects
        for o in dst.objects:
            if o and o.type == "MESH": sc.collection.objects.link(o)
    elif ext == ".fbx": bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".glb": bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".stl": bpy.ops.wm.stl_import(filepath=path)
    elif ext == ".obj": bpy.ops.wm.obj_import(filepath=path)
    return [o for o in bpy.data.objects if o not in before]

def find_file(folder, name):
    """A texture the model names by a path from the artist's machine: look for its file name under the item's folder."""
    want = os.path.basename(name.replace("\\", "/")).lower()
    for f in glob.glob(os.path.join(folder, "**", "*"), recursive=True):
        if os.path.basename(f).lower() == want: return f
    return None

def principled(m):
    if not m.use_nodes: m.use_nodes = True
    return next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)

def set_base(m, img_path, uvname="UVMap"):
    """Give a material its colour map (and nothing else that the bake would need)."""
    m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial"); bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bs.outputs[0], out.inputs[0])
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(img_path, check_existing=True)
    uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = uvname
    nt.links.new(uv.outputs[0], t.inputs[0]); nt.links.new(t.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.5
    return bs

def proc_mat(name, col, rough=0.5, metal=0.0, patina=None):
    """A procedural material (for the STL dragon): colour, and optionally a verdigris patina in the crevices."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; bs = principled(m)
    bs.inputs["Base Color"].default_value = (*col, 1); bs.inputs["Roughness"].default_value = rough; bs.inputs["Metallic"].default_value = metal
    if patina:
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = patina[1]; ao.samples = 16
        ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.color_ramp.elements[0].position = 0.35; ramp.color_ramp.elements[1].position = 0.85
        mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"
        nt.links.new(ao.outputs["AO"], ramp.inputs[0]); nt.links.new(ramp.outputs[0], mix.inputs["Factor"])
        mix.inputs["A"].default_value = (*patina[0], 1); mix.inputs["B"].default_value = (*col, 1)
        nt.links.new(mix.outputs["Result"], bs.inputs["Base Color"])
    return m

def fix_textures(objs, folder):
    """Re-point every image the model names to the file under its folder; plain colour where nothing is found."""
    for o in objs:
        for s in o.material_slots:
            m = s.material
            if not m or not m.use_nodes: continue
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image and not n.image.packed_file and not os.path.exists(bpy.path.abspath(n.image.filepath)):
                    f = find_file(folder, n.image.filepath or n.image.name)
                    if f: n.image.filepath = f; n.image.reload()

def uv_unify(o):
    """One source UV layer called UVMap (the joined mesh keeps them matched by name)."""
    me = o.data
    if not me.uv_layers: me.uv_layers.new(name="UVMap")
    for l in list(me.uv_layers)[1:]: me.uv_layers.remove(l)
    me.uv_layers[0].name = "UVMap"
    for s in o.material_slots:                       # every colour map reads that layer explicitly
        m = s.material
        if not m or not m.use_nodes: continue
        nt = m.node_tree
        for n in [n for n in nt.nodes if n.type == "TEX_IMAGE" and not n.inputs[0].is_linked]:
            uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = "UVMap"; nt.links.new(uv.outputs[0], n.inputs[0])

def join_all(objs, name):
    meshes = [o for o in objs if o.type == "MESH"]
    dg = bpy.context.evaluated_depsgraph_get()
    for o in meshes:                                  # world transform (parents, FBX units) baked into the vertices
        mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        uv_unify(o)
    for o in objs:
        if o.type != "MESH":
            try: bpy.data.objects.remove(o, do_unlink=True)
            except ReferenceError: pass
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes: o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1: bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active; o.name = o.data.name = name
    return o

def bbox(o):
    vs = [o.matrix_world @ v.co for v in o.data.vertices]
    return Vector([min(v[i] for v in vs) for i in range(3)]), Vector([max(v[i] for v in vs) for i in range(3)])

# ---------------------------------------------------------------- per-model preparation (returns the meshes to join)
def prep(key, path):
    folder = os.path.dirname(path)
    objs = load(path)
    if key == "astrolabe":
        tex = os.path.join(D, "astrolabe", "x")
        for o in objs:
            for s in o.material_slots:
                if s.material: set_base(s.material, os.path.join(tex, f"LowPolyUpdate5_{s.material.name.split('.')[0]}_BaseColor.png"))
    elif key == "candles":
        tex = os.path.join(D, "Candles", "x", "TEXTURES")
        for o in objs:
            n = "02" if o.name.endswith("02") else "01"
            m = bpy.data.materials.new("candle_" + n); o.data.materials.clear(); o.data.materials.append(m)
            set_base(m, os.path.join(tex, f"Texture_{n}", "Candle_Holder_low_DefaultMaterial_BaseColor.png"))
        # the pair stands close, the second a little behind and beside the first (the set lays them out far apart);
        # behind is +y here, before the piece is turned to face the room
        a, b = sorted([o for o in objs if o.type == "MESH"], key=lambda o: bbox(o)[0].x)
        (alo, ahi), (blo, bhi) = bbox(a), bbox(b); wa = ahi.x - alo.x
        b.location.x += ((alo.x + ahi.x)/2 + 0.66*wa) - (blo.x + bhi.x)/2
        b.location.y += ((alo.y + ahi.y)/2 + 0.62*wa) - (blo.y + bhi.y)/2
    elif key == "clock":
        tex = os.path.join(D, "clock", "x", "Textures", "2K", "ADCC_Mat_BaseColor.png")
        for o in list(objs):
            if o.name.startswith("ADCC_Glass"): bpy.data.objects.remove(o, do_unlink=True); objs.remove(o); continue
            for s in o.material_slots:
                if s.material: set_base(s.material, tex)
    elif key == "dragon":
        o = next(o for o in objs if o.type == "MESH")
        o.data.materials.clear(); o.data.materials.append(proc_mat("bronze", (0.30, 0.17, 0.07), 0.4, 0.0, ((0.14, 0.24, 0.18), 0.03)))
        # the rock it sleeps on: the loose part reaching lowest
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
        parts = [p for p in bpy.context.selected_objects]
        if len(parts) == 1:   # one piece: the rock is the bottom of it, so the lowest part of the height goes to stone
            m = o.data.materials[0]; nt = m.node_tree; bs = principled(m); src = bs.inputs["Base Color"].links[0].from_socket
            tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ"); mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["From Min"].default_value = 0.16; mr.inputs["From Max"].default_value = 0.30
            mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.inputs["A"].default_value = (0.17, 0.16, 0.14, 1)
            nt.links.new(tc.outputs["Generated"], sep.inputs[0]); nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
            nt.links.new(mr.outputs[0], mix.inputs["Factor"]); nt.links.new(src, mix.inputs["B"]); nt.links.new(mix.outputs["Result"], bs.inputs["Base Color"])
        if len(parts) > 1:
            rock = max(parts, key=lambda p: (bbox(p)[1] - bbox(p)[0]).x * (bbox(p)[1] - bbox(p)[0]).y - bbox(p)[0].z)
            rock.data.materials.clear(); rock.data.materials.append(proc_mat("stone", (0.20, 0.19, 0.17), 0.9, 0.0, ((0.10, 0.10, 0.09), 0.04)))
        print(f"  dragon: {len(parts)} loose parts", flush=True)
        objs = parts
    elif key == "rose":
        fix_textures(objs, os.path.dirname(folder))
        for o in objs:
            for s in o.material_slots:
                m = s.material
                if m and not any(n.type == "TEX_IMAGE" for n in m.node_tree.nodes):
                    f = find_file(os.path.dirname(folder), ("Mesh1" if o.name.startswith("Mesh1") else "Mesh2") + " Color.jpg")
                    if f: set_base(m, f)
    elif key == "ivy":
        # The garden is five hanging columns of pots; the ivy (one mesh per column) trails from the top pot of its
        # column. Take the highest ivy, the pot it grows from, that pot's soil, and the ivy round the pot (none below
        # its foot: the piece stands on a shelf). The OBJ has no texture links, so the maps are given by hand.
        T = os.path.join(D, "plants", "garden", "Vertical garden 121023 Texture")
        ivy = max([o for o in objs if o.name.startswith("Hedera")], key=lambda o: bbox(o)[1].z)
        ilo, ihi = bbox(ivy)
        pots = [o for o in objs if o.name.startswith(("POT", "FLOWER_POT")) and ilo.y < ((bbox(o)[0] + bbox(o)[1])/2).y < ihi.y]
        pot = max(pots, key=lambda o: bbox(o)[1].z)
        lo, hi = bbox(pot); c = (lo + hi)/2; r = max(hi.x - lo.x, hi.y - lo.y)/2
        soil = [o for o in objs if o.name.startswith("soil") and (((bbox(o)[0] + bbox(o)[1])/2 - c).xy.length < r)
                and lo.z < bbox(o)[0].z < hi.z + 1]
        bm = bmesh.new(); bm.from_mesh(ivy.data); mw = ivy.matrix_world
        ph = hi.z - lo.z                                                 # (and its trails, down past the pot's foot)
        gone = [v for v in bm.verts if not (((mw @ v.co).z > lo.z + 0.12*ph and ((mw @ v.co).xy - c.xy).length < r*1.75 and (mw @ v.co).z < hi.z + 2.2*r)
                                            or (lo.z - 2.6*ph < (mw @ v.co).z <= lo.z + 0.12*ph and ((mw @ v.co).xy - c.xy).length < r*1.5))]
        bmesh.ops.delete(bm, geom=gone, context="VERTS"); bm.to_mesh(ivy.data); bm.free()
        for o, f in [(pot, "concrete texture 11112021 1.jpg"), (ivy, "TEXTURE Ivy 02102020 1.jpg")] + [(s, "soil.jpg") for s in soil]:
            m = bpy.data.materials.new("ivy_" + o.name); o.data.materials.clear(); o.data.materials.append(m)
            bs = set_base(m, os.path.join(T, f))
            if o is ivy:   # the leaf map is one leaf on white, and much of the mesh reads the white: make that leaf green
                nt = m.node_tree; t = next(n for n in nt.nodes if n.type == "TEX_IMAGE")
                bw = nt.nodes.new("ShaderNodeRGBToBW"); mr = nt.nodes.new("ShaderNodeMapRange"); mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"
                mr.inputs["From Min"].default_value = 0.50; mr.inputs["From Max"].default_value = 0.82
                mr.inputs["To Min"].default_value = 1.0; mr.inputs["To Max"].default_value = 0.0
                nt.links.new(t.outputs["Color"], bw.inputs[0]); nt.links.new(bw.outputs[0], mr.inputs["Value"])
                nt.links.new(mr.outputs[0], mix.inputs["Factor"]); mix.inputs["A"].default_value = (0.045, 0.10, 0.035, 1)
                nt.links.new(t.outputs["Color"], mix.inputs["B"]); nt.links.new(mix.outputs["Result"], bs.inputs["Base Color"])
        keep = [pot, ivy] + soil
        BODY_Z["ivy"] = lo.z
        print(f"  ivy: {ivy.name} over {pot.name}, {len(soil)} soil, {len(ivy.data.polygons)} ivy faces kept", flush=True)
        for o in objs:
            if o not in keep: bpy.data.objects.remove(o, do_unlink=True)
        objs = keep
    elif key in ("bookend_queen", "bookend_king"):
        # the pair in one file: a chess piece and its bracket each; the queen stands on the left (-x), the king right
        meshes = [o for o in objs if o.type == "MESH"]
        for o in meshes:
            mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
        # (its object names mislead: each side's two meshes are a chess piece and an L bracket, told apart by material)
        cx = lambda o: ((bbox(o)[0] + bbox(o)[1])/2).x
        side = [o for o in meshes if (cx(o) < 0) == (key == "bookend_queen")]
        base = next(o for o in side if any(s_.material and s_.material.name.endswith("#26") for s_ in o.material_slots))
        piece = next(o for o in side if o is not base)
        keep = [piece, base]
        for o in objs:
            if o not in keep: bpy.data.objects.remove(o, do_unlink=True)
        piece.data.materials.clear(); piece.data.materials.append(proc_mat("chess_black", (0.035, 0.033, 0.032), 0.35, 0.0, ((0.012, 0.012, 0.012), 0.01)))
        base.data.materials.clear(); base.data.materials.append(proc_mat("bracket_black", (0.05, 0.048, 0.046), 0.5))
        objs = keep
    elif key == "frame":
        # the frame's own picture is a grey card: a print of the castle at dawn goes in front of it, just behind the
        # carving (its edges hidden under the frame's inner lip). The file faces -y.
        o = next(o for o in objs if o.type == "MESH")
        mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        lo, hi = bbox(o); c = (lo + hi)/2; vs = [v.co for v in o.data.vertices]
        mid = [v for v in vs if abs(v.x - c.x) < 0.06*(hi.x - lo.x) and abs(v.z - c.z) < 0.06*(hi.z - lo.z)]
        card_y = min(v.y for v in mid)                                    # the grey card's face
        proud = [v for v in vs if v.y < card_y - 0.002]                   # the carving, standing in front of it
        def inner(axis, lo_, hi_, mid_, band, bmid):
            row = [v for v in proud if abs(getattr(v, band) - bmid) < 0.02*(hi.z - lo.z)]
            left = max((getattr(v, axis) for v in row if getattr(v, axis) < mid_), default=lo_)
            right = min((getattr(v, axis) for v in row if getattr(v, axis) > mid_), default=hi_)
            return left, right
        x0, x1 = inner("x", lo.x, hi.x, c.x, "z", c.z); z0, z1 = inner("z", lo.z, hi.z, c.z, "x", c.x)
        m = 0.012                                                         # under the lip all round
        bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
        q = [bm.verts.new((x, card_y - 0.0015, z)) for x, z in ((x0 - m, z0 - m), (x1 + m, z0 - m), (x1 + m, z1 + m), (x0 - m, z1 + m))]
        f = bm.faces.new(q)
        for l in f.loops: l[uvl].uv = ((l.vert.co.x - (x0 - m))/(x1 - x0 + 2*m), (l.vert.co.z - (z0 - m))/(z1 - z0 + 2*m))
        pr = bpy.data.objects.new("print", bpy.data.meshes.new("print")); bm.to_mesh(pr.data); bm.free(); sc.collection.objects.link(pr)
        mp = bpy.data.materials.new("print_dawn"); pr.data.materials.append(mp)
        set_base(mp, os.path.join(D, "picture frame", "x", "print_dawn.png"))
        print(f"  frame: opening {x1 - x0:.3f} x {z1 - z0:.3f} of {hi.x - lo.x:.3f} x {hi.z - lo.z:.3f}", flush=True)
        objs = [o, pr]
    elif key == "vase":
        fix_textures(objs, os.path.join(D, "vase", "x"))
        for o in objs:
            for s_ in o.material_slots:
                if s_.material: set_base(s_.material, os.path.join(D, "vase", "x", "Textures", "Vase_02_bcolor.png"))
    elif key == "sandglass":
        # two clear bulbs and the sand in them, no frame: the sand gets its colour map; the glass is made glass for
        # the card picture (on the shelves the page draws it)
        tex = os.path.join(D, "hourglass", "x", "tex", "Tex_Metal_Rough")
        for o in objs:
            for s_ in o.material_slots:
                m = s_.material
                if not m: continue
                if m.name.startswith("sand"): set_base(m, os.path.join(tex, "sand_Mat_baseColor.png"))
                else:
                    bs = principled(m)
                    bs.inputs["Base Color"].default_value = (1, 1, 1, 1); bs.inputs["Roughness"].default_value = 0.04
                    bs.inputs["Transmission Weight"].default_value = 1.0; bs.inputs["IOR"].default_value = 1.5
        # the sand is its two piles and some fifteen thousand loose grains, each a tenth of a millimetre across on the
        # shelf (and decimated, every loose part, piles too, came down to one triangle): the grains go, the piles stay
        for o in objs:
            if o.type != "MESH": continue
            sand = {i for i, s_ in enumerate(o.material_slots) if s_.material and s_.material.name.startswith("sand")}
            bm = bmesh.new(); bm.from_mesh(o.data)
            vs = {v for f in bm.faces if f.material_index in sand for v in f.verts}
            seen, gone, piles = set(), [], 0
            for v in vs:
                if v in seen: continue
                comp, st = [], [v]; seen.add(v)
                while st:
                    x = st.pop(); comp.append(x)
                    for e in x.link_edges:
                        y = e.other_vert(x)
                        if y not in seen and y in vs: seen.add(y); st.append(y)
                if len(comp) <= 100: gone += comp
                else: piles += 1
            bmesh.ops.delete(bm, geom=gone, context="VERTS"); bm.to_mesh(o.data); bm.free()
            print(f"  sandglass: {piles} piles kept, {len(gone)} grain vertices dropped", flush=True)
    else:   # the orbs: glTF with their maps packed in
        pass
    return [o for o in objs if o.name in bpy.data.objects]

def lay_flat(o):
    """The rose lies on the shelf: its stem along x, turned about the stem so it lies lowest (leaves flat)."""
    lo, hi = bbox(o); ext = hi - lo
    ax = max(range(3), key=lambda i: ext[i])                  # the stem's axis
    if ax == 2: o.matrix_world = Matrix.Rotation(math.pi/2, 4, "Y") @ o.matrix_world
    elif ax == 1: o.matrix_world = Matrix.Rotation(math.pi/2, 4, "Z") @ o.matrix_world
    best = None
    for k in range(24):
        R = Matrix.Rotation(2*math.pi*k/24, 4, "X")
        vs = [(R @ o.matrix_world) @ v.co for v in list(o.data.vertices)[::7]]
        h = max(v.z for v in vs) - min(v.z for v in vs)
        if best is None or h < best[0]: best = (h, R)
    o.matrix_world = best[1] @ o.matrix_world

def body_box(o, zfoot=None):
    """Its bounds, leaving out anything hanging below its foot (the ivy's trails)."""
    vs = [o.matrix_world @ v.co for v in o.data.vertices]
    if zfoot is not None: vs = [v for v in vs if v.z >= zfoot - 1e-5]
    return Vector([min(v[i] for v in vs) for i in range(3)]), Vector([max(v[i] for v in vs) for i in range(3)])

def normalise(o, size, turn, zfoot=None):
    o.matrix_world = Matrix.Rotation(math.radians(turn), 4, "Z") @ o.matrix_world
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    lo, hi = body_box(o, zfoot); kind, v = size
    s = v/(hi.z - lo.z) if kind == "h" else v/(hi.x - lo.x)
    c = Vector(((lo.x + hi.x)/2, (lo.y + hi.y)/2, lo.z))
    o.data.transform(Matrix.Scale(s, 4) @ Matrix.Translation(-c))
    o.data.update()

def lean_back(o, deg):
    """Tipped back about its foot (the frame, propped against the back of the shelf), then stood up again."""
    o.data.transform(Matrix.Rotation(math.radians(deg), 4, "X"))
    lo, hi = bbox(o); o.data.transform(Matrix.Translation((-(lo.x + hi.x)/2, -(lo.y + hi.y)/2, -lo.z))); o.data.update()

def drape(o, hang):
    """The ivy's trails brought forward over the shelf's front edge and hanging down in front of it: its leaves near
    the foot creep forward along the shelf, and everything below the foot hangs in a curtain clear of the lip (the
    piece's front stands at the line of the spines, 3 cm behind the lip). Only the ivy moves, never the pot."""
    me = o.data
    ivy = {i for i, s_ in enumerate(o.material_slots) if s_.material and s_.material.name.startswith("ivy_Hedera")}
    bm = bmesh.new(); bm.from_mesh(me)
    moving = {v for f in bm.faces if f.material_index in ivy for v in f.verts}
    body = [v.co for v in bm.verts if v.co.z >= 0 and v not in moving] + [v.co for v in moving if v.co.z >= 0.03]
    front = max(v.y for v in body); hw = (max(v.x for v in body) - min(v.x for v in body))/2
    bmesh.ops.delete(bm, geom=[v for v in moving if v.co.z < -hang], context="VERTS")
    yt = front + 0.06
    for v in bm.verts:
        if v not in moving or v.co.z >= 0.03: continue
        t = min(1.0, (0.03 - v.co.z)/0.03); t = t*t*(3 - 2*t)
        v.co.y = max(v.co.y, v.co.y + (yt - v.co.y)*t)
        v.co.x = max(-hw - 0.02, min(hw + 0.02, v.co.x))
    bm.to_mesh(me); bm.free(); me.update()

def split_glass(o, prefix, name):
    """The faces of the glass material taken off into their own object (same place, same space)."""
    idx = [i for i, s_ in enumerate(o.material_slots) if s_.material and s_.material.name.startswith(prefix)]
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="DESELECT")
    for i in idx: o.active_material_index = i; bpy.ops.object.material_slot_select()
    bpy.ops.mesh.separate(type="SELECTED"); bpy.ops.object.mode_set(mode="OBJECT")
    g = next(x for x in bpy.context.selected_objects if x is not o)
    g.name = g.data.name = name
    return g

def decimate(o, target):
    n = sum(len(p.vertices) - 2 for p in o.data.polygons)
    if n > target:
        md = o.modifiers.new("dec", "DECIMATE"); md.ratio = target/n; md.use_collapse_triangulate = True
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=md.name)
    for p in o.data.polygons: p.use_smooth = True
    return n, sum(len(p.vertices) - 2 for p in o.data.polygons)

def smart_uv(o):
    me = o.data
    uv = me.uv_layers.get("bake") or me.uv_layers.new(name="bake"); me.uv_layers.active = uv
    if "UVMap" in me.uv_layers: me.uv_layers["UVMap"].active_render = True
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, scale_to_bounds=False)
    bpy.ops.uv.pack_islands(margin=0.006, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")

def favour(o, mat_prefix, k):
    """More of the texture for the faces of one material (the frame's picture: by area it is a sliver of the carving,
    so it would come out blurred): its island grown k times, then everything packed again."""
    idx = {i for i, s_ in enumerate(o.material_slots) if s_.material and s_.material.name.startswith(mat_prefix)}
    bm = bmesh.new(); bm.from_mesh(o.data); uvl = bm.loops.layers.uv["bake"]
    loops = [l for f in bm.faces if f.material_index in idx for l in f.loops]
    if loops:
        cu = sum((l[uvl].uv for l in loops), Vector((0, 0)))/len(loops)
        for l in loops: l[uvl].uv = cu + (l[uvl].uv - cu)*k
    bm.to_mesh(o.data); bm.free()
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(margin=0.006, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")

def gpu():
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA"):
            try: pr.compute_device_type = kind; pr.get_devices(); break
            except TypeError: continue
        for dv in pr.devices: dv.use = True
        sc.cycles.device = "GPU"
    except Exception as e: print("  (cpu)", e)

def soft_world(strength=1.0):
    """Even light from everywhere, a little stronger from above: occlusion and gentle top light, no direction."""
    w = bpy.data.worlds.new("soft"); sc.world = w; w.use_nodes = True; nt = w.node_tree
    bg = nt.nodes["Background"]; tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mth = nt.nodes.new("ShaderNodeMath"); mth.operation = "MULTIPLY_ADD"; mth.inputs[1].default_value = 0.35; mth.inputs[2].default_value = 0.75
    nt.links.new(tc.outputs["Generated"], sep.inputs[0]); nt.links.new(sep.outputs["Z"], mth.inputs[0])
    m2 = nt.nodes.new("ShaderNodeMath"); m2.operation = "MULTIPLY"; m2.inputs[1].default_value = strength
    nt.links.new(mth.outputs[0], m2.inputs[0]); nt.links.new(m2.outputs[0], bg.inputs["Strength"])
    bg.inputs["Color"].default_value = (1, 1, 1, 1)

def bake_colour(o, res, path):
    """Its colour with its own shading, into the bake UVs. Metal is baked as its colour (no reflections to bake)."""
    saved = []
    for s in o.material_slots:
        bs = principled(s.material) if s.material else None
        if bs:
            for k in ("Metallic", "Transmission Weight", "Coat Weight", "Specular IOR Level"):
                if k in bs.inputs and not bs.inputs[k].is_linked: saved.append((bs.inputs[k], bs.inputs[k].default_value)); bs.inputs[k].default_value = 0.0
                elif k in bs.inputs:
                    l = bs.inputs[k].links[0]; saved.append((bs.inputs[k], l.from_socket)); s.material.node_tree.links.remove(l); bs.inputs[k].default_value = 0.0
    img = bpy.data.images.new("bk_" + o.name, res, res, float_buffer=True)
    added = []
    for s in o.material_slots:
        nt = s.material.node_tree; n = nt.nodes.new("ShaderNodeTexImage"); n.image = img
        for x in nt.nodes: x.select = False
        n.select = True; nt.nodes.active = n; added.append((nt, n))
    bk = sc.render.bake; bk.use_pass_direct = bk.use_pass_indirect = True; bk.use_pass_diffuse = bk.use_pass_emit = True
    bk.use_pass_glossy = False; bk.use_pass_transmission = False
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.bake(type="COMBINED", margin=8, use_clear=True)
    for nt, n in added: nt.nodes.remove(n)
    for sock, v in saved:
        if isinstance(v, bpy.types.NodeSocket): sock.node.id_data.links.new(v, sock)
        else: sock.default_value = v
    sc.render.image_settings.file_format = "WEBP"; sc.render.image_settings.quality = 84; sc.render.image_settings.color_mode = "RGB"
    img.save_render(path, scene=sc)

def thumb(o, path, also=()):
    """The card picture: studio-lit, its own (glossy) materials, transparent. also: more of it to frame (its glass)."""
    sc.render.film_transparent = True
    sc.render.resolution_x = sc.render.resolution_y = 256; sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "WEBP"; sc.render.image_settings.color_mode = "RGBA"; sc.render.image_settings.quality = 88
    sc.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.05, 0.04, 0.035, 1)
    bbs = [bbox(x) for x in (o, *also)]
    lo = Vector([min(b[0][i] for b in bbs) for i in range(3)]); hi = Vector([max(b[1][i] for b in bbs) for i in range(3)])
    c = (lo + hi)/2; r = (hi - lo).length/2
    cd = bpy.data.cameras.new("tcam"); cd.angle = math.radians(26)
    cam = bpy.data.objects.new("tcam", cd); sc.collection.objects.link(cam); sc.camera = cam
    d = Vector((-0.35, -1.0, -0.42)).normalized()                 # from the room (+y), a little above and to the right
    cam.location = c - d*(r/math.sin(cd.angle/2)*1.02); cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    Z = Vector((0, 0, 1)); right = d.cross(Z).normalized(); lights = []
    for nm, col, v, k in (("key", (1.0, 0.86, 0.70), -d*0.6 - right*0.7 + Z*0.8, 55), ("fill", (0.75, 0.80, 1.0), -d*0.8 + right*0.9 + Z*0.15, 14),
                          ("rim", (1.0, 0.80, 0.60), d*0.9 + right*0.2 + Z*0.6, 40)):
        l = bpy.data.lights.new("t_" + nm, "AREA"); l.color = col; lo_ = bpy.data.objects.new("t_" + nm, l); sc.collection.objects.link(lo_)
        lo_.location = c + v.normalized()*r*3.2; l.size = r*1.6; l.energy = k*(r*3.2)**2
        lo_.rotation_euler = (c - lo_.location).to_track_quat("-Z", "Y").to_euler(); lights.append(lo_)
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)
    for x in lights + [cam]: bpy.data.objects.remove(x, do_unlink=True)
    sc.render.film_transparent = False

# ---------------------------------------------------------------- run
manifest_path = os.path.join(PD, "shelfdecor.json")
old = {m["key"]: m for m in json.load(open(manifest_path))["items"]} if os.path.exists(manifest_path) else {}
done = {}
for key, label, cat, sub, path, size, turn in ITEMS:
    if ONLY and key not in ONLY: continue
    reset(); gpu()
    sc.render.engine = "CYCLES"; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True
    sc.view_settings.view_transform = "Standard"
    print(f"{key}: importing", flush=True)
    o = join_all(prep(key, path), "s_" + key)
    if key == "rose": lay_flat(o)
    normalise(o, size, turn, BODY_Z.get(key))
    if key == "frame": lean_back(o, 11)
    lo, hi = body_box(o, 0.0 if key in BODY_Z else None)       # its footprint on the shelf (the page spaces books by it)
    if key == "ivy": drape(o, IVY_HANG)
    glass = split_glass(o, GLASS[key], "g_" + key) if key in GLASS else None
    n0, n1 = decimate(o, TRIS.get(key, 9000))
    if glass: print(f"  glass: {decimate(glass, GLASS_TRIS)} tris", flush=True)
    if key in OUTSIDE:                                       # (its glass is drawn from both sides: either way round)
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.normals_make_consistent(inside=False); bpy.ops.object.mode_set(mode="OBJECT")
    smart_uv(o)
    if key == "frame": favour(o, "print_dawn", 6.0)
    soft_world()
    if glass: glass.hide_render = True                      # (the sand is baked in the open: the page's glass goes over it)
    bake_colour(o, RES.get(key, 1024), os.path.join(PD, key + "_s.webp"))
    if glass: glass.hide_render = False
    thumb(o, os.path.join(PD, key + "_thumb.webp"), [glass] if glass else [])
    done[key] = {"key": key, "label": label, "cat": cat, "sub": sub, "w": round(hi.x - lo.x, 4), "d": round(hi.y - lo.y, 4), "h": round(hi.z - lo.z, 4)}
    # keep the finished mesh (bake UVs only, no materials) for the export; its glass, plain geometry
    me = o.data
    for l in [l for l in me.uv_layers if l.name != "bake"]: me.uv_layers.remove(l)
    me.materials.clear()
    if glass:
        for l in list(glass.data.uv_layers): glass.data.uv_layers.remove(l)
        glass.data.materials.clear()
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True)
    if glass: glass.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(PD, "_sd", key + ".glb"), export_format="GLB", use_selection=True,
                              export_materials="NONE", export_apply=True, export_texcoords=True, export_normals=False, export_yup=True)
    print(f"{key}: {n0} -> {n1} tris, {done[key]['w']} x {done[key]['d']} x {done[key]['h']} m", flush=True)

# one GLB of every piece: the per-piece files merged (so a single piece can be redone on its own)
reset()
items = []
for key, *_ in ITEMS:
    f = os.path.join(PD, "_sd", key + ".glb")
    if not os.path.exists(f) or (key not in done and key not in old): continue
    bpy.ops.import_scene.gltf(filepath=f)
    items.append(done.get(key) or old[key])
for o in sc.objects: o.select_set(o.type == "MESH")
bpy.ops.export_scene.gltf(filepath=os.path.join(PD, "shelfdecor.glb"), export_format="GLB", use_selection=True,
                          export_materials="NONE", export_apply=True, export_texcoords=True, export_normals=False, export_yup=True)
json.dump({"items": items}, open(manifest_path, "w"), indent=1)
print("exported shelf decor:", [i["key"] for i in items], flush=True)
