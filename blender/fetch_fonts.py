"""Télécharge les polices du site (Fraunces, Inter Tight, JetBrains Mono, licence OFL) pour les héberger
sur le site au lieu de Google Fonts (RGPD). Écrit fonts/v3/*.woff2 et css/fonts-v3.css."""
import os
import re
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = ("https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght,SOFT,WONK@0,9..144,200..800,0..100,0..1;"
       "1,9..144,200..800,0..100,0..1&family=Inter+Tight:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
css = urllib.request.urlopen(urllib.request.Request(URL, headers=UA), timeout=60).read().decode("utf-8")
out = os.path.join(ROOT, "fonts", "v3")
os.makedirs(out, exist_ok=True)
n = 0


def grab(m):
    global n
    url = m.group(1)
    name = re.sub(r"[^a-zA-Z0-9._-]", "_", url.split("/s/")[-1])[-80:]
    p = os.path.join(out, name)
    if not os.path.exists(p):
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r, open(p, "wb") as f:
            f.write(r.read())
    n += 1
    return "url(../fonts/v3/" + name + ")"


css = re.sub(r"url\((https://fonts\.gstatic\.com/[^)]+)\)", grab, css)
with open(os.path.join(ROOT, "css", "fonts-v3.css"), "w", encoding="utf-8") as f:
    f.write("/* Polices auto-hébergées (SIL Open Font License) : Fraunces, Inter Tight, JetBrains Mono */\n" + css)
print("[fonts] fichiers", n, flush=True)
print("[fonts] FIN", flush=True)
