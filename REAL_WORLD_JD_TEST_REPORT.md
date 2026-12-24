# Real World Job Description Validation Report

**Final run date:** 2026-12-24

**Execution:** authenticated FastAPI submissions, actual background worker and LangGraph agents, Gemini and Tavily; all records isolated in `jobshield_test_codex_bd543940b8`.

**Database safety:** `DATABASE_URL` and `TEST_DATABASE_URL` were set to the dedicated test database before importing the application. No application database or historical investigation was used.

## Final official-listing runs

Four official listings were each submitted through the application’s URL scanner and investigation workflow. All four final runs completed, and the final persisted agent records were inspected read-only in the isolated test database. Test database IDs 1–4 are disposable E2E rows and do not refer to historical application investigations.

| Test DB ID | Official listing | Extracted/verified result | Final result |
| --- | --- | --- | --- |
| 1 | Amazon SDE I Intern, ID `10572995` ([Amazon Jobs](https://www.amazon.jobs/en/jobs/10572995/sde-i-intern-amazon-university-talent-acquisition)) | Company and submitted listing ID matched; exact listing match confirmed. Experience remained unspecified. | Completed; risk score 0/100 (`low_risk`); Gemini Job Analysis completed. |
| 2 | Amazon Data Scientist-1 Intern, ID `10512030` ([Amazon Jobs](https://www.amazon.jobs/en/jobs/10512030/data-scientist-1-intern-jan-2027-6-months-amazon-university-talent-acquisition)) | Company and submitted listing ID matched; exact listing match confirmed. Experience remained unspecified. | Completed; risk score 0/100 (`low_risk`); Gemini Job Analysis completed. |
| 3 | Oracle Software Developer Engineer, ID `352946` ([Oracle Careers](https://careers.oracle.com/en/sites/jobsearch/job/352946)) | Official requisition content retrieved through Oracle’s public candidate requisition API using the SSRF-protected fetch path. ID, company, title and Bengaluru location matched; extracted experience was `0 to 2+ years`; exact listing match confirmed. | Completed; risk score 0/100 (`low_risk`); Gemini Job Analysis completed. |
| 4 | Oracle Application Solution Developer 2, ID `353801` ([Oracle Careers](https://careers.oracle.com/en/sites/jobsearch/job/353801)) | Official requisition content retrieved through Oracle’s public candidate requisition API using the SSRF-protected fetch path. ID, company, title and Bengaluru location matched; extracted experience was `3 to 5+ years`; exact listing match confirmed. | Completed; risk score 0/100 (`low_risk`); Gemini Job Analysis completed. |

The Oracle page shell itself returned only six characters. The new Oracle adapter retrieved the corresponding official public requisition JSON through the existing URL safety controls, verified the returned requisition ID against the requested ID, and extracted the public description and requisition fields. The live E2E run then recorded `exact_match_confirmed` for both IDs. Oracle’s `Years` requisition flex field is preserved as explicit experience evidence.

## Agents, providers and persistence

- **Gemini:** Job Analysis completed on all four final live runs using `gemini-3.1-flash-lite`. A provider error occurred during an earlier iteration, but later focused and four-listing runs succeeded. This makes the earlier error non-reproducible in the final run; provider quota/network reliability remains external to the code.
- **Tavily:** web research executed in the real workflow. Oracle results are checked against exact IDs and listing details before being accepted as direct evidence.
- **Company Verification:** completed on all four; outcomes were `Partially Verified`. Exact job-listing evidence does not authenticate domain ownership, legal registration or hiring authority.
- **Recruiter Verification:** skipped on all four because no usable, attributable recruiter contact was available from the submitted listing or relevant research. Oracle’s official API records did not provide an external recruiter name/email. The previously observed accommodation mailbox is excluded by the recruitment-context filter.
- **Risk Assessment:** completed on all four. Persisted scores were 0/100. Each report retained a company identity caveat as a low-risk screening finding; no unrelated full-time or age text was treated as fraud evidence.
- **Evidence and exports:** the E2E script asserted report and history/dashboard score agreement, JSON score agreement and valid PDF output containing the report score for each submission. Agent executions, report evidence and the exact-match state were persisted in the isolated database.
- **Offer Letter Analysis:** correctly skipped because these were job postings, not offer letters. No authentic offer letter was available for a live-provider test.

## Root causes fixed in this final cycle

Two reproducible extraction/validation gaps were found and corrected:

1. Oracle career pages returned a JavaScript shell, so the safe fetcher could not see listing content. A narrowly host/path-allowlisted Oracle public requisition API fallback now uses the SSRF-protected fetcher and verifies the exact returned ID.
2. Oracle’s experience band was stored in a requisition flex field, which the extractor ignored. The `Years` value now reaches Job Analysis as explicit experience evidence; regressions cover both tested bands.

The earlier Gemini provider error was not reproducible in the latest focused or full four-listing runs. It is documented as an intermittent external provider limitation rather than claimed as a code fix.

## Remaining verification limits

- Browser automation could not initialize in this environment, so no real browser screenshots, interactive workflows, viewport checks or browser console results are claimed. See [TEST_REPORT.md](TEST_REPORT.md).
- No genuine offer letter or official listing containing explicit candidate fees/unpaid compensation was part of the four selected live sources; those behaviors rely on automated regression coverage, not this E2E run.
- Live provider success is observed for this run, not a guarantee against future rate limits or network/provider outages.

No deployment or GitHub push occurred.
