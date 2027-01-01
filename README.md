# KIMS-F14

Inventory and documentation of AI applications for AI governance. The interface is in German and English, the button in the header switches. Names of buttons and pages are quoted in German.

- **List:** all AI applications, one line each, with the most important of the 12 fields of the "AI system factsheet" (data model from the OSF wiki, project jrxyn), with search, filters and Excel export. Empty fields appear as "offen" (open).
- **Statistics:** number of AI applications per risk level above the list. Unclassified ones count as open. You choose what is counted: all applications, AI systems under the EU AI Act, or AI systems under ISO/IEC 22989. Further ways are listed in `COUNTINGS` in `app/schema.py`.
- **docsi:** each application can hold the address of its book in docsi, and the list then shows the link. docsi always opens the project chosen last, so a link into another project only works after that project has been selected.
- **AI system or not:** both definitions are recorded separately, with reasons. The exclusion from scope under Article 2 of the AI Act is a field of its own (for example military, research, open-source licence). If an application is not an AI system under Article 3(1), or is excluded, it has no risk level. For ISO/IEC 22989 "yes" is preset and can be changed.
- **Data sets:** each data set has a data profile with 18 attributes (`PROFILE` in `app/datasets.py`), a version and a storage location. Every AI system needs at least one test data set. A validation and a training data set can belong to each test data set. KIMS stores descriptions and the location, not the data.
- **Data catalogue:** all data across all AI applications (`app/sources.py`), plus the objects and attributes of KIMS itself from the data model (`model.catalogue`). An entry can belong to any number of applications. Its fields come from the data model and can be extended under administration. Department and security class use the same values as the factsheet. `app/lineage.py` defines where an attribute comes from and whether it is a business or a technical one.
- **Requirements:** state per requirement of Grundschutz++ and ISO/IEC 27001:2022 (`app/standards.py`). Grundschutz++ comes from the [BSI](https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek), licence [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), and is loaded at run time, its text is not in this repository. For the ISO standard there are only numbers and our own descriptions.
- **SBOM and packages:** upload SBOMs per application as CycloneDX or SPDX. The packages page shows, as a graph or table, how many and which AI applications contain a component in which version, including shared models and base images. Application groups and departments are shown above, so you can see who is affected by a package.
- **Vulnerabilities:** once a day KIMS downloads the lists of [OSV.dev](https://google.github.io/osv.dev/data), the [NVD](https://nvd.nist.gov/vuln/data-feeds) and [CISA](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) and compares them with the SBOMs, together with the advisories of [CERT-Bund](https://wid.cert-bund.de) (`app/vulns.py`, `app/vulnfeeds.py`). It downloads whole lists, package names never leave KIMS. False positives can be marked as "not affected" with a reason, per package version and application. KIMS compares the version in the SBOM. Whether the affected part is actually used is not visible from that. It cannot check applications without an SBOM, runtimes without an exact version (such as `python:3.12`) and Wolfi packages, whose data is not freely usable. KIMS uses data from the NVD but is not endorsed or certified by the NVD.
- **AI system under the AI Act:** the result follows from the elements of Article 3(1), checked in the table in chapter A1. Six are mandatory, adaptiveness is not. Each element has its own prompt (`app/criteria.py`, `app/prompts.py`) and is sent to the language model separately. All six met means AI system, one not met means no AI system, otherwise the result is open.
  On request, an on-premises LLM drafts result and reason, using only the three purpose fields as input. Below each field it says "KI-generiert" (AI-generated), or "Human Control" once someone has changed or confirmed it. Administrators see and change the prompts under administration.
- **AI help for filling in (`app/assist.py`):** texts for the purpose fields from keywords, suggestions for the risk level and misuse. A suggestion only becomes part of the factsheet after "Übernehmen" (accept) and "Speichern" (save). The server determines whether it was changed.
- **Risks:** catalogue in three groups. "Macro Risks" are 21 risks in 6 categories based on the risk list in the OSF project jrxyn (`app/risks.py`), the German texts are our own, unverified proposal. "MITRE Risks" is still empty. "Additional Risks" are maintained under administration. Risks in use can only be retired, not deleted.
- **Risk matrix:** for each application you record which risks apply, with likelihood and impact (1 to 5), reason, causes and both values after the measures. The score is likelihood times impact. The thresholds 5, 10 and 15 for medium, high and very high are a proposal and can be changed under administration. The management report shows all applications in one matrix. This level is independent of the risk level under the AI Act.
- **Measures:** separate entries per application with a responsible person, due date and state (`app/measures.py`). A measure can act against several risks and fulfil requirements.
- **Chat:** questions about the inventory in plain language, answers with evidence, see below.
- **Management report:** trustworthiness assessment following [VDE SPEC 90012 V1.0](https://vde.com/resource/blob/2337818/a24b13db01773747e6b7bba4ce20ea60/vcio-based-description-of-systems-for-ai-trustworthiness-characterisationvde-spec-90012-v1-0--en--data.pdf) (VCIO model: 5 values, 15 criteria, 53 indicators), plus classification and need for action. It is always calculated live from the list. The assessment is entered on the page of the application. As long as indicators are missing, the report says "nicht bewertet" (not assessed). The short texts are our own wording, the specification defines what the levels require.
- **Documentation:** 13 chapters per application, every save creates a new version. Export as Markdown.
- **PDF extract:** factsheet, tests, elements of the definition, data sets, risk matrix and vulnerabilities of an application in one file (`app/pdf.py`), only with the export right. Font: DejaVu Sans, licence in `app/fonts/LICENSE.txt`.
- **Marketing material:** a slide with situation, complication and solution from the factsheet (`app/slide.py`), as ODP and PDF (`app/slidefile.py`), and a two-page A4 leaflet as ODT and PDF (`app/leaflet.py`), both in German and English whatever the interface language, plus images, files and links (`app/materials.py`). The images delivered with KIMS show invented sample data and are in `app/seed/marketing/`.
- **Data model:** administration shows all objects and relations as a picture and a table. Administrators add fields there and maintain choices such as department codes. Fields and values in use can only be retired, not deleted. Every field has a unique ID such as F-001. The delivered ones are in `app/seed/field_ids.json`, your own fields start at F-500.
- **Draft and reviewed:** a factsheet is a draft until someone marks it as reviewed. Every change turns it back into a draft. The history shows who changed what.
- **Exports and migration:** everything KIMS stores can be exported in open formats, see below.

AI drafts the reasons for Article 3(1) and other suggestions, and words the answers in the chat. Everything else follows fixed rules. Risk levels are for orientation and are not legal advice.

## Applications delivered with KIMS

On first start, the app creates twelve applications from `app/seed/systems.json`: docsi, emunutes, probe, spotter, leaper, bloodhound, hornet, firefly, quackflow, KIMS itself and, as examples of purchased systems, Microsoft Copilot Studio and Microsoft Copilot Chat (from public information by Microsoft). The other details come from the repositories (as of 30 December 2026). Risk level, safety component, misuse and the check against Article 3(1) are suggestions (by Claude, and therefore marked as AI-generated) that nobody has verified. Each entry is created only once, deleted ones do not come back.

Their SBOMs are in `app/seed/sboms`, created with `tools/seed_sboms.py`. Eight repositories provide their own. For leaper and hornet, the Python packages were resolved from `requirements.txt`, which can differ from the running image. Models and base image were added from Dockerfile, README and Helm values.

## Running it on your own computer

```bash
docker login dhi.io        # once, for the hardened base images
cp .env.example .env       # to try it without the portal: set LOCAL_USER=lokal
docker compose up -d --build
```

Then open http://localhost:8780. On Windows without Docker, double-click `start-windows.bat` (needs Python 3.12 or newer, installs only into this folder). Settings for this computer, such as `DATASETS_TOKEN`, go into `data/local.env`, one `NAME=value` per line; Git ignores that file. Otherwise with Python 3.12:

```bash
cd app && pip install -r requirements.txt
LOCAL_USER=lokal uvicorn main:app --port 8780
```

## Sign-in

Sign-in comes from [app-portal](https://github.com/LilianDK/app-portal). The portal and KIMS must be on the same domain, otherwise the cookie does not arrive.

## Roles and rights

The portal only knows "admin" and "user". An administrator defines everything else in KIMS under "Verwaltung" (administration): for each role, a right for every field, view, chapter and action. A person has exactly one role.

| Initial role | Sees | May |
|---|---|---|
| Admin | everything | everything, export only after enabling it under administration |
| Business Owner | assigned applications only, without SBOM | edit purpose, classification, risks and assessment, create applications |
| Architect | all applications | edit version, docsi, SBOM and solution design, export |
| Developer | assigned applications only | edit technology, data sets, SBOM and evaluation, export, the only role to use the future interfaces |
| Risk Manager | all applications | edit classification and risks, export, risk catalogue, chat |
| Auditor | metadata of all applications, without storage locations, SBOM and technical chapters | mark as reviewed |
| just another dude | name, origin, version, area of use, goal | read only |

Whoever signs in for the first time is "just another dude". The server checks every request (`app/access.py`), the interface only hides things. New views are closed until an administrator opens them. The administrator chooses the rights for new fields when creating them. Printing from the browser cannot be prevented technically. With `LOCAL_USER`, "Ansicht als" (view as) appears at the top to try out roles.

The current state can be downloaded as a PDF under "Rollen und Rechte": overview, matrix, date and version. Names of people are included only on request.

## Working in two languages

German and English have equal rank. Everyone writes in the language chosen in the header, and KIMS translates every freely written text in the background into the other one with your own language model. Nothing is sent to an external service.

- **The last person who writes decides.** Whoever changes a text makes their language the source. The other version is then created again from it. A translation never starts another translation.
- **The field keeps what a person wrote.** Its translation is stored in the table `translations`, one row per text. Reviews, revisions and AI labels therefore do not change through a translation, and saving a form in which you only read a translation changes nothing.
- **Lineage:** below a translated text you see the original, who wrote it, when it was translated, the model and the version of the instruction. The change log records both steps, the text a person wrote and its translation (source "Übersetzung").
- **Restoring:** restore the earlier text in the change log, its translation comes back with it.
- **Without a language model** the text appears in its original language with the note "Übersetzung ausstehend". As soon as a model is set up, KIMS catches up. Administration, "KI und Suche" shows how many texts are waiting. The model is asked again every 5 minutes if it does not answer.
- **An answer is discarded** if a number from the original is missing or its length cannot be right.
- **Not translated:** names, versions, addresses, prompts, entries with fewer than three words, and the change log, which always shows what was stored.
- The entries delivered with KIMS and the descriptions of their attributes come with their English version (`app/seed/texts.en.json`).

The rules are in `app/bilingual.py`, which is the same file in all applications, and `app/texts.py` connects them to KIMS. Nobody has checked the machine translations, so read a text again before you use it as evidence. `TRANSLATE_INPUTS=false` switches the function off.

## Change log and versions

Every change to every record becomes a new version: who, when, role, source (human, AI, import, interface, automatic sync, update), old and new value. This covers all tables of the application, including files, SBOMs, roles, prompts, the data model and deletions. New tables are covered automatically, the few exceptions and their reasons are listed in `EXEMPT` in `app/trail.py`.

- **Separate log database:** the log lives in `kims-log.db`, by default next to `kims.db`, or in the folder given by `LOG_DIR`. Both files are written in one transaction. If the log cannot be written, the change is not saved either.
- **Tamper-evident:** the log can only be appended to. Every entry holds the SHA-256 checksum of the previous one, and the latest checksum is also stored in `kims.db` and written to the container log. Administration shows whether the chain is intact. On start, KIMS compares all records with the log and records anything that was changed directly in the database. Someone with full access to both files, the container log and all backups could still rebuild the chain, so keep an export or the container log elsewhere.
- **Restoring:** administrators can restore the last 10 versions of each record, the number can be changed under administration. A restored version is saved as a new version. Restoring something deleted also brings back everything that was deleted with it.
- **Export:** Excel with one row per changed value, or raw JSON lines that let you recompute the chain outside KIMS.
- **Backup:** always back up `kims.db` and `kims-log.db` together while KIMS is stopped, or with a snapshot of the whole volume. If only one file is restored, KIMS keeps running and records the gap.
- **Secrets:** values of fields named like a key, password or token are never written to the log.
- **Personal data:** names and earlier texts stay in the log even after a record is deleted. A complete log and a duty to erase personal data can conflict. Clarify retention with your data protection officer before productive use.

## Exports and migration

| Export | Where | Right |
|---|---|---|
| Data catalogue as YAML: attributes with stable IDs, meaning, allowed values, lineage, relations, plus entries and data sets | Datenkatalog, "YAML exportieren" | export, only what the role may read |
| Data catalogue as data contracts ([ODCS](https://bitol-io.github.io/open-data-contract-standard/) 3.1.0), for example for DataHub | Datenkatalog, "Datenverträge (ODCS)" | export, only what the role may read |
| Everything, or one application: records as YAML, original files, change log, manifest with checksums | Verwaltung, "Gesamtexport" | administrator with export right |

The **[migration guide](app/docs/migration.md)** describes how to get the data out, how the format is built and how to map it to another application with the [mapping sheet](app/docs/kims-datenkatalog-mapping-vorlage.ods). A [German version](app/docs/migration.de.md) is available too, and both can be downloaded as PDF in the app. The code is in `app/package.py`. New tables are included automatically, exceptions and their reasons are in `LEFT_OUT`.

KIMS cannot read such a package back in. The format would allow it.

## Test results from the evaluation

A program such as MLflow or a CI pipeline reports, per application, when a test level last ran and with what result:

```bash
curl -X PUT https://…/api/interface/evaluation/KI-002/tests \
  -H "Authorization: Bearer $EVALUATION_TOKEN" -H "Content-Type: application/json" \
  -d '{"tests": [{"test": "Integrationstest", "state": "bestanden", "date": "2026-12-30", "result": "All 42 cases passed. Response time stayed below 2 seconds."}]}'
```

The name works instead of the number too. `test` is a test level from the data model, `state` is `geplant` (planned), `bestanden` (passed), `nicht bestanden` (failed) or `nicht relevant` (not relevant), `result` has at most 600 characters. The latest date counts per test level. The factsheet shows whether a result came through the interface or by hand, and the history records every submission. If the state of a test changes, a reviewed factsheet becomes a draft again.

`EVALUATION_TOKEN` (in the cluster in the secret `kims-f14-secrets`) needs at least 32 characters. Without it, only signed-in people with the right "Evaluation" can submit results.

Until an application delivers complete evaluation reports (planned: docsi eval), people upload them as PDF, Word, Excel, ODT or ODS in the chapters "Evaluation" and "Performance" of the documentation. Whoever may read or edit the chapter may read or edit its reports (`app/reports.py`).

## Dataset documentation from docsi data

The application docsi data manages datasets, their profile and their analysis. It reports the state of the documentation, KIMS never fetches anything:

```bash
curl https://…/api/interface/datasets/systems -H "Authorization: Bearer $DATASETS_TOKEN"      # numbers and names to choose from
curl -X PUT https://…/api/interface/datasets/KI-002 \
  -H "Authorization: Bearer $DATASETS_TOKEN" -H "Content-Type: application/json" \
  -d '{"datasets": [{"id": "a1", "name": "Test cases", "role": "test", "version": "3", "profile_filled": 18, "profile_total": 18, "analysis": true, "data_handling": true,
       "url": "https://…/#ds/a1", "report_url": "https://…/api/datasets/a1/report.pdf", "updated_at": "2026-12-31T19:00:00Z"}]}'
```

Each call contains all datasets of one application, an empty list withdraws everything, and repeating a call changes nothing. `role` is `test`, `validation` or `training`. Only facts about the documentation and links are stored, never the data.

The documentation of an application counts as available when at least one dataset has a complete data profile and an analysis of its current version. This rule is only in `app/datasetdocs.py` and drives the figure in the management report. The entries appear with their links in the tab with the datasets and in the chapters B1 and B2. `DATASETS_TOKEN` (in the cluster in the secret `kims-f14-secrets`) needs at least 32 characters.

## Requirements catalogue

| Variable | Helm value | Meaning |
|---|---|---|
| `STANDARDS_UPDATE` | `standards.update` | `false` loads nothing from the internet |
| `STANDARDS_GSPP_URL`, `STANDARDS_LINKS_URL` | `standards.gsppUrl`, `.linksUrl` | Grundschutz++ and its mapping to ISO 27001 at the BSI, for example an internal mirror |

## Vulnerability lists

| Variable | Helm value | Meaning |
|---|---|---|
| `VULN_UPDATE` | `vulnerabilities.update` | `false` loads nothing from the internet |
| `VULN_OSV_URL`, `VULN_NVD_URL`, `VULN_KEV_URL`, `VULN_CERT_URL` | `vulnerabilities.osvUrl`, `.nvdUrl`, `.kevUrl`, `.certUrl` | addresses of the lists, for example an internal mirror |

The first download takes a few minutes and transfers up to 2 GB, depending on the SBOMs, after that only changes. Once a month all lists are loaded again. The data folder needs 1 GB of free space for a short time. Behind a proxy, set `HTTPS_PROXY`.

## Language model

All values in this section except `LLM_CA_FILE`, `EVALUATION_TOKEN` and `DATASETS_TOKEN` can also be changed under administration, section "KI und Suche" (AI and search). The environment then only provides the default. Whoever has the right to do this decides which server receives content from the inventory. At the start this is only Admin.

API keys are never in the database and never in a response of the server. Keys entered in the interface are stored in `ki_schluessel.json` in the data folder, readable only for the account of the app. A key is only valid for the address it was set for. The key from the environment is never sent to another address either.

| Variable | Helm value | Meaning |
|---|---|---|
| `LLM_BASE_URL` | `llm.baseUrl` | OpenAI-compatible server, ending in `/v1`. Empty: the buttons for generating are disabled and the chat works with fixed rules |
| `LLM_MODEL` | `llm.model` | model name, default `gemma4` |
| `LLM_API_KEY` | secret `kims-f14-secrets` | only if the server requires a key |
| `EVALUATION_TOKEN` | secret `kims-f14-secrets` | key for test results from the evaluation, see above |
| `DATASETS_TOKEN` | secret `kims-f14-secrets` | key for dataset documentation from docsi data, see above |
| `LLM_TIMEOUT` | `llm.timeout` | time limit in seconds. Gateways in front must wait just as long |
| `TRANSLATE_INPUTS` | `llm.translate` | `false` translates no entries, see [Working in two languages](#working-in-two-languages) |
| `LLM_JSON_MODE` | `llm.jsonMode` | `false` if the server does not support `response_format` |
| `LLM_CA_FILE` | `llm.caConfigMap` | certificate of the internal certificate authority, in the cluster a ConfigMap with `ca.crt`. Verification cannot be switched off |

Prototype notice at the top of every page: `PROTOTYPE_BANNER`, in the chart `prototypeBanner`. `false` turns it off.

Create the secret: `kubectl create secret generic kims-f14-secrets -n kims-f14 --from-literal=LLM_API_KEY=…`

## Chat

The input is at the top of the start page, and the search field of the list accepts questions too. The page "Wissensgraph" (knowledge graph) shows the process, the ontology, the graph and the queries in the app. The answer is created like this:

1. The language model translates the question into a query from a fixed catalogue (`app/graph.py`). For this it sees the question and the names of the fields the person may read. It never writes SQL. Without a language model, fixed rules take over (`app/rules.py`) and step 3 is skipped.
2. KIMS runs the query with the rights of the person. This settles the table, numbers and sources.
3. The language model turns this into a text. If a sentence has no evidence, or contains a number that is not in the evidence, KIMS shows only the table. KIMS does not check whether a sentence reflects its evidence correctly.

Conversations are not stored. The log of questions (`app/chatlog.py`) holds person, time, kind of query, model and revision of the settings. It stores the wording only if an administrator turns that on. Entries expire after 90 days, the period can be changed. The log is not part of the change log, because it could not be deleted from there. At the start, Admin and Risk Manager have the right to ask questions. The catalogue covers: impact, counting and filtering (including your own fields), profile, risks, measures, vulnerabilities, common causes, missing details and text search.

The limits are in `app/settings.py` with default, range and explanation, the prompts in `app/chatprompts.py`. Only the check of the evidence is fixed.

KIMS builds the graph in memory, from data already limited to the rights of the person. It keeps the last two graphs until someone saves something (`store.Kept`). People with the same role, the same applications and the same language share one.

The text search looks for words. With `EMBED_BASE_URL` (OpenAI-compatible, `/embeddings`) it also searches by meaning, and with `RERANK_BASE_URL` (`/rerank` as in vLLM) another model sorts the hits. In the cluster both are under `search` in the values, keys as `EMBED_API_KEY` and `RERANK_API_KEY` in the secret.

## Deploying to the cluster

1. Create the repository `kims-f14` on Docker Hub. It is public, so the cluster needs no credentials for the image.
2. In GitHub under Settings > Secrets and variables > Actions, create the secret `DOCKERHUB_TOKEN` (Docker Hub access token with "Read & Write"). From the next push to `main`, the workflow builds the image and writes the tag to `charts/kims-f14/values-prod.yaml`.
3. Only if you make the repository private: create access to the image in the namespace of the app and set `imagePullSecrets: [{name: dockerhub}]` in `values-prod.yaml`:
   `kubectl create secret docker-registry dockerhub -n kims-f14 --docker-username=… --docker-password=…`
4. In Argo CD, create the application as in `argocd/application.yaml`.
5. Point the HTTPRoute of the platform to the service `kims-f14` (port 80).

There is exactly one pod, because the data is in SQLite files on the PVC. The PVC needs a backup.

## Planned interfaces

Not built yet, these systems will probably follow:

1. **Evaluation of the AI systems with [MLflow](https://mlflow.org).** KIMS links to the evaluation in MLflow per AI system and shows the main results. Affects the chapters E (evaluation) and Z (performance).
2. **Evaluation and storage of training, validation and test data.** Separate from the first system, tool still open. The metadata of the data sets will come from there later, with the 18 attributes of the data profile. The data itself will probably be on S3 storage. KIMS stores only the reference (`s3://bucket/path`) and accepts no credentials. Until then, the data profile is maintained by hand in KIMS. Affects the data sets and the chapters B1 and B2.
3. **Risk analysis of the SBOMs with [OWASP Dependency-Track](https://dependencytrack.org/).** Dependency-Track checks the packages continuously for vulnerabilities, KIMS shows the result per package and AI application. Dependency-Track reads CycloneDX, while spotter-ARC currently provides its SBOMs as SPDX. The complete SBOM should go directly from the repository to Dependency-Track.

Other systems can rely on the identifiers: the `id` of an AI application or data set never changes and is never reused, and neither are `KI-001` and `DS-001`. Both have a separate field for the version. Still open are the sign-in between systems and the direction of the exchange. Today every interface requires a sign-in to the portal, except for submitting test results.

## Development

```bash
pip install -r app/requirements-dev.txt
python -m pytest -q
tools/sbom.sh              # after changes to app/requirements.txt
```

`tools/sakura.py` draws the background pattern, `app/static/css/wind.css` controls the wind. Periods and shapes of the seasons are in `SEASONS` in `app/static/js/seasons.js`. `app/static/js/weather.js` controls falling, piling up and wiping away.

With every change, increase `app/VERSION` and extend the release notes in [English](app/RELEASE_NOTES.en.md) and [German](app/RELEASE_NOTES.md), the app shows the one in the chosen language. New fixed texts need an English version, either as a pair in the code (`tr("Risiken", "Risks")`) or in `app/static/en.json`, `tests/test_lang.py` checks this. The API always stores and returns the German wording of fixed texts, translation happens on display and in downloaded files (`app/lang.py`, `app/static/js/lang.js`). The look is defined in `app/static/css/theme.css`, the fixed fields in `app/schema.py`. Administrators add further fields under "Verwaltung", "Datenmodell" (`app/model.py`). Form, overview, rights and exports follow from that.

## Licence

MIT, see [LICENSE](LICENSE).
