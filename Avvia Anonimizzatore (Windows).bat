@echo off
REM Anonimizzatore AI - avvio su Windows (doppio clic)
setlocal
set "DIR=%~dp0"
set "VENV=%LOCALAPPDATA%\AnonimizzatoreAI\venv"
set "STAMP=%VENV%\installato-v131.txt"

if exist "%STAMP%" if exist "%VENV%\Scripts\pythonw.exe" goto avvia

echo ==============================================
echo  Anonimizzatore AI - prima installazione
echo  (solo la prima volta, 3-10 minuti)
echo ==============================================
set "PY="
for %%V in (3.12 3.13 3.11 3) do (
  if not defined PY (
    py -%%V -c "import tkinter" >nul 2>nul && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import tkinter" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo.
  echo Serve Python 3.12 gratuito. Si apre la pagina di download:
  echo installalo spuntando "Add python.exe to PATH" e poi rifai doppio clic su questo file.
  start "" "https://www.python.org/downloads/windows/"
  pause
  exit /b 1
)
echo Uso Python: %PY%
if exist "%VENV%" rmdir /s /q "%VENV%"
%PY% -m venv "%VENV%" || (echo Errore creazione ambiente & pause & exit /b 1)
"%VENV%\Scripts\python.exe" -m pip install --upgrade pip -q
"%VENV%\Scripts\python.exe" -m pip install -r "%DIR%app\requirements-win.txt" || (echo Errore installazione librerie & pause & exit /b 1)
echo Scarico il modello per riconoscere nomi e aziende (300 MB, facoltativo)...
"%VENV%\Scripts\python.exe" "%DIR%strumenti\scarica_modello.py"
echo ok > "%STAMP%"
echo Installazione completata.

:avvia
start "" "%VENV%\Scripts\pythonw.exe" "%DIR%app\anonimizzatore.py"
exit /b 0
