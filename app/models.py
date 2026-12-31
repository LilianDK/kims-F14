"""Eingaben der API. Die Felder des Factsheets prüft schema.clean()."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewSystem(Strict):
    values: dict[str, str]


class Revision(Strict):
    """Stand, den die Oberfläche kennt. Hat inzwischen jemand anderes gespeichert, wird abgelehnt."""
    revision: int


class SystemUpdate(Revision):
    values: dict[str, str]
    ai: dict[str, str] = {}     # übernommene Vorschläge der KI: Feld und Kennung des Vorschlags


class Assist(Strict):
    """Bitte an die KI-Hilfe. Nichts davon wird im Factsheet gespeichert."""
    mode: Literal["write", "check"] = "write"
    notes: str = Field("", max_length=4000)      # Stichpunkte
    draft: str = Field("", max_length=10000)     # letzter Vorschlag, wenn es eine weitere Runde ist
    wish: str = Field("", max_length=4000)
    values: dict[str, str] = {}                  # Eingaben im Formular, die noch nicht gespeichert sind


class Generate(Revision):
    criteria: list[str] | None = None  # ohne Angabe alle, die nicht unter Human Control stehen


class SlideUpdate(Revision):
    texts: dict[str, Annotated[str, Field(max_length=5000)]]        # Teil der Folie und Text, leer: wieder aus dem Factsheet
    ai: dict[str, str] = {}                                         # Teil und Kennung des übernommenen Vorschlags


class Suggest(Strict):
    notes: str = Field("", max_length=1000)


class NewLink(Strict):
    title: str = Field(max_length=200)
    url: str = Field(max_length=2000)


class MaterialUpdate(Strict):
    title: str = Field(max_length=200)
    alt: str = Field("", max_length=1000)
    first: bool = False         # an den Anfang


class ChapterText(Strict):
    version: int  # Version, auf der die Änderung beruht (0 = Kapitel war leer)
    text: str


class NewDataset(BaseModel):
    role: str
    test_id: str | None = None
    values: dict[str, str]


class DatasetUpdate(Revision):
    values: dict[str, str]


class NewSource(Strict):
    """Eintrag im Datenkatalog"""
    values: dict[str, str]
    systems: list[str] | None = None        # KI-Anwendungen, die ihn nutzen. Ohne Angabe bleibt die Zuordnung, wie sie ist


class SourceUpdate(NewSource):
    revision: int


class AttributeKind(Strict):
    id: str = Field(max_length=300)
    kind: Literal["", "fachlich", "technisch"]


class StandardCheck(Revision):
    id: str
    state: str = ""
    note: str = ""


class StandardChecks(Strict):
    """Stand von Vorgaben. system: Kennung der Anwendung, leer = Organisation"""
    system: str = ""
    items: list[StandardCheck] = Field(min_length=1, max_length=2000)


class PackageChoice(Strict):
    """Auswahl im Paketgraph: Art und Name je Paket, apps = nur diese Anwendungen"""
    packages: list[tuple[str, str]]
    apps: list[str] | None = None


class FindingChoice(Strict):
    """Kennungen der Sicherheitslücken für die Tabelle, in der Reihenfolge der Ansicht"""
    ids: list[str]


class NewVulnerability(Strict):
    cve: str
    kind: str
    name: str
    since: str = ""         # betroffen ab, leer = alle Versionen
    fixed: str = ""         # behoben ab, leer = noch nicht
    severity: str = "unknown"
    summary: str


class FindingHit(Strict):
    kind: str
    name: str
    version: str
    system: str


class ClearFindings(Strict):
    """Funde einer Lücke als „nicht betroffen“ kennzeichnen"""
    vuln: str
    reason: str
    hits: list[FindingHit]


class TestResult(Strict):
    test: str               # Name der Teststufe, zum Beispiel Integrationstest
    state: str              # geplant, bestanden, nicht bestanden, nicht relevant
    date: str = ""          # JJJJ-MM-TT
    result: str = ""        # Ergebnis in zwei Sätzen


class TestResults(Strict):
    tests: list[TestResult] = Field(min_length=1, max_length=200)


class DatasetDoc(Strict):
    """Was docsi data über einen Datensatz meldet"""
    id: str = Field(max_length=100)                         # bleibt immer gleich
    name: str = Field(max_length=500)
    role: str                                               # test, validation, training
    version: str = Field("", max_length=100)
    profile_filled: int = Field(ge=0, le=1000)              # ausgefüllte Angaben im Datenprofil
    profile_total: int = Field(ge=1, le=1000)
    analysis: bool = False                                  # Analyse zur aktuellen Version vorhanden
    data_handling: bool = False                             # Beschreibung zum Umgang mit den Daten hinterlegt
    url: str = Field("", max_length=2000)
    report_url: str = Field("", max_length=2000)
    updated_at: str = Field("", max_length=40)


class DatasetDocs(Strict):
    datasets: list[DatasetDoc] = Field(max_length=200)      # immer der ganze Stand, leer nimmt alles zurück


class Rating(BaseModel):
    level: str = ""
    note: str = ""


class RiskCheck(Strict):
    state: str = ""
    note: str = ""
    likelihood: int = 0         # 1 bis 5, 0 = offen
    impact: int = 0
    likelihood_after: int = 0   # nach den Maßnahmen
    impact_after: int = 0
    causes: list[str] = Field([], max_length=50)       # Verweise, siehe causes.py


class RiskChecks(Revision):
    checks: dict[str, RiskCheck]


class NewMeasure(Strict):
    title: str
    description: str = ""
    responsible: str = ""
    due: str = ""               # JJJJ-MM-TT
    state: str = "offen"
    risks: list[str] = Field([], max_length=200)
    requirements: list[str] | None = Field(None, max_length=200)     # ohne Angabe bleiben die Vorgaben, wie sie sind


class MeasureUpdate(NewMeasure):
    revision: int


class Filter(BaseModel):
    feld: str
    wert: str = Field("", max_length=200)
    nicht: bool = False


class Query(BaseModel):
    """Abfrage aus dem festen Katalog in graph.py. Sie kommt vom Sprachmodell oder von einem Knopf und wird in jedem Fall geprüft."""
    art: Literal["auswirkung", "liste", "steckbrief", "risiken", "massnahmen", "luecken", "ursachen", "fehlt", "suche", "unklar"]
    thema: str = Field("", max_length=500)
    filter: list[Filter] = Field([], max_length=8)
    gruppe: str = ""
    stufe: str = ""
    stand: str = ""
    unbehandelt: bool = False
    ueberfaellig: bool = False


class Earlier(Strict):
    """Frühere Frage im selben Gespräch. KIMS speichert Gespräche nicht, die Oberfläche schickt sie mit."""
    question: str = Field(max_length=1000)
    understood: str = Field(max_length=1000)


class Question(Strict):
    question: str = Field("", max_length=1000)
    query: Query | None = None      # statt einer Frage: Auswahl aus einer Rückfrage oder ein Vorschlag
    earlier: list[Earlier] = Field([], max_length=4)


class Answered(Strict):
    question: str = Field("", max_length=1000)
    query: Query


class Settings(Strict):
    """Nur geänderte Werte. null setzt auf den Standard zurück. Geprüft wird in settings.py."""
    revision: int
    values: dict[str, bool | int | float | str | list[str] | None] = Field(max_length=100)


class NewRisk(Strict):
    title: str
    category: str
    text: str
    source: str = ""


class RiskUpdate(NewRisk):
    revision: int
    retired: bool = False


class RiskLevels(Revision):
    starts: list[int]


class Assessment(Revision):
    ratings: dict[str, Rating]


class Option(Strict):
    id: str = ""        # leer bei neuen Werten
    label: str
    name: str = ""
    retired: bool = False


class NewField(Strict):
    """Feld im Datenmodell. object: KI-Anwendung (system) oder Datenkatalog (source), steht nach dem Anlegen fest"""
    object: str = "system"
    label: str
    type: str
    hint: str = ""
    group: str = "Allgemein"
    column: bool = True
    filter: bool = False
    optional: bool = False
    options: list[Option] = []
    rights: dict[str, str] = {}     # Rolle -> lesen oder bearbeiten


class FieldUpdate(NewField):
    revision: int
    retired: bool = False


class NewRole(Strict):
    name: str
    copy_from: str = ""     # Rolle, deren Rechte übernommen werden


class RoleUpdate(Revision):
    name: str
    scope: str
    rights: dict[str, str]


class RoleChoice(Strict):
    role_id: str


class Person(Strict):
    name: str
    role_id: str
    systems: list[str] = []


class KeepUpdate(Revision):
    keep: int
