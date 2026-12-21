r"""À coller dans la console Python de Blender :
exec(open(r"C:\Users\vyan le bg\Documents\popsite\blender\launch.py", encoding="utf-8").read())
Lit blender/mode.txt : « <script> <mode> » (ex. « realistic preview ») ou juste « <mode> » pour cinematic.py.
Lance le script en arrière-plan et écrit blender/render.log."""
import os
import subprocess

import bpy

root = r"C:\Users\vyan le bg\Documents\popsite"
parts = open(os.path.join(root, "blender", "mode.txt"), encoding="utf-8").read().split()
script, mode = (parts[0], parts[1]) if len(parts) > 1 else ("cinematic", parts[0])
logf = open(os.path.join(root, "blender", "render-" + script + ("-" + mode if script == "realistic" else "") + ".log"), "w")
subprocess.Popen(
    [bpy.app.binary_path, "-b", "--factory-startup", "--python",
     os.path.join(root, "blender", script + ".py"), "--", mode],
    stdout=logf, stderr=subprocess.STDOUT)
print("lancé :", script, mode)
