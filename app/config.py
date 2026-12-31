"""Einstellungen, ausschließlich aus Umgebungsvariablen (.env bzw. im Cluster ConfigMap)."""
import os

DATA_DIR = os.getenv("DATA_DIR", "../data")
# Ordner der Log-Datenbank kims-log.db (Änderungsprotokoll). Leer = neben kims.db im Datenordner.
LOG_DIR = os.getenv("LOG_DIR", "").strip()

# Anmeldung über app-portal. PORTAL_URL: Adresse, unter der diese App das Portal erreicht (im Cluster der Service).
PORTAL_URL = os.getenv("PORTAL_URL", "http://localhost:8097").rstrip("/")
# Adresse des Portals im Browser, für den Link „Zum Portal“. "/" = Portal liegt auf derselben Domain an der Wurzel.
PORTAL_PUBLIC_URL = os.getenv("PORTAL_PUBLIC_URL", "/")
PORTAL_TIMEOUT = float(os.getenv("PORTAL_TIMEOUT", "5"))
# Nur zum Ausprobieren auf dem eigenen Rechner: Name eintragen, dann entfällt die Anmeldung.
# Die App antwortet damit nur unter localhost.
LOCAL_USER = os.getenv("LOCAL_USER", "").strip()

# On-Prem-LLM (OpenAI-kompatibel, mit /v1 am Ende). Leer = keine KI, die Knöpfe zum Erzeugen sind dann gesperrt.
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")
LLM_MODEL = os.getenv("LLM_MODEL", "gemma4").strip()
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "300"))
LLM_JSON_MODE = os.getenv("LLM_JSON_MODE", "true").strip().lower() != "false"
LLM_CA_FILE = os.getenv("LLM_CA_FILE", "").strip()   # PEM-Datei der internen Zertifizierungsstelle

# Optional für die Textsuche des Chats, beide mit eigener Adresse (mit /v1 am Ende). Leer = der Chat sucht nur nach Wörtern.
EMBED_BASE_URL = os.getenv("EMBED_BASE_URL", "").strip().rstrip("/")
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3").strip()
EMBED_API_KEY = os.getenv("EMBED_API_KEY", "").strip()
RERANK_BASE_URL = os.getenv("RERANK_BASE_URL", "").strip().rstrip("/")
RERANK_MODEL = os.getenv("RERANK_MODEL", "bge-reranker-v2-m3").strip()
RERANK_API_KEY = os.getenv("RERANK_API_KEY", "").strip()

# Hinweis „Dies ist ein Prototyp“ ganz oben auf jeder Seite. Abschalten, wenn die Anwendung regulär läuft.
PROTOTYPE_BANNER = os.getenv("PROTOTYPE_BANNER", "true").strip().lower() != "false"

# Schnittstelle für Testergebnisse aus der Evaluation: Schlüssel, mit dem sich das Programm anmeldet. Leer = nur angemeldete Personen mit dem Recht dazu.
EVALUATION_TOKEN = os.getenv("EVALUATION_TOKEN", "").strip()
# Schnittstelle für docsi data, die Verwaltung der Datensätze: Schlüssel, mit dem sie die Dokumentation der Datensätze meldet. Leer = nur Personen mit dem Recht dazu.
DATASETS_TOKEN = os.getenv("DATASETS_TOKEN", "").strip()
MIN_TOKEN = 32

# Vorgabenkatalog, einmal in der Woche vom BSI. Ohne Internet: STANDARDS_UPDATE=false oder Adressen eines internen Spiegels eintragen.
STANDARDS_UPDATE = os.getenv("STANDARDS_UPDATE", "true").strip().lower() != "false"
_BSI = "https://raw.githubusercontent.com/BSI-Bund/Stand-der-Technik-Bibliothek/main/control_layer"
STANDARDS_GSPP_URL = os.getenv("STANDARDS_GSPP_URL", f"{_BSI}/Grundschutz%2B%2B/Grundschutz%2B%2B-resolved_catalog.json").strip()
STANDARDS_LINKS_URL = os.getenv("STANDARDS_LINKS_URL", f"{_BSI}/Mappings/ISO-27001-zu-GSpp/ISO27001-AnnexA-to-GS%2B%2B-mapping_collection.json").strip()

# Eingaben im Hintergrund mit dem eigenen Sprachmodell in die andere Sprache übersetzen
TRANSLATE = os.getenv("TRANSLATE_INPUTS", "true").strip().lower() != "false"

# Schwachstellenlisten, einmal am Tag. Ohne Internet: VULN_UPDATE=false oder Adressen eines internen Spiegels eintragen.
VULN_UPDATE = os.getenv("VULN_UPDATE", "true").strip().lower() != "false"
VULN_OSV_URL = os.getenv("VULN_OSV_URL", "https://storage.googleapis.com/osv-vulnerabilities").strip().rstrip("/")
VULN_NVD_URL = os.getenv("VULN_NVD_URL", "https://nvd.nist.gov/feeds/json/cve/2.0").strip().rstrip("/")
VULN_KEV_URL = os.getenv("VULN_KEV_URL", "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json").strip()
VULN_CERT_URL = os.getenv("VULN_CERT_URL", "https://wid.cert-bund.de/.well-known/csaf/provider-metadata.json").strip()
