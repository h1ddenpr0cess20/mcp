"""Re-export the public client API for convenience."""

from .lights import TapoClient, TapoError
from .registry import Registry

__all__ = ["TapoClient", "TapoError", "Registry"]
