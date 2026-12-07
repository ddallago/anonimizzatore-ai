# Anonimizzatore AI

**Anonimizza i documenti prima di passarli all'intelligenza artificiale (ChatGPT, Claude, Gemini, Copilot) e rimette i dati veri nelle risposte.**
Funziona tutto sul tuo computer, Mac o Windows, senza inviare dati a nessun servizio esterno.

Word, Excel, PowerPoint, PDF (anche scansionati), immagini e testo: il file anonimizzato esce nello stesso formato dell'originale.
I nomi, le aziende, le email, gli IBAN e gli altri dati personali diventano codici come `[PERSONA_001]` o `[AZIENDA_003]`.
Quando l'AI ti restituisce un risultato, anche in un formato diverso (per esempio dai un PDF e ricevi un Excel), il programma rimette al loro posto i dati veri.

> Pseudonimizzazione locale di documenti per l'uso sicuro dell'AI generativa, pensata per il GDPR e per i dati riservati delle aziende.

## Scarica

Vai in **[Releases](https://github.com/ddallago/anonimizzatore-ai/releases)** e scarica:

| Sistema | File | Come si apre |
|---|---|---|
| Mac con chip Apple (M1, M2, M3, M4…) | `Anonimizzatore-AI-Mac.dmg` | Trascina la cartella in Documenti e sbloccala una volta col Terminale (istruzioni qui sotto). |
| Windows 10/11 a 64 bit | `Anonimizzatore-AI-Windows.zip` | Estrai lo zip e fai doppio clic su `Anonimizzatore AI.exe`. La prima volta: **Ulteriori informazioni** → **Esegui comunque**. |

### Mac: prima apertura senza il blocco di macOS

L'app non è firmata con un certificato Apple a pagamento, quindi macOS la blocca al primo avvio. Lo sblocco si fa una volta sola:

1. Apri `Anonimizzatore-AI-Mac.dmg` e trascina la cartella **Anonimizzatore AI** in **Documenti** (o dove vuoi tenerla).
2. Apri il **Terminale** (Spotlight: Cmd + spazio, scrivi *Terminale*, Invio).
3. Copia e incolla questa riga e premi Invio:
   ```
   xattr -dr com.apple.quarantine ~/Documents/"Anonimizzatore AI"
   ```
   Se hai messo la cartella da un'altra parte: scrivi `xattr -dr com.apple.quarantine ` (con lo spazio finale), trascina la cartella nella finestra del Terminale e premi Invio.
4. Ora apri **Anonimizzatore AI.app** con un normale doppio clic. Il comando non mostra niente: è normale.

Il comando toglie solo il segno "scaricato da Internet" da questa cartella. Su macOS 15 e successivi il vecchio trucco "tasto destro → Apri" non funziona più.

### Windows: prima apertura

Se compare «Windows ha protetto il PC», clicca **Ulteriori informazioni** → **Esegui comunque**. Succede solo la prima volta.

Gli avvisi compaiono perché le app non sono firmate con un certificato a pagamento. Il codice è tutto qui, puoi controllarlo.

## Come si usa

1. **Anonimizza file**: aggiungi i file (o trascinali), premi ANONIMIZZA, controlla i dati trovati e conferma. Esce `nomefile_ANON.ext`: è il file da dare all'AI.
   - Nei **PDF e nelle immagini** vedi la pagina vera e puoi selezionare col mouse le zone da trattare:
     - zona **sostituita da un codice** `[ZONA_001]`: torna com'era al ripristino;
     - zona **coperta in nero**: eliminata per sempre, l'originale non viene conservato.
   - In **Word, Excel, PowerPoint e testo** vedi il testo con i dati evidenziati; clic per togliere un dato, selezione per aggiungerne uno.
2. **Ripristina file**: dai il file che ti restituisce l'AI, anche in un altro formato. Esce `nomefile_RIPRISTINATO.ext` con i dati veri.
3. **Testo veloce**: per le chat. Incolli, anonimizzi, copi nell'AI; poi incolli la risposta e ripristini.
4. **Dizionario**: nomi di clienti, persone e progetti da nascondere sempre, e parole da non toccare mai.
5. **Mappa e storico**: tutti i codici con il valore reale e l'elenco dei file elaborati.

## Formati

| Entra | Esce |
|---|---|
| .txt .md .csv .json .xml .html | stesso formato |
| .docx .xlsx .pptx | stesso formato (formule, grafici e impaginazione restano) |
| .pdf, anche scansionati (OCR) | .pdf |
| .png .jpg .tif .bmp .webp | stessa immagine, con i dati coperti dal codice |

## Cosa riconosce

- **Con un modello di intelligenza artificiale locale** ([Rizzo-PII](https://huggingface.co/rizzoaiacademy/rizzo-pii-0.3B), addestrato sull'italiano): nomi di persona, aziende, indirizzi, targhe, documenti d'identità.
- **Con regole e controlli di validità**: email, telefoni, IBAN, codice fiscale, partita IVA, carte di pagamento.
- **Con il tuo dizionario**: tutto quello che vuoi nascondere sempre.

Un valore già visto riceve sempre lo stesso codice, in tutti i file. Città, CAP, date e importi restano visibili, perché di solito servono all'AI per lavorare.

## Dove stanno i dati

La corrispondenza tra codici e dati veri sta in un database SQLite (`anonimizzatore.db`) **nella stessa cartella dell'app**. Non esce mai dal computer.
Se sposti l'app, sposta anche il database. Se lo perdi, i file anonimizzati non si possono più ripristinare: dalla scheda "Mappa e storico" puoi farne una copia di sicurezza.

**Non condividere mai il file `anonimizzatore.db`**: contiene i dati veri.

## Limiti da sapere

- Controlla sempre l'elenco prima di confermare: il riconoscimento automatico è buono, ma non perfetto.
- Le immagini dentro Word, Excel e PowerPoint non vengono lette.
- I vecchi .doc e .xls vanno salvati prima come .docx e .xlsx.
- Nei PDF le pagine con dati sostituiti vengono riscritte con caratteri standard: testo e posizioni restano, il carattere può cambiare.
- L'app per Mac è solo per i chip Apple. Sui Mac Intel si usa la versione script.

## Versione script (per chi vuole partire dal codice)

Serve Python 3.12.

- **Mac**: doppio clic su `Avvia Anonimizzatore (Mac).command`
- **Windows**: doppio clic su `Avvia Anonimizzatore (Windows).bat`

La prima volta installa le librerie e scarica il modello (circa 300 MB): ci vogliono 3-10 minuti.
Per creare l'app da soli: `Crea app (Mac).command` e `Crea app (Windows).bat`.
Le app delle Releases sono compilate in automatico da GitHub Actions (`.github/workflows/compila.yml`).

## Versione Pro

Per le aziende che passano all'AI molti documenti è in preparazione una versione Pro: anonimizzazione e ripristino massivi, profili per reparto (HR, amministrazione, produzione), plugin per Claude Desktop che anonimizza sul computer prima di passare i dati a Claude, database cifrato, app firmate e assistenza.
Nell'app: link **★ Versione Pro** in alto a destra, oppure scrivi a info@diegodallago.it.

## Licenza

Software libero con licenza **[AGPL-3.0](LICENSE)**. Puoi usarlo, studiarlo, modificarlo e distribuirlo; se distribuisci una versione modificata, o la offri come servizio in rete, devi rendere disponibile anche il suo codice sorgente con la stessa licenza.
Le librerie e il modello usati, con le rispettive licenze, sono in [LICENZE_TERZE_PARTI.md](LICENZE_TERZE_PARTI.md).

Autore: Diego Dal Lago.

---

## English

**Anonimizzatore AI** is a free, offline desktop app (macOS and Windows) that pseudonymizes documents before you send them to an AI chatbot or LLM, and restores the original data in the AI's output.
It handles Word, Excel, PowerPoint, PDF (including scanned PDFs via OCR), images and plain text, and keeps the original file format. Personal data (names, companies, emails, phone numbers, IBANs, Italian tax codes and VAT numbers, addresses) is replaced by reversible tokens such as `[PERSONA_001]`; the mapping stays in a local SQLite database. Restoring works even on a different file format than the one you anonymized.
Detection combines a local Italian PII model (Rizzo-PII, MIT, run with ONNX Runtime), validated regular expressions and a user dictionary. You can also select areas of PDFs and images to replace with a token or to black out permanently.
The user interface is in Italian. License: AGPL-3.0.
