from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.session import Base


class VerificationRecord(Base):
    __tablename__ = "verification_records"
    __table_args__ = (Index("ix_verification_user_created", "user_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    related_verification_id: Mapped[int | None] = mapped_column(ForeignKey("verification_records.id", ondelete="SET NULL"), nullable=True, index=True)
    input_type: Mapped[str] = mapped_column(String(24))
    original_input: Mapped[str] = mapped_column(Text)
    extracted_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), default="submitted")
    processing_status: Mapped[str] = mapped_column(String(32), default="stored", server_default="stored")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    user: Mapped["User"] = relationship(back_populates="verifications")
    files: Mapped[list["UploadedFile"]] = relationship(back_populates="verification", cascade="all, delete-orphan")
    findings: Mapped[list["AgentFinding"]] = relationship(back_populates="verification", cascade="all, delete-orphan")


class UploadedFile(Base):
    __tablename__ = "uploaded_files"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    verification_id: Mapped[int] = mapped_column(ForeignKey("verification_records.id", ondelete="CASCADE"), index=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True)
    file_type: Mapped[str] = mapped_column(String(100))
    file_size: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    verification: Mapped[VerificationRecord] = relationship(back_populates="files")


class AgentFinding(Base):
    __tablename__ = "agent_findings"
    id: Mapped[int] = mapped_column(primary_key=True)
    verification_id: Mapped[int] = mapped_column(ForeignKey("verification_records.id", ondelete="CASCADE"), index=True)
    agent_name: Mapped[str] = mapped_column(String(100))
    execution_status: Mapped[str] = mapped_column(String(32))
    findings: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(nullable=True)
    risk_level: Mapped[str | None] = mapped_column(String(24), nullable=True)
    investigation_id: Mapped[int | None] = mapped_column(ForeignKey("investigations.id", ondelete="CASCADE"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    verification: Mapped[VerificationRecord] = relationship(back_populates="findings")
