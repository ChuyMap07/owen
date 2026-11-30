"""Interfaz común de proveedores de modelo."""


class ProviderError(Exception):
    """Error del proveedor con mensaje legible para el usuario."""


class ModelProvider:
    name = "base"
    label = "Base"

    def chat(self, messages, schema=None):
        """Recibe mensajes [{role, content}] y devuelve el texto de respuesta.

        Se llama desde un hilo secundario: no debe tocar la interfaz ni QGIS.
        """
        raise NotImplementedError

    def status(self):
        """Devuelve (ok: bool, mensaje: str)."""
        return True, "Listo"
