@echo off
REM Anonimizzatore AI - crea l'app per Windows (cartella con Anonimizzatore AI.exe)
setlocal
set "DIR=%~dp0"
set "VENV=%LOCALAPPDATA%\AnonimizzatoreAI\venv"
set "PY=%VENV%\Scripts\python.exe"
set "BUILD=%LOCALAPPDATA%\AnonimizzatoreAI\build"
set "OUT=%DIR%App Windows"

if not exist "%PY%" (
  echo Prima fai doppio clic su "Avvia Anonimizzatore (Windows).bat" per installare le librerie.
  pause & exit /b 1
)
"%PY%" -m pip install -q --upgrade pyinstaller
"%PY%" "%DIR%strumenti\scarica_modello.py"
if exist "%BUILD%" rmdir /s /q "%BUILD%"
mkdir "%BUILD%"
cd /d "%BUILD%"

set "EXTRA="
if exist "%DIR%app\modelli\rizzo-pii\model_int8.onnx" set EXTRA=--add-data "%DIR%app\modelli;modelli"

"%PY%" -m PyInstaller --noconfirm --windowed --name "Anonimizzatore AI" --icon "%DIR%app\icona.ico" --add-data "%DIR%app\icona.png;." --paths "%DIR%app" --collect-all pymupdf --collect-all tkinterdnd2 --collect-all rapidocr_onnxruntime --collect-all onnxruntime --collect-all tokenizers --hidden-import fitz %EXTRA% --distpath "%BUILD%\dist" --workpath "%BUILD%\work" --specpath "%BUILD%" "%DIR%app\anonimizzatore.py"
if errorlevel 1 (echo ERRORE nella creazione dell'app & pause & exit /b 1)

if exist "%OUT%\Anonimizzatore AI" rmdir /s /q "%OUT%\Anonimizzatore AI"
mkdir "%OUT%" 2>nul
xcopy /e /i /q "%BUILD%\dist\Anonimizzatore AI" "%OUT%\Anonimizzatore AI" >nul
copy /y "%DIR%LICENSE" "%OUT%\Anonimizzatore AI\" >nul
copy /y "%DIR%LICENZE_TERZE_PARTI.md" "%OUT%\Anonimizzatore AI\" >nul
echo.
echo FATTO: "%OUT%\Anonimizzatore AI\Anonimizzatore AI.exe"
echo Il database viene creato nella stessa cartella dell'exe.
explorer "%OUT%"
pause
