# A tall arched leaded window for the Home view of the Lamplit study (150 x 330), from study.py's window.
# blender -b -P window2.py -- <outdir> <samples>
src = open("study.py", encoding="utf-8").read()
head = src.split("\nK = 3\n")[0]
win = src[src.index("# ---------------------------------------------------------------- the window"):]
win = win.replace("WW, WH, R = 150, 196, 75", "WW, WH, R = 150, 330, 75\nMID = (WH - R)/2")
win = win.replace("while t < 260:", "while t < 420:")
win = win.replace("    if abs(z - (WH - R)) < 2 + m: return False\n", "    if abs(z - (WH - R)) < 2 + m: return False\n    if abs(z - MID) < 2 + m: return False\n")
win = win.replace("box(9, WW - 9, -3.2, 0, WH - R - 2, WH - R + 2, WN, 0.5)\n", "box(9, WW - 9, -3.2, 0, WH - R - 2, WH - R + 2, WN, 0.5)\nbox(9, WW - 9, -3.2, 0, MID - 2, MID + 2, WN, 0.5)\n")
win = win.replace('render("window", 0, WW, 0, WH, K)', 'render("window-tall", 0, WW, 0, WH, K)')
exec(head + "\nK = 3\n" + win)
