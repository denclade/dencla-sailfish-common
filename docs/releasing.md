<!-- SPDX-FileCopyrightText: 2026 Dennis Burgermeister -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->

# Releases von harbour-Apps und ihren Servern

Ein Verfahren für alle `harbour-*`-Apps. Jede App hat ein App-Release;
Apps mit Server (Standard: PocketBase auf d0b) zusätzlich ein davon
getrenntes Server-Release. Die Skripte liegen hier unter `scripts/`, was
sich je App unterscheidet, steht als Option im Task der App. Die
Task-Namen: [mise-tasks.md](mise-tasks.md).

## Prinzip

| | App | Server |
|---|---|---|
| Versionsquelle | `Version:` in `rpm/<app>.spec` | `server/VERSION` (eine Zeile) |
| Tag | `v<version>` | `cloud-v<version>` |
| vorbereiten | `release:prepare` (`scripts/release.py`) | `cloud:release:prepare` (`scripts/cloud_release.py`) |
| ausliefern | `release:deploy` (`scripts/app_release.py`) | `cloud:release:deploy` (`scripts/cloud_release.py`) |
| Lieferung | `dist/<app>-<tag>/` | `dist/<service>-<tag>.tar.zst` + `.sha256` |
| CI | Tag `v*` → Lieferung am Forgejo-Release | Tag `cloud-v*` → Anhang am Forgejo-Release |

1. **Eine Versionsquelle.** Alles andere leitet sich daraus ab. Von Hand
   wird keine Version geändert, nur über `prepare`.
2. **SemVer 2.0.0 ohne Build-Metadaten** (`+…` ist in d0b-Tags nicht
   erlaubt). Vorabversionen mit Punkt: `1.2.0-beta.2`, damit `beta.10`
   nach `beta.2` kommt. Vor 1.0 erhöht eine neue Funktion die zweite
   Stelle, eine Korrektur die dritte.
3. **Getrennte Tag-Namensräume.** `v*` passt nicht auf `cloud-v…`; App
   und Server stören sich weder lokal noch in CI.
4. **Zwei Schritte.** `prepare` setzt die Version, committet und setzt
   ein annotiertes Tag; es baut nichts. `deploy` setzt keine Version und
   baut nur den getaggten, sauberen Stand.
5. **Lieferung = genau ein Commit.** `deploy` verlangt: Tag passt zur
   Version, Arbeitsbaum sauber, HEAD auf dem Tag; danach prüft es, dass
   der Build den Baum nicht verändert hat. Neu bauen ohne Versionswechsel:
   dasselbe Tag noch einmal. Nach einer Änderung braucht es eine höhere
   Version.
6. **Der Tag-Push veröffentlicht.** Kein Task pusht, lädt hoch oder ruft
   `app deploy` auf; erst das gepushte Tag startet den Release-Runner,
   der baut und das Ergebnis ans Forgejo-Release hängt. Tags einzeln
   pushen (`git push dencla <tag>`, nie `--tags`); ein gepushtes Tag wird
   nie verschoben.

## App-Release

```sh
mise run release:prepare -- minor --dry-run   # neue Version und Changelog-Abschnitt zeigen
mise run release:prepare -- minor             # Prüfungen, Version, Changelog, Commit, Tag v0.10.0
git push dencla main v0.10.0                  # der Release-Runner baut die RPMs und hängt sie ans Release
```

`dencla` ist das Remote auf git.dencla.de. `mise run release:deploy --
v0.10.0` baut dieselbe Lieferung lokal nach `dist/harbour-<app>-v0.10.0/`;
für ein Release nötig ist das nicht.

**`release:prepare`** (`scripts/release.py`, `--help` listet alle
Optionen) erhöht `Version:` in der `.spec`, setzt `Release:` auf 1,
schreibt `CHANGELOG.md` ([Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
Abschnitt `## [Unreleased]` oben) und `rpm/<app>.changes`, committet
`(c) Release X.Y.Z` und setzt das Tag. Vorher laufen `--preflight` (auch
mit `--skip-checks`) und `--test`. Die Commit-Präfixe ordnen den
Changelog: `(+)` neu, `(f)` behoben, `(c)` geändert, `(-)` entfernt.

| Option | Wofür |
|---|---|
| `--runner mise` | Task-Runner (alte Apps: `just`) |
| `--branch main` | Release-Branch (Standard `master`) |
| `--preflight check:legal` | Pflichtprüfung, läuft auch mit `--skip-checks` (mehrfach) |
| `--test check` | Tests vor dem Release (mehrfach) |
| `--carry "$DENCLA_COMMON"` | darf uncommittet sein und kommt in den Release-Commit (Submodul-Zeiger) |
| `--require-release PATH` | Submodul muss selbst auf einem `v*`-Tag stehen |
| `--lang de`, `--heading +=Text` | deutscher Changelog, einzelne Überschrift umbenennen |
| `--mirror-version FILE` | zweite Datei mit `version = "X.Y.Z"` mitziehen (z. B. `Cargo.toml`) |
| `--sync CMD`, `--sync-file PATH` | abgeleitete Dateien neu erzeugen (Lock-File) |

**`release:deploy <tag>`** (`scripts/app_release.py`) bricht ab, wenn das
Tag nicht `v` + `Version:` lautet, der Baum nicht sauber ist oder HEAD
nicht auf dem Tag steht. Dann:

1. `--preflight`-Tasks (z. B. `check:legal`),
2. für aarch64, armv7hl und i486 (`--arch` schränkt ein; das SDK-Release
   kommt aus `SAILFISH_SDK_TARGET`) erst die `--prebuild`-Tasks mit dem
   Target als Argument (was der RPM-Build braucht, aber nicht selbst
   bauen kann, z. B. eine vorab gebaute Bibliothek für genau diese
   Architektur), dann das RPM mit `scripts/sdk-rpm.sh` bauen (mit den
   Makros aus `SDK_RPM_DEFINES`), Tests im `%check` inklusive, und Jollas
   Harbour-Prüfung darauf, danach je RPM die `--rpm-check`-Tasks mit dem
   Pfad als Argument (`check:rpm`),
3. prüfen, dass Build und `--prebuild` den Arbeitsbaum nicht verändert
   haben,
4. `dist/<app>-<tag>/` neu anlegen: die RPMs, das Quellarchiv
   `<app>-X.Y.Z-source.tar.bz2` mit allen Submodulen an den referenzierten
   Commits (ein GitHub-Archiv enthält sie nicht) und `SHA256SUMS`.

**`check:rpm <rpm>`** (`scripts/rpm-payload-check.py`) liest das RPM
selbst (nur Python-Standardbibliothek, kein `rpm2cpio`) und scheitert,
wenn `share/<app>/legal/impressum.html` oder `datenschutz.html` fehlt,
leer ist oder noch eine Entwicklungsfassung ist (Vorschauvermerk aus
`cmake/GenerateLegal.cmake`, Entwurfsmarker, unersetzter
`@LEGAL_…@`-Platzhalter), oder wenn `share/<app>/licenses/index.json`
fehlt oder eine Lizenzdatei nennt, die das Paket nicht oder leer
enthält. So prüft `release:deploy` den Inhalt, der wirklich ausgeliefert
wird, nicht nur die lokale Konfiguration (`check:legal`).

App-Tag und Submodul-Commits müssen in den öffentlichen Repositories
liegen, bevor das Tag gepusht wird: Der Runner holt sie von dort.

**Version in der App.** CMake liest die `.spec` (das RPM übergibt
`-DAPP_VERSION=%{version}`, jeder andere Build hängt `-dev` an), `main()`
setzt `app->setApplicationVersion(APP_VERSION)`, QML zeigt
`Qt.application.version`.

```cmake
file(STRINGS "${CMAKE_SOURCE_DIR}/rpm/<app>.spec" SPEC_VERSION REGEX "^Version:")
string(REGEX REPLACE "^Version:[ \\t]*" "" SPEC_VERSION "${SPEC_VERSION}")
set(APP_VERSION "${SPEC_VERSION}-dev" CACHE STRING "Application version")
target_compile_definitions(<app> PRIVATE APP_VERSION="${APP_VERSION}")
```

## Server-Release

Für Apps mit eigenem Dienst auf d0b. Standard ist PocketBase; ein anderer
Server nennt `--profile` und `--include` selbst oder baut sein Bündel
selbst, hält dann aber Tags und Tasks gleich.

```sh
mise run cloud:release:prepare minor --dry-run   # nächste Version und Server-Commits seit dem letzten Tag
mise run cloud:release:prepare minor             # server/VERSION, Commit "(c) Cloud release 1.1.0", Tag cloud-v1.1.0
git push dencla main cloud-v1.1.0                # der Release-Runner baut, testet und hängt das Bündel ans Release
```

Danach auf d0b `app deploy <service> cloud-v1.1.0`. Das Remote auf
git.dencla.de heißt in jedem Checkout anders; `prepare` nennt am Ende den
passenden Push. `cloud:release:deploy` und `cloud:test:containers` (Podman
oder Docker) laufen auch lokal, für ein Release nötig ist das nicht.

**`cloud:release:prepare <patch|minor|major|version>`** zählt von
`server/VERSION` weiter; aus einer Vorabversion wird die Version, auf die
sie zielt (`1.1.0-rc.2` → `1.1.0`). Es bricht ab, wenn die Version kein
SemVer ist, nicht größer als die in `server/VERSION`, der Baum nicht
sauber ist oder `cloud-v<version>` schon existiert. Sonst ändert es nur
`server/VERSION`, committet und taggt. Neue App: `server/VERSION` mit
`0.0.0` anlegen (plus `server/VERSION.license` für REUSE).

**`cloud:release:deploy <tag>`** prüft Tag, Version, sauberen Baum und
HEAD wie beim App-Release, dann `containers/` gegen den d0b-Vertrag
(unten), dann `--preflight`-Tasks, dann baut es `deploy/` neu und packt
es. **`cloud:build [tag]`** baut dasselbe Bündel ohne die
Release-Prüfungen (Tag `dev` oder `pr-<n>`); es geht nie auf den Server.

**Bündel.** Nur versionierte Dateien (`git ls-files`): ignorierte Daten
neben den Quellen (Caches, `pb_data`, `.env`) kommen nie hinein.

```text
deploy/
  MANIFEST      contract=1, service, release=<tag>, commit=<sha>, built, profile, roles
  SHA256SUMS    "<sha256>  ./<pfad>" für jede übrige Datei, sortiert
  containers/   ohne REUSE-Dateien *.license
  pb/pb_migrations/, pb/pb_hooks/, pb/pb_public/   (Profil pocketbase, aus server/)
```

Die Rollen ergeben sich aus `containers/quadlets/<service>-<rolle>.container`.
Symlinks, Hardlinks, Sonderdateien und Namen mit CR, LF oder `\` werden
vor dem Kopieren und vor dem Packen abgelehnt. Archiv mit GNU tar
`--zstd`, Name `<service>-<tag>.tar.zst`, mit dem Tag unverändert.

| Option von `cloud_release.py` | Standard | Wofür |
|---|---|---|
| `--service NAME` | – | d0b-Dienst = Linux-Benutzer = Pod (`$CLOUD_SERVICE`) |
| `--profile P` | `pocketbase` | `profile=` im MANIFEST |
| `--include SRC[:DEST]` | die drei `server/pb_*` → `pb/` | ersetzt die Vorgabe des Profils (mehrfach) |
| `--version-file` | `server/VERSION` | |
| `--preflight TASK` | – | muss vor dem Bauen bestehen, z. B. `cloud:test` |

**d0b-Vertrag, den `deploy` und `build` vorab prüfen.** Jede
`<service>-<rolle>.container` hat `ReadOnly=true`, `NoNewPrivileges=true`,
`DropCapability=all`, `HealthCmd=`, `Notify=healthy`,
`Image=localhost/<service>-<rolle>:@RELEASE@` und `Pull=never`; es gibt
`<service>.pod` und `<rolle>.Containerfile`. Verboten sind `Network=`,
`PodmanArgs=`, `AddCapability=`, `Sysctl=` und Zeilenfortsetzungen.
Die letzte Stufe jedes Containerfiles bringt mit `apk upgrade --no-cache`
(oder `apt-get upgrade -y`) die Paketkorrekturen ins Image, die das
Basis-Image noch nicht hat.
`build.env` nur `KEY=wert` ohne Kommentare (jede Zeile wird
`--build-arg`; den Lizenzkopf in `build.env.license`), `smoke.txt` nur
`GET <pfad> <status> [header]`. Den vollständigen Vertrag (Caddy,
Ports, Volumes) prüft erst `app deploy` auf d0b; die App dokumentiert ihn
in ihrem `docs/deploy.md`.

**`cloud:test:containers`** (`scripts/cloud-test-containers.sh`) baut
jede Rolle aus `deploy/` mit `--pull=always` und den `build.env`-Werten
und startet sie wie auf d0b: `--read-only`, `--cap-drop=all`,
`no-new-privileges`, UID 1000, Volumes als Wegwerf-tmpfs, keine echten
Geheimnisse. Es wartet bis 60 s auf den `HealthCmd` und räumt immer auf.
Ohne Podman nimmt es Docker (so auf dem Release-Runner), `CONTAINER_TOOL`
legt eins fest.

## CI (Forgejo)

Die Workflows laufen auf dem gemeinsamen Release-Runner (Label `release`,
Typ host; d0b-infra, `services/forgejo/docs/runner.md`). Er hat Docker,
git, curl und zstd, aber weder mise noch Python. Die Organisation des
Repos muss ihn registriert haben. Zum Veröffentlichen genügt das
Job-Token. Der Titel eines Releases ist sein Tag (`v1.1.0`,
`cloud-v1.1.0`), denn App und Server können dieselbe Version haben.

### App

| Datei | Wofür |
|---|---|
| `release/Dockerfile` | Build-Umgebung: Platform SDK mit den Targets aller drei Architekturen, mise, die `BuildRequires` der `.spec`, bei einem Rust-Kern die Toolchain aus `rust-toolchain.toml` |
| `release/sfdk` | Ersatz für `sfdk` darin: Der Container ist selbst die Build-Engine, deshalb laufen Skripte und Tasks der App unverändert |
| `scripts/app-runner.sh <tag>` | auf dem Runner: Image bauen, `release:deploy` im Container ausführen (`app-runner-build.sh`), Lieferung nach `dist/` holen; `--snapshot` baut HEAD ohne Tag |
| `scripts/app-publish.sh <tag>` | die drei RPMs, das Quellarchiv und `SHA256SUMS` ans Forgejo-Release hängen; Text ist die Tag-Nachricht; wiederholbar |

Einmalig einrichten:

1. **Actions-Secret `SAILFISH_PROVIDER_JSON`** in der Organisation, Inhalt
   von `legal/provider.local.json` ([legal.md](legal.md)). Die Angaben
   erscheinen im RPM, aber weder im Git noch im Quellarchiv.
2. **Benutzer-IDs des Runners.** Jollas SDK enthält Dateien der IDs 100000
   und 500000. In einem unprivilegierten LXC-Container bricht Docker sonst
   mit `failed to Lchown … invalid argument` ab; die Zuordnung beschreibt
   nobo, `clients/sailfish/docs/releasing.md`. Beide Images haben dieselbe
   Basis, auf einem Runner, der nobo baut, ist nichts zu tun.

Der erste Lauf lädt rund 5 GB, danach liegt die Basis auf dem Runner. Eine
neue SDK-Version ändert Tag, Digest und Target-Namen im Dockerfile, in
eigenem Commit. **Probelauf:** *Actions → app-release → Workflow
ausführen* baut und prüft den Zweig wie ein Release und veröffentlicht
nichts.

`.forgejo/workflows/app-release.yml`, in jeder App gleich:

```yaml
name: app-release

on:
  push:
    tags: ["v*"]
  workflow_dispatch:

jobs:
  release:
    runs-on: release
    timeout-minutes: 180
    defaults:
      run:
        shell: bash
    env:
      COMMON: 3rdparty/dencla-sailfish-common/scripts
    steps:
      # Without an action: a runner of type host needs no Node then.
      - name: Check out the tag with its submodules
        env:
          FORGEJO_TOKEN: ${{ github.token }}
        run: |
          set -euo pipefail
          rm -rf src
          git -c "http.$GITHUB_SERVER_URL/.extraHeader=Authorization: token $FORGEJO_TOKEN" clone --quiet \
              --recurse-submodules --branch "$GITHUB_REF_NAME" "$GITHUB_SERVER_URL/$GITHUB_REPOSITORY.git" src
      # The same checks as locally: a tag that does not match the .spec fails.
      - name: Build and check the packages
        working-directory: src
        env:
          BUILD: ${{ github.ref_type == 'tag' && github.ref_name || '--snapshot' }}
          SAILFISH_PROVIDER_JSON: ${{ secrets.SAILFISH_PROVIDER_JSON }}
        run: $COMMON/app-runner.sh "$BUILD"
      - name: Attach the packages to the release
        if: github.ref_type == 'tag'
        working-directory: src
        env:
          FORGEJO_TOKEN: ${{ github.token }}
          FORGEJO_API: ${{ github.api_url }}
          FORGEJO_REPOSITORY: ${{ github.repository }}
        run: $COMMON/app-publish.sh "$GITHUB_REF_NAME"
```

**App in einem Monorepo.** Die Skripte laufen im Ordner der App; gebaut wird
das ganze Repository. `RELEASE_TAG_PREFIX` nennt, was im Tag vor der Version
steht. Gegenüber der Vorlage ändern sich nur Name, Tags und Ordner:

```yaml
on:
  push:
    tags: ["sailfish-v*"]
# …
    env:
      COMMON: 3rdparty/dencla-sailfish-common/scripts
      RELEASE_TAG_PREFIX: sailfish-v
# … in beiden Schritten nach dem Checkout:
        working-directory: src/clients/sailfish
```

`release:prepare` und `release:deploy` müssen dasselbe Präfix setzen
(`app_release.TAG_PREFIX`).

### Server

| Skript | Wofür |
|---|---|
| `scripts/cloud-runner.sh <task>` | mise-Task der App in einem Container ausführen |
| `scripts/cloud-test-containers.sh <service>` | Rollen direkt mit dem Docker des Runners testen |
| `scripts/cloud-publish.sh <service> <tag>` | Archiv und Prüfsumme ans Forgejo-Release hängen; Text sind die Server-Commits, die `cloud:release:prepare` in die Tag-Nachricht schreibt; wiederholbar |

`.forgejo/workflows/release.yml` der App:

```yaml
on:
  push:
    tags: ["cloud-v*"]
jobs:
  release:
    runs-on: release
    timeout-minutes: 30
    defaults:
      run:
        shell: bash
    env:
      COMMON: 3rdparty/dencla-sailfish-common/scripts
    steps:
      # Ohne Action, die Node auf dem Host bräuchte.
      - name: Check out the tag with its submodules
        env:
          FORGEJO_TOKEN: ${{ github.token }}
        run: |
          set -euo pipefail
          rm -rf src release-home
          git -c "http.$GITHUB_SERVER_URL/.extraHeader=Authorization: token $FORGEJO_TOKEN" clone --quiet \
              --recurse-submodules --branch "$GITHUB_REF_NAME" "$GITHUB_SERVER_URL/$GITHUB_REPOSITORY.git" src
      - name: Test the release scripts
        working-directory: src
        run: $COMMON/cloud-runner.sh test:release
      # Dieselbe Prüfung wie lokal: ein Tag, das nicht zu server/VERSION passt, scheitert.
      - name: Check and build the bundle
        working-directory: src
        run: $COMMON/cloud-runner.sh cloud:release:deploy "$GITHUB_REF_NAME"
      - name: Test the containers
        working-directory: src
        run: $COMMON/cloud-test-containers.sh <service>
      - name: Attach the bundle to the release
        working-directory: src
        env:
          FORGEJO_TOKEN: ${{ github.token }}
          FORGEJO_API: ${{ github.api_url }}
          FORGEJO_REPOSITORY: ${{ github.repository }}
        run: $COMMON/cloud-publish.sh <service> "$GITHUB_REF_NAME"
```

Für PRs dasselbe mit `cloud:build "pr-<n>"` statt `cloud:release:deploy`
und ohne den letzten Schritt. Der Job läuft ohne Container auf dem Runner,
deshalb nur für Branches des eigenen Repos, nie für Forks:
`if: github.event.pull_request.head.repo.full_name == github.repository`.
Ein Push auf `main` startet keinen Workflow. Sobald `.forgejo/workflows/`
existiert, ignoriert Forgejo `.github/workflows/`.

## mise-Tasks

```toml
[tasks."release:prepare"]
run = 'python3 "$DENCLA_COMMON/scripts/release.py" --runner mise --branch main --preflight check:legal --test check --carry "$DENCLA_COMMON"'

[tasks."release:deploy"]
usage = 'arg "<tag>" help="v<.spec Version>, e.g. v1.1.0"'
run = 'python3 "$DENCLA_COMMON/scripts/app_release.py" deploy "$usage_tag" --preflight check:legal --rpm-check check:rpm'
# App, deren RPM etwas Vorgebautes je Architektur linkt: zusätzlich
#   --prebuild <task>   (der Task bekommt das SDK-Target als Argument)

[tasks."check:rpm"]
usage = 'arg "<rpm>" help="Path of a built RPM, e.g. RPMS/<app>-1.1.0-1.aarch64.rpm"'
run = 'python3 "$DENCLA_COMMON/scripts/rpm-payload-check.py" "$usage_rpm"'

# nur mit Server
[tasks."cloud:build"]
usage = 'arg "[tag]" default="dev" help="Any tag d0b accepts, e.g. pr-12"'
run = 'python3 "$DENCLA_COMMON/scripts/cloud_release.py" build "$usage_tag" --service "$CLOUD_SERVICE"'

[tasks."cloud:test:containers"]
run = '"$DENCLA_COMMON/scripts/cloud-test-containers.sh" "$CLOUD_SERVICE"'

[tasks."cloud:release:prepare"]
usage = '''
arg "<version>" help="patch, minor, major or a version, e.g. 1.2.0-beta.1"
flag "--dry-run" help="Only show the next version and the server's commits since the last one"
'''
run = 'python3 "$DENCLA_COMMON/scripts/cloud_release.py" prepare "$usage_version" ${usage_dry_run:+--dry-run} --service "$CLOUD_SERVICE"'

[tasks."cloud:release:deploy"]
usage = 'arg "<tag>" help="cloud-v<server/VERSION>, e.g. cloud-v1.1.0"'
run = 'python3 "$DENCLA_COMMON/scripts/cloud_release.py" deploy "$usage_tag" --service "$CLOUD_SERVICE"'
```

`.gitignore` der App: `/deploy/`, `/dist/`, `/release-assets/`.

## Tests

```sh
python3 -m unittest discover -s tests -p 'test_*release.py'   # hier
mise run test:release                                          # aus einer App
```

Abgedeckt: gültige und ungültige Versionen und Tags, Präzedenz
(`beta.2 < beta.10`), Tag ≠ Version, `prepare` in einem Wegwerf-Repo
(ein Commit, nur die Versionsdatei, annotiertes Tag; schmutziger Baum,
kleinere Version, vorhandenes Tag scheitern), App-Lieferung mit
Submodul-Quellarchiv und Ersatz für das SDK, Server-Bündel (nur
versionierte Dateien, `SHA256SUMS` vollständig, Links abgelehnt,
Vertrag), die CI-Skripte gegen ein nachgebautes Forgejo und Docker. Das
Image selbst prüft nur ein Probelauf auf dem Runner.

## Was Agents nicht tun dürfen

- Kein `git push`, kein Upload, kein `app deploy` ohne ausdrücklichen
  Auftrag. Ein gepushtes Tag veröffentlicht.
- Keine Version von Hand setzen; nur über `release:prepare` bzw.
  `cloud:release:prepare`.
- `deploy` nicht mit schmutzigem Baum erzwingen (Stash, Prüfung
  auskommentieren). Erst committen, dann eine höhere Version taggen.
- Tags nicht verschieben oder löschen, wenn sie gepusht sein könnten.
