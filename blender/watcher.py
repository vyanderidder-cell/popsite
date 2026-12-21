r"""À exécuter UNE fois dans la console Python de Blender :
exec(open(r"C:\Users\vyan le bg\Documents\popsite\blender\watcher.py", encoding="utf-8").read())
Surveille blender/queue.txt toutes les 10 s : « stop » arrête les rendus réalistes,
sinon le contenu est copié dans mode.txt puis launch.py est exécuté.
Garde aussi le PC éveillé tant que ce Blender est ouvert (comme un lecteur vidéo)."""
import ctypes
import os
import time

import bpy

_ROOT = r"C:\Users\vyan le bg\Documents\popsite"
_B = os.path.join(_ROOT, "blender")
_Q = os.path.join(_B, "queue.txt")


def _dv_log(msg):
    with open(os.path.join(_B, "queue-log.txt"), "a", encoding="utf-8") as f:
        f.write(time.strftime("%H:%M:%S ") + msg + "\n")


def _dv_tick():
    try:
        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED : empêche la mise en veille pendant les rendus
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    except Exception:  # noqa: BLE001
        pass
    try:
        if os.path.exists(_Q):
            cmd = open(_Q, encoding="utf-8").read().strip()
            os.remove(_Q)
            if cmd == "stop":
                exec(open(os.path.join(_B, "stop_render.py"), encoding="utf-8").read(), {"__name__": "__dv__"})
            elif cmd:
                with open(os.path.join(_B, "mode.txt"), "w", encoding="utf-8") as f:
                    f.write(cmd)
                exec(open(os.path.join(_B, "launch.py"), encoding="utf-8").read(), {"__name__": "__dv__"})
            _dv_log("ok " + cmd)
    except Exception as e:  # noqa: BLE001
        _dv_log("erreur " + repr(e))
    return 10.0


if not bpy.app.timers.is_registered(_dv_tick):
    bpy.app.timers.register(_dv_tick, first_interval=2.0, persistent=True)
_dv_log("watcher actif")
print("watcher actif")
