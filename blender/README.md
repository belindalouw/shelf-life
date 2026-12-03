# Nook bake scripts

The Blender scripts that build and bake the reading nook (`nook.py` is the entry point; the others are pulled in by it).

The assets they load are not in the repo: `Ceiling/`, `art/`, `decor/`, `pets/` and `textures/` (about 11 GB of bought models and scanned materials, some licensed for personal use only). Copy them into this folder by hand on a new machine.

Bake (Blender 5.3, from this folder, with an absolute output path):

```
LOOK=gothic MATS=scanned VAULT=1 blender -b -P nook.py -- "<abs path>\nook" bake 256
LOOK=gothic MATS=scanned VAULT=1 blender -b -P nook.py -- "<abs path>\nook" props 256
LOOK=gothic MATS=scanned VAULT=1 blender -b -P nook.py -- "<abs path>\nook" shelflight 256
python ../nook/build.py
```

`build.py` inlines the bake into `nook.html`; the page shows nothing new until it is run.
