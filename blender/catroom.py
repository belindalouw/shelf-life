# The companion rendered with Cycles inside the real room. nook.py builds the room as for its finished render; then,
# in place of that render, the cat is dropped in, posed and placed as the web room shows it and seen through the web
# capture's own camera, and one still is rendered per shot. It's the ground truth for how the cat should look in that
# light (its exposure in nook/avatars/cat.js was matched to it). The banker's lamp light is switched off, as in the live
# room's bake (the page leaves the lamp off the side table).
#
#   LOOK=gothic MATS=scanned PROPS=table_rickety,mug_coffee,hourglass \
#   CATGLB=<abs path>/nook/avatars/cat.glb CATOUT=<abs dir> [CATSHOTS=<json>] [CATSHOT=stand,sitfront] [CATSAMPLES=160] \
#   blender -b --factory-startup -P catroom.py -- <abs outdir> beauty 160 1.0
#
# Shots (catroom_shots.json): per shot, the web model's matrixWorld (petNow.model.matrixWorld.toArray()), the capture
# camera's matrixWorld, fov and zoom as petCapture sets them, and the clip and its time. About 1.5 minutes here.
import sys, os
HERE = os.path.dirname(os.path.abspath(sys.argv[sys.argv.index("-P") + 1]))
NOOK = os.path.join(HERE, "nook.py")
os.environ.setdefault("CATSHOTS", os.path.join(HERE, "catroom_shots.json"))
sys.argv[sys.argv.index("-P") + 1] = NOOK          # nook.py finds its sibling scripts from this
CALL = "    bpy.ops.render.render(write_still=True)\n    sys.exit(0)"

INJECT = '''
import json, math
from mathutils import Matrix
SH = json.load(open(os.environ["CATSHOTS"]))
C = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))          # three.js world -> Blender world
def m16(a): return Matrix([a[0:4], a[4:8], a[8:12], a[12:16]]).transposed()
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=os.environ["CATGLB"])
new = [o for o in bpy.data.objects if o not in before]
E = bpy.data.objects.new("cat_root", None); sc.collection.objects.link(E)
for o in new:
    if o.parent is None: o.parent = E
    if o.name.startswith("Icosphere"): o.hide_render = True      # the importer's bone shape
rig = [o for o in new if o.type == 'ARMATURE'][0]
for o in new:            # the vertex colours are the web shader's masks, not colour (glTF multiplies them in): texture alone
    if o.type != 'MESH': continue
    for m in o.data.materials:
        if not m or not m.use_nodes: continue
        nt = m.node_tree; bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        tex = [n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image and n.image.colorspace_settings.name != 'Non-Color']
        if bsdf and tex: nt.links.new(tex[0].outputs['Color'], bsdf.inputs['Base Color'])
for o in bpy.data.objects:                    # the live room is baked without the banker's lamp
    if o.type == 'LIGHT' and o.name.startswith("banker"): o.hide_render = True
sc.cycles.samples = int(os.environ.get("CATSAMPLES", "160"))
sc.render.resolution_x, sc.render.resolution_y = int(os.environ.get("CATW", "700")), int(os.environ.get("CATH", "525"))
for name in os.environ.get("CATSHOT", ",".join(SH)).split(","):
    s = SH[name]
    E.matrix_world = C @ m16(s["model"]) @ C.inverted()
    act = bpy.data.actions.get(s["clip"]) or [a for a in bpy.data.actions if a.name.startswith(s["clip"])][0]
    rig.animation_data.action = act; sc.frame_set(1 + int(round(s["time"] * 30)))
    cam.matrix_world = C @ m16(s["cam"])
    cd.sensor_fit = "VERTICAL"; cd.angle_y = 2 * math.atan(math.tan(math.radians(s["fov"]) / 2) / s["zoom"])
    sc.render.filepath = os.path.join(os.environ["CATOUT"], "cycles-" + name + ".png")
    bpy.ops.render.render(write_still=True)
    print("rendered", sc.render.filepath, flush=True)
'''

src = open(NOOK, encoding="utf-8").read()
assert CALL in src, "nook.py's render call has changed"
src = src.replace(CALL, "    exec(INJECT)\n    sys.exit(0)")
exec(compile(src, NOOK, "exec"), {"__name__": "__main__", "__file__": NOOK, "INJECT": INJECT})
