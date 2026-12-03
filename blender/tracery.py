# Draws the gilded window frame, gothic tracery and etched glass decals as one SVG.
import math, sys
OUT = sys.argv[1]
W, H, RY, T = 236, 380, 83.6, 10          # size, arch rise, frame band
CX = W/2
TR = 104                                   # transom under the tracery
f = lambda v: f"{v:.1f}".rstrip("0").rstrip(".")

def arch(inset):
    rx, ry = CX - inset, RY - inset
    return f"M{f(inset)} {H}V{f(RY)}A{f(rx)} {f(ry)} 0 0 1 {f(W-inset)} {f(RY)}V{H}"
def ell_y(x, inset):   # height of the inner arch at x
    rx, ry = CX - inset, RY - inset
    return RY - ry*math.sqrt(max(0, 1 - ((x-CX)/rx)**2))
def circle(cx, cy, r): return f"M{f(cx-r)} {f(cy)}a{f(r)} {f(r)} 0 1 0 {f(2*r)} 0a{f(r)} {f(r)} 0 1 0 {f(-2*r)} 0"
def spiral(cx, cy, R, turns=2.2, start=0, sign=1):
    pts = []
    n = int(40*turns)
    for i in range(n+1):
        t = i/n; a = start + sign*t*turns*2*math.pi; r = R*(1-t*0.92)
        pts.append((cx + r*math.cos(a), cy + r*math.sin(a)))
    return "M" + "L".join(f"{f(x)} {f(y)}" for x, y in pts)
def scroll(cx, cy, R, flip=1):          # an S-shaped pair of curls
    return spiral(cx - R*0.9*flip, cy, R*0.75, 1.6, 0 if flip > 0 else math.pi, -flip) + spiral(cx + R*0.9*flip, cy, R*0.75, 1.6, math.pi if flip > 0 else 0, -flip)
def pointed(x0, w, r, y):
    apex_y = y - math.sqrt(r*r - (r - w/2)**2)
    return f"M{f(x0)} {f(y)}A{r} {r} 0 0 1 {f(x0+w/2)} {f(apex_y)}A{r} {r} 0 0 1 {f(x0+w)} {f(y)}", apex_y

bars, fine, dots, etch = [], [], [], []
# transoms and mullions
LW = (W - 2*T)/3
bars.append(f"M{T} {TR}H{W-T}M{T} 250H{W-T}")
for i in (1, 2): bars.append(f"M{f(T + LW*i)} {TR}V{H}")
# a pointed arch over each light, with a trefoil inside
for i in range(3):
    x0 = T + LW*i
    p, ay = pointed(x0, LW, 54, TR); bars.append(p)
    cx = x0 + LW/2
    for k in range(3):
        a = -math.pi/2 + k*2*math.pi/3
        fine.append(circle(cx + 7.5*math.cos(a), 84 + 7.5*math.sin(a), 6.2))
    dots.append((cx, 84, 1.6))
    fine.append(f"M{f(cx)} {f(ay+3)}V{f(84-14)}")
# the rose over the middle light
RX, RYc, RR = CX, 30, 16.5
bars.append(circle(RX, RYc, RR))
for k in range(6):
    a = k*math.pi/3
    fine.append(circle(RX + 9.6*math.cos(a), RYc + 9.6*math.sin(a), 5.8))
for k in range(12):
    a = k*math.pi/6
    fine.append(f"M{f(RX + 4*math.cos(a))} {f(RYc + 4*math.sin(a))}L{f(RX + RR*math.cos(a))} {f(RYc + RR*math.sin(a))}")
dots.append((RX, RYc, 2.6))
# two small round windows with trefoils between the arches
for cx in (T + LW, T + 2*LW):
    bars.append(circle(cx, 66, 10))
    for k in range(3):
        a = -math.pi/2 + k*2*math.pi/3
        fine.append(circle(cx + 4.6*math.cos(a), 66 + 4.6*math.sin(a), 3.9))
    dots.append((cx, 66, 1.3))
# curls filling the spaces left in the arch head
for (cx, cy, R, fl) in ((40, 45, 6.5, 1), (W-40, 45, 6.5, -1), (95, 40, 5.5, 1), (W-95, 40, 5.5, -1)):
    fine.append(spiral(cx, cy, R, 2.1, math.pi/2, fl))
    fine.append(spiral(cx + 4*fl, cy + 8, R*0.6, 1.6, -math.pi/2, -fl))
for x in (60, W-60):
    fine.append(scroll(x, 18 + ell_y(x, T) - 10, 4.2, 1 if x < CX else -1))
# beads round the frame
n = 40
for i in range(n+1):
    a = math.pi*(1 - i/n)
    dots.append((CX + (CX - T/2)*math.cos(a), RY - (RY - T/2)*math.sin(a), 1.25))
for y in range(int(RY) + 10, H, 11):
    dots.append((T/2, y, 1.25)); dots.append((W - T/2, y, 1.25))
# etched vines across the top of each pane, and lace in the lower corners
for i in range(3):
    x0 = T + LW*i + 5; x1 = x0 + LW - 10
    for (yb, amp) in ((117, 4.5), (262, 4)):
        pts = [(x0 + (x1-x0)*t/60, yb + amp*math.sin(t/60*4*math.pi)) for t in range(61)]
        etch.append("M" + "L".join(f"{f(x)} {f(y)}" for x, y in pts))
        for k in range(4):
            px = x0 + (x1-x0)*(k*2+1)/8
            up = -1 if k % 2 == 0 else 1
            etch.append(spiral(px, yb + up*7, 3.3, 1.5, math.pi/2*up, up))
    for (cx, cy, s) in ((x0 + 4, 244, 1), (x1 - 4, 244, -1), (x0 + 4, 374, 1), (x1 - 4, 374, -1)):
        etch.append(spiral(cx + 6*s, cy - 9, 6, 1.8, math.pi, s))
        etch.append(f"M{f(cx)} {cy}Q{f(cx)} {cy-18} {f(cx + 16*s)} {cy-20}")
    etch.append(f"M{f(x0-1)} {TR+4}H{f(x1+1)}V246H{f(x0-1)}Z")

frame = arch(0) + arch(T)[:].replace("M", "M", 1)
svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="none">
<defs>
<linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f7dd97"/><stop offset=".45" stop-color="#d1a04a"/><stop offset="1" stop-color="#8f5f25"/></linearGradient>
<linearGradient id="wd" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#3d2617"/><stop offset="1" stop-color="#1c1009"/></linearGradient>
</defs>
<g fill="none" stroke="#fff" stroke-opacity=".2" stroke-width=".8" stroke-linecap="round">{''.join(f'<path d="{d}"/>' for d in etch)}</g>
<g fill="none" stroke-linecap="round" stroke-linejoin="round">
<path d="{''.join(bars)}" stroke="#160d07" stroke-width="5"/>
<path d="{''.join(fine)}" stroke="#160d07" stroke-width="3"/>
<path d="{''.join(bars)}" stroke="url(#g)" stroke-width="1.7"/>
<path d="{''.join(fine)}" stroke="url(#g)" stroke-width="1"/>
</g>
<path d="{arch(0)}Z{arch(T)}Z" fill="url(#wd)" fill-rule="evenodd"/>
<path d="{arch(0.8)}" fill="none" stroke="url(#g)" stroke-width="1.5"/>
<path d="{arch(T-0.6)}" fill="none" stroke="url(#g)" stroke-width="1.2"/>
<g fill="url(#g)">{''.join(f'<circle cx="{f(x)}" cy="{f(y)}" r="{r}"/>' for x, y, r in dots)}</g>
</svg>'''
open(OUT, "w", encoding="utf-8").write(svg)
print(len(svg))
