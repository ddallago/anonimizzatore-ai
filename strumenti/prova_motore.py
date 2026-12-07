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
    # Coerenza e categorie (test sul preventivo del 07/12/2026): stessa persona/azienda = stesso codice,
    # P.IVA e IBAN riconosciuti dall'etichetta, indirizzo che non va a capo, codici interi.
    doc = ("Officine Digitali Brentella S.r.l., P.IVA 04827590283, IBAN: IT48 K030 6911 8841 0000 0004 732.\n"
           "Referente: Marco Bettinardi. Il Sig. Bettinardi e la commerciale M. Bettinardi.\n"
           "Officine Digitali Brentella fornisce il server (IP 192.168.10.25, utente \"castadmin\").\n"
           "Parcheggio in Via dell'Industria.\n\n6. TEAM DI PROGETTO\nFattura n. 2025/F-0412.")
    tr = M.rileva(doc, archivio)
    pv = M.Piano(archivio, tr)
    out, _ = pv.sostituisci(doc)
    codici_persona = {t for t in __import__("re").findall(r"\[PERSONA_\d+\]", out)}
    codici_azienda = {t for t in __import__("re").findall(r"\[AZIENDA_\d+\]", out)}
    for dato in ("04827590283", "IT48", "192.168.10.25", "castadmin", "Bettinardi", "Brentella", "-0412"):
        if dato in out:
            errori.append("documento di prova: dato non nascosto: " + dato)
    if ner and len(codici_persona) != 1:
        errori.append("documento di prova: la stessa persona ha codici diversi %s" % sorted(codici_persona))
    if len(codici_azienda) != 1:
        errori.append("documento di prova: la stessa azienda ha codici diversi %s" % sorted(codici_azienda))
    if "\n6. TEAM DI PROGETTO" not in out or "[PIVA_" not in out:
        errori.append("documento di prova: struttura o tipo P.IVA sbagliati")
    if M.Ripristino(archivio).sostituisci(out)[0].count("Bettinardi") < 3:
        errori.append("documento di prova: ripristino incompleto")
    if errori:
        print("ERRORI:", "; ".join(errori))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
