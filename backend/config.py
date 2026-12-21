from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application Server
    APP_ENV: str = "development"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    DATA_DIR: str = "backend/data"

    # Security & Authentication
    JWT_SECRET_KEY: str = "dev-only-insecure-secret-change-me-in-production-0123456789abcdef"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480
    ALLOW_SELF_REGISTRATION: bool = True

    # Default Seed Admin Account
    SEED_ADMIN_USERNAME: str = "admin"
    SEED_ADMIN_EMAIL: str = "admin@examportal.local"
    SEED_ADMIN_PASSWORD: str = "ChangeMeAdmin123!"

    # Execution Queue & Rate Limits
    EXECUTION_WORKER_COUNT: int = 2
    EXECUTION_QUEUE_MAX_SIZE: int = 100
    RATE_LIMIT_SUBMISSIONS_PER_WINDOW: int = 1
    RATE_LIMIT_WINDOW_SECONDS: int = 4
    MAX_SOURCE_CODE_BYTES: int = 32768
    MAX_OUTPUT_BYTES: int = 65536

    # Docker Sandbox Hard Limits
    SANDBOX_PYTHON_IMAGE: str = "exam-runner-python:latest"
    SANDBOX_JS_IMAGE: str = "exam-runner-js:latest"
    SANDBOX_DEFAULT_TIMEOUT_SEC: int = 2
    SANDBOX_DEFAULT_MEMORY_MB: int = 128
    SANDBOX_CPU_NANO: int = 500_000_000
    SANDBOX_PIDS_LIMIT: int = 32

    # Exam Timing & Anti-Cheat Defaults
    EXAM_SUBMISSION_GRACE_SECONDS: int = 5
    HEARTBEAT_INTERVAL_SECONDS: int = 15
    HEARTBEAT_STALE_SECONDS: int = 45

    @property
    def data_dir_path(self) -> Path:
        return Path(self.DATA_DIR)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
