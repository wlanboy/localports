"""Fehlerklassen. Nur `app.main` beendet das Programm, alle anderen Module werfen."""

from __future__ import annotations


class LocalportsError(Exception):
    """Fehler, bei dem localports abbricht. `main` meldet ihn als `Fehler: <Text>`."""


class KubeError(LocalportsError):
    """Ein Aufruf von oc/kubectl ist fehlgeschlagen oder lieferte Unbrauchbares."""
