"""Rendre au système la mémoire que le serveur web a libérée.

La glibc garde pour elle les blocs libérés au milieu de son tas : un worker qui a servi une grosse réponse
(l'état d'un compagnon : 1 à 2 Mo de JSON, relu de la base ; une fusion des instantanés) reste au niveau de
son pic. Prod, 20 décembre, dans un processus à part : 183 Mo après trois rafales de cinq requêtes, 159 en le
lui demandant (`malloc_trim`, 2 ms). Sans effet ailleurs que sous Linux avec la glibc.
"""

from __future__ import annotations

import ctypes
import time

EVERY = 15  # s : pas plus souvent après une requête ; l'appel prend les verrous de l'allocateur (2 ms)

_libc: ctypes.CDLL | None | bool = None  # False : pas de glibc ici
_last = 0.0


def _trim() -> None:
    global _libc
    if _libc is None:
        try:
            _libc = ctypes.CDLL("libc.so.6")
            _libc.malloc_trim  # noqa: B018 — absent d'une libc qui n'est pas la glibc
        except (OSError, AttributeError):
            _libc = False
    if _libc:
        _libc.malloc_trim(0)


def release(force: bool = False) -> None:
    """Rend la mémoire libérée, `EVERY` secondes au plus tôt après la dernière fois ; `force` : tout de suite
    (après une fusion des instantanés, qui libère des dizaines de Mo d'un coup)."""
    global _last
    now = time.monotonic()
    if not force and now - _last < EVERY:
        return
    _last = now
    _trim()


def release_after_request(**kwargs) -> None:
    """Branché sur `request_finished` : la réponse est partie, ce qu'elle a demandé est libéré."""
    release()
