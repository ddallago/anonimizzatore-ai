## Scarica

- **Mac con chip Apple (M1, M2, M3, M4…)**: `Anonimizzatore-AI-Mac.dmg`
  1. Apri il .dmg e trascina la cartella **Anonimizzatore AI** in **Documenti**.
  2. Sblocca l'app una volta sola: apri il **Terminale**, incolla questa riga e premi Invio:
     ```
     xattr -dr com.apple.quarantine ~/Documents/"Anonimizzatore AI"
     ```
  3. Apri **Anonimizzatore AI.app** con doppio clic.

  Serve perché l'app non è firmata da Apple; su macOS 15 e successivi "tasto destro → Apri" non funziona più.
- **Windows 10/11 a 64 bit**: `Anonimizzatore-AI-Windows.zip`
  Estrai lo zip e fai doppio clic su `Anonimizzatore AI.exe`. La prima volta: **Ulteriori informazioni** → **Esegui comunque**.

Il database con i dati veri (`anonimizzatore.db`) viene creato accanto all'app e non esce mai dal computer. Non condividerlo.

## Novità della 1.3.1

- Nuova icona: una figura anonima con la fascia arancione del codice sugli occhi.
- Riconoscimento di nomi e codici più affidabile: fissata la versione di onnxruntime (1.29.0). Con le versioni successive il modello sbagliava su alcune frasi, per esempio trovava solo il cognome. Chi usa la versione script reinstalla le librerie da solo al primo avvio.
- Stessa persona o azienda = stesso codice: "Marco Bettinardi", "Sig. Bettinardi" e "M. Bettinardi" diventano tutti `[PERSONA_002]`; un'azienda con e senza S.r.l./S.p.A. ha un solo codice. Le varianti vengono ricordate anche per i file successivi.
- Riconosciuti dall'etichetta anche quando il numero non supera i controlli: P.IVA, IBAN, BIC, codice SDI.
- Nuovi dati nascosti: siti web, indirizzi IP, nomi utente e password, data e luogo di nascita.
- Aziende riconosciute dalla parola iniziale (Calzaturificio, Conceria, Atelier, Banca, Studio…).
- Meno errori di categoria: niente più targhe inventate (es. "AS/400") o siti scambiati per email; i codici non vengono più tagliati a metà.
- Testo: un indirizzo non si "mangia" più la riga successiva (prima un titolo come "6. TEAM DI PROGETTO" finiva attaccato alla riga sopra).
- Nuovo link **★ Versione Pro** in alto a destra: mostra cosa ci sarà nella versione Pro (anonimizzazione massiva, profili per reparto, plugin per Claude Desktop, database cifrato, app firmate, assistenza) e apre una email già pronta per richiederla.

## Novità della 1.3

- Riconoscimento automatico di nomi, aziende, indirizzi, targhe e documenti con il modello locale Rizzo-PII (licenza MIT), al posto di spaCy.
- Zone nei PDF e nelle immagini: sostituite da un codice `[ZONA]` e ripristinate, oppure coperte in nero per sempre.
- Il database sta nella stessa cartella dell'app.

Licenza AGPL-3.0. Componenti di terze parti: vedi `LICENZE_TERZE_PARTI.md`.
