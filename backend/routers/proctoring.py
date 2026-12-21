from fastapi import APIRouter, Depends

from backend.dependencies import require_student
from backend.models.user import UserRecord
from backend.models.violation import ViolationCreateRequest
from backend.services.proctoring_service import record_violation

router = APIRouter(prefix="/api/proctoring", tags=["proctoring"])


@router.post("/violation")
def report_violation(payload: ViolationCreateRequest, current_user: UserRecord = Depends(require_student)):
    result = record_violation(
        exam_id=payload.exam_id,
        user_id=current_user.id,
        event_type=payload.event_type,
        metadata=payload.metadata,
    )
    return result.model_dump()
