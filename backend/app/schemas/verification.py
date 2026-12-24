from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class TextSubmission(BaseModel):
    content: str = Field(min_length=5, max_length=50000)

    @field_validator("content")
    @classmethod
    def trim_content(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Content must contain at least five non-space characters")
        return value


class UrlSubmission(BaseModel):
    url: str = Field(min_length=8, max_length=2048)

    @field_validator("url")
    @classmethod
    def trim_url(cls, value: str) -> str:
        return value.strip()


class VerificationResponse(BaseModel):
    id: int
    input_type: str
    original_input: str
    extracted_content: str | None
    verification_status: str
    processing_status: str
    related_verification_id: int | None = None
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}
