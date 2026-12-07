# Licenze di terze parti

Anonimizzatore AI è distribuito con licenza AGPL-3.0 (vedi `LICENSE`).
Le app compilate contengono i componenti elencati qui sotto, ognuno con la propria licenza.
I testi completi delle licenze si trovano nei rispettivi progetti.

## Modello di intelligenza artificiale

| Componente | Licenza | Note |
|---|---|---|
| [Rizzo-PII 0.3B](https://huggingface.co/rizzoaiacademy/rizzo-pii-0.3B) | MIT | Copyright (c) 2026 Simone Rizzo – Rizzo AI Academy. Incluso in versione ONNX quantizzata a int8 (vedi `strumenti/prepara_modello.py`). Il modello deriva da jhu-clsp/mmBERT-base. |

Testo della licenza MIT del modello:

```
MIT License

Copyright (c) 2026 Simone Rizzo — Rizzo AI Academy

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Librerie (Mac e Windows)

| Libreria | Licenza | Uso |
|---|---|---|
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) 1.26.7 / MuPDF | AGPL-3.0 (Artifex) | lettura e scrittura PDF. È il motivo per cui tutto il progetto è AGPL-3.0 |
| [lxml](https://lxml.de/) | BSD-3-Clause | Word, Excel, PowerPoint (XML) |
| [Pillow](https://python-pillow.org/) | MIT-CMU (HPND) | immagini |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | MIT | esecuzione locale del modello |
| [tokenizers](https://github.com/huggingface/tokenizers) | Apache-2.0 | suddivisione del testo per il modello |
| [NumPy](https://numpy.org/) | BSD-3-Clause | calcolo |
| [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2) | MIT (include tkdnd, licenza BSD) | trascinamento dei file |
| Python e Tcl/Tk | PSF License / licenza BSD di Tcl/Tk | linguaggio e interfaccia |
| [PyInstaller](https://pyinstaller.org/) | GPL-2.0 con eccezione per il bootloader | creazione delle app (l'eccezione permette di distribuire le app con qualsiasi licenza) |

## Solo Mac

| Libreria | Licenza | Uso |
|---|---|---|
| [ocrmac](https://github.com/straussmaximilian/ocrmac) | MIT | OCR con Apple Vision (motore di sistema del Mac) |
| [PyObjC](https://github.com/ronaldoussoren/pyobjc) | MIT | collegamento a Vision |

## Solo Windows

| Libreria | Licenza | Uso |
|---|---|---|
| [RapidOCR](https://github.com/RapidAI/RapidOCR) (rapidocr_onnxruntime) | Apache-2.0 | OCR |
| Modelli OCR PaddleOCR inclusi in RapidOCR | Apache-2.0 | OCR |
| [OpenCV](https://github.com/opencv/opencv-python) (opencv-python) | Apache-2.0 | immagini per l'OCR |
| PyYAML, Shapely, pyclipper, six | MIT, BSD-3-Clause, MIT, MIT | dipendenze di RapidOCR |
