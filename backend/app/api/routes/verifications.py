from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from app.api.deps import current_user
from app.core.config import settings
from app.database.session import get_db
from app.models import User, VerificationRecord
from app.schemas.verification import VerificationResponse

router = APIRouter(prefix="/api/verifications", tags=["verifications"])


@router.get("", response_model=list[VerificationResponse])
def list_verifications(q: str | None = None, input_type: str | None = None, verification_status: str | None = None,
                       db: Session = Depends(get_db), user: User = Depends(current_user)):
    stmt = select(VerificationRecord).where(VerificationRecord.user_id == user.id)
    if q:
        stmt = stmt.where(VerificationRecord.original_input.ilike(f"%{q[:100]}%"))
    if input_type:
        stmt = stmt.where(VerificationRecord.input_type == input_type)
    if verification_status:
        stmt = stmt.where(VerificationRecord.verification_status == verification_status)
    return db.scalars(stmt.order_by(VerificationRecord.created_at.desc()).limit(200)).all()


@router.get("/{record_id}", response_model=VerificationResponse)
def get_verification(record_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    record = db.scalar(select(VerificationRecord).where(VerificationRecord.id == record_id, VerificationRecord.user_id == user.id))
    if not record:
        raise HTTPException(status_code=404, detail="Submission not found")
    return record


@router.delete("/{record_id}", status_code=204)
def delete_verification(record_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    record = db.scalar(select(VerificationRecord).options(selectinload(VerificationRecord.files)).where(VerificationRecord.id == record_id, VerificationRecord.user_id == user.id))
    if not record:
        raise HTTPException(status_code=404, detail="Submission not found")
    upload_root = Path(settings.upload_dir).resolve()
    for stored in record.files:
        target = (upload_root / stored.stored_filename).resolve()
        if upload_root in target.parents and target.exists():
            target.unlink()
    db.delete(record)
    db.commit()
