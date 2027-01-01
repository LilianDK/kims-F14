# Release notes

Earlier versions are described in German in [RELEASE_NOTES.md](RELEASE_NOTES.md).

## 0.29.0

- The field “Status” of AI applications is gone from the list, the factsheet and the exports. The AI life cycle says where an application stands
- In existing databases the field is retired: values already entered stay stored, and an admin can reactivate it in the administration under “Data model”
- The AI life cycle now has six phases: “Continuous validation” and “Re-evaluation” are gone. Where one of them is already entered, it stays until someone chooses another
- Filters show retired values only as long as an entry uses them
- Fixed: when an admin retired the field “Status”, admins could no longer open KIMS

## 0.28.1

- Security: very deeply nested JSON in a request or SBOM could crash KIMS in the container. It is now rejected before it is read
- The image for the cluster is built and published with every change

## 0.28.0

- Data catalogue: attributes of firefly-ARC read from the source code again. Labels and selection lists of the project references are now objects of their own because admins maintain them in firefly. Classification, critical infrastructure sector and topics refer to them
- The SharePoint link of the project references no longer exists in firefly-ARC. The translations of references and CVs and their lineage are new

## 0.27.0

- Dataset documentation from docsi data: the new application for datasets reports what is documented for each AI system. KIMS shows it with links next to the datasets and in the chapters B1 and B2
- The management report counts how many AI applications have dataset documentation. It counts as available when at least one dataset has a complete data profile and an analysis of its current version. The section on open actions shows where it is missing or incomplete
- Reports on evaluation and performance can be uploaded in the chapters E and Z, as PDF, Word, Excel, ODT or ODS. Whoever may read or edit the chapter may read or edit them
- The interface needs a key (`DATASETS_TOKEN`), see README

## 0.26.0

- Faster with many AI applications: chat, knowledge graph, data catalogue, Excel export and vulnerabilities read all data in one go instead of each application separately. Whatever has not changed stays in memory
- The list shows 100 AI applications per page, with buttons below it to move between pages. Search, filters, sorting and figures still cover all of them
- The package graph shows at most 40 AI applications and 150 package nodes, and says how many are missing. The table and the Excel file contain everything
- Long lists of AI applications stop after 50 names and say how many more there are
- The complete export needs only a fraction of the memory, and KIMS starts faster

## 0.25.0

- New under "Marketing Material": a leaflet, two A4 pages to hand out. It covers key message, audience, problem, solution, benefits, three steps, an example, what the AI does and what humans decide, plus status and risk level
- Slide and leaflet are always available in German and English, whatever the language of the interface. Preview and files follow the switch, the slide as ODP and PDF, the leaflet as ODT and PDF
- Every supplied application comes with a draft, marked as AI-generated. Each part shows which fields it comes from. Your own texts stay unchanged
- Anything still open is left out of the leaflet and listed as open in KIMS, for example the contact. Unchecked classifications and unconfirmed AI texts are named as such on the pages

## 0.24.0

- Write in German or English: KIMS translates every freely written text into the other language with your own language model. Whoever changes a text makes their version the one that applies, and the other one is created again from it
- Below a translated text you see the original and where the translation comes from: who wrote it, when it was translated, by which model and with which version of the instruction. The change log records the text and its translation as two entries
- If you restore an earlier text, its translation comes back with it. If you only read a translation and save the form, nothing changes
- Without a language model the original appears with the note "Translation pending" and is translated later. The number of waiting texts is in the administration under "AI and search"
- All supplied AI applications and the descriptions of their attributes in the data catalogue are now available in English
- Exports and the marketing slide use the version in the chosen language. In English, AI suggestions are also written in English

## 0.23.0

- KIMS in English: the button "EN" in the header switches everything, that is menus, fields, options, hints, messages and catalogues. "DE" switches back. Everyone chooses for themselves, the browser remembers it
- Excel, PDF, Markdown and slide also follow the chosen language. Terms of the AI Act follow its official English version
- Stored values do not change. In the export of the change log, old and new values are kept as stored
- Texts written by people still appear in the language they were entered in, their translation comes next. The BSI provides the requirements of Grundschutz++ in German only
- Faster with very many applications: opening or saving an application only reads its own data, a page view no longer writes anything, and the portal login uses one shared connection

## 0.22.0

- New design: straight edges instead of rounded corners, fine lines instead of shadows, more white space. Buttons, fields, badges, graphs and the data model are square
- Headings in the Marcellus typeface, large numbers in a light weight. The font ships with KIMS and is not loaded from the internet
- The tiles of the overview form one continuous band
- Slide and PDF match, with a fine khaki line instead of grey boxes. The risk matrix in the PDF now uses the colours of the interface

## 0.21.0

- New colour scheme in light and dark: dark blue as the main colour, light blue grey as the second, with violet, ivory and khaki as accents. It also applies to the background, seasons, charts, graphs, slide, PDF and Excel
- Ratings from A to G run from blue through grey and khaki to red, so they can be told apart with red-green colour blindness. Otherwise red and green only stand for prohibited, critical and done
- Accessibility following WCAG 2.2 AA: all colour pairs are checked automatically with every change. The info icon has a larger target, the header wraps with wide text spacing, and long values in the change log can be scrolled with the keyboard

## 0.20.0

- The chat is now at the top of the start page, with an input field and example questions. The search field of the list still accepts questions
- The chat also answers without a language model: it then understands questions by fixed rules and shows numbers and tables, but no AI text. The same applies when the model cannot be reached
- Below each answer you can see how it was created: query, search method, model, versions of the prompts and revision of the settings
- New page "Wissensgraph" (knowledge graph): the way from question to answer with the current values, the ontology as a picture, the graph with your data to click through, and all queries with examples
- Administration, new section "KI und Suche" (AI and search): address, model and temperature of the language model, embeddings, reranker, number of hits, search depth, thresholds and length of answers, with defaults to reset to and a connection test. Every change is in the change log
- KIMS never shows API keys. They are not in the database and are only valid for the address they were entered for
- The prompts of the chat can be changed under administration, with versions like the others
- Log of questions for administrators: who asked which kind of question and when, initially without the wording and deleted after 90 days
- Hits of the text search bring their context from the graph
- Chat, knowledge graph and "AI and search" are also available in English, the switch for it follows
- New right to set up AI, text search, graph and chat, initially only for administrators

## 0.19.1

- Export: the data catalogue lists the stored values for all choices, those for the result of the elements of Article 3(1) were wrong. Empty risk fields are now part of the export
- Mapping sheet updated to match the export

## 0.19.0

- Data catalogue as YAML: all attributes with stable ID, meaning, allowed values and lineage, plus relations, entries and data sets. Each role gets only what it may read
- Data contracts following the open standard ODCS, one per application, for other data catalogues
- Full export under administration: everything KIMS stores, or everything about one application, in one ZIP file with open formats, original files, change log and checksums. Only for administrators with the export right
- Roles and rights as PDF with overview, matrix, date and version. Names of people only on request
- Migration guide and mapping sheet for download, in German and English
- From now on KIMS keeps the original uploaded SBOM file
- These exports are recorded in the change log with person, scope and checksum
- KIMS starts much faster with many applications
- Repository documentation is in English

## 0.17.0

- Change log: every change to every entry becomes a new version, with person, time, role, source, old and new value. This covers everything in KIMS, including files, roles, prompts, the data model and deletions
- The log is in a separate log database and can only be extended. Checksums show whether someone changed it afterwards. If the log cannot be written, KIMS does not save the change either
- Administrators can restore earlier versions, initially the last 10 per entry. The number is set under administration
- Filter by application, area, person, source and period, search in all values, export as Excel and raw data
