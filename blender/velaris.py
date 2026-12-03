# Renders a river city at the foot of snowy mountains, seen from high up, with a transparent sky.
# blender -b -P velaris.py -- <out.webp> <night|day> <width> <height> <samples>
import bpy, bmesh, math, random, sys
from mathutils import Vector, noise

args = sys.argv[sys.argv.index("--")+1:]
OUT, MODE, RW, RH, SAMPLES = args[0], args[1], int(args[2]), int(args[3]), int(args[4])
NIGHT = MODE == "night"
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

def rx(y): return 9*math.sin(y/28) + 3*math.sin(y/11)      # river centre line
def rw(y): return 10 - y*0.02                                 # river width

def smooth(a, b, v):
    t = max(0, min(1, (v-a)/(b-a))); return t*t*(3-2*t)

def terrain_h(x, y):
    p = Vector((x/55, y/55, 0.3))
    hills = smooth(40, 95, abs(x - rx(y)*0.5)) * (6 + 22*max(0, noise.fractal(p*1.6, 1.0, 2.0, 4)+0.4))
    mount = smooth(150, 230, y) * (9 + 26*noise.ridged_multi_fractal(Vector((x/70, y/70, 1.7)), 1.0, 2.1, 5, 1.0, 2.0))
    return max(hills, mount)

# ---------- materials ----------
def mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    return m, m.node_tree.nodes, m.node_tree.links

# walls: pastel stone with rows of windows, some of them lit
m_wall, N, L = mat("wall")
bsdf = N["Principled BSDF"]
tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sep.inputs[0])
add = N.new("ShaderNodeMath"); L.new(sep.outputs[0], add.inputs[0]); L.new(sep.outputs[1], add.inputs[1])
comb = N.new("ShaderNodeCombineXYZ"); L.new(add.outputs[0], comb.inputs[0]); L.new(sep.outputs[2], comb.inputs[1])
brick = N.new("ShaderNodeTexBrick")
brick.inputs["Scale"].default_value = 1.0
brick.inputs["Mortar Size"].default_value = 0.32
brick.inputs["Brick Width"].default_value = 1.1
brick.inputs["Row Height"].default_value = 1.5
brick.inputs["Color1"].default_value = (1,1,1,1); brick.inputs["Color2"].default_value = (0,0,0,1)
brick.inputs["Mortar"].default_value = (0,0,0,1)
brick.inputs["Bias"].default_value = 0.15
brick.offset = 0.0
L.new(comb.outputs[0], brick.inputs["Vector"])
attr = N.new("ShaderNodeAttribute"); attr.attribute_name = "col"
glass = (0.03, 0.04, 0.07, 1)
mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"
inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1; L.new(brick.outputs["Fac"], inv.inputs[1])
L.new(inv.outputs[0], mix.inputs["Factor"]); L.new(attr.outputs["Color"], mix.inputs["A"]); mix.inputs["B"].default_value = glass
L.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.8
lit = N.new("ShaderNodeMath"); lit.operation = "MULTIPLY"
bw = N.new("ShaderNodeRGBToBW"); L.new(brick.outputs["Color"], bw.inputs[0])
L.new(inv.outputs[0], lit.inputs[0]); L.new(bw.outputs[0], lit.inputs[1])
strength = N.new("ShaderNodeMath"); strength.operation = "MULTIPLY"; strength.inputs[1].default_value = 7.0 if NIGHT else 0.0
L.new(lit.outputs[0], strength.inputs[0])
bsdf.inputs["Emission Color"].default_value = (1.0, 0.62, 0.28, 1)
L.new(strength.outputs[0], bsdf.inputs["Emission Strength"])

m_roof, N, L = mat("roof")
a2 = N.new("ShaderNodeAttribute"); a2.attribute_name = "col"
L.new(a2.outputs["Color"], N["Principled BSDF"].inputs["Base Color"]); N["Principled BSDF"].inputs["Roughness"].default_value = 0.6

m_water, N, L = mat("water")
b = N["Principled BSDF"]; b.inputs["Base Color"].default_value = (0.004, 0.008, 0.02, 1); b.inputs["Roughness"].default_value = 0.03
b.inputs["IOR"].default_value = 1.33
wn = N.new("ShaderNodeTexNoise"); wn.inputs["Scale"].default_value = 3; bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.12
L.new(wn.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])

m_lamp, N, L = mat("lamp")
b = N["Principled BSDF"]; b.inputs["Base Color"].default_value = (0.9, 0.85, 0.7, 1)
b.inputs["Emission Color"].default_value = (1.0, 0.78, 0.45, 1); b.inputs["Emission Strength"].default_value = 22 if NIGHT else 0

m_star, N, L = mat("starlight")   # cool white lights on the bridges and the hill palace
b = N["Principled BSDF"]; b.inputs["Base Color"].default_value = (0.8, 0.85, 1, 1)
b.inputs["Emission Color"].default_value = (0.75, 0.82, 1.0, 1); b.inputs["Emission Strength"].default_value = 60 if NIGHT else 0

m_land, N, L = mat("land")
b = N["Principled BSDF"]; b.inputs["Roughness"].default_value = 0.9
geo = N.new("ShaderNodeNewGeometry"); sz = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Position"], sz.inputs[0])
nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.08; nz.inputs["Detail"].default_value = 6
madd = N.new("ShaderNodeMath"); madd.operation = "MULTIPLY_ADD"; L.new(nz.outputs["Fac"], madd.inputs[0]); madd.inputs[1].default_value = 22; L.new(sz.outputs[2], madd.inputs[2])
nrm = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Normal"], nrm.inputs[0])
slope = N.new("ShaderNodeMath"); slope.operation = "MULTIPLY"; L.new(madd.outputs[0], slope.inputs[0]); L.new(nrm.outputs[2], slope.inputs[1])
ramp = N.new("ShaderNodeValToRGB"); L.new(slope.outputs[0], ramp.inputs[0])
cr = ramp.color_ramp
cr.elements[0].position = 0.0; cr.elements[0].color = (0.035, 0.06, 0.045, 1)
mapr = N.new("ShaderNodeMapRange"); mapr.inputs["From Min"].default_value = 0; mapr.inputs["From Max"].default_value = 90
L.new(slope.outputs[0], mapr.inputs["Value"]); L.new(mapr.outputs[0], ramp.inputs[0])
e = cr.elements.new(0.22); e.color = (0.09, 0.1, 0.12, 1)
e = cr.elements.new(0.42); e.color = (0.16, 0.17, 0.2, 1)
cr.elements[-1].position = 0.52; cr.elements[-1].color = (0.85, 0.88, 0.95, 1)
L.new(ramp.outputs["Color"], b.inputs["Base Color"])

# ---------- terrain ----------
bm = bmesh.new()
NX, NY, X0, X1, Y0, Y1 = 170, 150, -170, 170, -40, 300
vs = [[bm.verts.new((X0+(X1-X0)*i/NX, Y0+(Y1-Y0)*j/NY, 0)) for i in range(NX+1)] for j in range(NY+1)]
for row in vs:
    for v in row: v.co.z = terrain_h(v.co.x, v.co.y)
for j in range(NY):
    for i in range(NX): bm.faces.new((vs[j][i], vs[j][i+1], vs[j+1][i+1], vs[j+1][i]))
me = bpy.data.meshes.new("land"); bm.to_mesh(me); bm.free()
for p in me.polygons: p.use_smooth = True
o = bpy.data.objects.new("land", me); sc.collection.objects.link(o); me.materials.append(m_land)

# ---------- river ----------
bm = bmesh.new(); prev = None
for k in range(0, 121):
    y = -40 + k*1.5; c = rx(y); w = rw(y)/2
    a = bm.verts.new((c-w, y, 0.25)); b2 = bm.verts.new((c+w, y, 0.25))
    if prev: bm.faces.new((prev[0], prev[1], b2, a))
    prev = (a, b2)
me = bpy.data.meshes.new("river"); bm.to_mesh(me); bm.free()
o = bpy.data.objects.new("river", me); sc.collection.objects.link(o); me.materials.append(m_water)

# ---------- city ----------
PASTEL = [(0.85,0.82,0.76),(0.82,0.74,0.66),(0.7,0.74,0.82),(0.86,0.8,0.62),(0.78,0.66,0.72),(0.66,0.76,0.7),(0.9,0.88,0.84)]
ROOFS = [(0.12,0.13,0.2),(0.2,0.1,0.09),(0.14,0.16,0.24),(0.3,0.14,0.1)]
walls = bmesh.new(); roofs = bmesh.new()
wc = walls.loops.layers.color.new("col"); rc = roofs.loops.layers.color.new("col")
def box(bm, layer, col, cx, cy, sx, sy, z0, z1, ang):
    ca, sa = math.cos(ang), math.sin(ang)
    pts = [(-sx,-sy),(sx,-sy),(sx,sy),(-sx,sy)]
    lo = [bm.verts.new((cx+px*ca-py*sa, cy+px*sa+py*ca, z0)) for px,py in pts]
    hi = [bm.verts.new((cx+px*ca-py*sa, cy+px*sa+py*ca, z1)) for px,py in pts]
    fs = [bm.faces.new((lo[i], lo[(i+1)%4], hi[(i+1)%4], hi[i])) for i in range(4)] + [bm.faces.new(hi)]
    for f in fs:
        for l in f.loops: l[layer] = (*col, 1)
def roof(cx, cy, sx, sy, z, h, ang, col):
    ca, sa = math.cos(ang), math.sin(ang)
    P = lambda px, py, pz: roofs.verts.new((cx+px*ca-py*sa, cy+px*sa+py*ca, pz))
    a, b_, c, d = P(-sx,-sy,z), P(sx,-sy,z), P(sx,sy,z), P(-sx,sy,z)
    r1, r2 = P(-sx,0,z+h), P(sx,0,z+h)
    fs = [roofs.faces.new((a,b_,r2,r1)), roofs.faces.new((d,r1,r2,c)), roofs.faces.new((a,r1,d)), roofs.faces.new((b_,c,r2))]
    for f in fs:
        for l in f.loops: l[rc] = (*col, 1)
step = 4.2
y = -22.0
while y < 185:
    x = -78.0
    while x < 78:
        cx, cy = x + random.uniform(-0.8, 0.8), y + random.uniform(-0.8, 0.8)
        if abs(cx - rx(cy)) > rw(cy)/2 + 2.6 and random.random() > 0.12 and terrain_h(cx, cy) < 13:
            g = terrain_h(cx, cy)
            sx, sy = random.uniform(1.3, 1.9), random.uniform(1.2, 1.8)
            h = random.choice([3.5, 4.5, 5.5, 6.5, 8]) * (1.35 if abs(cx) < 22 and random.random() < .25 else 1)
            ang = math.atan2(1, 0)*0 + random.uniform(-0.12, 0.12) + 0.25*math.cos(cy/28)
            box(walls, wc, random.choice(PASTEL), cx, cy, sx, sy, g-1, g+h, ang)
            roof(cx, cy, sx+0.25, sy+0.25, g+h, random.uniform(1.2, 2.4), ang, random.choice(ROOFS))
        x += step
    y += step
# the palace carved into the mountain on the left, with lit terraces
px, py = -46, 150
gz = terrain_h(px, py)
for k in range(4):
    box(walls, wc, (0.88,0.86,0.82), px + k*1.2, py - k*2.0, 4.2 - k*0.6, 1.8, gz - 6 + k*2.6, gz - 2.5 + k*2.6, 0.15)
me = bpy.data.meshes.new("walls"); walls.to_mesh(me); walls.free()
o = bpy.data.objects.new("walls", me); sc.collection.objects.link(o); me.materials.append(m_wall)
me = bpy.data.meshes.new("roofs"); roofs.to_mesh(me); roofs.free()
o = bpy.data.objects.new("roofs", me); sc.collection.objects.link(o); me.materials.append(m_roof)

# bridges with starlight lamps, and warm lamps along both banks
deck = bmesh.new(); dc = deck.loops.layers.color.new("col")
lamps = bmesh.new(); stars = bmesh.new()
def ball(bm, c, r):
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r, matrix=__import__("mathutils").Matrix.Translation(c))
for by in (8, 34, 62, 92):
    c = rx(by); w = rw(by)/2 + 2.5
    box(deck, dc, (0.8,0.78,0.74), c, by, w, 1.0, 0.0, 1.7, 0)
    for t in range(-2, 3): ball(stars, (c + t*w/2.5, by - 1.1, 2.4), 0.28)
for k in range(0, 60):
    yy = -36 + k*2.6
    for side in (-1, 1):
        ball(lamps, (rx(yy) + side*(rw(yy)/2 + 0.9), yy, 1.3), 0.2)
for nm, bm_, m_ in (("deck", deck, m_roof), ("lamps", lamps, m_lamp), ("stars", stars, m_star)):
    me = bpy.data.meshes.new(nm); bm_.to_mesh(me); bm_.free()
    o = bpy.data.objects.new(nm, me); sc.collection.objects.link(o); me.materials.append(m_)
# the deck uses the roof material, which reads the "col" attribute; give it pale stone
# (already set through the colour layer)

# ---------- light ----------
sun = bpy.data.lights.new("sun", "SUN")
if NIGHT: sun.energy, sun.color = 0.6, (0.6, 0.7, 1.0)
else: sun.energy, sun.color = 3.2, (1.0, 0.95, 0.86)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so)
so.rotation_euler = (math.radians(62 if NIGHT else 40), 0, math.radians(-35))
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.012, 0.018, 0.05, 1) if NIGHT else (0.45, 0.6, 0.85, 1)
bg.inputs[1].default_value = 1.0 if NIGHT else 0.7

# ---------- camera ----------
cd = bpy.data.cameras.new("cam"); cd.lens = 34
cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (4, -48, 34)
cam.rotation_euler = (math.radians(71.5), 0, math.radians(-1.5))

sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.render.film_transparent = True
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = RW, RH, 100
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
sc.render.image_settings.file_format = "WEBP"
sc.render.image_settings.color_mode = "RGBA"
sc.render.image_settings.quality = 82
sc.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print("rendered", OUT)
