from pathlib import Path
from uuid import uuid4
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import current_user
from app.core.config import settings
from app.database.session import get_db
from app.models import UploadedFile, User, VerificationRecord
from app.schemas.verification import TextSubmission, UrlSubmission, VerificationResponse
from app.services.extraction import extract_docx_text, extract_image_text, extract_pdf_text, tesseract_available
from app.services.submissions import create_submission

router = APIRouter(prefix="/api/scanner", tags=["scanner"])


@router.post("/text", response_model=VerificationResponse, status_code=201)
def scan_text(payload: TextSubmission, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return create_submission(db, user.id, "text", payload.content, payload.content)


@router.post("/url", response_model=VerificationResponse, status_code=201)
def scan_url(payload: UrlSubmission, db: Session = Depends(get_db), user: User = Depends(current_user)):
    parsed = urlparse(payload.url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or any(c.isspace() for c in payload.url):
        raise HTTPException(status_code=422, detail="Enter a valid http or https job posting URL")
    return create_submission(db, user.id, "url", payload.url, processing_status="saved_unchecked")


@router.post("/upload", response_model=VerificationResponse, status_code=201)
async def scan_upload(file: UploadFile = File(...), category: str = Query("job", pattern="^(job|offer)$"),
                      related_verification_id: int | None = Query(None),
                      db: Session = Depends(get_db), user: User = Depends(current_user)):
    if related_verification_id is not None:
        related = db.scalar(select(VerificationRecord).where(VerificationRecord.id == related_verification_id,
                                                              VerificationRecord.user_id == user.id))
        if category != "offer" or not related:
            raise HTTPException(status_code=422, detail="Choose an existing job submission from your account")
    filename = Path(file.filename or "upload").name[:255]
    ext = Path(filename).suffix.lower()
    allowed = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
    if ext not in allowed:
        raise HTTPException(status_code=415, detail="Upload a PDF, PNG, JPG, or WebP file")
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if not content or len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File must be smaller than {settings.max_upload_mb} MB")
    actual = file.content_type or ""
    if ext == ".pdf" and not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid PDF")
    if ext == ".docx" and not content.startswith(b"PK"):
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid DOCX document")
    if ext in {".png", ".jpg", ".jpeg", ".webp"} and not (content.startswith(b"\x89PNG") or content.startswith(b"\xff\xd8\xff") or content.startswith(b"RIFF") and content[8:12] == b"WEBP"):
        raise HTTPException(status_code=415, detail="The uploaded file does not match a supported image format")
    expected = allowed[ext]
    if actual not in {expected, "application/octet-stream"}:
        raise HTTPException(status_code=415, detail="File content type does not match its extension")
    extracted = None
    processing_status = "stored"
    if ext == ".pdf":
        try:
            extracted = extract_pdf_text(content) or None
            processing_status = "text_extracted" if extracted else ("no_text_found" if tesseract_available() else "ocr_unavailable")
        except Exception:
            raise HTTPException(status_code=422, detail="The PDF could not be read")
    elif ext == ".docx":
        try:
            extracted = extract_docx_text(content) or None
            processing_status = "text_extracted" if extracted else "no_text_found"
        except Exception:
            raise HTTPException(status_code=422, detail="The DOCX document could not be read safely")
    else:
        try:
            extracted = extract_image_text(content) or None
            processing_status = "ocr_extracted" if extracted else "ocr_no_text"
        except Exception:
            processing_status = "ocr_unavailable"
    input_type = "offer" if category == "offer" else ("pdf" if ext == ".pdf" else "docx" if ext == ".docx" else "image")
    record = create_submission(db, user.id, input_type, filename, extracted, processing_status, related_verification_id)
    stored_name = f"{uuid4().hex}{ext}"
    upload_root = Path(settings.upload_dir).resolve()
    upload_root.mkdir(parents=True, exist_ok=True)
    target = (upload_root / stored_name).resolve()
    if upload_root not in target.parents:
        raise HTTPException(status_code=400, detail="Invalid upload path")
    target.write_bytes(content)
    db.add(UploadedFile(user_id=user.id, verification_id=record.id, original_filename=filename, stored_filename=stored_name,
                        file_type=expected, file_size=len(content)))
    db.commit()
    db.refresh(record)
    return record
