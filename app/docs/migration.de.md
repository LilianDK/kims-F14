# Migrationshandbuch

Wie Du alle Daten aus KIMS herausbekommst, wie das Übergabeformat aufgebaut ist und wie Du es mit dem Mapping-Sheet auf eine andere Anwendung abbildest.

> **Stand.** Dieses Handbuch beschreibt die Formatversion 1, enthalten seit KIMS 0.19.0.

## 1. Der Ablauf im Überblick

1. **Umfang festlegen.** Alles oder nur einzelne KI-Anwendungen? Nur den Datenkatalog oder auch Dokumente und Bilder?
2. **Einfrieren.** Einen Zeitpunkt vereinbaren, ab dem niemand mehr in KIMS ändert, bis der Import geprüft ist.
3. **Exportieren** (Abschnitt 2).
4. **Zuordnen:** im Mapping-Sheet zu jedem Feld aus KIMS ein Zielfeld eintragen (Abschnitt 4).
5. **Umwandeln und einspielen,** zuerst eine kleine Probe, zum Beispiel eine Anwendung, dann alles.
6. **Prüfen:** Anzahlen, Prüfsummen und Stichproben (Abschnitt 6).
7. **Umstellen.** Export und Sicherung von KIMS aufheben, bis die neue Anwendung abgenommen ist.

## 2. Daten heute herausholen

### Downloads in der Oberfläche

Bis auf das Marketing Material brauchen alle Downloads das Recht „Exportieren“. Jede Rolle bekommt nur die Felder, die sie lesen darf. **Für einen vollständigen Export brauchst Du deshalb ein Admin-Konto, das auch dieses Recht hat.**

| Inhalt | Wo | Format |
|---|---|---|
| **Alles**, oder alles zu einer Anwendung | Verwaltung, „Gesamtexport“ | ZIP, siehe Abschnitt 3 |
| Datenkatalog: Attribute, Einträge, Datensätze | Datenkatalog, „YAML exportieren“ | YAML |
| Datenkatalog als Datenverträge, einer je Anwendung | Datenkatalog, „Datenverträge (ODCS)“ | ZIP mit YAML |
| Änderungsprotokoll | Verwaltung, „Änderungsprotokoll“ | XLSX, JSON-Zeilen |
| Rollen und Rechte | Verwaltung, „Rollen und Rechte“ | PDF |
| Alle KI-Anwendungen mit Datensätzen, Risiken und Maßnahmen | Liste der Anwendungen, „Excel exportieren“ | XLSX |
| Datenkatalog zum Lesen | Datenkatalog, „Excel exportieren“ | XLSX |
| Vorgaben (Grundschutz++, ISO/IEC 27001) für einen Geltungsbereich | Vorgaben, „Excel exportieren“ | XLSX |
| Sicherheitslücken, wie gefiltert | Ansicht der Sicherheitslücken, „Als Excel-Tabelle“ | XLSX |
| Pakete aus den SBOMs | Paketgraph, „Graph als Excel-Tabelle“ | XLSX |
| Eine Anwendung mit ihrer Dokumentation | Anwendung, „Als Markdown exportieren“ | Markdown |
| Eine Anwendung als Auszug | Anwendung, „Als PDF herunterladen“ | PDF |
| Folie, Bilder und Dateien | Anwendung, Reiter „Marketing Material“ | ODP, PDF, Originaldateien |

Nimm für eine Migration den Gesamtexport oder die YAML-Datei. Excel, Markdown und PDF sind zum Lesen gemacht und enthalten Bezeichnungen statt der gespeicherten Werte.

Der Gesamtexport enthält auch, was andere Rollen nicht lesen dürfen. Deshalb können ihn nur Admins herunterladen, und nur, wenn ihre Rolle das Recht „Exportieren“ hat. Jeder der ersten drei Exporte steht mit Person, Umfang und Prüfsumme im Änderungsprotokoll.

### Wenn KIMS nicht mehr startet

Alle Daten liegen in zwei gewöhnlichen SQLite-Dateien im Datenordner (`DATA_DIR`): `kims.db` mit den Datensätzen und hochgeladenen Dateien und `kims-log.db` mit dem Änderungsprotokoll (in `LOG_DIR`, falls gesetzt). Kopiere beide, während KIMS gestoppt ist. Starte dieselbe oder eine neuere Version von KIMS mit der Kopie und exportiere von dort. Die Tabellennamen sind intern und können sich mit jeder Version ändern, baue deshalb keinen Import darauf auf.

## 3. Das Übergabeformat (Version 1)

Der Gesamtexport ist eine ZIP-Datei nur mit offenen Formaten.

```text
README.txt                kurze Erklärung (englisch)
manifest.yaml             was im Paket steckt, mit Anzahlen und Prüfsummen
catalog.yaml              das Datenmodell: Anwendungen, Objekte, Attribute, Beziehungen
odcs/<Anwendung>.odcs.yaml     dieselben Datenmodelle als Datenverträge
data/<Objekt>.yaml        die Datensätze, eine Datei je Objekt, zum Beispiel data/system.yaml
files/<Objekt>/<id>/...   Originaldateien: Bilder, Dokumente und SBOMs
log/changes.jsonl         das Änderungsprotokoll, eine Zeile je Eintrag
log/files/<Prüfsumme>     frühere Fassungen von Dateien
```

Der Export für eine Anwendung enthält nur Datensätze, die zu ihr gehören, und Katalogeinträge, die sie nutzt. Was für alle Anwendungen gilt, etwa Rollen, Personen und der Risikokatalog, fehlt dort.

### Regeln

| Thema | Regel |
|---|---|
| Zeichensatz | UTF-8 |
| Zeitpunkte | ISO 8601 in UTC, zum Beispiel `2026-12-31T13:00:00+00:00` |
| Datum | `JJJJ-MM-TT` |
| Leere Werte | `""` bei Text, `[]` bei Listen. Das Feld ist da, aber niemand hat es ausgefüllt |
| Auswahl | Der gespeicherte Wert, zum Beispiel `w1`. Die Bezeichnung steht in `catalog.yaml` unter `options` |
| Mehrfachauswahl | Eine Liste gespeicherter Werte, zum Beispiel `[w1, w3]`. In der Datenbank ist es Text, `w1,w3` |
| Verweise | Immer die `id` des anderen Datensatzes, nie sein Name |
| Attribut-IDs | `F-001` und so weiter. Sie bleiben beim Umbenennen gleich und werden nie neu vergeben. Eigene Felder beginnen bei `F-500` |
| Versionen | Kapitel kommen mit allen ihren Versionen |
| Geheimnisse | Passwörter, Schlüssel und Token werden nie exportiert |

### manifest.yaml

```yaml
format: kims-export
format_version: 1
app_version: "x.y.z"
exported_at: "2026-12-31T13:00:00+00:00"
scope:
  type: all                     # oder: system, mit id, number und name
objects:
  system: 12
  dataset: 0
files:
  - path: files/material/7c1e/overview.png
    sha256: "…"
    size: 165645
    media_type: image/png
    object: material
    record: 7c1e
gaps:                           # was nicht exportiert werden konnte, und warum
  - object: sbom
    record: 41aa
    reason: Original file was not kept …
left_out:                       # Tabellen, die nicht zum Export gehören, und warum
  embeddings: can be recomputed
```

### catalog.yaml

```yaml
applications:
  - name: KIMS-F14
    source_revision: ""         # Codestand, aus dem das Datenmodell gelesen wurde
    objects:
      - id: system
        title: KI-Anwendung
        text: Factsheet einer KI-Anwendung …
        attributes:
          - id: F-002
            key: name
            label: Name der KI-Anwendung
            type: Text
            meaning: Name, unter dem die Anwendung geführt wird.
            note: Pflicht. Nr. 1 im OSF-Wiki
            kind: fachlich
            chosen: false       # true, wenn ein Mensch die Einordnung gesetzt hat
            pii: false          # Vorschlag, nicht geprüft
            filled: Eingabe im Factsheet
            used: []
relations:
  - {from: choice, to: system, label: ordnet ein, from_count: 0..1, to_count: n}
```

`filled` und `used` sind die Lineage: woher ein Wert kommt und wo er weiterverwendet wird. Das weiß KIMS nur für die eigenen Attribute. Bezeichnungen, Bedeutungen und Angaben sind deutsch. Sobald KIMS zweisprachig ist, kommen englische Fassungen in Feldern mit der Endung `_en` dazu.

### data/&lt;Objekt&gt;.yaml

```yaml
object: system
records:
  - number: KI-001
    id: 3f2c
    name: docsi-F14
    version: "0.27.1"
    risk: begrenzt
    pii: ""
```

Die Feldnamen sind die Werte von `key` im Katalog. Dazu kommen technische Felder wie `id`, `system_id` und `revision`. Objekte ohne Eintrag im Katalog, etwa `members`, sind interne Tabellen und behalten ihren internen Namen. Die ids sind in den Beispielen gekürzt.

Frei geschriebene Texte stehen in der Sprache da, in der sie ein Mensch geschrieben hat. Ihre andere Fassung steht in `data/translation.yaml`, mit `source` (`de` oder `en`), `de`, `en`, `model`, `prompt_version`, `user` und `at`. Die Übersetzung zu einem Text ist der Datensatz, dessen `de` oder `en` denselben Wortlaut hat wie das Feld.

### odcs/&lt;Anwendung&gt;.odcs.yaml

Ein Datenvertrag je Anwendung nach dem [Open Data Contract Standard](https://bitol-io.github.io/open-data-contract-standard/) 3.1.0. Angaben, für die der Standard keinen Platz hat, zum Beispiel Attribut-ID und Lineage, stehen in `customProperties`.

- **DataHub** kann [solche Dateien](https://docs.datahub.com/docs/generated/ingestion/sources/odcs) aus einem Ordner lesen. Der Konnektor trägt dort noch den Stand Alpha.
- **OpenMetadata** kann [einen Vertrag importieren](https://docs.open-metadata.org/v2.1.x/how-to-guides/data-contracts/odcs), aber nur zu einer Tabelle, die es dort schon gibt, je Import ein Objekt und ohne `customProperties`.

Geprüft sind die Dateien gegen das offizielle Schema, nicht mit einem laufenden DataHub oder OpenMetadata.

## 4. Das Mapping-Sheet ausfüllen

Die Vorlage ist [kims-datenkatalog-mapping-vorlage.ods](kims-datenkatalog-mapping-vorlage.ods). Sie öffnet sich in LibreOffice und anderen Programmen, die ODS lesen. Die blauen Spalten sind ausgefüllt, **die gelben füllst Du aus**.

| Blatt | Frage, die es klärt |
|---|---|
| 1 Katalogaufbau | Wie bildet das Ziel Anwendungen, Objekte, Attribute und Lineage ab? |
| 2 Katalogeinträge | Wohin kommen die Felder der Einträge und der Datenprofile? |
| 3 KIMS-Attribute | Wohin kommen alle übrigen Felder von KIMS, zum Beispiel Factsheet, Risiken und Maßnahmen? |
| 4 App-Attribute | Brauchen einzelne Attribute der anderen Anwendungen eine Sonderbehandlung? |
| 5 Dateien und Texte | Wohin kommen Bilder, Dokumente, SBOMs und lange Texte? |
| 6 Werte | Welcher Zielwert ersetzt welchen Auswahlwert? |

Willst Du **nur den Datenkatalog** übertragen, beginne mit den Blättern 1, 2 und 6. Legt das Ziel die Attribute aus der Katalogdatei selbst an, brauchst Du die Blätter 3 und 4 nur für Ausnahmen. Sollen auch **die Inhalte von KIMS** mit, ist Blatt 3 ebenfalls nötig.

Trag je Zeile Zielobjekt und Zielfeld ein und wähle dann Regel und Status:

| Regel | Bedeutung |
|---|---|
| 1:1 | Wert unverändert übernehmen |
| Typ umwandeln | Anderes Format, zum Beispiel beim Datum |
| Werte zuordnen | Wert nach Blatt 6 ersetzen |
| Zusammenführen | Mehrere KIMS-Felder in ein Zielfeld |
| Aufteilen | Ein KIMS-Feld in mehrere Zielfelder. Für jedes weitere eine leere Zeile am Ende nutzen |
| Verweis auflösen | id aus KIMS durch die id im Ziel ersetzen |
| Fester Wert | Immer der Standardwert |
| Als Zusatzfeld | Im Ziel gibt es kein passendes Feld, dort ein eigenes anlegen |
| Nicht übertragen | Bleibt in KIMS. Status auf „entfällt“ setzen und den Grund notieren |

Der Status ist offen, in Klärung, zugeordnet, geprüft oder entfällt. Das erste Blatt zählt mit. Ein Zielfeld wird rot, wenn die Zeile als zugeordnet oder geprüft gilt, aber kein Ziel hat.

Die Vorlage enthält die Felder, die mit KIMS 0.19.0 ausgeliefert werden. Vergleiche sie mit Deinem eigenen Export: Felder mit IDs ab `F-500` und eigene Auswahlwerte, zum Beispiel Abteilungen, trägst Du in die leeren Zeilen am Ende jedes Blatts ein.

## 5. Durchgerechnetes Beispiel

Wir übertragen die Anwendung docsi-F14 in ein erfundenes Ziel namens „Example Catalogue“. Es hat ein Objekt `DataProduct` mit den Pflichtfeldern `displayName`, `description`, `riskClass` und `containsPersonalData` (`yes`, `no` oder `unknown`).

**Quelle** aus `data/system.yaml` (Texte gekürzt):

```yaml
- id: 3f2c
  name: docsi-F14
  version: "0.27.1"
  domain: Die Anwendung ist für die Dokumentation von Software bestimmt.
  goal: Ziel ist, Dokumentation gemeinsam zu schreiben.
  risk: begrenzt
  pii: ""
```

**Zuordnung**, Blatt 3:

| ID | Schlüssel | Zielobjekt | Zielfeld | Regel | Umwandlung | Standardwert |
|---|---|---|---|---|---|---|
| | id | DataProduct | externalId | 1:1 | `kims:` davorsetzen | |
| F-002 | name | DataProduct | displayName | 1:1 | | |
| F-015 | version | DataProduct | custom.version | Als Zusatzfeld | | |
| F-025 | domain | DataProduct | description | Zusammenführen | erster Absatz | |
| F-026 | goal | DataProduct | description | Zusammenführen | zweiter Absatz | |
| F-023 | risk | DataProduct | riskClass | Werte zuordnen | | |
| F-007 | pii | DataProduct | containsPersonalData | Werte zuordnen | | unknown |

Die erste Zeile hat keine F-Nummer, weil `id` die interne Kennung des Datensatzes ist. Ergänze sie in einer leeren Zeile.

**Werte**, Blatt 6:

| ID | Gespeicherter Wert | Zielwert |
|---|---|---|
| F-023 | verboten | prohibited |
| F-023 | hoch | high |
| F-023 | begrenzt | limited |
| F-023 | minimal | minimal |
| F-007 | ja | yes |
| F-007 | nein | no |

**Ergebnis** im Ziel:

```yaml
DataProduct:
  externalId: kims:3f2c
  displayName: docsi-F14
  description: |-
    Die Anwendung ist für die Dokumentation von Software bestimmt.

    Ziel ist, Dokumentation gemeinsam zu schreiben.
  riskClass: limited
  containsPersonalData: unknown
  custom:
    version: "0.27.1"
```

Zwei Dinge sind dabei wichtig. `pii` war leer, das heißt, niemand hat die Frage beantwortet. Daraus wird `unknown` und nicht `no`. Und die id aus KIMS bleibt in `externalId` erhalten. So lassen sich Verweise auflösen, und ein zweiter Import aktualisiert Einträge, statt sie zu verdoppeln.

**Reihenfolge beim Einspielen:** Auswahlwerte, dann Anwendungen, dann Datensätze und Katalogeinträge, dann Risiken, Maßnahmen und Dokumente, zuletzt die Verweise.

## 6. Prüfen nach der Übertragung

- [ ] **Prüfsummen:** Jede Datei in `files/` passt zu ihrem `sha256` im Manifest.
- [ ] **Anzahlen:** Die Zahl der Datensätze je Objekt im Ziel ist so groß wie im Manifest, abzüglich dessen, was bewusst wegbleibt.
- [ ] **Pflichtfelder:** Im Ziel ist keines leer.
- [ ] **Auswahlwerte:** Im Ziel steht kein gespeicherter Wert wie `w1`, und jeder Wert kommt so oft vor wie in der Quelle.
- [ ] **Verweise:** Jeder zeigt auf einen vorhandenen Datensatz.
- [ ] **Leere Werte:** Aus „offen“ in KIMS ist nicht „nein“ oder „0“ geworden.
- [ ] **Texte:** Die längsten Texte sind vollständig, Umlaute und Zeilenumbrüche stimmen. Ein Kapitel der Dokumentation kann bis zu 100.000 Zeichen haben.
- [ ] **Dateien:** Je Dateiart mindestens eine öffnen.
- [ ] **Stichprobe:** Jemand, der die Inhalte kennt, vergleicht drei Anwendungen Feld für Feld.
- [ ] **Rechte:** Im Ziel sieht niemand mehr als in KIMS.
- [ ] **Zweiter Durchlauf:** Dasselbe Paket noch einmal einzuspielen erzeugt keine Dubletten.

Eine Prüfsumme zeigt unter Linux `sha256sum <Datei>`, unter Windows `certutil -hashfile <Datei> SHA256`.

## 7. Grenzen

- **Die Daten selbst sind nicht in KIMS.** Zu Datensätzen und Katalogeinträgen speichert KIMS nur Angaben und den Ablageort. Die Daten müssen getrennt umziehen.
- **SBOM-Dateien:** KIMS behält seit 0.19.0 die hochgeladene Datei. Von älteren und mitgelieferten SBOMs gibt es nur die Paketliste. Sie stehen unter `gaps`, hol die Originale aus dem Build oder dem Repository.
- **Rollen und Rechte** stehen im Datenmodell, passen aber selten zu einer anderen Anwendung. Leg sie im Ziel neu an.
- **Personenbezogene Daten:** Der Export enthält Namen von Personen, zum Beispiel im Verlauf. Die Spalte PII ist ein ungeprüfter Vorschlag. Klär vor dem Export, ob diese Namen übertragen werden dürfen.
- **KI-generierte Texte** sind in KIMS gekennzeichnet. Übernimm die Kennzeichnung, sonst sehen ungeprüfte Entwürfe geprüft aus.
- **Sicherheitslücken und Vorgaben** aus öffentlichen Quellen (OSV.dev, NVD, CISA, BSI) lädst Du im Ziel besser neu. Übertragen musst Du nur Eure eigenen Bewertungen. Für Grundschutz++ gilt die Lizenz CC BY-SA 4.0.
- **Import:** KIMS kann ein Paket nicht wieder einlesen. Das Format gäbe es her, weil ids, Verweise und Versionen erhalten bleiben. Um KIMS selbst umzuziehen, kopier den Datenordner.
- **Chatverlauf und Suchindex** werden nicht exportiert, die Gründe stehen unter `left_out`.
