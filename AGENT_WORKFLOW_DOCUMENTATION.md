# Agent workflow

## Recruitment investigation

1. **Supervisor Agent** records the plan and skips checks whose input is absent.
2. **Job Analysis Agent** extracts fields and runs rule-based indicators; it can call the selected LLM for quote-grounded extraction and analysis.
3. **Company Verification Agent** reviews the submitted company/domain and any safely fetched public page. It distinguishes company details from proof that a specific job is genuine.
4. **Recruiter Verification Agent** reviews email/domain consistency and cautions that a personal email is not proof of fraud.
5. **Web Research Agent** uses Tavily for company/job searches or recruiter searches when contact details are present. Results retain title, URL, retrieval time and an unverified-source note; duplicate URLs are removed.
6. **Offer Letter Analysis Agent** runs only for offer submissions, extracts available terms and compares a linked job submission when present.
7. **Fraud Detection Agent** applies context-aware textual indicators.
8. **Risk Assessment Agent** deduplicates finding evidence, scores severity, computes evidence coverage/confidence, and returns recommendations.
9. **Supervisor Agent** consolidates and persists status, timestamps, findings, evidence and result metadata.

Specialists currently run concurrently after the plan. Missing checks are marked skipped; provider/search failures are unavailable or partial. No company, recruiter, or offer authenticity is claimed solely from names, formatting, or search snippets.

## Risk and evidence

Severity points are low 7, medium 15, high 28, and critical 40, capped at 100. Repeated findings with the same label and quoted evidence are counted once. A zero score means only that configured checks did not detect a listed indicator; it is not a genuine-job verdict. Confidence and evidence coverage are bounded and reported separately.

## Career coach

The resume workflow extracts text from PDF/DOCX, identifies skills from a maintained vocabulary, detects explicitly stated years of experience, and compares those terms with the supplied job description. It persists a user-scoped assessment containing strengths, improvement areas, matched/missing skills, a roadmap, and role/skill-based technical and HR practice prompts. If no job description is supplied, the result says eligibility criteria could not be identified.

## Failure behavior

Provider errors are stored as safe status messages without response bodies or keys. The configured alternate LLM is tried only after the primary fails and only if its key exists. Tavily timeout/error produces an unavailable research result; it does not create fabricated sources.
