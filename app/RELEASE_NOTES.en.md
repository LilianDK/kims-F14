# Release notes

Earlier versions are described in German in [RELEASE_NOTES.md](RELEASE_NOTES.md).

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
