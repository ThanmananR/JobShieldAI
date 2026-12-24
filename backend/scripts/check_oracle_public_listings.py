"""Read-only metadata check of Oracle's public Candidate Experience API."""
import json
import sys

import httpx

HOST = "eeho.fa.us2.oraclecloud.com"
SITE = "jobsearch"
ENDPOINT = f"https://{HOST}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails"

results = []
for job_id in ("352946", "353801"):
    try:
        response = httpx.get(ENDPOINT, params={
            "expand": "all", "onlyData": "true",
            "finder": f"ById;Id={job_id},siteNumber={SITE}",
        }, timeout=15)
        response.raise_for_status()
        items = (response.json().get("items") or [])
        row = items[0] if items else {}
        description = "\n".join(row.get(field) or "" for field in (
            "ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr"))
        results.append({"requested_job_id": job_id, "http_status": response.status_code,
                        "result_count": len(items), "returned_job_id": str(row.get("Id") or "") or None,
                        "field_names": sorted(row.keys()),
                        "title": row.get("Title"), "location": row.get("PrimaryLocation"),
                        "posted_at": row.get("ExternalPostedStartDate"),
                        "job_related_fields": {key: value for key, value in row.items()
                                               if any(term in key.casefold() for term in ("year", "experience", "level", "category", "function", "jobtype"))
                                               and isinstance(value, (str, int, float, bool, type(None)))},
                        "experience_flex_fields": [item for item in row.get("requisitionFlexFields", [])
                                                   if any(term in json.dumps(item).casefold() for term in ("year", "experience"))],
                        "public_contact_fields_present": {key: bool(row.get(key))
                                                           for key in ("ExternalContactName", "ExternalContactEmail")},
                        "description_chars": len(description)})
    except Exception as error:
        results.append({"requested_job_id": job_id, "error_type": type(error).__name__})
print(json.dumps({"source_host": HOST, "site": SITE, "results": results}, ensure_ascii=False))
