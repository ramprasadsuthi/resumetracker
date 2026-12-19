from app.services.scoring_engine import score_candidate
from app.services.resume_parser import parse_resume

def test_scoring_exposes_skills_and_normalized_contributions():
    profile={"technical_skills":["Java","Selenium"],"total_experience_years":3,"projects":[{"name":"Test framework"}],"education":[{"degree":"BSc"}],"evidence":{"Java":"Built Java services"}}
    job={"mandatory_skills":["Java","TestNG"],"optional_skills":["Selenium"],"min_experience":2,"max_experience":5,"weights":{"skills":50,"experience":25,"projects":15,"education":10}}
    result=score_candidate(profile,job)
    assert result["matched_skills"]==["Java","Selenium"]
    assert result["missing_skills"]==["TestNG"]
    related=score_candidate({"technical_skills":["Playwright"]},{"mandatory_skills":["Selenium"],"optional_skills":[]})
    assert related["missing_skills"]==["Selenium"]
    assert related["related_skills"][0]["related_candidate_skills"]==["Playwright"]
    assert result["mandatory_coverage"]==50
    assert 0<=result["score"]<=100
    assert result["evidence"][0]["snippet"]=="Built Java services"
    senior=score_candidate({"technical_skills":["Java","TestNG","Selenium"],"total_experience_years":9,"projects":[{},{}],"education":[{"degree":"Bachelor of Science"}]},{**job,"education":"Bachelor's degree"})
    assert senior["raw_scores"]["experience"]==100
    assert senior["raw_scores"]["education"]==50

def test_parser_does_not_require_live_ai_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY",raising=False)
    profile=parse_resume("Alex Morgan\nalex@example.com\n+1 555 867 5309\n3 years experience with Python, SQL and FastAPI")
    assert profile.email=="alex@example.com"
    assert profile.total_experience_years==3
    assert "Python" in profile.technical_skills

