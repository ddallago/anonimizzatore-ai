# -*- coding: utf-8 -*-
"""Prova veloce del motore: anonimizza e ripristina un testo con dati inventati."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import motore as M  # noqa: E402

TESTO = ("Spett.le Conceria Valle Verde S.r.l., alla c.a. di Marco Bianchi, "
         "email marco.bianchi@esempio.it, IBAN IT60X0542811101000000123456, P.IVA 01234567897.")


def main():
    archivio = M.Archivio(os.path.join(tempfile.mkdtemp(), "prova.db"))
    ner = M.ner_disponibile()
    trovati = M.rileva(TESTO, archivio)
    piano = M.Piano(archivio, trovati)
    anon, n = piano.sostituisci(TESTO)
    rip, _ = M.Ripristino(archivio).sostituisci(anon)
    print("Riconoscimento nomi:", ner)
    print("Anonimizzato:", anon)
    errori = []
    if rip != TESTO:
        errori.append("il ripristino non restituisce il testo originale")
    for dato in ("marco.bianchi@esempio.it", "IT60X0542811101000000123456", "01234567897"):
        if dato in anon:
            errori.append("dato non nascosto: " + dato)
    if ner and "Marco Bianchi" in anon:
        errori.append("nome non riconosciuto dal modello")
    # Controllo di qualita' del modello: con onnxruntime 1.30 e successivi questa frase
    # veniva riconosciuta male (solo "Conti", matricola spezzata). Versione fissata: 1.29.0.
    if ner:
        frase = "Laura Conti (matricola A-00731), nata il 14/03/1988. RAL: 34.500 €. Diagnosi: lombalgia acuta"
        trovati2 = M.rileva(frase, archivio)
        valori = {r["valore"] for r in trovati2.values()}
        if "Laura Conti" not in valori:
            errori.append("riconoscimento peggiorato (controllare la versione di onnxruntime): %s" % sorted(valori))
    if errori:
        print("ERRORI:", "; ".join(errori))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
