"""Entrena el modelo Copiloto-QGIS con LoRA (Unsloth) y lo exporta a GGUF para el complemento.

Pensado para Google Colab con GPU T4 gratuita (ver train_colab.ipynb). Pasos:
  1. Carga Qwen3-1.7B en 4 bits y le añade adaptadores LoRA.
  2. Entrena sólo sobre la respuesta del asistente (el prompt no cuenta en la pérdida).
  3. Evalúa en el conjunto de prueba el modelo BASE y el ENTRENADO con la misma métrica.
  4. Exporta a GGUF Q4_K_M y calcula su SHA-256 para el catálogo.

Uso:
    python training/train.py --epochs 1 --eval 150 --out /content/drive/MyDrive/copiloto
"""

import argparse
import glob
import hashlib
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))


def load_rows(path, limit=0):
    rows = [json.loads(line) for line in open(path, encoding="utf-8")]
    return rows[:limit] if limit else rows


def render_prompt(tokenizer, messages):
    """Mismo formato que en ejecución: llama-server aplica la plantilla con enable_thinking=False."""
    return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                         enable_thinking=False)


def to_dataset(rows, tokenizer, max_chars):
    from datasets import Dataset
    data = {"prompt": [], "completion": []}
    skipped = 0
    for row in rows:
        msgs = row["messages"]
        prompt = render_prompt(tokenizer, msgs[:-1])
        completion = msgs[-1]["content"] + tokenizer.eos_token
        if len(prompt) + len(completion) > max_chars:
            skipped += 1
            continue
        data["prompt"].append(prompt)
        data["completion"].append(completion)
    print("Ejemplos: %d (omitidos por largos: %d)" % (len(data["prompt"]), skipped))
    return Dataset.from_dict(data)


def evaluate(model, tokenizer, rows, label):
    import torch
    from scoring import score, summarize
    results = []
    start = time.time()
    for i, row in enumerate(rows, 1):
        prompt = render_prompt(tokenizer, row["messages"][:-1])
        inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=300, do_sample=False,
                                 pad_token_id=tokenizer.eos_token_id)
        pred = tokenizer.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        results.append((row["meta"]["template"], score(row["messages"][-1]["content"], pred)))
        if i % 25 == 0:
            print("  [%s] %d/%d (%.1fs/ejemplo)" % (label, i, len(rows), (time.time() - start) / i), flush=True)
    summary = summarize(results)
    print("\n===== %s =====\n%s\n" % (label, summary["report"]))
    return summary


def sft_config(**kw):
    """Compatibilidad entre versiones de TRL (max_seq_length → max_length)."""
    import inspect
    from trl import SFTConfig
    params = inspect.signature(SFTConfig.__init__).parameters
    if "max_length" in params and "max_seq_length" in kw:
        kw["max_length"] = kw.pop("max_seq_length")
    return SFTConfig(**{k: v for k, v in kw.items() if k in params})


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="unsloth/Qwen3-1.7B")
    ap.add_argument("--name", default="copiloto-qgis-1.7b")
    ap.add_argument("--data", default=os.path.join(HERE, "data"))
    ap.add_argument("--out", default="outputs")
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--max-seq", type=int, default=4096)
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--eval", type=int, default=60, help="ejemplos de prueba a evaluar (0 = no evaluar)")
    ap.add_argument("--skip-base-eval", action="store_true")
    ap.add_argument("--quant", default="q4_k_m")
    args = ap.parse_args()

    from unsloth import FastLanguageModel  # importar antes que transformers/trl
    from trl import SFTTrainer

    os.makedirs(args.out, exist_ok=True)
    model, tokenizer = FastLanguageModel.from_pretrained(args.base, max_seq_length=args.max_seq,
                                                         load_in_4bit=True, dtype=None)
    test_rows = load_rows(os.path.join(args.data, "test.jsonl"), args.eval) if args.eval else []

    if test_rows and not args.skip_base_eval:
        FastLanguageModel.for_inference(model)
        base_summary = evaluate(model, tokenizer, test_rows, "MODELO BASE")
    else:
        base_summary = None

    if hasattr(FastLanguageModel, "for_training"):
        FastLanguageModel.for_training(model)
    model = FastLanguageModel.get_peft_model(
        model, r=args.rank, lora_alpha=args.rank, lora_dropout=0, bias="none",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        use_gradient_checkpointing="unsloth", random_state=3407)

    max_chars = args.max_seq * 3  # ~3 caracteres por token en español con JSON
    train_ds = to_dataset(load_rows(os.path.join(args.data, "train.jsonl")), tokenizer, max_chars)
    val_ds = to_dataset(load_rows(os.path.join(args.data, "val.jsonl")), tokenizer, max_chars)

    config = sft_config(
        output_dir=os.path.join(args.out, "checkpoints"), per_device_train_batch_size=args.batch,
        gradient_accumulation_steps=args.grad_accum, num_train_epochs=args.epochs, learning_rate=args.lr,
        warmup_ratio=0.03, lr_scheduler_type="cosine", logging_steps=10, optim="adamw_8bit", weight_decay=0.01,
        seed=3407, max_seq_length=args.max_seq, completion_only_loss=True, report_to="none",
        save_steps=100, save_total_limit=2, eval_strategy="steps", eval_steps=100,
        per_device_eval_batch_size=args.batch, dataset_num_proc=2)
    trainer_kw = {"model": model, "train_dataset": train_ds, "eval_dataset": val_ds, "args": config}
    import inspect
    key = "processing_class" if "processing_class" in inspect.signature(SFTTrainer.__init__).parameters else "tokenizer"
    trainer_kw[key] = tokenizer
    trainer = SFTTrainer(**trainer_kw)
    resume = bool(glob.glob(os.path.join(args.out, "checkpoints", "checkpoint-*")))
    trainer.train(resume_from_checkpoint=resume or None)

    lora_dir = os.path.join(args.out, args.name + "-lora")
    model.save_pretrained(lora_dir)
    tokenizer.save_pretrained(lora_dir)

    tuned_summary = None
    if test_rows:
        FastLanguageModel.for_inference(model)
        tuned_summary = evaluate(model, tokenizer, test_rows, "MODELO ENTRENADO")

    gguf_dir = os.path.join(args.out, args.name + "-gguf")
    model.save_pretrained_gguf(gguf_dir, tokenizer, quantization_method=args.quant)
    candidates = [p for p in glob.glob(os.path.join(gguf_dir, "**", "*.gguf"), recursive=True) +
                  glob.glob(gguf_dir + "*.gguf") + glob.glob("*.gguf") if args.quant.lower() in p.lower()]
    if not candidates:
        raise SystemExit("No encontré el GGUF exportado en %s" % gguf_dir)
    final = os.path.join(args.out, "%s-%s.gguf" % (args.name, args.quant.upper()))
    shutil.move(max(candidates, key=os.path.getmtime), final)

    entry = {
        "id": args.name, "name": "Copiloto QGIS 1.7B (especializado)",
        "url": "PEGA_AQUI_LA_URL_DE_DESCARGA", "file": os.path.basename(final), "sha256": sha256(final),
        "size_gb": round(os.path.getsize(final) / 1e9, 2), "ram_gb": 6, "ctx": 8192, "license": "Apache-2.0",
        "desc": "Qwen3 1.7B afinado con ejemplos de Copiloto: entiende mejor las herramientas de QGIS.",
    }
    report = {"base": base_summary and base_summary["overall"], "tuned": tuned_summary and tuned_summary["overall"],
              "catalog_entry": entry}
    with open(os.path.join(args.out, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("\nGGUF listo: %s (%.2f GB)" % (final, entry["size_gb"]))
    if base_summary and tuned_summary:
        print("Argumentos correctos: base %.1f%% → entrenado %.1f%%" % (base_summary["overall"]["args"],
                                                                      tuned_summary["overall"]["args"]))
    print("Entrada para catalog.json:\n" + json.dumps(entry, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
