# -*- coding: utf-8 -*-
"""
Scarica il modello Rizzo-PII (int8, ONNX) dalla release del progetto su GitHub
e lo mette in app/modelli/rizzo-pii/.

Uso:  python strumenti/scarica_modello.py

Senza modello il programma funziona lo stesso, con dizionario e regole
(email, telefoni, IBAN, codice fiscale, partita IVA...), ma non riconosce
da solo nomi di persone e aziende.
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

BASE = "https://github.com/ddallago/anonimizzatore-ai/releases/download/modello-rizzo-pii-int8/"
FILE = ["model_int8.onnx", "tokenizer.json"]
DEST = Path(__file__).resolve().parent.parent / "app" / "modelli" / "rizzo-pii"


def scarica(nome):
    dest = DEST / nome
    if dest.exists() and dest.stat().st_size > 0:
        print("gia' presente:", nome)
        return
    tmp = dest.with_suffix(dest.suffix + ".part")
    print("scarico", nome, "...")
    with urllib.request.urlopen(BASE + nome) as r, open(tmp, "wb") as f:
        totale = int(r.headers.get("Content-Length") or 0)
        letti = 0
        while True:
            blocco = r.read(1 << 20)
            if not blocco:
                break
            f.write(blocco)
            letti += len(blocco)
            if totale:
                print("\r  %d%%" % (letti * 100 // totale), end="", flush=True)
    print()
    tmp.replace(dest)


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    try:
        for n in FILE:
            scarica(n)
    except Exception as e:
        print("Modello non scaricato (%s). Il programma funziona lo stesso, senza riconoscimento automatico dei nomi." % e)
        return 1
    print("Modello pronto in", DEST)
    return 0


if __name__ == "__main__":
    sys.exit(main())
