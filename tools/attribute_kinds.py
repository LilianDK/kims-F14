"""Fachlich oder technisch: Einordnung der Attribute für den Datenkatalog, gelesen von seed_attributes.py.

Fachlich ist, was Menschen für ihre Arbeit eingeben, lesen oder entscheiden. Technisch ist, was nur die Anwendung braucht:
Kennungen, Zeitstempel, Prüfsummen, Verweise, Zugangsdaten, Einstellungen, Zwischenstände der Verarbeitung und Darstellung.
Hier stehen je Objekt die technischen Attribute, alle anderen sind fachlich. "*" als Attribut: das ganze Objekt.
Ein Minus davor: entgegen EVERYWHERE fachlich. Ein Fragezeichen davor: unklar, bleibt ohne Einordnung.
"""
EVERYWHERE = """id _id key rev revision at who created updated createdAt updatedAt created_at updated_at updated_by uploaded_at uploaded_by
base_url api_key verify_tls json_mode password password_hash token hash project project_id partner_id analysis_id item_id item_ids ids"""

_MODEL = {"LlmConnection": "*", "Connection": "*", "LLMSettings": "*", "LlmSettings": "*"}
_TENDERS = {**_MODEL, "Found": "*", "Steering": "*", "Extracted": "*", "ChatIndexRequest": "*", "ChatPassage": "number document parts", "Passage": "number document",
            "ChatRequest": "history ?passages parts only", "TextSetting": "?text", "Part": "prompt question_prompt review_prompt",
            "ExportPart": "review_failed predict_failed error ?passages", "ExportRequest": "?summary_passages ?documents", "OpportunityPart": "numbers error",
            "Opportunity": "?passages ?documents", "ReportItem": "?sources unverified", "ReportClause": "?sources", "ReportRequest": "?passages",
            "AnalysisRequest": "kind ?passages", "CondenseRequest": "?items ?passages", "Section": "?label", "SignalRequest": "document ?sections",
            "Signal": "document", "ClassifyRequest": "?signals", "Evidence": "document number", "Point": "?sources", "Finding": "?sources", "Question": "?sources",
            "Prediction": "?sources", "PredictRequest": "?part ?passages", "AssignRequest": "document ?sections ?parts", "PartRequest": "?part ?passages",
            "MergeRequest": "?part ?results", "QuestionRequest": "?part ?passages known", "QuestionMergeRequest": "?part", "OverviewRequest": "?passages",
            "Progress": "*", "LegalPoint": "?document"}

TECHNICAL = {
    "docsi-F14": {
        **_MODEL, "accounts": "animal admin active", "sessions": "*", "audiences": "position removed", "projects": "inventory removed remover", "access": "account book",
        "topics": "", "layouts": "*", "layout_templates": "settings", "packages": "", "outlines": "book ?tree ?own", "sboms": "file current", "covers": "book",
        "images": "*", "comments": "topic parent anchor", "releases": "book look", "vectors": "*", "checks": "*", "check_notes": "book", "fills": "book topic status sources",
        "marks": "*", "tasks": "source book topic made", "book_languages": "book paused urgent problem", "translations": "book", "hidden_hints": "*", "app_settings": "*",
        "chunk_vectors": "*", "repos": "*", "sources": "*", "sheets": "n before after commits first skipped closer closed final", "sheet_rows": "sheet n path line needs topic slot spots search data",
        "concepts": "sort", "concept_books": "concept book", "term_hints": "book judged", "inbox_keys": "", "inbox_senders": "*", "inbox": "source ext search", "inbox_spots": "entry book topic kind sure",
        "Login": "", "Setup": "code animal", "Switch": "*", "Me": "*", "AccountChange": "admin active", "NewAccount": "admin", "Turn": "role", "Scope": "release topics comments",
        "Question": "release topics comments history", "Trial": "release topics comments settings answer", "NewComment": "topic parent before after start",
        "Confirmed": "*", "InBook": "", "Hide": "*", "CoverSettings": "image logo hide", "Cover": "", "Meeting": "source", "Delivery": "current", "Allowed": "",
        "api.inbox.Target": "*", "api.inbox.Paragraph": "topic", "Block": "* -text -alt", "Layout": "* -header -footer", "api.layouts.Saved": "*", "Limit": "*", "Same": "*", "Ignored": "*",
        "Section": "", "api.outline.Outline": "?tree", "Access": "account book", "Brand": "logo image colors", "NewRelease": "stand", "Repo": "*",
        "Taken": "rows topic", "Written": "topic", "Replaced": "index", "Where": "*", "Decided": "rows topic", "Order": "*", "api.tasks.Target": "*", "api.tasks.Paragraph": "topic",
        "HintCheck": "?own", "Place": "topic file line", "FileConceptText": "", "Link": "source verb target", "FileLink": "source verb target",
        "SavedLink": "source verb target", "SavedConcept": "kind", "FileConcept": "kind", "Concept": "kind", "NewConcept": "kind",
        "File": "format version", "Part": "?layout", "app.packages.Outline": "?tree ?own", "Package": "format", "Settings": "*"},
    "emunutes-F14": {**_MODEL, "Besprechung": "filename ?status progress error notes parts parts_done complete live_error coding_error empty whisper_model coded ?iterations", "Kodierung": "llm_model",
                     "Category": "?form", "Finish": "parts", "Profile": "system_prompt"},
    "probe-ARC": {**_TENDERS, "ChatRequest": "history ?passages parts only half", "CoverField": "column", "CoverValue": "field sources edited", "CatalogAnswer": "field sources edited reference_key", "RiskField": "type", "RiskValue": "field",
                  "Category": "preset entry", "WorklistSettings": "", "CategoryChoice": "selected", "CheckFindRequest": "?passages", "CheckKey": "document whole", "CheckItem": "document whole ?sources",
                  "CheckedDocument": "", "CheckResult": "", "CheckDescribeRequest": "?document", "WorklistRow": "kind"},
    "spotter-ARC": {**_TENDERS, "RunningStep": "*", "Session": "*", "FieldChange": "in_table", "CustomFieldIn": "in_table type", "CustomField": "in_table type", "Tender": "example", "TenderIn": "",
                    "Rules": "changed review_changed", "UserIn": "right", "User": "right", "StoredUser": "right", "AnalysisLink": "*"},
    "leaper-ARC": {"attributes": "type required position active depends_on", "partners": "version", "documents": "stored_as size", "releases": "", "radar_topics": "position", "shares": "?parent ?child",
                   "radar_corrections": "sentence topic_id", "radar_since": "*", "radar_past": "topic since until", "documents_past": "", "meta": "*", "AttributeIn": "type required depends_on",
                   "LinkRef": "attribute", "ContactRef": "attribute", "SentenceRef": "*", "CorrectionIn": "topic", "PartnerUpdate": "version", "User": "role"},
    "bloodhound-F14": {"ExtractionResult": "", "ClassificationResult": "confidence unread", "Classification": "confidence unread", "BatchResult": "output_dir processed", "BatchOutcome": "output_dir processed",
                       "DeletionResult": "*", "Deletion": "*", "LLMResult": "*", "LLMStatus": "*", "ProjectResult": "docsi", "Project": "docsi", "ProjectRequest": "docsi_id", "AssignRequest": "?documents",
                       "DocsiResult": "*", "SendRequest": "*", "SendResult": "*", "SendOutcome": "*", "Settings": "*", "ProcessedDocument": "unread", "Item": "source", "Meeting": "source",
                       "Month": "*", "Lane": "*", "Transfer": "*"},
    "hornet-ARC": {"meta": "*", "Referenz": "-refnr", "DokumentIn": "inhalt_base64"},
    "firefly-ARC": {**_MODEL, "Profil": "ownerId", "Profilversion": "ownerId nameKey", "Projekt": "hornet",
                    "Auswahlliste": "updatedBy", "Feldbezeichnungen": "updatedBy", "Listeneintrag": "frueher", "Sprachfassungen": "source state model prompt_version user",
                    "Uebersetzung": "refId feld source model prompt_version user", "Profiluebersetzung": "ownerId run source target count model prompt_version",
                    "ReferenzIn": "geaendert", "Referenz": "geaendert uebersetzung"},
    "quackflow-F14": {**_MODEL, "Profilversion": "llm system_prompt", "Variable": "type regex scope", "SystemPrompt": "*", "NewVersion": "llm", "NewProfile": "llm", "Archived": "*",
                      "Extraction": "multi method"},
}


def kind(app: str, name: str, attribute: str) -> str:
    own = TECHNICAL.get(app, {}).get(name, "").split()
    if f"-{attribute}" in own:
        return "fachlich"
    if f"?{attribute}" in own:
        return ""
    return "technisch" if "*" in own or attribute in own or attribute in EVERYWHERE.split() else "fachlich"
