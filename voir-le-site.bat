@echo off
rem Double-clique ce fichier pour voir le site Devanture en local (http://localhost:8080).
rem Laisse la fenetre noire ouverte tant que tu regardes le site ; ferme-la pour arreter.
cd /d "%~dp0"
set "PY="
if exist "C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe" set "PY=C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe"
if not defined PY where py >nul 2>nul && set "PY=py"
if not defined PY (
  echo Python introuvable. Installe Python ou demande a Claude.
  pause
  exit /b 1
)
start "" cmd /c "timeout /t 2 /nobreak >nul & start http://localhost:8080/"
echo Site Devanture sur http://localhost:8080/  - ferme cette fenetre pour arreter
"%PY%" -m http.server 8080 --bind 127.0.0.1
