// Marmalade, a ginger tabby. The model and its clips are built by blender/pets.py (blender -b -P pets.py -- cat <dir>);
// this is everything the nook needs to know about it. What it does with them is engine.js, shared by every companion.
// To add a companion: build its .glb, copy this file, point it at the new model and change the names. Nothing else.
ShelfAvatars.define({
  id: "cat",
  name: "Marmalade",
  blurb: "A ginger tabby who curls up beside your book",
  model: "cat.glb",
  scale: 1,
  pivot: 0.17,                       // the body pitches about this height (m) as it jumps
  // the clips in the .glb, by what the behaviour asks for
  clips: { idle: "Idle", walk: "Walk", run: "Run", jump: "Jump", sit: "Sit", lie: "Lie", sleep: "Sleep", celebrate: "Stretch" },
  gaits: { walk: 0.30, run: 0.95 },  // m/s each locomotion clip covers at 1x (pets.py prints them)
  // standing about: weighted, never the same thing twice running
  idles: [
    { wander: true, weight: 5 },
    { look: "camera", weight: 2.5 },
    { look: "window", weight: 2 },
    { clip: "LookAround", weight: 1.5 },
    { clip: "Yawn", weight: 1.2 },
    { clip: "Groom", base: "sit", weight: 1.5 },
    { clip: "Stretch", weight: 0.6 },
  ],
  // reading with you on the seat: sitting, then (after a while) asleep
  sitIdles: [{ ear: true, weight: 3 }, { tail: true, weight: 2 }, { look: "camera", weight: 2 }, { look: "window", weight: 2 }, { clip: "Groom", weight: 1.5 }],
  sleepIdles: [{ ear: true, weight: 3 }, { tail: true, weight: 2 }],
  reading: { settle: [35, 75] },
  jump: { clip: "Jump", crouch: [0, 0.40], air: [0.40, 0.74], land: [0.74, 1], clear: 0.12, pitchFollow: 0.6 },
  moves: { turnRate: 4.2, runFrom: 1.1, wander: [0.15, 1.1] },
  bones: { head: "head", neck: "neck", tail: ["tail2", "tail3", "tail4", "tail5", "tail6"], ears: ["ear.L", "ear.R"], lids: ["lid.L", "lid.R"],
    paws: ["hand.L", "hand.R", "foot.L", "foot.R"] },
  secondary: { tail: 1, ears: 1, blink: [2.5, 7], lidAngle: 2.234, look: 60 },  // lidAngle: how far the lids open (pets.py eye.open, 128°)
  // shell fur: hair length (m) where the model paints it longest, hairs per metre, combed back and down
  // exposure: how bright it reads through the room's AgX view (matched to a Cycles render of it in the room, which uses
  // the same baked albedo; scripts in the session that built it: nook.py beauty with the cat dropped in)
  exposure: 5.5, portraitExposure: 2.0,   // the card picture is lit by a bright studio rig, not the dim room
  look: { kind: "fur", material: "fur", masks: true, scatter: 0.3, gain: 1.0, shells: 16, length: 0.012, density: 460, comb: [0, -0.35, -0.55], root: 0.6, tip: 1.12,
    sheen: 0.7, sheenColor: "#ffd9ad" },
  eye: { iris: ["#d9c14a", "#86a23a"], ring: "#2a2410" },
  shadow: { width: 0.17, length: 0.42, opacity: 0.6 },
  size: { length: 0.55, height: 0.34 },
});
