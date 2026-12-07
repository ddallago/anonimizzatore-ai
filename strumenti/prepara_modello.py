# -*- coding: utf-8 -*-
"""
Ricostruisce il modello usato dall'app partendo dall'originale su Hugging Face:
rizzoaiacademy/rizzo-pii-0.3B (licenza MIT, (c) 2026 Simone Rizzo - Rizzo AI Academy).

Scarica la versione ONNX pubblicata dall'autore e la quantizza a int8
(da ~1,2 GB a ~300 MB) con onnxruntime. Serve ~8 GB di RAM.

Uso:  python strumenti/prepara_modello.py [cartella_uscita]
Dipendenze: pip install huggingface_hub onnx onnxruntime
"""
import shutil
import sys
from pathlib import Path

REPO = "rizzoaiacademy/rizzo-pii-0.3B"


def main():
    from huggingface_hub import hf_hub_download
    from onnxruntime.quantization import QuantType, quantize_dynamic

    out = Path(sys.argv[1] if len(sys.argv) > 1 else "modello_rizzo_pii")
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / "_originale"
    tmp.mkdir(exist_ok=True)

    modello = hf_hub_download(REPO, "onnx/model.onnx", local_dir=tmp)
    hf_hub_download(REPO, "onnx/model.onnx_data", local_dir=tmp)
    for nome in ("tokenizer.json", "config.json"):
        shutil.copyfile(hf_hub_download(REPO, nome, local_dir=tmp), out / nome)

    print("Quantizzo a int8...")
    quantize_dynamic(modello, str(out / "model_int8.onnx"), weight_type=QuantType.QInt8)
    shutil.rmtree(tmp, ignore_errors=True)
    print("Fatto:", out.resolve())


if __name__ == "__main__":
    main()
