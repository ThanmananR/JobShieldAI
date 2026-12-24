from app.api.routes.career import _assess


def test_career_assessment_compares_actual_resume_and_role_skills():
    result = _assess("Python and SQL developer with 3 years experience", "Required: Python, SQL, AWS", "Backend Engineer")
    assert result["resume_analysis"]["skills"] == ["python", "sql"]
    assert result["resume_analysis"]["experience_years_detected"] == 3
    assert result["eligibility"]["matched_criteria"] == ["python", "sql"]
    assert result["eligibility"]["missing_criteria"] == ["aws"]
    assert result["skill_gap"]["roadmap"][0]["skill"] == "aws"
    assert any("Backend Engineer" in question for question in result["interview_preparation"]["technical_questions"])


def test_career_assessment_does_not_invent_formal_eligibility_without_job_text():
    result = _assess("Python developer", "", "Developer")
    assert result["eligibility"]["result"] == "insufficient_job_requirements"
    assert "could not be identified" in result["eligibility"]["explanation"]
    assert result["eligibility"]["comparison_available"] is False
    assert result["eligibility"]["matched_criteria"] == []
    assert result["eligibility"]["missing_criteria"] == []


def test_career_skill_detection_uses_boundaries_and_role_priorities():
    result = _assess("Experienced JavaScript developer with React", "Requirements: Java, AWS, React", "Backend Engineer")
    assert "javascript" in result["resume_analysis"]["skills"]
    assert "java" not in result["resume_analysis"]["skills"]
    assert result["eligibility"]["missing_criteria"] == ["java", "aws"]
    assert result["skill_gap"]["roadmap"][0]["skill"] == "java"
    assert result["resume_analysis"]["skills_by_category"]


def test_career_experience_ignores_graduation_and_degree_duration_but_keeps_explicit_years():
    result = _assess("Graduation year: 2027. Bachelor's degree duration: 4 years.", "", "Developer")
    assert result["resume_analysis"]["experience_years_detected"] is None
    explicit = _assess("Experience: 3 years in backend engineering.", "", "Developer")
    assert explicit["resume_analysis"]["experience_years_detected"] == 3


def test_career_separates_preferred_skills_from_required_skill_gaps():
    result = _assess("Python developer", "Required Skills: Python\nPreferred Skills: AWS, Docker", "Backend Engineer")
    assert result["skill_gap"]["required_skills"] == ["python"]
    assert result["skill_gap"]["preferred_skills"] == ["aws", "docker"]
    assert result["skill_gap"]["missing_skills"] == []
