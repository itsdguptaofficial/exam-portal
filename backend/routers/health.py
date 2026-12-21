from fastapi import APIRouter

from backend.services.execution_queue import execution_queue
from backend.services.sandbox_runner import sandbox_runner
from backend.storage.repositories import utc_now_iso

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health_check():
    return {
        "status": "ok",
        "docker_ready": sandbox_runner.ping(),
        "queue_depth": execution_queue.qsize(),
        "server_time_utc": utc_now_iso(),
    }
