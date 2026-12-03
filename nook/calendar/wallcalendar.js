// The Ex Libris wall calendar: a perpetual calendar in the manner of an old library sign. A dark ebonised board with
// an arched top hangs from a nail on a twisted wire; EX LIBRIS is painted across the arch in worn cream, and ANNO with
// the year in Roman numerals under it; three parchment panels hold the days of the week, the months and the dates;
// three oxblood frames mark today and move on at midnight. Gently worn: rubbed-through edges and corners, a few
// scratches, foxing on the paper.
//
// One canvas-painted face on simple geometry, unlit (its light and shade are painted in, a little brighter at the top
// where the sconce is), in the app's font and colours. A second face can be painted over it by the page (the reading
// calendar, nook.template.html) and faded in, the markers fading out under it.
//
//   const cal = makeWallCalendar(THREE, { date: new Date(), aniso: 8 });
//   scene.add(cal.group);           // metres; origin at the nail, the board hanging below it, its back at z = 0
//   cal.setDate(new Date());        // markers to that day (sliding there if animate is true), the year repainted
//   cal.tick(performance.now());    // every frame, while a marker slides or a face fades
//   cal.paintOpen((g, F) => ...);   // paint the second face: g in face pixels, F = CAL_FACE (sizes, palette, helpers)
//   cal.setOpen(true);              // fade it in (false: back to the perpetual calendar)
//   cal.pxAt(hit.point);            // a point on the board (a raycast hit on cal.meshes) in face pixels
//
// Everything is drawn in the face canvas's pixels (CW x CH) and mapped onto the board's front.

export const WALL_CAL = { W: 0.46, H: 0.70, DEPTH: 0.022, DROP: 0.08 };   // board width, height (to the arch's peak), thickness; nail to board top
// (0.34 x 0.52 until 2026-12-01, when she had it bigger; the arch and the hanging keep their shape, scaled by K)
const K = WALL_CAL.W / 0.34;

const FONT = "'Cormorant Garamond', Georgia, serif";
const C = {
  wood: "#2b1d14", worn: "#6e4b2f", side: "#3d291b", line: "#4a3322", lettering: "#e3d2ae",
  paper: "#e6d8bb", ink: "#2a1d12", marker: "#8b2a22", wire: "#8a7a5c", nail: "#3b332a",
};
const CW = 1024, CH = Math.round(CW * WALL_CAL.H / WALL_CAL.W);
const WEEK = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];

// ---- the layout, in face pixels: the panels and every cell a marker can sit on
const PANEL_X0 = 72, PANEL_X1 = 952;
const L = {
  title: { y: 238, size: 120, R: 980 },            // EX LIBRIS: baseline at the middle, along a circle of radius R (262 until 2026-12-01)
  anno: { y: 366, size: 44 },
  week: { y0: 404, y1: 490 },
  months: { y0: 514, y1: 672 },
  dates: { y0: 696, y1: 1350 },
};
const col7 = i => PANEL_X0 + (PANEL_X1 - PANEL_X0) * (i + 0.5) / 7;
const col6 = i => PANEL_X0 + (PANEL_X1 - PANEL_X0) * (i + 0.5) / 6;
const weekCell = d => ({ x: col7(d), y: (L.week.y0 + L.week.y1) / 2, w: 112, h: 66 });
const monthCell = m => { const rh = (L.months.y1 - L.months.y0) / 2; return { x: col6(m % 6), y: L.months.y0 + rh * (m < 6 ? 0.5 : 1.5), w: 128, h: 64 }; };
function dateCell(d) {                                          // five rows of seven; 29, 30, 31 centred on the last
  const r = Math.floor((d - 1) / 7), c = d > 28 ? d - 27 : (d - 1) % 7, rh = (L.dates.y1 - L.dates.y0) / 5;
  return { x: col7(c), y: L.dates.y0 + rh * (r + 0.5), w: 106, h: 104 };
}

const roman = n => [[1000, "M"], [900, "CM"], [500, "D"], [400, "CD"], [100, "C"], [90, "XC"], [50, "L"], [40, "XL"], [10, "X"], [9, "IX"], [5, "V"], [4, "IV"], [1, "I"]]
  .reduce((s, [v, r]) => { while (n >= v) { s += r; n -= v; } return s; }, "");

// a seeded random, so the wear is the same every time the face is painted
function rng(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }

// ---- the board's outline (metres, y up from the board's foot, x about its middle): straight sides, small rounded
// shoulders, a gentle arch over the top, rounded bottom corners
function outline(THREE) {
  const { W, H } = WALL_CAL, w = W / 2, r = 0.018 * K, ys = H - 0.062 * K, sh = H - 0.044 * K;
  const s = new THREE.Shape();
  s.moveTo(-w + r, 0); s.lineTo(w - r, 0); s.quadraticCurveTo(w, 0, w, r);
  s.lineTo(w, ys); s.quadraticCurveTo(w, sh - 0.002 * K, w - 0.016 * K, sh);
  s.quadraticCurveTo(0, 2 * H - sh, -w + 0.016 * K, sh);          // (the arch's peak is at H)
  s.quadraticCurveTo(-w, sh - 0.002 * K, -w, ys); s.lineTo(-w, r); s.quadraticCurveTo(-w, 0, -w + r, 0);
  return s;
}
const toPx = (x, y) => [(x / WALL_CAL.W + 0.5) * CW, (1 - y / WALL_CAL.H) * CH];
const toM = (px, py) => [(px / CW - 0.5) * WALL_CAL.W, (1 - py / CH) * WALL_CAL.H];

// ---- painting the face
function tracePath(g, pts) { g.beginPath(); pts.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.closePath(); }
// the outline moved in by d px, each point along its normal (towards the middle of the board)
function inset(pts, d) {
  const n = pts.length, cx = pts.reduce((s, p) => s + p[0], 0) / n, cy = pts.reduce((s, p) => s + p[1], 0) / n;
  return pts.map(([x, y], i) => {
    const [ax, ay] = pts[(i - 1 + n) % n], [bx, by] = pts[(i + 1) % n];
    let nx = -(by - ay), ny = bx - ax; const l = Math.hypot(nx, ny) || 1; nx /= l; ny /= l;
    if (nx * (cx - x) + ny * (cy - y) < 0) { nx = -nx; ny = -ny; }
    return [x + nx * d, y + ny * d];
  });
}
// a canvas the face's size (S times its pixels, drawn in face pixels), and laying one onto another pixel for pixel
function layer(S = 1) { const c = document.createElement("canvas"); c.width = Math.round(CW * S); c.height = Math.round(CH * S); const g = c.getContext("2d"); g.scale(S, S); return [c, g]; }
function blit(g, c) { g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(c, 0, 0); g.restore(); }
// worn paint: specks and a few rubbed patches taken out of a layer
function wear(g, x0, y0, x1, y1, amount, rand) {
  g.save(); g.globalCompositeOperation = "destination-out";
  for (let i = 0; i < amount; i++) {
    g.globalAlpha = 0.25 + rand() * 0.6; const r = 0.6 + rand() * 1.8;
    g.beginPath(); g.arc(x0 + rand() * (x1 - x0), y0 + rand() * (y1 - y0), r, 0, 7); g.fill();
  }
  for (let i = 0; i < amount / 60; i++) {                       // a few rubbed patches, softer
    const x = x0 + rand() * (x1 - x0), y = y0 + rand() * (y1 - y0), rr = 8 + rand() * 18;
    const gr = g.createRadialGradient(x, y, 0, x, y, rr); gr.addColorStop(0, "rgba(0,0,0,.45)"); gr.addColorStop(1, "rgba(0,0,0,0)");
    g.globalAlpha = 1; g.fillStyle = gr; g.fillRect(x - rr, y - rr, 2 * rr, 2 * rr);
  }
  g.restore();
}
function drawText(g, t, x, y, size, color, spacing = 0, weight = 600) {
  g.font = `${weight} ${size}px ${FONT}`; g.fillStyle = color; g.textBaseline = "alphabetic";
  if (!spacing) { g.textAlign = "center"; g.fillText(t, x, y); return; }
  const ws = [...t].map(ch => g.measureText(ch).width), total = ws.reduce((a, b) => a + b, 0) + spacing * (t.length - 1);
  let cx = x - total / 2; g.textAlign = "left";
  [...t].forEach((ch, i) => { g.fillText(ch, cx, y); cx += ws[i] + spacing; });
}
// letters along a circle: centred at x = CW/2 with the baseline at y in the middle, curving down to the sides
function drawArc(g, t, y, size, R, color, spacing) {
  g.font = `600 ${size}px ${FONT}`; g.fillStyle = color; g.textAlign = "center"; g.textBaseline = "alphabetic";
  const ws = [...t].map(ch => g.measureText(ch).width), total = ws.reduce((a, b) => a + b, 0) + spacing * (t.length - 1);
  const cx = CW / 2, cy = y + R; let a = -total / 2 / R;
  [...t].forEach((ch, i) => {
    const aa = a + ws[i] / 2 / R;
    g.save(); g.translate(cx + R * Math.sin(aa), cy - R * Math.cos(aa)); g.rotate(aa); g.fillText(ch, 0, 0); g.restore();
    a += (ws[i] + spacing) / R;
  });
}
function paper(g, x0, y0, x1, y1, rand) {
  g.fillStyle = C.paper; g.fillRect(x0, y0, x1 - x0, y1 - y0);
  for (let i = 0; i < (x1 - x0) * (y1 - y0) / 90; i++) {         // paper tooth
    g.fillStyle = `rgba(90,60,30,${rand() * 0.06})`; g.fillRect(x0 + rand() * (x1 - x0), y0 + rand() * (y1 - y0), 2, 2);
  }
  // age: a warmer, darker rim, and a couple of faint stains
  const rim = 26;
  for (const [ax, ay, bx, by, x, y, w, h] of [[x0, 0, x0 + rim, 0, x0, y0, rim, y1 - y0], [x1, 0, x1 - rim, 0, x1 - rim, y0, rim, y1 - y0],
                                                [0, y0, 0, y0 + rim, x0, y0, x1 - x0, rim], [0, y1, 0, y1 - rim, x0, y1 - rim, x1 - x0, rim]]) {
    const gr = g.createLinearGradient(ax, ay, bx, by); gr.addColorStop(0, "rgba(120,80,40,.22)"); gr.addColorStop(1, "rgba(120,80,40,0)");
    g.fillStyle = gr; g.fillRect(x, y, w, h);
  }
  for (let i = 0; i < 3; i++) {                                   // foxing: small brown spots
    const x = x0 + 20 + rand() * (x1 - x0 - 40), y = y0 + 10 + rand() * (y1 - y0 - 20), r = 4 + rand() * 9;
    const gr = g.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, "rgba(150,100,50,.30)"); gr.addColorStop(0.6, "rgba(150,100,50,.12)"); gr.addColorStop(1, "rgba(150,100,50,0)");
    g.fillStyle = gr; g.fillRect(x - r, y - r, 2 * r, 2 * r);
  }
  // set into the board: a dark line along the top and left, a light one along the bottom and right
  g.fillStyle = "rgba(10,6,3,.55)"; g.fillRect(x0, y0, x1 - x0, 3); g.fillRect(x0, y0, 3, y1 - y0);
  g.fillStyle = "rgba(255,240,210,.10)"; g.fillRect(x0, y1 - 2, x1 - x0, 2); g.fillRect(x1 - 2, y0, 2, y1 - y0);
}
function flourish(g, x, y, dir) {                                 // a small ink scroll beside the last row of dates
  g.save(); g.translate(x, y); g.scale(dir, 1); g.strokeStyle = C.ink; g.lineWidth = 3.2; g.lineCap = "round";
  g.beginPath(); g.moveTo(0, 0); g.bezierCurveTo(30, -36, 92, -36, 110, -4); g.bezierCurveTo(120, 14, 96, 26, 84, 12); g.bezierCurveTo(76, 2, 88, -8, 96, 0); g.stroke();
  g.beginPath(); g.moveTo(0, 0); g.bezierCurveTo(22, 20, 52, 24, 70, 14); g.stroke();
  g.beginPath(); g.arc(-8, 2, 4, 0, 7); g.fillStyle = C.ink; g.fill(); g.restore();
}

const facePts = THREE => outline(THREE).getSpacedPoints(420).map(p => toPx(p.x, p.y));
// the bare board, in face pixels (g already clipped to its outline): the wood, its worn edges, a few scratches, the
// inner moulding, and EX LIBRIS (with ANNO and the year under it when year is given), worn, on a layer of scale S
function paintBoard(THREE, g, rand, year, S = 1) {
  const pts = facePts(THREE);
  // the wood: ebonised, its grain running down the board, a little lighter in a few streaks
  g.fillStyle = C.wood; g.fillRect(0, 0, CW, CH);
  for (let i = 0; i < 260; i++) {
    const x = rand() * CW, w = 0.6 + rand() * 2.2, amp = 2 + rand() * 6, ph = rand() * 6;
    g.strokeStyle = rand() < 0.55 ? `rgba(0,0,0,${0.12 + rand() * 0.2})` : `rgba(120,84,52,${0.04 + rand() * 0.08})`; g.lineWidth = w;
    g.beginPath(); for (let y = 0; y <= CH; y += 24) g.lineTo(x + Math.sin(y / 140 + ph) * amp, y); g.stroke();
  }
  // worn edges: the dark finish rubbed through to the lighter wood, unevenly, most at the corners and shoulders
  const corners = [[0, CH], [CW, CH], toPx(-WALL_CAL.W / 2, WALL_CAL.H - 0.062 * K), toPx(WALL_CAL.W / 2, WALL_CAL.H - 0.062 * K)];   // (the shoulders)
  g.lineCap = "round";
  for (let i = 0; i < pts.length; i++) {
    const [x, y] = pts[i], [x2, y2] = pts[(i + 1) % pts.length];
    const near = Math.min(...corners.map(([cx, cy]) => Math.hypot(x - cx, y - cy)));
    const a = Math.max(0, 0.08 + rand() * 0.35 + (near < 90 ? 0.4 * (1 - near / 90) : 0) - (rand() < 0.35 ? 0.3 : 0));
    g.strokeStyle = `rgba(110,75,47,${a})`; g.lineWidth = 14 + rand() * 22 + (near < 90 ? 18 : 0);
    g.beginPath(); g.moveTo(x, y); g.lineTo(x2, y2); g.stroke();
  }
  // a few fine scratches
  for (let i = 0; i < 7; i++) {
    const x = 40 + rand() * (CW - 80), y = 120 + rand() * (CH - 200), a = rand() * Math.PI, l = 40 + rand() * 110;
    g.strokeStyle = `rgba(150,108,72,${0.25 + rand() * 0.25})`; g.lineWidth = 1 + rand() * 1.2;
    g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.cos(a) * l, y + Math.sin(a) * l * 0.4); g.stroke();
  }
  // a thin inner moulding, an even 34 px in from the edge all round
  const inner = inset(pts, 34);
  g.lineWidth = 4; g.strokeStyle = "rgba(12,8,5,.7)"; tracePath(g, inner); g.stroke();
  g.lineWidth = 1.6; g.strokeStyle = "rgba(140,98,62,.35)"; g.save(); g.translate(1.5, 2); tracePath(g, inner); g.stroke(); g.restore();
  // the lettering: on a layer of its own, worn, then laid on the wood
  const [lc, lg] = layer(S);
  drawArc(lg, "EX LIBRIS", L.title.y, L.title.size, L.title.R, C.lettering, 14);
  if (year != null) drawText(lg, `ANNO  ${roman(year)}`, CW / 2, L.anno.y, L.anno.size, C.lettering, 9);
  wear(lg, 100, 120, CW - 100, L.anno.y + 20, 1800, rand);
  blit(g, lc);
}
// the light: warm and brightest high up under the sconce, falling off down the board and to the sides (soft: less,
// for the reading calendar's face, which is read up close)
function paintLight(g, soft) {
  g.save(); g.globalCompositeOperation = "multiply";
  const fall = g.createLinearGradient(0, 0, 0, CH);
  fall.addColorStop(0, "#fff4e2"); fall.addColorStop(0.45, soft ? "#f6ead8" : "#efe0c8"); fall.addColorStop(1, soft ? "#d6c8b0" : "#b3a088");
  g.fillStyle = fall; g.fillRect(0, 0, CW, CH);
  const vig = g.createRadialGradient(CW / 2, CH * 0.3, CW * 0.2, CW / 2, CH * 0.45, CW * 0.95);
  vig.addColorStop(0, "#ffffff"); vig.addColorStop(1, soft ? "#cbbda8" : "#a89884");
  g.fillStyle = vig; g.fillRect(0, 0, CW, CH);
  g.restore();
}
// a small ornament on the wood: a ruled line with a lozenge in the middle
function ornament(g, y) {
  g.strokeStyle = "rgba(227,210,174,.55)"; g.lineWidth = 2.4;
  g.beginPath(); g.moveTo(CW / 2 - 150, y); g.lineTo(CW / 2 - 22, y); g.moveTo(CW / 2 + 22, y); g.lineTo(CW / 2 + 150, y); g.stroke();
  g.beginPath(); g.moveTo(CW / 2, y - 12); g.lineTo(CW / 2 + 12, y); g.lineTo(CW / 2, y + 12); g.lineTo(CW / 2 - 12, y); g.closePath();
  g.fillStyle = "rgba(227,210,174,.6)"; g.fill();
}

// the perpetual calendar's face
function paintFace(THREE, canvas, year) {
  const g = canvas.getContext("2d"), rand = rng(1907);
  g.clearRect(0, 0, CW, CH);
  g.save(); tracePath(g, facePts(THREE)); g.clip();
  paintBoard(THREE, g, rand, year);
  // the panels, and what's printed on them (its ink a little worn too)
  paper(g, PANEL_X0, L.week.y0, PANEL_X1, L.week.y1, rand);
  paper(g, PANEL_X0, L.months.y0, PANEL_X1, L.months.y1, rand);
  paper(g, PANEL_X0, L.dates.y0, PANEL_X1, L.dates.y1, rand);
  {
    const [ic, ig] = layer();
    WEEK.forEach((d, i) => { const c = weekCell(i); drawText(ig, d, c.x, c.y + 15, 42, C.ink, 2); });
    MONTHS.forEach((m, i) => { const c = monthCell(i); drawText(ig, m, c.x, c.y + 15, 44, C.ink, 2); });
    for (let d = 1; d <= 31; d++) { const c = dateCell(d); drawText(ig, String(d), c.x, c.y + 24, 70, C.ink); }
    const last = dateCell(29);
    flourish(ig, col7(1) - 30, last.y + 4, -1); flourish(ig, col7(5) + 30, last.y + 4, 1);
    wear(ig, PANEL_X0, L.week.y0, PANEL_X1, L.dates.y1, 1400, rand);
    g.drawImage(ic, 0, 0);
  }
  // a small ornament below the panels
  ornament(g, L.dates.y1 + 78);
  paintLight(g);
  g.restore();
}

// What the page needs to paint its own face onto the board (the reading calendar): the face's size in pixels, the
// palette and typeface, where the panels run, and the painting helpers. It paints in face pixels (CW x CH).
export const CAL_FACE = { CW, CH, C, FONT, PANEL_X0, PANEL_X1, L, rng, paper, drawText, wear, ornament };
const OPEN_S = 1.5;                                               // (the open face is read up close: half as many pixels again)

// ---- a marker: a thin oxblood frame standing proud of the face, its paint a little worn, with a soft shadow
function markerTexture(THREE) {
  const c = document.createElement("canvas"); c.width = c.height = 128; const g = c.getContext("2d"), rand = rng(31);
  g.fillStyle = C.marker; g.fillRect(0, 0, 128, 128);
  for (let i = 0; i < 260; i++) { g.fillStyle = rand() < 0.5 ? `rgba(40,8,6,${rand() * 0.3})` : `rgba(200,120,90,${rand() * 0.18})`; g.fillRect(rand() * 128, rand() * 128, 2, 2); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(30, 30);
  return t;
}
function shadowTexture(THREE) {
  const c = document.createElement("canvas"); c.width = c.height = 64; const g = c.getContext("2d");
  g.filter = "blur(5px)"; g.strokeStyle = "rgba(0,0,0,.55)"; g.lineWidth = 9; g.strokeRect(12, 12, 40, 40);
  return new THREE.CanvasTexture(c);
}
function makeMarker(THREE, wPx, hPx, mats) {
  const w = wPx / CW * WALL_CAL.W, h = hPx / CH * WALL_CAL.H, b = 0.0034;   // the frame: 3.4 mm wide, 2 mm thick
  const s = new THREE.Shape(); s.moveTo(-w / 2, -h / 2); s.lineTo(w / 2, -h / 2); s.lineTo(w / 2, h / 2); s.lineTo(-w / 2, h / 2); s.closePath();
  const hole = new THREE.Path(); hole.moveTo(-w / 2 + b, -h / 2 + b); hole.lineTo(-w / 2 + b, h / 2 - b); hole.lineTo(w / 2 - b, h / 2 - b); hole.lineTo(w / 2 - b, -h / 2 + b); hole.closePath();
  s.holes.push(hole);
  const geo = new THREE.ExtrudeGeometry(s, { depth: 0.0014, bevelEnabled: true, bevelThickness: 0.0003, bevelSize: 0.0003, bevelSegments: 1 });
  const m = new THREE.Group(), frame = new THREE.Mesh(geo, [mats.face, mats.side]);
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(w * 1.25, h * 1.25), mats.shadow);
  shadow.position.set(0.0012, -0.0018, -0.0004); shadow.renderOrder = 1;   // (on the face, just behind the frame's back)
  m.add(shadow, frame); return m;
}

// tint: a colour every part is multiplied by, to sit it in a room's light (white leaves it as painted)
export function makeWallCalendar(THREE, { date = new Date(), aniso = 4, tint = 0xffffff } = {}) {
  const { W, H, DEPTH, DROP } = WALL_CAL, group = new THREE.Group(), board = new THREE.Group();
  group.add(board); board.position.y = -DROP - H;                 // the board hangs below the nail
  // the board: the outline extruded, its front painted, its edges the worn dark wood
  const bevel = 0.0025, geo = new THREE.ExtrudeGeometry(outline(THREE), { depth: DEPTH - 2 * bevel, bevelEnabled: true, bevelThickness: bevel, bevelSize: bevel * 0.8, bevelSegments: 3, curveSegments: 40 });
  geo.translate(0, 0, bevel);
  const face = document.createElement("canvas"); face.width = CW; face.height = CH;
  const tex = new THREE.CanvasTexture(face); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = aniso;
  tex.repeat.set(1 / W, 1 / H); tex.offset.set(0.5, 0);           // the caps' UVs are their x, y in metres
  const faceMat = new THREE.MeshBasicMaterial({ map: tex }), sideMat = new THREE.MeshBasicMaterial({ color: C.side });
  const boardMesh = new THREE.Mesh(geo, [faceMat, sideMat]);
  board.add(boardMesh);
  let year = null;
  const paint = () => { paintFace(THREE, face, year); tex.needsUpdate = true; if (openPaint) paintOpen(openPaint); };
  // the open face: a second face over the first (the page paints the reading calendar on it), faded in over the panels
  // while the markers fade out
  const [openC, openG] = layer(OPEN_S), openTex = new THREE.CanvasTexture(openC);
  openTex.colorSpace = THREE.SRGBColorSpace; openTex.anisotropy = aniso; openTex.repeat.copy(tex.repeat); openTex.offset.copy(tex.offset);
  const openMat = new THREE.MeshBasicMaterial({ map: openTex, transparent: true, opacity: 0, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -4 });
  const openMesh = new THREE.Mesh(new THREE.ShapeGeometry(outline(THREE), 40), openMat);
  openMesh.position.z = DEPTH + 0.0002; openMesh.visible = false; openMesh.renderOrder = 2; board.add(openMesh);
  let openBase = null, openPaint = null;
  function paintOpen(fn) {                                       // fn(g, CAL_FACE): the content, in face pixels
    openPaint = fn;
    if (!openBase) {                                             // the bare board with EX LIBRIS, painted once
      const [c, g] = layer(OPEN_S); g.save(); tracePath(g, facePts(THREE)); g.clip(); paintBoard(THREE, g, rng(1907), null, OPEN_S); g.restore(); openBase = c;
    }
    const g = openG;
    g.setTransform(OPEN_S, 0, 0, OPEN_S, 0, 0); g.clearRect(0, 0, CW, CH);
    g.save(); tracePath(g, facePts(THREE)); g.clip();
    blit(g, openBase);
    g.save(); fn(g, CAL_FACE); g.restore();
    paintLight(g, true);
    g.restore();
    openTex.needsUpdate = true;
  }
  let fade = null, isOpen = false;
  function setOpen(on, instant) {
    if (on === isOpen && !fade) return;
    isOpen = on; fade = { from: openMat.opacity, to: on ? 1 : 0, t0: null, ms: instant ? 0 : 450 };
    openMesh.visible = true; for (const k in markers) markers[k].m.visible = true;
  }
  // where on the face (in face pixels) a point in the world is, if it's on the board
  const pv = new THREE.Vector3();
  function pxAt(p) {
    board.worldToLocal(pv.copy(p));
    const [x, y] = toPx(pv.x, pv.y);
    return x >= 0 && x <= CW && y >= 0 && y <= CH ? [x, y] : null;
  }
  // the markers
  const mt = markerTexture(THREE), mats = {
    face: new THREE.MeshBasicMaterial({ map: mt, transparent: true }), side: new THREE.MeshBasicMaterial({ color: "#4e1712", transparent: true }),
    shadow: new THREE.MeshBasicMaterial({ map: shadowTexture(THREE), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -2 }),
  };
  const cellFor = { week: weekCell, month: monthCell, date: dateCell };
  const markers = {};
  for (const k of ["week", "month", "date"]) {
    const c = cellFor[k](k === "date" ? 1 : 0), m = makeMarker(THREE, c.w, c.h, mats);
    m.position.z = DEPTH + 0.0006; board.add(m); markers[k] = { m, from: null, to: null };
  }
  const place = (k, cell) => { const [x, y] = toM(cell.x, cell.y); return new THREE.Vector2(x, y); };
  let slide = null;
  function setDate(d, animate = false) {
    if (d.getFullYear() !== year) { year = d.getFullYear(); paint(); }
    const to = { week: place("week", weekCell(d.getDay())), month: place("month", monthCell(d.getMonth())), date: place("date", dateCell(d.getDate())) };
    for (const k in markers) {
      const mk = markers[k];
      mk.from = new THREE.Vector2(mk.m.position.x, mk.m.position.y); mk.to = to[k];
      if (!animate) mk.m.position.set(mk.to.x, mk.to.y, mk.m.position.z);
    }
    slide = animate ? { t0: null } : null;
  }
  function tick(now) {
    if (fade) {
      if (fade.t0 == null) fade.t0 = now;
      const u = fade.ms ? Math.min(1, (now - fade.t0) / fade.ms) : 1, o = fade.from + (fade.to - fade.from) * (u * u * (3 - 2 * u));
      openMat.opacity = o; mats.face.opacity = mats.side.opacity = 1 - o; mats.shadow.opacity = 1 - o;
      if (u >= 1) { fade = null; openMesh.visible = o > 0; for (const k in markers) markers[k].m.visible = o < 1; }
    }
    if (!slide) return !!fade;
    if (slide.t0 == null) slide.t0 = now;
    const u = Math.min(1, (now - slide.t0) / 600), e = u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2;
    for (const k in markers) { const { m, from, to } = markers[k]; m.position.x = from.x + (to.x - from.x) * e; m.position.y = from.y + (to.y - from.y) * e; }
    if (u >= 1) slide = null;
    return true;
  }
  // the nail, and the twisted wire it hangs by: fixed to the back of the board near its top corners, so all that shows
  // of it is the V from the top edge up to the nail (it had screw eyes on the face until 2026-12-01)
  const metal = new THREE.MeshBasicMaterial({ color: C.wire }), nailMat = new THREE.MeshBasicMaterial({ color: C.nail });
  const nail = new THREE.Mesh(new THREE.CylinderGeometry(0.0016, 0.0016, 0.014, 10), nailMat); nail.rotation.x = Math.PI / 2; nail.position.z = 0.007;
  const head = new THREE.Mesh(new THREE.CylinderGeometry(0.0042, 0.0042, 0.0012, 16), nailMat); head.rotation.x = Math.PI / 2; head.position.z = 0.0146;
  group.add(nail, head);
  const fixY = -DROP - 0.09 * K, fixX = W / 2 - 0.06 * K, fixZ = 0.005;     // (inside the board: hidden by it)
  for (const sx of [-1, 1]) {
    // two strands twisted round each other, from the back of the board up to the nail, just behind its head
    const a = new THREE.Vector3(sx * fixX, fixY, fixZ), b = new THREE.Vector3(0, -0.002, 0.009), dir = b.clone().sub(a), len = dir.length();
    const n1 = new THREE.Vector3(0, 0, 1).cross(dir).normalize(), n2 = dir.clone().cross(n1).normalize();
    for (const k of [0, 1]) {
      const pts = [];
      for (let i = 0; i <= 120; i++) { const t = i / 120, ang = t * len * 900 + k * Math.PI; pts.push(a.clone().addScaledVector(dir, t).addScaledVector(n1, Math.cos(ang) * 0.0006).addScaledVector(n2, Math.sin(ang) * 0.0006)); }
      group.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 360, 0.00055, 5, false), metal));
    }
  }
  const lit = new THREE.Color(tint);
  group.traverse(o => { if (o.isMesh) for (const m of [].concat(o.material)) if (m !== mats.shadow && !m.userData.tinted) { m.color.multiply(lit); m.userData.tinted = true; } });
  setDate(date);
  document.fonts?.load(`600 40px ${FONT}`).then(() => { openBase = null; paint(); }).catch(() => {});   // repainted once the face's typeface is in
  return { group, setDate, tick, repaint: paint, paintOpen, setOpen, pxAt, meshes: [boardMesh, openMesh], get isOpen() { return isOpen; } };
}
