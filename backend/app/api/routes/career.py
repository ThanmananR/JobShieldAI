from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import settings
from app.database.session import get_db
from app.models import CareerAssessment, UploadedFile, User, VerificationRecord
from app.services.extraction import extract_docx_text, extract_pdf_text
from app.services.submissions import create_submission

router = APIRouter(prefix="/api/career", tags=["career assistance"])
SKILL_PATTERNS = {
    "python": (r"\bpython\b", "Python", "Programming languages"),
    "java": (r"\bjava\b", "Java", "Programming languages"),
    "c": (r"(?<!\w)c(?!\w|\+\+|#)", "C", "Programming languages"),
    "c++": (r"(?<!\w)c\+\+(?!\w)", "C++", "Programming languages"),
    "c#": (r"(?<!\w)c#(?!\w)", "C#", "Programming languages"),
    "rust": (r"\brust\b", "Rust", "Programming languages"),
    "ruby": (r"\bruby\b", "Ruby", "Programming languages"),
    "php": (r"\bphp\b", "PHP", "Programming languages"),
    "kotlin": (r"\bkotlin\b", "Kotlin", "Programming languages"),
    "swift": (r"\bswift\b", "Swift", "Programming languages"),
    "scala": (r"\bscala\b", "Scala", "Programming languages"),
    "bash": (r"\bbash\b", "Bash", "Operating systems and shells"),
    "powershell": (r"\bpowershell\b", "PowerShell", "Operating systems and shells"),
    "javascript": (r"\b(?:javascript|js)\b", "JavaScript", "Programming languages"),
    "typescript": (r"\b(?:typescript|ts)\b", "TypeScript", "Programming languages"),
    "go": (r"\b(?:golang|go)\b", "Go", "Programming languages"),
    "react": (r"\breact(?:\.js|js)?\b", "React", "Frameworks"),
    "node.js": (r"\bnode(?:\.js|js)\b", "Node.js", "Frameworks"),
    "fastapi": (r"\bfastapi\b", "FastAPI", "Frameworks"),
    "django": (r"\bdjango\b", "Django", "Frameworks"),
    "flask": (r"\bflask\b", "Flask", "Frameworks"),
    "spring boot": (r"\bspring\s+boot\b", "Spring Boot", "Frameworks"),
    "angular": (r"\bangular\b", "Angular", "Frameworks"),
    "vue": (r"\bvue(?:\.js|js)?\b", "Vue", "Frameworks"),
    "next.js": (r"\bnext(?:\.js|js)\b", "Next.js", "Frameworks"),
    "express": (r"\bexpress(?:\.js|js)?\b", "Express", "Frameworks"),
    "sql": (r"\bsql\b", "SQL", "Databases"),
    "postgresql": (r"\b(?:postgresql|postgres)\b", "PostgreSQL", "Databases"),
    "mysql": (r"\bmysql\b", "MySQL", "Databases"),
    "mongodb": (r"\bmongodb\b", "MongoDB", "Databases"),
    "redis": (r"\bredis\b", "Redis", "Databases"),
    "sqlite": (r"\bsqlite\b", "SQLite", "Databases"),
    "dynamodb": (r"\bdynamodb\b", "DynamoDB", "Databases"),
    "aws": (r"\b(?:aws|amazon web services)\b", "AWS", "Cloud and DevOps"),
    "azure": (r"\b(?:azure|microsoft azure)\b", "Azure", "Cloud and DevOps"),
    "gcp": (r"\b(?:gcp|google cloud(?: platform)?)\b", "Google Cloud", "Cloud and DevOps"),
    "docker": (r"\bdocker\b", "Docker", "Cloud and DevOps"),
    "kubernetes": (r"\b(?:kubernetes|k8s)\b", "Kubernetes", "Cloud and DevOps"),
    "linux": (r"\blinux\b", "Linux", "Cloud and DevOps"),
    "windows": (r"\bwindows\b", "Windows", "Operating systems and shells"),
    "terraform": (r"\bterraform\b", "Terraform", "Cloud and DevOps"),
    "jenkins": (r"\bjenkins\b", "Jenkins", "Cloud and DevOps"),
    "github actions": (r"\bgithub actions\b", "GitHub Actions", "Cloud and DevOps"),
    "ci/cd": (r"\bci\s*/\s*cd\b|continuous integration|continuous delivery", "CI/CD", "Cloud and DevOps"),
    "git": (r"\bgit\b", "Git", "Tools and practices"),
    "testing": (r"\b(?:testing|test automation|unit tests?)\b", "Testing", "Tools and practices"),
    "machine learning": (r"\b(?:machine learning|ml)\b", "Machine Learning", "Data and AI"),
    "deep learning": (r"\bdeep learning\b", "Deep Learning", "Data and AI"),
    "tensorflow": (r"\btensorflow\b", "TensorFlow", "Data and AI"),
    "pytorch": (r"\bpytorch\b", "PyTorch", "Data and AI"),
    "generative ai": (r"\bgenerative ai\b", "Generative AI", "Data and AI"),
    "large language models": (r"\b(?:large language models?|llms?)\b", "Large Language Models", "Data and AI"),
    "langchain": (r"\blangchain\b", "LangChain", "Data and AI"),
    "langgraph": (r"\blanggraph\b", "LangGraph", "Data and AI"),
    "algorithms": (r"\balgorithms?\b", "Algorithms", "Technical concepts"),
    "data structures": (r"\bdata structures?\b", "Data Structures", "Technical concepts"),
    "rest api": (r"\brest(?:ful)? apis?\b", "REST APIs", "Technical concepts"),
    "graphql": (r"\bgraphql\b", "GraphQL", "Technical concepts"),
    "selenium": (r"\bselenium\b", "Selenium", "Automation tools"),
    "data analysis": (r"\bdata analysis\b", "Data Analysis", "Data and AI"),
    "excel": (r"\bexcel\b", "Excel", "Data and AI"),
    "power bi": (r"\bpower\s*bi\b", "Power BI", "Data and AI"),
    "communication": (r"\bcommunication\b", "Communication", "Professional skills"),
    "project management": (r"\bproject management\b", "Project Management", "Professional skills"),
    "salesforce": (r"\bsalesforce\b", "Salesforce", "Platforms"),
    "html": (r"\bhtml5?\b", "HTML", "Web technologies"),
    "css": (r"\bcss3?\b", "CSS", "Web technologies"),
}
ROLE_PRIORITIES = {
    "backend": ("python", "java", "sql", "postgresql", "fastapi", "django", "aws", "docker", "git"),
    "software": ("python", "java", "javascript", "sql", "git", "testing", "aws", "docker"),
    "frontend": ("javascript", "typescript", "react", "html", "css", "git", "testing"),
    "data": ("python", "sql", "postgresql", "data analysis", "machine learning", "power bi", "excel"),
    "machine learning": ("python", "machine learning", "sql", "data analysis", "aws", "docker"),
}


def _skills(text: str) -> list[str]:
    import re
    return [skill for skill, (pattern, _, _) in SKILL_PATTERNS.items() if re.search(pattern, text, re.I)]


def _skill_groups(skills: list[str]) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for skill in skills:
        _, name, category = SKILL_PATTERNS[skill]
        groups.setdefault(category, []).append({"id": skill, "name": name, "source": "Detected in resume text"})
    return [{"category": category, "skills": items} for category, items in groups.items()]


def _assess(resume: str, job: str, role: str) -> dict:
    resume_skills = _skills(resume)
    import re
    required_section = re.search(r"(?ims)^\s*required\s+skills\s*[:\-]\s*(.*?)(?=^\s*preferred\s+skills\s*[:\-]|^\s*(?:responsibilities|qualifications|eligibility)\s*[:\-]|\Z)", job)
    preferred_section = re.search(r"(?ims)^\s*preferred\s+skills\s*[:\-]\s*(.*?)(?=^\s*(?:responsibilities|qualifications|eligibility)\s*[:\-]|\Z)", job)
    required_text = required_section.group(1) if required_section else job[:preferred_section.start()] if preferred_section else job
    required = _skills(required_text)
    preferred = _skills(preferred_section.group(1)) if preferred_section else []
    existing = [skill for skill in required if skill in resume_skills]
    missing = [skill for skill in required if skill not in resume_skills]
    years = []
    experience_re = re.compile(
        r"\b(?:work\s+|professional\s+|relevant\s+)?experience(?:\s+of)?\s*[:\-]\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b"
        r"|\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:work\s+|professional\s+|relevant\s+)?experience\b", re.I)
    for match in experience_re.finditer(resume):
        years.append(int(next(group for group in match.groups() if group is not None)))
    experience = max(years) if years else None
    strengths = []
    if resume_skills: strengths.append(f"Your resume mentions {len(resume_skills)} identifiable skills, including {', '.join(resume_skills[:6])}.")
    if experience is not None: strengths.append(f"The resume states up to {experience} years of experience; review the dates and role descriptions for accuracy.")
    if not strengths: strengths.append("No common skills or explicit years of experience were reliably identified. Add a clear skills section and dated role descriptions.")
    if missing:
        improvements = [f"Add resume evidence of {SKILL_PATTERNS[skill][1]} through a relevant project, course, or work example." for skill in missing[:5]]
    elif not job.strip():
        improvements = ["Add concise examples and measurable outcomes; provide a target job description for a meaningful gap comparison."]
    else:
        improvements = ["Add concise examples and measurable outcomes that support the listed skills."]
    priority = next((values for role_key, values in ROLE_PRIORITIES.items() if role_key in role.lower()), ())
    ordered_missing = sorted(missing, key=lambda skill: priority.index(skill) if skill in priority else len(priority) + required.index(skill))
    roadmap = [{"skill": skill, "display_name": SKILL_PATTERNS[skill][1], "priority": "Priority 1" if index == 0 else f"Priority {index + 1}",
                "step": f"Study {SKILL_PATTERNS[skill][1]} fundamentals, complete a small role-relevant project, then practice explaining your design decisions."}
               for index, skill in enumerate(ordered_missing[:8])]
    focus = (required or resume_skills or ["the role's core responsibilities"])[:4]
    technical = [f"Describe a project where you used {skill}. What problem did it solve and what tradeoffs did you make?" for skill in focus[:3]]
    technical.append(f"How would you approach a realistic task commonly assigned to a {role or 'candidate'}?")
    hr = ["Walk me through your background and why this role fits your next step.", "Tell me about a difficult team or project situation and how you handled it.", "What would you want to learn during your first 90 days?"]
    if not job.strip():
        eligibility_result, eligibility_explanation = "insufficient_job_requirements", "No job requirements were supplied, so eligibility criteria could not be identified."
    elif not required:
        eligibility_result, eligibility_explanation = "insufficient_identifiable_criteria", "The supplied job text contains no skills from the current comparison vocabulary. Review formal qualifications and requirements manually."
    else:
        eligibility_result = "partial_match" if missing else "skills_match"
        eligibility_explanation = "This compares only identifiable skills in the supplied text. Formal education, seniority, work authorization, and other criteria need explicit requirements and manual review."
    return {"resume_analysis": {"skills": resume_skills, "skills_by_category": _skill_groups(resume_skills), "experience_years_detected": experience,
                                 "experience_source": "Explicit duration text found in resume; dates and employment are not independently verified.",
                                 "strengths": strengths, "improvement_areas": improvements},
            "eligibility": {"comparison_available": bool(job.strip() and required), "result": eligibility_result,
                            "matched_criteria": existing, "missing_criteria": missing, "explanation": eligibility_explanation},
            "skill_gap": {"comparison_available": bool(job.strip() and required), "required_skills": required, "preferred_skills": preferred,
                          "existing_skills": existing, "missing_skills": missing, "roadmap": roadmap},
            "interview_preparation": {"role": role or "Target role", "technical_questions": technical, "hr_questions": hr, "guidance": "Prepare concise examples with context, your actions, and measurable outcomes. These practice prompts are generated from the provided role and skill text, not from a specific employer's interview bank."}}


@router.post("/analyze", status_code=201)
async def analyze_resume(file: UploadFile = File(...), job_description: str = Form(""), role_title: str = Form("Target role"),
                         db: Session = Depends(get_db), user: User = Depends(current_user)):
    filename = Path(file.filename or "resume").name[:255]
    ext = Path(filename).suffix.lower()
    if ext not in {".pdf", ".docx"}:
        raise HTTPException(status_code=415, detail="Upload a PDF or DOCX resume")
    data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if not data or len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File must be smaller than {settings.max_upload_mb} MB")
    if ext == ".pdf":
        if not data.startswith(b"%PDF-"): raise HTTPException(status_code=415, detail="The uploaded file is not a valid PDF")
        try: text = extract_pdf_text(data)
        except Exception: raise HTTPException(status_code=422, detail="The PDF resume could not be read")
        mime = "application/pdf"
    else:
        if not data.startswith(b"PK"): raise HTTPException(status_code=415, detail="The uploaded file is not a valid DOCX document")
        try: text = extract_docx_text(data)
        except Exception: raise HTTPException(status_code=422, detail="The DOCX resume could not be read safely")
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if len(text.strip()) < 30:
        raise HTTPException(status_code=422, detail="No readable resume text was found. Use a text based PDF or DOCX document.")
    record = create_submission(db, user.id, "resume", filename, text[:100_000], "text_extracted")
    upload_root = Path(settings.upload_dir).resolve()
    upload_root.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid4().hex}{ext}"
    target = (upload_root / stored).resolve()
    if upload_root not in target.parents: raise HTTPException(status_code=400, detail="Invalid upload path")
    target.write_bytes(data)
    db.add(UploadedFile(user_id=user.id, verification_id=record.id, original_filename=filename, stored_filename=stored, file_type=mime, file_size=len(data)))
    assessment = _assess(text, job_description[:20_000], role_title[:200])
    row = CareerAssessment(user_id=user.id, resume_verification_id=record.id, role_title=(role_title.strip() or "Target role")[:200], assessment=assessment)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "resume_id": record.id, "role_title": row.role_title, "created_at": row.created_at.isoformat(), **assessment}


@router.get("")
def career_history(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(CareerAssessment).where(CareerAssessment.user_id == user.id).order_by(CareerAssessment.created_at.desc()).limit(50)).all()
    return [{"id": row.id, "resume_id": row.resume_verification_id, "role_title": row.role_title, "created_at": row.created_at.isoformat(), **row.assessment} for row in rows]
