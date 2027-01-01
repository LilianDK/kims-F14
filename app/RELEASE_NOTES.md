# Release Notes

<!-- Aufbau: "## Abschnitt", "### Unterabschnitt", Stichpunkte mit "- ", sonst normaler Absatz. Neue Versionen oben eintragen.
     Der Text erscheint in der App beim Klick auf das Info-Symbol neben der Versionsnummer. -->

## 0.29.0

- Das Feld „Status“ der KI-Anwendungen ist entfallen, in der Liste, im Factsheet und in den Exporten. Wo die Anwendung steht, sagt der KI-Lebenszyklus
- In vorhandenen Datenbanken ist das Feld stillgelegt: Eingetragene Werte bleiben gespeichert, und ein Admin kann es in der Verwaltung unter „Datenmodell“ wieder aktivieren
- Der KI-Lebenszyklus hat noch sechs Phasen: „Kontinuierliche Validierung“ und „Neubewertung“ sind entfallen. Wo eine davon schon eingetragen ist, bleibt sie stehen, bis jemand eine andere wählt
- Filter zeigen stillgelegte Werte nur noch, solange ein Eintrag sie nutzt
- Behoben: Legte ein Admin das Feld „Status“ selbst still, ließ sich KIMS für Admins nicht mehr öffnen

## 0.28.1

- Sicherheit: Sehr tief verschachteltes JSON in einer Anfrage oder SBOM konnte KIMS im Container abstürzen lassen. Es wird jetzt vorher abgewiesen
- Das Image für den Cluster wird bei jeder Änderung gebaut und veröffentlicht

## 0.28.0

- Datenkatalog: Attribute von firefly-ARC neu aus dem Quellcode gelesen. Bezeichnungen und Auswahllisten der Projektreferenzen sind jetzt eigene Objekte, weil Admins sie in firefly pflegen. Klassifizierung, KRITIS-Sektor und Themen verweisen darauf
- Der SharePoint-Link der Projektreferenzen ist bei firefly-ARC entfallen. Neu sind die Übersetzungen von Referenzen und Lebensläufen samt Herkunft

## 0.27.0

- Datensatz-Dokumentation aus docsi data: Die neue Anwendung für Datensätze meldet je KI-System, was dokumentiert ist. KIMS zeigt es mit Links bei den Datensätzen und in den Kapiteln B1 und B2
- Der Management-Report zählt, wie viele KI-Anwendungen eine Datensatz-Dokumentation haben. Sie zählt als vorhanden, wenn bei mindestens einem Datensatz das Datenprofil ganz ausgefüllt ist und es eine Analyse zur aktuellen Version gibt. Unter „Handlungsbedarf“ steht, wo sie fehlt oder unvollständig ist
- Berichte zu Evaluation und Performance lassen sich in den Kapiteln E und Z hochladen, als PDF, Word, Excel, ODT oder ODS. Lesen und ändern darf sie, wer das Kapitel lesen und ändern darf
- Für die Schnittstelle braucht es einen Schlüssel (`DATASETS_TOKEN`), siehe README

## 0.26.0

- Schneller bei vielen KI-Anwendungen: Chat, Wissensgraph, Datenkatalog, Excel-Export und Sicherheitslücken lesen den Bestand in einem Rutsch statt jede Anwendung einzeln. Was sich nicht geändert hat, bleibt im Speicher
- Die Liste zeigt 100 KI-Anwendungen je Seite, zum Blättern stehen Knöpfe darunter. Suche, Filter, Sortierung und Zahlen gelten weiter für alle
- Der Paketgraph zeigt höchstens 40 KI-Anwendungen und 150 Knoten für Pakete und sagt dazu, wie viele fehlen. Tabelle und Excel-Datei enthalten alles
- Lange Aufzählungen von KI-Anwendungen hören nach 50 Namen auf und nennen, wie viele noch kommen
- Der Gesamtexport braucht nur noch einen Bruchteil des Arbeitsspeichers, und KIMS startet schneller

## 0.25.0

- Neu unter „Marketing Material“: ein Zweiseiter, zwei Seiten A4 zum Mitgeben. Er nennt Kernbotschaft, Zielgruppe, Problem, Lösung, Nutzen, drei Schritte, ein Beispiel, was die KI macht und was Menschen entscheiden, dazu Stand und Risikostufe
- Folie und Zweiseiter gibt es immer auf Deutsch und auf Englisch, unabhängig von der Sprache der Oberfläche. Vorschau und Dateien folgen dem Umschalter, die Folie als ODP und PDF, der Zweiseiter als ODT und PDF
- Für alle mitgelieferten Anwendungen liegt ein Entwurf bereit, als KI-generiert gekennzeichnet. Zu jedem Teil steht, aus welchen Feldern er kommt. Eigene Texte bleiben unverändert
- Was offen ist, fehlt auf dem Zweiseiter und steht in KIMS als offen, zum Beispiel der Kontakt. Ungeprüfte Einstufungen und nicht bestätigte KI-Texte sind auf den Seiten so benannt

## 0.24.0

- Schreiben auf Deutsch oder Englisch: KIMS übersetzt jeden frei geschriebenen Text mit eurem eigenen Sprachmodell in die andere Sprache. Wer einen Text ändert, dessen Fassung gilt, und die andere entsteht daraus neu
- Unter einem übersetzten Text stehen das Original und die Herkunft: wer ihn geschrieben hat, wann er übersetzt wurde, von welchem Modell und mit welcher Fassung der Anweisung. Das Änderungsprotokoll hält Text und Übersetzung als zwei Einträge fest
- Wird ein früherer Text wiederhergestellt, kommt seine Übersetzung mit. Wer eine Übersetzung nur liest und das Formular speichert, ändert nichts
- Ohne Sprachmodell steht das Original da, mit dem Hinweis „Übersetzung ausstehend“, und wird später nachgeholt. Wie viele Texte warten, steht in der Verwaltung unter „KI und Suche“
- Alle mitgelieferten KI-Anwendungen und die Beschreibungen ihrer Attribute im Datenkatalog gibt es jetzt auch auf Englisch
- Exporte und die Folie nehmen die Fassung in der gewählten Sprache. Auf Englisch schreibt auch die KI ihre Vorschläge auf Englisch

## 0.23.0

- KIMS auf Englisch: Der Knopf „EN“ in der Kopfzeile stellt alles um, also Menüs, Felder, Auswahlwerte, Hinweise, Meldungen und Kataloge. „DE“ stellt zurück. Jede Person wählt für sich, der Browser merkt es sich
- Auch Excel, PDF, Markdown und Folie kommen in der gewählten Sprache. Begriffe aus der KI-Verordnung folgen der amtlichen englischen Fassung
- Gespeicherte Werte ändern sich dadurch nicht. Im Export des Änderungsprotokolls stehen alte und neue Werte weiter im Wortlaut
- Selbst geschriebene Texte erscheinen noch in der Sprache, in der sie eingetragen wurden, ihre Übersetzung folgt als Nächstes. Die Vorgaben aus Grundschutz++ gibt es vom BSI nur auf Deutsch
- Schneller bei sehr vielen Anwendungen: Eine Anwendung zu öffnen oder zu speichern liest nur noch ihre eigenen Daten, ein Seitenaufruf schreibt nichts mehr, und die Anmeldung am Portal nutzt eine gemeinsame Verbindung

## 0.22.0

- Neue Gestaltung: gerade Kanten statt Rundungen, feine Linien statt Schatten, mehr Weißraum. Knöpfe, Felder, Marken, Graphen und Datenmodell sind eckig
- Überschriften in der Schrift Marcellus, große Zahlen in feinem Schnitt. Die Schrift liegt in KIMS und wird nicht aus dem Netz geladen
- Die Kacheln der Übersicht bilden ein durchgehendes Band
- Folie und PDF passen dazu, mit feiner Linie in Khaki statt grauer Kästen. Die Risikomatrix im PDF hat jetzt die Farben der Oberfläche

## 0.21.0

- Neues Farbschema in hell und dunkel: Dunkelblau als Hauptfarbe, helles Blaugrau als zweite Farbe, Violett, Elfenbein und Khaki als Akzente. Es gilt auch für Hintergrund, Jahreszeiten, Diagramme, Graphen, Folie, PDF und Excel
- Bewertungen von A bis G gehen von Blau über Grau und Khaki zu Rot, damit sie auch bei Rot-Grün-Schwäche unterscheidbar sind. Rot und Grün stehen sonst nur noch für Verbotenes, Kritisches und Erledigtes
- Barrierefreiheit nach WCAG 2.2 AA: Alle Farbpaare werden bei jeder Änderung automatisch geprüft. Das Info-Symbol hat eine größere Klickfläche, die Kopfzeile bricht bei großem Textabstand um, und lange Werte im Änderungsprotokoll lassen sich mit der Tastatur scrollen

## 0.20.0

- Der Chat steht jetzt oben auf der Startseite, mit Eingabefeld und Beispielfragen. Das Suchfeld der Liste nimmt weiter Fragen an
- Ohne Sprachmodell antwortet der Chat trotzdem: Er versteht Fragen dann nach festen Regeln und zeigt Zahlen und Tabellen, aber keinen Text der KI. Das gilt auch, wenn das Modell gerade nicht erreichbar ist
- Unter jeder Antwort steht, wie sie zustande kam: Abfrage, Suchverfahren, Modell, Versionen der Prompts und Stand der Einstellungen
- Neue Seite „Wissensgraph“: der Weg von der Frage zur Antwort mit den aktuellen Werten, die Ontologie als Bild, der Graph mit euren Daten zum Durchklicken und alle Abfragen mit Beispielen
- Verwaltung, neuer Abschnitt „KI und Suche“: Adresse, Modell und Temperatur des Sprachmodells, Embeddings, Reranker, Trefferzahl, Suchtiefe, Schwellen und Länge der Antworten, mit Standardwerten zum Zurücksetzen und einem Test der Verbindung. Jede Änderung steht im Änderungsprotokoll
- API-Schlüssel zeigt KIMS nie an. Sie stehen nicht in der Datenbank und gelten nur für die Adresse, für die sie eingetragen wurden
- Die Prompts des Chats lassen sich in der Verwaltung ändern, mit Versionen wie die anderen
- Protokoll der Fragen für Admins: wer wann welche Art von Frage gestellt hat, zum Start ohne Wortlaut und mit Löschung nach 90 Tagen
- Treffer der Textsuche bringen ihren Zusammenhang aus dem Graphen mit
- Chat, Wissensgraph und „KI und Suche“ gibt es auch auf Englisch, der Umschalter dafür folgt
- Neues Recht „KI, Textsuche, Graph und Chat einstellen“, zum Start nur für Admins

## 0.19.1

- Export: Der Datenkatalog nennt zu allen Auswahlfeldern die gespeicherten Werte, beim Ergebnis der Merkmale nach Art. 3 Nr. 1 waren sie falsch. Leere Felder der Risiken stehen jetzt auch im Export
- Mapping-Sheet auf den Stand des Exports gebracht

## 0.19.0

- Datenkatalog als YAML: alle Attribute mit fester ID, Bedeutung, erlaubten Werten und Herkunft, dazu Beziehungen, Einträge und Datensätze. Jede Rolle bekommt nur, was sie lesen darf
- Datenverträge nach dem offenen Standard ODCS, einer je Anwendung, für andere Datenkataloge
- Gesamtexport in der Verwaltung: alles, was KIMS speichert, oder alles zu einer Anwendung, in einer ZIP-Datei mit offenen Formaten, Originaldateien, Änderungsprotokoll und Prüfsummen. Nur für Admins mit dem Recht „Exportieren“
- Rollen und Rechte als PDF mit Überblick, Matrix, Datum und Version. Namen von Personen nur auf Wunsch
- Migrationshandbuch und Mapping-Sheet zum Herunterladen, auf Deutsch und Englisch
- KIMS behält ab jetzt die hochgeladene SBOM-Datei im Original
- Diese Exporte stehen mit Person, Umfang und Prüfsumme im Änderungsprotokoll
- Mit vielen Anwendungen startet KIMS deutlich schneller

## 0.17.0

- Änderungsprotokoll: Jede Änderung an jedem Eintrag ergibt eine neue Version, mit Person, Zeitpunkt, Rolle, Quelle, altem und neuem Wert. Das gilt für alles in KIMS, auch für Dateien, Rollen, Prompts, das Datenmodell und Löschungen
- Es liegt in einer eigenen Log-Datenbank und lässt sich nur ergänzen. Prüfsummen zeigen, ob jemand nachträglich etwas geändert hat. Lässt sich das Protokoll nicht schreiben, speichert KIMS auch die Änderung nicht
- Admins können frühere Stände wiederherstellen, zum Start die letzten 10 je Eintrag. Die Zahl steht in der Verwaltung. Gelöschte Anwendungen kommen mit allem zurück, was dabei gelöscht wurde
- Filtern nach Anwendung, Bereich, Person, Quelle und Zeitraum, Suche in allen Werten, Export als Excel und als Rohdaten
- Der Bestand steht ab diesem Update als erster Eintrag im Protokoll. Was davor geändert wurde, ist weiter nur im Verlauf zu sehen
- Neues Recht „Änderungsprotokoll sehen“, zum Start nur für Admins

## 0.16.2

- Marketing Material: Wer den Reiter sieht, kann Folie, Bilder und Dateien jetzt auch herunterladen. Das Recht „Exportieren“ ist dafür nicht mehr nötig, für Berichte und Listen gilt es weiter

## 0.16.1

- Datenkatalog: Die Attribute von KIMS und den neun vorbelegten Anwendungen haben jetzt eine kurze Bedeutung
- Die Einordnung als fachlich oder technisch ist genauer, sie wurde je Anwendung durchgesehen. Von Hand geänderte Einordnungen bleiben

## 0.16.0

- Neuer Reiter „Marketing Material“: eine Folie mit Situation, Complication und Solution, die sich aus dem Factsheet füllt. Download als ODP (offenes Format, zum Beispiel für LibreOffice Impress) und als PDF
- Unter der Folie steht, aus welchem Feld jeder Teil kommt und ob ihn die KI oder ein Mensch geschrieben hat. Für „Complication“ gibt es kein Feld im Factsheet, die mitgelieferten Texte sind Entwürfe und als KI-generiert gekennzeichnet
- Bilder der Anwendung stehen rechts neben dem Factsheet, zum Durchblättern und Vergrößern. Eigene Bilder, Dateien und Links lassen sich im neuen Reiter hinzufügen
- Datenkatalog: Jedes Attribut ist als fachlich oder technisch eingeordnet, mit Filter. Das ist ein Vorschlag und lässt sich von Hand ändern
- Datenkatalog: Neue Spalten „Befüllt durch“ und „Verwendet für“ zeigen bei KIMS, woher ein Wert kommt und wo er weiterverwendet wird
- Verwaltung: Inhaltsverzeichnis zum Springen zwischen den Abschnitten
- Neues Recht „Marketing Material“. Lesen dürfen zum Start alle Rollen außer „just another dude“, bearbeiten Business Owner und Admin

## 0.15.0

- Datenkatalog vollständig: Jeder Eintrag hat jetzt alle 18 Attribute des Datenprofils. Die Übersicht zeigt, wie viele Angaben ausgefüllt sind
- Neue Ansicht „Alle Attribute“: eine Zeile je Attribut, über KIMS, alle KI-Anwendungen, Einträge und Datensätze hinweg. Suche und Excel-Export enthalten sie auch
- Die Attribute der vorbelegten Anwendungen kommen aus deren Quellcode. Fehlt eine Erklärung oder ein ganzes Datenmodell, steht dort „offen“
- Datensätze der Anwendungen lassen sich im Katalog mit ihrem ganzen Datenprofil öffnen

## 0.14.1

- Paketliste von bloodhound auf dem Stand der Version 0.2.2, ohne bekannte Lücken, für die es eine Korrektur gibt

## 0.14.0

- Chat zum Inventar: In der Liste eine Frage eintippen und die Eingabetaste drücken. Zahlen, Tabellen und Quellen kommen aus KIMS, das Sprachmodell versteht nur die Frage und formuliert den Text. Ist etwas darin nicht belegt, erscheint nur die Tabelle
- Der Chat zeigt nur, was die eigene Rolle sehen darf, ändert nichts und speichert keine Gespräche. Neues Recht „Fragen an den Chat stellen“, zum Start für Admin und Risk Manager. Ohne Sprachmodell bleibt das Suchfeld, wie es war
- Maßnahmen gegen Risiken sind eigene Einträge mit Verantwortlichen, Termin und Stand. Eine Maßnahme kann gegen mehrere Risiken wirken und Vorgaben erfüllen. Bisherige Texte wurden übernommen
- Zu jedem Risiko lassen sich Ursachen angeben: KI-Modelle und Pakete aus der SBOM, Datensätze und Einträge im Datenkatalog
- Im Datenmodell hat jede Beziehung einen Namen, wo es passt nach der AI Risk Ontology (AIRO)

## 0.13.5

- Der Datenkatalog enthält alle Objekte und Attribute von KIMS selbst, mit ID, Art, erlaubten Werten und einem Vorschlag, wo Namen von Personen stehen. Sie kommen aus dem Datenmodell und ändern sich mit ihm
- Neues Feld „Attribute“ für eigene Einträge, um die Attribute anderer Anwendungen einzutragen
- Die Suche im Datenkatalog findet auch Attribute, der Excel-Export hat dafür ein eigenes Blatt

## 0.13.4

- Hinweis auf jeder Seite, dass KIMS ein Prototyp ist. Abschalten mit `PROTOTYPE_BANNER=false`

## 0.13.3

- Neuer Aufbau einer KI-Anwendung: fünf Reiter und im Factsheet fünf Abschnitte mit höchstens fünf Angaben. Texte stehen zum Lesen da, Eingabefelder kommen mit „Bearbeiten“
- Zweckfelder: Aus groben Stichpunkten schreibt die KI einen Text, auch in mehreren Runden. Sie sagt dazu, ob der Inhalt zum Feld passt, und fragt nach, was fehlt
- Zweckfelder haben höchstens 150 Wörter. Längere Texte von früher bleiben, bis sie jemand ändert
- Risikostufe: Die KI schlägt Stufe und Begründung vor, aus dem Zweck und der Prüfung nach Art. 3 Nr. 1
- Vorhersehbare Fehlanwendung: Die KI macht mehrere Vorschläge, übernommen wird, was angekreuzt ist
- Kennzeichnung „KI-generiert“ an diesen Feldern. Ändert oder bestätigt ein Mensch den Text, steht dort „Human Control“. Auch in Excel, Markdown und PDF
- Texte aus der Vorbelegung sind als KI-generiert gekennzeichnet, solange sie niemand geändert hat
- Die Nummern im Factsheet folgen der neuen Reihenfolge. Die Nummer aus dem OSF-Wiki steht im Datenmodell

## 0.13.2

- Jedes Merkmal nach Art. 3 Nr. 1 KI-Verordnung hat einen eigenen Prompt, dazu kommt ein gemeinsamer Teil. Beides ist in der Verwaltung einzeln änderbar, mit früheren Versionen und Standard
- Ein selbst geänderter früherer Prompt gilt im gemeinsamen Teil weiter
- Ableitung: Auch Expertensysteme, die aus kodiertem Wissen Schlüsse ziehen, erfüllen das Merkmal. Der frühere Prompt ließ das offen

## 0.13.1

- Paketgraph: Bibliotheken, Systempakete und Images stehen von links nach rechts nach Größe, die größte Gruppe zuerst, einzelne Pakete am Ende

## 0.13.0

- Sicherheitslücken lassen sich als „nicht betroffen“ kennzeichnen, mit Begründung, je Paketversion und Anwendung. Solche Funde zählen nicht mehr mit, bleiben aber sichtbar, auch in Excel und PDF
- Jede Kennzeichnung steht im Verlauf und lässt sich zurücknehmen. Nach einem Update des Pakets gilt sie nicht mehr

## 0.12.3

- Neue Paketlisten von docsi-F14, emunutes-F14, quackflow-F14 und firefly-ARC nach dem Beheben der Sicherheitslücken
- Mitgelieferte Paketlisten werden bei einem Update erneuert. Selbst hochgeladene bleiben, wie sie sind

## 0.12.2

- Hinweise von CERT-Bund mit dem echten Dienst getestet: Nachladen ist schneller, abgebrochene Abrufe werden wiederholt, und Hinweise vom selben Tag gehen nicht verloren
- „Microsoft Copilot“ wird auch gefunden, wenn CERT-Bund „Microsoft 365 Copilot“ schreibt

## 0.12.1

- Code aufgeräumt, ohne Änderung an Bedienung und Daten

## 0.12.0

- Sicherheitshinweise von CERT-Bund (BSI): Bei jeder Lücke steht der passende deutsche Hinweis, auch in der Excel-Tabelle
- Eingekaufte Anwendungen ohne SBOM vergleicht KIMS nach dem Produktnamen mit den Hinweisen. Ob die eigene Version betroffen ist, sagt der Hinweis

## 0.11.0

- Neue Ansicht „Vorgaben“: Grundschutz++ und ISO/IEC 27001 mit Stand und Nachweis je Anforderung, getrennt für die Organisation und jede KI-Anwendung, auch als Excel-Tabelle
- Grundschutz++ lädt KIMS einmal in der Woche vom BSI. Zu Anhang A der ISO 27001 steht, welche Anforderungen laut BSI entsprechen. Der Wortlaut der ISO-Norm ist geschützt und nicht enthalten
- Neue Felder: Schutzbedarf für Vertraulichkeit, Integrität und Verfügbarkeit. Bei hohem Bedarf erscheinen auch die erhöhten Anforderungen

## 0.10.0

- Datenkatalog über alle KI-Anwendungen: Verwendung, Herkunft, Verantwortung, PII, Informationssicherheitsklasse, Rechtsgrundlage, Nutzungsrechte und Qualität. Ein Eintrag kann zu mehreren Anwendungen gehören, die Datensätze der Anwendungen stehen mit in der Liste
- Jede KI-Anwendung zeigt ihre genutzten Daten und einen Hinweis, wenn PII oder Sicherheitsklasse nicht zum Factsheet passen
- Felder und Auswahlwerte des Datenkatalogs lassen sich in der Verwaltung unter „Datenmodell“ ergänzen, die Rechte gelten je Feld

## 0.9.0

- Jede KI-Anwendung lässt sich als PDF-Auszug laden: Factsheet, Tests, Tatbestände mit Begründung, Datensätze, Risikomatrix und Sicherheitslücken. Der Auszug enthält nur, was die eigene Rolle sehen darf
- Schnittstelle für Testergebnisse: Ein Programm der Evaluation meldet Datum, Stand und Ergebnis je Teststufe. Bei jedem Test steht, ob das Ergebnis von Hand oder über die Schnittstelle kam

## 0.8.0

- Paketgraph mit Abteilungen und Anwendungsgruppen über den Anwendungen. Gruppen lassen sich zuklappen, jede Auswahl zeigt, wie viele Anwendungen und welche Abteilungen betroffen sind, auch als Excel-Tabelle
- Neue Ansicht „Sicherheitslücken“ unter Pakete: KIMS vergleicht die SBOMs einmal am Tag mit OSV.dev, NVD und der Liste ausgenutzter Lücken der CISA. Verglichen wird nur in KIMS, die Pakete verlassen die App nicht
- Jede Lücke lässt sich im Graph zeigen, vom Paket bis zu den Abteilungen, und als Excel-Tabelle laden. Lücken, die in keiner Liste stehen, kann man von Hand erfassen
- Was sich nicht prüfen lässt und wie alt die Listen sind, steht dabei
- Jedes Feld im Datenmodell hat eine eindeutige ID (F-001), sie bleibt beim Umbenennen gleich und wird nie neu vergeben. Excel mit neuem Blatt „Felder“

## 0.7.0

- Datenmodell in der Verwaltung: alle Objekte mit Attributen und Beziehungen als Bild und Tabelle. Neue Felder der KI-Anwendung lassen sich dort anlegen und erscheinen im Factsheet, in der Übersicht, in den Rechten und im Export
- Neue Felder und Spalten: Abteilung, Anwendungsgruppe, Status, KI-Lebenszyklus, PII möglich, Informationssicherheitsklasse, Hosting, Tests, Go-live und End of Life. Die Auswahlwerte pflegt ein Admin
- Tests: Unit-Test, Integrationstest, Systemtest, User Acceptance Test und Pilot, je Stufe Stand, letzte Durchführung und Ergebnis in zwei Sätzen
- Übersicht in den Gruppen Konzeption, Entwicklung und Umsetzung, mit Filtern für die neuen Felder
- Kapitel A1 ist eine Tabelle: links der Tatbestand mit Erklärung, rechts Ergebnis und Begründung mit Knopf für die KI
- Schnee, Laub und Blüten wirbeln beim Wischen weg. Haufen lassen sich mit gedrückter Maustaste greifen und werfen

## 0.6.0

- Hintergrund nach Jahreszeit: Blüten im Frühling, grüne Blätter im Sommer, Herbstlaub im Herbst, kahle Äste im Winter
- Schnee, Laub und Blüten bleiben auf den Boxen liegen und lassen sich mit der Maus oder dem Finger wegwischen. Nach 15 Minuten ohne Eingabe ist in den Wochen mit Schnee, Laub oder Blüten die ganze Seite bedeckt, die Escape-Taste räumt alles auf einmal weg. In der Verwaltung gibt es eine Vorschau
- Paketgraph in Schichten: KI-Anwendungen, KI-Modelle, Bibliotheken, Systempakete, Images und Betriebssystem
- Übersicht ohne die Spalten Anwendungsbereich und Ziel. Beides steht weiter im Factsheet

## 0.5.1

- Kein Pink mehr: Die Risikomatrix ist blau abgestuft, KI-Modelle im Paketgraph sind bernsteinfarben

## 0.5.0

- Risikomatrix: Zu jedem zutreffenden Risiko gibt es Wahrscheinlichkeit und Auswirkung von 1 bis 5, eine Maßnahme und die Bewertung danach. Die Matrix steht auf der Seite der Anwendung und für alle gemeinsam im Management-Report, umschaltbar vor und nach der Maßnahme
- Additional Risks: In der Verwaltung lassen sich eigene Risiken anlegen, ändern, stilllegen und löschen
- Schwellen der Matrix in der Verwaltung einstellbar
- Excel mit neuem Blatt „Risikomatrix“
- Handlungsbedarf nennt sehr hohe und noch nicht bewertete Risiken
- Schmale Kacheln: Text neben der Blüte besser lesbar

## 0.4.0

- Die Kirschzweige im Hintergrund wiegen sich leicht im Wind
- Jahreszeiten: Blütenblätter vom 1. bis 7. Mai, Laub in der ersten Herbstwoche, Schnee in der dritten Adventswoche. Sie fallen hinter den Fenstern herab und bleiben kurz auf den Kanten liegen
- Knopf oben rechts hält jede Bewegung im Hintergrund an, die Wahl bleibt gespeichert. Bei reduzierter Bewegung im System steht alles still
- Vorschau der Jahreszeiten in der Verwaltung

## 0.3.0

- Rollen und Rechte bis auf Feldebene: Ein Admin legt in der Verwaltung je Rolle fest, welche Felder, Ansichten und Aktionen sie lesen, bearbeiten oder auslösen darf
- Startrollen Business Owner, Architect, Developer, Risk Manager, Auditor und just another dude. Rollen lassen sich anlegen, umbenennen und löschen
- Personen bekommen in der Verwaltung eine Rolle und ihre KI-Anwendungen. Wer noch keine Rolle hat, ist just another dude und kann nur lesen
- Export nur noch für Risk Manager, Developer und Architect
- Protokoll über jede Änderung an Rollen und Personen
- Auf dem eigenen Rechner lässt sich oben die „Ansicht als“ andere Rolle ausprobieren

## 0.2.1

- Hintergrund mit Kirschzweigen, Ton in Ton, weiß in hell und blau in dunkel
- Kacheln der Statistik mit einer Kirschblüte aus feinen Punkten in der Farbe der Stufe. Beim Darüberfahren verwehen Blätter und sammeln sich wieder. Bei reduzierter Bewegung im System steht sie still

## 0.2.0

- Titel „KI-Managementsystem“
- Spalten der Liste nach Konzeption, Umsetzung und Betrieb geordnet, dazu Status und „Zuletzt geändert“
- Herkunft je Anwendung: Eigenentwicklung oder eingekauft, mit Microsoft Copilot Studio und Microsoft Copilot Chat als Beispielen
- Pakete als Graph: eine Auswahl zeigt betroffene KI-Anwendungen und Versionen, Pakete mit gleichen Verbindungen sind zusammengefasst. Die Tabelle bleibt umschaltbar
- Risikokatalog in drei Gruppen: Macro Risks mit den bisherigen 21 Risiken, MITRE Risks und Additional Risks noch leer. Der Katalog steht jetzt in der Verwaltung
- Tabellenzeilen abwechselnd hell und dunkel
- Bessere Bedienung mit Tastatur und Vorleseprogramm, stärkere Kontraste

## 0.1.0

- Liste aller KI-Anwendungen mit den 12 Feldern des „AI system factsheet“, mit Suche, Filter und Excel-Export
- Statistik über der Liste: Anzahl der KI-Anwendungen je Risikostufe, ein Klick filtert die Liste, gezählt wird nach KI-Verordnung, nach ISO/IEC 22989 oder über alle Anwendungen
- KI-System nach KI-Verordnung: Prüfung der Merkmale aus Art. 3 Nr. 1 im Factsheet, das Ergebnis ergibt sich daraus
- Die KI entwirft Ergebnis und Begründung je Merkmal aus den Feldern 6 bis 8. Unter jedem Feld steht „KI-generiert“ oder „Human Control“
- Verwaltung für Admins: Prompt ansehen, ändern und auf den Standard zurücksetzen
- Je Anwendung mit Begründung: Bereichsausschluss nach Art. 2 und KI-System nach ISO/IEC 22989
- Je Anwendung ein Link zu ihrer Dokumentation in docsi
- Datensätze je Anwendung: mindestens ein Testdatensatz, dazu je ein Validierungs- und Trainingsdatensatz. Die Liste zeigt, wo der Testdatensatz fehlt
- Datenprofil mit 18 Attributen für jeden Datensatz
- SBOM je Anwendung (CycloneDX oder SPDX) und eine Paketansicht: welches Paket in welcher Version wie viele KI-Anwendungen betrifft
- Management-Report nach VDE SPEC 90012, berechnet aus der Liste, mit Handlungsbedarf und Druckansicht. Bewertet wird je Anwendung mit 53 Indikatoren
- Risikokatalog mit 21 Risiken aus dem OSF-Wiki: je Anwendung prüfen, was zutrifft, dazu eine Übersicht, welches Risiko wie viele KI-Anwendungen betrifft
- Dokumentation je Anwendung in 13 Kapiteln, Kapitel A1 füllt sich aus der Prüfung im Factsheet, drei haben eine Vorlage aus dem OSF-Wiki, jede Änderung ergibt eine neue Version
- Status „Entwurf“ oder „Geprüft“, Datum der letzten Änderung und ein Verlauf, der zeigt, wer was geändert hat
- Zwölf Anwendungen sind vorbelegt, noch ungeprüft: docsi, emunutes, probe, spotter, leaper, bloodhound, hornet, firefly, quackflow KIMS selbst, Microsoft Copilot Studio und Microsoft Copilot Chat
- Bedienung mit Tastatur, Kontraste und Beschriftungen nach WCAG 2.2 AA überarbeitet
- Anmeldung über app-portal
