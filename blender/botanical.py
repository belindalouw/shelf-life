# Paints the two antique botanical prints for the nook's picture frames: hand-coloured engravings of a bouquet
# in a stone urn, in the manner of 18th-century flower-month plates, with a caption block and a cartouche.
#
#   python botanical.py            -> art/botanical_1.png, art/botanical_2.png
#
# Everything is drawn here (no source images): cream laid paper with foxing, a plate mark, sepia line work,
# watercolour washes that miss the lines a little, and hatching in the shadows.
import math, os, random
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageEnhance

W, H = 900, 1260                         # 5:7 plate
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "art")
INK = (62, 44, 30)
PAPER = (236, 226, 202)
WASH = {"rose": (205, 120, 125), "pink": (222, 160, 165), "blush": (232, 190, 180), "yellow": (226, 196, 105),
        "butter": (236, 214, 150), "blue": (120, 140, 190), "violet": (150, 125, 170), "white": (240, 234, 220),
        "red": (180, 70, 60), "peach": (232, 170, 120)}
LEAF = [(110, 135, 85), (95, 120, 80), (130, 145, 95), (85, 110, 90)]

def paper(rnd):
    im = Image.new("RGB", (W, H), PAPER)
    px = im.load()
    noise = Image.effect_noise((W, H), 18).convert("L").filter(ImageFilter.GaussianBlur(1.2))
    im = ImageChops.subtract(im, Image.merge("RGB", [noise.point(lambda v: max(0, v-128)//5)]*3))
    d = ImageDraw.Draw(im, "RGBA")
    for _ in range(40):                  # foxing: small brown age spots
        x, y, r = rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(2, 9)
        d.ellipse((x-r, y-r, x+r, y+r), fill=(160, 110, 60, rnd.randint(18, 45)))
    for i in range(14):                  # chain lines of laid paper
        x = i * W/13
        d.line((x, 0, x, H), fill=(200, 188, 160, 30), width=2)
    return im

def wobble(rnd, pts, amt=1.2):
    return [(x + rnd.uniform(-amt, amt), y + rnd.uniform(-amt, amt)) for x, y in pts]

def wash(layer, pts, col, rnd, alpha=150):
    """A watercolour fill: offset from the line work and a little patchy."""
    d = ImageDraw.Draw(layer, "RGBA"); ox, oy = rnd.uniform(-3, 3), rnd.uniform(-3, 3)
    d.polygon([(x+ox, y+oy) for x, y in pts], fill=(*col, alpha))

def petal(cx, cy, ang, length, width, n=10):
    pts = []
    for i in range(n+1):
        t = i/n; r = width*math.sin(math.pi*t)*(1 - 0.3*t)
        pts.append((t*length, r))
    pts += [(x, -y) for x, y in reversed(pts)]
    ca, sa = math.cos(ang), math.sin(ang)
    return [(cx + x*ca - y*sa, cy + x*sa + y*ca) for x, y in pts]

def hatch(d, box, ang, gap, col, rnd):
    """Parallel shading strokes, clipped to the box."""
    x0, y0, x1, y1 = [int(v) for v in box]; w, h = max(1, x1-x0), max(1, y1-y0)
    tile = Image.new("RGBA", (w, h), (0, 0, 0, 0)); td = ImageDraw.Draw(tile)
    for k in range(-int((w+h)/gap), int((w+h)/gap)):
        if rnd.random() < 0.8: td.line([(k*gap, 0), (k*gap + h*math.tan(ang), h)], fill=col, width=1)
    d._image.alpha_composite(tile, (x0, y0))   # onto the image this Draw paints

def flower(ink, colr, rnd, x, y, kind, col, s):
    di = ImageDraw.Draw(ink, "RGBA")
    if kind == "rosette":                # rose / double flower: rings of petals
        for ring, (k, f) in enumerate(((11, 1.0), (8, 0.7), (6, 0.42))):
            for i in range(k):
                a = TAU*i/k + ring*0.4 + rnd.uniform(-0.15, 0.15)
                p = petal(x, y, a, s*f, s*f*0.42)
                wash(colr, p, tuple(int(c*(0.92 - 0.1*ring)) for c in col), rnd)
                di.line(wobble(rnd, p + [p[0]]), fill=(*INK, 200), width=2)
        di.ellipse((x-s*0.12, y-s*0.12, x+s*0.12, y+s*0.12), fill=(*INK, 160))
    elif kind == "lily":                 # six pointed petals, curled, with stamens
        for i in range(6):
            a = TAU*i/6 + rnd.uniform(-0.2, 0.2)
            p = petal(x, y, a, s*1.25, s*0.26, 12)
            wash(colr, p, col, rnd); di.line(wobble(rnd, p + [p[0]]), fill=(*INK, 210), width=2)
            di.line((x, y, x + s*0.8*math.cos(a), y + s*0.8*math.sin(a)), fill=(*INK, 120), width=1)
        for i in range(6):
            a = TAU*i/6 + 0.5; ex, ey = x + s*0.7*math.cos(a), y + s*0.7*math.sin(a)
            di.line((x, y, ex, ey), fill=(*INK, 200), width=1); di.ellipse((ex-3, ey-3, ex+3, ey+3), fill=(150, 90, 40, 230))
    elif kind == "spray":                # many small florets on a branching head (lilac, phlox)
        for _ in range(int(s*1.4)):
            a = rnd.uniform(0, TAU); r = s*math.sqrt(rnd.random())
            fx, fy = x + r*math.cos(a), y + r*math.sin(a)*1.3; q = rnd.uniform(4, 7)
            for i in range(4):
                p = petal(fx, fy, TAU*i/4 + a, q, q*0.55, 6); wash(colr, p, col, rnd, 170)
                di.line(p + [p[0]], fill=(*INK, 150), width=1)
    elif kind == "daisy":                # many narrow petals round a full centre
        for i in range(18):
            a = TAU*i/18 + rnd.uniform(-0.05, 0.05)
            p = petal(x, y, a, s, s*0.16, 8); wash(colr, p, col, rnd)
            di.line(p + [p[0]], fill=(*INK, 190), width=1)
        di.ellipse((x-s*0.28, y-s*0.28, x+s*0.28, y+s*0.28), fill=(200, 150, 50, 230), outline=(*INK, 220), width=2)
        for _ in range(25):
            a, r = rnd.uniform(0, TAU), rnd.uniform(0, s*0.25)
            di.point((x + r*math.cos(a), y + r*math.sin(a)), fill=(*INK, 220))
    elif kind == "bells":                # a nodding stem of bells
        for i in range(5):
            bx, by = x + i*s*0.35, y + i*s*0.22 + (i % 2)*s*0.2
            p = [(bx - s*0.18, by), (bx - s*0.2, by + s*0.38), (bx, by + s*0.32), (bx + s*0.2, by + s*0.38), (bx + s*0.18, by)]
            wash(colr, p, col, rnd); di.line(wobble(rnd, p), fill=(*INK, 210), width=2)
            di.line((bx, by, bx - s*0.1, by - s*0.25), fill=(*INK, 160), width=1)
    elif kind == "tulip":
        for a in (-0.35, 0.0, 0.35):
            p = petal(x, y + s*0.6, -math.pi/2 + a, s*1.2, s*0.45, 10)
            wash(colr, p, col, rnd); di.line(wobble(rnd, p + [p[0]]), fill=(*INK, 210), width=2)
        hatch(di, (x - s*0.3, y - s*0.2, x + s*0.3, y + s*0.5), 0.5, 5, (*INK, 50), rnd)

def leaf(ink, colr, rnd, x, y, a, s):
    p = petal(x, y, a, s, s*0.32, 10)
    wash(colr, p, rnd.choice(LEAF), rnd, 160)
    d = ImageDraw.Draw(ink, "RGBA"); d.line(wobble(rnd, p + [p[0]], 0.8), fill=(*INK, 200), width=2)
    d.line((x, y, x + s*0.9*math.cos(a), y + s*0.9*math.sin(a)), fill=(*INK, 140), width=1)
    for k in range(1, 6):                # veins
        t = k/6; mx, my = x + s*t*math.cos(a), y + s*t*math.sin(a)
        for sgn in (-1, 1):
            b = a + sgn*0.7
            d.line((mx, my, mx + s*0.12*math.cos(b), my + s*0.12*math.sin(b)), fill=(*INK, 90), width=1)

TAU = 2*math.pi

def urn(ink, colr, rnd, cx, top, bottom):
    """A stone urn: lip, bowl with gadrooning, stem, square plinth; washed grey-green and hatched."""
    d = ImageDraw.Draw(ink, "RGBA"); dc = ImageDraw.Draw(colr, "RGBA")
    bw = 130; lip = top; bowl_b = top + 150; stem_b = bowl_b + 40; base = stem_b + 22
    bowl = [(cx - bw, lip + 18)] + [(cx + bw*math.cos(math.pi - math.pi*t), lip + 18 + 120*math.sin(math.pi*t)**0.8) for t in [i/20 for i in range(21)]]
    bowl = [(cx - bw*math.cos(math.pi*t), lip + 18 + 125*math.sin(math.pi*t*0.5)**1.4) for t in [i/24 for i in range(25)]]
    bowl = [(cx - bw + 2*bw*t, lip + 18 + 125*(1 - (2*t-1)**2)**0.5) for t in [i/30 for i in range(31)]]
    poly = [(cx - bw, lip + 18)] + bowl + [(cx + bw, lip + 18)]
    dc.polygon(poly, fill=(150, 158, 140, 140))
    d.line(poly + [poly[0]], fill=(*INK, 220), width=2)
    d.rectangle((cx - bw - 12, lip, cx + bw + 12, lip + 18), outline=(*INK, 220), width=2)
    dc.rectangle((cx - bw - 12, lip, cx + bw + 12, lip + 18), fill=(160, 165, 150, 140))
    for i in range(-5, 6):               # gadroons
        x = cx + i*bw/6
        d.arc((x - 11, lip + 50, x + 11, lip + 130), 0, 180, fill=(*INK, 170), width=2)
    hatch(d, (cx + bw*0.35, lip + 20, cx + bw, lip + 140), 0.35, 5, (*INK, 70), rnd)
    d.polygon([(cx - 22, bowl_b), (cx + 22, bowl_b), (cx + 34, stem_b), (cx - 34, stem_b)], outline=(*INK, 220))
    dc.polygon([(cx - 22, bowl_b), (cx + 22, bowl_b), (cx + 34, stem_b), (cx - 34, stem_b)], fill=(150, 158, 140, 140))
    d.rectangle((cx - 70, stem_b, cx + 70, base), outline=(*INK, 220), width=2); dc.rectangle((cx - 70, stem_b, cx + 70, base), fill=(160, 165, 150, 140))
    # a ledge the urn stands on, running the width of the plate
    d.rectangle((70, base, W - 70, base + 34), outline=(*INK, 220), width=2)
    dc.rectangle((70, base, W - 70, base + 34), fill=(170, 160, 135, 120))
    hatch(d, (72, base + 2, W - 72, base + 32), 0.0, 4, (*INK, 60), rnd)
    return lip, base + 34

def caption(d, rnd, top):
    """Two columns of numbered plant names in tiny copperplate (drawn as word dashes), and a cartouche."""
    cx = W/2
    d.ellipse((cx - 70, top + 10, cx + 70, top + 70), outline=(*INK, 220), width=2)
    d.ellipse((cx - 62, top + 16, cx + 62, top + 64), outline=(*INK, 150), width=1)
    x = cx - 44
    while x < cx + 40:                   # the month's name, in capitals
        w = rnd.uniform(6, 11); d.rectangle((x, top + 36, x + w, top + 46), fill=(*INK, 230)); x += w + 3
    for col0, col1 in ((95, cx - 90), (cx + 90, W - 95)):
        y = top + 6
        for _ in range(9):
            x = col0
            d.text((x, y - 3), "", fill=INK)
            while x < col1 - 20:
                w = rnd.uniform(10, 38)
                if x + w > col1: break
                d.line((x, y, x + w, y), fill=(*INK, 170), width=2); x += w + rnd.uniform(5, 8)
            y += 13

def plate(seed):
    rnd = random.Random(seed)
    im = paper(rnd)
    colr = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ink = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lip, ledge = urn(ink, colr, rnd, W/2, 760, 0)
    # stems and leaves, then flowers back to front, in a dome above the urn mouth
    d = ImageDraw.Draw(ink, "RGBA")
    heads = []
    for i in range(70):
        a = rnd.uniform(math.radians(195), math.radians(345)); r = rnd.uniform(70, 420)
        x = W/2 + math.cos(a)*r*0.82; y = lip - 20 + math.sin(a)*r*0.95
        if y < 70 or x < 80 or x > W - 80: continue
        heads.append((x, y))
    for x, y in heads:
        sx = W/2 + rnd.uniform(-60, 60)
        mid = ((x + sx)/2 + rnd.uniform(-40, 40), (y + lip)/2)
        pts = [(sx, lip + 5)] + [((1-t)**2*sx + 2*(1-t)*t*mid[0] + t*t*x, (1-t)**2*(lip+5) + 2*(1-t)*t*mid[1] + t*t*y) for t in [i/12 for i in range(1, 13)]]
        d.line(pts, fill=(90, 100, 60, 220), width=2)
        for k in range(rnd.randint(0, 2)):
            t = rnd.uniform(0.3, 0.8); px, py = pts[int(t*12)]
            leaf(ink, colr, rnd, px, py, rnd.uniform(0, TAU), rnd.uniform(40, 75))
    for _ in range(22):                  # loose leaves round the edge of the bouquet
        a = rnd.uniform(math.radians(170), math.radians(370)); r = rnd.uniform(200, 380)
        leaf(ink, colr, rnd, W/2 + math.cos(a)*r*0.8, lip - 40 + math.sin(a)*r*0.6, a + rnd.uniform(-0.5, 0.5), rnd.uniform(55, 90))
    kinds = ["rosette", "rosette", "lily", "spray", "spray", "daisy", "bells", "tulip"]
    cols = list(WASH)
    heads.sort(key=lambda h: -h[1])      # lower flowers drawn first, the top ones overlap
    for x, y in reversed(heads):
        k = rnd.choice(kinds); c = WASH[rnd.choice(cols)]
        flower(ink, colr, rnd, x, y, k, c, rnd.uniform(36, 62) if k not in ("spray",) else rnd.uniform(38, 55))
    # hanging trails over the urn's lip
    for side in (-1, 1):
        x, y = W/2 + side*150, lip + 10
        for i in range(4):
            x += side*rnd.uniform(14, 24); y += rnd.uniform(18, 30)
            leaf(ink, colr, rnd, x, y, math.pi/2 + side*0.6, rnd.uniform(30, 45))
    colr = colr.filter(ImageFilter.GaussianBlur(1.6))
    im = Image.alpha_composite(im.convert("RGBA"), colr)
    im = Image.alpha_composite(im, ink.filter(ImageFilter.GaussianBlur(0.5)))
    dd = ImageDraw.Draw(im, "RGBA")
    caption(dd, rnd, ledge + 20)
    # the plate mark and a ruled border
    dd.rectangle((40, 30, W - 40, H - 40), outline=(120, 100, 75, 120), width=3)
    dd.rectangle((62, 50, W - 62, ledge + 140), outline=(*INK, 180), width=2)
    return im.convert("RGB")

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for i, seed in enumerate((1730, 1731), 1):
        im = plate(seed)
        # old hand-colouring is strong under glass at this size: lift colour and contrast a touch
        im = ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.45)).enhance(1.12)
        p = os.path.join(OUT, f"botanical_{i}.png"); im.save(p); print(p)
