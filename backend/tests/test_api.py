from fastapi.testclient import TestClient
import uuid
import pymupdf
import io
from app.main import app
from app.database import Base, engine

Base.metadata.create_all(bind=engine)

def test_auth_job_and_dashboard_workflow():
    client=TestClient(app)
    account={"name":"Test Recruiter","email":f"workflow-{uuid.uuid4().hex}@example.test","password":"LongPassword123"}
    registered=client.post("/api/auth/register",json=account)
    assert registered.status_code==200
    headers={"Authorization":f"Bearer {registered.json()['token']}"}
    job=client.post("/api/jobs",headers=headers,json={"title":"QA Engineer","description":"Automation testing","mandatory_skills":["Python","API Testing"],"optional_skills":["Git"],"min_experience":2,"max_experience":5,"education":"Bachelor's degree","weights":{"skills":50,"experience":25,"projects":15,"education":10}})
    assert job.status_code==200
    assert job.json()["mandatory_skills"]==["Python","API Testing"]
    analysis=client.post("/api/jobs/analyze",headers=headers,json={"title":"Python Engineer","description":"Python API engineer, 2-5 years experience, SQL and bachelor's degree."})
    assert analysis.status_code==200
    assert "Python" in analysis.json()["mandatory_skills"]
    assert client.get("/api/dashboard",headers=headers).json()["jobs"]>=1
    assert client.post("/api/jobs",json={"title":"No auth"}).status_code==401
    marker=uuid.uuid4().hex
    pdf=pymupdf.open();page=pdf.new_page();page.insert_text((72,72),f"Taylor Jordan\ntaylor-{marker}@example.test\n3 years experience building Python APIs with SQL. Project: candidate scoring service {marker}.")
    payload=io.BytesIO(pdf.tobytes());pdf.close()
    uploaded=client.post("/api/resumes/upload",headers=headers,data={"job_id":str(job.json()["id"])},files={"files":(f"../../taylor-{marker}.pdf",payload,"application/pdf")})
    assert uploaded.status_code==200
    assert uploaded.json()["accepted"]==1
    candidates=client.get("/api/resumes",headers=headers).json()["items"]
    candidate=next(row for row in candidates if row["filename"]==f"taylor-{marker}.pdf")
    assert candidate["status"]=="completed"
    assert candidate["score"] is not None
    assert client.get(f"/api/resumes/{candidate['id']}/file",headers=headers).status_code==200
    assert client.get(f"/api/reports/export/candidate/{candidate['id']}/pdf",headers=headers).headers["content-type"]=="application/pdf"
    assert client.delete(f"/api/resumes/{candidate['id']}",headers=headers).json()["deleted"] is True
    assert client.get(f"/api/resumes/{candidate['id']}",headers=headers).status_code==404

