import asyncio, hashlib, hmac, io, json, logging, os, re, secrets, uuid
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Depends, File, Form, HTTPException, UploadFile, BackgroundTasks, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import select, desc
from .database import Base, engine, get_db, SessionLocal
from .models import User, Job, Resume, Analysis, ProcessingJob, Candidate, CandidateSkill, EmploymentHistory, Education, Project, CandidateScore, RecruiterReview
from .schemas import JobIn, ReviewIn, JobAnalyzeIn
from .services.pdf_extractor import extract_pdf, ResumePDFError
from .services.resume_parser import parse_resume
from .services.scoring_engine import score_candidate
from .services.job_analyzer import analyze_job

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("resume-screening")
app = FastAPI(title="TalentEdge Resume Screening API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=[os.getenv("FRONTEND_URL","http://localhost:5173")], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
MAX_BYTES = int(os.getenv("MAX_UPLOAD_SIZE_MB","10"))*1024*1024
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "./uploads")).resolve()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
TOKEN_SECRET = os.getenv("AUTH_SECRET", "local-demo-secret-change-before-deploy").encode()

def make_token(user_id: int) -> str:
    raw = f"{user_id}:{int(datetime.now(timezone.utc).timestamp())+86400}"
    sig = hmac.new(TOKEN_SECRET, raw.encode(), hashlib.sha256).hexdigest()
    return raw+":"+sig

def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    if not authorization or not authorization.startswith("Bearer "): raise HTTPException(401,"Sign in to continue")
    try:
        uid, expiry, sig = authorization[7:].split(":")
        raw = f"{uid}:{expiry}"
        if int(expiry)<int(datetime.now(timezone.utc).timestamp()) or not hmac.compare_digest(sig,hmac.new(TOKEN_SECRET,raw.encode(),hashlib.sha256).hexdigest()): raise ValueError()
        user=db.get(User,int(uid))
        if not user: raise ValueError()
        return user
    except Exception: raise HTTPException(401,"Session expired. Please sign in again.")

def job_dict(j: Job):
    return {"id":j.id,"title":j.title,"description":j.description,"mandatory_skills":json.loads(j.mandatory_skills),"optional_skills":json.loads(j.optional_skills),"min_experience":j.min_experience,"max_experience":j.max_experience,"education":j.education,"weights":json.loads(j.weights),"created_at":j.created_at.isoformat()}

def resume_dict(r: Resume):
    a=r.analysis
    return {"id":r.id,"candidate_id":r.candidate_id,"job_id":r.job_id,"filename":r.filename,"candidate_name":r.candidate_name,"email":r.email,"phone":r.phone,"experience":r.experience,"skills":json.loads(r.skills),"status":r.status,"error":r.error,"created_at":r.created_at.isoformat(),"score":a.score if a else None,"breakdown":json.loads(a.score_breakdown) if a else {},"matched_skills":json.loads(a.matched_skills) if a else [],"missing_skills":json.loads(a.missing_skills) if a else [],"related_skills":json.loads(a.related_skills) if a else [],"evidence":json.loads(a.evidence) if a else [],"summary":a.summary if a else "","review_status":a.review_status if a else "Needs review"}

@app.get("/api/health")
def health(): return {"status":"ok","mode":"ai" if os.getenv("OPENAI_API_KEY") else "local-parser"}

@app.post("/api/auth/register")
def register(payload: dict, db: Session=Depends(get_db)):
    email=str(payload.get("email","")).lower().strip(); password=str(payload.get("password","")); name=str(payload.get("name","Recruiter"))
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email) or len(password)<10: raise HTTPException(422,"Enter a valid email and a password with at least 10 characters")
    if db.scalar(select(User).where(User.email==email)): raise HTTPException(409,"An account already exists for this email")
    salt=secrets.token_hex(16); pw=hashlib.pbkdf2_hmac("sha256",password.encode(),salt.encode(),180000).hex()
    user=User(email=email,password_hash=salt+"$"+pw,name=name[:180]); db.add(user); db.commit(); db.refresh(user)
    return {"token":make_token(user.id),"user":{"id":user.id,"email":user.email,"name":user.name}}

@app.post("/api/auth/login")
def login(payload: dict, db: Session=Depends(get_db)):
    email=str(payload.get("email","")).lower().strip(); user=db.scalar(select(User).where(User.email==email)); password=str(payload.get("password",""))
    if not user: raise HTTPException(401,"Email or password is incorrect")
    try: salt,digest=user.password_hash.split("$",1); actual=hashlib.pbkdf2_hmac("sha256",password.encode(),salt.encode(),180000).hex()
    except Exception: actual=""
    if not hmac.compare_digest(actual,digest if user else ""): raise HTTPException(401,"Email or password is incorrect")
    return {"token":make_token(user.id),"user":{"id":user.id,"email":user.email,"name":user.name}}

@app.get("/api/dashboard")
def dashboard(db: Session=Depends(get_db), _: User=Depends(current_user)):
    jobs=db.scalars(select(Job)).all(); resumes=db.scalars(select(Resume)).all(); analyzed=[r for r in resumes if r.analysis]
    return {"jobs":len(jobs),"resumes":len(resumes),"analyzed":len(analyzed),"shortlisted":sum(r.analysis.review_status=="Shortlisted" for r in analyzed),"average_score":round(sum(r.analysis.score for r in analyzed)/len(analyzed)) if analyzed else 0,"activity":[resume_dict(r) for r in sorted(resumes,key=lambda x:x.created_at,reverse=True)[:6]],"job_stats":[{"id":j.id,"title":j.title,"candidates":sum(r.job_id==j.id for r in resumes),"shortlisted":sum(r.job_id==j.id and r.analysis and r.analysis.review_status=="Shortlisted" for r in resumes)} for j in jobs]}

@app.get("/api/jobs")
def list_jobs(db: Session=Depends(get_db), _: User=Depends(current_user)): return [job_dict(j) for j in db.scalars(select(Job).order_by(desc(Job.created_at))).all()]

@app.post("/api/jobs/analyze")
def analyze_job_description(body:JobAnalyzeIn, _:User=Depends(current_user)):
    return analyze_job(body.title,body.description).model_dump()

@app.post("/api/jobs")
def create_job(body: JobIn, db: Session=Depends(get_db), _: User=Depends(current_user)):
    if body.weights and (any(v<0 for v in body.weights.values()) or sum(body.weights.values())<=0): raise HTTPException(422,"Scoring weights must be nonnegative and have a positive total")
    j=Job(title=body.title,description=body.description,mandatory_skills=json.dumps(body.mandatory_skills),optional_skills=json.dumps(body.optional_skills),min_experience=body.min_experience,max_experience=body.max_experience,education=body.education,weights=json.dumps(body.weights)); db.add(j); db.commit(); db.refresh(j); return job_dict(j)

@app.get("/api/jobs/{job_id}")
def get_job(job_id:int, db:Session=Depends(get_db), _:User=Depends(current_user)):
    j=db.get(Job,job_id)
    if not j: raise HTTPException(404,"Job not found")
    return job_dict(j)

@app.put("/api/jobs/{job_id}")
def update_job(job_id:int, body:JobIn, db:Session=Depends(get_db), _:User=Depends(current_user)):
    j=db.get(Job,job_id)
    if not j: raise HTTPException(404,"Job not found")
    for k,v in body.model_dump().items(): setattr(j,k,json.dumps(v) if k in ("weights","mandatory_skills","optional_skills") else v)
    db.commit(); db.refresh(j); return job_dict(j)

@app.delete("/api/jobs/{job_id}")
def delete_job(job_id:int, db:Session=Depends(get_db), _:User=Depends(current_user)):
    j=db.get(Job,job_id)
    if not j: raise HTTPException(404,"Job not found")
    if db.scalar(select(Resume.id).where(Resume.job_id==job_id)): raise HTTPException(409,"Remove the job's resumes before deleting this job")
    db.delete(j); db.commit(); return {"deleted":True}

async def process_batch(task_id:str, resume_ids:list[int]):
    async def process_one(rid:int):
        db=SessionLocal()
        try:
            r=db.get(Resume,rid); task=db.get(ProcessingJob,task_id)
            if not r or r.status!="queued": return
            r.status="processing"; db.commit()
            profile=parse_resume(r.text); job=db.get(Job,r.job_id)
            result=score_candidate(profile.model_dump(),job_dict(job)); r.candidate_name=profile.candidate_name;r.email=profile.email;r.phone=profile.phone;r.experience=profile.total_experience_years;r.skills=json.dumps(list(dict.fromkeys(profile.technical_skills+profile.tools+profile.programming_languages+profile.frameworks)));r.profile_json=profile.model_dump_json();r.status="completed"
            candidate=Candidate(resume_id=r.id,candidate_key=r.candidate_id,name=profile.candidate_name,email=profile.email,phone=profile.phone,experience_years=profile.total_experience_years,profile_json=profile.model_dump_json());db.add(candidate);db.flush()
            for category,values in (("technical",profile.technical_skills),("tool",profile.tools),("language",profile.programming_languages),("framework",profile.frameworks)):
                for skill in values: db.add(CandidateSkill(candidate_id=candidate.id,name=skill,category=category,evidence=profile.evidence.get(skill,"")))
            for item in profile.employment_history: db.add(EmploymentHistory(candidate_id=candidate.id,title=str(item.get("title", ""))[:180],employer=str(item.get("employer", item.get("company", "")))[:180],details_json=json.dumps(item)))
            for item in profile.education: db.add(Education(candidate_id=candidate.id,institution=str(item.get("institution", item.get("school", "")))[:180],qualification=str(item.get("degree", item.get("qualification", "")))[:180],details_json=json.dumps(item)))
            for item in profile.projects: db.add(Project(candidate_id=candidate.id,name=str(item.get("name", "Project"))[:180],details_json=json.dumps(item)))
            db.add(CandidateScore(resume_id=r.id,overall_score=result["score"],category_scores_json=json.dumps({"raw":result["raw_scores"],"contributions":result["breakdown"],"mandatory_coverage":result["mandatory_coverage"]})))
            summary=f"{profile.candidate_name}: {result['score']}/100 for {job.title}. Matched {len(result['matched_skills'])} of {len(job.mandatory_skills and json.loads(job.mandatory_skills) or []) + len(job.optional_skills and json.loads(job.optional_skills) or [])} listed skills. Review the resume evidence and missing requirements before making a decision."
            db.add(Analysis(resume_id=r.id,score=result["score"],score_breakdown=json.dumps({"contributions":result["breakdown"],"raw":result["raw_scores"],"mandatory_coverage":result["mandatory_coverage"]}),matched_skills=json.dumps(result["matched_skills"]),missing_skills=json.dumps(result["missing_skills"]),related_skills=json.dumps(result["related_skills"]),evidence=json.dumps(result["evidence"]),summary=summary))
            task.completed+=1; db.commit()
        except Exception as exc:
            db.rollback(); r=db.get(Resume,rid); task=db.get(ProcessingJob,task_id)
            if r: r.status="failed";r.error="Processing failed. Check PDF validity and retry.";db.commit()
            if task: task.failed+=1;db.commit()
            log.warning("Resume processing failed for record %s: %s",rid,type(exc).__name__)
        finally: db.close()
    sem=asyncio.Semaphore(4)
    async def limited(rid):
        async with sem: await asyncio.to_thread(lambda: asyncio.run(process_one(rid)))
    await asyncio.gather(*(limited(rid) for rid in resume_ids))
    db=SessionLocal();task=db.get(ProcessingJob,task_id)
    if task: task.status="completed" if task.failed==0 else "completed_with_errors";db.commit()
    db.close()

@app.post("/api/resumes/upload")
async def upload(job_id:int=Form(...), files:list[UploadFile]=File(...), background:BackgroundTasks=None, db:Session=Depends(get_db), _:User=Depends(current_user)):
    job=db.get(Job,job_id)
    if not job: raise HTTPException(404,"Select a valid job before uploading resumes")
    if not files or len(files)>200: raise HTTPException(422,"Upload between 1 and 200 resumes per batch")
    ids=[]; results=[]
    for f in files:
        name=Path(f.filename or "resume.pdf").name
        if not name.lower().endswith(".pdf"): results.append({"filename":name,"status":"failed","error":"Only PDF files are supported"});continue
        data=await f.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES: results.append({"filename":name,"status":"failed","error":f"File exceeds {MAX_BYTES//1024//1024} MB"});continue
        if not data.startswith(b"%PDF-"): results.append({"filename":name,"status":"failed","error":"File content is not a valid PDF"});continue
        digest=hashlib.sha256(data).hexdigest()
        if db.scalar(select(Resume.id).where(Resume.sha256==digest)):
            results.append({"filename":name,"status":"duplicate","error":"This resume has already been uploaded"});continue
        try: text,scanned=extract_pdf(data)
        except ResumePDFError as exc: results.append({"filename":name,"status":"failed","error":str(exc)});continue
        stored=UPLOAD_DIR/(uuid.uuid4().hex+".pdf");stored.write_bytes(data)
        r=Resume(candidate_id="CAN-"+uuid.uuid4().hex[:10].upper(),job_id=job_id,filename=name,sha256=digest,file_path=str(stored),text=text,status="queued")
        db.add(r);db.flush();ids.append(r.id);results.append({"id":r.id,"candidate_id":r.candidate_id,"filename":name,"status":"queued","scanned":scanned})
    task_id=str(uuid.uuid4())
    if ids:
        db.add(ProcessingJob(id=task_id,job_id=job_id,total=len(ids)));db.commit()
        background.add_task(process_batch,task_id,ids)
    return {"task_id":task_id if ids else None,"accepted":len(ids),"results":results}

@app.get("/api/resumes")
def list_resumes(job_id:int|None=None, search:str="", status:str|None=None, skill:str|None=None, min_experience:float|None=None, max_experience:float|None=None, sort:str="score", page:int=1, page_size:int=25, db:Session=Depends(get_db), _:User=Depends(current_user)):
    q=select(Resume)
    if job_id:q=q.where(Resume.job_id==job_id)
    if status:q=q.where(Resume.status==status)
    rows=db.scalars(q).all(); needle=search.lower().strip()
    items=[r for r in rows if (not needle or needle in r.candidate_name.lower() or needle in r.email.lower() or needle in r.filename.lower()) and (not skill or skill.lower() in r.skills.lower()) and (min_experience is None or r.experience>=min_experience) and (max_experience is None or r.experience<=max_experience)]
    items.sort(key=lambda r:(r.analysis.score if r.analysis else -1) if sort=="score" else r.created_at.timestamp(),reverse=True)
    page_size=max(1,min(100,page_size)); start=(max(1,page)-1)*page_size
    return {"items":[resume_dict(r) for r in items[start:start+page_size]],"total":len(items),"page":page,"page_size":page_size}

@app.get("/api/resumes/{resume_id}")
def get_resume(resume_id:int, db:Session=Depends(get_db), _:User=Depends(current_user)):
    r=db.get(Resume,resume_id)
    if not r:raise HTTPException(404,"Candidate not found")
    return {**resume_dict(r),"profile":json.loads(r.profile_json),"resume_text":r.text}

@app.delete("/api/resumes/{resume_id}")
def delete_resume(resume_id:int, db:Session=Depends(get_db), _:User=Depends(current_user)):
    r=db.get(Resume,resume_id)
    if not r:raise HTTPException(404,"Resume not found")
    candidate=db.scalar(select(Candidate).where(Candidate.resume_id==r.id))
    if candidate:
        for model in (CandidateSkill,EmploymentHistory,Education,Project): db.query(model).filter(model.candidate_id==candidate.id).delete(synchronize_session=False)
        db.delete(candidate)
    db.query(CandidateScore).filter(CandidateScore.resume_id==r.id).delete(synchronize_session=False)
    db.query(RecruiterReview).filter(RecruiterReview.resume_id==r.id).delete(synchronize_session=False)
    if r.analysis:db.delete(r.analysis)
    if r.file_path:
        try: Path(r.file_path).unlink(missing_ok=True)
        except OSError: log.warning("Could not remove stored resume file for record %s",resume_id)
    db.delete(r);db.commit();return {"deleted":True}

@app.get("/api/resumes/{resume_id}/file")
def resume_file(resume_id:int, db:Session=Depends(get_db), _:User=Depends(current_user)):
    r=db.get(Resume,resume_id)
    if not r or not r.file_path or not Path(r.file_path).is_file(): raise HTTPException(404,"Resume file not available")
    return FileResponse(r.file_path,media_type="application/pdf",filename=r.filename,content_disposition_type="inline")

@app.patch("/api/resumes/{resume_id}/review")
def review_resume(resume_id:int, body:ReviewIn, db:Session=Depends(get_db), user:User=Depends(current_user)):
    r=db.get(Resume,resume_id)
    if not r or not r.analysis:raise HTTPException(404,"Analysed candidate not found")
    r.analysis.review_status=body.status;db.add(RecruiterReview(resume_id=r.id,reviewer_user_id=user.id,status=body.status));db.commit();return resume_dict(r)

@app.get("/api/analysis/status/{task_id}")
def task_status(task_id:str, db:Session=Depends(get_db), _:User=Depends(current_user)):
    t=db.get(ProcessingJob,task_id)
    if not t:raise HTTPException(404,"Processing task not found")
    return {"task_id":t.id,"status":t.status,"total":t.total,"completed":t.completed,"failed":t.failed,"progress":round(100*(t.completed+t.failed)/t.total) if t.total else 100}

@app.get("/api/reports/export/csv/{job_id}")
def export_csv(job_id:int, shortlisted:bool=False, db:Session=Depends(get_db), _:User=Depends(current_user)):
    import csv
    rows=db.scalars(select(Resume).where(Resume.job_id==job_id)).all(); rows=[r for r in rows if not shortlisted or r.analysis and r.analysis.review_status=="Shortlisted"]; buf=io.StringIO();w=csv.writer(buf);w.writerow(["Candidate Name","Email","Phone","Experience","Skills","Matched Skills","Missing Skills","Skill Score","Experience Score","Project Score","Education Score","Overall Score","Recruiter Review Status"])
    for r in rows:
        x=resume_dict(r); raw=json.loads(r.analysis.score_breakdown).get("raw",{}) if r.analysis else {};w.writerow([r.candidate_name,r.email,r.phone,r.experience,"; ".join(x["skills"]),"; ".join(x["matched_skills"]),"; ".join(x["missing_skills"]),raw.get("skills",""),raw.get("experience",""),raw.get("projects",""),raw.get("education",""),x["score"] or "",x["review_status"]])
    return StreamingResponse(iter([buf.getvalue()]),media_type="text/csv",headers={"Content-Disposition":f"attachment; filename=job-{job_id}-candidates.csv"})

@app.get("/api/reports/export/excel/{job_id}")
def export_excel(job_id:int, shortlisted:bool=False, db:Session=Depends(get_db), _:User=Depends(current_user)):
    import pandas as pd
    rows=db.scalars(select(Resume).where(Resume.job_id==job_id)).all(); rows=[r for r in rows if not shortlisted or r.analysis and r.analysis.review_status=="Shortlisted"]; data=[]
    for r in rows:
        x=resume_dict(r);raw=json.loads(r.analysis.score_breakdown).get("raw",{}) if r.analysis else {};data.append({"Candidate Name":r.candidate_name,"Email":r.email,"Phone":r.phone,"Total Experience":r.experience,"Technical Skills":", ".join(x["skills"]),"Matched Skills":", ".join(x["matched_skills"]),"Missing Skills":", ".join(x["missing_skills"]),"Skill Score":raw.get("skills"),"Experience Score":raw.get("experience"),"Project Score":raw.get("projects"),"Education Score":raw.get("education"),"Overall Score":x["score"],"Recruiter Review Status":x["review_status"]})
    output=io.BytesIO();pd.DataFrame(data).to_excel(output,index=False,engine="openpyxl");output.seek(0)
    return StreamingResponse(output,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",headers={"Content-Disposition":f"attachment; filename=job-{job_id}-candidates.xlsx"})

@app.get("/api/reports/export/candidate/{resume_id}")
def candidate_report(resume_id:int, db:Session=Depends(get_db), _:User=Depends(current_user)):
    r=db.get(Resume,resume_id)
    if not r:raise HTTPException(404,"Candidate not found")
    import csv
    buf=io.StringIO();w=csv.writer(buf);x=resume_dict(r);w.writerow(["Candidate","Job","Score","Review","Matched skills","Missing skills","Summary"]);w.writerow([r.candidate_name,job_dict(r.job)["title"],x["score"],x["review_status"],", ".join(x["matched_skills"]),", ".join(x["missing_skills"]),x["summary"]])
    return StreamingResponse(iter([buf.getvalue()]),media_type="text/csv",headers={"Content-Disposition":f"attachment; filename={r.candidate_id}-report.csv"})

@app.get("/api/reports/export/candidate/{resume_id}/pdf")
def candidate_report_pdf(resume_id:int, db:Session=Depends(get_db), _:User=Depends(current_user)):
    r=db.get(Resume,resume_id)
    if not r: raise HTTPException(404,"Candidate not found")
    import pymupdf
    x=resume_dict(r); job=job_dict(r.job); doc=pymupdf.open(); page=doc.new_page(); y=62
    lines=[("TalentEdge · Candidate screening summary",17), (f"Candidate: {r.candidate_name}",12),(f"Role: {job['title']}",11),(f"Experience: {r.experience:g} years",11),(f"Overall match: {x['score'] if x['score'] is not None else 'Pending'} / 100",12),(f"Recruiter review: {x['review_status']}",11),("",10),("Matched skills",12),(", ".join(x["matched_skills"]) or "None identified",10),("Missing requirements",12),(", ".join(x["missing_skills"]) or "None identified",10),("Summary",12),(x["summary"] or "Analysis pending",10),("",10),("Decision support only. Review the original resume and evidence. This score is not a hiring recommendation.",9)]
    for text,size in lines:
        if y>740: page=doc.new_page();y=55
        if text: page.insert_text((55,y),text[:150],fontsize=size,fontname="helv",color=(.12,.19,.3))
        y+=max(17,size+7)
    return StreamingResponse(io.BytesIO(doc.tobytes()),media_type="application/pdf",headers={"Content-Disposition":f"attachment; filename={r.candidate_id}-summary.pdf"})

