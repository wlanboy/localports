"""Aufrufe von oc/kubectl: CLI erkennen, Namespaces und Services lesen."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import NotRequired, TypedDict, cast

from .errors import KubeError, LocalportsError

DEFAULT_CLIS = ("oc", "kubectl")

# Obergrenze für einzelne oc/kubectl-Aufrufe (nicht für port-forward). Fängt
# auch Hänger ab, die --request-timeout nicht erfasst, etwa ein Login-Plugin.
TIMEOUT = 20


# Ausschnitt eines Service-Objekts der Kubernetes-API, nur die genutzten Felder.
# Die Typen werden zur Laufzeit nicht geprüft, sie dienen pyright.
class ServicePort(TypedDict):
    port: int
    name: NotRequired[str]
    protocol: NotRequired[str]
    appProtocol: NotRequired[str]


class ServiceSpec(TypedDict, total=False):
    type: str
    selector: dict[str, str]
    ports: list[ServicePort]


class ServiceMetadata(TypedDict):
    name: str


class Service(TypedDict):
    metadata: ServiceMetadata
    spec: NotRequired[ServiceSpec]


def detect_cli(preferred: str | None) -> str:
    candidates = [preferred] if preferred else list(DEFAULT_CLIS)
    for name in candidates:
        if shutil.which(name):
            return name
    raise LocalportsError(f"{' oder '.join(candidates)} nicht im PATH gefunden.")


def run(cli: str, *args: str) -> str:
    cmd = [cli, "--request-timeout=10s", *args]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise KubeError(f"{cli} {' '.join(args)}: keine Antwort nach {TIMEOUT}s "
                        "(Cluster erreichbar, Login gültig?)") from None
    except OSError as err:
        raise KubeError(f"{cli} lässt sich nicht starten: {err}") from None
    if res.returncode != 0:
        raise KubeError(res.stderr.strip() or f"{cli} {' '.join(args)} fehlgeschlagen")
    return res.stdout


def current_context(cli: str) -> str:
    try:
        return run(cli, "config", "current-context").strip()
    except KubeError:
        return "?"


def list_namespaces(cli: str) -> list[str]:
    try:
        out = run(cli, "get", "namespaces", "-o", "jsonpath={.items[*].metadata.name}")
        return sorted(out.split())
    except KubeError as err:
        # OpenShift: normale User dürfen oft keine Namespaces listen, aber Projekte.
        # Nur mit oc, wer --cli kubectl wählt, bekommt kein oc untergeschoben.
        if cli == "oc":
            try:
                return sorted(run(cli, "projects", "-q").split())
            except KubeError:
                pass
        raise KubeError(f"Namespaces konnten nicht geladen werden:\n{err}") from None


def list_services(cli: str, namespace: str) -> list[Service]:
    out = run(cli, "get", "services", "-n", namespace, "-o", "json")
    try:
        items = json.loads(out)["items"]
    except (ValueError, TypeError, KeyError):
        items = None
    if not isinstance(items, list):
        raise KubeError(f"{cli} get services -n {namespace}: unerwartete Ausgabe, "
                        "keine Service-Liste")
    return cast("list[Service]", items)
