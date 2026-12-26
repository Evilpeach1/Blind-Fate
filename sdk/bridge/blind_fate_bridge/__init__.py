"""Host-side API. Modules depend only on blind_fate_sdk.v2."""

from typing import TYPE_CHECKING

from .catalog import ModuleError, Provider, providers, query

if TYPE_CHECKING:
    from .assembly import connect

__all__ = ("ModuleError", "Provider", "connect", "providers", "query")


def __getattr__(name: str) -> object:
    """Discovery and event plugins do not need the decoder or rule adapter."""
    if name == "connect":
        from .assembly import connect

        return connect
    raise AttributeError(name)


def __dir__() -> list[str]:
    return sorted(__all__)


__version__ = "2.1.0"
