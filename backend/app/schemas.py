from pydantic import BaseModel, Field, ConfigDict
from pydantic import Field as PydanticField

class JobIn(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    description: str = ""
    mandatory_skills: list[str] = PydanticField(default_factory=list)
    optional_skills: list[str] = PydanticField(default_factory=list)
    min_experience: float = Field(default=0, ge=0)
    max_experience: float | None = Field(default=None, ge=0)
    education: str = ""
    weights: dict[str, float] = PydanticField(default_factory=lambda: {"skills": 50, "experience": 25, "projects": 15, "education": 10})

class JobOut(JobIn):
    id: int
    created_at: str
    model_config = ConfigDict(from_attributes=True)

class ReviewIn(BaseModel):
    status: str = Field(pattern="^(Needs review|Shortlisted|On hold|Rejected|Interview)$")

class JobAnalyzeIn(BaseModel):
    title: str = Field(default="", max_length=180)
    description: str = Field(min_length=20, max_length=24000)
