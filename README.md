# KIMS-F14

Inventar und Dokumentation der KI-Anwendungen für die KI-Governance.

- **Liste:** alle KI-Anwendungen, eine Zeile je Anwendung mit den wichtigsten der 12 Felder des „AI system factsheet“ (Datenmodell im OSF-Wiki (Projekt jrxyn)), mit Suche, Filter und Excel-Export. Leere Felder erscheinen als „offen“.
- **Statistik:** Anzahl der KI-Anwendungen je Risikostufe über der Liste. Nicht eingestufte zählen als „offen“. Die Zählweise ist wählbar: alle Anwendungen, KI-Systeme nach KI-Verordnung oder KI-Systeme nach ISO/IEC 22989. Weitere stehen in `COUNTINGS` in `app/schema.py`.
- **docsi:** Je Anwendung lässt sich die Adresse ihres Buchs in docsi eintragen, die Liste zeigt dann den Link. docsi öffnet immer das zuletzt gewählte Projekt, ein Link in ein anderes Projekt führt deshalb erst nach dessen Auswahl ans Ziel.
- **KI-System oder nicht:** Beides wird getrennt mit Begründung festgehalten. Der Bereichsausschluss nach Art. 2 KI-Verordnung ist ein eigenes Feld mit Auswahl (zum Beispiel Militär, Forschung, quelloffene Lizenz). Ist eine Anwendung kein KI-System nach Art. 3 Nr. 1 oder ausgeschlossen, entfällt die Risikostufe. Nach ISO/IEC 22989 ist „ja“ vorbelegt und änderbar.
- **Datensätze:** Jeder Datensatz hat ein Datenprofil mit 18 Attributen (`PROFILE` in `app/datasets.py`), dazu Version und Ablageort. Jedes KI-System braucht mindestens einen Testdatensatz. Zu jedem Testdatensatz können ein Validierungs- und ein Trainingsdatensatz gehören. Gespeichert werden Angaben und Ablageort, nicht die Daten.
- **Datenkatalog:** Alle Daten über alle KI-Anwendungen (`app/sources.py`), dazu die Objekte und Attribute von KIMS aus dem Datenmodell (`model.catalogue`). Ein Eintrag gehört zu beliebig vielen Anwendungen. Felder kommen aus dem Datenmodell und lassen sich in der Verwaltung ergänzen. Abteilung und Sicherheitsklasse nutzen dieselben Werte wie das Factsheet. Woher ein Attribut kommt und ob es fachlich oder technisch ist, steht in `app/lineage.py`.
- **Vorgaben:** Stand je Anforderung aus Grundschutz++ und ISO/IEC 27001:2022 (`app/standards.py`). Grundschutz++ kommt vom [BSI](https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek), Lizenz [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.de), und wird beim Betrieb geladen, dieses Repository enthält den Text nicht. Zur ISO-Norm stehen hier nur Nummern und eigene Beschreibungen.
- **SBOM und Pakete:** Je Anwendung lassen sich SBOMs als CycloneDX oder SPDX hochladen. Die Ansicht „Pakete“ zeigt als Graph oder Tabelle zu jedem Bestandteil, wie viele und welche KI-Anwendungen ihn in welcher Version enthalten, auch gemeinsame Modelle und Basis-Images. Darüber stehen Anwendungsgruppen und Abteilungen, so ist zu sehen, wen ein Paket betrifft.
- **Sicherheitslücken:** Einmal am Tag lädt KIMS die Listen von [OSV.dev](https://google.github.io/osv.dev/data), der [NVD](https://nvd.nist.gov/vuln/data-feeds) und der [CISA](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) und gleicht sie mit den SBOMs ab, dazu kommen die Hinweise von [CERT-Bund](https://wid.cert-bund.de) (`app/vulns.py`, `app/vulnfeeds.py`). Geladen werden ganze Listen, Paketnamen gehen nie nach außen. Fehlalarme lassen sich mit Begründung als „nicht betroffen“ kennzeichnen, je Paketversion und Anwendung. Verglichen wird die Version aus der SBOM, ob der betroffene Teil genutzt wird, zeigt das nicht. Nicht prüfbar sind Anwendungen ohne SBOM, Laufzeiten ohne genaue Version (etwa `python:3.12`) und Pakete von Wolfi, deren Daten nicht frei nutzbar sind. KIMS nutzt Daten der NVD, ist aber nicht von ihr geprüft oder empfohlen.
- **KI-System nach KI-Verordnung:** Das Ergebnis ergibt sich aus den Merkmalen nach Art. 3 Nr. 1, geprüft wird in der Tabelle in Kapitel A1. Sechs sind Pflicht, die Anpassungsfähigkeit ist es nicht. Jedes Merkmal hat einen eigenen Prompt (`app/criteria.py`, `app/prompts.py`) und geht einzeln an das Sprachmodell. Alle sechs erfüllt heißt KI-System, eines nicht erfüllt heißt kein KI-System, sonst offen.
  Per Knopfdruck entwirft ein On-Prem-LLM Ergebnis und Begründung, Eingabe sind nur die drei Zweckfelder. Unter jedem Feld steht „KI-generiert“ oder nach einer Änderung oder Bestätigung „Human Control“. Den Prompt sehen und ändern Admins unter „Verwaltung“.
- **KI-Hilfe beim Ausfüllen (`app/assist.py`):** Texte für die Zweckfelder aus Stichpunkten, Vorschläge für Risikostufe und Fehlanwendungen. Ein Vorschlag wird erst nach „Übernehmen“ und „Speichern“ Teil des Factsheets. Ob er unverändert ist, stellt der Server fest.
- **Risiken:** Katalog in drei Gruppen. „Macro Risks“ sind 21 Risiken in 6 Kategorien nach der Risikoliste im OSF-Projekt jrxyn (`app/risks.py`), die deutschen Texte sind ein eigener, ungeprüfter Vorschlag. „MITRE Risks“ ist noch leer. „Additional Risks“ pflegt man in der Verwaltung. Schon eingetragene lassen sich nur stilllegen.
- **Risikomatrix:** Je Anwendung wird eingetragen, welche Risiken zutreffen, dazu Wahrscheinlichkeit und Auswirkung (1 bis 5), Begründung, Ursachen und beide Werte nach den Maßnahmen. Der Wert ist Wahrscheinlichkeit mal Auswirkung. Die Schwellen 5, 10 und 15 für Mittel, Hoch und Sehr hoch sind ein Vorschlag und in der Verwaltung änderbar. Der Management-Report zeigt alle Anwendungen in einer Matrix. Die Stufe ist unabhängig von der Risikostufe nach KI-Verordnung.
- **Maßnahmen:** Eigene Einträge je Anwendung mit Verantwortlichen, Termin und Stand (`app/measures.py`). Eine Maßnahme kann gegen mehrere Risiken wirken und Vorgaben erfüllen.
- **Chat:** Fragen zum Inventar in normaler Sprache, Antworten mit Belegen, siehe unten.
- **Management-Report:** Bewertung der Vertrauenswürdigkeit nach [VDE SPEC 90012 V1.0](https://vde.com/resource/blob/2337818/a24b13db01773747e6b7bba4ce20ea60/vcio-based-description-of-systems-for-ai-trustworthiness-characterisationvde-spec-90012-v1-0--en--data.pdf) (VCIO-Modell: 5 Werte, 15 Kriterien, 53 Indikatoren), dazu Einstufung und Handlungsbedarf. Er wird immer live aus der Liste berechnet. Bewertet wird auf der Seite der Anwendung, solange Indikatoren fehlen, steht im Report „nicht bewertet“. Die Kurztexte sind eigene Formulierungen, was die Stufen verlangen, steht in der Spezifikation.
- **Dokumentation:** 13 Kapitel je Anwendung, jedes Speichern ergibt eine neue Version. Export als Markdown.
- **PDF-Auszug:** Factsheet, Tests, Tatbestände, Datensätze, Risikomatrix und Sicherheitslücken einer Anwendung in einer Datei (`app/pdf.py`), nur mit dem Exportrecht. Schrift: DejaVu Sans, Lizenz in `app/fonts/LICENSE.txt`.
- **Marketing Material:** Folie mit Situation, Complication und Solution aus dem Factsheet (`app/slide.py`), als ODP und PDF (`app/slidefile.py`), dazu Bilder, Dateien und Links (`app/materials.py`). Mitgelieferte Bilder zeigen erfundene Beispieldaten und liegen in `app/seed/marketing/`.
- **Datenmodell:** Alle Objekte und Beziehungen stehen in der Verwaltung als Bild und Tabelle. Dort legen Admins neue Felder an und pflegen Auswahlwerte wie Abteilungskürzel. Felder und Werte in Gebrauch lassen sich nur stilllegen, nicht löschen. Jedes Feld hat eine eindeutige ID wie F-001. Die mitgelieferten stehen in `app/seed/field_ids.json`, eigene Felder zählen ab F-500 weiter.
- **Entwurf und geprüft:** Ein Factsheet ist Entwurf, bis es jemand als geprüft kennzeichnet. Jede Änderung macht es wieder zum Entwurf. Der Verlauf zeigt, wer was geändert hat.

Die KI entwirft die Begründungen zu Art. 3 Nr. 1 und formuliert die Antworten im Chat. Alles andere folgt festen Regeln. Risikostufen sind eine Orientierung und keine Rechtsberatung.

## Vorbelegte Anwendungen

Beim ersten Start legt die App zwölf Anwendungen aus `app/seed/systems.json` an: docsi, emunutes, probe, spotter, leaper, bloodhound, hornet, firefly, quackflow, KIMS selbst und als Beispiele für eingekaufte Systeme Microsoft Copilot Studio und Microsoft Copilot Chat (aus öffentlichen Angaben von Microsoft). Die übrigen Angaben stammen aus den Repositories (Stand 30.12.2026). Risikostufe, Sicherheitsbauteil, Fehlanwendung und die Prüfung nach Art. 3 Nr. 1 sind Vorschläge (von Claude, deshalb als KI-generiert gekennzeichnet) und von niemandem geprüft. Jeder Eintrag wird nur einmal angelegt, gelöschte kommen nicht zurück.

Die SBOMs dazu liegen in `app/seed/sboms`, erzeugt mit `tools/seed_sboms.py`. Acht Repositories legen eigene ab. Für leaper und hornet sind die Python-Pakete aus `requirements.txt` aufgelöst, das kann vom laufenden Image abweichen. Modelle und Basis-Image sind aus Dockerfile, README und Helm-Werten ergänzt.

## Auf dem eigenen Rechner starten

```bash
docker login dhi.io        # einmalig, für die gehärteten Basis-Images
cp .env.example .env       # zum Ausprobieren ohne Portal: LOCAL_USER=lokal eintragen
docker compose up -d --build
```

Danach http://localhost:8780 öffnen. Unter Windows ohne Docker reicht ein Doppelklick auf `start-windows.bat` (braucht Python ab 3.12, installiert nur in den Ordner). Sonst mit Python 3.12:

```bash
cd app && pip install -r requirements.txt
LOCAL_USER=lokal uvicorn main:app --port 8780
```

## Anmeldung

Die Anmeldung kommt aus [app-portal](https://github.com/LilianDK/app-portal). Portal und KIMS müssen dafür auf derselben Domain liegen, sonst kommt das Cookie nicht an.

## Rollen und Rechte

Das Portal kennt nur „admin“ und „user“. Alles Weitere legt ein Admin in KIMS unter „Verwaltung“ fest: je Rolle ein Recht für jedes Feld, jede Ansicht, jedes Kapitel und jede Aktion. Eine Person hat genau eine Rolle.

| Startrolle | Sieht | Darf |
|---|---|---|
| Admin | alles | alles, Export erst nach Freigabe in der Verwaltung |
| Business Owner | nur zugeordnete Anwendungen, ohne SBOM | Zweck, Einordnung, Risiken und Bewertung bearbeiten, neue Anwendung anlegen |
| Architect | alle Anwendungen | Version, docsi, SBOM und Lösungsdesign bearbeiten, exportieren |
| Developer | nur zugeordnete Anwendungen | Technik, Datensätze, SBOM und Evaluation bearbeiten, exportieren, als einzige Rolle die späteren Schnittstellen nutzen |
| Risk Manager | alle Anwendungen | Einordnung und Risiken bearbeiten, exportieren, Risikokatalog, Chat |
| Auditor | Metadaten aller Anwendungen, ohne Ablageorte, SBOM und technische Kapitel | als geprüft kennzeichnen |
| just another dude | Name, Herkunft, Version, Anwendungsbereich, Ziel | nur lesen |

Wer sich zum ersten Mal anmeldet, ist „just another dude“. Der Server prüft jede Anfrage (`app/access.py`), die Oberfläche blendet nur aus. Neue Ansichten sind gesperrt, bis ein Admin sie freigibt. Die Rechte an neuen Feldern wählt der Admin beim Anlegen. Drucken über den Browser lässt sich technisch nicht verhindern. Mit `LOCAL_USER` erscheint oben „Ansicht als“, um Rollen auszuprobieren.

## Change log and versions

Every change to every record becomes a new version: who, when, role, source (human, AI, import, interface, automatic sync, update), old and new value. This covers all tables of the application, including files, SBOMs, roles, prompts, the data model and deletions. New tables are covered automatically, the few exceptions and their reasons are listed in `EXEMPT` in `app/trail.py`.

- **Separate log database:** the log lives in `kims-log.db`, by default next to `kims.db`, or in the folder given by `LOG_DIR`. Both files are written in one transaction. If the log cannot be written, the change is not saved either.
- **Tamper-evident:** the log can only be appended to. Every entry holds the SHA-256 checksum of the previous one, and the latest checksum is also stored in `kims.db` and written to the container log. Administration shows whether the chain is intact. On start, KIMS compares all records with the log and records anything that was changed directly in the database. Someone with full access to both files, the container log and all backups could still rebuild the chain, so keep an export or the container log elsewhere.
- **Restoring:** administrators can restore the last 10 versions of each record, the number can be changed under administration. A restored version is saved as a new version. Restoring something deleted also brings back everything that was deleted with it.
- **Export:** Excel with one row per changed value, or raw JSON lines that let you recompute the chain outside KIMS.
- **Backup:** always back up `kims.db` and `kims-log.db` together while KIMS is stopped, or with a snapshot of the whole volume. If only one file is restored, KIMS keeps running and records the gap.
- **Secrets:** values of fields named like a key, password or token are never written to the log.
- **Personal data:** names and earlier texts stay in the log even after a record is deleted. A complete log and a duty to erase personal data can conflict. Clarify retention with your data protection officer before productive use.

## Testergebnisse aus der Evaluation

Ein Programm wie MLflow oder eine CI-Pipeline meldet je Anwendung, wann eine Teststufe zuletzt lief und was herauskam:

```bash
curl -X PUT https://…/api/interface/evaluation/KI-002/tests \
  -H "Authorization: Bearer $EVALUATION_TOKEN" -H "Content-Type: application/json" \
  -d '{"tests": [{"test": "Integrationstest", "state": "bestanden", "date": "2026-12-30", "result": "Alle 42 Fälle liefen durch. Die Antwortzeit lag unter 2 Sekunden."}]}'
```

Statt der Nr. geht auch der Name. `test` ist eine Teststufe aus dem Datenmodell, `state` ist geplant, bestanden, nicht bestanden oder nicht relevant, `result` hat höchstens 600 Zeichen. Je Teststufe zählt das neueste Datum. Das Factsheet zeigt „über die Schnittstelle“ oder „von Hand“, der Verlauf hält jede Übergabe fest. Ändert sich der Stand eines Tests, wird ein geprüftes Factsheet wieder zum Entwurf.

`EVALUATION_TOKEN` (im Cluster im Secret `kims-f14-secrets`) braucht mindestens 32 Zeichen. Ohne ihn können nur angemeldete Personen mit dem Recht „Evaluation“ Ergebnisse übergeben.

## Vorgabenkatalog

| Variable | Helm-Wert | Bedeutung |
|---|---|---|
| `STANDARDS_UPDATE` | `standards.update` | `false` lädt nichts aus dem Internet |
| `STANDARDS_GSPP_URL`, `STANDARDS_LINKS_URL` | `standards.gsppUrl`, `.linksUrl` | Grundschutz++ und die Zuordnung zu ISO 27001 beim BSI, zum Beispiel ein interner Spiegel |

## Schwachstellenlisten

| Variable | Helm-Wert | Bedeutung |
|---|---|---|
| `VULN_UPDATE` | `vulnerabilities.update` | `false` lädt nichts aus dem Internet |
| `VULN_OSV_URL`, `VULN_NVD_URL`, `VULN_KEV_URL`, `VULN_CERT_URL` | `vulnerabilities.osvUrl`, `.nvdUrl`, `.kevUrl`, `.certUrl` | Adressen der Listen, zum Beispiel ein interner Spiegel |

Das erste Laden dauert einige Minuten und überträgt je nach SBOMs bis zu 2 GB, danach nur die Änderungen. Einmal im Monat werden alle Listen neu geladen. Der Datenordner braucht dafür kurz 1 GB frei. Hinter einem Proxy zählt `HTTPS_PROXY`.

## Sprachmodell

Alle Werte dieses Abschnitts außer `LLM_CA_FILE` und `EVALUATION_TOKEN` lassen sich auch in der Verwaltung unter „KI und Suche“ ändern. Die Umgebung gibt dann nur den Standard vor. Wer das Recht dafür hat, bestimmt, an welchen Server KIMS Inhalte aus dem Inventar schickt. Zum Start ist das nur Admin.

API-Schlüssel stehen nie in der Datenbank und nie in einer Antwort des Servers. Aus der Oberfläche landen sie in `ki_schluessel.json` im Datenordner, lesbar nur für das Konto der App. Ein Schlüssel gilt nur für die Adresse, für die er gesetzt wurde. Auch der aus der Umgebung geht nie an eine andere.

| Variable | Helm-Wert | Bedeutung |
|---|---|---|
| `LLM_BASE_URL` | `llm.baseUrl` | OpenAI-kompatibler Server, mit `/v1` am Ende. Leer: Die Knöpfe zum Erzeugen sind gesperrt, und der Chat arbeitet nach festen Regeln |
| `LLM_MODEL` | `llm.model` | Modellname, Vorgabe `gemma4` |
| `LLM_API_KEY` | Secret `kims-f14-secrets` | nur, wenn der Server einen Schlüssel verlangt |
| `EVALUATION_TOKEN` | Secret `kims-f14-secrets` | Schlüssel für die Testergebnisse der Evaluation, siehe unten |
| `LLM_TIMEOUT` | `llm.timeout` | Wartezeit in Sekunden. Gateways davor müssen genauso lange warten |
| `LLM_JSON_MODE` | `llm.jsonMode` | `false`, wenn der Server `response_format` nicht kennt |
| `LLM_CA_FILE` | `llm.caConfigMap` | Zertifikat der internen Zertifizierungsstelle, im Cluster eine ConfigMap mit `ca.crt`. Die Prüfung lässt sich nicht abschalten |

Hinweis auf den Prototyp oben auf jeder Seite: `PROTOTYPE_BANNER`, im Chart `prototypeBanner`. `false` schaltet ihn ab.

Secret anlegen: `kubectl create secret generic kims-f14-secrets -n kims-f14 --from-literal=LLM_API_KEY=…`

## Chat

Die Eingabe steht oben auf der Startseite, auch das Suchfeld der Liste nimmt Fragen an. Die Seite „Wissensgraph“ zeigt in der App den Ablauf, die Ontologie, den Graphen und die Abfragen. So entsteht die Antwort:

1. Das Sprachmodell übersetzt die Frage in eine Abfrage aus einem festen Katalog (`app/graph.py`). Es sieht dafür die Frage und die Namen der Felder, die die Person lesen darf. SQL schreibt es nie. Ohne Sprachmodell übernehmen das feste Regeln (`app/rules.py`), Schritt 3 entfällt dann.
2. KIMS führt die Abfrage mit den Rechten der Person aus. Tabelle, Zahlen und Quellen stehen damit fest.
3. Das Sprachmodell formuliert daraus einen Text. Fehlt zu einem Satz der Beleg oder steht eine Zahl darin, die im Beleg nicht vorkommt, zeigt KIMS nur die Tabelle. Ob ein Satz den Beleg richtig wiedergibt, prüft KIMS nicht.

Gespräche werden nicht gespeichert. Das Protokoll der Fragen (`app/chatlog.py`) hält Person, Zeitpunkt, Art der Abfrage, Modell und Stand der Einstellungen fest. Den Wortlaut speichert es nur, wenn ein Admin das einschaltet. Einträge verfallen nach 90 Tagen, die Frist ist einstellbar. Es ist nicht Teil des Änderungsprotokolls, sonst ließe es sich nicht löschen. Das Recht „Fragen an den Chat stellen“ haben am Anfang Admin und Risk Manager. Der Katalog kennt: Auswirkung, Zählen und Filtern (auch eigene Felder), Steckbrief, Risiken, Maßnahmen, Sicherheitslücken, gemeinsame Ursachen, fehlende Angaben und Textsuche.

Die Grenzwerte stehen mit Standard, Bereich und Erklärung in `app/settings.py`, die Prompts in `app/chatprompts.py`. Fest ist nur die Prüfung der Belege.

KIMS baut den Graphen für jede Frage im Speicher neu auf, aus Daten, die schon auf die Rechte der Person gekürzt sind. Bei einigen Tausend Anwendungen wird das zu langsam und braucht einen Graphen, der im Speicher bleibt.

Die Textsuche sucht nach Wörtern. Mit `EMBED_BASE_URL` (OpenAI-kompatibel, `/embeddings`) sucht sie auch nach der Bedeutung, mit `RERANK_BASE_URL` (`/rerank` wie bei vLLM) sortiert ein weiteres Modell die Treffer. Im Cluster stehen beide unter `search` in den Values, Schlüssel als `EMBED_API_KEY` und `RERANK_API_KEY` im Secret.

## In den Cluster bringen

1. Auf Docker Hub das Repository `kims-f14` als **privat** anlegen.
2. In GitHub unter Settings > Secrets and variables > Actions das Secret `DOCKERHUB_TOKEN` und die Variable `PUBLISH_IMAGE` = `true` anlegen. Ab dem nächsten Push auf `main` baut der Workflow das Image und trägt den Tag in `charts/kims-f14/values-prod.yaml` ein.
3. Zugang zum privaten Image im Cluster anlegen und in `values-prod.yaml` `imagePullSecrets: [{name: dockerhub}]` eintragen:
   `kubectl create secret docker-registry dockerhub -n kims-f14 --docker-username=… --docker-password=…`
4. In Argo CD das private GitHub-Repository mit einem Lesezugang hinterlegen und die Anwendung wie in `argocd/application.yaml` anlegen.
5. Die HTTPRoute der Plattform auf den Service `kims-f14` (Port 80) zeigen lassen.

Es läuft genau ein Pod, weil die Daten in einer SQLite-Datei auf dem PVC liegen. Für das PVC ist eine Datensicherung nötig.

## Geplante Schnittstellen

Noch nicht gebaut, voraussichtlich kommen diese Systeme dazu:

1. **Evaluierung der KI-Systeme mit [MLflow](https://mlflow.org).** KIMS verlinkt je KI-System auf die Evaluierung in MLflow und zeigt die wichtigsten Ergebnisse. Berührt die Kapitel E (Evaluation) und Z (Performance).
2. **Evaluierung und Speicherung der Trainings-, Validierungs- und Testdaten.** Vom ersten System getrennt, Werkzeug noch offen. Von dort kommen später die Metadaten der Datensätze, mit den 18 Attributen des Datenprofils. Die Daten selbst liegen voraussichtlich auf einem S3-Speicher, KIMS speichert nur den Verweis (`s3://bucket/pfad`) und nimmt keine Zugangsdaten an. Bis dahin wird das Datenprofil in KIMS von Hand gepflegt. Berührt die Datensätze und die Kapitel B1 und B2.
3. **Risikoanalyse der SBOMs mit [OWASP Dependency-Track](https://dependencytrack.org/).** Dependency-Track prüft die Pakete laufend auf Schwachstellen, KIMS zeigt das Ergebnis je Paket und KI-Anwendung. Dependency-Track liest CycloneDX, spotter-ARC legt seine SBOMs bisher als SPDX ab. KIMS speichert nur Art, Name, Version und Lizenz, die vollständige SBOM geht deshalb direkt aus dem jeweiligen Repository an Dependency-Track.

Andere Systeme können sich auf die Kennungen verlassen: `id` von KI-Anwendung und Datensatz ändert sich nie und wird nicht neu vergeben, `KI-001` und `DS-001` ebenso. Für die Version gibt es bei beiden ein eigenes Feld. Offen sind Anmeldung zwischen den Systemen und Richtung des Austauschs, heute verlangt jede Schnittstelle eine Anmeldung im Portal.

## Entwickeln

```bash
pip install -r app/requirements-dev.txt
python -m pytest -q
tools/sbom.sh              # nach Änderungen an app/requirements.txt
```

Das Hintergrundmuster zeichnet `tools/sakura.py`, den Wind steuert `app/static/css/wind.css`. Zeiträume und Formen der Jahreszeiten stehen in `SEASONS` in `app/static/js/seasons.js`. Fallen, Liegenbleiben und Wegwischen steuert `app/static/js/weather.js`.

Bei jeder Änderung `app/VERSION` hochzählen und `app/RELEASE_NOTES.md` ergänzen. Das Aussehen steht in `app/static/css/theme.css`, die festen Felder in `app/schema.py`. Weitere Felder legt ein Admin unter „Verwaltung“, „Datenmodell“ an (`app/model.py`), Formular, Übersicht, Rechte und Exporte folgen daraus.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
