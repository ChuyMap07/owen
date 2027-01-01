"""Redacción, referencias de capas y cambio de GPU en la v16. Sin GPU, red ni Drive."""
import json
from pathlib import Path
import random
import re
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training"))
import familias_planes
import planes_variados as plans
import preparar_mapas as gen
import train


def structure(ex):
    """Quitar nombres, campos, cifras y conectores al contar las formulaciones."""
    text = ex.request
    for layer in re.findall(r"^- (.+?) \[id=", ex.context, flags=re.M):
        text = text.replace(layer, "CAPA")
    for field in re.findall(r"(\w+):(?:String|Integer)", ex.context):
        text = re.sub(r"\b" + field + r"\b", "CAMPO", text)
    text = re.sub(r"zona de influencia|área de influencia|franja|banda", "buffer", text.lower())
    return re.sub(r"\d+|\b(luego|después|a continuación) ", "", text)


def check_plans():
    assert plans in [m for m, _ in gen.families("v16")]
    assert familias_planes in [m for m, _ in gen.families("v15")]
    assert "decisiones_" in [m.PREFIX for m, _ in gen.families("v16")]
    sample = random.Random(2)
    sets = []
    for split in range(3):
        forms = {topic: set() for topic in plans.TOPICS}
        for i in range(27):
            tasks = {e.topic: e for e in plans.examples(split, i, sample)}
            assert set(tasks) == set(forms)
            for topic, ex in tasks.items():
                forms[topic].add(structure(ex))
            assert [s["tool"] for s in tasks["limite"].steps] == ["buffer_layer", "clip_layer"]
            assert [s["tool"] for s in tasks["origen"].steps] == ["clip_layer", "buffer_layer"]
            assert not tasks["distancia"].steps
            for topic in ("comprobar", "agrupar", "excluir"):
                assert tasks[topic].steps[-1]["args"]["layer"] == "{paso-2.1}"
            assert tasks["agrupar"].steps[-1]["args"]["group_field"] + ":String" in tasks["agrupar"].context
            assert tasks["seleccion"].steps[-1]["args"]["layer"] == "{paso-1.1}"
            retry = tasks["corregir"]
            assert retry.retry[0]["args"]["layer"] not in retry.context
            assert retry.steps[0]["args"]["layer"] in retry.context
            assert retry.steps[-1]["tool"] == "verify_result"
        if split == 0:
            assert min(map(len, forms.values())) >= 15
        sets.append(set.union(*forms.values()))
    sets.append({structure(ex) for ex in plans.reserved()})
    for i, earlier in enumerate(sets):
        for later in sets[i + 1:]:
            assert not earlier & later
    assert {x.topic for x in plans.reserved()} == set(plans.TOPICS)


def check_resume():
    # Simulamos sólo las bibliotecas de GPU. train.main decide los parámetros y el punto de control.
    calls = []

    class Trainer:
        def __init__(self, args, **kw):
            self.cfg = args
            self.state = SimpleNamespace(global_step=25, max_steps=50)

        def train(self, resume_from_checkpoint):
            calls.append((self.cfg, resume_from_checkpoint))

    def load(path, **kw):
        assert path == str(adapter)
        assert kw["load_in_4bit"] and kw["dtype"] == "fp16"
        p = SimpleNamespace(requires_grad=True, numel=lambda: 1000, requires_grad_=lambda x: None)
        return SimpleNamespace(named_parameters=lambda: [("lora_A", p)], parameters=lambda: [p]), None

    modules = {"torch": SimpleNamespace(float16="fp16"), "trl": SimpleNamespace(SFTTrainer=Trainer),
               "unsloth": SimpleNamespace(FastLanguageModel=SimpleNamespace(from_pretrained=load))}
    with TemporaryDirectory() as tmp, patch.dict(sys.modules, modules), patch.object(train, "sft_config", dict), \
            patch.object(train, "load_rows", return_value=[]), patch.object(train, "to_dataset", return_value=[]):
        home = Path(tmp)
        adapter = home / "owen-1.7b-v15-lora"
        adapter.mkdir()
        (adapter / "adapter_config.json").write_text("{}")
        argv = ["train.py", "--init-adapter", str(adapter), "--out", tmp, "--eval", "0", "--save-steps", "25"]
        last = home / "checkpoints" / "checkpoint-25"
        for card, device, mem in [("A100", "NVIDIA A100-SXM4-40GB", 40), ("T4", "Tesla T4", 16)]:
            with patch.object(sys, "argv", argv + ["--colab-gpu", card]), patch.object(train, "gpu_profile", return_value=(device, mem)):
                train.main()
            cfg, resume = calls[-1]
            assert cfg["fp16"] and not cfg["bf16"] and cfg["save_steps"] == 25
            assert cfg["per_device_train_batch_size"] * cfg["gradient_accumulation_steps"] == 16
            if card == "A100":
                assert resume is None and cfg["per_device_train_batch_size"] == 4
                last.mkdir(parents=True)
                for f in ("adapter_model.safetensors", "adapter_config.json", "optimizer.pt", "scheduler.pt"):
                    (last / f).write_bytes(b"ejemplo")
                (last / "trainer_state.json").write_text(json.dumps({"global_step": 25}))
                broken = last.parent / "checkpoint-100"
                broken.mkdir()
                (broken / "trainer_state.json").write_text("{")
            else:
                assert resume == str(last) and cfg["per_device_train_batch_size"] == 1
                assert broken.exists()
        (last / "optimizer.pt").write_bytes(b"")
        try:
            train.last_saved(last.parent)
            raise AssertionError("Se aceptó un optimizador vacío.")
        except RuntimeError:
            pass


check_plans()
check_resume()
print("OK 2 BAD 0")
