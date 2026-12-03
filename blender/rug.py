# Paints the nook's rug: an antique Persian in madder red and indigo, as an image the gothic room maps onto the rug.
#
#   python rug.py            -> art/rug_persian.png
#
# Everything is drawn here: a herati-style lattice field (diamonds, rosettes, lancet leaves), a lobed medallion with
# pendants and corner spandrels, a vine border with rosettes and palmettes between guard stripes. Then it is made to
# look woven and old: drawn with a wobble, stepped into knots, banded where dye lots differ (abrash), and worn pale
# down to the foundation where feet go.
import math, os, random
from PIL import Image, ImageDraw, ImageFilter, ImageChops

W, H = 1600, 1660                     # the rug is 1.68 m x 1.74 m: about a millimetre a pixel
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "art", "rug_persian.png")
RED, RED_D, IND, IND_D, IVO, OCH, GRN, BRN, ROSE = (138, 32, 28), (96, 20, 18), (28, 36, 74), (18, 22, 48), (214, 196, 158), (184, 132, 56), (58, 84, 64), (52, 28, 18), (176, 86, 70)
TAU = 2*math.pi
rnd = random.Random(1887)

def wob(pts, a=1.2):
    return [(x + rnd.uniform(-a, a), y + rnd.uniform(-a, a)) for x, y in pts]

def ellipse_pts(cx, cy, rx, ry, n=36, rot=0.0):
    c, s = math.cos(rot), math.sin(rot)
    return [(cx + rx*math.cos(t)*c - ry*math.sin(t)*s, cy + rx*math.cos(t)*s + ry*math.sin(t)*c) for t in [TAU*i/n for i in range(n)]]

def leaf(d, cx, cy, length, width, ang, fill, outline=BRN):
    pts = []
    for i in range(13):
        t = i/12; r = width*math.sin(math.pi*t)
        pts.append((t*length - length/2, r))
    pts += [(x, -y) for x, y in reversed(pts)]
    c, s = math.cos(ang), math.sin(ang)
    d.polygon(wob([(cx + x*c - y*s, cy + x*s + y*c) for x, y in pts], 0.8), fill=fill, outline=outline)

def rosette(d, cx, cy, r, petals, fill, centre, outline=BRN):
    for i in range(petals):
        a = TAU*i/petals
        d.polygon(wob(ellipse_pts(cx + r*0.55*math.cos(a), cy + r*0.55*math.sin(a), r*0.5, r*0.26, 14, a), 0.6), fill=fill, outline=outline)
    d.ellipse((cx - r*0.32, cy - r*0.32, cx + r*0.32, cy + r*0.32), fill=centre, outline=outline)

def lobed(d, cx, cy, rx, ry, lobes, depth, fill, outline, width=3):
    pts = []
    for i in range(240):
        t = TAU*i/240; k = 1 + depth*abs(math.cos(lobes*t/2))**0.6 - depth*0.5
        pts.append((cx + rx*k*math.cos(t), cy + ry*k*math.sin(t)))
    d.polygon(wob(pts, 0.8), fill=fill)
    d.line(wob(pts + pts[:1], 0.6), fill=outline, width=width)

def field(d, x0, y0, x1, y1):
    d.rectangle((x0, y0, x1, y1), fill=RED)
    S = 92                                                   # the lattice: diamonds, a rosette at each crossing
    cx, cy = (x0 + x1)/2, (y0 + y1)/2
    for i in range(-14, 15):
        for j in range(-14, 15):
            px, py = cx + (i + j)*S/2, cy + (j - i)*S/2*1.05
            if not (x0 - S < px < x1 + S and y0 - S < py < y1 + S): continue
            # lancet leaves along the diamond's sides, alternating ochre and green
            for k, (dx, dy) in enumerate(((S/4, S/4*1.05), (S/4, -S/4*1.05))):
                ang = math.atan2(dy, dx)
                leaf(d, px + dx, py + dy, S*0.52, S*0.075, ang, OCH if (i + j + k) % 2 else GRN)
            rosette(d, px, py, S*0.17, 8, IVO if (i + j) % 2 else ROSE, IND)
            # in each diamond's heart a small indigo flower
            fx, fy = px + S/2, py
            rosette(d, fx, fy, S*0.12, 4, IND, OCH)

def medallion(d, cx, cy):
    lobed(d, cx, cy, 300, 330, 16, 0.10, IND, IVO, 4)
    lobed(d, cx, cy, 255, 282, 16, 0.10, IND_D, OCH, 2)
    for i in range(16):                                       # arabesque petals round the inside of the rim
        a = TAU*i/16
        leaf(d, cx + 205*math.cos(a), cy + 228*math.sin(a), 70, 13, a + math.pi/2, OCH if i % 2 else ROSE)
    lobed(d, cx, cy, 150, 165, 8, 0.22, RED, IVO, 3)
    for i in range(8):
        a = TAU*i/8 + TAU/16
        leaf(d, cx + 88*math.cos(a), cy + 98*math.sin(a), 64, 14, a, IVO)
    rosette(d, cx, cy, 52, 12, OCH, IND)
    for sgn in (-1, 1):                                       # pendants along the long axis
        py = cy + sgn*395
        lobed(d, cx, py, 62, 48, 6, 0.2, IND, IVO, 3)
        rosette(d, cx, py, 26, 8, ROSE, OCH)
        d.line(wob([(cx, cy + sgn*330), (cx, py - sgn*48)], 0.5), fill=IVO, width=5)

def spandrels(d, x0, y0, x1, y1):
    for (sx, sy) in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
        d.pieslice((sx - 250, sy - 270, sx + 250, sy + 270), 0, 360, fill=IND)
        d.arc((sx - 250, sy - 270, sx + 250, sy + 270), 0, 360, fill=IVO, width=4)
        for k in range(5):
            a = math.atan2(((y0 + y1)/2) - sy, ((x0 + x1)/2) - sx) + (k - 2)*0.32
            leaf(d, sx + 150*math.cos(a), sy + 160*math.sin(a), 80, 14, a, OCH if k % 2 else ROSE)
        rosette(d, sx + 70*math.copysign(1, (x0 + x1)/2 - sx), sy + 75*math.copysign(1, (y0 + y1)/2 - sy), 30, 8, IVO, RED)

def border(d, x0, y0, x1, y1, w):
    """The main border: indigo, with a vine meandering round it bearing rosettes and palmettes."""
    d.rectangle((x0, y0, x1, y1), fill=IND)
    d.rectangle((x0 + w, y0 + w, x1 - w, y1 - w), fill=(0, 0, 0, 0))
    def run(ax, ay, bx, by, inward):
        L = math.hypot(bx - ax, by - ay); n = max(4, int(L/124)); ux, uy = (bx - ax)/L, (by - ay)/L
        nx, ny = inward
        pts = []
        for i in range(int(L/6) + 1):
            t = i*6; ph = t/L*n*TAU
            off = w/2 + math.sin(ph)*w*0.22
            pts.append((ax + ux*t + nx*off, ay + uy*t + ny*off))
        d.line(wob(pts, 0.5), fill=IVO, width=4)
        for k in range(n):
            t = (k + 0.25)/n*L; px, py = ax + ux*t + nx*(w/2 + w*0.22), ay + uy*t + ny*(w/2 + w*0.22)
            rosette(d, px, py, 26, 8, ROSE if k % 2 else OCH, IVO)
            t2 = (k + 0.75)/n*L; qx, qy = ax + ux*t2 + nx*(w/2 - w*0.22), ay + uy*t2 + ny*(w/2 - w*0.22)
            ang = math.atan2(uy, ux)
            leaf(d, qx, qy, 64, 15, ang + 0.5, GRN); leaf(d, qx, qy, 64, 15, ang - 0.5, OCH)
    run(x0, y0, x1, y0, (0, 1)); run(x1, y0, x1, y1, (-1, 0)); run(x1, y1, x0, y1, (0, -1)); run(x0, y1, x0, y0, (1, 0))
    for (cx, cy) in ((x0 + w/2, y0 + w/2), (x1 - w/2, y0 + w/2), (x0 + w/2, y1 - w/2), (x1 - w/2, y1 - w/2)):
        rosette(d, cx, cy, 34, 8, IVO, RED)

def guard(d, x0, y0, x1, y1, w, ground, dot):
    d.rectangle((x0, y0, x1, y1), fill=ground); d.rectangle((x0 + w, y0 + w, x1 - w, y1 - w), fill=(0, 0, 0, 0))
    step = 26
    for x in range(int(x0 + step), int(x1), step):
        for y in (y0 + w/2, y1 - w/2): d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=dot)
    for y in range(int(y0 + step), int(y1), step):
        for x in (x0 + w/2, x1 - w/2): d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=dot)

def paint():
    im = Image.new("RGBA", (W, H), IVO + (255,)); d = ImageDraw.Draw(im, "RGBA")
    m = 16; g1 = 30; bw = 150; g2 = 26
    fx0, fy0, fx1, fy1 = m + g1 + bw + g2, m + g1 + bw + g2, W - (m + g1 + bw + g2), H - (m + g1 + bw + g2)
    field(d, fx0, fy0, fx1, fy1)
    spandrels(d, fx0, fy0, fx1, fy1)
    medallion(d, W/2, H/2)
    # frame the field (the lattice ran past it)
    over = Image.new("RGBA", (W, H), (0, 0, 0, 0)); od = ImageDraw.Draw(over, "RGBA")
    od.rectangle((0, 0, W, H), fill=BRN + (255,)); od.rectangle((m, m, W - m, H - m), fill=(0, 0, 0, 0))
    guard(od, m, m, W - m, H - m, g1, IVO + (255,), RED + (255,))
    border(od, m + g1, m + g1, W - m - g1, H - m - g1, bw)
    guard(od, fx0 - g2, fy0 - g2, fx1 + g2, fy1 + g2, g2, RED_D + (255,), OCH + (255,))
    # the border run's inner rectangle was left clear; restore the field there
    mask = Image.new("L", (W, H), 0); ImageDraw.Draw(mask).rectangle((fx0, fy0, fx1, fy1), fill=255)
    over.paste((0, 0, 0, 0), mask=mask)
    im = Image.alpha_composite(im, over).convert("RGB")
    # woven: stepped into knots, each knot a slightly different shade
    k = 3
    small = im.resize((W//k, H//k), Image.Resampling.BOX)
    noise = Image.effect_noise(small.size, 14).convert("L")
    small = ImageChops.add(small, Image.merge("RGB", [noise]*3), 1.0, -128)
    im = small.resize((W, H), Image.Resampling.NEAREST).filter(ImageFilter.GaussianBlur(0.7))
    # abrash: dye lots in soft bands across the weave
    band = Image.new("L", (1, H)); ph = rnd.uniform(0, 6)
    for y in range(H): band.putpixel((0, y), int(232 + 22*math.sin(y/H*7.3 + ph) + 12*math.sin(y/H*23 + ph*2)))
    im = ImageChops.multiply(im, Image.merge("RGB", [band.resize((W, H))]*3))
    # wear: faded and thinned to the pale foundation in patches and down the middle, where feet go
    wear = Image.effect_noise((W//40, H//40), 60).convert("L").resize((W, H), Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(30))
    path = Image.new("L", (W, H), 0); pd = ImageDraw.Draw(path)
    pd.ellipse((W*0.22, H*0.02, W*0.78, H*0.98), fill=170); path = path.filter(ImageFilter.GaussianBlur(110))
    wear = ImageChops.add(ImageChops.subtract(wear, Image.new("L", (W, H), 135)).point(lambda v: min(255, v*3)), path)
    faded = Image.blend(im, Image.new("RGB", (W, H), (176, 150, 118)), 0.55)
    im = Image.composite(faded, im, wear.point(lambda v: int(v*0.85)))
    return im

if __name__ == "__main__":
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    paint().save(OUT); print(OUT)
