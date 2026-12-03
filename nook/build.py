# Inlines room.glb, the baked room textures and everything in props/ into one self-contained page: ../nook.html
import base64, glob, json, os
here = os.path.dirname(os.path.abspath(__file__))
html = open(os.path.join(here, "nook.template.html"), encoding="utf-8").read()
b = lambda p: base64.b64encode(open(os.path.join(here, p), "rb").read()).decode()
html = html.replace("__GLB__", b("room.glb"))
for n in ("walls", "bookcase", "floor", "floorext", "ceiling", "sash", "sky", "bench", "decor", "rug", "vault") + tuple(f"lwseg{k}" for k in range(8)):
    p = os.path.join(here, n + ".webp")             # the rug exists only in the gothic room, the vault only in the vaulted one
    html = html.replace(f"__TEX_{n}__", b(n + ".webp") if os.path.exists(p) else "")
pd = os.path.join(here, "props")
glbs = [os.path.join(pd, n) for n in ("props.glb", "shelfdecor.glb") if os.path.exists(os.path.join(pd, n))]   # shelfdecor: blender/shelfdecor.py
files = {os.path.basename(p): b(p) for p in sorted(glob.glob(os.path.join(pd, "*.webp")) + glbs)}
manifest = json.load(open(os.path.join(pd, "props.json"), encoding="utf-8"))
sdj = os.path.join(pd, "shelfdecor.json")
decor = json.load(open(sdj, encoding="utf-8"))["items"] if os.path.exists(sdj) else []
html = html.replace("__PROPS__", json.dumps({"manifest": manifest, "files": files, "decor": decor}, separators=(",", ":")))
# the companions: the engine, their models and pictures, then every config beside them (a new companion is a new
# config and its .glb in avatars/, nothing else)
av = os.path.join(here, "avatars")
configs = sorted(p for p in glob.glob(os.path.join(av, "*.js")) if os.path.basename(p) != "engine.js")
assets = {os.path.basename(p): b(os.path.relpath(p, here)) for p in sorted(glob.glob(os.path.join(av, "*.glb")) + glob.glob(os.path.join(av, "*.webp")))}
js = "\n".join([open(os.path.join(av, "engine.js"), encoding="utf-8").read(), "ShelfAvatars.assets = " + json.dumps(assets) + ";"] +
                [open(p, encoding="utf-8").read() for p in configs])
assert "</script" not in js.lower(), "an avatar file contains </script>, which would end the inline script early"
html = html.replace("__AVATARS__", js)
# the Ex Libris wall calendar (calendar/wallcalendar.js, an ES module the workshop page imports): its code, unexported,
# into the template's closure that hands back makeWallCalendar
wc = open(os.path.join(here, "calendar", "wallcalendar.js"), encoding="utf-8").read().replace("export const ", "const ").replace("export function ", "function ")
assert "</script" not in wc.lower() and "export " not in wc and "import " not in wc, "wallcalendar.js can't be inlined as it is"
html = html.replace("/*__WALLCAL__*/", wc + "\nreturn { makeWallCalendar, WALL_CAL, CAL_FACE };")
out = os.path.join(here, "..", "nook.html")
open(out, "w", encoding="utf-8").write(html)
print(f"{out}: {os.path.getsize(out)/1e6:.2f} MB  ({len(files)} prop files)")
