"""Package sources: adapter per le fonti dati."""

from __future__ import annotations

from .base import HorseSource

__all__ = ["HorseSource", "get_source"]


def get_source(name: str, **kwargs) -> HorseSource:
    """Factory: ritorna un'istanza della fonte richiesta."""
    name = name.lower()
    if name in ("enduranceonline", "eol"):
        from .enduranceonline import EnduranceOnlineSource
        return EnduranceOnlineSource(**kwargs)
    raise ValueError(f"Fonte sconosciuta: {name!r}")
