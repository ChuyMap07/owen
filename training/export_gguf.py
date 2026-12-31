"""Exporta a GGUF un entrenamiento ya terminado (carpeta *-lora) y, después, evalúa base vs. entrenado.

Úsalo cuando train.py terminó de entrenar pero se cortó antes de exportar. No vuelve a entrenar.

    python training/export_gguf.py --out /content/drive/MyDrive/owen-entrenamiento
"""

import argparse
import glob
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))


def export(model, tokenizer, out, name, quant):
    """Exporta el GGUF primero (lo más valioso) y devuelve la ruta final."""
    final = os.path.join(out, "%s-%s.gguf" % (name, quant.upper()))
    if os.path.exists(final):
        print("Ya existe %s; no se vuelve a exportar." % final)
        return final
    tmp_dir = os.path.join("/tmp" if os.path.isdir("/tmp") else out, name + "-gguf")
    model.save_pretrained_gguf(tmp_dir, tokenizer, quantization_method=quant)
    # Unsloth puede guardar en tmp_dir, en «tmp_dir_gguf» u otras variantes: buscar en todas.
    found = set(glob.glob(tmp_dir + "*.gguf") + glob.glob("*.gguf"))
    for folder in glob.glob(tmp_dir + "*"):
        if os.path.isdir(folder):
            found.update(glob.glob(os.path.join(folder, "**", "*.gguf"), recursive=True))
    candidates = [p for p in found if quant.lower().replace("_", "") in os.path.basename(p).lower().replace("_", "")]
    if not candidates:
        raise SystemExit("No encontré el GGUF exportado en %s" % tmp_dir)
    shutil.copyfile(max(candidates, key=os.path.getmtime), final + ".part")
    os.replace(final + ".part", final)
    print("GGUF listo: %s (%.2f GB)" % (final, os.path.getsize(final) / 1e9), flush=True)
    return final


def write_result(out, name, final, base_summary, tuned_summary, forgetting=None):
    from train import adapter_digest, compare_exam, save_json, sha256
    entry = {
        "id": name, "name": "Owen QGIS 1.7B (especializado)",
        "url": "PEGA_AQUI_LA_URL_DE_DESCARGA", "file": os.path.basename(final), "sha256": sha256(final),
        "size_gb": round(os.path.getsize(final) / 1e9, 2), "ram_gb": 6, "ctx": 8192, "license": "Apache-2.0",
        "desc": "Qwen3 1.7B afinado con ejemplos de Owen: entiende mejor las herramientas de QGIS.",
    }
    report = {"base": base_summary and base_summary["overall"], "tuned": tuned_summary and tuned_summary["overall"],
              "base_report": base_summary and base_summary["report"],
              "tuned_report": tuned_summary and tuned_summary["report"], "catalog_entry": entry}
    for key, summary in (("base", base_summary), ("tuned", tuned_summary)):
        if summary and "fallos" in summary:
            report[key + "_estricta"], report[key + "_fallos"] = summary["estricta"], summary["fallos"]
    if forgetting:
        report["olvido"] = forgetting
    if base_summary and tuned_summary:
        report["reserva_por_familia"] = compare_exam(base_summary, tuned_summary)
        report["reserva_por_pasos"] = compare_exam(base_summary, tuned_summary, by_steps=True)
        report["omitidos_por_longitud"] = {k: s.get("omitidos", 0) for k, s in (("antes", base_summary), ("despues", tuned_summary))}
    lora = os.path.join(out, name + "-lora")
    if os.path.isdir(lora):
        report["adaptador_sha256"] = adapter_digest(lora)
    save_json(os.path.join(out, "resultado.json"), report)
    if base_summary and tuned_summary:
        print("Argumentos correctos: antes %.1f%% → entrenado %.1f%%" % (base_summary["overall"]["args"],
                                                                      tuned_summary["overall"]["args"]))
    print("Entrada para catalog.json:\n" + json.dumps(entry, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="copiloto-qgis-1.7b")
    ap.add_argument("--data", default=os.path.join(HERE, "data"))
    ap.add_argument("--eval", type=int, default=60)
    ap.add_argument("--no-base-eval", action="store_true")
    ap.add_argument("--quant", default="q4_k_m")
    ap.add_argument("--max-seq", type=int, default=4096)
    args = ap.parse_args()

    from unsloth import FastLanguageModel
    from train import evaluate, load_rows

    lora_dir = os.path.join(args.out, args.name + "-lora")
    if not os.path.isdir(lora_dir):
        raise SystemExit("No encontré %s. ¿Terminó el entrenamiento?" % lora_dir)
    model, tokenizer = FastLanguageModel.from_pretrained(lora_dir, max_seq_length=args.max_seq, load_in_4bit=True)

    final = export(model, tokenizer, args.out, args.name, args.quant)

    base_summary = tuned_summary = None
    if args.eval:
        rows = load_rows(os.path.join(args.data, "test.jsonl"), args.eval)
        FastLanguageModel.for_inference(model)
        tuned_summary = evaluate(model, tokenizer, rows, "MODELO ENTRENADO")
        if not args.no_base_eval:
            with model.disable_adapter():
                base_summary = evaluate(model, tokenizer, rows, "MODELO BASE")
    write_result(args.out, args.name, final, base_summary, tuned_summary)


if __name__ == "__main__":
    main()
