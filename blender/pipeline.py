"""Enchaîne plusieurs scripts Blender en arrière-plan : -- colombages:go,fetch_assets:go,realistic:preview"""
import os
import subprocess
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
steps = sys.argv[sys.argv.index("--") + 1].split(",")
for st in steps:
    script, mode = st.split(":")
    log = os.path.join(HERE, "render-" + script + ("-" + mode if script == "realistic" else "") + ".log")
    with open(log, "w") as f:
        r = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "--python",
                            os.path.join(HERE, script + ".py"), "--", mode], stdout=f, stderr=subprocess.STDOUT)
    print("[pipeline]", script, mode, "->", r.returncode, flush=True)
print("[pipeline] FIN", flush=True)
