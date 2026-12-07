#!/bin/bash
# Anonimizzatore AI - avvio su Mac (doppio clic)
DIR="$(cd "$(dirname "$0")" && pwd)"
APP="$DIR/app"
VENV="$HOME/.venvs/anonimizzatore-ai"
STAMP="$VENV/.installato-v131"
LOG="$HOME/Library/Logs/AnonimizzatoreAI.log"

trova_python() {
  local cand=(
    /Library/Frameworks/Python.framework/Versions/3.12/bin/python3
    /Library/Frameworks/Python.framework/Versions/3.13/bin/python3
    /Library/Frameworks/Python.framework/Versions/3.11/bin/python3
    /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.11
    "$HOME/navigator_miniconda/bin/python3" "$HOME/miniconda3/bin/python3" "$HOME/anaconda3/bin/python3"
    /opt/anaconda3/bin/python3 /opt/miniconda3/bin/python3
    /opt/homebrew/bin/python3 /usr/local/bin/python3 python3
    /Library/Frameworks/Python.framework/Versions/3.14/bin/python3 )
  local cond="import sys, tkinter; sys.exit(0 if sys.version_info[:2]>=(3,9) and tkinter.TkVersion>=8.6 else 1)"
  for p in "${cand[@]}"; do
    if command -v "$p" >/dev/null 2>&1 && "$p" -c "$cond" >/dev/null 2>&1; then echo "$p"; return 0; fi
  done
  return 1
}

if [ ! -f "$STAMP" ] || [ ! -x "$VENV/bin/python" ]; then
  echo "=============================================="
  echo " Anonimizzatore AI - prima installazione"
  echo " (solo la prima volta, 3-10 minuti)"
  echo "=============================================="
  PY="$(trova_python)"
  if [ -z "$PY" ]; then
    osascript -e 'display dialog "Per funzionare serve Python 3.12 (gratuito). Apro la pagina di download: scarica il \"macOS 64-bit universal installer\", installalo e poi rifai doppio clic su questo file." buttons {"OK"} default button 1 with title "Anonimizzatore AI"'
    open "https://www.python.org/downloads/macos/"
    exit 1
  fi
  echo "Uso Python: $PY"
  rm -rf "$VENV"
  mkdir -p "$HOME/.venvs"
  "$PY" -m venv "$VENV" || { echo "Errore creazione ambiente"; read -p "Premi Invio per chiudere"; exit 1; }
  "$VENV/bin/python" -m pip install --upgrade pip -q
  "$VENV/bin/python" -m pip install -r "$APP/requirements-mac.txt" || { echo "Errore installazione librerie"; read -p "Premi Invio per chiudere"; exit 1; }
  echo "Scarico il modello per riconoscere nomi e aziende (300 MB, facoltativo)..."
  "$VENV/bin/python" "$DIR/strumenti/scarica_modello.py"
  touch "$STAMP"
  echo "Installazione completata."
fi

echo "Avvio Anonimizzatore AI... (questa finestra si puo' chiudere)"
nohup "$VENV/bin/python" "$APP/anonimizzatore.py" >"$LOG" 2>&1 &
sleep 2
exit 0
