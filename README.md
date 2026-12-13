# localports

Wrapper um `oc port-forward` / `kubectl port-forward`. Man wählt Namespaces aus, und alle Services darin werden auf `localhost:<serviceport>` erreichbar.

## Voraussetzungen

- [uv](https://docs.astral.sh/uv/) zum Installieren und Starten
- `oc` oder `kubectl` im `PATH`, mit gültigem Login für den aktuellen Kontext

Linux ist die Hauptplattform, die CI testet nur dort. macOS nutzt dieselben POSIX-Signale und sollte genauso laufen. Unter Windows berücksichtigt der Code die Unterschiede (kein SIGHUP, Port-Prüfung per Bind-Versuch statt über die UID), regelmäßig getestet ist das aber nicht.

## Installation

```bash
uv tool install git+https://github.com/wlanboy/localports   # ohne Klonen
uv tool install .                                           # aus einem geklonten Repo
```

Danach steht `localports` als Befehl zur Verfügung. Im Repo geht es auch ohne Installation mit `uv run localports`.

## Nutzung

```bash
localports                          # interaktiv
localports -n shop -n db -y         # alle Services zweier Namespaces, ohne Rückfragen
localports -n shop -s 'web*'        # nur Services, deren Name mit web beginnt
```

Ein interaktiver Lauf sieht so aus:

```text
$ localports
CLI: oc   Kontext: dev/api-cluster:6443/alice

  1) db
  2) monitoring
  3) shop

Namespaces wählen (z.B. 1,3,5-7 oder Namen), '/text' filtert, '*' = alle:
> shop,db

  #  NAMESPACE  SERVICE   PORT
  1  shop       web       80 (http)
                          443 (https)
  2  shop       payments  8080 (http-api)
                          9090 (grpc)
  3  db         postgres  5432 (tcp-pg)

Übersprungen (nicht per port-forward erreichbar):
  shop/stripe: ExternalName

Welche Services weiterleiten? (Enter = alle, z.B. 1,3,5-7)
>

Port-Forwards laufen:
  shop/web       http://localhost:8080/   http
                 https://localhost:8443/  https
  shop/payments  http://localhost:8081/   http-api
                 localhost:9090           grpc
  db/postgres    localhost:5432           tcp-pg

Beenden mit Strg+C.
```

Port 80 und 443 landen hier auf 8080 und 8443, weil sich Ports unter 1024 nicht binden ließen. Deshalb weicht `payments` auf 8081 aus. Die Regeln dazu stehen unter [Port-Regeln](#port-regeln).

In beiden Prompts wählt man mit Nummern (`1,3,5-7`), Namen oder `*` für alle. Im Namespace-Prompt filtert `/text` die Liste.

### Optionen

| Option | Standard | Wirkung |
|---|---|---|
| `-n`, `--namespace NAME` | Prompt | Namespace ohne Rückfrage verwenden. Mehrfach möglich. |
| `-s`, `--service MUSTER` | Prompt | Nur passende Services weiterleiten, ohne Rückfrage. Das Muster passt auf den Service-Namen oder auf `namespace/name`, Platzhalter wie `web-*` oder `shop/*` sind erlaubt. Mehrfach möglich. |
| `-y`, `--yes` | aus | Alle Services ohne Rückfrage weiterleiten. |
| `--cli oc\|kubectl` | `oc`, sonst `kubectl` | Zu verwendendes CLI. |
| `--address IPS` | `127.0.0.1` | Lokale Bind-Adresse, wie bei `port-forward` eine kommagetrennte Liste aus IPs und `localhost`. |

Passt ein Muster aus `-s` auf keinen weiterleitbaren Service, bricht localports vor dem Start ab. Ein Tippfehler leitet so nicht stillschweigend weniger weiter. Ohne `-n` fragt localports auch mit `-s` nach den Namespaces.

localports prüft `--address` vor dem ersten Prompt und bricht ab, wenn die Adresse keine IP ist oder auf diesem Rechner nicht existiert. Bei `localhost` reicht es, wenn sich eine der beiden Adressen 127.0.0.1 und ::1 binden lässt, etwa wenn IPv6 abgeschaltet ist.

Mit `--cli oc` greift localports auf `oc projects` zurück, wenn der User keine Namespaces listen darf. Mit `--cli kubectl` gibt es diesen Rückgriff nicht.

## Port-Regeln

- Lokaler Port = Service-Port.
- Ist der Port auf der `--address` belegt oder schon vergeben, nimmt localports den nächsten freien.
- localports vergibt die lokalen Ports erst nach der Service-Auswahl. Nicht gewählte Services belegen keine Ports.
- Ports unter 1024 landen auf `port+8000` (80 → 8080, 443 → 8443), wenn sie sich nicht binden lassen. Ist `ip_unprivileged_port_start` gesenkt (z. B. für Podman), bleibt es beim Original-Port.
- UDP-Ports, `ExternalName`-Services und Services ohne Selector überspringt localports, weil `port-forward` sie nicht unterstützt.

Nach dem Start listet localports die Adressen auf, HTTP- und HTTPS-Ports als klickbare URL (Strg+Klick im Terminal). Das Protokoll leitet localports aus `appProtocol` (auch `kubernetes.io/ws` und `kubernetes.io/wss`), dem Port-Namen (`http-…`, `https-…`, `ws-…`, `wss-…`, `grpc-…`) und bekannten Ports wie 443 ab. Nicht-HTTP-Ports wie DNS oder gRPC erscheinen als `localhost:port`.

## Docker

Das Image enthält `kubectl` aus `registry.k8s.io/kubectl`, aber kein `oc`. Die kubeconfig gehört nach `/kube/config`:

```bash
docker build --build-arg REVISION=$(git rev-parse HEAD) -t localports .
docker run --rm -it --init --network host --read-only --tmpfs /tmp \
  -v ~/.kube/config:/kube/config:ro localports

# fertiges Image von Docker Hub
docker run --rm -it --init --network host --read-only --tmpfs /tmp \
  -v ~/.kube/config:/kube/config:ro wlanboy/localports
```

- `--network host` ist nötig, weil die lokalen Ports erst zur Laufzeit feststehen und sich nicht vorab mit `-p` freigeben lassen. Das funktioniert nur unter Linux.
- `-it` braucht localports für die Prompts. Ohne Terminal läuft es nur mit `-n` und zusätzlich `-y` oder `-s`.
- `--init` sorgt dafür, dass `docker stop` den Prozess sofort beendet, auch während eines Prompts.
- Der Container läuft als UID 1000. Die kubeconfig muss für diese UID lesbar sein.
- Login-Plugins (`exec` in der kubeconfig, etwa OIDC oder Cloud-CLIs) fehlen im Image. Mit solchen Kontexten gelingt die Anmeldung nur über ein Token in der kubeconfig.
- Ports unter 1024 landen auf `port+8000`, weil der Prozess nicht als root läuft. Mit `--network host` gilt `ip_unprivileged_port_start` des Hosts.

Die kubectl-Version steht im Dockerfile als `KUBECTL_VERSION` und lässt sich mit `--build-arg KUBECTL_VERSION=v1.xx.y` überschreiben.

## Verhalten im Detail

### Neustart und Beenden

Bricht ein Forward ab (z. B. bei einem Pod-Neustart), startet localports ihn automatisch neu. Strg+C beendet alle Forwards, ebenso das Schließen des Terminals oder ein `kill`.

Hat ein anderer Prozess einen lokalen Port zwischen Prüfung und Start belegt, meldet `port-forward` „Unable to listen on port …“. Ein Neustart würde jedes Mal am selben Port scheitern. localports beendet dann alle Forwards und bricht mit einer Fehlermeldung ab (Exit-Code 1). Beim nächsten Start vergibt localports den Port neu. Dasselbe passiert, wenn sich `oc` oder `kubectl` nicht mehr starten lässt.

### Exit-Codes

| Code | Bedeutung |
|---|---|
| `0` | Mit Strg+C beendet |
| `1` | Fehler, die Meldung beginnt mit `Fehler:` |
| `2` | Ungültige Optionen |
| `130` | Strg+C in einem Prompt oder während einer Abfrage vor dem Start |
| `128 + Signal` | Durch ein Signal beendet, z. B. `143` bei SIGTERM |

### Timeouts

Die kurzen Abfragen vor dem Start (Kontext, Namespaces, Services) laufen mit `--request-timeout=10s`, nach 20 s bricht localports sie hart ab. So hängt localports nicht, wenn der Cluster nicht erreichbar ist oder ein Login-Plugin wartet.

Für `port-forward` selbst übergibt localports keine Timeout-Flags, es gelten die Standardwerte von `kubectl` bzw. `oc` (das `oc`-Kommando nutzt denselben Code):

| Timeout | Standard | Wirkung |
|---|---|---|
| `--pod-running-timeout` | `1m` | So lange wartet `port-forward`, bis ein Pod hinter dem Service läuft. Danach bricht es ab. |
| `--request-timeout` | `0` (keins) | Gilt für einzelne API-Requests. Die laufende Port-Forward-Verbindung begrenzt es nicht. |
| Kubelet `streamingConnectionIdleTimeout` | `4h` | Fließen so lange keine Daten, schließt der Node die Verbindung. Der Wert wird im Cluster konfiguriert, nicht am Client. |

Load Balancer oder Proxys vor dem API-Server haben oft eigene, kürzere Idle-Timeouts und trennen ungenutzte Forwards dann früher.

Endet `port-forward` aus einem dieser Gründe, startet localports den Forward nach 1 s neu. Bei wiederholtem Abbruch verdoppelt sich die Wartezeit bis maximal 30 s. Lief ein Forward länger als 30 s stabil, beginnt die Wartezeit wieder bei 1 s.

## Entwicklung

```bash
uv run pytest        # Tests
uv run ruff check    # Linter
uv run pyright       # Typprüfung
```
