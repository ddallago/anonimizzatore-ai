# -*- coding: utf-8 -*-
"""Anonimizzatore AI - interfaccia grafica (Mac e Windows)."""
import os
import sys
import csv
import base64
import queue
import shutil
import threading
import subprocess
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motore as M  # noqa: E402

if getattr(sys, "frozen", False):
    # app compilata: niente console, gli errori vanno in un file di log
    try:
        _log = open(M.cartella_dati() / "errori.log", "a", encoding="utf-8")
        sys.stdout = sys.stdout or _log
        sys.stderr = _log
    except Exception:
        pass

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    DND = True
except Exception:
    DND = False

FILTRO = [("Documenti supportati", " ".join("*" + e for e in sorted(M.EST_TUTTE))),
          ("Tutti i file", "*.*")]


def apri_nel_finder(path):
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
        elif os.name == "nt":
            subprocess.Popen(["explorer", "/select,", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(Path(path).parent)])
    except Exception:
        pass


# ======================================================================= revisione
COL_SI = "#E07000"      # dato incluso
COL_ZONA = "#1F3B73"    # zona sostituita da un codice
COL_NO = "#9A9A9A"      # dato escluso
SFONDO_SI = "#FFD9B0"
SFONDO_NO = "#E4E4E4"


class DialogoArea(tk.Toplevel):
    """Chiede cosa fare con un'area selezionata sulla pagina."""

    def __init__(self, master, testo):
        super().__init__(master)
        self.title("Area selezionata")
        self.transient(master)
        self.resizable(False, False)
        self.risultato = None
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both", expand=True)
        if testo:
            ttk.Label(f, text="Nell'area c'è questo testo (puoi correggerlo):").pack(anchor="w")
        else:
            ttk.Label(f, text="Nell'area non c'è testo leggibile (firma, timbro, logo...).\n"
                              "Descrizione facoltativa, es. «Firma del titolare»:").pack(anchor="w")
        self.var_testo = tk.StringVar(value=testo)
        ttk.Entry(f, textvariable=self.var_testo, width=56).pack(fill="x", pady=(4, 10))

        box1 = ttk.LabelFrame(f, text=" Dati da sostituire (tornano col ripristino) ", padding=10)
        box1.pack(fill="x")
        if testo:
            r = ttk.Frame(box1)
            r.pack(fill="x")
            ttk.Button(r, text="Sostituisci questo testo con un codice in tutto il file",
                       command=self._testo).pack(side="left", fill="x", expand=True)
            self.cmb = ttk.Combobox(r, values=M.TIPI_DATI, state="readonly", width=11)
            self.cmb.set("PERSONA")
            self.cmb.pack(side="left", padx=(6, 0))
        ttk.Button(box1, text="Sostituisci solo questa zona con un codice [ZONA]",
                   command=self._zona_codice).pack(fill="x", pady=(6 if testo else 0, 0))
        ttk.Label(box1, text="La zona diventa un codice; col ripristino torna com'era\n"
                             "(nei PDF e nelle immagini) o come testo negli altri file.",
                  foreground="#555").pack(anchor="w", pady=(4, 0))

        box2 = ttk.LabelFrame(f, text=" Da eliminare per sempre ", padding=10)
        box2.pack(fill="x", pady=(10, 0))
        ttk.Button(box2, text="Copri in nero (non si ripristina)", command=self._nera).pack(fill="x")

        ttk.Button(f, text="Annulla", command=self.destroy).pack(fill="x", pady=(12, 0))
        try:
            self.update_idletasks()
            px = master.winfo_rootx() + (master.winfo_width() - self.winfo_reqwidth()) // 2
            py = master.winfo_rooty() + (master.winfo_height() - self.winfo_reqheight()) // 3
            self.geometry("+%d+%d" % (max(px, 0), max(py, 0)))
        except Exception:
            pass
        self.grab_set()

    def _testo(self):
        t = self.var_testo.get().strip()
        if t:
            self.risultato = ("testo", t, self.cmb.get())
        self.destroy()

    def _zona_codice(self):
        self.risultato = ("zona_codice", self.var_testo.get().strip())
        self.destroy()

    def _nera(self):
        self.risultato = ("zona_nera",)
        self.destroy()


class FinestraRevisione(tk.Toplevel):
    """Revisione dei dati prima del salvataggio.
    PDF e immagini: pagina vera con i riquadri (clic = includi/escludi, trascina = nuova area).
    Word/Excel/PowerPoint/testo: testo evidenziato (clic = includi/escludi, seleziona + pulsante = aggiungi)."""

    def __init__(self, master, archivio, analisi, entita):
        super().__init__(master)
        self.archivio = archivio
        self.analisi = analisi
        self.entita = entita
        self.scelte = {k: True for k in entita}
        self.risultato = None
        self.grafica = analisi.formato in ("pdf", "immagine")
        self.pagina = 0
        self.zoom = 1.0
        self._cache_box = {}
        self._img = None
        self._fattore = 1.0
        self._drag = None
        self.title("Controlla i dati - %s" % Path(analisi.path).name)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry("%dx%d" % (min(1360, sw - 80), min(860, sh - 100)))
        self.transient(master)

        testa = ttk.Frame(self, padding=(12, 10, 12, 4))
        testa.pack(fill="x")
        ttk.Label(testa, text="Controlla i dati da nascondere in: %s" % Path(analisi.path).name,
                  font=("", 14, "bold")).pack(anchor="w")
        if self.grafica:
            aiuto = ("Arancione = verrà nascosto · Grigio = resta visibile.   Clic su un riquadro per cambiarlo.   "
                     "Trascina il mouse su una zona (nomi sfuggiti, firme, timbri): scegli se sostituirla con un codice "
                     "che si ripristina (blu) o coprirla per sempre (nero). Clic su una zona per toglierla.")
        else:
            aiuto = ("Arancione = verrà nascosto · Grigio = resta visibile.   Clic su un dato evidenziato per cambiarlo.   "
                     "Per aggiungerne uno: selezionalo col mouse e premi «Nascondi la selezione».")
        ttk.Label(testa, text=aiuto, foreground="#444", wraplength=1250).pack(anchor="w", pady=(2, 0))
        if analisi.avvisi:
            ttk.Label(testa, text="Attenzione: " + "; ".join(analisi.avvisi), foreground="#b00020").pack(anchor="w")

        pan = ttk.PanedWindow(self, orient="horizontal")
        pan.pack(fill="both", expand=True, padx=12, pady=6)
        sx = ttk.Frame(pan)
        dx = ttk.Frame(pan)
        pan.add(sx, weight=3)
        pan.add(dx, weight=2)
        if self.grafica:
            self._costruisci_vista_pagina(sx)
        else:
            self._costruisci_vista_testo(sx)
        self._costruisci_elenco(dx)

        bot = ttk.Frame(self, padding=(12, 4, 12, 12))
        bot.pack(fill="x")
        ttk.Button(bot, text="Annulla tutto", command=self._annulla).pack(side="left")
        ttk.Button(bot, text="Salta questo file", command=self._salta).pack(side="left", padx=6)
        self.lbl_conta = ttk.Label(bot, text="", foreground="#444")
        self.lbl_conta.pack(side="left", padx=14)
        ttk.Button(bot, text="Conferma e salva", command=self._conferma).pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self._annulla)

        self._riempi_elenco()
        self.after(30, lambda: self._sash(pan))
        if self.grafica:
            self.after(90, self._mostra_pagina)
        else:
            self._evidenzia_testo()
        self._aggiorna_conta()
        self.grab_set()

    def _sash(self, pan):
        try:
            self.update_idletasks()
            pan.sashpos(0, int(pan.winfo_width() * 0.64))
        except Exception:
            pass

    # ------------------------------------------------------------ vista pagina (PDF / immagini)
    def _costruisci_vista_pagina(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=(0, 4))
        self.npag = M.num_pagine(self.analisi)
        ttk.Button(bar, text="◀", width=3, command=lambda: self._vai(-1)).pack(side="left")
        self.lbl_pag = ttk.Label(bar, text="")
        self.lbl_pag.pack(side="left", padx=6)
        ttk.Button(bar, text="▶", width=3, command=lambda: self._vai(1)).pack(side="left")
        ttk.Button(bar, text="−", width=3, command=lambda: self._zoom(1 / 1.25)).pack(side="left", padx=(16, 0))
        ttk.Button(bar, text="+", width=3, command=lambda: self._zoom(1.25)).pack(side="left")
        ttk.Button(bar, text="Adatta", command=lambda: self._zoom(None)).pack(side="left", padx=4)
        fr = ttk.Frame(parent)
        fr.pack(fill="both", expand=True)
        self.cv = tk.Canvas(fr, background="#5a5a5a", highlightthickness=0, cursor="crosshair")
        sy = ttk.Scrollbar(fr, orient="vertical", command=self.cv.yview)
        sxb = ttk.Scrollbar(fr, orient="horizontal", command=self.cv.xview)
        self.cv.configure(yscrollcommand=sy.set, xscrollcommand=sxb.set)
        self.cv.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sxb.grid(row=1, column=0, sticky="ew")
        fr.rowconfigure(0, weight=1)
        fr.columnconfigure(0, weight=1)
        self.cv.bind("<ButtonPress-1>", self._premi)
        self.cv.bind("<B1-Motion>", self._trascina)
        self.cv.bind("<ButtonRelease-1>", self._rilascia)
        self.cv.bind("<MouseWheel>", lambda e: self.cv.yview_scroll(int(-e.delta / (1 if sys.platform == "darwin" else 120)), "units"))
        self.cv.bind("<Button-4>", lambda e: self.cv.yview_scroll(-3, "units"))
        self.cv.bind("<Button-5>", lambda e: self.cv.yview_scroll(3, "units"))

    def _vai(self, d):
        nuova = min(max(self.pagina + d, 0), self.npag - 1)
        if nuova != self.pagina:
            self.pagina = nuova
            self._mostra_pagina()
            self.cv.yview_moveto(0)

    def _zoom(self, f):
        self.zoom = 1.0 if f is None else min(max(self.zoom * f, 0.3), 5.0)
        self._mostra_pagina()

    def _box_pagina(self, p):
        if p not in self._cache_box:
            try:
                self._cache_box[p] = M.box_entita(self.analisi, p, self.entita)
            except Exception:
                self._cache_box[p] = []
        return self._cache_box[p]

    def _mostra_pagina(self):
        self.update_idletasks()
        larg = max(self.cv.winfo_width() - 24, 400) * self.zoom
        try:
            png, self._fattore = M.render_pagina(self.analisi, self.pagina, larg)
        except Exception as e:
            self.cv.delete("all")
            self.cv.create_text(20, 20, anchor="nw", text="Anteprima non disponibile: %s" % e, fill="white")
            return
        self._img = tk.PhotoImage(data=base64.b64encode(png))
        self.cv.delete("all")
        self.cv.create_image(10, 10, anchor="nw", image=self._img, tags=("pagina",))
        self.cv.configure(scrollregion=(0, 0, self._img.width() + 20, self._img.height() + 20))
        self.lbl_pag.config(text="Pagina %d di %d" % (self.pagina + 1, self.npag))
        self._disegna_riquadri()

    def _a_schermo(self, r):
        f = self._fattore
        return (10 + r[0] * f, 10 + r[1] * f, 10 + r[2] * f, 10 + r[3] * f)

    def _a_pagina(self, x0, y0, x1, y1):
        f = self._fattore
        xa, xb = sorted((x0, x1))
        ya, yb = sorted((y0, y1))
        return ((xa - 10) / f, (ya - 10) / f, (xb - 10) / f, (yb - 10) / f)

    def _disegna_riquadri(self):
        self.cv.delete("box")
        for i, (k, r) in enumerate(self._box_pagina(self.pagina)):
            x0, y0, x1, y1 = self._a_schermo(r)
            si = self.scelte.get(k, False)
            self.cv.create_rectangle(x0 - 1, y0 - 1, x1 + 1, y1 + 1, outline=COL_SI if si else COL_NO,
                                     width=3 if si else 2, dash=() if si else (4, 3),
                                     tags=("box", "ent", "k:" + k))
        for j, z in enumerate(self.analisi.zone):
            if z["pagina"] != self.pagina:
                continue
            x0, y0, x1, y1 = self._a_schermo(z["rect"])
            if z.get("tipo") == "codice":
                self.cv.create_rectangle(x0, y0, x1, y1, fill=COL_ZONA, outline="white", width=1,
                                         tags=("box", "zona", "z:%d" % j))
                etich = "ZONA" + (" · " + z["valore"][:30] if z.get("valore") else "")
                self.cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=etich, fill="white",
                                    font=("", max(8, min(12, int((y1 - y0) * 0.45)))), tags=("box", "zona"))
            else:
                self.cv.create_rectangle(x0, y0, x1, y1, fill="black", outline="#E07000", width=1,
                                         tags=("box", "zona", "z:%d" % j))

    def _premi(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        self._drag = (x, y, None)

    def _trascina(self, e):
        if not self._drag:
            return
        x0, y0, rid = self._drag
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        if rid is None:
            rid = self.cv.create_rectangle(x0, y0, x, y, outline="#1565c0", width=2, dash=(5, 3))
        else:
            self.cv.coords(rid, x0, y0, x, y)
        self._drag = (x0, y0, rid)

    def _rilascia(self, e):
        if not self._drag:
            return
        x0, y0, rid = self._drag
        self._drag = None
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        if rid is not None:
            self.cv.delete(rid)
        if abs(x - x0) < 6 and abs(y - y0) < 6:
            self._clic(x, y)
        else:
            self._area(self._a_pagina(x0, y0, x, y))

    def _clic(self, x, y):
        # zone nere (sopra a tutto): clic = togli
        for j in range(len(self.analisi.zone) - 1, -1, -1):
            z = self.analisi.zone[j]
            if z["pagina"] != self.pagina:
                continue
            x0, y0, x1, y1 = self._a_schermo(z["rect"])
            if x0 - 2 <= x <= x1 + 2 and y0 - 2 <= y <= y1 + 2:
                del self.analisi.zone[j]
                self._disegna_riquadri()
                self._aggiorna_conta()
                return
        # riquadri dei dati: il piu' piccolo che contiene il punto
        presi = []
        for k, r in self._box_pagina(self.pagina):
            x0, y0, x1, y1 = self._a_schermo(r)
            if x0 - 3 <= x <= x1 + 3 and y0 - 3 <= y <= y1 + 3:
                presi.append(((x1 - x0) * (y1 - y0), k))
        if presi:
            self._commuta(min(presi)[1])

    def _area(self, rect):
        if rect[2] - rect[0] < 2 or rect[3] - rect[1] < 2:
            return
        try:
            testo = M.testo_in_area(self.analisi, self.pagina, rect)
        except Exception:
            testo = ""
        d = DialogoArea(self, testo)
        self.wait_window(d)
        if not d.risultato:
            return
        if d.risultato[0] == "zona_codice":
            self.analisi.zone.append({"pagina": self.pagina, "rect": rect, "tipo": "codice",
                                      "valore": d.risultato[1]})
        elif d.risultato[0] == "zona_nera":
            self.analisi.zone.append({"pagina": self.pagina, "rect": rect, "tipo": "nera"})
        else:
            _, t, tipo = d.risultato
            self._nuovo_dato(t, tipo)
            return
        self._disegna_riquadri()
        self._aggiorna_conta()

    # ------------------------------------------------------------ vista testo (Office / testo)
    def _costruisci_vista_testo(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=(0, 4))
        ttk.Button(bar, text="Nascondi la selezione", command=self._da_selezione).pack(side="left")
        ttk.Label(bar, text="  (vista del testo: l'impaginazione originale resta nel file salvato)",
                  foreground="#666").pack(side="left")
        fr = ttk.Frame(parent)
        fr.pack(fill="both", expand=True)
        self.txt = tk.Text(fr, wrap="word", font=("", 13), padx=12, pady=10, cursor="xterm",
                           relief="flat", highlightthickness=1, highlightbackground="#ccc")
        sb = ttk.Scrollbar(fr, orient="vertical", command=self.txt.yview)
        self.txt.configure(yscrollcommand=sb.set)
        self.txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.txt.insert("1.0", self.analisi.testo)
        self.txt.bind("<Key>", lambda e: "break" if e.keysym not in ("Left", "Right", "Up", "Down", "Prior", "Next",
                                                                     "Home", "End") and not (e.state & 0x8 or e.state & 0x4) else None)
        self.txt.bind("<ButtonRelease-1>", self._clic_testo)
        self.txt.tag_configure("si", background=SFONDO_SI)
        self.txt.tag_configure("no", background=SFONDO_NO, foreground="#555")
        self.txt.tag_raise("sel")

    def _evidenzia_testo(self):
        t = self.txt
        for tag in t.tag_names():
            if tag.startswith("k:") or tag in ("si", "no"):
                t.tag_remove(tag, "1.0", "end")
        rx = M._mappa_forme(self.entita)
        if rx is None:
            return
        testo = self.analisi.testo
        for m in rx.finditer(testo):
            k = M.chiave(m.group(0))
            if k not in self.entita:
                continue
            a, b = "1.0+%dc" % m.start(), "1.0+%dc" % m.end()
            t.tag_add("si" if self.scelte.get(k) else "no", a, b)
            t.tag_add("k:" + k, a, b)

    def _clic_testo(self, e):
        try:
            if self.txt.tag_ranges("sel"):
                return
        except tk.TclError:
            pass
        idx = self.txt.index("@%d,%d" % (e.x, e.y))
        for tag in self.txt.tag_names(idx):
            if tag.startswith("k:"):
                self._commuta(tag[2:])
                return

    def _da_selezione(self):
        try:
            t = self.txt.get("sel.first", "sel.last").strip()
        except tk.TclError:
            messagebox.showinfo(M.APP_NOME, "Seleziona prima il testo da nascondere.", parent=self)
            return
        if not t:
            return
        tipo = simpledialog.askstring("Tipo", "Tipo per «%s»\n(%s)" % (t[:60], ", ".join(M.TIPI_DATI)),
                                      initialvalue="PERSONA", parent=self)
        if tipo is None:
            return
        self._nuovo_dato(t, tipo)

    # ------------------------------------------------------------ elenco a destra
    def _costruisci_elenco(self, parent):
        ttk.Label(parent, text="Dati trovati", font=("", 13, "bold")).pack(anchor="w")
        fr = ttk.Frame(parent)
        fr.pack(fill="both", expand=True, pady=4)
        cols = ("sel", "tipo", "valore", "volte", "codice")
        self.tv = ttk.Treeview(fr, columns=cols, show="headings", selectmode="browse")
        for c, t, w in (("sel", "Nascondi", 70), ("tipo", "Tipo", 90), ("valore", "Valore", 220),
                        ("volte", "Volte", 50), ("codice", "Codice", 120)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=w, anchor="center" if c in ("sel", "volte") else "w")
        sb = ttk.Scrollbar(fr, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tv.tag_configure("no", foreground="#888")
        self.tv.bind("<ButtonRelease-1>", self._clic_elenco)
        self.tv.bind("<Double-1>", self._cambia_tipo)
        b = ttk.Frame(parent)
        b.pack(fill="x")
        ttk.Button(b, text="Nascondi tutto", command=lambda: self._tutti(True)).pack(side="left")
        ttk.Button(b, text="Mostra tutto", command=lambda: self._tutti(False)).pack(side="left", padx=4)
        ttk.Button(b, text="Aggiungi termine...", command=self._aggiungi).pack(side="left")
        self.var_ricorda = tk.BooleanVar(value=False)
        ttk.Checkbutton(parent, text="Ricorda i dati lasciati visibili come 'mai anonimizzare'",
                        variable=self.var_ricorda).pack(anchor="w", pady=(6, 0))
        ttk.Label(parent, text="Clic sulla riga: vai alla pagina e cambia. Doppio clic: cambia il tipo.",
                  foreground="#666").pack(anchor="w")

    def _ordine(self):
        return sorted(self.entita.items(), key=lambda kv: (M.TIPI.index(kv[1]["tipo"]) if kv[1]["tipo"] in M.TIPI
                                                           else 99, kv[1]["valore"].lower()))

    def _riempi_elenco(self):
        sel = self.tv.selection()
        self.tv.delete(*self.tv.get_children())
        for k, r in self._ordine():
            si = self.scelte.get(k, False)
            self.tv.insert("", "end", iid=k, values=("✓" if si else "—", r["tipo"], r["valore"], r["conteggio"],
                                                     r.get("token") or "(nuovo)"), tags=() if si else ("no",))
        for s in sel:
            if self.tv.exists(s):
                self.tv.selection_set(s)

    def _clic_elenco(self, e):
        if self.tv.identify_region(e.x, e.y) != "cell":
            return
        k = self.tv.identify_row(e.y)
        if not k:
            return
        if self.tv.identify_column(e.x) == "#1":
            self._commuta(k)
            return
        # porta alla pagina dove compare
        if self.grafica:
            if not any(kk == k for kk, _ in self._box_pagina(self.pagina)):
                for p in range(self.npag):
                    if any(kk == k for kk, _ in self._box_pagina(p)):
                        self.pagina = p
                        self._mostra_pagina()
                        break
            for kk, r in self._box_pagina(self.pagina):
                if kk == k:
                    x0, y0, x1, y1 = self._a_schermo(r)
                    h = max(self._img.height() if self._img else 1, 1)
                    self.cv.yview_moveto(max(0, (y0 - 120) / (h + 20)))
                    rid = self.cv.create_rectangle(x0 - 5, y0 - 5, x1 + 5, y1 + 5, outline="#1565c0", width=3)
                    self.after(900, lambda i=rid: self.cv.delete(i))
                    break
        else:
            rng = self.txt.tag_ranges("k:" + k)
            if rng:
                self.txt.see(rng[0])

    def _commuta(self, k):
        if k not in self.scelte:
            return
        self.scelte[k] = not self.scelte[k]
        self._ridisegna()

    def _tutti(self, v):
        for k in self.scelte:
            self.scelte[k] = v
        self._ridisegna()

    def _ridisegna(self):
        self._riempi_elenco()
        if self.grafica:
            self._disegna_riquadri()
        else:
            self._evidenzia_testo()
        self._aggiorna_conta()

    def _aggiorna_conta(self):
        n = sum(1 for v in self.scelte.values() if v)
        zc = sum(1 for z in self.analisi.zone if z.get("tipo") == "codice")
        zn = len(self.analisi.zone) - zc
        msg = "%d dati da nascondere su %d" % (n, len(self.scelte))
        if zc:
            msg += " · %d zone con codice" % zc
        if zn:
            msg += " · %d zone coperte in nero" % zn
        self.lbl_conta.config(text=msg)

    def _cambia_tipo(self, ev):
        k = self.tv.identify_row(ev.y)
        if not k or self.entita[k].get("token"):
            return
        nuovo = simpledialog.askstring("Tipo", "Tipo per '%s'\n(%s)" % (self.entita[k]["valore"], ", ".join(M.TIPI_DATI)),
                                       initialvalue=self.entita[k]["tipo"], parent=self)
        if nuovo and nuovo.strip().upper() in M.TIPI_DATI:
            self.entita[k]["tipo"] = nuovo.strip().upper()
            self._riempi_elenco()

    def _aggiungi(self):
        t = simpledialog.askstring("Aggiungi termine", "Testo da nascondere (es. un nome sfuggito):", parent=self)
        if not t or not t.strip():
            return
        tipo = simpledialog.askstring("Tipo", "Tipo (%s):" % ", ".join(M.TIPI_DATI), initialvalue="PERSONA", parent=self)
        if tipo is None:
            return
        self._nuovo_dato(t, tipo, chiedi_dizionario=True)

    def _nuovo_dato(self, t, tipo, chiedi_dizionario=False):
        tipo = (tipo or "ALTRO").strip().upper()
        if tipo not in M.TIPI_DATI:
            tipo = "ALTRO"
        t = M.norm(t)
        rx = M.regex_termini([t])
        forme = {m.group(0) for m in rx.finditer(self.analisi.testo)} if rx else set()
        k = M.chiave(t)
        ex = self.archivio.entita_per_chiave(k)
        if k in self.entita:
            self.entita[k]["forme"] |= forme
        else:
            self.entita[k] = {"tipo": ex[1] if ex else tipo, "valore": t, "forme": forme | {t},
                              "conteggio": max(len(forme), 1), "token": ex[2] if ex else None}
        self.scelte[k] = True
        if chiedi_dizionario and messagebox.askyesno(
                "Dizionario", "Aggiungere «%s» al dizionario, per nasconderlo sempre?" % t, parent=self):
            self.archivio.aggiungi_dizionario(t, tipo)
        self._cache_box = {}
        self._ridisegna()
        if not forme and not self.grafica:
            messagebox.showinfo(M.APP_NOME, "Attenzione: «%s» non compare nel testo così com'è scritto." % t,
                                parent=self)

    # ------------------------------------------------------------ chiusura
    def _conferma(self):
        self.risultato = {k: r for k, r in self.entita.items() if self.scelte.get(k)}
        if self.var_ricorda.get():
            for k, r in self.entita.items():
                if not self.scelte.get(k):
                    self.archivio.aggiungi_esclusione(r["valore"])
        self._chiudi()

    def _salta(self):
        self.risultato = "salta"
        self.analisi.zone = []
        self._chiudi()

    def _annulla(self):
        self.risultato = "annulla"
        self.analisi.zone = []
        self._chiudi()

    def _chiudi(self):
        M.chiudi_anteprima(self.analisi)
        self.destroy()


# ======================================================================= versione Pro
class FinestraPro(tk.Toplevel):
    """Mostra le caratteristiche della versione Pro e apre una email gia' compilata."""

    def __init__(self, master):
        super().__init__(master)
        self.title("%s Pro" % M.APP_NOME)
        self.resizable(False, False)
        self.transient(master)
        box = ttk.Frame(self, padding=22)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text="%s Pro" % M.APP_NOME, style="Titolo.TLabel").pack(anchor="w")
        ttk.Label(box, text="Per le aziende che passano all'AI molti documenti, ogni giorno. In arrivo: "
                           "scrivimi per averla tra i primi o provarla nella tua azienda.", wraplength=500,
                  foreground="#555").pack(anchor="w", pady=(2, 14))
        for titolo, descr in M.PRO_CARATTERISTICHE:
            r = ttk.Frame(box)
            r.pack(fill="x", anchor="w", pady=3)
            ttk.Label(r, text="\u2713", foreground="#1F7A4D", font=("", 12, "bold")).pack(side="left", anchor="n")
            t = ttk.Frame(r)
            t.pack(side="left", fill="x", padx=(8, 0))
            ttk.Label(t, text=titolo, font=("", 12, "bold")).pack(anchor="w")
            ttk.Label(t, text=descr, wraplength=460, foreground="#444").pack(anchor="w")
        ttk.Label(box, text="La versione gratuita resta completa per un file alla volta.",
                  foreground="#555").pack(anchor="w", pady=(16, 10))
        bt = ttk.Frame(box)
        bt.pack(fill="x")
        ttk.Button(bt, text="Scrivimi per la versione Pro", style="Grande.TButton",
                   command=self._scrivi).pack(side="left")
        ttk.Button(bt, text="Chiudi", command=self.destroy).pack(side="right")
        ttk.Label(box, text="Si apre il programma di posta con il messaggio pronto per %s" % M.EMAIL_PRO,
                  foreground="#777").pack(anchor="w", pady=(10, 0))

    def _scrivi(self):
        import webbrowser
        url = M.mailto_pro()
        try:
            ok = webbrowser.open(url)
        except Exception:
            ok = False
        if not ok:
            try:
                if sys.platform == "darwin":
                    subprocess.Popen(["open", url])
                elif sys.platform.startswith("win"):
                    os.startfile(url)  # noqa
                else:
                    subprocess.Popen(["xdg-open", url])
                ok = True
            except Exception:
                ok = False
        if not ok:
            self.clipboard_clear()
            self.clipboard_append(M.EMAIL_PRO)
            messagebox.showinfo("Versione Pro", "Non trovo un programma di posta. Scrivi a %s "
                                "(indirizzo copiato negli appunti)." % M.EMAIL_PRO, parent=self)


# ======================================================================= app
class App:
    def __init__(self):
        self.root = TkinterDnD.Tk() if DND else tk.Tk()
        self.root.title("%s %s" % (M.APP_NOME, M.VERSIONE))
        self.root.geometry("1040x700")
        self.root.minsize(860, 560)
        self.archivio = M.Archivio()
        self.coda = queue.Queue()
        self.lavoro_in_corso = False
        self._stile()
        self._icona_finestra()
        self._costruisci()
        self.root.after(100, self._leggi_coda)
        threading.Thread(target=self._carica_motori, daemon=True).start()

    # ------------------------------------------------------------ UI
    def _icona_finestra(self):
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        f = base / "icona.png"
        if f.exists():
            try:
                self._img_icona = tk.PhotoImage(file=str(f)).subsample(4, 4)
                self.root.iconphoto(True, self._img_icona)
            except Exception:
                pass

    def _stile(self):
        st = ttk.Style()
        if sys.platform not in ("darwin",):
            try:
                st.theme_use("clam")
            except Exception:
                pass
        st.configure("Titolo.TLabel", font=("", 18, "bold"))
        st.configure("Grande.TButton", font=("", 13, "bold"), padding=(18, 10))

    def _costruisci(self):
        top = ttk.Frame(self.root)
        top.pack(fill="x", padx=16, pady=(14, 6))
        ttk.Label(top, text=M.APP_NOME, style="Titolo.TLabel").pack(side="left")
        ttk.Label(top, text="   Prepara i documenti per l'AI e rimetti i dati veri nelle risposte").pack(
            side="left", pady=(6, 0))
        self.lbl_motori = ttk.Label(top, text="Caricamento motori...", foreground="#555")
        self.lbl_motori.pack(side="right")
        pro = tk.Label(top, text="\u2605 Versione Pro", fg="#1F3B73", cursor="hand2",
                       font=("", 12, "bold underline"))
        pro.pack(side="right", padx=(0, 18), pady=(4, 0))
        pro.bind("<Button-1>", lambda e: FinestraPro(self.root))

        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        self._tab_anonimizza()
        self._tab_ripristina()
        self._tab_testo()
        self._tab_dizionario()
        self._tab_mappa()
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self._aggiorna_tab())

    def _lista_file(self, parent):
        fr = ttk.Frame(parent)
        tv = ttk.Treeview(fr, columns=("file", "cartella", "stato"), show="headings", height=7)
        tv.heading("file", text="File")
        tv.heading("cartella", text="Cartella")
        tv.heading("stato", text="Stato")
        tv.column("file", width=280)
        tv.column("cartella", width=420)
        tv.column("stato", width=200)
        sb = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        tv.bind("<Double-1>", lambda e: self._apri_da_lista(tv, e))
        if DND:
            tv.drop_target_register(DND_FILES)
            tv.dnd_bind("<<Drop>>", lambda e: self._aggiungi_percorsi(tv, self.root.tk.splitlist(e.data)))
        return fr, tv

    def _bar_file(self, parent, tv):
        bar = ttk.Frame(parent)
        ttk.Button(bar, text="Aggiungi file...", command=lambda: self._scegli_file(tv)).pack(side="left")
        ttk.Button(bar, text="Rimuovi selezionati",
                   command=lambda: [tv.delete(i) for i in tv.selection()]).pack(side="left", padx=4)
        ttk.Button(bar, text="Svuota elenco", command=lambda: tv.delete(*tv.get_children())).pack(side="left")
        if DND:
            ttk.Label(bar, text="  oppure trascina qui i file", foreground="#555").pack(side="left")
        return bar

    def _log_box(self, parent):
        fr = ttk.Frame(parent)
        txt = tk.Text(fr, height=9, wrap="word", font=("Menlo" if sys.platform == "darwin" else "Consolas", 11),
                      relief="flat", borderwidth=1, highlightthickness=1, highlightbackground="#ccc")
        sb = ttk.Scrollbar(fr, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set, state="disabled")
        txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        txt.tag_configure("err", foreground="#b00020")
        txt.tag_configure("ok", foreground="#1b5e20")
        return fr, txt

    def _cartella_uscita(self, parent, var):
        fr = ttk.Frame(parent)
        ttk.Label(fr, text="Salva il risultato:").pack(side="left")
        ttk.Radiobutton(fr, text="nella stessa cartella del file", variable=var, value="").pack(side="left", padx=6)

        def scegli():
            d = filedialog.askdirectory(parent=self.root)
            if d:
                var.set(d)
        rb = ttk.Radiobutton(fr, text="in un'altra cartella...", variable=var, value="__scegli__", command=scegli)
        rb.pack(side="left")
        ttk.Label(fr, textvariable=var, foreground="#555").pack(side="left", padx=6)
        return fr

    def _tab_anonimizza(self):
        t = ttk.Frame(self.nb, padding=12)
        self.nb.add(t, text="  1 · Anonimizza file  ")
        ttk.Label(t, text="File da passare all'AI (testo, Word, Excel, PowerPoint, PDF, immagini):").pack(anchor="w")
        fr, self.tv_anon = self._lista_file(t)
        fr.pack(fill="both", expand=True, pady=6)
        self._bar_file(t, self.tv_anon).pack(fill="x")

        opz = ttk.Frame(t)
        opz.pack(fill="x", pady=(10, 4))
        self.var_rivedi = tk.BooleanVar(value=True)
        self.var_ner = tk.BooleanVar(value=True)
        self.var_meta = tk.BooleanVar(value=True)
        ttk.Checkbutton(opz, text="Fammi controllare i dati trovati prima di salvare",
                        variable=self.var_rivedi).pack(side="left")
        self.chk_ner = ttk.Checkbutton(opz, text="Riconoscimento automatico nomi e aziende",
                                       variable=self.var_ner)
        self.chk_ner.pack(side="left", padx=14)
        ttk.Checkbutton(opz, text="Togli autore e metadati", variable=self.var_meta).pack(side="left")
        self.var_out_anon = tk.StringVar(value="")
        self._cartella_uscita(t, self.var_out_anon).pack(fill="x", pady=4)

        self.btn_anon = ttk.Button(t, text="ANONIMIZZA", style="Grande.TButton", command=self._avvia_anonimizza)
        self.btn_anon.pack(pady=8)
        fr, self.log_anon = self._log_box(t)
        fr.pack(fill="both", expand=True)

    def _tab_ripristina(self):
        t = ttk.Frame(self.nb, padding=12)
        self.nb.add(t, text="  2 · Ripristina file  ")
        ttk.Label(t, text="File restituiti dall'AI con i codici [PERSONA_001], [AZIENDA_002]... "
                          "Anche di formato diverso dall'originale (es. PDF anonimizzato → Excel dall'AI).").pack(anchor="w")
        fr, self.tv_rip = self._lista_file(t)
        fr.pack(fill="both", expand=True, pady=6)
        self._bar_file(t, self.tv_rip).pack(fill="x")
        self.var_out_rip = tk.StringVar(value="")
        self._cartella_uscita(t, self.var_out_rip).pack(fill="x", pady=(10, 4))
        self.btn_rip = ttk.Button(t, text="RIPRISTINA", style="Grande.TButton", command=self._avvia_ripristina)
        self.btn_rip.pack(pady=8)
        fr, self.log_rip = self._log_box(t)
        fr.pack(fill="both", expand=True)

    def _tab_testo(self):
        t = ttk.Frame(self.nb, padding=12)
        self.nb.add(t, text="  Testo veloce  ")
        ttk.Label(t, text="Per le chat: incolla un testo, anonimizzalo e copialo nell'AI. "
                          "Poi incolla la risposta dell'AI e ripristinala.").pack(anchor="w")
        pan = ttk.PanedWindow(t, orient="horizontal")
        pan.pack(fill="both", expand=True, pady=8)
        sx = ttk.Frame(pan)
        dx = ttk.Frame(pan)
        pan.add(sx, weight=1)
        pan.add(dx, weight=1)
        ttk.Label(sx, text="Testo di partenza").pack(anchor="w")
        self.txt_in = tk.Text(sx, wrap="word", font=("", 12), undo=True)
        self.txt_in.pack(fill="both", expand=True)
        ttk.Label(dx, text="Risultato").pack(anchor="w")
        self.txt_out = tk.Text(dx, wrap="word", font=("", 12))
        self.txt_out.pack(fill="both", expand=True)
        bar = ttk.Frame(t)
        bar.pack(fill="x")
        ttk.Button(bar, text="Incolla", command=self._incolla).pack(side="left")
        ttk.Button(bar, text="Anonimizza  →", command=self._testo_anon).pack(side="left", padx=6)
        ttk.Button(bar, text="Ripristina  →", command=self._testo_rip).pack(side="left")
        ttk.Button(bar, text="Copia risultato", command=self._copia).pack(side="right")
        ttk.Button(bar, text="Pulisci", command=lambda: (self.txt_in.delete("1.0", "end"),
                                                         self.txt_out.delete("1.0", "end"))).pack(side="right", padx=6)
        self.lbl_testo = ttk.Label(t, text="", foreground="#555")
        self.lbl_testo.pack(anchor="w", pady=(6, 0))

    def _tab_dizionario(self):
        t = ttk.Frame(self.nb, padding=12)
        self.nb.add(t, text="  Dizionario  ")
        pan = ttk.PanedWindow(t, orient="horizontal")
        pan.pack(fill="both", expand=True)
        sx = ttk.Frame(pan, padding=(0, 0, 8, 0))
        dx = ttk.Frame(pan, padding=(8, 0, 0, 0))
        pan.add(sx, weight=1)
        pan.add(dx, weight=1)

        ttk.Label(sx, text="Anonimizza SEMPRE", font=("", 13, "bold")).pack(anchor="w")
        ttk.Label(sx, text="Clienti, persone, progetti, sigle interne che vanno sempre nascosti.",
                  foreground="#555").pack(anchor="w")
        f = ttk.Frame(sx)
        f.pack(fill="x", pady=6)
        self.ent_diz = ttk.Entry(f)
        self.ent_diz.pack(side="left", fill="x", expand=True)
        self.cmb_diz = ttk.Combobox(f, values=M.TIPI_DATI, width=11, state="readonly")
        self.cmb_diz.set("AZIENDA")
        self.cmb_diz.pack(side="left", padx=4)
        ttk.Button(f, text="Aggiungi", command=self._diz_aggiungi).pack(side="left")
        self.ent_diz.bind("<Return>", lambda e: self._diz_aggiungi())
        self.tv_diz = ttk.Treeview(sx, columns=("termine", "tipo"), show="headings")
        self.tv_diz.heading("termine", text="Termine")
        self.tv_diz.heading("tipo", text="Tipo")
        self.tv_diz.column("tipo", width=100)
        self.tv_diz.pack(fill="both", expand=True)
        b = ttk.Frame(sx)
        b.pack(fill="x", pady=4)
        ttk.Button(b, text="Rimuovi selezionati", command=self._diz_rimuovi).pack(side="left")
        ttk.Button(b, text="Importa da elenco (txt/csv)...", command=self._diz_importa).pack(side="left", padx=4)

        ttk.Label(dx, text="Non anonimizzare MAI", font=("", 13, "bold")).pack(anchor="w")
        ttk.Label(dx, text="Parole che il programma scambia per nomi ma vanno lasciate (es. nomi di prodotti o marchi).",
                  foreground="#555").pack(anchor="w")
        f = ttk.Frame(dx)
        f.pack(fill="x", pady=6)
        self.ent_escl = ttk.Entry(f)
        self.ent_escl.pack(side="left", fill="x", expand=True)
        ttk.Button(f, text="Aggiungi", command=self._escl_aggiungi).pack(side="left", padx=4)
        self.ent_escl.bind("<Return>", lambda e: self._escl_aggiungi())
        self.tv_escl = ttk.Treeview(dx, columns=("termine",), show="headings")
        self.tv_escl.heading("termine", text="Termine")
        self.tv_escl.pack(fill="both", expand=True)
        ttk.Button(dx, text="Rimuovi selezionati", command=self._escl_rimuovi).pack(anchor="w", pady=4)

    def _tab_mappa(self):
        t = ttk.Frame(self.nb, padding=12)
        self.nb.add(t, text="  Mappa e storico  ")
        f = ttk.Frame(t)
        f.pack(fill="x")
        ttk.Label(f, text="Cerca:").pack(side="left")
        self.var_cerca = tk.StringVar()
        e = ttk.Entry(f, textvariable=self.var_cerca, width=30)
        e.pack(side="left", padx=4)
        e.bind("<KeyRelease>", lambda ev: self._aggiorna_mappa())
        ttk.Button(f, text="Esporta mappa CSV...", command=self._esporta_csv).pack(side="right")
        ttk.Button(f, text="Elimina voce", command=self._elimina_entita).pack(side="right", padx=4)

        pan = ttk.PanedWindow(t, orient="vertical")
        pan.pack(fill="both", expand=True, pady=6)
        a = ttk.Frame(pan)
        b = ttk.Frame(pan)
        pan.add(a, weight=3)
        pan.add(b, weight=2)
        ttk.Label(a, text="Codici e valori reali (validi per tutti i file)").pack(anchor="w")
        self.tv_ent = ttk.Treeview(a, columns=("token", "tipo", "valore", "creato"), show="headings")
        for c, txt, w in (("token", "Codice", 150), ("tipo", "Tipo", 100), ("valore", "Valore reale", 420),
                          ("creato", "Creato", 150)):
            self.tv_ent.heading(c, text=txt)
            self.tv_ent.column(c, width=w)
        sb = ttk.Scrollbar(a, orient="vertical", command=self.tv_ent.yview)
        self.tv_ent.configure(yscrollcommand=sb.set)
        self.tv_ent.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        ttk.Label(b, text="Storico file elaborati (doppio clic: mostra il file)").pack(anchor="w")
        self.tv_doc = ttk.Treeview(b, columns=("data", "op", "orig", "ris", "n"), show="headings")
        for c, txt, w in (("data", "Data", 140), ("op", "Operazione", 100), ("orig", "File di partenza", 300),
                          ("ris", "Risultato", 300), ("n", "Sostituzioni", 90)):
            self.tv_doc.heading(c, text=txt)
            self.tv_doc.column(c, width=w)
        sb2 = ttk.Scrollbar(b, orient="vertical", command=self.tv_doc.yview)
        self.tv_doc.configure(yscrollcommand=sb2.set)
        self.tv_doc.pack(side="left", fill="both", expand=True)
        sb2.pack(side="right", fill="y")
        self.tv_doc.bind("<Double-1>", self._apri_doc)

        g = ttk.Frame(t)
        g.pack(fill="x")
        self.lbl_db = ttk.Label(g, text="", foreground="#555")
        self.lbl_db.pack(side="left")
        ttk.Button(g, text="Cambia database...", command=self._cambia_db).pack(side="right")
        ttk.Button(g, text="Copia di sicurezza...", command=self._backup_db).pack(side="right", padx=4)

    # ------------------------------------------------------------ helpers UI
    def _aggiorna_tab(self):
        i = self.nb.index("current")
        if i == 3:
            self._aggiorna_dizionario()
        elif i == 4:
            self._aggiorna_mappa()

    def _scegli_file(self, tv):
        files = filedialog.askopenfilenames(parent=self.root, filetypes=FILTRO)
        self._aggiungi_percorsi(tv, files)

    def _aggiungi_percorsi(self, tv, percorsi):
        presenti = set(tv.get_children())
        for p in percorsi:
            p = str(p)
            if os.path.isdir(p):
                figli = [str(x) for x in Path(p).iterdir() if x.suffix.lower() in M.EST_TUTTE]
                self._aggiungi_percorsi(tv, figli)
                continue
            if p in presenti:
                continue
            if Path(p).suffix.lower() not in M.EST_TUTTE:
                messagebox.showwarning(M.APP_NOME, "Formato non supportato:\n%s" % Path(p).name)
                continue
            tv.insert("", "end", iid=p, values=(Path(p).name, str(Path(p).parent), "da elaborare"))

    def _apri_da_lista(self, tv, ev):
        k = tv.identify_row(ev.y)
        if k:
            apri_nel_finder(k)

    def _log(self, box, testo, tag=None):
        box.configure(state="normal")
        box.insert("end", testo + "\n", tag)
        box.see("end")
        box.configure(state="disabled")

    def _stato(self, tv, iid, testo):
        if tv.exists(iid):
            v = list(tv.item(iid, "values"))
            v[2] = testo
            tv.item(iid, values=v)

    def _cartella(self, var):
        v = var.get()
        return v if v and v != "__scegli__" else None

    # ------------------------------------------------------------ motori
    def _carica_motori(self):
        nome_ocr, _ = M.motore_ocr()
        ner = M.ner_disponibile()
        self.coda.put(("motori", nome_ocr, ner))

    # ------------------------------------------------------------ coda thread -> UI
    def _leggi_coda(self):
        try:
            while True:
                msg = self.coda.get_nowait()
                tipo = msg[0]
                if tipo == "log":
                    self._log(msg[1], msg[2], msg[3] if len(msg) > 3 else None)
                elif tipo == "stato":
                    self._stato(msg[1], msg[2], msg[3])
                elif tipo == "revisione":
                    _, analisi, entita, evento, contenitore = msg
                    w = FinestraRevisione(self.root, self.archivio, analisi, entita)
                    self.root.wait_window(w)
                    contenitore["r"] = w.risultato
                    evento.set()
                elif tipo == "fine":
                    self.lavoro_in_corso = False
                    self.btn_anon.state(["!disabled"])
                    self.btn_rip.state(["!disabled"])
                    self.root.config(cursor="")
                elif tipo == "motori":
                    _, nome_ocr, ner = msg
                    parti = ["OCR: %s" % (nome_ocr or "non disponibile"),
                             "Nomi: %s" % ("attivo" if ner else "base")]
                    self.lbl_motori.config(text="   ·   ".join(parti))
                    if not ner:
                        self.var_ner.set(False)
                        self.chk_ner.state(["disabled"])
        except queue.Empty:
            pass
        self.root.after(80, self._leggi_coda)

    def _inizio_lavoro(self):
        self.lavoro_in_corso = True
        self.btn_anon.state(["disabled"])
        self.btn_rip.state(["disabled"])
        self.root.config(cursor="watch")

    # ------------------------------------------------------------ anonimizza
    def _avvia_anonimizza(self):
        files = list(self.tv_anon.get_children())
        if not files:
            messagebox.showinfo(M.APP_NOME, "Aggiungi almeno un file.")
            return
        self._inizio_lavoro()
        opz = dict(rivedi=self.var_rivedi.get(), ner=self.var_ner.get(), meta=self.var_meta.get(),
                   cartella=self._cartella(self.var_out_anon))
        threading.Thread(target=self._lavoro_anonimizza, args=(files, opz), daemon=True).start()

    def _lavoro_anonimizza(self, files, opz):
        log = lambda t, tag=None: self.coda.put(("log", self.log_anon, t, tag))
        try:
            for f in files:
                nome = Path(f).name
                self.coda.put(("stato", self.tv_anon, f, "lettura..."))
                log("» %s" % nome)
                try:
                    a = M.analizza(f)
                    for av in a.avvisi:
                        log("  attenzione: " + av, "err")
                    ent = M.rileva(a.testo, self.archivio, usa_ner=opz["ner"])
                    log("  trovati %d dati sensibili" % len(ent))
                    if opz["rivedi"]:
                        self.coda.put(("stato", self.tv_anon, f, "in revisione"))
                        ev = threading.Event()
                        cont = {}
                        self.coda.put(("revisione", a, ent, ev, cont))
                        ev.wait()
                        if cont.get("r") == "annulla":
                            log("  operazione annullata", "err")
                            self.coda.put(("stato", self.tv_anon, f, "annullato"))
                            break
                        if cont.get("r") == "salta" or cont.get("r") is None:
                            log("  file saltato")
                            self.coda.put(("stato", self.tv_anon, f, "saltato"))
                            continue
                        ent = cont["r"]
                    self.coda.put(("stato", self.tv_anon, f, "scrittura..."))
                    out, n = M.anonimizza_file(a, ent, self.archivio, opz["cartella"], opz["meta"])
                    log("  ✓ %d sostituzioni → %s" % (n, out), "ok")
                    self.coda.put(("stato", self.tv_anon, f, "fatto (%d)" % n))
                except Exception as e:
                    log("  ERRORE: %s" % e, "err")
                    log(traceback.format_exc().strip().splitlines()[-1], "err")
                    self.coda.put(("stato", self.tv_anon, f, "errore"))
            log("")
        finally:
            self.coda.put(("fine",))

    # ------------------------------------------------------------ ripristina
    def _avvia_ripristina(self):
        files = list(self.tv_rip.get_children())
        if not files:
            messagebox.showinfo(M.APP_NOME, "Aggiungi almeno un file.")
            return
        self._inizio_lavoro()
        cartella = self._cartella(self.var_out_rip)
        threading.Thread(target=self._lavoro_ripristina, args=(files, cartella), daemon=True).start()

    def _lavoro_ripristina(self, files, cartella):
        log = lambda t, tag=None: self.coda.put(("log", self.log_rip, t, tag))
        try:
            for f in files:
                self.coda.put(("stato", self.tv_rip, f, "ripristino..."))
                log("» %s" % Path(f).name)
                try:
                    out, n, manc, nota = M.ripristina_file(f, self.archivio, cartella)
                    log("  ✓ %d dati ripristinati%s → %s" % (n, (" (%s)" % nota) if nota else "", out), "ok")
                    if manc:
                        log("  codici sconosciuti (lasciati com'erano): %s" % ", ".join(manc), "err")
                    self.coda.put(("stato", self.tv_rip, f, "fatto (%d)" % n))
                except Exception as e:
                    log("  ERRORE: %s" % e, "err")
                    self.coda.put(("stato", self.tv_rip, f, "errore"))
            log("")
        finally:
            self.coda.put(("fine",))

    # ------------------------------------------------------------ testo veloce
    def _incolla(self):
        try:
            self.txt_in.delete("1.0", "end")
            self.txt_in.insert("1.0", self.root.clipboard_get())
        except tk.TclError:
            pass

    def _copia(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.txt_out.get("1.0", "end-1c"))
        self.lbl_testo.config(text="Risultato copiato negli appunti.")

    def _testo_anon(self):
        t = self.txt_in.get("1.0", "end-1c")
        if not t.strip():
            return
        ent = M.rileva(t, self.archivio, usa_ner=self.var_ner.get())
        if self.var_rivedi.get() and ent:
            a = M.Analisi("testo.txt")
            a.testo = t
            w = FinestraRevisione(self.root, self.archivio, a, ent)
            self.root.wait_window(w)
            if not isinstance(w.risultato, dict):
                return
            ent = w.risultato
        piano = M.Piano(self.archivio, ent)
        out, n = piano.sostituisci(t)
        self.txt_out.delete("1.0", "end")
        self.txt_out.insert("1.0", out)
        self.lbl_testo.config(text="%d sostituzioni. Copia il risultato e incollalo nell'AI." % n)

    def _testo_rip(self):
        t = self.txt_in.get("1.0", "end-1c")
        out, n, manc = M.ripristina_testo_libero(t, self.archivio)
        self.txt_out.delete("1.0", "end")
        self.txt_out.insert("1.0", out)
        msg = "%d dati ripristinati." % n
        if manc:
            msg += "  Codici sconosciuti: " + ", ".join(manc)
        self.lbl_testo.config(text=msg)

    # ------------------------------------------------------------ dizionario
    def _aggiorna_dizionario(self):
        self.tv_diz.delete(*self.tv_diz.get_children())
        for did, termine, tipo in self.archivio.dizionario():
            self.tv_diz.insert("", "end", iid=str(did), values=(termine, tipo))
        self.tv_escl.delete(*self.tv_escl.get_children())
        for eid, termine in self.archivio.esclusioni():
            self.tv_escl.insert("", "end", iid=str(eid), values=(termine,))

    def _diz_aggiungi(self):
        t = self.ent_diz.get().strip()
        if t:
            self.archivio.aggiungi_dizionario(t, self.cmb_diz.get())
            self.ent_diz.delete(0, "end")
            self._aggiorna_dizionario()

    def _diz_rimuovi(self):
        for i in self.tv_diz.selection():
            self.archivio.rimuovi_dizionario(int(i))
        self._aggiorna_dizionario()

    def _diz_importa(self):
        f = filedialog.askopenfilename(parent=self.root, filetypes=[("Elenco", "*.txt *.csv"), ("Tutti", "*.*")])
        if not f:
            return
        tipo = self.cmb_diz.get()
        n = 0
        testo = M.testo_testo(f)
        for riga in testo.splitlines():
            parti = [p.strip() for p in riga.replace(";", ",").split(",")]
            if not parti or not parti[0]:
                continue
            tp = parti[1].upper() if len(parti) > 1 and parti[1].upper() in M.TIPI_DATI else tipo
            self.archivio.aggiungi_dizionario(parti[0], tp)
            n += 1
        self._aggiorna_dizionario()
        messagebox.showinfo(M.APP_NOME, "Importati %d termini." % n)

    def _escl_aggiungi(self):
        t = self.ent_escl.get().strip()
        if t:
            self.archivio.aggiungi_esclusione(t)
            self.ent_escl.delete(0, "end")
            self._aggiorna_dizionario()

    def _escl_rimuovi(self):
        for i in self.tv_escl.selection():
            self.archivio.rimuovi_esclusione(int(i))
        self._aggiorna_dizionario()

    # ------------------------------------------------------------ mappa
    def _aggiorna_mappa(self):
        self.tv_ent.delete(*self.tv_ent.get_children())
        for eid, tok, tipo, val, creato in self.archivio.tutte_entita(self.var_cerca.get().strip()):
            self.tv_ent.insert("", "end", iid=str(eid), values=(tok, tipo, val, creato))
        self.tv_doc.delete(*self.tv_doc.get_children())
        for did, data, op, orig, ris, n in self.archivio.documenti():
            self.tv_doc.insert("", "end", iid=str(did), values=(data, op, Path(orig).name, Path(ris).name, n),
                               tags=(ris,))
        self.lbl_db.config(text="Database: %s" % self.archivio.path)

    def _apri_doc(self, ev):
        k = self.tv_doc.identify_row(ev.y)
        if k:
            tags = self.tv_doc.item(k, "tags")
            if tags:
                apri_nel_finder(tags[0])

    def _elimina_entita(self):
        sel = self.tv_ent.selection()
        if not sel:
            return
        if not messagebox.askyesno(M.APP_NOME, "Eliminare %d voci? I file già anonimizzati con questi codici "
                                               "non potranno più essere ripristinati." % len(sel)):
            return
        for i in sel:
            self.archivio.elimina_entita(int(i))
        self._aggiorna_mappa()

    def _esporta_csv(self):
        f = filedialog.asksaveasfilename(parent=self.root, defaultextension=".csv",
                                         initialfile="mappa_anonimizzazione.csv")
        if not f:
            return
        with open(f, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(["Codice", "Tipo", "Valore", "Creato"])
            for eid, tok, tipo, val, creato in self.archivio.tutte_entita():
                w.writerow([tok, tipo, val, creato])
        apri_nel_finder(f)

    def _backup_db(self):
        f = filedialog.asksaveasfilename(parent=self.root, defaultextension=".db",
                                         initialfile="anonimizzatore_backup.db")
        if f:
            self.archivio.commit()
            shutil.copyfile(self.archivio.path, f)
            messagebox.showinfo(M.APP_NOME, "Copia salvata.")

    def _cambia_db(self):
        f = filedialog.asksaveasfilename(parent=self.root, defaultextension=".db",
                                         initialfile="anonimizzatore.db", confirmoverwrite=False,
                                         title="Scegli o crea il database")
        if not f:
            return
        cfg = M.leggi_config()
        cfg["db"] = f
        M.salva_config(cfg)
        self.archivio = M.Archivio(f)
        self._aggiorna_mappa()

    def avvia(self):
        self.root.mainloop()


if __name__ == "__main__":
    App().avvia()
