r"""À exécuter dans la console Blender : arrête les rendus réalistes lancés en arrière-plan.
exec(open(r"C:\Users\vyan le bg\Documents\popsite\blender\stop_render.py", encoding="utf-8").read())"""
import subprocess

ps = ("Get-CimInstance Win32_Process -Filter \"Name='blender.exe'\" | "
      "Where-Object { $_.CommandLine -like '*realistic.py*' } | "
      "ForEach-Object { Stop-Process -Id $_.ProcessId -Force; $_.ProcessId }")
r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
print("rendus arrêtés :", r.stdout.split(), r.stderr[:200])
