import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.routers import (
    admin_exams,
    admin_problems,
    auth,
    health,
    proctoring,
    student_exams,
    submissions,
)
from backend.services.execution_queue import execution_queue
from backend.services.sandbox_runner import sandbox_runner

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(_: FastAPI):
    removed = sandbox_runner.cleanup_orphaned_containers()
    if removed:
        logger.info("Removed %d orphaned sandbox container(s) on startup.", removed)
    execution_queue.start()
    try:
        yield
    finally:
        execution_queue.stop()


def create_app() -> FastAPI:
    app = FastAPI(title="Coding Exam Portal", version="1.0.0", lifespan=lifespan)

    @app.exception_handler(HTTPException)
    async def custom_http_exception_handler(_, exc: HTTPException):
        if isinstance(exc.detail, dict):
            return JSONResponse(status_code=exc.status_code, content=exc.detail, headers=exc.headers)
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)

    # API routers
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(admin_problems.router)
    app.include_router(admin_exams.router)
    app.include_router(student_exams.router)
    app.include_router(submissions.router)
    app.include_router(proctoring.router)

    # Static assets
    app.mount("/static/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
    app.mount("/static/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")

    # HTML page routes
    def _page(filename: str) -> FileResponse:
        return FileResponse(str(FRONTEND_DIR / filename), media_type="text/html")

    @app.get("/", include_in_schema=False)
    def page_login():
        return _page("index.html")

    @app.get("/dashboard", include_in_schema=False)
    def page_dashboard():
        return _page("dashboard.html")

    @app.get("/exam/{exam_id}/instructions", include_in_schema=False)
    def page_instructions(exam_id: str):
        return _page("instructions.html")

    @app.get("/exam/{exam_id}", include_in_schema=False)
    def page_exam(exam_id: str):
        return _page("exam.html")

    @app.get("/exam/{exam_id}/summary", include_in_schema=False)
    def page_summary(exam_id: str):
        return _page("summary.html")

    @app.get("/admin", include_in_schema=False)
    def page_admin():
        return _page("admin.html")

    @app.get("/admin/problems", include_in_schema=False)
    def page_admin_problems():
        return _page("admin-problems.html")

    @app.get("/admin/exams/{exam_id}/monitor", include_in_schema=False)
    def page_admin_monitor(exam_id: str):
        return _page("admin-monitor.html")

    return app


app = create_app()
