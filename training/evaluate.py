"""Evalúa un modelo con el conjunto de prueba usando una API compatible con OpenAI.

Sirve con el motor del propio complemento (llama-server), con Ollama (/v1) o con cualquier
servidor local. Ejemplos:

    # llama-server (el mismo motor que usa Copiloto)
    llama-server -m Qwen3-1.7B-Q4_K_M.gguf --port 8080 -c 8192 --reasoning-budget 0
    python training/evaluate.py --url http://127.0.0.1:8080 --limit 200

    # comparar con el modelo entrenado
    llama-server -m copiloto-qgis-1.7b-Q4_K_M.gguf --port 8080 -c 8192
    python training/evaluate.py --url http://127.0.0.1:8080 --limit 200 --save resultados_entrenado.json
"""

import argparse
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from copiloto.core.schema import RESPONSE_SCHEMA  # noqa: E402
from scoring import score, summarize  # noqa: E402


def chat(url, messages, model=None, grammar=True, timeout=300):
    payload = {"messages": messages, "temperature": 0, "max_tokens": 600,
               "chat_template_kwargs": {"enable_thinking": False}}
    if model:
        payload["model"] = model
    if grammar:
        payload["response_format"] = {"type": "json_schema", "json_schema": {"name": "r", "schema": RESPONSE_SCHEMA}}
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read())["choices"][0]["message"].get("content") or ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--model", default=None, help="nombre del modelo (sólo Ollama)")
    ap.add_argument("--data", default=os.path.join(HERE, "data", "test.jsonl"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-grammar", action="store_true", help="sin salida restringida por esquema")
    ap.add_argument("--save", default=None)
    args = ap.parse_args()

    rows = [json.loads(l) for l in open(args.data, encoding="utf-8")]
    if args.limit:
        rows = rows[:args.limit]
    results, details = [], []
    start = time.time()
    for i, row in enumerate(rows, 1):
        prompt, gold = row["messages"][:-1], row["messages"][-1]["content"]
        try:
            pred = chat(args.url, prompt, args.model, not args.no_grammar)
        except Exception as exc:  # noqa: BLE001
            pred = "ERROR: %s" % exc
        sc = score(gold, pred)
        results.append((row["meta"]["template"], sc))
        details.append({"meta": row["meta"], "gold": gold, "pred": pred, "score": sc})
        if i % 20 == 0:
            print("%d/%d (%.1fs/ejemplo)" % (i, len(rows), (time.time() - start) / i), flush=True)
    summary = summarize(results)
    print(summary["report"])
    if args.save:
        with open(args.save, "w", encoding="utf-8") as fh:
            json.dump({"summary": summary, "details": details}, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
