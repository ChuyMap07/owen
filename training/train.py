"""Entrena el modelo Owen-QGIS con LoRA (Unsloth) y lo exporta a GGUF para el complemento.

Pensado para Google Colab (T4, L4, A100 o G4: ajusta lote, precisión y validación a la GPU) (ver train_colab.ipynb). Pasos:
  1. Carga Qwen3-1.7B en 4 bits y le añade adaptadores LoRA.
  2. Entrena sólo sobre la respuesta del asistente (el prompt no cuenta en la pérdida).
  3. Evalúa en el conjunto de prueba el modelo BASE y el ENTRENADO con la misma métrica.
  4. Exporta a GGUF Q4_K_M y calcula su SHA-256 para el catálogo.

Uso:
    python training/train.py --epochs 1 --eval 150 --out /content/drive/MyDrive/owen
"""

import argparse
import glob
import hashlib
import json
import os
from pathlib import Path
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


def to_dataset(rows, tokenizer, max_chars, max_tokens=None):
    from datasets import Dataset
    data = {"prompt": [], "completion": []}
    skipped = 0
    for row in rows:
        msgs = row["messages"]
        prompt = render_prompt(tokenizer, msgs[:-1])
        completion = msgs[-1]["content"] + tokenizer.eos_token
        if len(prompt) + len(completion) > max_chars * 1.6 or \
                len(tokenizer(prompt + completion, add_special_tokens=False)["input_ids"]) > max_tokens:
            skipped += 1
            continue
        data["prompt"].append(prompt)
        data["completion"].append(completion)
    print("Ejemplos: %d (omitidos por largos: %d)" % (len(data["prompt"]), skipped))
    return Dataset.from_dict(data)


def check_plan(row, prediction, first=None):
    """Exige que el modelo sepa pedir los parámetros o que produzca directamente el plan correcto."""
    from scoring import score
    gold = row["messages"][-1]["content"]
    final = score(gold, prediction)["args"]
    if "consulta" not in row:
        return final
    if first is None:
        return None
    return score(gold, first)["args"] or (score(row["consulta"][-1]["content"], first)["args"] and final)


def compare_exam(before, after, by_steps=False):
    """Sólo casos de reserva idénticos. Una omisión por longitud no se cuenta como acierto ni como fallo."""
    if not before or not after or not before.get("reserva") or not after.get("reserva"):
        return {}
    a, b = before["reserva"], after["reserva"]
    if a.keys() != b.keys():
        raise ValueError("La evaluación anterior y la final usan reservas distintas. Revisa evaluacion_base.json.")
    report = {}
    for key, old in a.items():
        family = old["familia"]
        if by_steps:
            # Cuenta las operaciones pedidas. Un intento incompleto sigue en el grupo de varios pasos.
            n = old.get("pasos", b[key].get("pasos"))
            family = {None: "sin clasificar", 0: "sin pasos", 1: "un paso"}.get(n, "varios pasos")
        data = report.setdefault(family, dict(n=0, antes=0, despues=0, ganadas=0, perdidas=0, omitidas=0))
        x, y = old["ok"], b[key]["ok"]
        if x is None or y is None:
            data["omitidas"] += 1
            continue
        data["n"] += 1
        data["antes"] += int(x)
        data["despues"] += int(y)
        data["ganadas"] += int(y and not x)
        data["perdidas"] += int(x and not y)
    return report


def adapter_digest(folder):
    for name in ("adapter_model.safetensors", "adapter_model.bin"):
        path = Path(folder) / name
        if path.is_file():
            return sha256(path)
    raise FileNotFoundError("No encuentro los pesos del adaptador en " + str(folder))


def save_json(path, value):
    path = Path(path)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")
    temp.replace(path)


def cached_predictions(predict, path, adapter, max_tokens):
    """Conservar las respuestas de cada etapa al reanudar Colab, sin mezclar pesos ni entradas."""
    path = Path(path)
    identity = [adapter_digest(adapter), max_tokens]
    cache = json.loads(path.read_text(encoding="utf8")) if path.is_file() else {}
    if cache.get("modelo") != identity:
        cache = {"modelo": identity, "respuestas": {}}
    answers = cache["respuestas"]

    def get(messages):
        key = hashlib.sha256(json.dumps(messages[:-1], sort_keys=True).encode()).hexdigest()
        if key not in answers:
            answers[key] = predict(messages)
            if len(answers) % 10 == 0:
                save_json(path, cache)
        return answers[key]

    return get, lambda: save_json(path, cache)


def evaluate(model, tokenizer, rows, label, max_tokens=7680, cache=None):
    import torch
    from scoring import score, score_v12, summarize
    results, hard, failed = [], [], []
    exam = {}
    skipped = 0
    start = time.time()

    def predict(messages):
        prompt = render_prompt(tokenizer, messages[:-1])
        inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
        # Prompt + respuesta no pueden pasar de la ventana del modelo (si no, Unsloth falla con «size of tensor a
        # (7680) must match…»). Los ejemplos demasiado largos se saltan igual para el modelo anterior y el nuevo.
        room = max_tokens - inputs["input_ids"].shape[1]
        if room < 200:
            return None
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=min(500, room), do_sample=False,
                                 pad_token_id=tokenizer.eos_token_id)
        return tokenizer.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)

    if cache:
        predict, flush = cached_predictions(predict, *cache, max_tokens)
    for i, row in enumerate(rows, 1):
        name, gold = row["meta"]["template"], row["messages"][-1]["content"]
        pred = predict(row["messages"])
        if name.startswith("examen"):
            key = hashlib.sha256(json.dumps([row.get("consulta"), row["messages"]], sort_keys=True).encode()).hexdigest()
            family = name.removeprefix("examen_").split("_")[0]
            if name.startswith("examen_varios_mapas_"):
                family = "varios_mapas"
            first = predict(row["consulta"]) if "consulta" in row and pred is not None else None
            ok = None if pred is None else check_plan(row, pred, first)
            exam[key] = {"familia": family, "ok": ok, "pasos": len(json.loads(gold).get("steps") or [])}
            if first is not None and not ok and not score(row["consulta"][-1]["content"], first)["args"]:
                failed.append({"tema": name, "etapa": "primera respuesta", "peticion": row["consulta"][-2]["content"][:600],
                               "esperado": row["consulta"][-1]["content"][:1500], "respuesta": first[:1500]})
        if pred is None:
            skipped += 1
            continue
        got = score_v12(gold, pred)
        results.append((name, got))
        hard.append((name, score(gold, pred)))
        if not got["args"]:         # con esto se ajusta la versión siguiente: qué se pidió, qué se esperaba y qué contestó
            asked = next((m["content"] for m in reversed(row["messages"][:-1]) if m["role"] == "user" and not m["content"].startswith("RESULTADOS DE")), "")
            failed.append({"tema": name, "peticion": asked[:600], "esperado": gold[:1500], "respuesta": pred[:1500]})
        if i % 25 == 0:
            print("  [%s] %d/%d (%.1fs/ejemplo)" % (label, i, len(rows), (time.time() - start) / i), flush=True)
    if cache:
        flush()
    if skipped:
        print("  [%s] %d ejemplo(s) de prueba saltados por largos" % (label, skipped), flush=True)
    summary = summarize(results)
    summary["reserva"] = exam
    summary["omitidos"] = skipped
    summary["estricta"] = summarize(hard)["overall"]
    summary["fallos"] = failed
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


def gpu_profile():
    """Nombre y memoria (GB) de la GPU, para elegir lote y precisión."""
    try:
        import torch
        if torch.cuda.is_available():
            p = torch.cuda.get_device_properties(0)
            return p.name, p.total_memory / 1e9
    except Exception:  # noqa: BLE001
        pass
    return "CPU", 0.0


def colab_batch(card, device):
    """El mismo paso de 16 ejemplos al cambiar de tarjeta entre sesiones."""
    import re
    if card not in ("A100", "T4") or not re.search(r"\b" + card + r"\b", device, re.I):
        raise ValueError("Se esperaba una %s y PyTorch ve %s. Revisa el entorno de ejecución." % (card, device))
    return (4, 4) if card == "A100" else (1, 16)


def last_saved(folder):
    """En Drive puede quedar una escritura interrumpida. Conservarla y buscar un paso completo."""
    found = [(int(p.name.removeprefix("checkpoint-")), p) for p in Path(folder).glob("checkpoint-*")
             if p.is_dir() and p.name.removeprefix("checkpoint-").isdigit()]
    for step, point in sorted(found, reverse=True):
        try:
            state = json.loads((point / "trainer_state.json").read_text(encoding="utf8"))
            if state["global_step"] != step:
                continue
            if not all((point / f).stat().st_size for f in ("optimizer.pt", "scheduler.pt", "adapter_config.json")):
                continue
            if any((point / f).is_file() and (point / f).stat().st_size
                   for f in ("adapter_model.safetensors", "adapter_model.bin")):
                return str(point)
        except (OSError, ValueError, TypeError, KeyError):
            continue
    if found:
        raise RuntimeError("Sólo hay puntos de control incompletos. Revisa que Drive haya sincronizado la carpeta checkpoints.")
    return None


def forgetting_report(before, after, min_n=3, drop=10.0, new=("course",)):
    """Plantillas en las que el modelo nuevo acierta claramente menos que el anterior (posible olvido)."""
    if not (before and after and before.get("by_template") and after.get("by_template")):
        return None
    rows = []
    for t, b in before["by_template"].items():
        a = after["by_template"].get(t)
        if a and b["n"] >= min_n and b["args"] - a["args"] >= drop:
            rows.append({"plantilla": t, "n": b["n"], "antes": round(b["args"], 1), "despues": round(a["args"], 1)})
    old = [(t, d) for t, d in after["by_template"].items() if not t.startswith(new)]
    new = [(t, d) for t, d in after["by_template"].items() if t.startswith(new)]

    def avg(items, src):
        n = sum(src["by_template"][t]["n"] for t, _ in items if t in src["by_template"])
        ok = sum(src["by_template"][t]["n"] * src["by_template"][t]["args"] for t, _ in items
                 if t in src["by_template"])
        return round(ok / n, 1) if n else None
    def group(items):
        return {"n": sum(d["n"] for _, d in items), "antes": avg(items, before), "despues": avg(items, after)}
    rep = {"lo_anterior": group(old), "lo_nuevo": group(new), "bajaron": rows,
           "plantillas_con_pocos_casos": sum(d["n"] < min_n for d in before["by_template"].values())}
    print("\n===== ¿OLVIDÓ ALGO? =====")
    print("Lo que ya sabía: %s%% → %s%%" % (rep["lo_anterior"]["antes"], rep["lo_anterior"]["despues"]))
    print("Lo que estrena: %s%% → %s%%" % (rep["lo_nuevo"]["antes"], rep["lo_nuevo"]["despues"]))
    if rows:
        print("Plantillas que bajaron 10 puntos o más (revisarlas antes de publicar):")
        for r in rows:
            print("  %-24s n=%d  %.1f%% → %.1f%%" % (r["plantilla"], r["n"], r["antes"], r["despues"]))
    else:
        print("Sin caídas de %.1f puntos o más entre las plantillas con al menos %d casos." % (drop, min_n))
    print("Plantillas con muestra insuficiente:", rep["plantillas_con_pocos_casos"])
    return rep


def new_prefixes(data, name=""):
    """Cómo empiezan los temas que estrena esta versión (lo escribe preparar_mapas.py)."""
    try:
        with open(os.path.join(data, "estrena.json"), encoding="utf-8") as fh:
            prefixes = json.load(fh)
        if not isinstance(prefixes, list) or not prefixes or not all(isinstance(x, str) and x for x in prefixes):
            raise ValueError("Lista de familias inválida en estrena.json.")
        return tuple(prefixes)
    except FileNotFoundError:
        version = name.rsplit("-", 1)[-1]
        if version.startswith("v") and version[1:].isdigit() and int(version[1:]) >= 12:
            from preparar_mapas import new_prefixes as expected
            return tuple(expected(version))
        return ("course",)


class Clock:
    """Tiempo disponible de la sesión (Kaggle la corta a las 12 h). Sin --max-hours nunca se agota."""

    def __init__(self, max_hours, started=None):
        self.limit = max_hours * 3600
        self.start = started or time.time()
        self.reserve = 0.0          # lo que hay que dejar para exportar y evaluar al final

    def up(self, needed=None):
        needed = self.reserve if needed is None else needed
        return bool(self.limit) and time.time() - self.start + needed > self.limit


def pause_callback(clock):
    """Guarda un punto de control y detiene el entrenamiento cuando se acaba el tiempo de la sesión."""
    from transformers import TrainerCallback

    class PauseOnTime(TrainerCallback):
        def on_step_end(self, args, state, control, **kwargs):
            if state.global_step < state.max_steps and clock.up():
                control.should_save = True
                control.should_training_stop = True
            return control

    return PauseOnTime()


def write_pause(out, stage, **data):
    """Deja anotado en qué paso se quedó: con la misma carpeta --out se continúa desde ahí."""
    with open(os.path.join(out, "pausa.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(data, etapa=stage), fh, ensure_ascii=False)
    print("\nPAUSA por tiempo (%s). Lo hecho quedó guardado en %s; se continúa en otra sesión." % (stage, out), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="unsloth/Qwen3-1.7B")
    ap.add_argument("--name", default="copiloto-qgis-1.7b")
    ap.add_argument("--data", default=os.path.join(HERE, "data"))
    ap.add_argument("--out", default="outputs")
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--max-seq", type=int, default=7680)  # Owen usa ventanas de 8192 tokens
    ap.add_argument("--batch", type=int, default=None, help="por defecto según la GPU (T4: 1, L4: 2, A100: 4)")
    ap.add_argument("--grad-accum", type=int, default=None, help="por defecto 16 / batch (lote efectivo 16)")
    ap.add_argument("--precision", choices=("auto", "4bit", "16bit"), default="auto",
                    help="auto: 16 bits en GPU de 40 GB o más (A100/H100), 4 bits en las demás")
    ap.add_argument("--colab-gpu", choices=("A100", "T4"), help="Ajuste incremental compatible entre sesiones A100 y T4")
    ap.add_argument("--eval", type=int, default=60, help="ejemplos de prueba a evaluar (0 = no evaluar)")
    ap.add_argument("--skip-base-eval", action="store_true")
    ap.add_argument("--quant", default="q4_k_m")
    ap.add_argument("--val-max", type=int, default=None,
                    help="máximo de ejemplos de validación (por defecto 200 en GPU pequeñas, todos en A100)")
    ap.add_argument("--save-steps", type=int, default=50, help="cada cuántos pasos guardar un punto de control")
    ap.add_argument("--init-adapter", default=None,
                    help="carpeta del LoRA del modelo anterior (p. ej. owen-1.7b-v5-lora): se sigue entrenando ese "
                         "LoRA en vez de crear uno nuevo sobre el modelo base (entrenamiento incremental)")
    ap.add_argument("--max-hours", type=float, default=0,
                    help="horas que dura la sesión: antes de agotarlas guarda, sale sin error y deja pausa.json; al "
                         "repetir la orden con la misma carpeta --out continúa donde iba (0 = sin límite)")
    ap.add_argument("--started", type=float, default=None, help="hora de inicio de la sesión (segundos Unix)")
    args = ap.parse_args()
    clock = Clock(args.max_hours, args.started)
    lora_dir = os.path.join(args.out, args.name + "-lora")
    trained_file = os.path.join(args.out, "entrenado.json")     # el LoRA final ya está completo
    trained = bool(args.max_hours) and os.path.exists(trained_file)
    if os.path.exists(os.path.join(args.out, "pausa.json")):
        os.remove(os.path.join(args.out, "pausa.json"))

    from unsloth import FastLanguageModel  # importar antes que transformers/trl

    os.makedirs(args.out, exist_ok=True)
    gpu, mem = gpu_profile()
    if args.colab_gpu:
        if not args.init_adapter:
            raise ValueError("Para continuar en Colab hace falta el adaptador anterior.")
        args.batch, args.grad_accum = colab_batch(args.colab_gpu, gpu)
        args.precision = "4bit"
        args.val_max = 200
    if args.batch is None:
        args.batch = 4 if mem >= 38 else 2 if mem >= 20 else 1
    if args.grad_accum is None:
        args.grad_accum = max(1, 16 // args.batch)     # mismo lote efectivo (16) en cualquier GPU
    four_bit = args.precision == "4bit" or (args.precision == "auto" and mem < 38)
    print("GPU: %s (%.0f GB) → lote %d × %d, %s" % (gpu, mem, args.batch, args.grad_accum,
                                                     "4 bits" if four_bit else "16 bits (bf16)"), flush=True)
    incremental = bool(args.init_adapter)
    if incremental:
        if not os.path.exists(os.path.join(args.init_adapter, "adapter_config.json")):
            raise SystemExit("No encuentro el LoRA anterior en %s (falta adapter_config.json)." % args.init_adapter)
        source = lora_dir if trained else args.init_adapter
        print(("El entrenamiento ya había terminado: uso %s" if trained else
               "Entrenamiento INCREMENTAL: parto del LoRA %s") % source, flush=True)
        kw = dict(max_seq_length=args.max_seq, load_in_4bit=four_bit, dtype=None)
        if args.colab_gpu:
            # Evitar cambiar la precisión del modelo al recuperar el optimizador en otra GPU.
            import torch
            kw["dtype"] = torch.float16
        try:
            model, tokenizer = FastLanguageModel.from_pretrained(source, use_gradient_checkpointing="unsloth",
                                                                 **kw)
        except TypeError:
            model, tokenizer = FastLanguageModel.from_pretrained(source, **kw)
    else:
        model, tokenizer = FastLanguageModel.from_pretrained(args.base, max_seq_length=args.max_seq,
                                                             load_in_4bit=four_bit, dtype=None)
    base_label = "MODELO ANTERIOR" if incremental else "MODELO BASE"
    test_rows = load_rows(os.path.join(args.data, "test.jsonl"), args.eval) if args.eval else []

    # La evaluación del modelo base se guarda: al retomar tras un corte no se repite (en T4 son ~10 min).
    base_file = os.path.join(args.out, "evaluacion_base.json")
    base_summary = None
    if test_rows and not args.skip_base_eval and not (trained and not os.path.exists(base_file)):
        if os.path.exists(base_file):
            base_summary = json.load(open(base_file, encoding="utf-8"))
            print("Evaluación del modelo base: la reutilizo de %s" % base_file)
        else:
            FastLanguageModel.for_inference(model)
            began = time.time()
            cache = (Path(args.out) / "respuestas_base.json", args.init_adapter) if incremental and clock.limit else None
            base_summary = evaluate(model, tokenizer, test_rows, base_label, args.max_seq, cache)
            base_summary["seconds"] = round(time.time() - began)
            try:
                save_json(base_file, base_summary)
            except (TypeError, ValueError, OSError) as exc:
                print("No pude guardar la evaluación base:", exc)

    # La evaluación final dura más o menos lo mismo que la del modelo anterior; exportar, unos 20 min.
    eval_time = 1.25 * (base_summary or {}).get("seconds", 2700) if test_rows else 0
    clock.reserve = eval_time + 1200
    if not trained:
        if not train(model, tokenizer, args, clock, mem, incremental, lora_dir):
            return
        with open(trained_file, "w", encoding="utf-8") as fh:
            json.dump({"lora": os.path.basename(lora_dir)}, fh)

    # Primero lo valioso (el GGUF); la evaluación va después por si la sesión se corta.
    from export_gguf import export, write_result
    final = export(model, tokenizer, args.out, args.name, args.quant)
    if test_rows and clock.up(eval_time):
        write_pause(args.out, "evaluación final")
        return
    tuned_summary = None
    if test_rows:
        FastLanguageModel.for_inference(model)
        cache = (Path(args.out) / "respuestas_final.json", lora_dir) if incremental and clock.limit else None
        tuned_summary = evaluate(model, tokenizer, test_rows, "MODELO ENTRENADO", args.max_seq, cache)
    forgetting = forgetting_report(base_summary, tuned_summary, new=new_prefixes(args.data, args.name)) if incremental else None
    write_result(args.out, args.name, final, base_summary, tuned_summary, forgetting)


def train(model, tokenizer, args, clock, mem, incremental, lora_dir):
    """Entrena (o continúa) y guarda el LoRA. Devuelve False si se detuvo por el tiempo de la sesión."""
    from trl import SFTTrainer
    from unsloth import FastLanguageModel
    if hasattr(FastLanguageModel, "for_training"):
        FastLanguageModel.for_training(model)
    if incremental:
        # El LoRA cargado sigue siendo el que se entrena (mismo rango y capas que el modelo anterior).
        for n, p in model.named_parameters():
            if "lora_" in n:
                p.requires_grad_(True)
        for fn in ("enable_input_require_grads", "gradient_checkpointing_enable"):
            try:
                getattr(model, fn)()
            except Exception:  # noqa: BLE001
                pass
        trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
        print("Parámetros entrenables del LoRA anterior: %.1f M" % (trainable / 1e6), flush=True)
        if not trainable:
            raise SystemExit("El LoRA anterior quedó congelado: no hay parámetros entrenables.")
    else:
        model = FastLanguageModel.get_peft_model(
            model, r=args.rank, lora_alpha=args.rank, lora_dropout=0, bias="none",
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
            use_gradient_checkpointing="unsloth", random_state=3407)

    max_chars = args.max_seq * 3  # filtro rápido; el corte real se mide en tokens
    train_ds = to_dataset(load_rows(os.path.join(args.data, "train.jsonl")), tokenizer, max_chars, args.max_seq)
    if args.val_max is None:
        args.val_max = 0 if mem >= 38 else 200
    val_ds = to_dataset(load_rows(os.path.join(args.data, "val.jsonl"), args.val_max), tokenizer, max_chars,
                        args.max_seq)
    eval_steps = 100 if mem >= 38 and not args.colab_gpu else 200
    precision = dict(fp16=True, bf16=False) if args.colab_gpu else {}

    config = sft_config(
        output_dir=os.path.join(args.out, "checkpoints"), per_device_train_batch_size=args.batch,
        gradient_accumulation_steps=args.grad_accum, num_train_epochs=args.epochs, learning_rate=args.lr,
        warmup_ratio=0.03, lr_scheduler_type="cosine", logging_steps=10, optim="adamw_8bit", weight_decay=0.01,
        seed=3407, max_seq_length=args.max_seq, completion_only_loss=True, report_to="none",
        save_steps=args.save_steps, save_total_limit=2, eval_strategy="steps", eval_steps=eval_steps,
        per_device_eval_batch_size=args.batch, dataset_num_proc=2, **precision)
    trainer_kw = {"model": model, "train_dataset": train_ds, "eval_dataset": val_ds, "args": config}
    import inspect
    key = "processing_class" if "processing_class" in inspect.signature(SFTTrainer.__init__).parameters else "tokenizer"
    trainer_kw[key] = tokenizer
    trainer = SFTTrainer(**trainer_kw)
    if args.colab_gpu:
        resume = last_saved(Path(args.out) / "checkpoints")
        print("Continúo desde " + resume if resume else "Inicio el ajuste del LoRA anterior.", flush=True)
    else:
        resume = bool(glob.glob(os.path.join(args.out, "checkpoints", "checkpoint-*")))
    if clock.limit:
        trainer.add_callback(pause_callback(clock))
    trainer.train(resume_from_checkpoint=resume or None)
    step, total = trainer.state.global_step, trainer.state.max_steps
    if step < total:
        write_pause(args.out, "entrenamiento", paso=step, de=total)
        return False

    model.save_pretrained(lora_dir)
    tokenizer.save_pretrained(lora_dir)
    return True


if __name__ == "__main__":
    main()
