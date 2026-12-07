# -*- coding: utf-8 -*-
"""
Anonimizzatore AI - motore.
Anonimizza file (testo, Word, Excel, PowerPoint, PDF, immagini) sostituendo i dati
sensibili con codici tipo [PERSONA_001]. La mappatura codice <-> valore e' salvata in
SQLite ed e' unica per tutti i file: il ripristino funziona su qualunque file che
contenga i codici, anche di formato diverso dall'originale (es. PDF -> AI -> Excel).
"""
import os
import re
import io
import sys
import json
import shutil
import sqlite3
import zipfile
import hashlib
import datetime
import unicodedata
from pathlib import Path

APP_NOME = "Anonimizzatore AI"
VERSIONE = "1.3.1"

# ---- versione Pro: richiesta via email (la versione gratuita resta completa per un file alla volta)
EMAIL_PRO = "info@diegodallago.it"
PRO_CARATTERISTICHE = [
    ("Anonimizzazione e ripristino massivi", "cartelle intere e lotti di file in un colpo solo, con il resoconto di cosa è stato trovato"),
    ("Profili per reparto", "per HR, amministrazione e produzione decidi quali dati nascondere, compresi quelli aziendali come stipendi, codici articolo, ricette e prezzi"),
    ("Plugin per Claude Desktop", "anonimizza sul tuo computer e passa a Claude solo la versione anonimizzata; il ripristino resta in locale"),
    ("Database cifrato con password", "la mappa dei dati veri è protetta anche se il computer o la cartella finiscono in mani sbagliate"),
    ("App firmate", "installazione su Mac e Windows senza avvisi di sicurezza"),
    ("Assistenza", "installazione, configurazione dei profili e supporto per la tua azienda"),
]


def mailto_pro():
    """Link mailto per chiedere la versione Pro, con oggetto e testo gia' compilati."""
    import platform
    from urllib.parse import quote
    righe = ["Buongiorno,", "",
             "vorrei ricevere informazioni sulla versione Pro di %s." % APP_NOME, "",
             "Mi interessano in particolare:"]
    righe += ["- %s: %s" % (t, d) for t, d in PRO_CARATTERISTICHE]
    righe += ["", "Azienda:", "Nome e ruolo:", "Telefono:", "Quante persone la userebbero:", "",
              "(Versione in uso: %s %s, %s)" % (APP_NOME, VERSIONE, platform.system() or "sistema sconosciuto")]
    oggetto = "Richiesta versione Pro - %s" % APP_NOME
    return "mailto:%s?subject=%s&body=%s" % (EMAIL_PRO, quote(oggetto), quote("\r\n".join(righe)))

TIPI = ["PERSONA", "AZIENDA", "EMAIL", "TELEFONO", "IBAN", "CF", "PIVA",
        "CARTA", "INDIRIZZO", "LUOGO", "TARGA", "DOCUMENTO", "ALTRO", "ZONA",
        "SITO", "ACCESSO", "DATA_NASCITA", "LUOGO_NASCITA"]
TIPI_DATI = [t for t in TIPI if t != "ZONA"]   # ZONA = area di pagina sostituita da un codice

EST_TESTO = {".txt", ".md", ".csv", ".tsv", ".json", ".xml", ".html", ".htm",
             ".log", ".yaml", ".yml"}
EST_OFFICE = {".docx", ".docm", ".xlsx", ".xlsm", ".pptx", ".pptm"}
EST_PDF = {".pdf"}
EST_IMG = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
EST_TUTTE = EST_TESTO | EST_OFFICE | EST_PDF | EST_IMG


# ---------------------------------------------------------------- percorsi / config
def cartella_dati():
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", str(Path.home())))
    else:
        base = Path.home() / ".local" / "share"
    d = base / "AnonimizzatoreAI"
    d.mkdir(parents=True, exist_ok=True)
    return d


FILE_CONFIG = cartella_dati() / "config.json"


def leggi_config():
    try:
        return json.loads(FILE_CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def salva_config(cfg):
    FILE_CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def cartella_programma():
    """Cartella in cui sta il programma: accanto all'app (.app / .exe) o alla cartella dello script."""
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        if sys.platform == "darwin":
            for p in exe.parents:
                if p.suffix == ".app":
                    return p.parent
        return exe.parent
    return Path(__file__).resolve().parent.parent


def _scrivibile(cartella):
    try:
        prova = Path(cartella) / ".prova_scrittura"
        prova.write_text("ok")
        prova.unlink()
        return True
    except Exception:
        return False


def percorso_db():
    cfg = leggi_config()
    p = cfg.get("db")
    if p:
        return Path(p)
    cart = cartella_programma()
    if not _scrivibile(cart):          # es. app avviata da un disco in sola lettura
        return cartella_dati() / "anonimizzatore.db"
    nuovo = cart / "anonimizzatore.db"
    vecchio = cartella_dati() / "anonimizzatore.db"
    if not nuovo.exists() and vecchio.exists():
        try:
            shutil.copyfile(vecchio, nuovo)   # porta con se' i dati della versione precedente
        except Exception:
            pass
    return nuovo


def ora():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blocco in iter(lambda: f.read(1 << 20), b""):
            h.update(blocco)
    return h.hexdigest()


# ---------------------------------------------------------------- normalizzazione
def norm(s):
    s = unicodedata.normalize("NFKC", s or "")
    return re.sub(r"\s+", " ", s).strip()


def chiave(s):
    """Chiave di confronto: senza spazi/separatori, minuscolo."""
    s = unicodedata.normalize("NFKC", s or "")
    return re.sub(r"[\s\-./]", "", s).casefold()


def regex_termini(termini):
    """Regex che trova una lista di termini (spazi flessibili, maiuscole indifferenti)."""
    termini = sorted({norm(t) for t in termini if norm(t)}, key=len, reverse=True)
    if not termini:
        return None
    parti = []
    for t in termini:
        p = r"\s+".join(re.escape(x) for x in t.split(" "))
        parti.append(p)
    return re.compile(r"(?<![\w@])(?:" + "|".join(parti) + r")(?![\w@])", re.IGNORECASE)


# token: [PERSONA_001]  (tollera assenza di parentesi, minuscole, trattino)
TOKEN_RE = re.compile(
    r"\[?\s*\b(" + "|".join(TIPI) + r")[_\-](\d{1,6})\b\s*\]?", re.IGNORECASE)


def fai_token(tipo, numero):
    return "[%s_%03d]" % (tipo, numero)


# ---------------------------------------------------------------- database
class Archivio:
    def __init__(self, path=None):
        self.path = Path(path) if path else percorso_db()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(str(self.path), check_same_thread=False)
        self.con.execute("PRAGMA foreign_keys=ON")
        self._schema()

    def _schema(self):
        c = self.con
        c.executescript("""
        CREATE TABLE IF NOT EXISTS entita(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo TEXT NOT NULL,
            numero INTEGER NOT NULL,
            token TEXT NOT NULL UNIQUE,
            valore TEXT NOT NULL,
            chiave TEXT NOT NULL UNIQUE,
            creato TEXT);
        CREATE TABLE IF NOT EXISTS documenti(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            operazione TEXT NOT NULL,
            file_origine TEXT, file_risultato TEXT, formato TEXT,
            sha256_origine TEXT, sha256_risultato TEXT,
            n_sostituzioni INTEGER, data TEXT, note TEXT);
        CREATE TABLE IF NOT EXISTS documenti_entita(
            doc_id INTEGER REFERENCES documenti(id) ON DELETE CASCADE,
            entita_id INTEGER REFERENCES entita(id) ON DELETE CASCADE,
            occorrenze INTEGER, PRIMARY KEY(doc_id, entita_id));
        CREATE TABLE IF NOT EXISTS dizionario(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            termine TEXT NOT NULL, tipo TEXT NOT NULL, chiave TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS esclusioni(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            termine TEXT NOT NULL, chiave TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS zone_grafiche(
            entita_id INTEGER PRIMARY KEY REFERENCES entita(id) ON DELETE CASCADE,
            doc_origine TEXT, pagina INTEGER,
            x0 REAL, y0 REAL, x1 REAL, y1 REAL, unita TEXT, png BLOB);
        CREATE TABLE IF NOT EXISTS alias(
            chiave TEXT PRIMARY KEY, forma TEXT NOT NULL,
            entita_id INTEGER REFERENCES entita(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS regioni_immagine(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id INTEGER REFERENCES documenti(id) ON DELETE CASCADE,
            pagina INTEGER, x0 INTEGER, y0 INTEGER, x1 INTEGER, y1 INTEGER,
            png BLOB, entita_id INTEGER);
        """)
        c.commit()

    # --- entita
    def entita_per_chiave(self, k):
        r = self.con.execute("SELECT id,tipo,token,valore FROM entita WHERE chiave=?", (k,)).fetchone()
        if r is None:
            r = self.con.execute("SELECT e.id,e.tipo,e.token,e.valore FROM alias a JOIN entita e "
                                 "ON e.id = a.entita_id WHERE a.chiave=?", (k,)).fetchone()
        return r

    def aggiungi_alias(self, eid, forma):
        """Variante dello stesso dato (es. 'Bettinardi' per 'Marco Bettinardi'): stesso codice anche nei file dopo."""
        k = chiave(forma)
        if not k or self.con.execute("SELECT 1 FROM entita WHERE chiave=?", (k,)).fetchone():
            return
        self.con.execute("INSERT OR IGNORE INTO alias(chiave, forma, entita_id) VALUES(?,?,?)", (k, norm(forma), eid))
        self.con.commit()

    def alias_noti(self):
        """(forma, tipo) delle varianti salvate."""
        return self.con.execute("SELECT a.forma, e.tipo FROM alias a JOIN entita e ON e.id = a.entita_id").fetchall()

    def ottieni_o_crea(self, tipo, valore):
        valore = norm(valore)
        k = chiave(valore)
        r = self.entita_per_chiave(k)
        if r:
            return r
        n = self.con.execute("SELECT COALESCE(MAX(numero),0)+1 FROM entita WHERE tipo=?", (tipo,)).fetchone()[0]
        tok = fai_token(tipo, n)
        cur = self.con.execute(
            "INSERT INTO entita(tipo,numero,token,valore,chiave,creato) VALUES(?,?,?,?,?,?)",
            (tipo, n, tok, valore, k, ora()))
        self.con.commit()
        return (cur.lastrowid, tipo, tok, valore)

    def crea_zona(self, valore, png, rect, pagina, unita, origine):
        """Zona grafica con codice [ZONA_nnn]: salva il ritaglio originale per il ripristino."""
        import uuid
        n = self.con.execute("SELECT COALESCE(MAX(numero),0)+1 FROM entita WHERE tipo='ZONA'").fetchone()[0]
        tok = fai_token("ZONA", n)
        valore = norm(valore) or "(zona grafica %d)" % n
        cur = self.con.execute(
            "INSERT INTO entita(tipo,numero,token,valore,chiave,creato) VALUES('ZONA',?,?,?,?,?)",
            (n, tok, valore, "zona:" + uuid.uuid4().hex, ora()))
        eid = cur.lastrowid
        self.con.execute(
            "INSERT INTO zone_grafiche(entita_id,doc_origine,pagina,x0,y0,x1,y1,unita,png) VALUES(?,?,?,?,?,?,?,?,?)",
            (eid, str(origine), pagina, rect[0], rect[1], rect[2], rect[3], unita, png))
        self.con.commit()
        return eid, tok

    def zona_grafica(self, numero):
        """(png, (x0,y0,x1,y1), pagina, unita) della zona [ZONA_numero], o None."""
        r = self.con.execute(
            "SELECT z.png, z.x0, z.y0, z.x1, z.y1, z.pagina, z.unita FROM zone_grafiche z "
            "JOIN entita e ON e.id = z.entita_id WHERE e.tipo='ZONA' AND e.numero=?", (int(numero),)).fetchone()
        if not r:
            return None
        return r[0], (r[1], r[2], r[3], r[4]), r[5], r[6]

    def valore_da_token(self, tipo, numero):
        r = self.con.execute("SELECT valore FROM entita WHERE tipo=? AND numero=?",
                             (tipo.upper(), int(numero))).fetchone()
        return r[0] if r else None

    def tutte_entita(self, filtro=""):
        q = "SELECT id,token,tipo,valore,creato FROM entita"
        if filtro:
            f = "%" + filtro + "%"
            return self.con.execute(q + " WHERE token LIKE ? OR valore LIKE ? ORDER BY tipo,numero",
                                    (f, f)).fetchall()
        return self.con.execute(q + " ORDER BY tipo,numero").fetchall()

    def elimina_entita(self, eid):
        self.con.execute("DELETE FROM entita WHERE id=?", (eid,))
        self.con.commit()

    # --- dizionario / esclusioni
    def dizionario(self):
        return self.con.execute("SELECT id,termine,tipo FROM dizionario ORDER BY tipo,termine").fetchall()

    def aggiungi_dizionario(self, termine, tipo):
        termine = norm(termine)
        if not termine:
            return
        self.con.execute("INSERT OR REPLACE INTO dizionario(termine,tipo,chiave) VALUES(?,?,?)",
                         (termine, tipo, chiave(termine)))
        self.con.execute("DELETE FROM esclusioni WHERE chiave=?", (chiave(termine),))
        self.con.commit()

    def rimuovi_dizionario(self, did):
        self.con.execute("DELETE FROM dizionario WHERE id=?", (did,))
        self.con.commit()

    def esclusioni(self):
        return self.con.execute("SELECT id,termine FROM esclusioni ORDER BY termine").fetchall()

    def chiavi_escluse(self):
        return {r[0] for r in self.con.execute("SELECT chiave FROM esclusioni")}

    def aggiungi_esclusione(self, termine):
        termine = norm(termine)
        if not termine:
            return
        self.con.execute("INSERT OR IGNORE INTO esclusioni(termine,chiave) VALUES(?,?)",
                         (termine, chiave(termine)))
        self.con.execute("DELETE FROM dizionario WHERE chiave=?", (chiave(termine),))
        self.con.commit()

    def rimuovi_esclusione(self, eid):
        self.con.execute("DELETE FROM esclusioni WHERE id=?", (eid,))
        self.con.commit()

    # --- documenti
    def registra_documento(self, operazione, origine, risultato, formato, n, conteggi=None, note=""):
        cur = self.con.execute(
            "INSERT INTO documenti(operazione,file_origine,file_risultato,formato,sha256_origine,"
            "sha256_risultato,n_sostituzioni,data,note) VALUES(?,?,?,?,?,?,?,?,?)",
            (operazione, str(origine), str(risultato), formato,
             sha256_file(origine) if os.path.exists(origine) else None,
             sha256_file(risultato) if os.path.exists(risultato) else None,
             n, ora(), note))
        did = cur.lastrowid
        for eid, occ in (conteggi or {}).items():
            self.con.execute("INSERT OR REPLACE INTO documenti_entita VALUES(?,?,?)", (did, eid, occ))
        self.con.commit()
        return did

    def documenti(self):
        return self.con.execute(
            "SELECT id,data,operazione,file_origine,file_risultato,n_sostituzioni FROM documenti "
            "ORDER BY id DESC").fetchall()

    def documento_da_hash(self, h):
        r = self.con.execute(
            "SELECT id FROM documenti WHERE operazione='anonimizza' AND sha256_risultato=? "
            "ORDER BY id DESC", (h,)).fetchone()
        return r[0] if r else None

    def salva_regione(self, doc_id, pagina, box, png, entita_id):
        self.con.execute(
            "INSERT INTO regioni_immagine(doc_id,pagina,x0,y0,x1,y1,png,entita_id) VALUES(?,?,?,?,?,?,?,?)",
            (doc_id, pagina, int(box[0]), int(box[1]), int(box[2]), int(box[3]), png, entita_id))

    def regioni(self, doc_id):
        return self.con.execute(
            "SELECT pagina,x0,y0,x1,y1,png FROM regioni_immagine WHERE doc_id=?", (doc_id,)).fetchall()

    def commit(self):
        self.con.commit()


# ---------------------------------------------------------------- rilevamento
def _piva_ok(s):
    if not re.fullmatch(r"\d{11}", s) or s == "0" * 11:
        return False
    tot = 0
    for i, ch in enumerate(s[:10]):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        tot += d
    return (10 - tot % 10) % 10 == int(s[10])


def _luhn_ok(s):
    tot, alt = 0, False
    for ch in reversed(s):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        tot += d
        alt = not alt
    return tot % 10 == 0


def _iban_ok(s):
    s = s.replace(" ", "").upper()
    if not (15 <= len(s) <= 34) or not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]+", s):
        return False
    r = s[4:] + s[:4]
    num = "".join(str(int(c, 36)) for c in r)
    return int(num) % 97 == 1


RE_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
RE_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{1,4}){3,8}\b")
_OM = "[0-9LMNPQRSTUV]"
RE_CF = re.compile(r"\b[A-Z]{6}" + _OM + r"{2}[ABCDEHLMPRST]" + _OM + r"{2}[A-Z]" + _OM + r"{3}[A-Z]\b", re.I)
RE_PIVA = re.compile(r"(?<![\w])(?:IT\s?)?(\d{11})(?![\w])", re.I)
RE_TEL = re.compile(
    r"(?<![\w+])(?:(?:\+|00)39[\s.\-]?)?(?:3\d{2}|0\d{1,4})[\s.\-/]?\d{2,4}(?:[\s.\-]?\d{2,4}){0,2}(?![\w])")
RE_TEL_INT = re.compile(r"(?<![\w])\+\d{1,3}[\s.\-]?\(?\d{1,4}\)?(?:[\s.\-]?\d{2,4}){2,4}(?![\w])")
RE_CARTA = re.compile(r"(?<![\w])(?:\d[ \-]?){12,18}\d(?![\w])")
_MAI = "A-ZÀ-ÖØ-Þ"
_MIN = "a-zà-öø-ÿ"
RE_INDIRIZZO = re.compile(
    r"(?<![\w])(?i:via|viale|v\.le|piazza|p\.zza|piazzale|corso|c\.so|largo|vicolo|strada|"
    r"contr[aà]'?|contrada|localit[aà]|loc\.|borgo|lungo\w+|stradella|galleria)[ \t]+"
    r"(?:[" + _MAI + r"0-9][\w'’]*\.?[ \t]+|(?:d[ei]|del|della|dei|degli|delle|dell'|di|da|san|santa|s\.)[ \t]*){0,6}"
    r"[" + _MAI + r"0-9][\w'’]*[ \t]*,?[ \t]*(?:n\.?[ \t]*)?\d{1,4}\s?[A-Za-z]?(?:/[A-Za-z0-9]{1,3})?(?![\w])")
SUFFISSI_AZ = (r"S\.?\s?r\.?\s?l\.?(?:\s?s\.?)?|S\.?\s?p\.?\s?A\.?|S\.?\s?n\.?\s?c\.?|S\.?\s?a\.?\s?s\.?|"
               r"S\.?\s?s\.?|S\.?\s?a\.?\s?p\.?\s?a\.?|Soc\.?\s?Coop\.?(?:\s?a\s?r\.?\s?l\.?)?|"
               r"s\.?c\.?a\.?r\.?l\.?|Ltd\.?|LLC|GmbH|Inc\.?|S\.?A\.?|AG|SE|BV|NV|Sagl")
RE_AZIENDA = re.compile(
    r"((?:[" + _MAI + r"0-9&][\w&'’.\-]*[ \t]+){0,4}[" + _MAI + r"0-9&][\w&'’.\-]*)\s*,?\s+(?:" + SUFFISSI_AZ + r")(?![\w])")
RE_PERSONA_TITOLO = re.compile(
    r"(?<![\w])(?:Sig\.(?:ra|na)?|Signor[ae]?|Dott\.(?:ssa)?|Dr\.(?:ssa)?|Ing\.|Avv\.|Arch\.|Geom\.|"
    r"Rag\.|Prof\.(?:ssa)?|Egr\.(?:\s?(?:Sig\.|Dott\.|Ing\.|Avv\.))?|Gent\.(?:mo|ma|\.?\s?(?:Sig\.(?:ra)?|Dott\.(?:ssa)?))?|"
    r"Mr\.|Mrs\.|Ms\.|sottoscritt[oa]|nato\s+a\s+\S+\s+il\s+\S+|nata\s+a\s+\S+\s+il\s+\S+)\s+"
    r"([" + _MAI + r"][" + _MIN + r"'’\-]+(?:[ \t]+(?:[" + _MAI + r"][" + _MIN + r"'’\-]+|De|Di|Da|Del|Dal|Della|Dalla|Lo|La|Van|Von)){0,3})")
RE_ETICHETTA_PERSONA = re.compile(
    r"(?i:nome\s+e\s+cognome|cognome\s+e\s+nome|nominativo|referente|intestatario|"
    r"titolare|legale\s+rappresentante|firmato|attn\.?|alla\s+c\.a\.?|c\.a\.)\s*[:\-]?\s*"
    r"([" + _MAI + r"][" + _MIN + r"'’\-]+(?:[ \t]+[" + _MAI + r"][" + _MIN + r"'’\-]+){1,3})")

# --- dati riconosciuti dall'etichetta che li precede (anche se il numero non supera il controllo)
RE_PIVA_ETICHETTA = re.compile(
    r"(?i:partita\s+iva|p\.?\s?iva|c\.?\s?f\.?\s+e\s+p\.?\s?iva|p\.?\s?iva\s+e\s+c\.?\s?f\.?|cod(?:ice)?\.?\s+fiscale|c\.?\s?f\.?)"
    r"\s*[:.]?\s*((?:IT\s?)?\d{11})(?!\d)")
RE_IBAN_ETICHETTA = re.compile(r"(?i:iban)\s*[:.]?\s*([A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{1,4}){3,8})(?![A-Z0-9])")
RE_BIC = re.compile(r"(?i:bic|swift)(?:\s*/\s*(?i:swift))?\s*[:.]?\s*([A-Z]{6}[A-Z0-9]{2,5})(?![A-Za-z0-9])")
RE_SDI = re.compile(r"(?i:codice\s+sdi|codice\s+destinatario|cod\.?\s+sdi|sdi)\s*[:.]?\s*([A-Z0-9]{7})(?![A-Za-z0-9])")
RE_SITO = re.compile(r"(?<![\w@.])(?:https?://)?(?:www\.)[\w\-]+(?:\.[\w\-]+)*\.[a-z]{2,}(?:/[\w\-./?=&%#]*)?", re.I)
RE_IP = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
RE_ACCESSO = re.compile(
    r"(?i:utente(?:\s+(?:amministratore|admin|di\s+accesso))?|username|user\s?name|user|login|password|pwd|passcode|pin)"
    r"(?:\s*[:=]\s*[\"“'«]?|\s+[\"“'«])([^\s\"”'»,;]{2,60})")
_DATA_NASC = r"(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{1,2}\s+(?i:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s+\d{4})"
RE_NASCITA_DATA = re.compile(
    r"(?i:nat[oa](?:\s+a\s+[^,\n]{1,40}?(?:\s+\([A-Z]{2}\))?)?\s+(?:il\s+)?|data\s+di\s+nascita\s*[:\-]?\s*|nascita\s*[:\-]\s*)"
    + _DATA_NASC)
RE_NASCITA_LUOGO = re.compile(
    r"(?i:nat[oa]\s+a\s+|luogo\s+di\s+nascita\s*[:\-]?\s*)([" + _MAI + r"][\w'’\-]+(?:[ \t]+(?:[" + _MAI
    + r"][\w'’\-]+|di|del|sul|sull'|in))*)(?:\s+\([A-Z]{2}\))?(?=\s+(?i:il)\s|\s*[,;.\n]|\s+\()")
# aziende riconoscibili dalla parola iniziale (anche senza S.r.l.)
PAROLE_AZIENDA = (r"Calzaturificio|Conceria|Pellami|Pelletterie|Maison|Atelier|Officine|Officina|Studio|Banca|"
                  r"Gruppo|Industria|Industrie|Tessitura|Maglificio|Lanificio|Cantina|Cantine|Azienda|Ditta|"
                  r"Fonderia|Tipografia|Farmacia|Laboratorio|Consorzio|Cooperativa|Fondazione|Associazione|"
                  r"Mobilificio|Salumificio|Caseificio|Oleificio|Pastificio|Autotrasporti|Trasporti|Costruzioni|"
                  r"Impresa|Agenzia|Istituto|Hotel|Albergo|Ristorante|Clinica|Poliambulatorio|Edilizia")
RE_AZIENDA_PAROLA = re.compile(
    r"(?<![\w])(?:" + PAROLE_AZIENDA + r")(?:[ \t]+(?:di|de|del|della|delle|dei|&)?[ \t]*[" + _MAI
    + r"][\w&'’\-]+){1,3}(?:[ \t]*,?[ \t]+(?:" + SUFFISSI_AZ + r"))?(?![\w])")
_TITOLI_PERSONA = r"(?:Sig\.(?:ra|na)?|Dott\.(?:ssa)?|Dr\.(?:ssa)?|Ing\.|Avv\.|Arch\.|Geom\.|Rag\.|Prof\.(?:ssa)?|Mr\.|Mrs\.|Ms\.)"
RE_SUFFISSO_FINALE = re.compile(r"[ \t]*,?[ \t]*(?:" + SUFFISSI_AZ + r")[ \t]*$")
_PARTICELLE = {"de", "di", "da", "del", "dal", "della", "dalla", "lo", "la", "van", "von", "dei", "degli"}


def _base_azienda(valore):
    """'Officine Digitali Brentella S.r.l.' -> 'Officine Digitali Brentella'."""
    return RE_SUFFISSO_FINALE.sub("", valore).strip(" ,")


def _cognome(valore):
    parole = valore.split()
    if len(parole) < 2:
        return None
    c = [parole[-1]]
    if len(parole) >= 3 and parole[-2].lower() in _PARTICELLE:
        c.insert(0, parole[-2])
    return " ".join(c)


def _unisci(risultato, k_da, k_a):
    if k_da == k_a or k_da not in risultato or k_a not in risultato:
        return
    a, d = risultato[k_a], risultato.pop(k_da)
    a["forme"] |= d["forme"] | {d["valore"]}
    a["conteggio"] += d["conteggio"]


def _unifica(risultato):
    """Stessa entita' = stesso codice: azienda con e senza S.r.l./S.p.A., persona con nome e cognome,
    solo cognome o iniziale e cognome (se il cognome e' di una sola persona del documento)."""
    # aziende
    for k, r in list(risultato.items()):
        if k not in risultato or r["tipo"] != "AZIENDA":
            continue
        base = _base_azienda(r["valore"])
        if not base or len(base) < 4:
            continue
        kb = chiave(base)
        for k2, r2 in list(risultato.items()):
            if k2 != k and k2 in risultato and chiave(_base_azienda(r2["valore"])) == kb:
                lungo, corto = (k, k2) if len(r["valore"]) >= len(r2["valore"]) else (k2, k)
                if risultato[lungo]["tipo"] != "AZIENDA":
                    risultato[lungo]["tipo"] = "AZIENDA"
                _unisci(risultato, corto, lungo)
                if lungo != k:
                    break
    # persone
    complete = {}
    for k, r in risultato.items():
        if r["tipo"] == "PERSONA":
            c = _cognome(r["valore"])
            if c and not re.fullmatch(r"[" + _MAI + r"]\.", r["valore"].split()[0]):
                complete.setdefault(chiave(c), []).append(k)
    for k, r in list(risultato.items()):
        if k not in risultato or r["tipo"] not in ("PERSONA", "AZIENDA"):
            continue
        v = r["valore"]
        parole = v.split()
        if r["tipo"] == "AZIENDA" and not (len(parole) == 2 and re.fullmatch(r"[" + _MAI + r"]\.", parole[0])):
            continue
        cand = None
        if len(parole) == 1:
            cand = complete.get(chiave(v))
        elif len(parole) == 2 and re.fullmatch(r"[" + _MAI + r"]\.", parole[0]):
            lista = complete.get(chiave(parole[1])) or []
            cand = [x for x in lista if risultato.get(x) and
                    risultato[x]["valore"][:1].upper() == parole[0][0].upper()]
        if cand and len(cand) == 1 and cand[0] != k:
            _unisci(risultato, k, cand[0])


STOP_INIZIO = {s.casefold() for s in (
    "La", "Il", "Lo", "Gli", "Le", "I", "L'", "Un", "Una", "Uno", "Ditta", "Società", "Societa",
    "Spett.le", "Spett", "Cliente", "Fornitore", "Con", "Per", "Da", "Dalla", "Dal", "Alla",
    "Al", "Della", "Del", "Di", "Presso", "Tra", "Fra", "E", "Ed", "O", "Che", "Azienda",
    "Gruppo", "Committente", "Destinatario", "Mittente", "Ragione", "Sociale", "Nome",
    "Oggetto", "Ordine", "Fattura", "Contratto", "Tel", "Fax", "Email", "PEC", "Sede")}


def _pulisci_azienda(s):
    parole = s.split()
    while len(parole) > 1 and parole[0].casefold().strip(":,") in STOP_INIZIO:
        parole.pop(0)
    return " ".join(parole)


# ---------------------------------------------------------------- riconoscimento automatico (modello Rizzo-PII)
# Modello: rizzoaiacademy/rizzo-pii-0.3B, licenza MIT (c) 2026 Simone Rizzo - Rizzo AI Academy.
# Versione quantizzata int8 in ONNX, eseguita in locale con onnxruntime: nessun dato esce dal computer.
_RIZZO_MAPPA = {"FULLNAME": "PERSONA", "ORG": "AZIENDA", "EMAIL": "EMAIL", "TELEPHONENUM": "TELEFONO",
                "IBAN": "IBAN", "CF": "CF", "PIVA": "PIVA", "CREDITCARDNUMBER": "CARTA",
                "STREET": "INDIRIZZO", "TARGA": "TARGA", "DOCID": "DOCUMENTO", "ID_DOC": "DOCUMENTO",
                "CATASTO": "ALTRO"}
# Non vengono nascosti: citta', CAP, provincia, date, orari, importi, eta', genere (servono all'AI per capire)


def cartella_modello():
    cand = []
    if getattr(sys, "frozen", False):
        cand.append(Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "modelli" / "rizzo-pii")
    cand.append(Path(__file__).resolve().parent / "modelli" / "rizzo-pii")
    cand.append(cartella_dati() / "modelli" / "rizzo-pii")
    for c in cand:
        if (c / "model_int8.onnx").exists() and (c / "tokenizer.json").exists():
            return c
    return None


class _RizzoPII:
    def __init__(self, cartella, max_len=512, stride=64):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.np = np
        self.tok = Tokenizer.from_file(str(cartella / "tokenizer.json"))
        self.tok.no_padding()
        self.tok.no_truncation()
        cfg = json.loads((cartella / "config.json").read_text(encoding="utf-8"))
        self.id2label = {int(k): v for k, v in cfg["id2label"].items()}
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.sess = ort.InferenceSession(str(cartella / "model_int8.onnx"), so,
                                         providers=["CPUExecutionProvider"])
        self.max_len, self.stride = max_len, stride
        self.cls = self.tok.token_to_id("[CLS]")
        self.sep = self.tok.token_to_id("[SEP]")
        if self.cls is None:
            self.cls = self.tok.token_to_id("<s>")
            self.sep = self.tok.token_to_id("</s>")

    def entita(self, testo):
        np = self.np
        enc = self.tok.encode(testo, add_special_tokens=False)
        ids, offs = enc.ids, enc.offsets
        n = len(ids)
        if n == 0:
            return []
        passo = self.max_len - 2 - self.stride
        etich = [None] * n
        conf = [0.0] * n
        start = 0
        while True:
            fine = min(start + self.max_len - 2, n)
            chunk = [self.cls] + ids[start:fine] + [self.sep]
            a = np.array([chunk], dtype=np.int64)
            logits = self.sess.run(None, {"input_ids": a, "attention_mask": np.ones_like(a)})[0][0][1:-1]
            p = np.exp(logits - logits.max(-1, keepdims=True))
            p /= p.sum(-1, keepdims=True)
            for j in range(fine - start):
                k = int(p[j].argmax())
                c = float(p[j][k])
                if c > conf[start + j]:
                    etich[start + j], conf[start + j] = self.id2label[k], c
            if fine >= n:
                break
            start += passo
        out, cur = [], None
        for i, lab in enumerate(etich):
            if not lab or lab == "O":
                cur = None
                continue
            pre, tipo = lab.split("-", 1)
            s, e = offs[i]
            if cur and cur["tipo"] == tipo and (pre == "I" or s - cur["fine"] <= 1):
                cur["fine"] = e
            else:
                cur = {"tipo": tipo, "inizio": s, "fine": e}
                out.append(cur)
        return out


_NER = None
_NER_TENTATO = False


def ner_disponibile():
    global _NER, _NER_TENTATO
    if _NER_TENTATO:
        return _NER is not None
    _NER_TENTATO = True
    try:
        c = cartella_modello()
        if c:
            _NER = _RizzoPII(c)
    except Exception:
        _NER = None
    return _NER is not None


def _a_parole(testo, s, e):
    """Allarga l'intervallo fino ai confini di parola."""
    while s < e and testo[s].isspace():
        s += 1
    while e > s and testo[e - 1].isspace():
        e -= 1
    if s >= e:
        return s, e
    while s > 0 and (testo[s - 1].isalnum() or testo[s - 1] in "'’"):
        s -= 1
    while e < len(testo) and testo[e].isalnum():
        e += 1
    while s < e and testo[s].isspace():
        s += 1
    while e > s and testo[e - 1].isspace():
        e -= 1
    return s, e


def _ner(testo):
    if not ner_disponibile():
        return []
    grezze = []
    for ent in _NER.entita(testo):
        s, e = _a_parole(testo, ent["inizio"], ent["fine"])
        if e > s:
            grezze.append([ent["tipo"], s, e])
    # unione: via + numero civico -> indirizzo; frammenti dello stesso tipo separati da una parola corta
    unite = []
    for g in grezze:
        if unite:
            u = unite[-1]
            tra = testo[u[2]:g[1]]
            if g[0] == "BUILDINGNUM" and u[0] == "STREET" and re.fullmatch(r"[\s,n.°]{0,6}", tra):
                u[2] = g[2]
                continue
            unione_org = g[0] == u[0] == "ORG" and (
                tra.strip() == "" or re.fullmatch(r"\s+(?:[Dd][aei]l?|[Dd]e|[Dd]ella|&|e)\s+", tra))
            unione_nome = g[0] == u[0] == "FULLNAME" and re.fullmatch(
                r"\s+(?:[Dd][aei]l?|[Dd]e|[Dd]ella|[Dd]all[ao]|[Dd]egli)\s+", tra)
            if unione_org or unione_nome:
                u[2] = g[2]
                continue
        unite.append(g)
    out = []
    for tipo_m, s, e in unite:
        tipo = _RIZZO_MAPPA.get(tipo_m)
        if not tipo:
            continue
        t = testo[s:e]
        if len(norm(t)) < 2 or TOKEN_RE.search(t):
            continue
        if tipo in ("PERSONA", "AZIENDA") and not re.search("[" + _MAI + "]", t):
            continue
        if tipo in ("DOCUMENTO", "TARGA", "CF", "PIVA", "IBAN"):
            while s > 0 and (testo[s - 1].isalnum() or (testo[s - 1] in "/-" and s > 1 and testo[s - 2].isalnum())):
                s -= 1
            while e < len(testo) and (testo[e].isalnum() or (testo[e] in "/-" and e + 1 < len(testo)
                                                               and testo[e + 1].isalnum())):
                e += 1
            t = testo[s:e]
        if not _ner_valido(tipo, t):
            continue
        out.append((s, e, tipo, t))
    return out


def _ner_valido(tipo, t):
    """Per i dati con una struttura fissa il modello propone, il controllo decide
    (es. evita che il 22 di "IVA 22%" diventi una partita IVA)."""
    compatto = re.sub(r"[\s.\-/]", "", t)
    cifre = re.sub(r"\D", "", t)
    if tipo == "PIVA":
        p = re.sub(r"(?i)^IT", "", compatto)
        return p.isdigit() and len(p) == 11 and _piva_ok(p)
    if tipo == "CF":
        return bool(re.fullmatch(r"[A-Za-z0-9]{16}|\d{11}", compatto))
    if tipo == "IBAN":
        return _iban_ok(compatto)
    if tipo == "CARTA":
        return 13 <= len(cifre) <= 19 and _luhn_ok(cifre)
    if tipo == "TELEFONO":
        return len(cifre) >= 6
    if tipo == "TARGA":
        # targhe italiane: auto AA000AA, moto AA00000, rimorchi XA000AA
        return bool(re.fullmatch(r"[A-Za-z]{2}\d{3}[A-Za-z]{2}|[A-Za-z]{2}\d{5}", compatto))
    if tipo == "EMAIL":
        return "@" in t
    if tipo == "DOCUMENTO":
        # documenti d'identita' e patenti hanno lettere e cifre; numeri fattura/ordine no
        return len(compatto) >= 6 and bool(re.search(r"[A-Za-z]", compatto)) and bool(re.search(r"\d", compatto))
    return True


def rileva(testo, archivio, usa_ner=True):
    """Restituisce dict chiave -> {tipo, valore, forme:set, conteggio, token}"""
    spans = []  # (inizio, fine, tipo, testo, priorita)

    def add(m_start, m_end, tipo, txt, prio):
        txt2 = txt.strip(" ,;:.\n\t") if tipo not in ("AZIENDA", "INDIRIZZO") else txt.strip(" ,;:\n\t")
        if not txt2:
            return
        off = txt.find(txt2)
        spans.append((m_start + off, m_start + off + len(txt2), tipo, txt2, prio))

    # 1. dizionario utente + entita gia' note (massima priorita')
    noti = {}
    for _, termine, tipo in archivio.dizionario():
        noti[chiave(termine)] = (termine, tipo)
    for _, _, tipo, valore, _ in archivio.tutte_entita():
        if tipo != "ZONA":
            noti.setdefault(chiave(valore), (valore, tipo))
    for forma, tipo in archivio.alias_noti():
        noti.setdefault(chiave(forma), (forma, tipo))
    rx = regex_termini([v[0] for v in noti.values()])
    if rx:
        for m in rx.finditer(testo):
            info = noti.get(chiave(m.group(0)))
            if info:
                add(m.start(), m.end(), info[1], m.group(0), 0)

    # 2. dati strutturati
    # 2a. dati riconosciuti dall'etichetta (P.IVA, IBAN, BIC, codice SDI), siti, IP, utenti e password,
    #     data e luogo di nascita, aziende riconoscibili dalla parola iniziale
    for m in RE_PIVA_ETICHETTA.finditer(testo):
        add(m.start(1), m.end(1), "PIVA", m.group(1), 1)
    for m in RE_IBAN_ETICHETTA.finditer(testo):
        add(m.start(1), m.end(1), "IBAN", m.group(1), 1)
    for m in RE_BIC.finditer(testo):
        add(m.start(1), m.end(1), "ALTRO", m.group(1), 1)
    for m in RE_SDI.finditer(testo):
        add(m.start(1), m.end(1), "ALTRO", m.group(1), 1)
    for m in RE_SITO.finditer(testo):
        add(m.start(), m.end(), "SITO", m.group(0).rstrip(".,;"), 1)
    for m in RE_IP.finditer(testo):
        add(m.start(), m.end(), "ACCESSO", m.group(0), 1)
    for m in RE_ACCESSO.finditer(testo):
        add(m.start(1), m.end(1), "ACCESSO", m.group(1), 1)
    for m in RE_NASCITA_DATA.finditer(testo):
        add(m.start(1), m.end(1), "DATA_NASCITA", m.group(1), 1)
    for m in RE_NASCITA_LUOGO.finditer(testo):
        add(m.start(1), m.end(1), "LUOGO_NASCITA", m.group(1), 1)
    for m in RE_AZIENDA_PAROLA.finditer(testo):
        add(m.start(), m.end(), "AZIENDA", m.group(0), 3)
    for m in RE_EMAIL.finditer(testo):
        add(m.start(), m.end(), "EMAIL", m.group(0), 1)
    for m in RE_IBAN.finditer(testo):
        cand = m.group(0)
        while cand and not _iban_ok(cand):
            cand = cand[:-1].rstrip()
            if len(cand.replace(" ", "")) < 15:
                cand = ""
        if cand:
            add(m.start(), m.start() + len(cand), "IBAN", cand, 1)
    for m in RE_CF.finditer(testo):
        add(m.start(), m.end(), "CF", m.group(0), 1)
    for m in RE_PIVA.finditer(testo):
        if _piva_ok(m.group(1)):
            add(m.start(), m.end(), "PIVA", m.group(0), 2)
    for m in RE_CARTA.finditer(testo):
        cifre = re.sub(r"\D", "", m.group(0))
        if 13 <= len(cifre) <= 19 and cifre[0] in "3456" and _luhn_ok(cifre):
            add(m.start(), m.end(), "CARTA", m.group(0), 2)
    for rx_tel in (RE_TEL_INT, RE_TEL):
        for m in rx_tel.finditer(testo):
            cifre = re.sub(r"\D", "", m.group(0))
            if 9 <= len(cifre) <= 13:
                add(m.start(), m.end(), "TELEFONO", m.group(0), 3)
    for m in RE_INDIRIZZO.finditer(testo):
        add(m.start(), m.end(), "INDIRIZZO", m.group(0), 3)

    # 3. aziende e persone da contesto
    for m in RE_AZIENDA.finditer(testo):
        pulito = _pulisci_azienda(m.group(0))
        off = m.group(0).rfind(pulito)
        if len(pulito) > 4:
            add(m.start() + max(off, 0), m.start() + max(off, 0) + len(pulito), "AZIENDA", pulito, 4)
    for rx_p in (RE_PERSONA_TITOLO, RE_ETICHETTA_PERSONA):
        for m in rx_p.finditer(testo):
            add(m.start(1), m.end(1), "PERSONA", m.group(1), 4)

    # 4. NER (nomi e aziende senza indizi)
    if usa_ner:
        for s, e, tipo, txt in _ner(testo):
            add(s, e, tipo, txt, 5)

    # risoluzione sovrapposizioni: vince priorita' migliore, poi il piu' lungo
    spans.sort(key=lambda x: (x[4], -(x[1] - x[0]), x[0]))
    occupato = []
    scelti = []
    for s in spans:
        if any(not (s[1] <= a or s[0] >= b) for a, b in occupato):
            continue
        occupato.append((s[0], s[1]))
        scelti.append(s)

    escluse = archivio.chiavi_escluse()
    risultato = {}
    for s, e, tipo, txt, _ in scelti:
        if TOKEN_RE.fullmatch(txt.strip()):
            continue
        k = chiave(txt)
        if not k or k in escluse:
            continue
        r = risultato.setdefault(k, {"tipo": tipo, "valore": norm(txt), "forme": set(), "conteggio": 0})
        r["forme"].add(txt)
        r["conteggio"] += 1
    _unifica(risultato)
    # token gia' esistente?
    for k, r in risultato.items():
        ex = archivio.entita_per_chiave(k)
        r["token"] = ex[2] if ex else None
        if ex:
            r["tipo"] = ex[1]
    return risultato


# ---------------------------------------------------------------- piano di sostituzione
class Piano:
    """Valori da sostituire -> token, per un file."""

    def __init__(self, archivio, entita_scelte):
        self.archivio = archivio
        self.mappa = {}      # chiave -> (token, entita_id)
        forme = []
        for k, r in entita_scelte.items():
            eid, tipo, tok, val = archivio.ottieni_o_crea(r["tipo"], r["valore"])
            self.mappa[k] = (tok, eid)
            for f in set(r["forme"]) | {r["valore"]}:
                self.mappa.setdefault(chiave(f), (tok, eid))
                if chiave(f) != chiave(val):
                    archivio.aggiungi_alias(eid, f)
            forme.extend(r["forme"])
            forme.append(r["valore"])
        self.regex = regex_termini(forme)
        self.conteggi = {}

    def token_per(self, testo_trovato):
        v = self.mappa.get(chiave(testo_trovato))
        if not v:
            return None
        self.conteggi[v[1]] = self.conteggi.get(v[1], 0) + 1
        return v[0]

    def sostituisci(self, testo):
        if not self.regex or not testo:
            return testo, 0
        n = [0]

        def f(m):
            t = self.token_per(m.group(0))
            if t is None:
                return m.group(0)
            n[0] += 1
            return t
        return self.regex.sub(f, testo), n[0]


class Ripristino:
    def __init__(self, archivio):
        self.archivio = archivio
        self.regex = TOKEN_RE
        self.mancanti = set()
        self.n = 0

    def valore(self, m):
        v = self.archivio.valore_da_token(m.group(1), m.group(2))
        if v is None:
            self.mancanti.add(m.group(0))
            return None
        self.n += 1
        return v

    def sostituisci(self, testo):
        if not testo:
            return testo, 0
        n0 = self.n

        def f(m):
            v = self.valore(m)
            return m.group(0) if v is None else v
        out = self.regex.sub(f, testo)
        return out, self.n - n0


# ---------------------------------------------------------------- FILE DI TESTO
def _leggi_testo(path):
    raw = Path(path).read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace"), "utf-8-sig"
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace"), "latin-1"


def testo_testo(path):
    return _leggi_testo(path)[0]


def scrivi_testo(path, out, sostituisci):
    t, enc = _leggi_testo(path)
    nuovo, n = sostituisci(t)
    Path(out).write_bytes(nuovo.encode(enc if enc != "utf-8-sig" else "utf-8-sig", errors="replace"))
    return n


# ---------------------------------------------------------------- OFFICE (docx/xlsx/pptx) a livello XML
NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
}
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def _q(prefix, tag):
    return "{%s}%s" % (NS[prefix], tag)


def _gruppi_xml(nome, root):
    """Restituisce lista di gruppi, ogni gruppo = lista di elementi con testo."""
    gruppi = []
    if nome.startswith("word/"):
        p_tag = _q("w", "p")
        t_tags = {_q("w", "t"), _q("w", "delText"), _q("w", "instrText")}
        for p in root.iter(p_tag):
            ts = []
            for el in p.iter():
                if el.tag in t_tags:
                    anc = el.getparent()
                    while anc is not None and anc.tag != p_tag:
                        anc = anc.getparent()
                    if anc is p:
                        ts.append(el)
            if ts:
                gruppi.append(ts)
    elif nome.startswith("ppt/"):
        for p in root.iter(_q("a", "p")):
            ts = list(p.iter(_q("a", "t")))
            if ts:
                gruppi.append(ts)
    elif nome.startswith("xl/"):
        if "sharedStrings" in nome:
            for si in root.iter(_q("s", "si")):
                ts = [t for t in si.iter(_q("s", "t"))]
                if ts:
                    gruppi.append(ts)
        elif "comments" in nome:
            for tx in root.iter(_q("s", "text")):
                ts = list(tx.iter(_q("s", "t")))
                if ts:
                    gruppi.append(ts)
        elif "worksheets/" in nome:
            for is_ in root.iter(_q("s", "is")):
                ts = list(is_.iter(_q("s", "t")))
                if ts:
                    gruppi.append(ts)
        elif "drawings/" in nome or "charts/" in nome:
            for p in root.iter(_q("a", "p")):
                ts = list(p.iter(_q("a", "t")))
                if ts:
                    gruppi.append(ts)
    return gruppi


def _parti_office(nome):
    n = nome.lower()
    if not n.endswith(".xml"):
        return False
    if n.startswith("word/"):
        return any(x in n for x in ("document", "header", "footer", "footnotes", "endnotes", "comments"))
    if n.startswith("ppt/"):
        return any(x in n for x in ("slides/slide", "notesslides/", "slidemasters/", "slidelayouts/", "comments"))
    if n.startswith("xl/"):
        return any(x in n for x in ("sharedstrings", "worksheets/sheet", "comments", "drawings/", "charts/"))
    return False


def _sostituisci_gruppo(elementi, regex, fn):
    testi = [el.text or "" for el in elementi]
    pieno = "".join(testi)
    matches = list(regex.finditer(pieno))
    if not matches:
        return 0
    limiti, pos = [], 0
    for s in testi:
        limiti.append((pos, pos + len(s)))
        pos += len(s)
    n = 0
    for m in reversed(matches):
        rep = fn(m)
        if rep is None:
            continue
        ms, me = m.start(), m.end()
        primo = True
        for i, (bs, be) in enumerate(limiti):
            if be <= ms or bs >= me:
                continue
            s = testi[i]
            ls, le = max(ms, bs) - bs, min(me, be) - bs
            if primo:
                testi[i] = s[:ls] + rep + s[le:]
                primo = False
            else:
                testi[i] = s[:ls] + s[le:]
        n += 1
    for el, t in zip(elementi, testi):
        if (el.text or "") != t:
            el.text = t
            el.set(XML_SPACE, "preserve")
    return n


def testo_office(path):
    from lxml import etree
    parti = []
    with zipfile.ZipFile(path) as z:
        for nome in z.namelist():
            if _parti_office(nome):
                try:
                    root = etree.fromstring(z.read(nome))
                except Exception:
                    continue
                for g in _gruppi_xml(nome, root):
                    parti.append("".join(el.text or "" for el in g))
    return "\n".join(parti)


def scrivi_office(path, out, regex, fn, pulisci_metadati=False):
    from lxml import etree
    n_tot = 0
    tmp = str(out) + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            dati = zin.read(info.filename)
            nome = info.filename
            try:
                if regex is not None and _parti_office(nome):
                    root = etree.fromstring(dati)
                    for g in _gruppi_xml(nome, root):
                        n_tot += _sostituisci_gruppo(g, regex, fn)
                    dati = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
                elif regex is not None and nome.endswith(".rels"):
                    root = etree.fromstring(dati)
                    for rel in root:
                        tgt = rel.get("Target") or ""
                        if rel.get("TargetMode") == "External" and tgt:
                            nuovo = regex.sub(lambda m: fn(m) or m.group(0), tgt)
                            if nuovo != tgt:
                                rel.set("Target", nuovo)
                    dati = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
                elif nome == "docProps/core.xml":
                    root = etree.fromstring(dati)
                    for el in root:
                        loc = etree.QName(el).localname
                        if pulisci_metadati and loc in ("creator", "lastModifiedBy"):
                            el.text = ""
                        elif el.text and regex is not None:
                            el.text = regex.sub(lambda m: fn(m) or m.group(0), el.text)
                    dati = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
                elif nome == "docProps/app.xml" and pulisci_metadati:
                    root = etree.fromstring(dati)
                    for el in root:
                        if etree.QName(el).localname in ("Company", "Manager"):
                            el.text = ""
                    dati = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            except Exception:
                pass
            zout.writestr(info, dati)
    os.replace(tmp, out)
    return n_tot


# ---------------------------------------------------------------- OCR
_OCR = None
_OCR_NOME = None


def motore_ocr():
    """Ritorna (nome, funzione(img PIL) -> lista righe). Riga = lista di (parola, box)."""
    global _OCR, _OCR_NOME
    if _OCR is not None:
        return _OCR_NOME, _OCR
    # 1. macOS: Apple Vision
    if sys.platform == "darwin":
        try:
            from ocrmac import ocrmac  # noqa

            def f_vision(img):
                W, H = img.size
                ann = ocrmac.OCR(img, language_preference=["it-IT", "en-US"],
                                 recognition_level="accurate").recognize()
                righe = []
                for txt, conf, (x, y, w, h) in ann:
                    box = (x * W, (1 - y - h) * H, (x + w) * W, (1 - y) * H)
                    righe.append([(txt, box)])
                return righe
            _OCR, _OCR_NOME = f_vision, "Apple Vision"
            return _OCR_NOME, _OCR
        except Exception:
            pass
    # 2. Tesseract (se installato) - parole singole, piu' preciso
    try:
        import pytesseract
        langs = pytesseract.get_languages(config="")
        lang = "+".join(x for x in ("ita", "eng") if x in langs) or None

        def f_tess(img):
            d = pytesseract.image_to_data(img, lang=lang, output_type=pytesseract.Output.DICT)
            righe = {}
            for i, w in enumerate(d["text"]):
                if not w.strip():
                    continue
                k = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
                box = (d["left"][i], d["top"][i], d["left"][i] + d["width"][i], d["top"][i] + d["height"][i])
                righe.setdefault(k, []).append((w, box))
            return list(righe.values())
        _OCR, _OCR_NOME = f_tess, "Tesseract"
        return _OCR_NOME, _OCR
    except Exception:
        pass
    # 3. RapidOCR (Windows / fallback)
    try:
        from rapidocr_onnxruntime import RapidOCR
        import numpy as np
        eng = RapidOCR()

        def f_rapid(img):
            res, _ = eng(np.array(img.convert("RGB")))
            righe = []
            for box, txt, score in (res or []):
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                righe.append([(txt, (min(xs), min(ys), max(xs), max(ys)))])
            return righe
        _OCR, _OCR_NOME = f_rapid, "RapidOCR"
        return _OCR_NOME, _OCR
    except Exception:
        pass
    return None, None


def _testo_riga(riga):
    return " ".join(w for w, _ in riga)


def _box_span(riga, s, e, pad=2):
    """Box (in pixel) che copre i caratteri s..e del testo della riga."""
    pos = 0
    boxes = []
    for w, (x0, y0, x1, y1) in riga:
        ws, we = pos, pos + len(w)
        if we > s and ws < e:
            a = max(s, ws) - ws
            b = min(e, we) - ws
            L = max(len(w), 1)
            cw = (x1 - x0) / L
            bx0 = x0 + cw * a - (cw * 0.4 if a > 0 else 0)
            bx1 = x0 + cw * b + (cw * 0.4 if b < L else 0)
            boxes.append((bx0, y0, bx1, y1))
        pos = we + 1
    if not boxes:
        return None
    x0 = min(b[0] for b in boxes)
    y0 = min(b[1] for b in boxes)
    x1 = max(b[2] for b in boxes)
    y1 = max(b[3] for b in boxes)
    h = y1 - y0
    return (x0 - pad, y0 - h * 0.12 - pad, x1 + pad, y1 + h * 0.12 + pad)


def _font(dim):
    from PIL import ImageFont
    candidati = ["/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
                 "/System/Library/Fonts/Helvetica.ttc", "C:/Windows/Fonts/arial.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for c in candidati:
        if os.path.exists(c):
            try:
                return ImageFont.truetype(c, dim)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=dim)
    except TypeError:
        return ImageFont.load_default()


def _scrivi_in_box(draw, box, testo):
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    draw.rectangle([x0, y0, x1, y1], fill="white")
    h = max(y1 - y0, 6)
    dim = max(int(h * 0.75), 6)
    while dim > 6:
        f = _font(dim)
        if draw.textlength(testo, font=f) <= (x1 - x0) or dim <= 7:
            break
        dim -= 1
    f = _font(dim)
    draw.text((x0 + 1, y0 + (h - dim) / 2 - 1), testo, fill="black", font=f)


def _apri_immagine(path):
    from PIL import Image, ImageOps
    img = Image.open(path)
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:
        pass
    return img


def _salva_immagine(img, out, formato_originale):
    est = Path(out).suffix.lower()
    if est in (".jpg", ".jpeg"):
        img.convert("RGB").save(out, "JPEG", quality=95)   # senza EXIF (niente GPS)
    elif est in (".tif", ".tiff"):
        img.save(out, "TIFF", compression="tiff_lzw")
    elif est == ".webp":
        img.save(out, "WEBP", quality=95)
    elif est == ".bmp":
        img.convert("RGB").save(out, "BMP")
    else:
        img.save(out, "PNG")


# ---------------------------------------------------------------- ANALISI FILE
class Analisi:
    def __init__(self, path):
        self.path = str(path)
        self.est = Path(path).suffix.lower()
        self.testo = ""
        self.ocr = {}        # pagina -> (righe, scala)
        self.avvisi = []
        self.zone = []       # zone coperte a mano: {"pagina": n, "rect": (x0,y0,x1,y1)} in unita' pagina
        self._doc = None     # PDF aperto per l'anteprima

    @property
    def formato(self):
        if self.est in EST_TESTO:
            return "testo"
        if self.est in EST_OFFICE:
            return "office"
        if self.est in EST_PDF:
            return "pdf"
        if self.est in EST_IMG:
            return "immagine"
        return "?"


def _pagina_scansionata(page):
    return len(page.get_text().strip()) < 25 and len(page.get_images()) > 0


def analizza(path, con_ocr=True):
    a = Analisi(path)
    if a.formato == "?":
        raise ValueError("Formato non supportato: %s" % a.est)
    if a.formato == "testo":
        a.testo = testo_testo(path)
    elif a.formato == "office":
        a.testo = testo_office(path)
    elif a.formato == "pdf":
        import fitz
        doc = fitz.open(path)
        parti = []
        for i, page in enumerate(doc):
            if con_ocr and _pagina_scansionata(page):
                nome, ocr = motore_ocr()
                if ocr is None:
                    a.avvisi.append("Pagina %d scansionata: nessun motore OCR disponibile" % (i + 1))
                    continue
                scala = 200 / 72
                pix = page.get_pixmap(dpi=200)
                from PIL import Image
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                righe = ocr(img)
                a.ocr[i] = (righe, scala)
                parti.append("\n".join(_testo_riga(r) for r in righe))
            else:
                parti.append(page.get_text())
        a.testo = "\n".join(parti)
    elif a.formato == "immagine":
        nome, ocr = motore_ocr()
        if ocr is None:
            raise RuntimeError("Nessun motore OCR disponibile per leggere le immagini")
        img = _apri_immagine(path)
        righe = ocr(img.convert("RGB"))
        a.ocr[0] = (righe, 1.0)
        a.testo = "\n".join(_testo_riga(r) for r in righe)
    return a


# ---------------------------------------------------------------- ANTEPRIMA (revisione grafica)
# Unita' pagina: punti PDF per i PDF, pixel per le immagini.
def _doc_anteprima(analisi):
    import fitz
    if analisi._doc is None:
        analisi._doc = fitz.open(analisi.path)
    return analisi._doc


def chiudi_anteprima(analisi):
    try:
        if analisi._doc is not None:
            analisi._doc.close()
    except Exception:
        pass
    analisi._doc = None


def num_pagine(analisi):
    if analisi.formato == "pdf":
        return len(_doc_anteprima(analisi))
    if analisi.formato == "immagine":
        return 1
    return 0


def misura_pagina(analisi, pagina):
    if analisi.formato == "pdf":
        r = _doc_anteprima(analisi)[pagina].rect
        return r.width, r.height
    img = _apri_immagine(analisi.path)
    return img.width, img.height


def render_pagina(analisi, pagina, larghezza_px):
    """PNG della pagina larga circa larghezza_px. Ritorna (png_bytes, fattore px/unita')."""
    w, h = misura_pagina(analisi, pagina)
    fattore = max(larghezza_px / max(w, 1), 0.05)
    if analisi.formato == "pdf":
        import fitz
        page = _doc_anteprima(analisi)[pagina]
        pix = page.get_pixmap(matrix=fitz.Matrix(fattore, fattore), alpha=False)
        return pix.tobytes("png"), fattore
    img = _apri_immagine(analisi.path).convert("RGB")
    img = img.resize((max(1, int(w * fattore)), max(1, int(h * fattore))))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue(), fattore


def _mappa_forme(entita):
    forme = []
    for k, r in entita.items():
        forme.extend(r.get("forme") or [])
        forme.append(r["valore"])
    return regex_termini(forme)


def box_entita(analisi, pagina, entita):
    """Riquadri dei dati trovati in una pagina: lista di (chiave, (x0,y0,x1,y1)) in unita' pagina."""
    rx = _mappa_forme(entita)
    if rx is None:
        return []
    out = []
    if pagina in analisi.ocr:
        righe, scala = analisi.ocr[pagina]
        for riga in righe:
            t = _testo_riga(riga)
            for m in rx.finditer(t):
                k = chiave(m.group(0))
                if k not in entita:
                    continue
                b = _box_span(riga, m.start(), m.end())
                if b:
                    out.append((k, tuple(v / scala for v in b)))
        return out
    if analisi.formato != "pdf":
        return out
    page = _doc_anteprima(analisi)[pagina]
    testo = page.get_text()
    viste = {}
    for m in rx.finditer(testo):
        forma = re.sub(r"\s+", " ", m.group(0)).strip()
        viste.setdefault(forma, chiave(m.group(0)))
    presi = []
    for forma in sorted(viste, key=len, reverse=True):
        k = viste[forma]
        if k not in entita:
            continue
        rects = page.search_for(forma)
        if not rects:
            rects = [r for p in forma.split() if len(p) >= 3 for r in page.search_for(p)]
        for r in rects:
            if any((r & q).get_area() > 0.5 * max(r.get_area(), 0.01) for q in presi):
                continue
            presi.append(r)
            out.append((k, (r.x0, r.y0, r.x1, r.y1)))
    return out


def _testo_riga_in_area(riga, rect):
    x0, y0, x1, y1 = rect
    pezzi = []
    for w, (bx0, by0, bx1, by1) in riga:
        if by1 < y0 or by0 > y1:
            continue
        L = max(len(w), 1)
        cw = (bx1 - bx0) / L
        scelti = [c for i, c in enumerate(w) if x0 <= bx0 + cw * (i + 0.5) <= x1]
        if scelti:
            pezzi.append("".join(scelti))
    return " ".join(pezzi)


def testo_in_area(analisi, pagina, rect):
    """Testo che cade dentro un rettangolo (unita' pagina)."""
    if pagina in analisi.ocr:
        righe, scala = analisi.ocr[pagina]
        r_px = tuple(v * scala for v in rect)
        righe_t = [_testo_riga_in_area(r, r_px) for r in righe]
        return norm(" ".join(t for t in righe_t if t.strip()))
    if analisi.formato == "pdf":
        import fitz
        page = _doc_anteprima(analisi)[pagina]
        parole = page.get_text("words", clip=fitz.Rect(rect))
        parole.sort(key=lambda w: (w[5], w[6], w[7]))
        return norm(" ".join(w[4] for w in parole))
    return ""


# ---------------------------------------------------------------- PDF
def _redact(page, immagini_pixel):
    import fitz
    img_mode = fitz.PDF_REDACT_IMAGE_PIXELS if immagini_pixel else fitz.PDF_REDACT_IMAGE_NONE
    try:
        page.apply_redactions(images=img_mode, graphics=0)
    except TypeError:
        page.apply_redactions(images=img_mode)


def _inserisci(page, rect, testo):
    import fitz
    try:
        L = fitz.get_text_length(testo, fontname="helv", fontsize=1)
    except Exception:
        L = len(testo) * 0.55
    dim = min(rect.height * 0.82, rect.width / max(L, 0.1))
    dim = max(dim, 3.5)
    _scrivi(page, fitz.Point(rect.x0, rect.y1 - rect.height * 0.22), testo, dim, "helv", (0, 0, 0))


class _El:
    """Adattatore per riusare _sostituisci_gruppo su testi semplici."""

    def __init__(self, t):
        self.text = t

    def set(self, *a):
        pass


def _font_base14(sp):
    f = sp.get("flags", 0)
    nome = (sp.get("font") or "").lower()
    bold = bool(f & 16) or "bold" in nome or "black" in nome or "heavy" in nome
    ital = bool(f & 2) or "italic" in nome or "oblique" in nome
    if f & 8 or "courier" in nome or "mono" in nome:
        return {(0, 0): "cour", (1, 0): "cobo", (0, 1): "coit", (1, 1): "cobi"}[(bold, ital)]
    if f & 4 or "times" in nome or "serif" in nome and "sans" not in nome:
        return {(0, 0): "tiro", (1, 0): "tibo", (0, 1): "tiit", (1, 1): "tibi"}[(bold, ital)]
    return {(0, 0): "helv", (1, 0): "hebo", (0, 1): "heit", (1, 1): "hebi"}[(bold, ital)]


def _rgb(c):
    if isinstance(c, (tuple, list)):
        return tuple(c[:3])
    c = int(c or 0)
    return (((c >> 16) & 255) / 255, ((c >> 8) & 255) / 255, (c & 255) / 255)


def _lunghezza(testo, font, size):
    import fitz
    try:
        if _serve_unicode(testo):
            return _font_obj(font).text_length(testo, fontsize=size)
        return fitz.get_text_length(testo, fontname=font, fontsize=size)
    except Exception:
        return len(testo) * size * 0.55


_FONT_CACHE = {}


def _font_obj(nome):
    import fitz
    if nome not in _FONT_CACHE:
        _FONT_CACHE[nome] = fitz.Font(nome)
    return _FONT_CACHE[nome]


def _serve_unicode(testo):
    # i font base14 senza incorporamento coprono solo Latin-1: per €, virgolette tipografiche ecc.
    # serve la versione incorporata dello stesso carattere
    return any(ord(c) > 255 for c in testo)


def _scrivi(page, punto, testo, size, font, colore, rotate=0):
    if _serve_unicode(testo):
        alias = "U" + font
        if alias not in getattr(page, "_font_incorporati", set()):
            page.insert_font(fontname=alias, fontbuffer=_font_obj(font).buffer)
            try:
                page._font_incorporati = getattr(page, "_font_incorporati", set()) | {alias}
            except Exception:
                pass
        font = alias
    page.insert_text(punto, testo, fontsize=size, fontname=font, color=colore, rotate=rotate)


def _riscrivi_pagina(page, regex, fn):
    """Sostituisce nel testo della pagina e lo riscrive in ordine di lettura.
    Mantiene posizioni, dimensioni, grassetto/corsivo e colori; immagini e grafica restano."""
    import fitz
    d = page.get_text("dict")
    blocchi = []
    tutte_righe = []
    n = 0
    for b in d["blocks"]:
        if b.get("type") != 0:
            continue
        els, struttura = [], []
        for li, line in enumerate(b["lines"]):
            if li > 0:
                els.append(_El("\n"))
            riga = []
            for sp in line["spans"]:
                e = _El(sp["text"])
                els.append(e)
                riga.append((sp, e))
            struttura.append((line, riga))
            tutte_righe.append(line["bbox"])
        n += _sostituisci_gruppo(els, regex, fn)
        blocchi.append(struttura)
    if n == 0:
        return 0
    page.add_redact_annot(page.rect, fill=False)
    try:
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=0)
    except TypeError:
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)
    destra_pagina = page.rect.x1 - 10
    for struttura in blocchi:
        for line, riga in struttura:
            lx0, ly0, lx1, ly1 = line["bbox"]
            dx, dy = line.get("dir", (1, 0))
            if abs(dy) > 0.01:   # testo ruotato: scrittura semplice
                ang = 90 if dy < 0 else 270
                for sp, e in riga:
                    t = e.text.replace("\n", "")
                    if t:
                        _scrivi(page, sp["origin"], t, sp["size"], _font_base14(sp), _rgb(sp["color"]), ang)
                continue
            # ostacolo a destra (altra riga sulla stessa altezza)
            limite = destra_pagina
            for bx0, by0, bx1, by1 in tutte_righe:
                if bx0 >= lx1 - 1 and not (by1 <= ly0 + 1 or by0 >= ly1 - 1):
                    limite = min(limite, bx0 - 2)
            voci = []
            fisso, variabile, gap_tot, prev_x1 = 0.0, 0.0, 0.0, None
            for sp, e in riga:
                t = e.text.replace("\n", "")
                font = _font_base14(sp)
                gap = 0.0 if prev_x1 is None else max(0.0, sp["bbox"][0] - prev_x1)
                prev_x1 = sp["bbox"][2]
                cambiato = t != sp["text"]
                w = _lunghezza(t, font, sp["size"]) if t else 0.0
                if not cambiato:
                    w = max(w, 0.0)
                voci.append([sp, t, font, sp["size"], gap, cambiato, w])
                gap_tot += gap
                if cambiato:
                    variabile += w
                else:
                    fisso += w
            x_start = riga[0][0]["origin"][0] if riga else lx0
            fattore = 1.0
            if variabile > 0 and x_start + fisso + variabile + gap_tot > limite:
                spazio = limite - x_start - fisso - gap_tot
                fattore = max(0.35, min(1.0, spazio / variabile))
            x = None
            for sp, t, font, size, gap, cambiato, w in voci:
                if cambiato and fattore < 1.0:
                    size = max(size * fattore, 3.5)
                    w = _lunghezza(t, font, size)
                if x is None:
                    x = sp["origin"][0]
                else:
                    x = max(x + gap, sp["origin"][0]) if not cambiato and fattore == 1.0 else x + gap
                if t:
                    _scrivi(page, fitz.Point(x, sp["origin"][1]), t, size, font, _rgb(sp["color"]))
                x += w
    return n


def scrivi_pdf(analisi, out, regex, fn, pulisci_metadati=False):
    import fitz
    doc = fitz.open(analisi.path)
    n = 0
    for i, page in enumerate(doc):
        if i in analisi.ocr:
            inserimenti = []
            righe, scala = analisi.ocr[i]
            for riga in (righe if regex is not None else []):
                t = _testo_riga(riga)
                for m in regex.finditer(t):
                    rep = fn(m)
                    if rep is None:
                        continue
                    b = _box_span(riga, m.start(), m.end())
                    if not b:
                        continue
                    r = fitz.Rect(b[0] / scala, b[1] / scala, b[2] / scala, b[3] / scala)
                    page.add_redact_annot(r, fill=(1, 1, 1))
                    inserimenti.append((r, rep))
                    n += 1
            if inserimenti:
                _redact(page, immagini_pixel=True)
            for r, testo in inserimenti:
                _inserisci(page, r, testo)
        elif regex is not None:
            n += _riscrivi_pagina(page, regex, fn)
        zone = [z for z in getattr(analisi, "zone", []) if z["pagina"] == i]
        if zone:
            for z in zone:
                codice = z.get("tipo") == "codice" and z.get("token")
                page.add_redact_annot(fitz.Rect(z["rect"]), fill=(1, 1, 1) if codice else (0, 0, 0))
            _redact(page, immagini_pixel=True)
            for z in zone:
                if z.get("tipo") == "codice" and z.get("token"):
                    r = fitz.Rect(z["rect"])
                    page.draw_rect(r, color=(0.55, 0.55, 0.55), width=0.6, dashes="[2 2] 0")
                    _inserisci(page, r, z["token"])
            n += len(zone)
    if pulisci_metadati:
        try:
            doc.set_metadata({})
            doc.del_xml_metadata()
        except Exception:
            pass
    doc.save(str(out), garbage=3, deflate=True)
    doc.close()
    return n


# ---------------------------------------------------------------- IMMAGINI
def anonimizza_immagine(analisi, out, piano, archivio):
    from PIL import ImageDraw
    img = _apri_immagine(analisi.path)
    originale = img.copy()
    if img.mode not in ("RGB", "RGBA", "L"):
        img = img.convert("RGB")
    draw = ImageDraw.Draw(img)
    righe, _ = analisi.ocr[0]
    regioni = []
    n = 0
    for riga in righe:
        t = _testo_riga(riga)
        for m in piano.regex.finditer(t) if piano.regex else []:
            tok = piano.token_per(m.group(0))
            if not tok:
                continue
            b = _box_span(riga, m.start(), m.end())
            if not b:
                continue
            b = (max(0, b[0]), max(0, b[1]), min(img.width, b[2]), min(img.height, b[3]))
            buf = io.BytesIO()
            originale.crop(tuple(int(round(v)) for v in b)).save(buf, "PNG")
            regioni.append((b, buf.getvalue(), piano.mappa[chiave(m.group(0))][1]))
            _scrivi_in_box(draw, b, tok)
            n += 1
    for z in getattr(analisi, "zone", []):
        b = z["rect"]
        b = (max(0, b[0]), max(0, b[1]), min(img.width, b[2]), min(img.height, b[3]))
        if b[2] - b[0] < 1 or b[3] - b[1] < 1:
            continue
        if z.get("tipo") == "codice" and z.get("token"):
            buf = io.BytesIO()
            originale.crop(tuple(int(round(v)) for v in b)).save(buf, "PNG")
            regioni.append((b, buf.getvalue(), z.get("eid")))
            _scrivi_in_box(draw, b, z["token"])
            draw.rectangle([int(b[0]), int(b[1]), int(b[2]), int(b[3])], outline=(140, 140, 140))
        else:
            # copertura definitiva: l'originale non viene conservato, non si ripristina
            draw.rectangle([int(b[0]), int(b[1]), int(b[2]), int(b[3])], fill="black")
        n += 1
    _salva_immagine(img, out, analisi.est)
    return n, regioni


def ripristina_immagine(path, out, archivio, rip):
    from PIL import Image, ImageDraw
    h = sha256_file(path)
    doc_id = archivio.documento_da_hash(h)
    img = _apri_immagine(path)
    if img.mode not in ("RGB", "RGBA", "L"):
        img = img.convert("RGB")
    if doc_id:
        regs = archivio.regioni(doc_id)
        for pagina, x0, y0, x1, y1, png in regs:
            pezzo = Image.open(io.BytesIO(png))
            if pezzo.mode != img.mode:
                pezzo = pezzo.convert(img.mode)
            img.paste(pezzo, (x0, y0))
        rip.n += len(regs)
        _salva_immagine(img, out, Path(path).suffix.lower())
        return len(regs), "ripristino esatto (immagine riconosciuta)"
    nome, ocr = motore_ocr()
    if ocr is None:
        raise RuntimeError("Nessun motore OCR disponibile")
    draw = ImageDraw.Draw(img)
    n = 0
    for riga in ocr(img.convert("RGB")):
        t = _testo_riga(riga)
        for m in TOKEN_RE.finditer(t):
            b = _box_span(riga, m.start(), m.end())
            if m.group(1).upper() == "ZONA":
                zg = archivio.zona_grafica(m.group(2))
                if zg and b:
                    pezzo = Image.open(io.BytesIO(zg[0]))
                    if zg[3] == "px":
                        w, h = int(zg[1][2] - zg[1][0]), int(zg[1][3] - zg[1][1])
                    else:
                        h = int(b[3] - b[1]) * 2
                        w = int(h * pezzo.width / max(pezzo.height, 1))
                    pezzo = pezzo.resize((max(w, 1), max(h, 1)))
                    if pezzo.mode != img.mode:
                        pezzo = pezzo.convert(img.mode)
                    draw.rectangle([int(b[0]), int(b[1]), int(b[2]), int(b[3])], fill="white")
                    img.paste(pezzo, (int(b[0]), int(b[1])))
                    rip.n += 1
                    n += 1
                    continue
            v = rip.valore(m)
            if v is None:
                continue
            if b:
                _scrivi_in_box(draw, b, v)
                n += 1
    _salva_immagine(img, out, Path(path).suffix.lower())
    return n, "ripristino via OCR"


# ---------------------------------------------------------------- zone grafiche con codice
def _prepara_zone_codice(analisi, archivio, piano):
    """Per ogni zona 'codice' salva il ritaglio originale e assegna il codice [ZONA_nnn]."""
    zone = [z for z in analisi.zone if z.get("tipo") == "codice" and not z.get("token")]
    if not zone:
        return
    if analisi.formato == "pdf":
        import fitz
        doc = fitz.open(analisi.path)
        for z in zone:
            page = doc[z["pagina"]]
            r = fitz.Rect(z["rect"]) & page.rect
            png = page.get_pixmap(clip=r, dpi=200, alpha=False).tobytes("png")
            eid, tok = archivio.crea_zona(z.get("valore", ""), png, tuple(r), z["pagina"], "pt", analisi.path)
            z["token"], z["eid"] = tok, eid
            piano.conteggi[eid] = piano.conteggi.get(eid, 0) + 1
        doc.close()
    elif analisi.formato == "immagine":
        img = _apri_immagine(analisi.path)
        for z in zone:
            b = z["rect"]
            b = (max(0, b[0]), max(0, b[1]), min(img.width, b[2]), min(img.height, b[3]))
            buf = io.BytesIO()
            img.crop(tuple(int(round(v)) for v in b)).save(buf, "PNG")
            eid, tok = archivio.crea_zona(z.get("valore", ""), buf.getvalue(), b, 0, "px", analisi.path)
            z["token"], z["eid"] = tok, eid
            piano.conteggi[eid] = piano.conteggi.get(eid, 0) + 1


def _ripristina_pdf(path, out, archivio, rip):
    """Ripristino PDF: testo per i codici normali, immagine originale per i codici [ZONA_nnn]."""
    import fitz
    exact = archivio.documento_da_hash(sha256_file(path)) is not None
    doc = fitz.open(path)
    posti = []   # (pagina, rect di destinazione, png)
    for i, page in enumerate(doc):
        visti = set()
        for m in TOKEN_RE.finditer(page.get_text()):
            if m.group(1).upper() != "ZONA" or m.group(2) in visti:
                continue
            visti.add(m.group(2))
            zg = archivio.zona_grafica(m.group(2))
            if not zg:
                continue
            png, (x0, y0, x1, y1), pag_orig, unita = zg
            valore = archivio.valore_da_token("ZONA", m.group(2))
            if exact and unita == "pt" and pag_orig == i:
                posti.append((i, fitz.Rect(x0, y0, x1, y1), png, valore))
                continue
            testo_tok = "[ZONA_%s]" % m.group(2)
            for r in page.search_for(testo_tok) or page.search_for(m.group(0).strip()):
                if unita == "pt":
                    w, h = x1 - x0, y1 - y0
                else:
                    h = r.height * 2
                    w = h * (x1 - x0) / max(y1 - y0, 1)
                posti.append((i, fitz.Rect(r.x0, r.y0, r.x0 + w, r.y0 + h), png, valore))
    doc.close()

    def fn(m):
        if m.group(1).upper() == "ZONA" and archivio.zona_grafica(m.group(2)):
            rip.n += 1
            return ""
        return rip.valore(m)

    a = analizza(path, con_ocr=False)
    n = scrivi_pdf(a, out, TOKEN_RE, fn)
    if posti:
        tmp = str(out) + ".tmp.pdf"
        doc = fitz.open(str(out))
        for i, r, png, valore in posti:
            page = doc[i]
            page.draw_rect(r + (-1.5, -1.5, 1.5, 1.5), color=None, fill=(1, 1, 1))
            page.insert_image(r, stream=png, keep_proportion=True)
            if valore and not valore.startswith("(zona grafica"):
                # testo invisibile sopra l'immagine: resta cercabile e copiabile
                try:
                    page.insert_textbox(r, valore, fontsize=max(min(r.height * 0.6, 11), 4),
                                        fontname="helv", render_mode=3)
                except Exception:
                    pass
        doc.save(tmp, garbage=3, deflate=True)
        doc.close()
        os.replace(tmp, out)
    return n


# ---------------------------------------------------------------- operazioni principali
def nome_uscita(path, suffisso, cartella=None):
    p = Path(path)
    cart = Path(cartella) if cartella else p.parent
    base = p.stem
    for s in ("_ANON", "_RIPRISTINATO"):
        if base.endswith(s):
            base = base[: -len(s)]
    cand = cart / ("%s_%s%s" % (base, suffisso, p.suffix))
    i = 2
    while cand.exists():
        cand = cart / ("%s_%s (%d)%s" % (base, suffisso, i, p.suffix))
        i += 1
    return cand


def anonimizza_file(analisi, entita_scelte, archivio, cartella_uscita=None, pulisci_metadati=True):
    out = nome_uscita(analisi.path, "ANON", cartella_uscita)
    piano = Piano(archivio, entita_scelte)
    regioni = []
    _prepara_zone_codice(analisi, archivio, piano)
    if not piano.regex and not (analisi.zone and analisi.formato in ("pdf", "immagine")):
        shutil.copyfile(analisi.path, out)
        n = 0
    elif analisi.formato == "testo":
        n = scrivi_testo(analisi.path, out, piano.sostituisci)
    elif analisi.formato == "office":
        n = scrivi_office(analisi.path, out, piano.regex,
                          lambda m: piano.token_per(m.group(0)), pulisci_metadati)
    elif analisi.formato == "pdf":
        n = scrivi_pdf(analisi, out, piano.regex,
                       lambda m: piano.token_per(m.group(0)), pulisci_metadati)
    elif analisi.formato == "immagine":
        n, regioni = anonimizza_immagine(analisi, out, piano, archivio)
    else:
        raise ValueError("Formato non supportato")
    chiudi_anteprima(analisi)
    zc = sum(1 for z in analisi.zone if z.get("tipo") == "codice")
    zn = len(analisi.zone) - zc
    note = "; ".join(x for x in (("%d zone con codice" % zc) if zc else "",
                                 ("%d zone coperte" % zn) if zn else "") if x)
    did = archivio.registra_documento("anonimizza", analisi.path, out, analisi.formato, n, piano.conteggi, note)
    for b, png, eid in regioni:
        archivio.salva_regione(did, 0, b, png, eid)
    archivio.commit()
    return out, n


def ripristina_file(path, archivio, cartella_uscita=None):
    est = Path(path).suffix.lower()
    out = nome_uscita(path, "RIPRISTINATO", cartella_uscita)
    rip = Ripristino(archivio)
    nota = ""
    if est in EST_TESTO:
        n = scrivi_testo(path, out, rip.sostituisci)
    elif est in EST_OFFICE:
        n = scrivi_office(path, out, TOKEN_RE, rip.valore)
    elif est in EST_PDF:
        n = _ripristina_pdf(path, out, archivio, rip)
    elif est in EST_IMG:
        n, nota = ripristina_immagine(path, out, archivio, rip)
    else:
        raise ValueError("Formato non supportato: %s" % est)
    archivio.registra_documento("ripristina", path, out, est, n, note=nota)
    return out, n, sorted(rip.mancanti), nota


def anonimizza_testo_libero(testo, archivio, usa_ner=True):
    ent = rileva(testo, archivio, usa_ner)
    piano = Piano(archivio, ent)
    out, n = piano.sostituisci(testo)
    return out, n


def ripristina_testo_libero(testo, archivio):
    rip = Ripristino(archivio)
    out, n = rip.sostituisci(testo)
    return out, n, sorted(rip.mancanti)
