"""Registro de fallos y autoexamen (sin QGIS)."""

import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from copiloto.core.feedback import FailureLog, says_cannot  # noqa: E402
from copiloto.core.selftest import load_cases, run  # noqa: E402

SELFTEST = os.path.join(ROOT, "copiloto", "resources", "autoexamen.jsonl")


class FailureLogTests(unittest.TestCase):
    def test_add_summary_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = FailureLog(os.path.join(tmp, "d", "fallos.jsonl"), max_items=3)
            msgs = [{"role": "system", "content": "largo"}, {"role": "user", "content": "pinta x"}]
            log.add("error_herramienta", "pinta x", msgs, context="capas", detail={"error": "no"})
            log.add("reportado", "haz y", comment="quería un buffer")
            self.assertEqual(log.summary(), {"error_herramienta": 1, "reportado": 1})
            self.assertEqual(log.items()[0]["messages"], [{"role": "user", "content": "pinta x"}])
            out = os.path.join(tmp, "out.jsonl")
            self.assertEqual(log.export(out, include_context=False), 2)
            self.assertIsNone(json.loads(open(out).readline())["context"])
            for i in range(5):
                log.add("no_puede", "r%d" % i)
            self.assertEqual(len(log), 3)
            log.clear()
            self.assertEqual(len(log), 0)

    def test_says_cannot(self):
        self.assertTrue(says_cannot("Lo siento, no puedo hacer eso con las herramientas."))
        self.assertTrue(says_cannot("No hay herramienta para exportar a DWG."))
        self.assertFalse(says_cannot("Listo, pinté Jalisco de rojo."))


class SelfTestTests(unittest.TestCase):
    def test_cases_shipped(self):
        cases = load_cases(SELFTEST)
        self.assertGreaterEqual(len(cases), 30)
        self.assertGreaterEqual(len({c["meta"]["template"] for c in cases}), 18)

    def test_run_scores_and_collects_failures(self):
        cases = load_cases(SELFTEST)[:10]
        golds = {c["messages"][-2]["content"]: c["messages"][-1]["content"] for c in cases}
        calls = []

        def chat(messages, schema):
            calls.append(1)
            # Responde bien sólo la mitad de las veces.
            return golds[messages[-1]["content"]] if len(calls) % 2 else '{"action":"answer","message":"no sé"}'

        summary, failures = run(chat, cases)
        self.assertEqual(summary["n"], 10)
        self.assertGreaterEqual(len(failures), 3)
        self.assertTrue(all("expected" in f and "got" in f for f in failures))
        cancelled, _ = run(chat, cases, should_cancel=lambda: True)
        self.assertEqual(cancelled["n"], 0)


if __name__ == "__main__":
    unittest.main()
