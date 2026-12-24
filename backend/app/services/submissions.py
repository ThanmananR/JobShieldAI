from sqlalchemy.orm import Session
from app.models import VerificationRecord


def create_submission(db: Session, user_id: int, input_type: str, original_input: str,
                      extracted_content: str | None = None, processing_status: str = "stored",
                      related_verification_id: int | None = None) -> VerificationRecord:
    record = VerificationRecord(user_id=user_id, input_type=input_type, original_input=original_input,
                                extracted_content=extracted_content, verification_status="submitted",
                                processing_status=processing_status, related_verification_id=related_verification_id)
    db.add(record)
    db.commit()
    db.refresh(record)
    return record
