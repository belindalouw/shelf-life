# Builds the nook's companions as rigged, animated glTF models, from nothing but this script.
#   blender -b -P pets.py -- <cat|dragon> <outdir> [preview]
# writes <outdir>/<name>.glb (mesh, skeleton and every animation clip) and, with "preview", <name>_sheet.png and
# <name>_poses.png: contact sheets of every clip and of the resting poses from four sides, for checking.
# Build into ../nook/avatars, then run nook/build.py. (The Customise card picture is rendered from the model in the page.)
#
# The body is a union of ellipsoids and tapered limbs, voxel-remeshed into one smooth skin and decimated. Its colour
# (tabby markings, cream belly, pink nose) and fur length are painted into a vertex colour (rgb = colour, a = fur length)
# that the page grows into shell fur. Animations are posed procedurally: the torso, neck, head and tail are bent
# forward-kinematically, the legs solved by IK onto planned paw positions every frame, so a walk's feet stay planted
# at exactly the ground speed the clip was made for (the page moves the animal at that speed).
#
# Axes: Blender z up; the animal faces -y (glTF +z). V(side, forward, up) with side > 0 the animal's left.
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix, Quaternion, noise
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
WHO = argv[0] if argv else "cat"
OUT = os.path.abspath(argv[1]) if len(argv) > 1 else os.path.dirname(os.path.abspath(__file__))
PREVIEW = "preview" in argv
FPS = 30
TAU, PI = 2 * math.pi, math.pi
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = FPS

def V(s, f, u): return Vector((s, -f, u))
def lerp(a, b, t): return a + (b - a) * t
def clamp(x, a, b): return max(a, min(b, x))
def smooth(t): t = clamp(t, 0, 1); return t * t * (3 - 2 * t)
def ramp(t, a, b): return smooth((t - a) / (b - a)) if b > a else float(t >= a)
def env(t, a, b, c, d):            # 0 before a, up to 1 by b, held, down to 0 from c to d
    return ramp(t, a, b) * (1 - ramp(t, c, d))
def srgb(h):                       # "#rrggbb" -> linear rgb
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return Vector([x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c])
I3 = Matrix.Identity(3)
def nose_up(a): return Matrix.Rotation(a, 3, Vector((-1, 0, 0)))      # pitch: a forward-pointing thing tips up
def turn_left(a): return Matrix.Rotation(a, 3, Vector((0, 0, 1)))     # yaw: a forward-pointing thing swings left
def roll_right(a): return Matrix.Rotation(a, 3, Vector((0, -1, 0)))   # roll: the back leans to the right
def tail_up(a): return nose_up(-a)                                     # the tail points backwards
D = math.radians

# ================================================================ the animals
CAT = dict(
    name="cat",
    # spine, hips to nose: (bone, tail point); the first bone starts at "root". About a 4-5 kg domestic cat: 33 cm chest
    # to rump, 24 cm at the withers, a 9 cm head on a short thick neck.
    root=(0, -0.170, 0.205),
    spine=[("hips", (0, -0.065, 0.214)), ("spine", (0, 0.030, 0.217)), ("chest", (0, 0.135, 0.214)),
           ("neck", (0, 0.180, 0.255)), ("head", (0, 0.272, 0.262))],
    jaw=((0, 0.220, 0.245), (0, 0.254, 0.238)),
    ear=((0.025, 0.205, 0.296), (0.039, 0.199, 0.341)), ear_shape=(0.0215, 0.0100, 0.55), fine_head=0.185,
    tail=[(0, -0.18, 0.21), (0, -0.23, 0.196), (0, -0.28, 0.183), (0, -0.33, 0.173), (0, -0.38, 0.168), (0, -0.43, 0.167), (0, -0.48, 0.171)],
    front=[(0.036, 0.115, 0.168), (0.034, 0.095, 0.108), (0.033, 0.112, 0.033), (0.033, 0.137, 0.010)],   # shoulder, elbow, wrist, toe
    back=[(0.046, -0.130, 0.190), (0.050, -0.082, 0.128), (0.046, -0.165, 0.055), (0.046, -0.138, 0.010)],  # hip, knee, hock, toe
    eye=dict(at=(0.0205, 0.249, 0.276), dir=(0.36, 0.92, 0.10), r=0.0112, sink=0.0083, socket=(0.0028, 0.017), open=128, lower=124),
    iris=("#c9b23a", "#7f9a2e"), lid="#c98d55", mouth=((0, 0.236, 0.242), (0.008, 0.011, 0.0042)),
    material="fur", gaits=dict(walk=(1.0, 0.30), run=(0.5, 0.95)), texture=2048, whiskers=True, toes=True,
    whisker_pad=(0.016, 0.249, 0.247),
    regions=dict(head=0.165, neck=0.08, tail=-0.165, legs_u=0.215, front=0.01, back=-0.02, jaw=(0.226, 0.246)),
    thick=dict(hips=0.052, spine=0.058, chest=0.058, neck=0.036, head=0.038, upperarm=0.024, forearm=0.014, hand=0.012,
               thigh=0.034, shin=0.017, foot=0.011, tail=(0.0155, 0.0105)),
)

def along(bm, a, b, r1, r2, length_scale=0.62):
    """An ellipsoid lying along a->b (a muscle on a bone): long radius half the segment (scaled), r1 sideways, r2 the other way."""
    d = b - a; L = d.length; y = d.normalized(); x = Vector((1, 0, 0)); x = (x - y * x.dot(y)).normalized(); z = x.cross(y)
    R = Matrix((x, y, z)).transposed().to_4x4()
    M = Matrix.Translation((a + b) / 2) @ R @ Matrix.Diagonal((r1, L * length_scale, r2, 1.0))
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0, matrix=M)

def paw(bm, c, side, w=0.0135, l=0.017, h=0.0095, toe=0.0056):
    """A compact paw: a flattened oval and four toes in an arc across its front."""
    ellipsoid(bm, c, (w, l, h), 3)
    for dx, df in ((-0.0115, -0.004), (-0.0042, 0.0), (0.0042, 0.0), (0.0115, -0.004)):
        ellipsoid(bm, c + V(dx * side, l * 0.62 + df, -0.002), (toe, toe * 1.15, toe * 0.85), 2)

def cat_body(bm):
    """The cat's volume, as overlapping solids (remeshed into one skin afterwards)."""
    E = lambda c, r, sub=3: ellipsoid(bm, V(*c), r, sub)
    # the torso, in slices every 6 mm: the line of the back, the line of the belly (deep keel of a chest, the waist tucked
    # up behind the ribs, the loose fold of belly in front of the hind legs) and the width
    # (the croup a little higher than the withers, a slight dip behind the shoulders; the ribcage deepest just behind
    # the elbows, a waist behind it, the loose belly fold in front of the thighs; widest at the ribs and the hips)
    top = [(-0.172, 0.222), (-0.145, 0.241), (-0.11, 0.249), (-0.06, 0.244), (0.00, 0.236), (0.06, 0.240), (0.10, 0.248), (0.128, 0.242), (0.148, 0.224), (0.158, 0.205)]
    bot = [(-0.172, 0.178), (-0.145, 0.140), (-0.11, 0.127), (-0.06, 0.137), (-0.02, 0.135), (0.03, 0.117), (0.07, 0.105), (0.10, 0.108), (0.125, 0.122), (0.145, 0.150), (0.158, 0.180)]
    wid = [(-0.172, 0.030), (-0.145, 0.048), (-0.11, 0.053), (-0.04, 0.046), (0.03, 0.057), (0.07, 0.057), (0.10, 0.050), (0.125, 0.042), (0.145, 0.034), (0.158, 0.025)]
    def at(tab, f):
        for (f0, a), (f1, b) in zip(tab, tab[1:]):
            if f0 <= f <= f1: return a + (b - a) * smooth((f - f0) / (f1 - f0))
        return tab[0][1] if f < tab[0][0] else tab[-1][1]
    f = -0.172
    while f <= 0.158 + 1e-6:
        t, b_, w = at(top, f), at(bot, f), at(wid, f); h = t - b_
        k = ramp(f, -0.09, 0.0) * (1 - ramp(f, 0.13, 0.158))     # over the ribs: an egg in section, narrowing to the keel
        lift = 0.22 * h * k
        E((0, f, (t + b_ + lift) / 2), (w, 0.019, (h - lift) / 2))
        if k > 0.05: E((0, f, b_ + 0.31 * h), (w * (1 - 0.42 * k), 0.019, 0.31 * h))
        f += 0.006
    fr, bk = CAT["front"], CAT["back"]
    for s in (1, -1):
        E((0.028 * s, 0.108, 0.208), (0.018, 0.040, 0.034))                    # shoulder blades, at the withers
        P = lambda q: V(q[0] * s, *q[1:])
        # forelegs: the muscle of the upper arm, a slim forearm, a compact paw
        along(bm, P(fr[0]) + V(-0.005 * s, 0.004, 0.006), P(fr[1]) + V(-0.004 * s, 0.003, 0.008), 0.0135, 0.023)   # the upper arm, close to the chest
        limb(bm, [(P(fr[1]) + V(-0.002 * s, 0, 0.004), 0.0130), (P(fr[1]).lerp(P(fr[2]), 0.45), 0.0128), (P(fr[2]), 0.0110)])   # the elbow tucked in
        limb(bm, [(P(fr[2]), 0.0106), (P(fr[3]) + V(0, -0.012, 0.004), 0.0099)])     # the wrist as wide as the paw nearly:
        paw(bm, P(fr[3]) + V(0, -0.012, 0.0005), s, 0.0128, 0.017, 0.0090)          # no club foot on a thin leg
        # hind legs: a heavy thigh, a calf behind the shin, a slim hock and long foot, an oval paw
        along(bm, P(bk[0]) + V(-0.006 * s, -0.004, 0.010), P(bk[1]) + V(0, -0.006, 0), 0.025, 0.036, 0.66)
        along(bm, P(bk[1]) + V(0, -0.012, 0.006), P(bk[1]).lerp(P(bk[2]), 0.65) + V(0, -0.005, 0), 0.0165, 0.020)   # the calf, from under the thigh
        along(bm, P((0.043, -0.158, 0.170)), P(bk[1]).lerp(P(bk[2]), 0.35) + V(0.002 * s, -0.011, 0), 0.021, 0.017)   # the hamstrings: the haunch's back line
        E((0.034 * s, -0.074, 0.150), (0.014, 0.024, 0.013))              # the flank fold, belly to knee: no pocket in front of the thigh
        limb(bm, [(P(bk[1]), 0.016), (P(bk[1]).lerp(P(bk[2]), 0.6), 0.0112), (P(bk[2]), 0.0095)])
        limb(bm, [(P(bk[2]), 0.0095), (P(bk[3]) + V(0, -0.014, 0.004), 0.0091)])
        paw(bm, P(bk[3]) + V(0, -0.014, 0.0005), s, 0.0120, 0.019, 0.0088, 0.0052)
    # chest front and throat, the ruff; the neck short and thick
    E((0, 0.126, 0.172), (0.034, 0.027, 0.046))                                  # chest and ruff, just ahead of the shoulders
    limb(bm, [(V(0, 0.125, 0.212), 0.044), (V(0, 0.158, 0.242), 0.040), (V(0, 0.182, 0.258), 0.035)])
    # the head: a round skull, cheekbones, the brow, a short muzzle of two whisker pads, the nose, a small chin
    E((0, 0.212, 0.272), (0.038, 0.037, 0.034))                                  # skull
    E((0, 0.234, 0.286), (0.025, 0.020, 0.016))                                  # brow, down to the stop
    for s in (1, -1):
        E((0.026 * s, 0.228, 0.257), (0.018, 0.021, 0.018))                     # cheeks
        E((0.0090 * s, 0.245, 0.248), (0.0094, 0.0088, 0.0088))                  # whisker pads
    E((0, 0.243, 0.265), (0.015, 0.016, 0.012))                                  # bridge of the nose
    E((0, 0.236, 0.251), (0.021, 0.016, 0.0125))                                 # the muzzle: pads blended into the cheeks
    E((0, 0.257, 0.256), (0.0060, 0.0052, 0.0048), 2)                            # nose
    E((0, 0.243, 0.238), (0.0088, 0.010, 0.0062))                                # chin
    t = CAT["tail"]
    limb(bm, [(V(*q), lerp(0.0155, 0.0105, (i / (len(t) - 1)) ** 1.6)) for i, q in enumerate(t)])

def cat_paint(p, n, part):
    """Colour and fur length at a point of the skin: (linear rgb, fur 0..~1.3)."""
    s, f, u = p.x, -p.y, p.z
    ginger, dark, cream, pink = srgb("#dda466"), srgb("#a44c1c"), srgb("#f3e4c8"), srgb("#c98a80")
    if part == "ear":
        inner = n.dot(V(0.45 * (1 if s > 0 else -1), 1, 0).normalized()) > 0.1
        tipd = smooth((u - 0.330) * 120)                                       # the backs darker towards the tip
        if inner:
            tuft = smooth((0.322 - u) * 110)                                     # the lower inside: furnishings
            return srgb("#d49a8c").lerp(srgb("#ecd2bc"), 0.3).lerp(srgb("#f1e2cc"), 0.75 * tuft), 0.62 + 0.55 * tuft
        return (ginger * 0.88).lerp(dark, 0.45 * tipd), 0.42
    # tabby: mackerel stripes over the back and down the flanks, rings on the tail and legs, an M on the brow
    w = noise.noise(Vector((s * 22, f * 9, u * 14))) * 0.9
    stripes = 0.0
    if f > 0.185:                                          # head: brow lines, the M
        stripes = smooth((math.sin(s * 260 + w) - 0.25) * 2) * smooth((u - 0.272) * 160) * (1 - smooth((f - 0.240) * 120))
    elif f < -0.18 and u > 0.12:                           # tail rings, the tip dark
        stripes = smooth((math.sin(f * 170 + w * 0.6) - 0.3) * 2.5) + smooth((-0.45 - f) * 60)
    elif u < 0.135:                                        # legs: bars
        stripes = smooth((math.sin(u * 190 + w * 0.6) - 0.35) * 3) * 0.75
    else:                                                  # body: stripes across the back, a dark line down the spine
        stripes = smooth((math.sin(f * 150 + w * 1.3 + abs(s) * 22) - 0.32) * 3.6) * smooth((u - 0.160) * 30) * (0.8 + 0.2 * noise.noise(Vector((s * 40, f * 30, u * 40))))
        stripes *= 1 - 0.6 * smooth((0.205 - u) * 40) * smooth(noise.noise(Vector((s * 60, f * 45, u * 30))) * 4)   # breaking into bars low on the flank
        stripes = max(stripes, smooth((u - 0.238) * 220) * 0.9 * (1 - smooth((f - 0.10) * 60)))   # down the spine, not round the neck
    col = ginger.lerp(dark, clamp(stripes, 0, 1) * 0.86)
    col = col * (0.92 + 0.16 * noise.noise(Vector((s * 120, f * 120, u * 120))))      # ticking: no two hairs alike
    # cream: underside, chest, throat, muzzle, chin, the backs of the paws
    under = smooth((0.160 - u) * 40) * (1 - smooth((0.10 - u) * 40)) * smooth((0.034 - abs(s)) * 90) if -0.12 < f < 0.19 else 0.0
    belly = smooth(-n.z * 3 - 0.6) * (1 if u > 0.06 and -0.18 < f < 0.19 else 0) * smooth((0.046 - abs(s)) * 70)   # the belly itself,
    # not the undersides of the thighs and the flank folds, which turn to face forward when it sits; nor the inside of
    # the hind legs (the shins face the camera in a sit)
    hindleg = smooth((abs(s) - 0.026) * 150) * smooth((0.135 - u) * 80) * smooth((-0.04 - f) * 80)
    belly *= 1 - hindleg; under *= 1 - hindleg
    face = (smooth((f - 0.246) * 140) * smooth((0.262 - u) * 150)) if f > 0.2 else 0.0
    throat = smooth((f - 0.12) * 50) * smooth((0.228 - u) * 60) * (1 - smooth((f - 0.235) * 60)) * smooth(-n.z * 2 + 0.6)
    paws = smooth((0.022 - u) * 90)
    c = clamp(max(under * 0.7, belly, face, throat, paws * 0.15), 0, 1)
    col = col.lerp(cream, c)
    fur = 1.0 + 0.25 * belly + 0.15 * (f < -0.19) - 0.12 * (f > 0.19) + 0.25 * (0.19 < f < 0.245 and abs(s) > 0.022) - 0.2 * paws - 0.15 * (u < 0.10 and f > -0.19) + 0.3 * (0.12 < f < 0.19 and u < 0.23)
    nose = smooth((f - 0.257) * 500) * smooth((u - 0.252) * 350) * smooth((0.262 - u) * 350) * smooth((0.0055 - abs(s)) * 600) if f > 0.25 else 0.0
    if f > 0.19 and u > 0.22:
        def seg(a, b):
            a, b = V(*a), V(*b); ab = b - a; t = clamp((p - a).dot(ab) / ab.length_squared, 0, 1); return (p - (a + ab * t)).length
        sd = 1 if s > 0 else -1
        e = (p - V(0.0205 * sd, 0.249, 0.276)).length                          # from this side's eye
        col = col.lerp(cream, 0.55 * smooth((0.0165 - e) * 300) * (1 - smooth((0.0118 - e) * 400)))       # pale spectacles
        col = col.lerp(dark, 0.9 * smooth((0.0026 - seg((0.031 * sd, 0.244, 0.273), (0.047 * sd, 0.214, 0.267))) * 900))   # outer-corner line
        col = col.lerp(dark, 0.7 * smooth((0.0022 - seg((0.034 * sd, 0.236, 0.257), (0.046 * sd, 0.212, 0.252))) * 900))   # cheek bar
        rim = nose * (1 - nose) * 4                                            # the nose leather's darker edge
        col = col.lerp(pink, nose).lerp(srgb("#7a3b32"), 0.6 * rim)
        lip = smooth((0.0012 - abs(s)) * 1500) * smooth((u - 0.2425) * 400) * smooth((0.2515 - u) * 400) * (f > 0.252)   # philtrum
        mouth = smooth((0.0014 - abs(u - 0.2418 - 0.25 * s * s / 0.011)) * 1200) * smooth((0.012 - abs(s)) * 400) * (f > 0.244)
        col = col.lerp(srgb("#3a1a12"), clamp(max(lip, mouth), 0, 1) * 0.85)
        if e < 0.013: fur = min(fur, 0.12 + 8 * max(0.0, e - 0.0115))         # short fur round the eye: it mustn't cover it
        fur *= 1 - max(nose, lip, mouth)
    else:
        col = col.lerp(pink, nose); fur *= 1 - nose
    if f > 0.238: fur = min(fur, 0.55 + (0.268 - f) * 8)
    return col, max(0.0, fur)

# ---- a small dragon, about the cat's size: a long neck and tail, horns, a crest of spines, wings folded on its back
DRAGON = dict(
    name="dragon",
    root=(0, -0.225, 0.200),
    spine=[("hips", (0, -0.10, 0.210)), ("spine", (0, 0.03, 0.214)), ("chest", (0, 0.15, 0.210)),
           ("neck", (0, 0.222, 0.302)), ("head", (0, 0.335, 0.305))],
    jaw=((0, 0.258, 0.291), (0, 0.330, 0.287)),
    ear=None,
    tail=[(0, -0.23, 0.198), (0, -0.29, 0.182), (0, -0.35, 0.166), (0, -0.41, 0.150), (0, -0.47, 0.138), (0, -0.53, 0.128),
          (0, -0.59, 0.120), (0, -0.65, 0.116), (0, -0.70, 0.117)],
    front=[(0.048, 0.130, 0.160), (0.050, 0.110, 0.095), (0.050, 0.128, 0.030), (0.050, 0.160, 0.008)],
    back=[(0.055, -0.170, 0.175), (0.055, -0.110, 0.110), (0.055, -0.185, 0.050), (0.055, -0.158, 0.008)],
    eye=dict(at=(0.022, 0.268, 0.318), dir=(0.70, 0.62, 0.25), r=0.0072, sink=0.0040, open=106),
    iris=("#f5c13a", "#c2620f"), lid="#5a3a86", mouth=((0, 0.292, 0.292), (0.012, 0.034, 0.006)),
    material="scales", gaits=dict(walk=(1.1, 0.24), run=(0.55, 0.80)),
    regions=dict(head=0.205, neck=0.10, tail=-0.195, legs_u=0.215, front=0.03, back=-0.04, jaw=(0.262, 0.294)),
    thick=dict(hips=0.062, spine=0.068, chest=0.068, neck=0.040, head=0.032, upperarm=0.026, forearm=0.018, hand=0.014,
               thigh=0.035, shin=0.022, foot=0.014, tail=(0.032, 0.010)),
    # wings, spread as modelled: shoulder, elbow, wrist, three finger tips, and where the membrane meets the back
    wing=dict(S=(0.035, 0.105, 0.255), E=(0.135, 0.075, 0.315), W=(0.245, 0.030, 0.290),
              F=[(0.360, -0.010, 0.270), (0.330, -0.120, 0.225), (0.220, -0.190, 0.225)], R=(0.035, -0.100, 0.245),
              # folded against the flank (where each joint wants to be; the bones keep their lengths)
              fold=dict(E=(0.066, 0.080, 0.298), W=(0.076, -0.060, 0.282), F=[(0.082, -0.185, 0.262), (0.080, -0.170, 0.232), (0.070, -0.120, 0.222)])),
)
DRAGON_TOP = [(-0.225, 0.234), (-0.18, 0.246), (-0.11, 0.248), (-0.03, 0.248), (0.04, 0.254), (0.10, 0.258), (0.15, 0.258), (0.18, 0.261)]
def dragon_body(bm):
    E = lambda c, r, sub=3: ellipsoid(bm, V(*c), r, sub)
    prof = [(-0.225, 0.040, 0.044, 0.190), (-0.180, 0.054, 0.058, 0.188), (-0.110, 0.064, 0.066, 0.182), (-0.030, 0.070, 0.070, 0.178),
            (0.040, 0.068, 0.072, 0.182), (0.100, 0.060, 0.070, 0.188), (0.150, 0.050, 0.060, 0.198), (0.180, 0.040, 0.046, 0.215)]
    def at_f(f):
        for (f0, *a0), (f1, *a1) in zip(prof, prof[1:]):
            if f0 <= f <= f1:
                t = smooth((f - f0) / (f1 - f0)); return [x + (y - x) * t for x, y in zip(a0, a1)]
        return prof[0][1:] if f < prof[0][0] else prof[-1][1:]
    f = prof[0][0]
    while f <= prof[-1][0] + 1e-6:
        w, h, uc = at_f(f); E((0, f, uc), (w, 0.022, h)); f += 0.007
    for s in (1, -1):
        E((0.038 * s, 0.115, 0.170), (0.030, 0.045, 0.055))     # shoulders
        E((0.042 * s, -0.150, 0.160), (0.036, 0.065, 0.060))    # haunches
    limb(bm, [(V(0, 0.150, 0.215), 0.042), (V(0, 0.190, 0.265), 0.034), (V(0, 0.222, 0.300), 0.029)])   # neck
    E((0, 0.245, 0.312), (0.030, 0.036, 0.028))                  # skull
    E((0, 0.292, 0.303), (0.020, 0.045, 0.016))                  # snout
    E((0, 0.288, 0.288), (0.017, 0.042, 0.010))                  # lower jaw
    for s in (1, -1):
        E((0.016 * s, 0.262, 0.322), (0.012, 0.020, 0.008))     # brow ridges
        E((0.020 * s, 0.255, 0.298), (0.016, 0.020, 0.016))     # cheeks
        E((0.008 * s, 0.330, 0.307), (0.006, 0.008, 0.006), 2)  # nostrils
        limb(bm, [(V(0.016 * s, 0.238, 0.330), 0.0085), (V(0.024 * s, 0.205, 0.352), 0.0065), (V(0.028 * s, 0.170, 0.360), 0.0045), (V(0.026 * s, 0.150, 0.352), 0.003)])
        limb(bm, [(V(0.026 * s, 0.250, 0.322), 0.005), (V(0.037 * s, 0.228, 0.334), 0.0035)])   # the little horns
        fr, bk = DRAGON["front"], DRAGON["back"]
        limb(bm, [(V(fr[0][0] * s, *fr[0][1:]), 0.026), (V(fr[1][0] * s, *fr[1][1:]), 0.019), (V(fr[2][0] * s, *fr[2][1:]), 0.013)])
        E((fr[2][0] * s, 0.143, 0.013), (0.017, 0.024, 0.012), 2)
        limb(bm, [(V(bk[0][0] * s, *bk[0][1:]), 0.036), (V(bk[1][0] * s, *bk[1][1:]), 0.024), (V(bk[2][0] * s, *bk[2][1:]), 0.013)])
        limb(bm, [(V(bk[2][0] * s, *bk[2][1:]), 0.013), (V(bk[3][0] * s, -0.165, 0.015), 0.012)])
        E((bk[3][0] * s, -0.162, 0.012), (0.017, 0.026, 0.012), 2)
        for dx in (-0.009, 0.0, 0.009):                         # claws
            limb(bm, [(V((0.050 + dx) * s, 0.160, 0.010), 0.0042), (V((0.050 + dx) * s, 0.172, 0.004), 0.002)])
            limb(bm, [(V((0.055 + dx) * s, -0.140, 0.010), 0.0042), (V((0.055 + dx) * s, -0.128, 0.004), 0.002)])
    t = DRAGON["tail"]
    limb(bm, [(V(*p), lerp(0.032, 0.009, i / (len(t) - 1))) for i, p in enumerate(t)])
    E((0, -0.722, 0.120), (0.0045, 0.036, 0.028))                # the spade
    # a crest of spines down the neck, back and tail
    crest = [(0.205, 0.322), (0.185, 0.296), (0.165, 0.272)] + [(f, u) for f, u in DRAGON_TOP[::-1]] + \
            [(p[1], p[2] + lerp(0.030, 0.009, i / (len(t) - 1))) for i, p in enumerate(t)][1:-1]
    for i, (f, u) in enumerate(crest):
        k = lerp(1.0, 0.45, i / len(crest))
        limb(bm, [(V(0, f, u - 0.006), 0.0075 * k), (V(0, f - 0.006, u + 0.015 * k), 0.0025)])

def dragon_paint(p, n, part):
    s, f, u = p.x, -p.y, p.z
    base, top, belly, ivory, spine = srgb("#7d55b0"), srgb("#432a70"), srgb("#d7b06a"), srgb("#ece0c2"), srgb("#2c1a4c")
    w = noise.noise(Vector((s * 30, f * 30, u * 30)))
    col = base.lerp(top, smooth(n.z * 1.6 - 0.2 + w * 0.15) * 0.75)
    under = smooth(-n.z * 2.2 - 0.25)
    if under > 0 and (f > -0.70 and u > 0.03):
        plates = 0.82 + 0.18 * smooth((math.sin(f * 190) - 0.6) * 4)
        col = col.lerp(belly * plates, under)
    if f > 0.13 and u > 0.326 and abs(s) > 0.009 and f < 0.265: col = ivory          # horns
    if u < 0.013 and (f > 0.155 or -0.145 < f < -0.12): col = ivory                     # claws
    top_u = next((uu for ff, uu in DRAGON_TOP if abs(ff - f) < 0.04), None)
    if abs(s) < 0.006 and ((top_u is not None and u > top_u + 0.004) or (f < -0.22 and n.z > 0.5 and abs(s) < 0.004)): col = spine
    if f < -0.69: col = srgb("#8e5bb0").lerp(top, 0.3)                                  # the spade
    return col, 0.0

SPECS = {"cat": (CAT, cat_body, cat_paint), "dragon": (DRAGON, dragon_body, dragon_paint)}
SPEC, BODY, PAINT = SPECS[WHO]

# ================================================================ geometry
def ellipsoid(bm, c, r, sub=3):
    M = Matrix.Translation(c) @ Matrix.Diagonal((r[0], r[1], r[2], 1.0))
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0, matrix=M)

def limb(bm, pts):
    """A tapered tube through [(point, radius), ...], as overlapping balls."""
    for (a, ra), (b, rb) in zip(pts, pts[1:]):
        n = max(2, int((a - b).length / (min(ra, rb) * 0.45)) + 1)
        for i in range(n + 1):
            t = i / n; r = ra + (rb - ra) * t
            ellipsoid(bm, a.lerp(b, t), (r, r, r), 2)

def evaluated(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    return bpy.data.meshes.new_from_object(ob.evaluated_get(dg))

def skin(bm, voxel=0.0032, faces=7000):
    me = bpy.data.meshes.new("raw"); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new("raw", me); sc.collection.objects.link(ob)
    r = ob.modifiers.new("remesh", 'REMESH'); r.mode = 'VOXEL'; r.voxel_size = voxel
    s = ob.modifiers.new("smooth", 'SMOOTH'); s.factor = 0.6; s.iterations = 10
    m1 = evaluated(ob); ob.modifiers.clear(); ob.data = m1
    d = ob.modifiers.new("decimate", 'DECIMATE'); d.ratio = min(1.0, faces / max(1, len(m1.polygons)))
    m2 = evaluated(ob); bpy.data.objects.remove(ob)
    return m2

def ear_geometry(bm, base, tip, side):
    """A cat's ear: a cupped cone, wide front to back at the base, opening forward and a little out."""
    axis = (tip - base); h = axis.length; up = axis.normalized()
    hl, ht, out = SPEC.get("ear_shape", (0.017, 0.0065, 0.35))
    fwd = (V(out * side, 1, 0) - up * V(out * side, 1, 0).dot(up)).normalized()
    lat = up.cross(fwd).normalized()
    # the outline full to a rounded tip (not a spike), and the ear keeps some thickness right up to it, so that seen
    # edge-on it's a soft blade, not a needle
    rings, verts, N = [(0.0, 1.0), (0.22, 0.93), (0.46, 0.76), (0.66, 0.55), (0.81, 0.37), (0.91, 0.21), (0.97, 0.09)], [], 16
    for k, (t, sc_) in enumerate(rings):
        ring = []
        for i in range(N):
            a = TAU * i / N; ca, sa = math.cos(a), math.sin(a)
            # thin front to back, the front pushed deep behind the rim: a cup; the rim stays thick
            cupk = (1.8 if 0 < k < len(rings) - 1 else 1.1 if k else 0.0) * (1 - abs(sa) ** 3)
            x = ca * ht * (0.45 + 0.55 * sc_) * (1 - cupk * (ca > 0))
            ring.append(bm.verts.new(base + up * (t * h) + fwd * x + lat * sa * hl * sc_))
        verts.append(ring)
    tipv = bm.verts.new(base + up * h + fwd * (-0.25 * ht))
    for r0, r1 in zip(verts, verts[1:]):
        for i in range(N):
            bm.faces.new((r0[i], r0[(i + 1) % N], r1[(i + 1) % N], r1[i]))
    for i in range(N): bm.faces.new((verts[-1][i], verts[-1][(i + 1) % N], tipv))
    return [v for ring in verts for v in ring] + [tipv]

# ---- the body mesh
bm = bmesh.new(); BODY(bm)
me = skin(bm)
if SPEC.get("fine_head"):
    bm = bmesh.new(); bm.from_mesh(me)
    he = [e for e in bm.edges if all(-v.co.y > SPEC["fine_head"] and v.co.z > 0.2 for v in e.verts)]
    bmesh.ops.subdivide_edges(bm, edges=he, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(me); bm.free()
body = bpy.data.objects.new(WHO + "_body", me); sc.collection.objects.link(body)
# ears, added after the remesh (they're too thin for the voxels)
bm = bmesh.new(); bm.from_mesh(me)
ear_verts = {}
for side, nm in ((1, "ear.L"), (-1, "ear.R")) if SPEC["ear"] else ():
    b0, t0 = SPEC["ear"]
    vs = ear_geometry(bm, V(b0[0] * side, *b0[1:]), V(t0[0] * side, *t0[1:]), side)
    for v in vs: ear_verts[v] = nm
bm.verts.index_update(); bm.normal_update()
ear_index = {v.index: nm for v, nm in ear_verts.items()}
bm.to_mesh(me); bm.free()
for p in me.polygons: p.use_smooth = True
print(f"{WHO}: {len(me.vertices)} verts, {len(me.polygons)} faces")

# ---- eye sockets
E = SPEC["eye"]
if E.get("socket"):
    depth, rad = E["socket"]
    sb = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    for side in (1, -1):
        d = V(E["dir"][0] * side, *E["dir"][1:]).normalized(); guess = V(E["at"][0] * side, *E["at"][1:])
        hit, *_ = sb.ray_cast(guess + d * 0.03, -d, 0.06)
        if not hit: continue
        for v in me.vertices:
            dist = (v.co - hit).length
            if dist < rad and v.index not in ear_index: v.co -= d * depth * (1 - (dist / rad) ** 2) ** 2
    me.update()

# ---- paint
col = me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
me.color_attributes.active_color = col
for v in me.vertices:
    c, fur = PAINT(v.co, v.normal, "ear" if v.index in ear_index else "body")
    col.data[v.index].color = (c.x, c.y, c.z, clamp(fur / 1.4, 0, 1))      # a = fur length / 1.4

if "shape" in argv:                      # a quick look at the shape alone (no bake, rig or clips): <who>_shape.png, then stop
    import numpy as np
    r = sc.render; r.engine = 'BLENDER_WORKBENCH'; r.resolution_x, r.resolution_y = 520, 420; r.film_transparent = True
    sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'VERTEX'; sh.show_cavity = True; sh.show_shadows = False
    for p_ in me.polygons: p_.use_smooth = True
    cd = bpy.data.cameras.new("shape"); cam = bpy.data.objects.new("shape", cd); sc.collection.objects.link(cam); sc.camera = cam
    views = [("O", Vector((1, 0, 0.14)), Vector((0, 0, 0.14))), ("O", Vector((0, -1, 0.14)), Vector((0, 0, 0.14))),
             ("O", Vector((0, 0, 1)), Vector((0, 0, 0))), ("P", Vector((0.62, -0.46, 0.30)), Vector((0, -0.01, 0.15))),
             ("P", Vector((0.55, 0.62, 0.22)), Vector((0, 0.0, 0.14))), ("P", Vector((0.40, -0.70, 0.08)), Vector((0, -0.04, 0.15))),
             ("P", Vector((0.30, -0.36, 0.20)), Vector((0.03, -0.11, 0.14))), ("P", Vector((0.34, 0.36, 0.16)), Vector((0.04, 0.10, 0.13)))]
    tiles = []
    for kind, frm, at in views:
        cd.type = 'ORTHO' if kind == "O" else 'PERSP'; cd.ortho_scale = 0.62; cd.lens = 50
        cam.location = frm; cam.rotation_euler = (at - frm).to_track_quat('-Z', 'Y').to_euler()
        path = os.path.join(OUT, "_shape.png"); r.filepath = path; bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(path); tiles.append(np.array(im.pixels[:]).reshape(im.size[1], im.size[0], 4)); bpy.data.images.remove(im)
    sheet = np.concatenate([np.concatenate(tiles[4:], axis=1), np.concatenate(tiles[:4], axis=1)], axis=0)
    bg = np.array([0.93, 0.91, 0.87, 1.0]); al = sheet[..., 3:4]; sheet = sheet * al + bg * (1 - al); sheet[..., 3] = 1
    im = bpy.data.images.new("shape", sheet.shape[1], sheet.shape[0]); im.pixels = sheet.ravel()
    im.filepath_raw = os.path.join(OUT, WHO + "_shape.png"); im.file_format = 'PNG'; im.save(); os.remove(path)
    print("shape:", im.filepath_raw); sys.exit(0)
def fur_detail(nt):
    """Streaks that run with the hair: back along the body, down the legs; and fine ticking. -> (value socket, ticking)."""
    N, L = nt.nodes, nt.links
    tc = N.new("ShaderNodeTexCoord")
    def noise(scale, detail=10.0, rough=0.62):
        m = N.new("ShaderNodeMapping"); m.inputs["Scale"].default_value = scale; L.new(tc.outputs["Object"], m.inputs["Vector"])
        n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1.0; n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough; L.new(m.outputs["Vector"], n.inputs["Vector"]); return n.outputs["Fac"]
    body_s, leg_s = noise((320, 38, 320)), noise((320, 320, 38))             # (Blender axes: x side, y front-back, z up)
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sep.inputs["Vector"])
    legs = N.new("ShaderNodeMapRange"); legs.inputs["From Min"].default_value = 0.15; legs.inputs["From Max"].default_value = 0.10
    L.new(sep.outputs["Z"], legs.inputs["Value"])
    mix = N.new("ShaderNodeMix"); mix.data_type = 'FLOAT'
    L.new(legs.outputs["Result"], mix.inputs["Factor"]); L.new(body_s, mix.inputs["A"]); L.new(leg_s, mix.inputs["B"])
    return mix.outputs["Result"], noise((1100, 160, 1100), 4.0, 0.5)
def math_node(nt, op, a, b, c=0.0):
    """A Math node. The third input matters for MULTIPLY_ADD and defaults to 0.5 in Blender, not 0: left unset it had
    added 0.5 at every step and baked the fur 2-2.5x too bright, so pale it clipped (ginger to cream, cream to white)."""
    m = nt.nodes.new("ShaderNodeMath"); m.operation = op; m.inputs[2].default_value = c
    for i, x in enumerate((a, b)):
        if isinstance(x, (int, float)): m.inputs[i].default_value = x
        else: nt.links.new(x, m.inputs[i])
    return m.outputs[0]
TEX = SPEC.get("texture") if "quick" not in argv else None     # quick: no bake, for trying poses
if TEX:
    bpy.ops.object.select_all(action='DESELECT'); body.select_set(True); bpy.context.view_layer.objects.active = body
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(62), island_margin=0.004)
    bpy.ops.object.mode_set(mode='OBJECT')
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 24; sc.render.bake.margin = 8
    def bake(kind, img, build):
        m = bpy.data.materials.new("bake_" + kind); m.use_nodes = True; nt = m.node_tree
        for n in list(nt.nodes): nt.nodes.remove(n)
        out = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(build(nt), out.inputs["Surface"])
        tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; nt.nodes.active = tex; tex.select = True
        me.materials.clear(); me.materials.append(m)
        bpy.ops.object.bake(type=kind, **({"normal_space": 'TANGENT'} if kind == 'NORMAL' else {}))
        path = os.path.join(OUT, f"_{WHO}_{kind.lower()}.png"); img.filepath_raw = path; img.file_format = 'PNG'; img.save()
        return path
    def albedo(nt):
        N, L = nt.nodes, nt.links
        vc = N.new("ShaderNodeVertexColor"); vc.layer_name = "Col"
        streak, tick = fur_detail(nt)
        v = math_node(nt, 'MULTIPLY_ADD', streak, 0.5); v = math_node(nt, 'ADD', v, 0.52)          # 0.77 .. 1.27 along the streaks
        t = math_node(nt, 'MULTIPLY_ADD', tick, 0.26); t = math_node(nt, 'ADD', t, 0.80)           # fine ticking
        ao = N.new("ShaderNodeAmbientOcclusion"); ao.samples = 16; ao.inputs["Distance"].default_value = 0.035
        ea = N.new("ShaderNodeAttribute"); ea.attribute_name = "ear_w"
        a = math_node(nt, 'MULTIPLY_ADD', ao.outputs["AO"], 0.45); a = math_node(nt, 'ADD', a, 0.55)
        a = math_node(nt, 'MAXIMUM', a, math_node(nt, 'MULTIPLY', ea.outputs["Fac"], 0.85))       # the ear's cup: not so dark
        k = math_node(nt, 'MULTIPLY', math_node(nt, 'MULTIPLY', v, t), a)
        # the ears: their own colour, not brightened by the body's streaks (pale pink would clip to white)
        k = math_node(nt, 'ADD', math_node(nt, 'MULTIPLY', k, math_node(nt, 'SUBTRACT', 1.0, ea.outputs["Fac"])),
                      math_node(nt, 'MULTIPLY', math_node(nt, 'MULTIPLY', a, 0.95), ea.outputs["Fac"]))
        mul = N.new("ShaderNodeMix"); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs["Factor"].default_value = 1.0
        L.new(vc.outputs["Color"], mul.inputs["A"]); L.new(k, mul.inputs["B"])
        em = N.new("ShaderNodeEmission"); L.new(mul.outputs["Result"], em.inputs["Color"]); return em.outputs[0]
    def normals(nt):
        N, L = nt.nodes, nt.links
        streak, tick = fur_detail(nt)
        h = math_node(nt, 'ADD', streak, math_node(nt, 'MULTIPLY', tick, 0.35))
        bump = N.new("ShaderNodeBump"); bump.inputs["Distance"].default_value = 0.0012
        ea = N.new("ShaderNodeAttribute"); ea.attribute_name = "ear_w"
        L.new(math_node(nt, 'MULTIPLY', math_node(nt, 'SUBTRACT', 1.0, ea.outputs["Fac"]), 0.55), bump.inputs["Strength"])
        L.new(h, bump.inputs["Height"])
        b = N.new("ShaderNodeBsdfPrincipled"); L.new(bump.outputs["Normal"], b.inputs["Normal"]); return b.outputs[0]
    img_a = bpy.data.images.new(WHO + "_albedo", TEX, TEX, alpha=False)
    img_n = bpy.data.images.new(WHO + "_normal", TEX, TEX, alpha=False); img_n.colorspace_settings.name = 'Non-Color'
    ew = me.attributes.new("ear_w", 'FLOAT', 'POINT')
    for i in ear_index: ew.data[i].value = 1.0
    BAKED = [bake('EMIT', img_a, albedo), bake('NORMAL', img_n, normals)]
    me.attributes.remove(me.attributes["ear_w"])
    print(f"  baked {TEX}px albedo and normal map")

mat = bpy.data.materials.new(SPEC["material"]); mat.use_nodes = True
nt = mat.node_tree; bsdf = nt.nodes["Principled BSDF"]
attr = nt.nodes.new("ShaderNodeVertexColor"); attr.layer_name = "Col"
nt.links.new(attr.outputs["Color"], bsdf.inputs["Base Color"]); bsdf.inputs["Roughness"].default_value = 0.85
if TEX:                                  # the baked maps replace the vertex colour; low, broad specular like fur
    ta = nt.nodes.new("ShaderNodeTexImage"); ta.image = img_a; nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])
    tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = img_n
    nm = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(tn.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.8; bsdf.inputs["Specular IOR Level"].default_value = 0.25
    me.materials.clear()
    # the vertex colour now carries masks: r = thin (ears: light shows through), a = fur length
    def ear_thin(co):                    # thick at the root, thinnest (and glowing most) towards the tip
        b0, t0 = SPEC["ear"]; sd = 1 if co.x > 0 else -1; b, t = V(b0[0] * sd, *b0[1:]), V(t0[0] * sd, *t0[1:])
        return 0.3 + 0.7 * smooth(clamp((co - b).dot(t - b) / (t - b).length_squared, 0, 1) * 1.3)
    mask = me.color_attributes.new("Mask", 'FLOAT_COLOR', 'POINT')
    for v in me.vertices:
        fur = col.data[v.index].color[3]
        mask.data[v.index].color = (ear_thin(v.co) if v.index in ear_index else 0.0, 0.0, 0.0, fur)
    # and only the masks go into the file: the exporter writes the render colour layer, which was the paint
    me.color_attributes.remove(me.color_attributes["Col"])
    me.color_attributes.active_color = mask; me.color_attributes.render_color_index = me.color_attributes.active_color_index
me.materials.append(mat)

# ---- the face: eyes, eyelids (closed as modelled; the rig opens them), the inside of the mouth
bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
LOWER = {}
fm = bmesh.new()
KIND, SIDE = fm.verts.layers.int.new("kind"), fm.verts.layers.int.new("side")      # 1 eye, 2 lid, 3 whisker, 4 mouth
def tag(verts, kind, side):
    for v in verts: v[KIND] = kind; v[SIDE] = side + 1
E = SPEC["eye"]
eye_at = {}
for side in (1, -1):
    d = V(E["dir"][0] * side, *E["dir"][1:]).normalized()
    guess = V(E["at"][0] * side, *E["at"][1:])
    hit, *_ = bvh.ray_cast(guess + d * 0.03, -d, 0.06)
    surf = hit if hit else guess
    c = surf - d * E["sink"]; eye_at[side] = (c, d)
    rot = d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    tag(bmesh.ops.create_icosphere(fm, subdivisions=4, radius=E["r"], matrix=Matrix.Translation(c) @ rot)["verts"], 1, side)
    # the lid: a cap over the front of the eye, a little larger than it
    ret = bmesh.ops.create_uvsphere(fm, u_segments=24, v_segments=12, radius=E["r"] * 1.12, matrix=Matrix.Translation(c) @ rot)
    tag(ret["verts"], 2, side)
    cap = [v for v in ret["verts"] if (v.co - c).dot(d) < E["r"] * 0.05]
    bmesh.ops.delete(fm, geom=cap, context='VERTS')
    if E.get("lower"):
        axis = d.cross(Vector((0, 0, -1))).normalized(); R = Matrix.Rotation(D(E["lower"]), 4, axis); dl = (R.to_3x3() @ d).normalized()
        ret = bmesh.ops.create_uvsphere(fm, u_segments=24, v_segments=12, radius=E["r"] * 1.10, matrix=Matrix.Translation(c) @ R @ rot)
        tag(ret["verts"], 5, side)
        cap = [v for v in ret["verts"] if (v.co - c).dot(dl) < E["r"] * 0.05]
        bmesh.ops.delete(fm, geom=cap, context='VERTS')
        LOWER[side] = dl
if SPEC.get("whiskers"):                    # fine tapered whiskers from the muzzle pads, and a few over each eye
    def whisker(root, d0, length, r0, bend):
        rings = []
        for k in range(8):
            t = k / 7; p = root + d0 * (length * t) + bend * (length * t * t); r = lerp(r0, r0 * 0.25, t)
            ax = (d0 + bend * 2 * t).normalized(); a1 = ax.orthogonal().normalized(); a2 = ax.cross(a1)
            rings.append([fm.verts.new(p + (a1 * math.cos(TAU * j / 3) + a2 * math.sin(TAU * j / 3)) * r) for j in range(3)])
            tag(rings[-1], 3, 0)
        for r0_, r1_ in zip(rings, rings[1:]):
            for j in range(3): fm.faces.new((r0_[j], r0_[(j + 1) % 3], r1_[(j + 1) % 3], r1_[j]))
    for side in (1, -1):
        for i, (du, up, length) in enumerate([(0.006, 10, 0.066), (0.003, 4, 0.074), (0.0, -2, 0.078), (-0.003, -8, 0.072), (-0.006, -14, 0.064), (0.0045, 18, 0.056)]):
            wp = SPEC.get("whisker_pad", (0.013, 0.281, 0.262))
            guess = V(wp[0] * side, wp[1] - 0.0012 * i, wp[2] + du); d_in = V(-side, -0.2, 0).normalized()
            hit, *_ = bvh.ray_cast(guess - d_in * 0.03, d_in, 0.06)
            root = (hit if hit else guess) - d_in * 0.0005
            d0 = V(0.88 * side, 0.42, math.sin(D(up))).normalized()
            whisker(root, d0, length, 0.00034, V(0, -0.22, -0.10))
        for i, up in enumerate((40, 55)):
            c, d = eye_at[side]
            whisker(c + V(0.002 * side, -0.002, 0.009 + 0.002 * i), V(0.45 * side, 0.30, math.sin(D(up))).normalized(), 0.032, 0.00025, V(0, -0.2, -0.1))
# the mouth: dark, behind the lips, seen only when the jaw drops
mc, mr = SPEC["mouth"]
tag(bmesh.ops.create_icosphere(fm, subdivisions=2, radius=1.0, matrix=Matrix.Translation(V(*mc)) @ Matrix.Diagonal((*mr, 1.0)))["verts"], 4, 0)
fm.verts.ensure_lookup_table()
fme = bpy.data.meshes.new(WHO + "_face"); fm.to_mesh(fme); fm.free()
for p in fme.polygons: p.use_smooth = True
face = bpy.data.objects.new(WHO + "_face", fme); sc.collection.objects.link(face)
fcol = fme.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT'); fme.color_attributes.active_color = fcol
iris_in, iris_out, ring = srgb(SPEC["iris"][0]), srgb(SPEC["iris"][1]), srgb("#2a2410")
lidc = srgb(SPEC["lid"])
eye_mat = bpy.data.materials.new("eye"); skin_mat = bpy.data.materials.new("skin"); wh_mat = bpy.data.materials.new("whisker")
fme.materials.append(eye_mat); fme.materials.append(skin_mat); fme.materials.append(wh_mat)
NAMES = {1: "eye", 2: "lid", 3: "whisker", 4: "mouth", 5: "lowlid"}
ka, sa = fme.attributes["kind"], fme.attributes["side"]
kind_of = {i: (NAMES[ka.data[i].value], sa.data[i].value - 1) for i in range(len(fme.vertices))}
for v in fme.vertices:
    kind, side = kind_of[v.index]
    if kind == "eye":
        c, d = eye_at[side]; q = v.co - c
        lat = d.cross(Vector((0, 0, 1))).normalized(); upv = lat.cross(d).normalized()
        x, y, z = q.dot(lat) / E["r"], q.dot(upv) / E["r"], q.dot(d) / E["r"]
        rad = math.hypot(x, y)
        cc = iris_in.lerp(iris_out, smooth((rad - 0.2) * 2.2)).lerp(ring, smooth((rad - 0.66) * 12))
        pupil = 1 - smooth((abs(x) / (0.14 * math.sqrt(max(0.0, 1 - (y / 0.78) ** 2)) + 1e-4) - 0.8) * 6)
        cc = cc.lerp(Vector((0.004, 0.004, 0.004)), pupil if z > 0 else 0)
        if z < 0.2: cc = ring
        fcol.data[v.index].color = (*cc, 1)
    elif kind in ("lid", "lowlid"):                     # fur-coloured, the edge that crosses the eye dark
        c, d = eye_at[side]; dd = d if kind == "lid" else LOWER[side]
        k = (v.co - c).dot(dd) / E["r"]
        fcol.data[v.index].color = (*lidc.lerp(srgb("#2a1408"), smooth((0.42 - k) * 5)), 1)
    elif kind == "whisker": fcol.data[v.index].color = (0.92, 0.88, 0.80, 1)
    else: fcol.data[v.index].color = (*srgb("#3a0c10"), 1)
for p in fme.polygons:
    k = kind_of[p.vertices[0]][0]; p.material_index = 0 if k == "eye" else 2 if k == "whisker" else 1
# eye UVs: looking down each eye's axis, (0.5, 0.5) at its centre, the iris filling the disc
uvl = fme.uv_layers.new(name="UVMap")
for lp in fme.loops:
    kind, side = kind_of[lp.vertex_index]
    if kind == "eye":
        c, d = eye_at[side]; q = fme.vertices[lp.vertex_index].co - c
        lat = d.cross(Vector((0, 0, 1))).normalized(); upv = lat.cross(d).normalized()
        uvl.data[lp.index].uv = (0.5 + 0.5 * q.dot(lat) / E["r"] * side, 0.5 + 0.5 * q.dot(upv) / E["r"])
    else: uvl.data[lp.index].uv = (0.0, 0.0)

# ================================================================ the skeleton
arm = bpy.data.armatures.new(WHO + "_rig"); rig = bpy.data.objects.new(WHO, arm)
sc.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
EB = arm.edit_bones
def bone(name, head, tail, parent=None, connect=False, xhint=Vector((1, 0, 0)), deform=True):
    b = EB.new(name); b.head = head; b.tail = tail
    y = (tail - head).normalized()
    h = xhint if abs(xhint.normalized().dot(y)) < 0.95 else Vector((0, -1, 0))
    b.align_roll(h.cross(y))
    if parent: b.parent = EB[parent]; b.use_connect = connect
    b.use_deform = deform
    return b
prev, at = None, V(*SPEC["root"])
for name, tail in SPEC["spine"]:
    bone(name, at, V(*tail), prev, prev is not None and name != "hips"); prev, at = name, V(*tail)
bone("jaw", V(*SPEC["jaw"][0]), V(*SPEC["jaw"][1]), "head")
for side, sfx in ((1, "L"), (-1, "R")):
    if SPEC["ear"]:
        e0, e1 = SPEC["ear"]
        bone("ear." + sfx, V(e0[0] * side, *e0[1:]), V(e1[0] * side, *e1[1:]), "head")
    if SPEC.get("wing"):
        Wg = SPEC["wing"]; P_ = lambda q: V(q[0] * side, *q[1:])
        bone("humerus." + sfx, P_(Wg["S"]), P_(Wg["E"]), "chest", xhint=Vector((0, -1, 0)))
        bone("forewing." + sfx, P_(Wg["E"]), P_(Wg["W"]), "humerus." + sfx, True, xhint=Vector((0, -1, 0)))
        for i, q in enumerate(Wg["F"]):
            bone(f"finger{i + 1}." + sfx, P_(Wg["W"]), P_(q), "forewing." + sfx, False, xhint=Vector((0, 0, 1)))
    c, d = eye_at[side]
    bone("lid." + sfx, c, c + d * 0.012, "head")
    f = [V(p[0] * side, *p[1:]) for p in SPEC["front"]]
    bone("upperarm." + sfx, f[0], f[1], "chest"); bone("forearm." + sfx, f[1], f[2], "upperarm." + sfx, True); bone("hand." + sfx, f[2], f[3], "forearm." + sfx, True)
    b = [V(p[0] * side, *p[1:]) for p in SPEC["back"]]
    bone("thigh." + sfx, b[0], b[1], "hips"); bone("shin." + sfx, b[1], b[2], "thigh." + sfx, True); bone("foot." + sfx, b[2], b[3], "shin." + sfx, True)
    if SPEC.get("toes"):          # each paw its own short bone, heel to toes, so it can lie flat while the leg above it bends
        bone("paw." + sfx, f[3] + V(0, -0.022, 0.001), f[3] + V(0, 0.005, 0.0), "hand." + sfx)
        bone("toe." + sfx, b[3] + V(0, -0.025, 0.001), b[3] + V(0, 0.004, 0.0), "foot." + sfx)
tp = [V(*p) for p in SPEC["tail"]]
for i in range(len(tp) - 1):
    bone(f"tail{i + 1}", tp[i], tp[i + 1], "hips" if i == 0 else f"tail{i}", i > 0)
bpy.ops.object.mode_set(mode='OBJECT')
TAILS = [f"tail{i + 1}" for i in range(len(tp) - 1)]
REST = {b.name: b.matrix_local.copy() for b in arm.bones}
PARENT = {b.name: (b.parent.name if b.parent else None) for b in arm.bones}
LEN = {b.name: b.length for b in arm.bones}
ORDER = []
def visit(b):
    ORDER.append(b.name)
    for c in b.children: visit(c)
for b in arm.bones:
    if not b.parent: visit(b)

# ---- weights: each vertex to its nearest bones, distance measured in units of that bone's thickness, kept to its
# own part of the body (a leg's bones don't reach the belly; the head's don't reach the chest)
TK, RG = SPEC["thick"], SPEC["regions"]
THICK = {k: TK[k] for k in ("hips", "spine", "chest", "neck", "head")}
for sfx in "LR":
    for k in ("upperarm", "forearm", "hand", "thigh", "shin", "foot"): THICK[f"{k}.{sfx}"] = TK[k]
    if SPEC.get("toes"): THICK[f"paw.{sfx}"] = THICK[f"toe.{sfx}"] = 0.011
for i, t in enumerate(TAILS): THICK[t] = lerp(TK["tail"][0], TK["tail"][1], i / max(1, len(TAILS) - 1))
def seg_dist(p, a, b):
    ab = b - a; t = clamp((p - a).dot(ab) / ab.length_squared, 0, 1); return (p - (a + ab * t)).length
def allowed(name, s, f, u):
    side = name[-1] if name[-2:] in (".L", ".R") else None
    if side == "L" and s < -0.012 or side == "R" and s > 0.012: return False
    if name.startswith(("upperarm", "forearm", "hand", "paw")): return f > RG["front"] and u < RG["legs_u"]
    if name.startswith(("thigh", "shin", "foot", "toe")): return f < RG["back"] and u < RG["legs_u"]
    if name in ("head", "jaw"): return f > RG["head"]
    if name.startswith("tail"): return f < RG["tail"]
    if name == "neck": return f > RG["neck"]
    return not name.startswith(("ear", "lid", "humerus", "forewing", "finger"))
deform = [n for n in ORDER if not n.startswith(("ear", "lid")) and n in THICK and n != "jaw"]   # the jaw: by region, below
groups = {n: body.vertex_groups.new(name=n) for n in ORDER}
weights = []
for v in me.vertices:
    if v.index in ear_index: weights.append({ear_index[v.index]: 1.0}); continue
    p = v.co; s, f, u = p.x, -p.y, p.z
    if SPEC.get("toes") and u < 0.024:             # the paw itself goes wholly with its own bone, or its top caves in
        sfx = "L" if s > 0 else "R"                # when the foot above it swings flat
        pb_ = arm.bones[("paw." if f > 0 else "toe.") + sfx]
        if seg_dist(p, pb_.head_local, pb_.tail_local) < 0.015: weights.append({pb_.name: 1.0}); continue
    cand = []
    for n in deform:
        if not allowed(n, s, f, u): continue
        bb = arm.bones[n]; d = seg_dist(p, bb.head_local, bb.tail_local) / THICK[n]
        cand.append((d, n))
    cand.sort(); cand = cand[:3]
    w = {n: 1 / (d ** 6 + 1e-6) for d, n in cand}
    # the lower jaw: below the line of the mouth, in front of the cheeks
    jf, ju = RG["jaw"]
    if f > jf and u < ju:
        j = smooth((f - jf) * 120) * smooth((ju - u) * 250)
        tot = sum(w.values()); w = {n: x / tot * (1 - j) for n, x in w.items()}; w["jaw"] = w.get("jaw", 0) + j
    tot = sum(w.values()); weights.append({n: x / tot for n, x in w.items()})
# soften: average each vertex's weights with its neighbours', twice
nbr = [[] for _ in me.vertices]
for e in me.edges:
    a, b = e.vertices; nbr[a].append(b); nbr[b].append(a)
for _ in range(2):
    new = []
    for i, w in enumerate(weights):
        if i in ear_index: new.append(w); continue
        acc = dict((n, x * 2) for n, x in w.items()); k = 2
        for j in nbr[i]:
            if j in ear_index: continue
            for n, x in weights[j].items(): acc[n] = acc.get(n, 0) + x
            k += 1
        top = sorted(acc.items(), key=lambda kv: -kv[1])[:4]; tot = sum(x for _, x in top)
        new.append({n: x / tot for n, x in top})
    weights = new
for i, w in enumerate(weights):
    for n, x in w.items():
        if x > 1e-3: groups[n].add([i], x, 'REPLACE')
body.parent = rig; body.modifiers.new("rig", 'ARMATURE').object = rig
# the face: eyes and mouth follow the head, each lid its own bone
fg = {n: face.vertex_groups.new(name=n) for n in ("head", "lid.L", "lid.R")}
for i, (kind, side) in kind_of.items():
    (fg["lid." + ("L" if side > 0 else "R")] if kind == "lid" else fg["head"]).add([i], 1.0, 'REPLACE')
face.parent = rig; face.modifiers.new("rig", 'ARMATURE').object = rig
wings = None
if SPEC.get("wing"):
    Wg = SPEC["wing"]; wb = bmesh.new(); wv = []
    for side, sfx in ((1, "L"), (-1, "R")):
        P_ = lambda q: V(q[0] * side, *q[1:])
        Sx, Ex, Wx, R = P_(Wg["S"]), P_(Wg["E"]), P_(Wg["W"]), P_(Wg["R"]); F = [P_(q) for q in Wg["F"]]
        # the trailing edge scalloped between the finger tips, drawn in towards the wrist
        edge = [F[0], F[0].lerp(F[1], 0.5).lerp(Wx, 0.28), F[1], F[1].lerp(F[2], 0.5).lerp(Wx, 0.28), F[2], F[2].lerp(R, 0.5).lerp(Wx, 0.3), R, Sx, Ex]
        rim = edge + [edge[0]]
        for a, b in zip(rim, rim[1:]):                         # a fan from the wrist, each slice subdivided
            vs = [[None] * (k + 1) for k in range(5)]
            for k in range(5):
                for m in range(k + 1):
                    q = Wx + (a - Wx) * (k / 4) + (b - a) * (m / 4) if k else Wx
                    vs[k][m] = wb.verts.new(q); wv.append((vs[k][m], sfx))
            for k in range(4):
                for m in range(k + 1):
                    wb.faces.new((vs[k][m], vs[k + 1][m], vs[k + 1][m + 1]))
                    if m < k: wb.faces.new((vs[k][m], vs[k + 1][m + 1], vs[k][m + 1]))
    bmesh.ops.remove_doubles(wb, verts=wb.verts, dist=1e-5)
    wb.verts.ensure_lookup_table(); wb.normal_update()
    wme = bpy.data.meshes.new(WHO + "_wings"); wb.to_mesh(wme); wb.free()
    for p in wme.polygons: p.use_smooth = True
    wings = bpy.data.objects.new(WHO + "_wings", wme); sc.collection.objects.link(wings)
    wmat = bpy.data.materials.new("wing"); wme.materials.append(wmat)
    wcol = wme.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT'); wme.color_attributes.active_color = wcol
    names = lambda sfx: ["humerus." + sfx, "forewing." + sfx] + [f"finger{i + 1}." + sfx for i in range(len(Wg["F"]))]
    wg = {n: wings.vertex_groups.new(name=n) for sfx in "LR" for n in names(sfx)}
    web, vein = srgb("#6b4a98"), srgb("#3a2260")
    for v in wme.vertices:
        sfx = "L" if v.co.x > 0 else "R"
        ds = sorted((seg_dist(v.co, arm.bones[n].head_local, arm.bones[n].tail_local), n) for n in names(sfx))[:2]
        w = {n: 1 / (d ** 4 + 1e-7) for d, n in ds}; tot = sum(w.values())
        for n, x in w.items(): wg[n].add([v.index], x / tot, 'REPLACE')
        c = web.lerp(vein, smooth((0.006 - ds[0][0]) * 300))   # darker along the bones
        wcol.data[v.index].color = (*c, 1)
    wings.parent = rig; wings.modifiers.new("rig", 'ARMATURE').object = rig

# ================================================================ posing
# A pose is built in armature space: the torso placed and turned, each bone of the spine, neck, head and tail bent
# relative to its parent (about the animal's own axes), then every leg solved onto its paw target.
def local(name, R):
    """A bend R (about the animal's axes) as this bone's own local rotation."""
    r = REST[name].to_3x3()
    return (r.inverted() @ R @ r).to_4x4()
def fk(basis):
    pose = {}
    for n in ORDER:
        p = PARENT[n]; B = basis.get(n, Matrix.Identity(4))
        pose[n] = (pose[p] @ REST[p].inverted() @ REST[n] if p else REST[n]) @ B
    return pose
def aim(basis, pose, n, head, tail):
    """Point bone n from head to tail (armature space), keeping its roll with its parent's."""
    p = PARENT[n]; carried = pose[p] @ REST[p].inverted() @ REST[n]
    y = (tail - head).normalized(); xr = carried.to_3x3() @ Vector((1, 0, 0))
    x = (xr - y * xr.dot(y)).normalized(); z = x.cross(y)
    M = Matrix((x, y, z)).transposed().to_4x4(); M.translation = head
    basis[n] = carried.inverted() @ M; pose[n] = M
def leg(basis, pose, names, toe, foot_dir, pole, drop=0.0):
    up, lo, ft = names
    p = PARENT[up]; H = (pose[p] @ REST[p].inverted() @ REST[up]).translation - Vector((0, 0, drop))
    a, b, c = LEN[up], LEN[lo], LEN[ft]
    W = toe - foot_dir.normalized() * c
    d = W - H; dist = clamp(d.length, abs(a - b) + 1e-4, a + b - 1e-4); uu = d.normalized(); W = H + uu * dist
    A = math.acos(clamp((a * a + dist * dist - b * b) / (2 * a * dist), -1, 1))
    nn = (pole - uu * pole.dot(uu)).normalized()
    K = H + (uu * math.cos(A) + nn * math.sin(A)) * a
    aim(basis, pose, up, H, K); aim(basis, pose, lo, K, W); aim(basis, pose, ft, W, W + foot_dir.normalized() * c)

LEGS = {"FL": ("upperarm.L", "forearm.L", "hand.L"), "FR": ("upperarm.R", "forearm.R", "hand.R"),
        "BL": ("thigh.L", "shin.L", "foot.L"), "BR": ("thigh.R", "shin.R", "foot.R")}
TOE = {k: (arm.bones[v[2]].tail_local.copy()) for k, v in LEGS.items()}            # paws at rest
FOOT = {k: (arm.bones[v[2]].tail_local - arm.bones[v[2]].head_local).normalized() for k, v in LEGS.items()}
TOEB = {"FL": "paw.L", "FR": "paw.R", "BL": "toe.L", "BR": "toe.R"} if SPEC.get("toes") else {}
HIP0 = V(*SPEC["root"])
EYE_OPEN = D(SPEC["eye"].get("open", 106))   # the lids, as modelled, are shut; open turns them up and back over the brow

class Pose:
    def __init__(self):
        self.off = Vector((0, 0, 0)); self.rot = I3.copy(); self.pivot = HIP0.copy()
        self.bend = {}                                  # bone -> rotation about the animal's axes
        self.jaw = 0.0; self.ears = [I3, I3]; self.lids = [1.0, 1.0]   # lids: 1 open, 0 shut
        self.paws = {k: ("ground", TOE[k].copy(), 0.0) for k in LEGS}   # (mode, point, foot pitch)
        self.wing = (0.0, 0.0)                          # wings: how far spread (0 folded, 1 open), and raised (rad)
        self.flat = set()                               # paws laid flat on the floor, whatever the leg above is doing
        self.poles = {}                                 # a leg's knee or elbow aimed this way (world), not the torso's
        self.sling = 0.0                                # how far the chest sinks between the shoulders (sitting: the
                                                        # forelegs hang from muscle, not a joint, so the tops slide)
        self.tail_path = None                           # points (armature space) to lay the tail along, root first
        self.head_level = None                          # (yaw, pitch down, tilt) deg: the head set against the floor, not
                                                        # the body -- off the neck's heading, its crown up
    def add(self, name, R): self.bend[name] = R @ self.bend.get(name, I3)

def build(P):
    basis = {}
    R = P.rot @ P.bend.get("hips", I3)
    M = Matrix.Translation(P.off) @ Matrix.Translation(P.pivot) @ R.to_4x4() @ Matrix.Translation(-P.pivot) @ REST["hips"]
    basis["hips"] = REST["hips"].inverted() @ M
    for n, R in P.bend.items():
        if n != "hips": basis[n] = local(n, R)
    basis["jaw"] = local("jaw", nose_up(-P.jaw))
    for i, sfx in enumerate("LR"):
        if "ear." + sfx in REST: basis["ear." + sfx] = local("ear." + sfx, P.ears[i])
        basis["lid." + sfx] = local("lid." + sfx, nose_up(EYE_OPEN * P.lids[i]))
    pose = fk(basis)
    body = (pose["hips"] @ REST["hips"].inverted()).to_3x3()       # how the torso has turned
    chest = (pose["chest"] @ REST["chest"].inverted()).to_3x3()
    for k, names in LEGS.items():
        mode, pt, fp = P.paws[k]
        frame = chest if k[0] == "F" else body
        hd = frame @ Vector((0, -1, 0)); yaw = Matrix.Rotation(math.atan2(hd.x, -hd.y), 3, 'Z')   # the torso's heading
        par = PARENT[names[0]]; J = (pose[par] @ REST[par].inverted() @ REST[names[0]]).translation
        if mode == "ground": toe = pt
        elif mode == "floor": toe = Vector((J.x, J.y, 0.0)) + yaw @ pt     # on the floor by the shoulder / hip, turned with the body
        else: toe = J + frame @ pt               # relative to the shoulder / hip, in the torso's frame
        fdir = (frame if mode == "rel" else yaw if mode == "floor" else I3) @ (nose_up(fp) @ FOOT[k])
        pole = P.poles.get(k) or ((yaw if mode == "floor" else frame) @ (Vector((0, 1, 0)) if k[0] == "F" else Vector((0, -1, 0))))   # elbows back, knees forward
        leg(basis, pose, names, toe, fdir, pole, P.sling if k[0] == "F" else 0.0)
        tb = TOEB.get(k)
        if tb and k in P.flat and mode in ("ground", "floor"):    # the paw flat, its tip on the target, heading where the foot does
            fd = pose[names[2]].to_3x3() @ Vector((0, 1, 0)); hd = Vector((fd.x, fd.y, 0.0))
            hd = hd.normalized() if hd.length > 1e-3 else (body @ Vector((0, -1, 0)))
            aim(basis, pose, tb, toe - hd * LEN[tb] + Vector((0, 0, 0.001)), toe)
    if P.head_level is not None:
        yaw_, pitch_, tilt_ = P.head_level
        p_ = PARENT["head"]; carried = pose[p_] @ REST[p_].inverted() @ REST["head"]
        hd = carried.to_3x3() @ Vector((0, 1, 0)); hd = Vector((hd.x, hd.y, 0.0)).normalized()
        fwd = Matrix.Rotation(D(yaw_), 3, 'Z') @ hd; right = fwd.cross(Vector((0, 0, 1))).normalized()
        dn = Matrix.Rotation(D(-pitch_), 3, right)
        fwd = dn @ fwd; upv = Matrix.Rotation(D(tilt_), 3, fwd) @ (dn @ Vector((0, 0, 1)))
        r0 = REST["head"].to_3x3(); y0 = Vector((0, 1, 0)); u0 = r0.inverted() @ Vector((0, 0, 1))
        u0 = (u0 - y0 * u0.dot(y0)).normalized(); upv = (upv - fwd * upv.dot(fwd)).normalized()
        F0 = Matrix((y0, u0, y0.cross(u0))).transposed(); F1 = Matrix((fwd, upv, fwd.cross(upv))).transposed()
        M = (F1 @ F0.inverted()).to_4x4(); M.translation = carried.translation
        basis["head"] = carried.inverted() @ M; pose["head"] = M
    if P.tail_path:                              # points, or a function of the posed body that gives them
        lay_tail(basis, pose, P.tail_path(pose) if callable(P.tail_path) else P.tail_path)
    if SPEC.get("wing"):                         # each joint between folded and spread, raised about the shoulder
        Wg = SPEC["wing"]; spread, lift = P.wing
        for side, sfx in ((1, "L"), (-1, "R")):
            P_ = lambda q: V(q[0] * side, *q[1:])
            S0 = P_(Wg["S"]); par = PARENT["humerus." + sfx]
            carry = pose[par] @ REST[par].inverted()                     # how the chest has moved
            up = roll_right(lift * side)
            def at(rest, fold): return carry @ (S0 + up @ (P_(fold).lerp(P_(rest), spread) - S0))
            S = carry @ S0
            E = S + (at(Wg["E"], Wg["fold"]["E"]) - S).normalized() * LEN["humerus." + sfx]
            Wt = E + (at(Wg["W"], Wg["fold"]["W"]) - at(Wg["E"], Wg["fold"]["E"])).normalized() * LEN["forewing." + sfx]
            aim(basis, pose, "humerus." + sfx, S, E); aim(basis, pose, "forewing." + sfx, E, Wt)
            for i in range(len(Wg["F"])):
                n = f"finger{i + 1}." + sfx
                tip = Wt + (at(Wg["F"][i], Wg["fold"]["F"][i]) - at(Wg["W"], Wg["fold"]["W"])).normalized() * LEN[n]
                aim(basis, pose, n, Wt, tip)
    return basis

def lay_tail(basis, pose, path):
    """Each tail bone in turn from its root along a smooth curve through the path's points, every joint on the curve."""
    start = (pose["hips"] @ REST["hips"].inverted() @ REST[TAILS[0]]).translation
    pts = [start] + [Vector(q) for q in path]
    ext = [pts[0] * 2 - pts[1]] + pts + [pts[-1] * 2 - pts[-2]]
    dense = []
    for i in range(1, len(ext) - 2):                 # Catmull-Rom through every point
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for k in range(16):
            t = k / 16
            dense.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
    dense.append(pts[-1])
    cur, j = start, 1
    for n in TAILS:
        L_ = LEN[n]
        while j < len(dense) and (dense[j] - cur).length < L_: j += 1
        if j >= len(dense):                          # past the end: on in the same direction
            nxt = cur + (dense[-1] - dense[-2]).normalized() * L_
        else:
            a, b = dense[j - 1], dense[j]; lo, hi = 0.0, 1.0
            for _ in range(30):
                m = (lo + hi) / 2
                if (a.lerp(b, m) - cur).length < L_: lo = m
                else: hi = m
            nxt = a.lerp(b, lo)
        aim(basis, pose, n, cur, nxt); cur = nxt

# ================================================================ the clips
CLIPS = {}
def clip(name, seconds, loop=True):
    def reg(fn): CLIPS[name] = (fn, seconds, loop); return fn
    return reg
def breathe(P, t, rate=0.3, amt=1.0):
    b = math.sin(TAU * rate * t) * amt
    P.add("chest", nose_up(D(0.7) * b)); P.add("spine", nose_up(D(-0.35) * b))
def tail_curve(P, base_up, curl, wave=0.0, phase=0.0, side=0.0, lag=0.55):
    """base_up: the first segment up (deg); curl: each further segment up; a travelling wave sideways."""
    for i, n in enumerate(TAILS):
        R = tail_up(D(base_up if i == 0 else curl)) @ turn_left(D(side + wave * math.sin(phase - i * lag)))
        P.add(n, R)
def head_level(P, pitch=0.0):
    """Hold the head at a pitch against the torso's own pitch (so it looks ahead while the body tips)."""
    P.add("neck", nose_up(D(pitch)))
def ears(P, back=0.0, out=0.0, l=None, r=None):
    P.ears = [nose_up(D(back if l is None else l)) @ roll_right(D(-out)), nose_up(D(back if r is None else r)) @ roll_right(D(out))]

def stand(t=0.0):
    P = Pose(); breathe(P, t)
    tail_curve(P, -38, 13, wave=5, phase=TAU * t / 4)
    P.add("neck", nose_up(D(14))); P.add("head", nose_up(D(-14)))
    return P

@clip("Idle", 4.0)
def idle(t):
    P = stand(t)
    w = math.sin(TAU * t / 4)
    P.off = V(0.002 * w, 0.002 * math.sin(TAU * t / 2), 0.0015 * math.sin(TAU * t / 4 + 1))
    P.rot = roll_right(D(1.2 * w))
    P.add("head", turn_left(D(4 * math.sin(TAU * t / 4 + 0.7))) @ nose_up(D(2 * math.sin(TAU * t / 2))))
    ears(P, 2 * math.sin(TAU * t / 4 + 2), 4)
    return P

# gaits: phase of each foot (0 = it touches down), the share of the cycle it's on the ground, the step, the lift
NEUTRAL = {k: TOE[k] + V(0, -0.018, 0) for k in LEGS}
GAITS = {}
def gait(P, t, period, speed, duty, phases, lift, flex):
    step = speed * duty * period
    for k, ph in phases.items():
        x = (t / period + ph) % 1.0
        if x < duty:
            s = x / duty; df, z, fl = step / 2 - step * s, 0.0, 0.0
        else:
            s = (x - duty) / (1 - duty); e = (1 - math.cos(PI * s)) / 2
            df, z, fl = -step / 2 + step * e, lift[k[0]] * math.sin(PI * s) ** 0.8, flex[k[0]] * math.sin(PI * s)
        P.paws[k] = ("ground", NEUTRAL[k] + V(0, df, z), fl)

@clip("Walk", SPEC["gaits"]["walk"][0])
def walk(t):
    T, v = SPEC["gaits"]["walk"]; GAITS["Walk"] = v
    P = Pose()
    gait(P, t, T, v, 0.62, {"BL": 0.0, "FL": 0.25, "BR": 0.5, "FR": 0.75}, {"F": 0.028, "B": 0.032}, {"F": D(-55), "B": D(-25)})
    ph = TAU * t / T
    P.off = V(0.003 * math.sin(ph), 0, -0.004 + 0.004 * math.cos(2 * ph))
    P.rot = roll_right(D(1.6 * math.sin(ph))) @ turn_left(D(1.5 * math.sin(ph + 0.6)))
    P.add("chest", nose_up(D(1.2 * math.sin(2 * ph + 0.8))) @ turn_left(D(-2.5 * math.sin(ph))))
    P.add("neck", nose_up(D(-4 + 1.5 * math.sin(2 * ph + 2.2))))
    P.add("head", nose_up(D(-4 - 1.2 * math.sin(2 * ph + 2.2))) @ turn_left(D(2 * math.sin(ph))))
    tail_curve(P, 12, 6, wave=8, phase=ph)
    ears(P, -4, 5)
    return P

@clip("Run", SPEC["gaits"]["run"][0])
def run(t):
    T, v = SPEC["gaits"]["run"]; GAITS["Run"] = v
    P = Pose()
    gait(P, t, T, v, 0.42, {"FL": 0.0, "BR": 0.02, "FR": 0.5, "BL": 0.52}, {"F": 0.05, "B": 0.055}, {"F": D(-70), "B": D(-35)})
    ph = TAU * t / T
    P.off = V(0, 0, -0.006 + 0.008 * math.cos(2 * ph))
    P.rot = nose_up(D(-3)) @ roll_right(D(2 * math.sin(ph)))
    P.add("chest", nose_up(D(2 * math.sin(2 * ph))))
    P.add("neck", nose_up(D(-12))); P.add("head", nose_up(D(6)))
    tail_curve(P, 20, 2, wave=5, phase=ph)
    ears(P, 18, 3)
    return P

def sit_pose(t=0.0):
    """Sitting up: the pelvis down on the haunches and pitched up, the back rounded, the chest over straight forelegs,
    the head level above the chest; hind feet flat beside the front paws, the tail round the side."""
    P = Pose(); breathe(P, t, 0.25)
    P.pivot = HIP0.copy()
    # the rump down on the floor; the back bowed down to the shoulders, which stay as high as the straight forelegs
    # reach (about 15 cm); the neck carries the head up from there
    P.off = V(0, 0.0, -0.174)
    P.rot = nose_up(D(56))
    P.add("spine", nose_up(D(-10))); P.add("chest", nose_up(D(-2)))
    P.add("neck", nose_up(D(-31))); P.add("head", nose_up(D(-12)))
    P.sling = 0.055                                 # a cat's shoulder blade slides 5-6 cm on the ribs
    f0 = SPEC["front"][3][1]
    for k, s in (("FL", 1), ("FR", -1)): P.paws[k] = ("ground", V(0.033 * s, f0 - 0.100, 0.010), D(-8))
    for k, s in (("BL", 1), ("BR", -1)): P.paws[k] = ("ground", V(0.050 * s, f0 - 0.227, 0.010), D(56))   # hocks back under the rump
    P.flat |= {"BL", "BR"}
    P.poles.update(BL=V(0, 1, 0), BR=V(0, 1, 0))     # knees forward along the floor, low, the shins sloping back to the hocks
    # the tail off the rump to the floor, and round the right side towards the front paws
    g = 0.013
    P.tail_path = [V(-0.004, -0.205, 0.026), V(-0.030, -0.226, g), V(-0.072, -0.207, g), V(-0.097, -0.155, g),
                   V(-0.103, -0.088, g), V(-0.094, -0.022, g), V(-0.072, 0.040, g), V(-0.046, 0.092, g)]
    ears(P, 0, 6)
    return P

@clip("Sit", 4.0)
def sit(t):
    P = sit_pose(t)
    P.add("head", turn_left(D(3 * math.sin(TAU * t / 4))))
    return P

def lie_pose(t=0.0, rate=0.25):
    P = Pose(); breathe(P, t, rate, 1.3)
    P.pivot = V(0, 0.0, 0.20)
    # a loaf: settled on paws folded under the chest, which lift it a little; the head drawn in, eyes half shut
    P.off = V(0, 0.0, -0.110); P.rot = nose_up(D(6))       # the rump settled, not hitched up to spring
    P.add("neck", nose_up(D(-12))); P.add("head", nose_up(D(6)))
    for k, s in (("FL", 1), ("FR", -1)): P.paws[k] = ("floor", V(0.004 * s, 0.002, 0.012), D(-147))   # paws turned back under the wrists
    P.lids = [0.55, 0.55]
    # hind legs folded along the sides: knees forward and low by the belly, hocks behind, feet flat on the floor
    for k, s in (("BL", 1), ("BR", -1)): P.paws[k] = ("ground", V(0.058 * s, -0.096, 0.010), D(56))
    P.flat |= {"BL", "BR"}; P.poles.update(BL=V(0, 1, 0), BR=V(0, 1, 0))
    # the tail down off the rump onto the floor, and round the right side (it had dipped through the floor)
    g = 0.013
    P.tail_path = [V(-0.008, -0.212, 0.050), V(-0.026, -0.250, g), V(-0.064, -0.262, g), V(-0.096, -0.230, g),
                   V(-0.108, -0.170, g), V(-0.104, -0.100, g), V(-0.092, -0.035, g)]
    ears(P, 2, 8)
    return P

@clip("Lie", 4.0)
def lie(t): return lie_pose(t)

def tail_wrap(pose, lift=0.034, g=0.013):
    """A curled-up body's tail: off the rump down to the floor, then round the outside of the ring towards the nose."""
    ring = [pose[n].translation for n in ("hips", "spine", "chest", "neck")] + [pose["head"] @ Vector((0, LEN["head"], 0))]
    ring = [Vector((q.x, q.y, 0.0)) for q in ring]
    C = sum(ring, Vector()) / len(ring)
    T0 = pose[TAILS[0]].translation; T0f = Vector((T0.x, T0.y, 0.0)); out = (T0f - C).normalized()
    R = max(sum((q - C).length for q in ring) / len(ring) + 0.042, (T0f - C).length + 0.010)
    a0 = math.atan2(out.y, out.x); L = sum(LEN[n] for n in TAILS)
    pts = [T0f + out * 0.016 + Vector((0, 0, lift))]
    for k in range(1, 9):                        # clockwise from above: the body curls the other way
        a = a0 - 0.12 - (k / 8) * (L / R) * 1.05
        pts.append(Vector((C.x + math.cos(a) * R, C.y + math.sin(a) * R, g)))
    return pts

@clip("Sleep", 6.0)
def sleep(t):
    """Curled up in a ring on the floor: low, rolled a little onto the right side with the belly and paws inside the ring,
    the spine bent round to the left until the head rests by the hind feet, the tail round the outside to the nose."""
    P = Pose(); breathe(P, t, 1 / 6, 1.3)
    P.pivot = V(0, -0.02, 0.19)
    roll = D(16)
    up = roll_right(-roll) @ Vector((0, 0, 1))     # the floor's vertical, seen from the rolled body: curl about that, or
    curl = lambda a: Matrix.Rotation(D(a), 3, up)   # the ring tips up off the floor
    P.off = V(-0.075, -0.072, -0.118); P.rot = turn_left(D(-75)) @ roll_right(roll)    # the ring centred where the cat lay
    P.add("hips", curl(-20))
    P.add("spine", curl(58)); P.add("chest", nose_up(D(-10)) @ curl(60))
    P.add("neck", nose_up(D(-62)) @ curl(62)); P.head_level = (38, 18, 12)          # crown up, chin down, turned on round the ring
    # forearms along the floor under the chin, paws flat; hind legs folded against the belly, feet flat ahead of the hips
    P.paws["FL"] = ("floor", V(0.075, 0.050, 0.010), D(33))     # in towards the ring's middle, under the chin, forearms
    P.paws["FR"] = ("floor", V(0.060, 0.082, 0.010), D(33))     # flat (reaching far enough that the elbows clear the floor)
    for k, s in (("BL", 1), ("BR", -1)): P.paws[k] = ("floor", V(0.034 + 0.012 * s, 0.046, 0.010), D(56))
    P.flat = {"BL", "BR", "FL", "FR"}
    P.tail_path = tail_wrap
    P.lids = [0.0, 0.0]; ears(P, 2, 3)          # relaxed and up: laid back they read as a flopped head
    return P

@clip("Jump", 1.2, loop=False)
def jump(t):
    """Normalised: crouch 0-.30, push off .30-.40 (paws still down), air .40-.74, land .74-.84, settle to 1.
    The page flies the root along the arc and pitches it to follow; this is what the body does."""
    u = t / 1.2
    P = stand(t * 0.2)
    crouch = ramp(u, 0.0, 0.28) * (1 - ramp(u, 0.30, 0.38))
    push = ramp(u, 0.30, 0.40) * (1 - ramp(u, 0.42, 0.50))
    air = ramp(u, 0.40, 0.46) * (1 - ramp(u, 0.70, 0.76))
    land = env(u, 0.74, 0.80, 0.84, 1.0)
    P.off = V(0, -0.012 * crouch, -0.055 * crouch + 0.03 * push - 0.035 * land)
    P.rot = nose_up(D(6 * crouch + 26 * push - 4 * land))
    P.add("neck", nose_up(D(-8 * crouch - 14 * push + 6 * air))); P.add("head", nose_up(D(18 * crouch + 6 * push)))
    ears(P, -6 * crouch + 18 * air, 4)
    # tail: low and still while gathering, out behind for balance in the air
    P.bend.update({n: I3 for n in TAILS})
    tail_curve(P, lerp(-38, -15, crouch) + 50 * air, lerp(13, 4, max(crouch, air)) - 3 * land)
    # front paws leave first and reach; back paws push until .40, trail, then tuck
    reach = ramp(u, 0.33, 0.45); tuck = ramp(u, 0.58, 0.72)
    if 0.33 < u < 0.76:
        for k, s in (("FL", 1), ("FR", -1)):
            P.paws[k] = ("rel", V(0, lerp(0.02, 0.08, reach) - 0.03 * tuck, lerp(-0.15, -0.10, reach) - 0.06 * tuck), D(-60) * (1 - tuck))
    open_ = env(u, 0.30, 0.42, 0.74, 0.92)
    P.wing = (open_, (D(30) * math.sin(TAU * u * 4.2) + D(10)) * open_)
    if 0.40 < u < 0.78:
        for k, s in (("BL", 1), ("BR", -1)):
            P.paws[k] = ("rel", V(0, lerp(-0.07, 0.03, tuck), lerp(-0.14, -0.11, tuck)), D(-40) * (1 - tuck))
    return P

@clip("Stretch", 4.2, loop=False)
def stretch(t):
    """Up from a curl or a sit: a long play bow with a yawn, then each back leg stretched out behind."""
    P = stand(t)
    bow = env(t, 0.1, 0.8, 1.7, 2.3); yawn = env(t, 0.8, 1.15, 1.45, 1.8); hind = env(t, 2.4, 2.9, 3.3, 3.9)
    P.pivot = V(0, -0.15, 0.18)
    P.off = V(0, 0.01 * bow + 0.03 * hind, 0.01 * bow - 0.01 * hind)
    P.rot = nose_up(D(-24 * bow + 4 * hind))
    P.add("spine", nose_up(D(6 * bow))); P.add("neck", nose_up(D(26 * bow + 12 * yawn))); P.add("head", nose_up(D(6 * bow + 20 * yawn)))
    P.jaw = D(38) * yawn; P.lids = [1 - 0.85 * yawn] * 2; ears(P, 14 * bow + 30 * yawn, 6)
    wide = env(t, 0.3, 0.9, 1.6, 2.2); P.wing = (wide, D(28) * wide + D(6) * math.sin(TAU * t * 1.5) * wide)
    P.bend.update({n: I3 for n in TAILS}); tail_curve(P, lerp(-38, 35, bow), lerp(13, 9, bow), wave=4, phase=t * 2)
    for k, s in (("FL", 1), ("FR", -1)):
        P.paws[k] = ("ground", TOE[k] + V(0, 0.12 * bow + 0.03 * hind, 0), D(-20) * bow)
    P.paws["BL"] = ("ground", TOE["BL"] + V(0, -0.11 * hind, 0.012 * hind), D(-80) * hind)
    return P

@clip("Groom", 4.4, loop=False)
def groom(t):
    """From a sit: the left forepaw up to the mouth, licked, then wiped over the ear, and down again."""
    P = sit_pose(t)
    up = env(t, 0.3, 0.8, 3.4, 3.9); lick = env(t, 0.8, 1.0, 2.2, 2.4); wipe = env(t, 2.3, 2.7, 3.1, 3.5)
    l = math.sin(TAU * 2.6 * t) * lick
    P.add("neck", nose_up(D(-14 * up)) @ turn_left(D(18 * up - 8 * wipe)))
    P.add("head", nose_up(D(-16 * up + 4 * l + 24 * wipe)) @ roll_right(D(-22 * wipe)))
    P.jaw = D(10) * max(0.0, l)
    P.lids = [1 - 0.5 * up] * 2
    paw = V(0.05, 0.20, 0.17).lerp(V(0.07, 0.15, 0.23), wipe)
    if up > 0:
        P.paws["FL"] = ("ground", P.paws["FL"][1].lerp(paw, up), D(-60) * up)
    ears(P, 6 + 20 * wipe, 6)
    return P

@clip("Yawn", 2.6, loop=False)
def yawn(t):
    P = stand(t)
    y = env(t, 0.2, 0.9, 1.5, 2.0); hd = env(t, 0.0, 0.6, 1.8, 2.5)
    P.add("neck", nose_up(D(10 * hd))); P.add("head", nose_up(D(18 * hd)))
    P.jaw = D(42) * y; P.lids = [1 - 0.9 * y] * 2; ears(P, 34 * y, 10 * y)
    P.wing = (0.25 * y, D(10) * y)
    return P

@clip("LookAround", 3.4, loop=False)
def look_around(t):
    P = stand(t)
    a = 46 * env(t, 0.2, 0.7, 1.3, 1.7) - 40 * env(t, 1.6, 2.1, 2.6, 3.1)
    P.add("neck", turn_left(D(a * 0.45))); P.add("head", turn_left(D(a * 0.55)) @ nose_up(D(6 * abs(a) / 46)))
    ears(P, 0, 4, l=-6 * (a > 0), r=-6 * (a < 0))
    return P

# ================================================================ bake the clips into actions
rig.animation_data_create()
for pb in rig.pose.bones: pb.rotation_mode = 'QUATERNION'
LAST = {}
for name, (fn, secs, loop) in CLIPS.items():
    act = bpy.data.actions.new(name); act.use_fake_user = True
    rig.animation_data.action = act
    n = int(round(secs * FPS)); prevq = {}
    for fr in range(n + 1):
        t = (fr % n if loop else fr) / FPS
        B = build(fn(t))
        for pb in rig.pose.bones:
            M = B.get(pb.name, Matrix.Identity(4))
            q = M.to_quaternion()
            if pb.name in prevq and q.dot(prevq[pb.name]) < 0: q.negate()
            prevq[pb.name] = q
            pb.rotation_quaternion = q; pb.keyframe_insert("rotation_quaternion", frame=fr + 1, group=pb.name)
            if pb.name == "hips" or pb.name.startswith(("toe.", "paw.", "upperarm.")):
                pb.location = M.translation; pb.keyframe_insert("location", frame=fr + 1, group=pb.name)
    print(f"  {name}: {n} frames" + (f", ground speed {GAITS[name]} m/s" if name in GAITS else ""))
rig.animation_data.action = bpy.data.actions["Idle"]

# ================================================================ export
for o in list(sc.objects):
    if o.name == "raw": bpy.data.objects.remove(o)
bpy.ops.object.select_all(action='DESELECT')
for o in (rig, body, face, wings):
    if o: o.select_set(True)
bpy.context.view_layer.objects.active = rig
glb = os.path.join(OUT, WHO + ".glb")
bpy.ops.export_scene.gltf(filepath=glb, export_format='GLB', use_selection=True, export_yup=True,
    export_animations=True, export_animation_mode='ACTIONS', export_def_bones=True, export_skins=True,
    export_force_sampling=True, export_vertex_color='ACTIVE', export_all_vertex_colors=False,
    export_active_vertex_color_when_no_material=True, export_materials='EXPORT', export_image_format='WEBP', export_image_quality=88,
    export_anim_slide_to_zero=False, export_optimize_animation_size=True)
print(f"{glb}: {os.path.getsize(glb) / 1e6:.2f} MB, clips: {', '.join(CLIPS)}")
for f in (BAKED if TEX else []):
    if os.path.exists(f): os.remove(f)

# ================================================================ preview: a contact sheet of every clip, and the card picture
def setup_render(w, h, workbench=True):
    r = sc.render; r.resolution_x, r.resolution_y = w, h; r.film_transparent = True
    if workbench:
        r.engine = 'BLENDER_WORKBENCH'; sh = sc.display.shading
        sh.light = 'STUDIO'; sh.color_type = 'TEXTURE' if TEX else 'VERTEX'; sh.show_shadows = True
    cam_data = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cam_data); sc.collection.objects.link(cam); sc.camera = cam
    return cam
def look_from(cam, at, frm, lens=50):
    cam.location = frm; cam.data.lens = lens
    cam.rotation_euler = (at - frm).to_track_quat('-Z', 'Y').to_euler()

if PREVIEW:
    import numpy as np
    cam = setup_render(360, 270)
    look_from(cam, Vector((0, 0.0, 0.16)), Vector((0.70, -0.50, 0.30)), 50)
    tiles = []
    for name, (fn, secs, loop) in CLIPS.items():
        rig.animation_data.action = bpy.data.actions[name]
        n = int(round(secs * FPS))
        row = []
        for k in range(5):
            sc.frame_set(1 + int(n * k / 5))
            path = os.path.join(OUT, f"_tile.png"); sc.render.filepath = path
            bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(path); a = np.array(im.pixels[:]).reshape(im.size[1], im.size[0], 4); bpy.data.images.remove(im)
            row.append(a)
        tiles.append(np.concatenate(row, axis=1))
    sheet = np.concatenate(tiles[::-1], axis=0)
    bg = np.array([0.16, 0.12, 0.09, 1.0]); al = sheet[..., 3:4]; sheet = sheet * al + bg * (1 - al); sheet[..., 3] = 1
    im = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0]); im.pixels = sheet.ravel()
    im.filepath_raw = os.path.join(OUT, WHO + "_sheet.png"); im.file_format = 'PNG'; im.save()
    os.remove(os.path.join(OUT, "_tile.png"))
    print("sheet:", im.filepath_raw, "rows (top to bottom):", ", ".join(CLIPS))
    rig.animation_data.action = bpy.data.actions["Idle"]; sc.frame_set(1); row = []
    hc = (rig.matrix_world @ rig.pose.bones["head"].head).copy() + Vector((0, -0.04, 0.01))
    for frm in (Vector((0.16, -0.30, 0.06)), Vector((0.0, -0.34, 0.03)), Vector((0.30, -0.02, 0.02))):
        look_from(cam, hc, hc + frm, 60)
        path = os.path.join(OUT, "_tile.png"); sc.render.filepath = path; bpy.ops.render.render(write_still=True)
        im2 = bpy.data.images.load(path); row.append(np.array(im2.pixels[:]).reshape(im2.size[1], im2.size[0], 4)); bpy.data.images.remove(im2)
    face_sheet = np.concatenate(row, axis=1); al = face_sheet[..., 3:4]; face_sheet = face_sheet * al + bg * (1 - al); face_sheet[..., 3] = 1
    im2 = bpy.data.images.new("face", face_sheet.shape[1], face_sheet.shape[0]); im2.pixels = face_sheet.ravel()
    im2.filepath_raw = os.path.join(OUT, WHO + "_face.png"); im2.file_format = 'PNG'; im2.save()
    rows = []
    for name in ("Idle", "Sit", "Lie", "Sleep"):
        rig.animation_data.action = bpy.data.actions[name]; sc.frame_set(1); row = []
        for frm in (Vector((0.70, -0.50, 0.30)), Vector((0.9, 0.0, 0.12)), Vector((0.02, 0.0, 0.95)), Vector((-0.6, 0.55, 0.35))):
            look_from(cam, Vector((0, -0.02, 0.10)), frm, 45)
            path = os.path.join(OUT, "_tile.png"); sc.render.filepath = path; bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(path); row.append(np.array(im.pixels[:]).reshape(im.size[1], im.size[0], 4)); bpy.data.images.remove(im)
        rows.append(np.concatenate(row, axis=1))
    sheet = np.concatenate(rows[::-1], axis=0); al = sheet[..., 3:4]; sheet = sheet * al + bg * (1 - al); sheet[..., 3] = 1
    im = bpy.data.images.new("poses", sheet.shape[1], sheet.shape[0]); im.pixels = sheet.ravel()
    im.filepath_raw = os.path.join(OUT, WHO + "_poses.png"); im.file_format = 'PNG'; im.save(); os.remove(os.path.join(OUT, "_tile.png"))
