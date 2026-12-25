"""Model registry. Add a model by writing an Engine subclass and listing it here."""
from .base import Engine
from .clearervoice import ClearerVoiceFRCRN
from .deepfilter import DeepFilterNet3

REGISTRY: dict[str, Engine] = {m.info.id: m for m in (DeepFilterNet3(), ClearerVoiceFRCRN())}


def get(model_id: str) -> Engine:
    from ..core import AppError
    if model_id not in REGISTRY:
        raise AppError(f"Unknown model '{model_id}'.")
    return REGISTRY[model_id]
