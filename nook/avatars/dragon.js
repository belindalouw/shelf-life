// Ember, a pocket dragon about the size of a cat. Built by blender/pets.py (blender -b -P pets.py -- dragon <dir>) with
// the same clip names as the cat, so engine.js moves it the same way; its wings fold on the ground and open to fly.
ShelfAvatars.define({
  id: "dragon",
  name: "Ember",
  blurb: "A pocket dragon who keeps your pages warm",
  model: "dragon.glb",
  scale: 1,
  pivot: 0.17,
  clips: { idle: "Idle", walk: "Walk", run: "Run", jump: "Jump", sit: "Sit", lie: "Lie", sleep: "Sleep", celebrate: "Stretch" },
  gaits: { walk: 0.24, run: 0.80 },
  idles: [
    { wander: true, weight: 5 },
    { look: "camera", weight: 2.5 },
    { look: "window", weight: 2.5 },
    { clip: "LookAround", weight: 1.5 },
    { clip: "Yawn", weight: 1.5 },
    { clip: "Stretch", weight: 0.8 },
  ],
  sitIdles: [{ tail: true, weight: 3 }, { look: "camera", weight: 2 }, { look: "window", weight: 2 }, { clip: "Yawn", base: "sit", weight: 1 }],
  sleepIdles: [{ tail: true, weight: 3 }],
  reading: { settle: [35, 75] },
  jump: { clip: "Jump", crouch: [0, 0.40], air: [0.40, 0.74], land: [0.74, 1], clear: 0.14, pitchFollow: 0.55 },
  moves: { turnRate: 3.4, runFrom: 1.1, wander: [0.15, 1.1] },
  bones: { head: "head", neck: "neck", tail: ["tail3", "tail4", "tail5", "tail6", "tail7", "tail8"], ears: [], lids: ["lid.L", "lid.R"],
    paws: ["hand.L", "hand.R", "foot.L", "foot.R"] },
  secondary: { tail: 1.2, ears: 0, blink: [3, 8], lidAngle: 1.85, look: 55 },
  // scales: a procedural pattern on the skin, bumped; the wing membranes seen from both sides
  exposure: 1.7,   // roughly its old brightness after the move from an ACES to an AgX curve (not re-matched)
  look: { kind: "scales", material: "scales", scale: 110, bump: 0.6, roughness: 0.5, doubleSided: ["wing"] },
  shadow: { width: 0.19, length: 0.5, opacity: 0.6 },
  size: { length: 0.7, height: 0.36 },
});
