#!/bin/bash
# Anonimizzatore AI - crea l'app per Mac (Anonimizzatore AI.app + .dmg)
DIR="$(cd "$(dirname "$0")" && pwd)"
VENV="$HOME/.venvs/anonimizzatore-ai"
BUILD="$HOME/.anonimizzatore-build"
OUT="$DIR/App Mac"
NOME="Anonimizzatore AI"
PY="$VENV/bin/python"

echo "=============================================="
echo " Creazione app $NOME (5-10 minuti)"
echo "=============================================="
if [ ! -x "$PY" ]; then
  echo "Prima fai doppio clic su 'Avvia Anonimizzatore (Mac).command' (installa le librerie)."
  read -p "Premi Invio per chiudere"; exit 1
fi
"$PY" -m pip install -q --upgrade pyinstaller || { echo "Errore installazione PyInstaller"; read -p "Invio"; exit 1; }
"$PY" "$DIR/strumenti/scarica_modello.py"

rm -rf "$BUILD"; mkdir -p "$BUILD"; cd "$BUILD"

EXTRA=()
if [ -f "$DIR/app/modelli/rizzo-pii/model_int8.onnx" ]; then
  echo "Includo il riconoscimento automatico di nomi e aziende (Rizzo-PII)"
  EXTRA+=(--add-data "$DIR/app/modelli:modelli")
fi

"$PY" -m PyInstaller --noconfirm --windowed --name "$NOME" \
  --osx-bundle-identifier it.diegodallago.anonimizzatoreai \
  --icon "$DIR/app/icona.icns" --add-data "$DIR/app/icona.png:." \
  --paths "$DIR/app" \
  --collect-all pymupdf --collect-all tkinterdnd2 --collect-all ocrmac \
  --collect-all onnxruntime --collect-all tokenizers \
  --hidden-import fitz --hidden-import Vision --hidden-import Quartz --hidden-import Foundation --hidden-import objc \
  "${EXTRA[@]}" \
  --distpath "$BUILD/dist" --workpath "$BUILD/work" --specpath "$BUILD" \
  "$DIR/app/anonimizzatore.py" || { echo "ERRORE nella creazione dell'app"; read -p "Invio"; exit 1; }

echo "Copio l'app nella cartella 'App Mac'..."
osascript -e 'tell application "Anonimizzatore AI" to quit' >/dev/null 2>&1; sleep 2
mkdir -p "$OUT"
rm -rf "$OUT/$NOME.app"
ditto "$BUILD/dist/$NOME.app" "$OUT/$NOME.app"

echo "Creo il file di installazione .dmg..."
STAGE="$BUILD/dmg/$NOME"
mkdir -p "$STAGE"
ditto "$BUILD/dist/$NOME.app" "$STAGE/$NOME.app"
cp "$DIR/LICENSE" "$DIR/LICENZE_TERZE_PARTI.md" "$STAGE/" 2>/dev/null
cat > "$STAGE/LEGGIMI.txt" <<'TXT'
Anonimizzatore AI

1. Trascina la cartella "Anonimizzatore AI" in Documenti.
2. Prima apertura (una volta sola): apri il Terminale, incolla questa riga e premi Invio:
   xattr -dr com.apple.quarantine ~/Documents/"Anonimizzatore AI"
3. Apri l'app con doppio clic.
Il database (anonimizzatore.db) viene creato nella stessa cartella dell'app:
se sposti la cartella, sposta anche il database insieme all'app.
Software libero, licenza AGPL-3.0: https://github.com/ddallago/anonimizzatore-ai
TXT
rm -f "$BUILD/$NOME.dmg" "$OUT/$NOME.dmg"
for i in 1 2 3 4 5; do
  hdiutil create -volname "$NOME" -srcfolder "$BUILD/dmg" -ov -format UDZO "$BUILD/$NOME.dmg" >/dev/null 2>&1 && break
  sleep 4
done
if [ -f "$BUILD/$NOME.dmg" ]; then cp "$BUILD/$NOME.dmg" "$OUT/$NOME.dmg"; else echo "ATTENZIONE: .dmg non creato (l'app e' comunque pronta)"; fi

echo ""
echo "FATTO: $OUT/$NOME.app"
echo "       $OUT/$NOME.dmg"
open "$OUT"
