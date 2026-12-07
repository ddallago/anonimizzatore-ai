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
- Nuovo link **★ Versione Pro** in alto a destra: mostra cosa ci sarà nella versione Pro (anonimizzazione massiva, profili per reparto, plugin per Claude Desktop, database cifrato, app firmate, assistenza) e apre una email già pronta per richiederla.

## Novità della 1.3

- Riconoscimento automatico di nomi, aziende, indirizzi, targhe e documenti con il modello locale Rizzo-PII (licenza MIT), al posto di spaCy.
- Zone nei PDF e nelle immagini: sostituite da un codice `[ZONA]` e ripristinate, oppure coperte in nero per sempre.
- Il database sta nella stessa cartella dell'app.

Licenza AGPL-3.0. Componenti di terze parti: vedi `LICENZE_TERZE_PARTI.md`.
