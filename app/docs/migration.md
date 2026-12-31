# Migration guide

How to get all data out of KIMS, how the transfer format is built, and how to map it to another application with the mapping sheet.

> **Status.** This guide describes format version 1, available since KIMS 0.19.0.

## 1. The process at a glance

1. **Decide the scope.** Everything, or single AI applications? Data catalogue only, or documents and images as well?
2. **Freeze.** Agree on a time after which nobody edits KIMS until the import is verified.
3. **Export** the data (section 2).
4. **Map** each KIMS field to a target field in the mapping sheet (section 4).
5. **Transform and import** a small sample first, for example one application, then everything.
6. **Verify** counts, checksums and samples (section 6).
7. **Switch over.** Keep the export and a backup of KIMS until the new application has been accepted.

## 2. Getting data out today

### Downloads in the interface

The interface is in German and English, the button labels are quoted in German. All downloads except the marketing material need the right "Exportieren". Every role gets only the fields it may read, so **use an admin account that also has this right for a complete export**.

| Content | Where | Format |
|---|---|---|
| **Everything**, or everything about one application | Verwaltung, "Gesamtexport" | ZIP, see section 3 |
| Data catalogue: attributes, entries, data sets | Datenkatalog, "YAML exportieren" | YAML |
| Data catalogue as data contracts, one per application | Datenkatalog, "Datenverträge (ODCS)" | ZIP with YAML |
| Change log | Verwaltung, "Änderungsprotokoll" | XLSX, JSON lines |
| Roles and rights | Verwaltung, "Rollen und Rechte" | PDF |
| All AI applications with data sets, risks and measures | List of applications, "Excel exportieren" | XLSX |
| Data catalogue for reading | Datenkatalog, "Excel exportieren" | XLSX |
| Requirements (Grundschutz++, ISO/IEC 27001) for one scope | Vorgaben, "Excel exportieren" | XLSX |
| Vulnerabilities, as filtered | Vulnerability view, "Als Excel-Tabelle" | XLSX |
| Packages from the SBOMs | Package graph, "Graph als Excel-Tabelle" | XLSX |
| One application with its documentation | Application, "Als Markdown exportieren" | Markdown |
| One application as an extract | Application, "Als PDF herunterladen" | PDF |
| Slide, images and files | Application, tab "Marketing Material" | ODP, PDF, original files |

For a migration, use the full export or the YAML file. The Excel, Markdown and PDF downloads are made for reading and contain labels instead of stored values.

The full export contains data that other roles may not read, so only administrators can download it, and only if their role has the right "Exportieren". Every one of the first three exports is recorded in the change log with person, scope and checksum.

### If KIMS no longer starts

All data is in two ordinary SQLite files in the data folder (`DATA_DIR`): `kims.db` with the records and uploaded files, and `kims-log.db` with the change log (in `LOG_DIR` if set). Copy both while KIMS is stopped. Start the same or a newer version of KIMS on the copy and export from there. Table names are internal and can change with any version, so do not build an import on them.

## 3. The transfer format (version 1)

The full export is a ZIP file with open formats only.

```text
README.txt                short explanation
manifest.yaml             what is in the package, with counts and checksums
catalog.yaml              the data model: applications, objects, attributes, relations
odcs/<application>.odcs.yaml   the same data models as data contracts
data/<object>.yaml        the records, one file per object, for example data/system.yaml
files/<object>/<id>/...   original files: images, documents and SBOMs
log/changes.jsonl         the change log, one line per entry
log/files/<checksum>      earlier versions of files
```

The export for one application contains only records that belong to it, and catalogue entries it uses. Records that apply to all applications, such as roles, people and the risk catalogue, are missing there.

### Rules

| Topic | Rule |
|---|---|
| Encoding | UTF-8 |
| Times | ISO 8601 in UTC, for example `2026-12-31T13:00:00+00:00` |
| Dates | `YYYY-MM-DD` |
| Empty values | `""` for text, `[]` for lists. The field is present but nobody has filled it in |
| Choices | The stored value, for example `w1`. The label is in `catalog.yaml` under `options` |
| Multiple choice | A list of stored values, for example `[w1, w3]`. In the database it is text, `w1,w3` |
| References | Always the `id` of the other record, never its name |
| Attribute IDs | `F-001` and so on. They stay the same when an attribute is renamed and are never reused. Fields you added yourself start at `F-500` |
| Versions | Chapters are exported with all their versions |
| Secrets | Passwords, keys and tokens are never exported |

### manifest.yaml

```yaml
format: kims-export
format_version: 1
app_version: "x.y.z"
exported_at: "2026-12-31T13:00:00+00:00"
scope:
  type: all                     # or: system, with id, number and name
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
gaps:                           # what could not be exported, and why
  - object: sbom
    record: 41aa
    reason: Original file was not kept …
left_out:                       # tables that are not part of the export, and why
  embeddings: can be recomputed
```

### catalog.yaml

```yaml
applications:
  - name: KIMS-F14
    source_revision: ""         # code version the model was read from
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
            kind: fachlich      # fachlich = business, technisch = technical
            chosen: false       # true if a person set the kind by hand
            pii: false          # suggestion, not verified
            filled: Eingabe im Factsheet
            used: []
relations:
  - {from: choice, to: system, label: ordnet ein, from_count: 0..1, to_count: n}
```

`filled` and `used` are the lineage: where a value comes from and where it is used. KIMS knows this only for its own attributes. Labels, meanings and notes are in German. Once KIMS is bilingual, English versions follow in fields ending in `_en`.

### data/&lt;object&gt;.yaml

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

The field names are the values of `key` in the catalogue. Technical fields such as `id`, `system_id` and `revision` come in addition. Objects without an entry in the catalogue, such as `members`, are internal tables and keep their internal name. IDs are shortened in these examples.

Freely written texts are stored in the language in which a person wrote them. Their other version is in `data/translation.yaml`, with `source` (`de` or `en`), `de`, `en`, `model`, `prompt_version`, `user` and `at`. To find the translation of a text, look for the record whose `de` or `en` has the same wording as the field.

### odcs/&lt;application&gt;.odcs.yaml

One data contract per application, following the [Open Data Contract Standard](https://bitol-io.github.io/open-data-contract-standard/) 3.1.0. KIMS details without a place in the standard, such as the attribute ID and the lineage, are in `customProperties`.

- **DataHub** can [read such files](https://docs.datahub.com/docs/generated/ingestion/sources/odcs) from a folder. The connector is marked as alpha.
- **OpenMetadata** can [import a contract](https://docs.open-metadata.org/v2.1.x/how-to-guides/data-contracts/odcs), but only for a table that already exists there, one object at a time, and without `customProperties`.

We checked the files against the official schema, not with a running DataHub or OpenMetadata.

## 4. Filling in the mapping sheet

The template is [kims-datenkatalog-mapping-vorlage.ods](kims-datenkatalog-mapping-vorlage.ods). It opens in LibreOffice and other programs that read ODS. Column headings are in German and English, the content comes from KIMS and is in German. The blue columns are filled in, **you complete the yellow ones**.

| Sheet | Question it answers |
|---|---|
| 1 Katalogaufbau | How does the target represent applications, objects, attributes and lineage? |
| 2 Katalogeinträge | Where do the fields of catalogue entries and data set profiles go? |
| 3 KIMS-Attribute | Where do all other KIMS fields go, such as factsheet, risks and measures? |
| 4 App-Attribute | Do single attributes of the other applications need special treatment? |
| 5 Dateien und Texte | Where do images, documents, SBOMs and long texts go? |
| 6 Werte | Which target value replaces each choice? |

To transfer **only the data catalogue**, start with sheets 1, 2 and 6. If the target creates attributes from the catalogue file, sheets 3 and 4 are needed only for exceptions. To transfer **the records of KIMS**, sheet 3 is needed too.

For each row, enter target object and target field, then choose a rule and a state:

| Rule in the sheet | Meaning |
|---|---|
| 1:1 | Copy the value unchanged |
| Typ umwandeln | Convert the type, for example the date format |
| Werte zuordnen | Replace the value using sheet 6 |
| Zusammenführen | Merge several KIMS fields into one target field |
| Aufteilen | Split one KIMS field into several target fields. Use an empty row at the end for each additional one |
| Verweis auflösen | Replace the KIMS id with the id in the target |
| Fester Wert | Always use the default value |
| Als Zusatzfeld | The target has no suitable field, so create a custom one |
| Nicht übertragen | Do not transfer. Set the state to "entfällt" and note the reason |

The states are offen (open), in Klärung (in clarification), zugeordnet (mapped), geprüft (verified) and entfällt (not applicable). The first sheet counts them. A target field turns red if a row is marked as mapped or verified but has no target.

The template contains the fields delivered with KIMS 0.19.0. Compare it with your own export: add fields with IDs from `F-500`, and your own choices such as departments, in the empty rows at the end of each sheet.

## 5. Worked example

We transfer the application docsi-F14 to an invented target called "Example Catalogue". It has an object `DataProduct` with the required fields `displayName`, `description`, `riskClass` and `containsPersonalData` (`yes`, `no` or `unknown`).

**Source**, from `data/system.yaml` (texts shortened):

```yaml
- id: 3f2c
  name: docsi-F14
  version: "0.27.1"
  domain: Die Anwendung ist für die Dokumentation von Software bestimmt.
  goal: Ziel ist, Dokumentation gemeinsam zu schreiben.
  risk: begrenzt
  pii: ""
```

**Mapping**, sheet 3:

| ID | Key | Target object | Target field | Rule | Transformation | Default |
|---|---|---|---|---|---|---|
| | id | DataProduct | externalId | 1:1 | prefix `kims:` | |
| F-002 | name | DataProduct | displayName | 1:1 | | |
| F-015 | version | DataProduct | custom.version | Als Zusatzfeld | | |
| F-025 | domain | DataProduct | description | Zusammenführen | first paragraph | |
| F-026 | goal | DataProduct | description | Zusammenführen | second paragraph | |
| F-023 | risk | DataProduct | riskClass | Werte zuordnen | | |
| F-007 | pii | DataProduct | containsPersonalData | Werte zuordnen | | unknown |

The first row has no F number, because `id` is the internal identifier of the record. Add it in an empty row.

**Values**, sheet 6:

| ID | Stored value | Target value |
|---|---|---|
| F-023 | verboten | prohibited |
| F-023 | hoch | high |
| F-023 | begrenzt | limited |
| F-023 | minimal | minimal |
| F-007 | ja | yes |
| F-007 | nein | no |

**Result** in the target:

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

Two points to note. `pii` was empty, which means nobody has answered the question. It becomes `unknown`, not `no`. And the KIMS id is kept in `externalId`, so that references can be resolved and a second import updates records instead of duplicating them.

**Import order:** choices, then applications, then data sets and catalogue entries, then risks, measures and documents, and references last.

## 6. Checks after the transfer

- [ ] **Checksums:** every file in `files/` matches its `sha256` in the manifest.
- [ ] **Counts:** the number of records per object in the target equals the number in the manifest, minus those deliberately left out.
- [ ] **Required fields:** none is empty in the target.
- [ ] **Choices:** no stored value such as `w1` appears in the target, and every value occurs as often as in the source.
- [ ] **References:** each one points to an existing record.
- [ ] **Empty values:** "open" in KIMS did not become "no" or "0".
- [ ] **Texts:** the longest texts are complete, and umlauts and line breaks are correct. A documentation chapter can have up to 100,000 characters.
- [ ] **Files:** open at least one per file type.
- [ ] **Sample:** a person who knows the content compares three applications field by field.
- [ ] **Rights:** nobody sees more in the target than in KIMS.
- [ ] **Second run:** importing the same package again creates no duplicates.

On Linux, `sha256sum <file>` prints a checksum, on Windows `certutil -hashfile <file> SHA256`.

## 7. Limits

- **The data itself is not in KIMS.** For data sets and catalogue entries, KIMS stores only descriptions and the storage location. The data has to be moved separately.
- **SBOM files:** KIMS keeps the uploaded file since 0.19.0. For older SBOMs and those delivered with KIMS, only the package list is available. They are listed under `gaps`, get the originals from the build or the repository.
- **Roles and rights** are described in the data model but rarely fit another application. Set them up again in the target.
- **Personal data:** the export contains names of people, for example in the history. The PII column is a suggestion and has not been verified. Clarify before exporting whether these names may be transferred.
- **AI-generated texts** are marked as such in KIMS. Keep this mark in the target, otherwise unverified drafts look verified.
- **Vulnerabilities and requirements** from public sources (OSV.dev, NVD, CISA, BSI) are better loaded again in the target. Only your own assessments need to be transferred. Mind the CC BY-SA 4.0 licence for Grundschutz++.
- **Importing:** KIMS cannot read a package back in. The format would allow it, because it keeps IDs, references and versions. To move KIMS itself, copy the data folder.
- **Chat history and search index** are not exported, `left_out` gives the reasons.
