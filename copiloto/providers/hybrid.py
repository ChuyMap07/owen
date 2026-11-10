"""Proveedor híbrido: reglas primero (instantáneo), modelo sólo cuando hace falta."""

from .base import ModelProvider


class HybridProvider(ModelProvider):
    name = "hybrid"

    def __init__(self, rules, model=None):
        self.rules = rules
        self.model = model
        self.label = "Reglas + %s" % (model.label if model else "sin modelo")
        self.last_route = None

    def status(self):
        if self.model is None:
            return self.rules.status()
        ok, msg = self.model.status()
        if ok:
            return True, msg
        # Sin modelo listo, las reglas siguen funcionando.
        return True, "Sólo reglas (%s)" % msg

    def model_ready(self):
        return self.model is not None and self.model.status()[0]

    def chat(self, messages, schema=None):
        if self.rules.handles(messages) or not self.model_ready():
            self.last_route = "rules"
            return self.rules.chat(messages, schema)
        self.last_route = "model"
        return self.model.chat(messages, schema)

    def shutdown(self):
        if self.model is not None and hasattr(self.model, "shutdown"):
            self.model.shutdown()
