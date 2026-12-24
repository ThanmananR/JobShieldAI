from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, func, Index
from sqlalchemy.orm import Mapped, mapped_column
from app.database.session import Base


class CareerAssessment(Base):
    __tablename__ = "career_assessments"
    __table_args__ = (Index("ix_career_assessment_user_created", "user_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    resume_verification_id: Mapped[int] = mapped_column(ForeignKey("verification_records.id", ondelete="CASCADE"), index=True)
    role_title: Mapped[str] = mapped_column(String(200), default="Target role")
    assessment: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
