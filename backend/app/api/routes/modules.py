from fastapi import APIRouter, Depends, HTTPException
from urllib.parse import urlparse
from sqlalchemy.orm import Session
from app.api.deps import current_user
from app.database.session import get_db
from app.models import User
from app.schemas.verification import VerificationResponse
from app.services.submissions import create_submission

router = APIRouter(prefix="/api", tags=["initial modules"])


@router.post("/company/check", response_model=VerificationResponse, status_code=201)
def company_check(payload: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    name = str(payload.get("company_name", "")).strip()
    if len(name) < 2 or len(name) > 200:
        raise HTTPException(status_code=422, detail="Company name must be between 2 and 200 characters")
    website = str(payload.get("website", "")).strip()
    if website:
        parsed = urlparse(website)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise HTTPException(status_code=422, detail="Enter a valid http or https company website")
    return create_submission(db, user.id, "company", f"Company: {name}" + (f"\nWebsite: {website}" if website else ""))


@router.post("/recruiter/check", response_model=VerificationResponse, status_code=201)
def recruiter_check(payload: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    name = str(payload.get("name", "")).strip()
    contact = str(payload.get("email_or_phone", "")).strip()
    if len(name) < 2 or len(name) > 200 or len(contact) > 320:
        raise HTTPException(status_code=422, detail="Enter a recruiter name and a valid contact detail")
    return create_submission(db, user.id, "recruiter", f"Recruiter: {name}" + (f"\nContact: {contact}" if contact else ""))
