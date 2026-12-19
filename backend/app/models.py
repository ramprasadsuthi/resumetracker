from datetime import datetime, timezone
from sqlalchemy import String, Text, Float, Integer, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

def utcnow(): return datetime.now(timezone.utc).replace(tzinfo=None)

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(180), default="Recruiter")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class Job(Base):
    __tablename__ = "job_descriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    mandatory_skills: Mapped[str] = mapped_column(Text, default="[]")
    optional_skills: Mapped[str] = mapped_column(Text, default="[]")
    min_experience: Mapped[float] = mapped_column(Float, default=0)
    max_experience: Mapped[float | None] = mapped_column(Float, nullable=True)
    education: Mapped[str] = mapped_column(Text, default="")
    weights: Mapped[str] = mapped_column(Text, default='{"skills":50,"experience":25,"projects":15,"education":10}')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    resumes: Mapped[list["Resume"]] = relationship(back_populates="job")

class Resume(Base):
    __tablename__ = "resumes"
    __table_args__ = (UniqueConstraint("sha256", name="uq_resume_hash"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[str] = mapped_column(String(32), unique=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("job_descriptions.id"))
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    file_path: Mapped[str] = mapped_column(String(600), default="")
    text: Mapped[str] = mapped_column(Text, default="")
    candidate_name: Mapped[str] = mapped_column(String(180), default="Candidate")
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(80), default="")
    experience: Mapped[float] = mapped_column(Float, default=0)
    skills: Mapped[str] = mapped_column(Text, default="[]")
    profile_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    job: Mapped[Job] = relationship(back_populates="resumes")
    analysis: Mapped["Analysis | None"] = relationship(back_populates="resume", uselist=False)
    candidate: Mapped["Candidate | None"] = relationship(back_populates="resume", uselist=False)

class Candidate(Base):
    __tablename__ = "candidates"
    id: Mapped[int] = mapped_column(primary_key=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id"), unique=True)
    candidate_key: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(180), default="Candidate")
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(80), default="")
    experience_years: Mapped[float] = mapped_column(Float, default=0)
    profile_json: Mapped[str] = mapped_column(Text, default="{}")
    resume: Mapped[Resume] = relationship(back_populates="candidate")

class CandidateSkill(Base):
    __tablename__ = "candidate_skills"
    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(40), default="technical")
    evidence: Mapped[str] = mapped_column(Text, default="")

class EmploymentHistory(Base):
    __tablename__ = "employment_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(180), default="")
    employer: Mapped[str] = mapped_column(String(180), default="")
    details_json: Mapped[str] = mapped_column(Text, default="{}")

class Education(Base):
    __tablename__ = "education"
    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), index=True)
    institution: Mapped[str] = mapped_column(String(180), default="")
    qualification: Mapped[str] = mapped_column(String(180), default="")
    details_json: Mapped[str] = mapped_column(Text, default="{}")

class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(180), default="")
    details_json: Mapped[str] = mapped_column(Text, default="{}")

class Analysis(Base):
    __tablename__ = "resume_analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id"), unique=True)
    score: Mapped[float] = mapped_column(Float, default=0)
    score_breakdown: Mapped[str] = mapped_column(Text, default="{}")
    matched_skills: Mapped[str] = mapped_column(Text, default="[]")
    missing_skills: Mapped[str] = mapped_column(Text, default="[]")
    related_skills: Mapped[str] = mapped_column(Text, default="[]")
    evidence: Mapped[str] = mapped_column(Text, default="[]")
    summary: Mapped[str] = mapped_column(Text, default="")
    review_status: Mapped[str] = mapped_column(String(32), default="Needs review")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    resume: Mapped[Resume] = relationship(back_populates="analysis")

class CandidateScore(Base):
    __tablename__ = "candidate_scores"
    id: Mapped[int] = mapped_column(primary_key=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    overall_score: Mapped[float] = mapped_column(Float)
    category_scores_json: Mapped[str] = mapped_column(Text, default="{}")
    scoring_version: Mapped[str] = mapped_column(String(40), default="weighted-v1")

class RecruiterReview(Base):
    __tablename__ = "recruiter_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    reviewer_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="Needs review")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("job_descriptions.id"))
    total: Mapped[int] = mapped_column(Integer, default=0)
    completed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(24), default="queued")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
