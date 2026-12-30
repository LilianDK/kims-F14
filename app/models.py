"""Eingaben der API. Die Felder des Factsheets prüft schema.clean()."""
from pydantic import BaseModel, ConfigDict


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewSystem(Strict):
    values: dict[str, str]


class Revision(Strict):
    """Stand, den die Oberfläche kennt. Hat inzwischen jemand anderes gespeichert, wird abgelehnt."""
    revision: int


class SystemUpdate(Revision):
    values: dict[str, str]


class Generate(Revision):
    criteria: list[str] | None = None  # ohne Angabe alle, die nicht unter Human Control stehen


class ChapterText(Strict):
    version: int  # Version, auf der die Änderung beruht (0 = Kapitel war leer)
    text: str


class NewDataset(BaseModel):
    role: str
    test_id: str | None = None
    values: dict[str, str]


class DatasetUpdate(Revision):
    values: dict[str, str]


class Rating(BaseModel):
    level: str = ""
    note: str = ""


class RiskCheck(BaseModel):
    state: str = ""
    note: str = ""


class RiskChecks(Revision):
    checks: dict[str, RiskCheck]


class Assessment(Revision):
    ratings: dict[str, Rating]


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
