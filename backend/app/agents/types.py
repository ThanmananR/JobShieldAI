from typing import Literal
from pydantic import BaseModel, Field, field_validator


class EvidenceItem(BaseModel):
    evidence_type: Literal["submitted_content", "public_search", "public_page", "domain_metadata", "model_assessment"]
    statement: str = Field(min_length=3, max_length=2000)
    source_title: str | None = Field(default=None, max_length=500)
    source_url: str | None = Field(default=None, max_length=2048)
    source_excerpt: str | None = Field(default=None, max_length=5000)
    is_verified_fact: bool = False

    @field_validator("source_url")
    @classmethod
    def safe_link(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith(("https://", "http://")):
            raise ValueError("Evidence links must use HTTP or HTTPS")
        return value


class Finding(BaseModel):
    label: str = Field(min_length=3, max_length=120)
    detail: str = Field(min_length=3, max_length=2000)
    severity: Literal["info", "low", "medium", "high", "critical"] = "info"
    evidence: str | None = Field(default=None, max_length=5000)
    source_url: str | None = None


class AgentResult(BaseModel):
    agent_name: str
    status: Literal["completed", "partial", "unavailable", "skipped", "failed"]
    summary: str
    findings: list[Finding] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)

    def as_dict(self) -> dict:
        return self.model_dump(mode="json")
