"""Process guards: secret handling, no network, PII-free error output.

* DEPULSE_SECRET is read once and removed from os.environ. RAKSHA_SECRET is still
  accepted (and removed too) so the practice kit's own checkers keep working.
* Any socket connect raises, so an accidental network call fails loudly and offline.
* Uncaught exceptions print only their class name: exception messages can carry
  file content (a KeyError on a patient name, for example).
"""
from __future__ import annotations

import os
import socket
import sys
import threading


class NetworkBlocked(RuntimeError):
    pass


def _blocked(*_a, **_k):
    raise NetworkBlocked("network disabled")


def block_network() -> None:
    socket.socket.connect = _blocked          # type: ignore[assignment]
    socket.socket.connect_ex = _blocked       # type: ignore[assignment]
    socket.create_connection = _blocked       # type: ignore[assignment]
    socket.getaddrinfo = _blocked             # type: ignore[assignment]


def _hook(exc_type, exc, tb):  # noqa: ARG001
    sys.stderr.write(f"depulse: fatal {exc_type.__name__}\n")


def _thread_hook(args):
    sys.stderr.write(f"depulse: thread error {args.exc_type.__name__}\n")


def install_hooks() -> None:
    sys.excepthook = _hook
    threading.excepthook = _thread_hook
    import warnings
    warnings.simplefilter("ignore")


def _take(*names: str) -> str | None:
    """Pop every named variable (so none lingers in the environment); first set one wins."""
    vals = [os.environ.pop(n, None) for n in names]
    return next((v for v in vals if v), None)


def take_secret() -> bytes | None:
    val = _take("DEPULSE_SECRET", "RAKSHA_SECRET")
    if not val:
        return None
    return val.encode("utf-8")


def take_vault_secret() -> bytes | None:
    val = _take("DEPULSE_VAULT_KEY", "RAKSHA_VAULT_KEY")
    return val.encode("utf-8") if val else None
