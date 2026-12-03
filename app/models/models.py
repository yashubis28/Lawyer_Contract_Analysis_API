from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import JSON, Text
from sqlmodel import Field, SQLModel


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ContractDB(SQLModel, table=True):
    __tablename__ = "contracts"

    id: int | None = Field(default=None, primary_key=True)
    filename: str = Field(max_length=255, unique=True)
    original_name: str = Field(max_length=255)
    upload_date: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    text_content: str = Field(default="", sa_type=Text)
    page_count: int = Field(default=0)
    word_count: int = Field(default=0)
    status: str = Field(default="uploaded", max_length=30)


class Contact(SQLModel):
    id: str | None = None
    filename: str
    original_name: str
    upload_date: str = Field(
        default_factory=lambda: datetime.now().isoformat()
    )
    text_content: str = ""
    page_count: int = 0
    word_count: int = 0
    status: str = "uploaded"


class AnalysisDB(SQLModel, table=True):
    __tablename__ = "analyses"

    id: int | None = Field(default=None, primary_key=True)
    contract_id: int = Field(foreign_key="contracts.id", index=True)
    analysis_date: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    summary: str = Field(default="", sa_type=Text)
    contract_type: str = Field(default="", max_length=100)
    key_clauses: list[dict] = Field(default_factory=list, sa_type=JSON)
    risk_flags: list[dict] = Field(default_factory=list, sa_type=JSON)
    overall_risk_level: str = Field(default="low", max_length=20)
    recommendations: list[str] = Field(default_factory=list, sa_type=JSON)


class ClauseAnalysis(SQLModel):
    clause_title: str
    clause_text: str
    explanation: str
    is_standard: bool


class RiskFlag(SQLModel):
    risk_title: str
    description: str
    risk_level: RiskLevel
    recommendation: str
    clause_reference: str = ""


class AnalysisResult(SQLModel):
    """Validated structure for the AI-generated contract analysis."""

    id: int | None = None
    contract_id: int
    analysis_date: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    summary: str = ""
    contract_type: str = ""
    key_clauses: list[ClauseAnalysis] = Field(default_factory=list)
    risk_flags: list[RiskFlag] = Field(default_factory=list)
    overall_risk_level: RiskLevel = RiskLevel.LOW
    recommendations: list[str] = Field(default_factory=list)
