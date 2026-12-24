def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_registration_login_and_me(client):
    created = client.post("/api/auth/register", json={"full_name":"First User", "email":"first@example.com", "password":"long-test-password"})
    assert created.status_code == 201
    assert "hashed_password" not in created.text
    login = client.post("/api/auth/login", json={"email":"first@example.com", "password":"long-test-password"})
    assert login.status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization":f"Bearer {login.json()['access_token']}"}).status_code == 200


def test_invalid_login_and_protected_route(client):
    client.post("/api/auth/register", json={"full_name":"First User", "email":"first@example.com", "password":"long-test-password"})
    assert client.post("/api/auth/login", json={"email":"first@example.com", "password":"wrong-password"}).status_code == 401
    assert client.get("/api/verifications").status_code == 401


def test_submit_list_and_delete_own_record(client, account):
    headers=account["headers"]
    created=client.post("/api/scanner/text", headers=headers, json={"content":"A recruitment message for a software engineer role."})
    assert created.status_code == 201
    record_id=created.json()["id"]
    assert created.json()["verification_status"] == "submitted"
    assert len(client.get("/api/verifications", headers=headers).json()) == 1
    assert client.delete(f"/api/verifications/{record_id}", headers=headers).status_code == 204


def test_upload_rejects_invalid_file(client, account):
    response=client.post("/api/scanner/upload", headers=account["headers"], files={"file":("bad.exe",b"nope","application/octet-stream")})
    assert response.status_code == 415


def test_upload_extracts_docx_offer_content(client, account):
    from io import BytesIO
    from docx import Document
    document = Document()
    document.add_paragraph("Company: Marigold Systems")
    document.add_paragraph("Salary: ₹25,000 per month")
    stream = BytesIO(); document.save(stream)
    uploaded = client.post("/api/scanner/upload", headers=account["headers"], params={"category": "offer"},
        files={"file": ("offer.docx", stream.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert uploaded.status_code == 201
    assert uploaded.json()["processing_status"] == "text_extracted"
    detail = client.get(f"/api/verifications/{uploaded.json()['id']}", headers=account["headers"])
    assert "Salary: ₹25,000 per month" in detail.json()["extracted_content"]


def test_scanned_pdf_upload_reports_ocr_result_or_missing_tesseract(client, account):
    from io import BytesIO
    from PIL import Image, ImageDraw, ImageFont
    import pymupdf
    from app.services.extraction import tesseract_available
    image = Image.new("RGB", (1200, 250), "white")
    draw = ImageDraw.Draw(image)
    font_path = "C:/Windows/Fonts/arial.ttf"
    font = ImageFont.truetype(font_path, 54) if __import__("os").path.exists(font_path) else ImageFont.load_default(size=54)
    draw.text((35, 75), "Company: Raster Scan Employer", fill="black", font=font)
    raster = BytesIO(); image.save(raster, format="PNG")
    document = pymupdf.open(); page = document.new_page(width=600, height=125)
    page.insert_image(page.rect, stream=raster.getvalue())
    contents = document.tobytes(); document.close()
    uploaded = client.post("/api/scanner/upload", headers=account["headers"], files={
        "file": ("scanned.pdf", contents, "application/pdf")})
    assert uploaded.status_code == 201, uploaded.text
    if tesseract_available():
        assert uploaded.json()["processing_status"] == "text_extracted"
        assert "Raster Scan Employer" in uploaded.json()["extracted_content"]
        started = client.post(f"/api/investigations/verification/{uploaded.json()['id']}", headers=account["headers"])
        assert started.status_code == 202
        import asyncio
        from app.agents.runner import execute_investigation
        asyncio.run(execute_investigation(started.json()["id"]))
        report = client.get(f"/api/investigations/{started.json()['id']}", headers=account["headers"])
        assert report.status_code == 200
        assert report.json()["job_information"]["company_name"] == "Raster Scan Employer"
    else:
        assert uploaded.json()["processing_status"] == "ocr_unavailable"


def test_user_data_isolation(client, account):
    own=client.post("/api/scanner/text",headers=account["headers"],json={"content":"Private role description content"}).json()
    second=client.post("/api/auth/register",json={"full_name":"Second User","email":"second@example.com","password":"long-test-password"}).json()
    second_headers={"Authorization":f"Bearer {second['access_token']}"}
    assert client.get(f"/api/verifications/{own['id']}",headers=second_headers).status_code == 404
    assert client.get("/api/verifications",headers=second_headers).json() == []


def test_investigation_graph_persists_agent_activity_and_report(client, account):
    import asyncio
    from app.agents.runner import execute_investigation
    headers = account["headers"]
    submission = client.post("/api/scanner/text", headers=headers, json={
        "content":"Company: Northwind Careers\nJob title: Analyst\nPay a processing fee before your interview. Contact jobs@gmail.com."})
    assert submission.status_code == 201
    started = client.post(f"/api/investigations/verification/{submission.json()['id']}", headers=headers)
    assert started.status_code == 202
    asyncio.run(execute_investigation(started.json()["id"]))
    report = client.get(f"/api/investigations/{started.json()['id']}", headers=headers)
    assert report.status_code == 200
    body = report.json()
    assert body["status"] in {"completed", "partial"}
    assert len(body["agents"]) == 8
    assert any(agent["agent_name"] == "Supervisor Agent" and agent["status"] == "completed" for agent in body["agents"])
    assert any(agent["agent_name"] == "Web Research Agent" and agent["status"] == "unavailable" for agent in body["agents"])
    assert any(item["source_excerpt"] == "Pay a processing fee before your interview." for item in body["evidence"])
    assert body["risk_category"] in {"medium_risk", "high_risk", "critical_risk", "insufficient_evidence", "low_risk"}
    assert body["job_information"]["company_name"] == "Northwind Careers"
    assert "not proof" in body["verification_limitations"][0]
    pdf = client.get(f"/api/investigations/{started.json()['id']}/download/pdf", headers=headers)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    import pymupdf
    pdf_doc = pymupdf.open(stream=pdf.content, filetype="pdf")
    assert f"Score: {body['risk_score']}" in pdf_doc[0].get_text()
    pdf_doc.close()
    exported = client.get(f"/api/investigations/{started.json()['id']}/download", headers=headers).json()
    assert exported["id"] == started.json()["id"]
    assert exported["risk_score"] == body["risk_score"]
    assert exported["risk_indicators"] == body["risk_indicators"]
    history = client.get("/api/investigations", headers=headers).json()
    dashboard_row = next(item for item in history if item["id"] == started.json()["id"])
    assert dashboard_row["risk_score"] == body["risk_score"]
    assert dashboard_row["risk_category"] == body["risk_category"]


def test_company_name_without_url_persists_company_verification_and_evidence(client, account, monkeypatch):
    from app.agents import specialists
    from app.agents.types import EvidenceItem
    from app.api import routes
    monkeypatch.setattr(routes.investigations, "allow_investigation", lambda user_id, limit: True)
    monkeypatch.setattr(specialists, "fetch_public_page", lambda url: {"status":"completed", "final_url":url,
        "text":"Company profile. Recruiter contact careers@oasisinfobyte.example. Phone: +1 415 555 0198."})
    async def search(query, submitted_domain=None, company_name="", job_title=""):
        return [EvidenceItem(evidence_type="public_search",
            statement="Source category: Possible official company source; ownership not authenticated. Relevance: High relevance (0.9). Search result is unverified.",
            source_title="Oasis Infobyte company information", source_url="https://oasisinfobyte.example/about",
            source_excerpt="Public profile and company careers references.", is_verified_fact=False)], "completed"
    monkeypatch.setattr(specialists, "search_public_evidence", search)
    headers = account["headers"]
    submission = client.post("/api/scanner/text", headers=headers, json={"content":
        "Company: Oasis Infobyte\nJob title: Python Developer"})
    assert submission.status_code == 201
    started = client.post(f"/api/investigations/verification/{submission.json()['id']}", headers=headers)
    assert started.status_code == 202
    report = client.get(f"/api/investigations/{started.json()['id']}", headers=headers).json()
    company = next(agent for agent in report["agents"] if agent["agent_name"] == "Company Verification Agent")
    assert company["status"] == "completed"
    assert company["result"]["metadata"]["verification_outcome"] == "Partially Verified"
    assert company["result"]["metadata"]["website_ownership_status"] == "not_independently_verified"
    assert report["company_information"]["website_display_status"] == "Website found – ownership not independently verified."
    assert any(item["agent_name"] == "Company Verification Agent" and item["evidence_type"] == "public_search"
               for item in report["evidence"])
    assert "Company Verification Agent" in company["result"]["agent_name"]
    recruiter = next(agent for agent in report["agents"] if agent["agent_name"] == "Recruiter Verification Agent")
    assert recruiter["status"] == "completed"
    assert recruiter["result"]["metadata"]["recruiter_emails"] == ["careers@oasisinfobyte.example"]
    assert "+1 415 555 0198" in recruiter["result"]["metadata"]["recruiter_phones"]
    assert report["job_information"]["payment_status"] == "not_stated"
    assert not any(item["label"] == "Recruitment payment request" for item in report["risk_indicators"])


def test_investigation_19_regression_persists_expected_job_and_compensation(client, account, monkeypatch):
    import asyncio
    from app.agents import specialists
    from app.agents.runner import execute_investigation
    from app.agents.types import EvidenceItem
    from app.api import routes
    from app.agents import runner

    monkeypatch.setattr(routes.investigations, "allow_investigation", lambda user_id, limit: True)
    monkeypatch.setattr(runner, "fetch_public_page", lambda url: {"status":"completed", "final_url":url,
        "text":"Amazon jobs public page. Software development intern opportunity."})
    async def search(query, submitted_domain=None, company_name="", job_title=""):
        return [EvidenceItem(evidence_type="public_search", statement="Unverified public job claim. Relevance: Medium relevance (0.7).",
            source_title="Amazon internship listing", source_url="https://jobs.example/amazon", source_excerpt="SDE Intern job listing.")], "completed"
    monkeypatch.setattr(specialists, "search_public_evidence", search)
    source = ("Company: Amazon\nJob title: SDE Intern\nJob ID: 10541345\nInternship Duration: 6 months\n"
              "Compensation:\nInternship is a paid opportunity.\nExact stipend amount: Not specified.\n"
              "Application Fee: Not specified.\nRecruitment Email: Not specified in the referenced job description.\n"
              "Recruiter Name: Not specified.\nOfficial Website:\nhttps://atoz.amazon/en-gb/jobs/job/10541345")
    headers = account["headers"]
    submission = client.post("/api/scanner/text", headers=headers, json={"content":source})
    assert submission.status_code == 201
    started = client.post(f"/api/investigations/verification/{submission.json()['id']}", headers=headers)
    asyncio.run(execute_investigation(started.json()["id"]))
    report = client.get(f"/api/investigations/{started.json()['id']}", headers=headers).json()
    assert report["status"] in {"completed", "partial"}
    assert report["job_information"]["job_id"] == "10541345"
    assert "salary" not in report["job_information"]
    assert report["job_information"]["compensation_status"] == "paid_amount_undisclosed"
    assert report["job_information"]["payment_status"] == "not_stated"
    assert "recruiter_name" not in report["job_information"]
    assert report["risk_score"] is not None
    assert all(item["points"] == 0 for item in report["risk_indicators"])
    assert not any(item["label"] in {"Recruitment payment request", "Unpaid internship", "Missing Official Website"}
                   for item in report["risk_indicators"])
    assert len(report["evidence"]) > 0


def test_investigation_20_related_amazon_listing_is_not_direct_verification(client, account, monkeypatch):
    import asyncio
    from app.agents import specialists, runner
    from app.agents.runner import execute_investigation
    from app.agents.types import EvidenceItem
    from app.api import routes
    monkeypatch.setattr(routes.investigations, "allow_investigation", lambda user_id, limit: True)
    monkeypatch.setattr(runner, "fetch_public_page", lambda url: {"status":"completed", "final_url":url, "text":"Amazon public careers page."})
    async def search(query, submitted_domain=None, company_name="", job_title=""):
        return [EvidenceItem(evidence_type="public_search",
            statement="Source category: Possible official careers source; hostname/name match only, ownership not authenticated. Relevance: High relevance (0.95). Search result is unverified. Retrieved at 2026-12-23T12:00:00+00:00.",
            source_title="Software Development Engineer Intern - Job ID: 10590270 | Amazon.jobs",
            source_url="https://www.amazon.jobs/en/jobs/10590270/software-development-engineer-intern",
            source_excerpt="Company: Amazon\nJob Title: Software Development Engineer (SDE) Intern\nJob ID: 10590270\nLocation: India")], "completed"
    monkeypatch.setattr(specialists, "search_public_evidence", search)
    source = ("Company: Amazon\nJob Title: Software Development Engineer (SDE) Intern\nJob ID: 10541345\n"
              "Location: India\nInternship Duration: 6 months\nApplication Fee: Not specified.\n"
              "Recruiter Name: Not specified.\nRecruitment Email: Not specified.\nOfficial Website: https://www.amazon.jobs/")
    headers = account["headers"]
    submission = client.post("/api/scanner/text", headers=headers, json={"content":source})
    assert submission.status_code == 201
    started = client.post(f"/api/investigations/verification/{submission.json()['id']}", headers=headers)
    asyncio.run(execute_investigation(started.json()["id"]))
    report = client.get(f"/api/investigations/{started.json()['id']}", headers=headers).json()
    assert report["job_information"]["job_id"] == "10541345"
    assert report["job_information"]["experience"] is None
    assert report["job_information"]["experience_status"] == "not_specified"
    assert report["company_information"]["submitted_job_id"] == "10541345"
    assert report["company_information"]["discovered_job_ids"] == ["10590270"]
    assert report["company_information"]["exact_match"] == "no"
    assert report["company_information"]["job_listing_verification_status"] == "exact_submitted_listing_not_confirmed"
    check = next(item for item in report["company_information"]["job_listing_checks"] if item["job_id"] == "10590270")
    assert check["direct_verification_evidence"] is False
    assert check["relationship"] == "related_but_different_listing"
    assert check["source_url"].endswith("10590270/software-development-engineer-intern")
    recruiter = report["recruiter_information"]
    assert recruiter["execution_status"] == "skipped"
    assert recruiter["name"] is None and recruiter["email_count"] == 0
    assert "not provided in the submission or independently found" in recruiter["explanation"].lower()
    assert report["risk_score"] == 0 and report["risk_category"] == "low_risk"
    assert report["status"] == "completed"
    history_row = next(row for row in client.get("/api/investigations", headers=headers).json() if row["id"] == report["id"])
    assert history_row["job_id"] == "10541345" and history_row["discovered_job_ids"] == ["10590270"]
    assert history_row["exact_match"] == "no"
    exported = client.get(f"/api/investigations/{report['id']}/download", headers=headers).json()
    assert exported["company_information"] == report["company_information"]
    assert exported["recruiter_information"] == report["recruiter_information"]
    assert exported["experience_information"] == report["experience_information"]
    pdf = client.get(f"/api/investigations/{report['id']}/download/pdf", headers=headers)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    import pymupdf
    document = pymupdf.open(stream=pdf.content, filetype="pdf")
    text = "\n".join(page.get_text() for page in document)
    assert "10541345" in text and "10590270" in text
    assert "not specified" in text.lower()
    document.close()


def test_investigation_is_user_scoped(client, account):
    submission = client.post("/api/scanner/text", headers=account["headers"], json={"content":"A software role based in Pune"}).json()
    started = client.post(f"/api/investigations/verification/{submission['id']}", headers=account["headers"])
    other = client.post("/api/auth/register", json={"full_name":"Other User", "email":"other-investigation@example.com", "password":"long-test-password"}).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    assert client.get(f"/api/investigations/{started.json()['id']}", headers=other_headers).status_code == 404


def test_url_investigation_rejects_local_target_without_fetching_it(client, account):
    import asyncio
    from app.agents.runner import execute_investigation
    headers = account["headers"]
    submission = client.post("/api/scanner/url", headers=headers, json={"url": "http://127.0.0.1/private"})
    assert submission.status_code == 201
    started = client.post(f"/api/investigations/verification/{submission.json()['id']}", headers=headers)
    asyncio.run(execute_investigation(started.json()["id"]))
    report = client.get(f"/api/investigations/{started.json()['id']}", headers=headers).json()
    company = next(agent for agent in report["agents"] if agent["agent_name"] == "Company Verification Agent")
    assert company["status"] == "skipped"
    assert "no company name" in company["result"]["summary"].lower()


def test_url_submission_routes_agents_from_fetched_job_content(client, account, monkeypatch):
    import asyncio
    from app.agents import runner
    from app.agents.runner import execute_investigation
    monkeypatch.setattr(runner, "fetch_public_page", lambda url: {"status":"completed", "final_url":url,
        "text":"Company: Example Corp\nJob Title: Backend Engineer\nJob ID: EX-2048\nLocation: Remote\n"
              "Required Skills: Python, PostgreSQL\nNo payment information is available."})
    submission = client.post("/api/scanner/url", headers=account["headers"], json={"url":"https://jobs.example.test/jobs/EX-2048"})
    assert submission.status_code == 201
    started = client.post(f"/api/investigations/verification/{submission.json()['id']}", headers=account["headers"])
    assert started.status_code == 202
    asyncio.run(execute_investigation(started.json()["id"]))
    report = client.get(f"/api/investigations/{started.json()['id']}", headers=account["headers"]).json()
    agents = {item["agent_name"]:item for item in report["agents"]}
    assert report["job_information"]["company_name"] == "Example Corp"
    assert report["job_information"]["job_id"] == "EX-2048"
    assert report["submission"]["processing_status"] == "text_extracted"
    assert "Job Title: Backend Engineer" in report["submission"]["extracted_content"]
    assert agents["Job Analysis Agent"]["status"] == "completed"
    assert agents["Fraud Detection Agent"]["status"] == "completed"
    assert agents["Company Verification Agent"]["status"] == "completed"
    assert report["job_information"]["payment_status"] == "not_stated"


def test_url_job_id_is_preserved_when_career_page_is_client_rendered(client, account, monkeypatch):
    import asyncio
    from app.agents import runner
    from app.agents.runner import execute_investigation
    monkeypatch.setattr(runner, "fetch_public_page", lambda url: {"status":"completed", "final_url":url,
        "text":"Oracle careers application shell"})
    submission = client.post("/api/scanner/url", headers=account["headers"],
                             json={"url":"https://careers.oracle.com/en/sites/jobsearch/job/352946"})
    assert submission.status_code == 201
    started = client.post(f"/api/investigations/verification/{submission.json()['id']}", headers=account["headers"])
    asyncio.run(execute_investigation(started.json()["id"]))
    report = client.get(f"/api/investigations/{started.json()['id']}", headers=account["headers"]).json()
    assert report["job_information"]["job_id"] == "352946"
    assert report["company_information"]["submitted_job_id"] == "352946"
    company = next(agent for agent in report["agents"] if agent["agent_name"] == "Company Verification Agent")
    assert company["status"] in {"skipped", "completed"}
    if company["status"] == "completed":
        assert company["result"]["metadata"]["submitted_job_id"] == "352946"
        assert company["result"]["metadata"]["job_listing_verification_status"] != "exact_match_confirmed"


def test_career_resume_upload_analysis_persists_and_is_user_scoped(client, account):
    from io import BytesIO
    from docx import Document
    stream = BytesIO(); document = Document()
    document.add_paragraph("Python and SQL developer with 3 years experience")
    document.save(stream)
    response = client.post("/api/career/analyze", headers=account["headers"], data={
        "role_title": "Backend Engineer", "job_description": "Required skills: Python, SQL, AWS"},
        files={"file": ("resume.docx", stream.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert response.status_code == 201, response.text
    assessment = response.json()
    assert assessment["resume_analysis"]["experience_years_detected"] == 3
    assert assessment["skill_gap"]["missing_skills"] == ["aws"]
    assert assessment["interview_preparation"]["technical_questions"]
    history = client.get("/api/career", headers=account["headers"])
    assert history.status_code == 200 and history.json()[0]["id"] == assessment["id"]
    stranger = client.post("/api/auth/register", json={"full_name":"Career Stranger", "email":"career-stranger@example.com", "password":"long-test-password"}).json()
    assert client.get("/api/career", headers={"Authorization":f"Bearer {stranger['access_token']}"}).json() == []


def test_high_risk_alert_persists_actions_and_avoids_duplicate_per_investigation(client, account):
    import asyncio
    from app.agents.runner import execute_investigation
    headers = account["headers"]
    submission = client.post("/api/scanner/text", headers=headers, json={"content":
        "Company: Northwind Careers\nJob title: Analyst\nA registration fee and security deposit are required before joining."})
    started = client.post(f"/api/investigations/verification/{submission.json()['id']}", headers=headers)
    assert started.status_code == 202
    investigation_id = started.json()["id"]
    asyncio.run(execute_investigation(investigation_id))
    report = client.get(f"/api/investigations/{investigation_id}", headers=headers).json()
    assert report["risk_category"] in {"high_risk", "critical_risk"}
    alerts = client.get("/api/investigations/alerts/current", headers=headers).json()
    assert len(alerts) == 1 and alerts[0]["investigation_id"] == investigation_id
    assert "main_reasons" in alerts[0] and "risk_score" in alerts[0]
    assert client.post(f"/api/investigations/alerts/{alerts[0]['id']}/read", headers=headers).json()["read"] is True
    assert client.post(f"/api/investigations/alerts/{alerts[0]['id']}/resolve", headers=headers).json()["resolved"] is True
    evidence_count = len(report["evidence"])
    asyncio.run(execute_investigation(investigation_id))
    rerun_report = client.get(f"/api/investigations/{investigation_id}", headers=headers).json()
    assert len(rerun_report["evidence"]) == evidence_count
    alerts = client.get("/api/investigations/alerts/current", headers=headers).json()
    assert len(alerts) == 1
    assert alerts[0]["read"] and alerts[0]["resolved"]
