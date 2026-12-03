// Shelf Life companions: rigged 3D animals (glTF) living in the nook's three.js room.
//
// This file is everything a companion *does* and how it is shaded; nothing in it knows about cats or dragons.
// A companion is a config (cat.js is a complete example) plus its .glb (built by blender/pets.py). To add one, add
// both to this folder: build.py inlines every file here and the nook lists every defined companion in Customise.
//
// ---- The config
//   id, name, blurb          identity, shown on its Customise card with a picture rendered from the model
//                            (or thumb: a .webp beside it, if you'd rather ship a picture)
//   model                    the .glb file; scale (default 1, metres); pivot: height (m) the body pitches about in a jump
//   clips                    role -> clip name in the .glb: idle, walk, run, jump, sit, lie, sleep, celebrate
//   gaits                    { walk: m/s, run: m/s } the ground speed each locomotion clip was made for at 1x. The
//                            clip is played at (actual speed / that), so the stride always matches the ground covered.
//   idles                    weighted things to do while standing about:
//                              { wander: true, weight }  walk somewhere on the floor
//                              { clip, base, weight }    a one-off clip (groom, yawn...), from a base pose (e.g. "sit")
//                              { look: "camera" | "window", weight }   turn the head to look for a while
//   sitIdles, sleepIdles     the same while reading with you (also { ear: true }, { tail: true }: a twitch, a flick)
//   bones                    names in the model: head, neck, tail [...], ears [...], lids [...]
//   secondary                { tail, ears, blink: [min, max] s, lidAngle, look: max degrees } procedural motion on top
//   look                     the shading: { kind: "fur" | "scales" | "plain", ... } (see dress() below)
//   moves                    { turnRate rad/s, runFrom m, wander [min, max] m }
//   jump                     { clip, crouch, air, land: [from, to] parts of the clip, clear: m over the higher end }
//   reading                  { settle: [min, max] s sitting before it lies down and sleeps }
//   shadow                   { width, length, opacity } of its contact shadow, metres
//   size                     { length, height } roughly, metres: for keeping it in view
//
// ---- The stage (the page supplies it). Positions are the room's own floor metres: x, y across the floor, z up.
//   scene, toWorld(x, y, z) -> THREE.Vector3
//   project(x, y, z) -> { x, y, ppm } on screen (px, pixels per metre), or null; view() -> the unobstructed screen rect
//   floorPoint(rand) -> { x, y } a free spot on the floor (in a convex region: walks are straight)
//   surface(x, y) -> z of whatever is underfoot; seat: { approach, perch, look, down }; lookAt: { camera(), window() }
//   grade: { exposure, saturation, tint [r,g,b], rim [r,g,b], rimStrength, rimDir() } to match the room's lighting
//
// ---- The behaviour. States idle, walk, jump, sit, celebrate.
//   idle       stands and breathes; every few seconds picks (weighted, never the same twice running) between
//              wandering, a one-off like grooming or yawning, and looking at you or the window
//   walk       turns and walks (or runs, if it's far) along a smooth path, stride matched to speed
//   jump       a crouch, a ballistic arc with the body pitched to follow it, a landing that settles
//   sit        reading with you on the seat: sits facing the book, later lies down and sleeps
//   celebrate  reading's done: wakes, gets up, stretches, jumps down
// On top of the clips: the tail follows through when it turns or jumps, ears twitch, it blinks, and the head turns
// to look at things.
(function (G) {
"use strict";
const A = G.ShelfAvatars = G.ShelfAvatars || {};
const configs = A.configs = A.configs || {}, order = A.order = A.order || [];
A.assets = A.assets || {};          // file name -> base64, inlined by build.py; otherwise fetched from A.base
A.base = A.base || "";
let T = null, Loader = null;
A.setup = (three, GLTFLoader) => { T = three; Loader = GLTFLoader; };

A.define = function (cfg) {
  for (const k of ["id", "model", "clips"]) if (!cfg || cfg[k] == null) throw new Error(`ShelfAvatars.define: "${k}" is missing${cfg && cfg.id ? " in " + cfg.id : ""}`);
  configs[cfg.id] = cfg;
  if (!order.includes(cfg.id)) order.push(cfg.id);
  return cfg;
};
A.has = id => Object.prototype.hasOwnProperty.call(configs, id);
A.list = () => order.map(id => ({ id, name: configs[id].name || id, blurb: configs[id].blurb || "" }));
const MIME = { glb: "model/gltf-binary", webp: "image/webp", png: "image/png" };
A.url = name => A.assets[name] ? `data:${MIME[name.split(".").pop()] || "application/octet-stream"};base64,${A.assets[name]}` : A.base + name;
async function bytes(name) {
  if (A.assets[name]) { const s = atob(A.assets[name]), u = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i); return u.buffer; }
  const r = await fetch(A.base + name); if (!r.ok) throw new Error(`ShelfAvatars: couldn't load ${name}`); return r.arrayBuffer();
}

const clamp = (v, a, b) => v < a ? a : v > b ? b : v;
const lerp = (a, b, t) => a + (b - a) * t;
const wrap = a => Math.atan2(Math.sin(a), Math.cos(a));
const DEF = {
  moves: { turnRate: 4.0, runFrom: 1.1, wander: [0.15, 1.2] },
  pause: [2.5, 6.5], restPause: [7, 16],
  jump: { clip: "Jump", crouch: [0, 0.40], air: [0.40, 0.74], land: [0.74, 1], clear: 0.12, gravity: 9.81, pitchFollow: 0.6 },
  reading: { settle: [35, 75] },
  secondary: { tail: 1, ears: 1, blink: [2.5, 7], lidAngle: 1.36, look: 60 },
  shadow: { width: 0.16, length: 0.40, opacity: 0.55 },
  size: { length: 0.5, height: 0.34 },
};

// ---- shading: everything gets the room's grade and a soft rim from the window; fur grows in shells
let white = null;
const WHITE = () => white || (white = Object.assign(new T.DataTexture(new Uint8Array([255, 255, 255, 255]), 1, 1), { needsUpdate: true }));
const GLSL_HASH = `float avHash(vec3 p){ p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }`;
// one shell's slice through a field of hairs, one per cell (roots jittered off the grid, each its own length, thick at
// the root and coming to a point): (coverage here, the hair's own shade)
const GLSL_STRAND = `vec2 avStrand(vec3 q, vec3 n){
  vec3 cell = floor(q), fq = fract(q) - 0.5;
  fq -= (vec3(avHash(cell + 1.3), avHash(cell + 5.1), avHash(cell + 9.7)) - 0.5) * 0.45;
  float len = avL * (0.4 + 0.6 * avHash(cell)), r = 0.62 * (1.0 - avLayer / max(len, 1e-3));
  float d = length(fq - n * dot(fq, n));
  return vec2(smoothstep(r, r - 0.22, d) * step(avLayer, len), avHash(cell + 7.0)); }`;
function graded(m, u, extra) {
  m.onBeforeCompile = sh => {
    Object.assign(sh.uniforms, u);
    if (extra) extra(sh);
    sh.fragmentShader = `uniform float avExposure; uniform float avSaturation; uniform vec3 avTint; uniform vec3 avRim; uniform float avRimStrength; uniform vec3 avRimDir;
      uniform vec3 avKeyPos; uniform vec3 avKeyCol;\n` +
      sh.fragmentShader
        .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
        {   // a fold seen from inside (see the fur): turn its normal back to face you, or it's lit from behind, dark
          vec3 avV = normalize(vViewPosition); float avNv = dot(normal, avV);
          normal = normalize(normal - 2.0 * avNv * smoothstep(-0.2, -0.45, avNv) * avV);
        }`)
        .replace("#include <opaque_fragment>", `{
          float nv = dot(normal, normalize(vViewPosition)), ndv = clamp(nv, 0.0, 1.0);
          // a silhouette has its normal across the view (nv about 0). One pointing well away is skin folded through
          // itself in a deep pose (a sitting cat's inner thigh): no rim there, or the fold lights up as a pale patch
          float rim = pow(1.0 - ndv, 3.0) * clamp(dot(normal, avRimDir) * 0.7 + 0.3, 0.0, 1.0) * smoothstep(-0.4, -0.12, nv);
          outgoingLight += avRim * rim * avRimStrength * (0.35 + 0.65 * diffuseColor.rgb);
          #ifdef AV_TRANS
          {   // light passing through: strongest when the key light is behind the part and you're in front of it
            vec3 Lk = normalize(avKeyPos + vViewPosition);
            float through = pow(clamp(dot(normalize(vViewPosition), -Lk), 0.0, 1.0), 3.0);
            float wrap = clamp(dot(-normal, Lk) * 0.5 + 0.5, 0.0, 1.0);
            float thin = avThin;
            #ifdef AV_SHELL
              thin = max(thin, avLayer * 0.6 * pow(1.0 - ndv, 2.0));   // hair tips glow only where they're seen edge-on, against the light
            #endif
            // through hair the light comes out deep orange; through the thin skin of an ear, a paler pink
            vec3 tcol = mix(vec3(1.0, 0.46, 0.24), vec3(1.0, 0.72, 0.6), smoothstep(0.62, 0.95, thin));
            outgoingLight += avKeyCol * tcol * diffuseColor.rgb * (through * 1.3 + wrap * 0.2) * thin;
          }
          #endif
        }
        #include <opaque_fragment>`)
        .replace("#include <tonemapping_fragment>", `{
          // the room's own view transform: the bake is rendered through Blender's AgX with the Medium High Contrast
          // look, so the companion goes through the same curve (an ACES curve, used before, pushed its ginger red and
          // over-saturated it next to a Cycles render of it in the room)
          vec3 c = gl_FragColor.rgb * avExposure;
          c = mat3(0.6274, 0.0691, 0.0164, 0.3293, 0.9195, 0.0880, 0.0433, 0.0113, 0.8956) * c;          // sRGB -> Rec.2020
          c = mat3(0.856627153315983, 0.137318972929847, 0.11189821299995, 0.0951212405381588, 0.761241990602591,
                   0.0767994186031903, 0.0482516061458583, 0.101439036467562, 0.811302368396859) * c;    // AgX inset (columns)
          c = clamp((log2(max(c, 1e-10)) + 12.47393) / 16.5, 0.0, 1.0);
          c = clamp((c - 0.606) * 1.2 + 0.606, 0.0, 1.0);                                                  // Medium High Contrast
          vec3 c2 = c * c, c4 = c2 * c2;
          c = 15.5 * c4 * c2 - 40.14 * c4 * c + 31.96 * c4 - 6.868 * c2 * c + 0.4298 * c2 + 0.1191 * c - 0.00232;
          c = mat3(1.1271005818144368, -0.1413297634984383, -0.14132976349843826, -0.11060664309660323, 1.157823702216272,
                   -0.11060664309660294, -0.016493938717834573, -0.016493938717834257, 1.2519364065950405) * c;  // outset (columns)
          c = pow(max(c, 0.0), vec3(2.2));
          c = clamp(mat3(1.6605, -0.1246, -0.0182, -0.5876, 1.1329, -0.1006, -0.0728, -0.0083, 1.1187) * c, 0.0, 1.0);
          float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
          gl_FragColor.rgb = clamp(mix(vec3(l), c, avSaturation) * avTint, 0.0, 1.0);
        }`);
  };
  m.customProgramCacheKey = () => "shelfpet-" + (extra ? extra.key : "plain");
  return m;
}
function furPart(look, layer) {
  const fn = sh => {
    sh.uniforms.avLayer = { value: layer }; sh.uniforms.avLen = { value: look.length };
    sh.uniforms.avDensity = { value: look.density }; sh.uniforms.avComb = { value: new T.Vector3(...(look.comb || [0, -0.4, -0.6])) };
    sh.uniforms.avRoot = { value: look.root ?? 0.5 }; sh.uniforms.avTip = { value: look.tip ?? 1.1 }; sh.uniforms.avScatter = { value: look.scatter ?? 0 };
    sh.uniforms.avGain = { value: look.gain ?? 1 };      // the baked colour is true albedo: this sets how bright the coat reads in the room
    sh.vertexShader = `uniform float avLayer; uniform float avLen; uniform vec3 avComb; uniform float avScatter; varying vec3 avP; varying vec3 avN; varying float avL; varying float avThin;\n` +
      sh.vertexShader.replace("#include <begin_vertex>", `#include <begin_vertex>
        avP = position; avN = normal; avL = color.a;
        #ifdef AV_MASKS
          avThin = max(color.r, avScatter);   // the ears' own thinness, or light scattered through the hair
        #else
          avThin = 0.0;
        #endif
        float fl = color.a * avLen * avLayer;
        // skin folded through itself in a deep pose is seen from inside: its normal points away from you, and its hair
        // would grow away out of sight. There the hair grows towards you instead, so the fold is furred like the rest
        float avFlip = 1.0;
        #ifdef USE_SKINNING
          vec4 avSp = bindMatrix * vec4(position, 1.0);
          vec4 avSk = boneMatX * avSp * skinWeight.x + boneMatY * avSp * skinWeight.y + boneMatZ * avSp * skinWeight.z + boneMatW * avSp * skinWeight.w;
          vec4 avMv = modelViewMatrix * (bindMatrixInverse * avSk);
          avFlip = 1.0 - 2.0 * smoothstep(-0.2, -0.45, dot(normalize(transformedNormal), normalize(-avMv.xyz)));
        #endif
        transformed += normal * fl * avFlip + avComb * fl * avLayer;`);
    sh.fragmentShader = `uniform float avLayer; uniform float avDensity; uniform float avRoot; uniform float avTip; uniform float avGain; varying vec3 avP; varying vec3 avN; varying float avL; varying float avThin;\n${GLSL_HASH}\n${GLSL_STRAND}\n` +
      sh.fragmentShader.replace("#include <color_fragment>", `
        #ifndef AV_MASKS
          diffuseColor.rgb *= vColor.rgb;
        #endif
        #ifdef AV_SHELL
          vec3 n = normalize(avN);
          // two sizes of hair: the coarse one reads as fur across the room; close up a finer one takes over (the coarse
          // one, magnified, turns to scales); finer than a pixel, an even cover of how much hair each layer has
          // (measured across the surface's least-stretched screen direction: seen edge-on the other one is huge, and the
          // whole shell would turn to an even film -- which, layer over layer, shows as slices round the outline)
          float fwC = min(length(dFdx(avP * avDensity)), length(dFdy(avP * avDensity))) * 1.2;
          float fine = 1.0 - smoothstep(0.08, 0.2, fwC), crisp = 1.0 - smoothstep(0.35, 0.95, fwC);
          vec2 hc = avStrand(avP * avDensity, n), hf = avStrand(avP * avDensity * 2.4 + 17.0, n);
          vec2 hair = mix(hc, hf, fine);                    // (coverage, the hair's own shade)
          float lenAvg = avL * 0.7, rAvg = 0.62 * max(0.0, 1.0 - avLayer / max(lenAvg, 1e-3));
          float softA = clamp(2.6 * rAvg * rAvg, 0.0, 1.0) * smoothstep(lenAvg * 1.25, lenAvg * 0.85, avLayer);
          float a = mix(softA, hair.x, crisp);
          if (a < 0.04) discard;
          diffuseColor.a = a;
          diffuseColor.rgb *= mix(avRoot, avTip, avLayer) * (0.9 + 0.2 * mix(0.5, hair.y, crisp)) * avGain;
        #else
          diffuseColor.rgb *= avRoot * 0.9 * avGain;
        #endif`);
  };
  fn.key = "fur" + (layer > 0 ? "-shell" : "-base");
  return fn;
}
function eyePart(eye) {
  const fn = sh => {
    sh.uniforms.avIrisIn = { value: new T.Color(eye.iris ? eye.iris[0] : "#d9c14a") };
    sh.uniforms.avIrisOut = { value: new T.Color(eye.iris ? eye.iris[1] : "#86a23a") };
    sh.uniforms.avRing = { value: new T.Color(eye.ring || "#2a2410") };
    sh.fragmentShader = `uniform vec3 avIrisIn; uniform vec3 avIrisOut; uniform vec3 avRing; uniform float avPupil;
      vec3 avIrisCol; float avIrisMask;\n${GLSL_HASH}\n` +
      sh.fragmentShader.replace("#include <map_fragment>", `{
        vec2 p = (vMapUv - 0.5) * 2.0; float r = length(p), ang = atan(p.y, p.x);
        float fibres = 0.82 + 0.36 * avHash(vec3(floor(ang * 30.0), 1.0, 0.0)) * smoothstep(0.12, 0.55, r);
        vec3 iris = mix(avIrisIn, avIrisOut, smoothstep(0.12, 0.62, r)) * fibres;
        iris = mix(iris, avRing, smoothstep(0.56, 0.72, r));
        float w = avPupil * sqrt(max(0.0, 1.0 - pow(p.y / 0.64, 2.0)));      // a slit, rounder as it opens
        float pupil = (1.0 - smoothstep(w * 0.8, w * 1.2 + 0.015, abs(p.x))) * step(abs(p.y), 0.64);
        diffuseColor.rgb = mix(iris, vec3(0.008), pupil);
        avIrisCol = iris; avIrisMask = (1.0 - pupil) * (1.0 - smoothstep(0.6, 0.75, r));
      }`).replace("#include <opaque_fragment>", `{
        // the cornea's catchlight: the brightest thing in the room mirrored in it, nudged towards the middle of the eye
        // and up (in a socket under the brow the true reflection mostly falls under the lid, and the eye goes dead);
        // and the iris lit a little through the cornea from all round, so its colour shows even in shade
        vec3 V = normalize(vViewPosition), R = reflect(-V, normal);
        vec3 Lk = normalize(normalize(avKeyPos + vViewPosition) + V * 0.9 + vec3(0.0, 0.35, 0.0));
        float glint = pow(max(dot(R, Lk), 0.0), 700.0), sheen = pow(max(dot(R, Lk), 0.0), 60.0);
        outgoingLight += vec3(1.0, 0.88, 0.7) * (glint * 1.6 + sheen * 0.05);
        outgoingLight += avIrisCol * avIrisMask * 0.07;
      }
      #include <opaque_fragment>`);
  };
  fn.key = "eye";
  return fn;
}
function scalesPart(look) {
  const fn = sh => {
    sh.uniforms.avScale = { value: look.scale || 160 }; sh.uniforms.avBump = { value: look.bump ?? 0.6 };
    sh.vertexShader = `varying vec3 avP;\n` + sh.vertexShader.replace("#include <begin_vertex>", `#include <begin_vertex>\n avP = position;`);
    sh.fragmentShader = `uniform float avScale; uniform float avBump; varying vec3 avP;\n${GLSL_HASH}
      float avScales(vec3 p){ p *= avScale; vec3 c = floor(p); float m = 9.0;
        for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++) for (int k = -1; k <= 1; k++) {
          vec3 o = vec3(float(i), float(j), float(k)); vec3 h = vec3(avHash(c + o), avHash(c + o + 3.1), avHash(c + o + 7.7));
          m = min(m, length(c + o + h - p)); }
        return smoothstep(0.0, 0.75, m); }
      // scales smaller than a pixel would only glitter: fade them out by how many cross a pixel
      float avFade(){ return 1.0 - smoothstep(0.2, 0.7, length(fwidth(avP * avScale))); }\n` +
      sh.fragmentShader
        .replace("#include <color_fragment>", `diffuseColor.rgb *= vColor.rgb * (1.0 + (avScales(avP) - 0.55) * 0.3 * avFade());`)
        .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
          { float h = avScales(avP) * avFade(); vec3 dpx = dFdx(-vViewPosition), dpy = dFdy(-vViewPosition);
            float hx = dFdx(h), hy = dFdy(h); vec3 r1 = cross(dpy, normal), r2 = cross(normal, dpx);
            float det = dot(dpx, r1); vec3 g = sign(det) * (hx * r1 + hy * r2);
            normal = normalize(abs(det) * normal - avBump * 0.002 * g); }`);
  };
  fn.key = "scales";
  return fn;
}

function catcherMaterial(opacity) {
  return new T.ShaderMaterial({
    lights: true, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -6,
    uniforms: T.UniformsUtils.merge([T.UniformsLib.lights, { avOpacity: { value: opacity } }]),
    vertexShader: `#include <common>
      #include <shadowmap_pars_vertex>
      varying vec2 avUv;
      void main() {
        #include <beginnormal_vertex>
        #include <defaultnormal_vertex>
        #include <begin_vertex>
        #include <project_vertex>
        #include <worldpos_vertex>
        #include <shadowmap_vertex>
        avUv = uv;
      }`,
    fragmentShader: `#include <common>
      #include <packing>
      #include <lights_pars_begin>
      #include <shadowmap_pars_fragment>
      uniform float avOpacity; varying vec2 avUv;
      void main() {
        float lit = 1.0;
        #if NUM_SPOT_LIGHT_SHADOWS > 0
          SpotLightShadow sp = spotLightShadows[ 0 ];
          lit = getShadow( spotShadowMap[ 0 ], sp.shadowMapSize, sp.shadowBias, sp.shadowRadius, vSpotLightCoord[ 0 ] );
        #endif
        float edge = smoothstep(0.5, 0.3, length(avUv - 0.5));
        gl_FragColor = vec4(0.0, 0.0, 0.0, (1.0 - lit) * avOpacity * edge);
      }`,
  });
}

// ---- the states
const STATES = {
  idle: {
    enter(a, o) { a.role("idle", o.snap ? 0 : 0.4); a.s.wait = a.range(o.snap ? [0.8, 2] : a.C.pause); },
    update(a, dt) {
      if (a.goal === "read") return a.toSeat();
      if (a.reduced || a.busy()) return;
      const seen = a.seen(a.pos), hidden = seen < 0.75;              // the view moved and left it half out of sight
      if (hidden && a.s.wait > 0.6) a.s.wait = 0.6;
      if ((a.s.wait -= dt) > 0) return;
      a.s.wait = a.range(a.C.pause);
      const pick = hidden ? { wander: true } : a.choose(a.C.idles, "idle");
      if (pick.wander) {
        const p = a.pickFloor();
        if (p && (!hidden || a.seen(p) > seen + 0.1)) a.go("walk", { to: p, then: "idle" });
        return;
      }
      a.act(pick, "idle");
    },
  },
  walk: {
    enter(a, { to, then, seat }) {
      const far = Math.hypot(to.x - a.pos.x, to.y - a.pos.y) > a.C.moves.runFrom && a.clip("run");
      Object.assign(a.s, { to: { x: to.x, y: to.y }, then, seat: !!seat, t: 0, gait: far ? "run" : "walk" });
      a.role(a.s.gait, 0.3);
    },
    update(a, dt) {
      if (a.goal === "read" && !a.s.seat) return a.toSeat();       // the timer started mid-wander: go and read
      if (a.goal === "roam" && a.s.seat) return a.go("idle");      // stopped before it got there
      const s = a.s, dx = s.to.x - a.pos.x, dy = s.to.y - a.pos.y, d = Math.hypot(dx, dy);
      const turn = wrap(a.headingTo(dx, dy) - a.yaw), rate = a.C.moves.turnRate * dt;
      a.yaw = wrap(a.yaw + clamp(turn, -rate, rate));
      s.t += dt;
      const g = a.gait(s.gait);                                      // its natural ground speed at 1x
      const v = g * clamp(1 - Math.abs(turn) / 1.9, 0.18, 1) * Math.min(1, 0.25 + s.t / 0.45) * clamp(d / 0.14, 0.3, 1);
      a.rate(s.gait, v / g);                                         // stride matched to the ground covered: no sliding
      if (d < 0.025 || d <= v * dt) { a.pos.x = s.to.x; a.pos.y = s.to.y; return a.proceed(s.then); }
      const step = Math.min(v * dt, d);                              // along where it's facing: turns are arcs
      a.pos.x += Math.sin(a.yaw) * step; a.pos.y += -Math.cos(a.yaw) * step;
    },
    exit(a) { a.rate(a.s.gait, 1); },
  },
  jump: {
    enter(a, { to, then }) {
      const J = a.C.jump, from = { ...a.pos }, end = { x: to.x, y: to.y, z: to.z || 0 };
      const top = Math.max(from.z, end.z) + J.clear, g = J.gravity;
      const vz = Math.sqrt(2 * g * (top - from.z)), T = vz / g + Math.sqrt(2 * (top - end.z) / g);
      Object.assign(a.s, { from, to: end, then, ph: "crouch", t: 0, vz, T, g,
        want: a.headingTo(end.x - from.x, end.y - from.y), dur: a.clip("jump").duration });
      a.jumpStart();
    },
    update(a, dt) {
      const J = a.C.jump, s = a.s; s.t += dt;
      if (s.ph === "crouch") {                                       // gather, turning to face where it's going
        a.yaw = wrap(a.yaw + clamp(wrap(s.want - a.yaw), -a.C.moves.turnRate * dt, a.C.moves.turnRate * dt));
        const dur = (J.crouch[1] - J.crouch[0]) * s.dur;
        a.jumpAt(lerp(J.crouch[0], J.crouch[1], clamp(s.t / dur, 0, 1)));
        if (s.t >= dur) { s.ph = "air"; s.t = 0; a.prevVz = s.vz; }
        return;
      }
      if (s.ph === "air") {                                          // a ballistic arc; the body pitched along it
        const u = clamp(s.t / s.T, 0, 1), t = u * s.T, f = s.from, e = s.to;
        a.pos.x = lerp(f.x, e.x, u); a.pos.y = lerp(f.y, e.y, u);
        a.pos.z = f.z + s.vz * t - s.g * t * t / 2;
        const vh = Math.hypot(e.x - f.x, e.y - f.y) / s.T, vz = s.vz - s.g * t;
        a.pitch = Math.atan2(vz, Math.max(vh, 0.3)) * J.pitchFollow;
        a.vAccel = (vz - a.prevVz) / Math.max(dt, 1e-3); a.prevVz = vz;
        a.jumpAt(lerp(J.air[0], J.air[1], u));
        if (u >= 1) { s.ph = "land"; s.t = 0; Object.assign(a.pos, e); a.landed = 1; }
        return;
      }
      const dur = (J.land[1] - J.land[0]) * s.dur;                   // touch down and settle
      a.pitch *= Math.exp(-dt * 12);
      a.jumpAt(lerp(J.land[0], J.land[1], clamp(s.t / dur, 0, 1)));
      if (s.t >= dur) a.proceed(s.then);
    },
    exit(a) { a.pitch = 0; },
  },
  sit: {
    enter(a, { snap }) {
      const S = a.stage.seat, L = S.look || S.perch;
      Object.assign(a.s, { face: a.headingTo(L.x - a.pos.x, L.y - a.pos.y), t: 0, settle: a.range(a.C.reading.settle), wait: a.range(a.C.restPause) });
      if (snap) { a.yaw = a.s.face; a.s.phase = "sleep"; a.role("sleep", 0); }
      else { a.s.phase = "sit"; a.role("sit", 0.5); }
    },
    update(a, dt) {
      if (a.goal === "roam") return a.go("celebrate");
      const s = a.s;
      a.yaw = wrap(a.yaw + clamp(wrap(s.face - a.yaw), -1.6 * dt, 1.6 * dt));     // shuffle round to the book
      if (a.reduced || a.busy()) return;
      s.t += dt;
      if (s.phase === "sit" && s.t > s.settle) {                    // after a while it lies down and curls up
        s.phase = "sleep"; a.sequence([{ role: "lie", fade: 0.7, hold: 1.2 }, { role: "sleep", fade: 1.0 }]); return;
      }
      if ((s.wait -= dt) > 0) return;
      s.wait = a.range(a.C.restPause);
      a.act(a.choose(s.phase === "sit" ? a.C.sitIdles : a.C.sleepIdles, s.phase), s.phase);
    },
  },
  celebrate: {
    enter(a) {
      const steps = [];
      if (a.current === "sleep" || a.current === "lie") steps.push({ role: "lie", fade: 0.6, hold: 0.4 }, { role: "sit", fade: 0.6, hold: 0.3 });
      steps.push({ role: "idle", fade: 0.5, hold: 0.15 }, { role: "celebrate", once: true, fade: 0.35 }, { role: "idle", fade: 0.45, hold: 0.2 });
      a.sequence(steps);
    },
    update(a) {
      if (a.seq) return;
      if (a.goal === "read" && a.perched) return a.go("sit");      // the timer started again while it stretched
      if (a.perched) return a.go("jump", { to: a.down(), then: "idle" });
      a.go("idle");
    },
  },
};

class Pet {
  constructor(cfg, stage, opts = {}) {
    this.cfg = cfg; this.stage = stage; this.id = cfg.id;
    this.rng = opts.random || Math.random; this.reduced = !!opts.reduced;
    const C = this.C = {};
    for (const k of Object.keys(DEF)) C[k] = Array.isArray(DEF[k]) ? (cfg[k] || DEF[k]) : { ...DEF[k], ...cfg[k] };
    C.idles = cfg.idles || [{ wander: true, weight: 1 }];
    C.sitIdles = cfg.sitIdles || [{ ear: true, weight: 1 }]; C.sleepIdles = cfg.sleepIdles || [{ ear: true, weight: 1 }];
    C.jump.clip = cfg.clips.jump || C.jump.clip;
    this.goal = opts.reading ? "read" : "roam";
    this.pos = { x: 0, y: 0, z: 0 }; this.yaw = 0; this.pitch = 0; this.prevYaw = 0; this.vAccel = 0; this.landed = 0;
    this.state = null; this.s = {}; this.seq = null; this.last = {}; this.fading = [];
    this.u = { avExposure: { value: 1 }, avSaturation: { value: 0.85 }, avTint: { value: new T.Vector3(1, 0.96, 0.9) },
      avRim: { value: new T.Vector3(0.55, 0.65, 0.9) }, avRimStrength: { value: 0.4 }, avRimDir: { value: new T.Vector3(0, 0, 1) },
      avKeyPos: { value: new T.Vector3(0, 1, 0) }, avKeyCol: { value: new T.Vector3(0, 0, 0) }, avPupil: { value: 0.3 } };
    this.pupil = 0.3;
  }
  async load() {
    const cfg = this.cfg, buf = await bytes(cfg.model);
    const gltf = await new Promise((res, rej) => new Loader().parse(buf, "", res, rej));
    this.root = new T.Group(); this.root.name = "pet-" + cfg.id;
    this.tilt = new T.Group(); this.tilt.position.y = cfg.pivot ?? 0.15;           // the jump pitches the body about here
    this.model = gltf.scene; this.model.position.y = -this.tilt.position.y; this.model.scale.setScalar(cfg.scale || 1);
    this.root.add(this.tilt); this.tilt.add(this.model);
    this.bones = {};
    this.model.traverse(o => { if (o.isBone) this.bones[o.name] = o; });
    this.dress();
    this.mixer = new T.AnimationMixer(this.model);
    this.clipsByName = Object.fromEntries(gltf.animations.map(c => [c.name, c]));
    this.actions = {};
    this.secondaryInit();
    this.shadow = this.makeShadow();
    this.stage.scene.add(this.root, this.shadow);
    this.lightInit();
    this.place();
    return this;
  }
  bone(name) { return name && this.bones[T.PropertyBinding.sanitizeNodeName(name)]; }

  // ---- materials
  dress() {
    const look = this.cfg.look || { kind: "plain" }, u = this.u, shells = [];
    this.model.traverse(o => {
      if (!o.isMesh) return;
      o.frustumCulled = false; o.castShadow = o.receiveShadow = false;
      const src = o.material || {}, name = src.name || "";
      if (name === "eye") {
        const m = new T.MeshPhysicalMaterial({ map: WHITE(), roughness: 0.42, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.03 });
        m.userData.envBoost = 2.2;
        o.material = graded(m, u, eyePart(this.cfg.eye || {})); return;
      }
      if (name === "whisker") { o.material = graded(new T.MeshStandardMaterial({ color: 0xf2ebdf, roughness: 0.32, metalness: 0 }), u); return; }
      if (look.kind === "fur" && name === (look.material || "fur")) {
        const m = new T.MeshPhysicalMaterial({ vertexColors: true, map: src.map || null, normalMap: src.normalMap || null, roughness: 0.82, metalness: 0,
          specularIntensity: 0.35, sheen: look.sheen ?? 0.7, sheenRoughness: 0.55, sheenColor: new T.Color(look.sheenColor || "#ffd9ad") });
        if (src.normalScale) m.normalScale.copy(src.normalScale);
        m.defines = { AV_TRANS: "", ...(look.masks ? { AV_MASKS: "" } : {}) };
        o.material = graded(m, u, furPart(look, 0));
        shells.push(o); return;
      }
      if (look.kind === "scales" && name === (look.material || "scales")) {
        o.material = graded(new T.MeshStandardMaterial({ vertexColors: true, roughness: look.roughness ?? 0.55, metalness: 0 }), u, scalesPart(look)); return;
      }
      o.material = graded(new T.MeshStandardMaterial({ vertexColors: !!(o.geometry.attributes.color), roughness: 0.85, metalness: 0,
        side: (look.doubleSided || []).includes(name) ? T.DoubleSide : T.FrontSide }), u);
    });
    // fur: the same skin drawn again a little further out each time, each layer keeping only the hairs that reach it
    const n = look.shells || 0;
    for (const base of shells) for (let i = 1; i <= n; i++) {
      const m = graded(new T.MeshStandardMaterial({ vertexColors: true, map: base.material.map, roughness: 0.9, metalness: 0, alphaToCoverage: true }), u, furPart(look, i / n));
      m.defines = { AV_SHELL: "", AV_TRANS: "", ...(look.masks ? { AV_MASKS: "" } : {}) };
      const s = new T.SkinnedMesh(base.geometry, m);
      s.bind(base.skeleton, base.bindMatrix); s.frustumCulled = false; s.renderOrder = i;
      s.position.copy(base.position); s.quaternion.copy(base.quaternion); s.scale.copy(base.scale);
      base.parent.add(s);
    }
  }
  makeShadow() {
    const c = document.createElement("canvas"); c.width = c.height = 128; const g = c.getContext("2d");
    const gr = g.createRadialGradient(64, 64, 4, 64, 64, 64);
    gr.addColorStop(0, "rgba(0,0,0,1)"); gr.addColorStop(0.45, "rgba(0,0,0,.55)"); gr.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
    const tex = new T.CanvasTexture(c);
    const m = new T.Mesh(new T.PlaneGeometry(1, 1), new T.MeshBasicMaterial({ map: tex, color: 0x000000, transparent: true, depthWrite: false,
      polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -6 }));
    m.rotation.order = "YXZ"; m.rotation.x = -Math.PI / 2; m.renderOrder = 1;
    return m;
  }

  // ---- clips: one base clip at a time, crossfaded; one-offs return to a base afterwards
  clip(role) { return this.clipsByName[this.cfg.clips[role] || role]; }
  action(role) {
    const c = this.clip(role); if (!c) return null;
    return this.actions[c.name] || (this.actions[c.name] = this.mixer.clipAction(c));
  }
  gait(role) { return (this.cfg.gaits || {})[role] || 0.3; }
  rate(role, r) { const a = this.action(role); if (a) a.timeScale = r; }
  role(role, fade = 0.3, once = false) {
    const next = this.action(role); if (!next) return null;
    const prev = this.currentAction;
    if (prev === next && !once) return next;
    next.reset(); next.timeScale = 1; next.setLoop(once ? T.LoopOnce : T.LoopRepeat, Infinity); next.clampWhenFinished = once;
    next.setEffectiveWeight(1); next.play();
    if (prev && prev !== next && fade > 0) { prev.crossFadeTo(next, fade, false); this.fading.push({ a: prev, t: fade + 0.05 }); }
    else if (prev && prev !== next) prev.stop();
    this.currentAction = next; this.current = role;
    return next;
  }
  jumpStart() {
    const j = this.role("jump", 0.12, true); if (!j) return;
    j.timeScale = 0; j.time = 0;
  }
  jumpAt(u) { const j = this.action("jump"); if (j) j.time = clamp(u, 0, 0.999) * j.getClip().duration; }
  // a queue of clips: { role | clip, fade, hold (s once faded in), once (play to the end) }
  sequence(steps) { this.seq = { steps, i: -1, t: 0, dur: 0 }; this.nextStep(); }
  nextStep() {
    const q = this.seq; q.i++; q.t = 0;
    if (q.i >= q.steps.length) { this.seq = null; return; }
    const st = q.steps[q.i], role = st.role || st.clip, a = this.role(role, st.fade ?? 0.3, !!st.once);
    if (!a) return this.nextStep();
    q.dur = st.once ? Math.max(0.1, a.getClip().duration - (q.steps[q.i + 1] ? q.steps[q.i + 1].fade ?? 0.3 : 0)) : (st.fade ?? 0.3) + (st.hold || 0);
  }
  busy() { return !!this.seq || this.lookW > 0.05; }
  act(pick, base) {                                       // one weighted idle choice
    if (!pick) return;
    if (pick.look) return this.lookAt(pick.look, this.range([1.6, 3.2]));
    if (pick.ear) return this.twitch();
    if (pick.tail) return this.flick();
    if (pick.clip) {
      const home = base === "idle" ? "idle" : base, steps = [];
      if (pick.base && pick.base !== home) steps.push({ role: pick.base, fade: 0.5, hold: 0.5 });
      steps.push({ clip: pick.clip, once: true, fade: 0.3 });
      if (pick.base && pick.base !== home) steps.push({ role: pick.base, fade: 0.35, hold: 0.4 });
      steps.push({ role: home, fade: 0.5 });
      this.sequence(steps);
    }
  }
  choose(list, key) {                                     // weighted, and never the same thing twice running
    const last = this.last[key]; let tot = 0;
    const w = list.map(o => { const x = (o.weight ?? 1) * (o === last ? 0.12 : 1); tot += x; return x; });
    let r = this.rng() * tot;
    for (let i = 0; i < list.length; i++) if ((r -= w[i]) <= 0) return (this.last[key] = list[i]);
    return (this.last[key] = list[list.length - 1]);
  }
  range([a, b]) { return a + (b - a) * this.rng(); }

  // ---- where it is and where it goes
  get perched() { return this.pos.z > 0.05; }
  headingTo(dx, dy) { return Math.atan2(dx, -dy); }      // floor (x, y) -> the yaw that faces it (the model faces +z)
  down() { const S = this.stage.seat, d = S.down || S.approach; return { x: d.x, y: d.y, z: 0 }; }
  place() {
    this.seq = null; this.pitch = 0;
    if (this.goal === "read") { Object.assign(this.pos, this.stage.seat.perch); this.go("sit", { snap: true }); }
    else {
      Object.assign(this.pos, this.pickFloor(true) || this.down()); this.pos.z = 0;
      const L = this.stage.lookAt && this.stage.lookAt.camera ? this.stage.lookAt.camera() : null;
      if (L) { const w = this.stage.toWorld(this.pos.x, this.pos.y, 0); this.yaw = Math.atan2(L.x - w.x, L.z - w.z) + this.range([-1.2, 1.2]); }
      this.go("idle", { snap: true });
    }
    this.prevYaw = this.yaw; this.mix(0); this.pose(0);
  }
  // the mixer, with what secondary motion did to its bones undone first and what it wrote read back after. It only
  // rewrites a bone when the animated value changes, so a bone a clip holds still (a sitting cat's neck, open eyelids)
  // stays wherever it was left: put back the mixer's last output, never the rest pose. Every update goes through here,
  // or the first frame after a stray one resets those bones to rest -- that's how the eyes came to stay shut.
  mix(dt) {
    for (const b of this.touched) if (b.userData.mixed) b.quaternion.copy(b.userData.mixed);
    this.mixer.update(dt);
    for (const b of this.touched) (b.userData.mixed || (b.userData.mixed = new T.Quaternion())).copy(b.quaternion);
  }
  setReading(on) {
    const g = on ? "read" : "roam"; if (g === this.goal) return;
    this.goal = g;
    if (this.reduced) this.place();
  }
  go(name, arg = {}) {
    const prev = STATES[this.state]; if (prev && prev.exit) prev.exit(this);
    this.state = name; this.s = {};
    STATES[name].enter(this, arg);
  }
  // (not "then": a pet is returned from an async function, and anything with a then() is taken for a promise)
  proceed(next) { if (typeof next === "function") next(this); else this.go(next || "idle"); }
  toSeat() {
    const S = this.stage.seat;
    if (this.perched) return this.go("sit");
    if (Math.hypot(S.approach.x - this.pos.x, S.approach.y - this.pos.y) < 0.04)
      return this.go("jump", { to: S.perch, then: a => a.goal === "read" ? a.go("sit") : a.go("jump", { to: a.down(), then: "idle" }) });
    this.go("walk", { to: S.approach, then: a => a.toSeat(), seat: true });
  }
  seen(p) {                                               // how much of it would be in view standing at p, 0..1
    const st = this.stage, H = this.C.size.height, L = this.C.size.length, q = st.project(p.x, p.y, (p.z || 0) + H / 2); if (!q) return 0;
    const v = st.view ? st.view() : { left: 0, top: 0, right: innerWidth, bottom: innerHeight };
    const hw = L / 2 * q.ppm, hh = H / 2 * q.ppm, x0 = q.x - hw, x1 = q.x + hw, y0 = q.y - hh, y1 = q.y + hh;
    const w = Math.max(0, Math.min(x1, v.right) - Math.max(x0, v.left)), h = Math.max(0, Math.min(y1, v.bottom) - Math.max(y0, v.top));
    return (w * h) / Math.max(1, (x1 - x0) * (y1 - y0));
  }
  pickFloor(any) {
    const st = this.stage, [mn, mx] = this.C.moves.wander, c = [];
    for (let i = 0; i < 80; i++) {
      const p = st.floorPoint(this.rng), d = Math.hypot(p.x - this.pos.x, p.y - this.pos.y);
      if (!any && (d < mn || d > mx)) continue;
      c.push({ p, v: this.seen(p) });
    }
    if (!c.length) return null;
    // a spot it can be seen at; if the view can't say (no layout yet: every score NaN), any spot rather than none
    const ok = c.filter(o => Number.isFinite(o.v)), best = ok.length ? Math.max(...ok.map(o => o.v)) : 0;
    const pool = ok.length ? ok.filter(o => o.v >= best - 0.05) : c, o = pool[Math.floor(this.rng() * pool.length)];
    return { x: o.p.x, y: o.p.y, z: 0 };
  }

  // ---- secondary motion: tail follow-through, ear twitches, blinks, the head turned to look at things
  secondaryInit() {
    const B = this.cfg.bones || {}, K = this.C.secondary;
    this.tailBones = (B.tail || []).map(n => this.bone(n)).filter(Boolean);
    this.earBones = (B.ears || []).map(n => this.bone(n)).filter(Boolean);
    this.lidBones = (B.lids || []).map(n => this.bone(n)).filter(Boolean);
    this.headBone = this.bone(B.head); this.neckBone = this.bone(B.neck);
    this.touched = [...this.tailBones, ...this.earBones, ...this.lidBones, this.headBone, this.neckBone].filter(Boolean);
    for (const b of this.touched) b.userData.rest = b.quaternion.clone();
    this.tailSpring = this.tailBones.map(() => ({ yaw: 0, vy: 0, pitch: 0, vp: 0 }));
    this.ear = this.earBones.map(() => ({ x: 0, v: 0 }));
    this.blink = { t: this.range(K.blink), x: 0 }; this.flickT = 0; this.lookW = 0; this.lookTarget = null; this.lookT = 0;
    // the head's forward, in its own frame (the model faces +z)
    this.model.updateMatrixWorld(true);
    if (this.headBone) {
      const q = this.headBone.getWorldQuaternion(new T.Quaternion()), m = this.model.getWorldQuaternion(new T.Quaternion());
      this.headFwd = new T.Vector3(0, 0, 1).applyQuaternion(m).applyQuaternion(q.invert());
    }
    this._q = new T.Quaternion(); this._q2 = new T.Quaternion(); this._v = new T.Vector3(); this._v2 = new T.Vector3(); this._w = new T.Quaternion();
  }
  twitch() { const e = this.ear[Math.floor(this.rng() * this.ear.length)]; if (e) e.v += (this.rng() < 0.5 ? -1 : 1) * 14; }
  flick() { this.flickT = 0.9; }
  lookAt(what, secs) {
    const L = this.stage.lookAt || {}; if (!L[what] || !this.headBone) return;
    this.lookTarget = L[what]; this.lookT = secs;
  }
  // rotate a bone by a world-space rotation, applied in its own frame
  turnBone(b, axisWorld, angle) {
    if (!b || !angle) return;
    const w = b.getWorldQuaternion(this._w).invert();
    this._v.copy(axisWorld).applyQuaternion(w).normalize();
    b.quaternion.multiply(this._q.setFromAxisAngle(this._v, angle));
    b.updateMatrixWorld(true);
  }
  secondary(dt) {
    const K = this.C.secondary, up = this._v2.set(0, 1, 0);
    this.root.updateMatrixWorld(true);
    const right = new T.Vector3(-1, 0, 0).applyQuaternion(this.model.getWorldQuaternion(this._q2));   // the animal's right
    // tail: lags behind turns (yaw rate) and jumps (vertical acceleration), more towards the tip
    const yawRate = wrap(this.yaw - this.prevYaw) / Math.max(dt, 1e-3); this.prevYaw = this.yaw;
    if (this.flickT > 0) this.flickT -= dt;
    const n = this.tailBones.length;
    this.tailBones.forEach((b, i) => {
      const s = this.tailSpring[i], k = (i + 1) / n;
      const flick = this.flickT > 0 && i >= n - 3 ? Math.sin((0.9 - this.flickT) * 14) * 0.5 * Math.sin(Math.PI * this.flickT / 0.9) : 0;
      const ty = -clamp(yawRate, -4, 4) * 0.09 * K.tail + flick, tp = clamp(this.vAccel, -30, 30) * 0.004 * K.tail;
      s.vy += ((ty - s.yaw) * (60 - 30 * k) - s.vy * 7) * dt; s.yaw += s.vy * dt;
      s.vp += ((tp - s.pitch) * (50 - 25 * k) - s.vp * 6) * dt; s.pitch += s.vp * dt;
      this.turnBone(b, up, s.yaw * (0.5 + k)); this.turnBone(b, right, -s.pitch * (0.5 + k));
    });
    this.vAccel *= Math.exp(-dt * 8);
    // ears: a quick twitch springs back
    this.earBones.forEach((b, i) => {
      const e = this.ear[i]; e.v += (-e.x * 220 - e.v * 16) * dt; e.x += e.v * dt;
      this.turnBone(b, right, e.x * 0.6 * K.ears);
    });
    if (!this.reduced && this.state !== "walk" && this.rng() < dt * 0.06) this.twitch();
    // blinks (not while its eyes are shut asleep)
    const B = this.blink; B.t -= dt;
    if (B.t <= 0) { B.x = 1; B.t = this.range(K.blink); }
    const shut = B.x > 0 ? Math.sin(Math.PI * (1 - B.x)) : 0; B.x = Math.max(0, B.x - dt / 0.16);
    if (this.current !== "sleep") for (const b of this.lidBones) this.turnBone(b, right, -K.lidAngle * shut);
    // looking at something: neck a little, head the rest, eased in and out, within limits
    if (this.lookT > 0) this.lookT -= dt;
    const want = this.lookT > 0 && this.state !== "walk" && this.state !== "jump" && this.current !== "sleep" ? 1 : 0;
    this.lookW += clamp(want - this.lookW, -dt * 1.6, dt * 1.6);
    if (this.lookW > 0.01 && this.lookTarget && this.headBone) {
      const tgt = this.lookTarget(), max = K.look * Math.PI / 180;
      for (const [b, share] of [[this.neckBone, 0.4], [this.headBone, 1]]) {
        if (!b) continue;
        const hp = this.headBone.getWorldPosition(new T.Vector3());
        const cur = this.headFwd.clone().applyQuaternion(this.headBone.getWorldQuaternion(new T.Quaternion())).normalize();
        const des = tgt.clone().sub(hp), flat = Math.hypot(des.x, des.z);   // a cat doesn't crane its neck: keep the look nearly level
        des.y = clamp(des.y, -0.3 * flat, 0.32 * flat); des.normalize();
        const ang = Math.min(cur.angleTo(des), max) * share * this.lookW * (b === this.headBone ? 1 : 1);
        const axis = new T.Vector3().crossVectors(cur, des); if (axis.lengthSq() < 1e-8) continue;
        this.turnBone(b, axis.normalize(), ang);
      }
    }
  }

  // ---- each frame
  pose(dt) {
    const st = this.stage, w = st.toWorld(this.pos.x, this.pos.y, this.pos.z);
    this.root.position.copy(w); this.root.rotation.set(0, this.yaw, 0);
    this.tilt.rotation.x = -this.pitch;                                  // nose up while it climbs
    // the contact shadow, on whatever is underfoot, fainter and wider the higher it is
    const gz = st.surface ? st.surface(this.pos.x, this.pos.y) : 0, lift = Math.max(0, this.pos.z - gz), S = this.C.shadow;
    const f = clamp(1 - lift / 0.55, 0.15, 1);
    this.shadow.position.copy(st.toWorld(this.pos.x, this.pos.y, gz + 0.002));
    this.shadow.rotation.y = this.yaw;
    const sz = this.current === "sleep" || this.current === "lie" ? 1.08 : this.current === "sit" ? 0.9 : 1;
    this.shadow.scale.set(S.width * sz * (2 - f), S.length * sz * (0.6 + 0.4 * (this.current === "sit" ? 0.7 : 1)) * (2 - f), 1);
    this.shadow.material.opacity = S.opacity * f * f;
  }
  update(dt) {
    dt = clamp(dt || 0, 0, 0.1);
    const g = this.stage.grade || {};
    if (g.exposure != null) this.u.avExposure.value = g.exposure * ((g.portrait ? this.cfg.portraitExposure : this.cfg.exposure) ?? 1);   // the room's (or the card's studio), times the animal's own
    if (g.saturation != null) this.u.avSaturation.value = g.saturation;
    if (g.tint) this.u.avTint.value.set(...g.tint);
    if (g.rim) this.u.avRim.value.set(...g.rim);
    if (g.rimStrength != null) this.u.avRimStrength.value = g.rimStrength;
    if (g.rimDir) this.u.avRimDir.value.copy(g.rimDir());
    this.lightUp(dt);
    this.probe(dt);
    STATES[this.state].update(this, dt);
    if (this.seq && (this.seq.t += dt) >= this.seq.dur) this.nextStep();
    this.mix(dt);
    for (let i = this.fading.length - 1; i >= 0; i--) {             // faded out: stop it, unless it's back in use
      const f = this.fading[i]; if ((f.t -= dt) > 0) continue;
      if (f.a !== this.currentAction) f.a.stop(); this.fading.splice(i, 1);
    }
    this.pose(dt);
    this.secondary(dt);
    this.shade(dt);
  }
  // ---- light from the room itself: a small cube map of the room rendered from where it stands (refreshed as it moves)
  // lights it all round and gives its eyes the window to reflect; the key light casts its shadow onto a catcher
  lightInit() {
    const st = this.stage, rd = st.renderer;
    this.mats = []; this.root.traverse(o => { if (o.isMesh) this.mats.push(o.material); });
    if (rd) {
      this.cube = new T.WebGLCubeRenderTarget(st.probeSize || 128, { type: T.HalfFloatType });
      this.cubeCam = new T.CubeCamera(0.03, 30, this.cube);
      this.pmrem = new T.PMREMGenerator(rd);
      this.probeAt = null; this.probeT = 0;
    }
    if (st.key && st.key.castShadow) {
      this.root.traverse(o => { if (o.isSkinnedMesh && !(o.material.defines && "AV_SHELL" in o.material.defines)) o.castShadow = true; });
      this.catcher = new T.Mesh(new T.PlaneGeometry(1.6, 1.6), catcherMaterial(this.C.shadow.cast ?? 0.55));
      this.catcher.rotation.x = -Math.PI / 2; this.catcher.renderOrder = 1; st.scene.add(this.catcher);
      if (st.key.isSpotLight) st.scene.add(st.key.target);
    }
    // a soft dark contact under each paw, fading as the paw lifts
    const B = this.cfg.bones || {};
    this.pawBones = (B.paws || []).map(n => this.bone(n)).filter(Boolean);
    this.paws = this.pawBones.map(() => { const m = this.shadow.clone(); m.material = this.shadow.material.clone(); st.scene.add(m); return m; });
    this.root.updateMatrixWorld(true);                 // (still standing as modelled: how high each paw bone sits when down)
    this.pawRest = this.pawBones.map(b => b.getWorldPosition(new T.Vector3()).y - this.root.position.y);
    if (st.key) st.key.userData.base = st.key.userData.base || { intensity: st.key.intensity, pos: st.key.position.clone() };
  }
  probe(dt) {
    if (!this.cube) return;
    const st = this.stage, p = this.pos; this.probeT -= dt;
    const moved = !this.probeAt || Math.hypot(p.x - this.probeAt.x, p.y - this.probeAt.y) > 0.3 || Math.abs(p.z - this.probeAt.z) > 0.1;
    if (!moved || this.probeT > 0 || this.state === "jump") return;
    this.probeAt = { ...p }; this.probeT = 0.8;
    const hide = [this.root, this.shadow, this.catcher, ...this.paws].filter(Boolean), was = hide.map(o => o.visible);
    hide.forEach(o => o.visible = false);
    this.cubeCam.position.copy(st.toWorld(p.x, p.y, p.z + (this.C.size.height * 0.5)));
    this.cubeCam.update(st.renderer, st.scene);
    hide.forEach((o, i) => o.visible = was[i]);
    const env = this.pmrem.fromCubemap(this.cube.texture);
    if (this.env) this.env.dispose();
    this.env = env;
    const k = (st.grade && st.grade.envIntensity) ?? 1;
    for (const m of this.mats) { const first = !m.envMap; m.envMap = env.texture; m.envMapIntensity = (m.userData.envBoost || 1) * k; if (first) m.needsUpdate = true; }
  }
  shade(dt) {
    const st = this.stage, key = st.key, p = this.pos;
    if (key) {                                           // a candle's flame: a breath of movement, no more
      const b = key.userData.base, t = performance.now() / 1000, f = st.flicker || 0;
      const w = Math.sin(t * 7.3) * 0.5 + Math.sin(t * 12.9 + 1.7) * 0.3 + Math.sin(t * 3.1 + 0.4) * 0.2;
      key.intensity = b.intensity * (1 + w * f);
      key.position.copy(b.pos).add(new T.Vector3(Math.sin(t * 5.1) * 0.003 * f / 0.04, 0, Math.cos(t * 6.7) * 0.003 * f / 0.04));
      if (key.isSpotLight) { key.target.position.copy(st.toWorld(p.x, p.y, p.z + 0.12)); key.target.updateMatrixWorld(); }
    }
    const gz = st.surface ? st.surface(p.x, p.y) : 0;
    if (this.catcher) { this.catcher.position.copy(st.toWorld(p.x, p.y, gz + 0.003)); }
    // paw contacts: under each paw bone, darker the closer it is to the ground
    this.pawBones.forEach((b, i) => {
      const w = b.getWorldPosition(this._pw || (this._pw = new T.Vector3())), m = this.paws[i];
      const fx = w.x + Math.sin(this.yaw) * 0.02, fy = -w.z + Math.cos(this.yaw) * 0.02;   // the toes, a little ahead of the wrist
      const z0 = st.surface ? st.surface(fx, fy) : 0, h = Math.max(0, w.y - z0 - this.pawRest[i]);
      m.position.copy(st.toWorld(fx, fy, z0 + 0.0025)); m.rotation.y = this.yaw;
      const s = 0.045 + h * 0.4; m.scale.set(s, s * 1.3, 1);
      m.material.opacity = (this.C.shadow.paws ?? 0.55) * clamp(1 - h / 0.04, 0, 1);
    });
  }
  // the key light for light through the ears; the pupils narrow in brighter light and open in the dark
  lightUp(dt) {
    const st = this.stage, key = st.key, cam = st.camera; if (!this.root) return;
    const at = this.root.getWorldPosition(this._v2 || (this._v2 = new T.Vector3())); at.y += 0.2;
    let lux = st.ambient ?? 0.25;
    for (const L of st.lights || []) {
      const w = L.getWorldPosition(new T.Vector3());
      const c = L.color, lum = 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b;
      lux += L.isDirectionalLight ? L.intensity * lum * 0.35 : L.intensity * lum / Math.max(0.04, w.distanceToSquared(at));
    }
    if (key && cam) {
      const kp = key.getWorldPosition(new T.Vector3()), d2 = Math.max(0.04, kp.distanceToSquared(at));
      this.u.avKeyPos.value.copy(kp).applyMatrix4(cam.matrixWorldInverse);
      this.u.avKeyCol.value.set(key.color.r, key.color.g, key.color.b).multiplyScalar(key.intensity / d2 * 0.35);
    }
    const want = clamp(0.10 + 0.50 / (1 + lux * 1.3), 0.08, 0.6);      // by candlelight the slits open towards round
    this.pupil += (want - this.pupil) * (1 - Math.exp(-dt * 2.5));
    this.u.avPupil.value = this.pupil;
  }
  destroy() {
    this.stage.scene.remove(this.root, this.shadow, ...(this.paws || []));
    if (this.catcher) { this.stage.scene.remove(this.catcher); this.catcher.geometry.dispose(); this.catcher.material.dispose(); }
    if (this.env) this.env.dispose(); if (this.cube) this.cube.dispose(); if (this.pmrem) this.pmrem.dispose();
    this.root.traverse(o => { if (o.isMesh) o.material.dispose(); });
    this.shadow.geometry.dispose(); this.shadow.material.map.dispose(); this.shadow.material.dispose();
    this.mixer.stopAllAction();
  }
}

A.create = async (id, stage, opts) => { if (!T) throw new Error("ShelfAvatars.setup(THREE, GLTFLoader) first"); return new Pet(configs[id], stage, opts).load(); };
// its picture for a card: the model itself, sitting, three-quarters on, in warm light with a cool rim, on transparent.
// Rendered once (a small offscreen renderer, thrown away after) and kept; a config's own `thumb` image wins if shipped.
const portraits = {};
A.portrait = function (id, size = 360) {
  const cfg = configs[id]; if (!cfg) return Promise.resolve("");
  if (cfg.thumb && A.assets[cfg.thumb]) return Promise.resolve(A.url(cfg.thumb));
  return portraits[id] || (portraits[id] = (async () => {
    const scene = new T.Scene(), cam = new T.PerspectiveCamera(28, 1, 0.01, 10);
    const key = new T.DirectionalLight(0xffc690, 2.6); key.position.set(1.4, 1.6, 1.8);
    const rim = new T.DirectionalLight(0xa8bcff, 1.6); rim.position.set(-1.6, 1.0, -1.4);
    scene.add(key, rim, new T.HemisphereLight(0x8c725e, 0x1e150f, 1.1));
    const rimDir = new T.Vector3();
    const stage = { scene, toWorld: (x, y, z) => new T.Vector3(x, z, -y), floorPoint: () => ({ x: 0, y: 0 }), project: () => null,
      seat: { approach: { x: 0, y: 0 }, perch: { x: 0, y: 0, z: 0 } }, grade: { exposure: 1.25, portrait: true, saturation: 0.88, rimStrength: 0.6,
        rimDir: () => rimDir.set(-1, 0.4, -0.6).normalize().transformDirection(cam.matrixWorldInverse) } };
    const pet = await new Pet(cfg, stage, { reduced: true }).load();
    pet.shadow.visible = false; pet.yaw = 0; pet.role("sit", 0); pet.update(0.4);
    const box = new T.Box3();
    pet.root.traverse(o => { if (o.isSkinnedMesh && !(o.material.defines && "AV_SHELL" in o.material.defines)) box.expandByObject(o, true); });
    const c = box.getCenter(new T.Vector3()), r = box.getSize(new T.Vector3()).length() / 2;
    cam.position.copy(c).addScaledVector(new T.Vector3(0.62, 0.32, 0.72).normalize(), r / Math.sin(T.MathUtils.degToRad(14)) * 0.92);
    cam.lookAt(c); cam.updateMatrixWorld(); pet.update(0);
    const rd = new T.WebGLRenderer({ alpha: true, antialias: true });
    rd.setSize(size, size, false); rd.outputColorSpace = T.SRGBColorSpace; rd.setClearColor(0x000000, 0);
    rd.render(scene, cam);
    const url = rd.domElement.toDataURL("image/webp", 0.9);
    pet.destroy(); rd.dispose(); rd.forceContextLoss();
    return url;
  })().catch(e => { delete portraits[id]; console.warn("companion picture:", e); return ""; }));
};
A.Pet = Pet; A.STATES = STATES;
})(globalThis);
