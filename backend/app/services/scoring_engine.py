import re

def score_candidate(profile: dict, job: dict) -> dict:
    skills = profile.get("technical_skills", []) + profile.get("tools", []) + profile.get("programming_languages", []) + profile.get("frameworks", [])
    normalized = {re.sub(r"[^a-z0-9+#.]", "", s.lower()) for s in skills}
    mandatory, optional = job.get("mandatory_skills", []), job.get("optional_skills", [])
    def hit(skill): return re.sub(r"[^a-z0-9+#.]", "", skill.lower()) in normalized
    matched_mand = [s for s in mandatory if hit(s)]
    matched_opt = [s for s in optional if hit(s)]
    matched = list(dict.fromkeys(matched_mand + matched_opt))
    missing = [s for s in mandatory + optional if s not in matched]
    relations={"selenium":["playwright"],"playwright":["selenium"],"java":["javascript"],"javascript":["java"],"ui testing":["api testing","rest api testing"],"api testing":["ui testing"],"rest api testing":["ui testing"]}
    related=[]
    for requirement in missing:
        equivalents=relations.get(requirement.lower(),[])
        evidence=[s for s in skills if s.lower() in equivalents]
        if evidence: related.append({"requirement":requirement,"related_candidate_skills":evidence,"note":"Related technology; not counted as a match."})
    all_skills = mandatory + optional
    skill_score = round(100 * len(matched) / len(all_skills)) if all_skills else 0
    years = float(profile.get("total_experience_years") or 0)
    min_years = float(job.get("min_experience") or 0)
    max_years = job.get("max_experience")
    exp_score = 100 if years >= min_years else (min(100, round(100 * years / min_years)) if min_years else 100)
    project_count = len(profile.get("projects", []))
    project_score = min(100, project_count * 25)
    education_text=" ".join(str(value) for item in profile.get("education",[]) for value in (item.values() if isinstance(item,dict) else [item])).lower()
    education_requirement=str(job.get("education") or "").lower().strip()
    education_tokens=[word for word in re.findall(r"[a-z0-9]+",education_requirement) if word not in {"degree","equivalent","or","in","of","the","required"}]
    education_score=100 if not education_requirement else 100 if education_requirement in education_text else 50 if any(word in education_text for word in education_tokens) else 0
    weights = job.get("weights") or {"skills":50,"experience":25,"projects":15,"education":10}
    total = sum(float(v) for v in weights.values()) or 100
    breakdown = {"skills": round(skill_score*float(weights.get("skills",50))/total), "experience": round(exp_score*float(weights.get("experience",25))/total), "projects": round(project_score*float(weights.get("projects",15))/total), "education": round(education_score*float(weights.get("education",10))/total)}
    evidence = profile.get("evidence", {})
    return {"score": min(100, sum(breakdown.values())), "breakdown": breakdown, "raw_scores": {"skills":skill_score,"experience":exp_score,"projects":project_score,"education":education_score}, "matched_skills":matched,"missing_skills":missing,"related_skills":related,"mandatory_coverage":round(100*len(matched_mand)/len(mandatory)) if mandatory else 100,"evidence":[{"skill":s,"snippet":evidence.get(s,""),"kind":"resume text" if evidence.get(s) else "skill mention; evidence not extracted"} for s in matched]}
