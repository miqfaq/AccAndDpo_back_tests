from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from authx import TokenPayload
from src.profile.databaseWork import get_user_data, get_accreditations, get_last_attempt
from src.security.security import security
import uuid
from src.dpo.schemas import ExportAttempt, ExportCompetencies, ExportContractSchema

router = APIRouter(prefix="/dpo", tags=["dpo"])

@router.get("/{user_id}/latest", responses={
        200: {
            "description": "Successful Response",
            "content": {
                "application/json": {
                    "example": {
                        "status": "success",
                        "message": "Данные успешно получены",
                        "data": {
                            "userId": "197f66c8-8fd5-459f-8246-271c7dca8211",
                            "fullName": "Kornilov Alexey Dmitrievich",
                            "department": "Dev-dep",
                            "position": "Middle",
                            "area": "Backend",
                            "targetRole": "Senior",
                            "competencies": [
                                {
                                "user_id": "197f66c8-8fd5-459f-8246-271c7dca8211",
                                "uid": "854a4c88-20fd-441f-97bf-fa98d743c3dc",
                                "target": 39,
                                "rating": 17,
                                "direction": "BACKEND",
                                "skill": "PYTHON",
                                "self_rating": 0
                                },
                                {
                                "user_id": "197f66c8-8fd5-459f-8246-271c7dca8211",
                                "uid": "762c0383-cc91-4257-bbef-327aa4b0d865",
                                "target": 69,
                                "rating": 48,
                                "direction": "BACKEND",
                                "skill": "SQL",
                                "self_rating": 12
                                }
                            ]
                        }
                    }
                }
            }
        }
    })



async def get_contract(user_id: uuid.UUID) -> ExportContractSchema:
    userinfo = await get_user_data(uid=user_id)
    if (userinfo is Literal['User not found']) or (userinfo is None):
        raise HTTPException(status_code=404, detail="User not found")

    accreditations_list = await get_accreditations(user_id=user_id)

    competencies: list[ExportCompetencies] = []

    for acc in accreditations_list:
        attempt = await get_last_attempt(acc.uid)   # список попыток по аккредитации
        if attempt is None:
            competencies.append(
                        ExportCompetencies(
                            direction=acc.direction,
                            skill=acc.skill,
                            self_rating=acc.self_rating,
                            acc_uid=acc.uid,
                            target=acc.target,
                            rating=acc.rating,
                            last_attempts=[
                               
                            ],
                        )
                    )
        else:
            competencies.append(
                ExportCompetencies(
                    direction=acc.direction,
                    skill=acc.skill,
                    self_rating=acc.self_rating,
                    acc_uid=acc.uid,
                    target=acc.target,
                    rating=acc.rating,
                    last_attempts=[
                        ExportAttempt(
                            uid=attempt.user_id,
                            att_id=attempt.attempt_id,
                            acc_id=attempt.accreditation_id,
                            direction=attempt.direction,
                            skill=attempt.skill,
                            started_at=attempt.started_at,
                            finished_at=attempt.finished_at,
                            score=attempt.score,
                        )
                        
                    ],
                )
            )

    export_schema = ExportContractSchema(
        userId=user_id,
        fullName=f"{userinfo.firstName} {userinfo.lastName} {userinfo.midName}".strip(),
        department=userinfo.department,
        position=userinfo.position,
        area=userinfo.area,
        targetRole=userinfo.target_role,
        competencies=competencies,
    )
    return export_schema