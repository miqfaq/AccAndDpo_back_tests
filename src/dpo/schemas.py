import uuid
from pydantic import BaseModel, ConfigDict
from datetime import datetime

class ExportAttempt(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uid: uuid.UUID
    att_id: uuid.UUID
    acc_id: uuid.UUID | None
    direction: str
    skill: str
    started_at: datetime
    finished_at: datetime | None
    score: float | None

class ExportCompetencies(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    direction: str
    skill: str
    self_rating: int
    acc_uid: uuid.UUID
    target: int
    rating: int
    last_attempts: list[ExportAttempt]

class ExportContractSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    userId: uuid.UUID
    fullName: str
    department: str
    position: str
    area: str
    targetRole: str
    competencies: list[ExportCompetencies]