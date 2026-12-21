import base64
import io
import logging
import tarfile
import time
from dataclasses import dataclass
from typing import Dict, Literal, Optional, Tuple

import docker
from docker.errors import APIError, DockerException, ImageNotFound
from requests.exceptions import ReadTimeout, Timeout

from backend.config import settings

logger = logging.getLogger(__name__)

MANAGED_LABEL_KEY = "managed_by"
MANAGED_LABEL_VAL = "coding-exam-portal"


def normalize_output(text: str) -> str:
    """Normalize line endings and strip trailing whitespace on each line and trailing blank lines."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def truncate_bytes(data: bytes, max_bytes: int) -> Tuple[str, bool]:
    if len(data) <= max_bytes:
        return data.decode("utf-8", errors="replace"), False
    return data[:max_bytes].decode("utf-8", errors="replace"), True


def preview_text(text: str, limit: int = 512) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "...[truncated]"


def build_code_tar(files: Dict[str, str]) -> bytes:
    """Build an in-memory tar archive of UTF-8 text files readable by non-root user 65534:65534."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for filename, content in files.items():
            encoded = content.encode("utf-8")
            info = tarfile.TarInfo(name=filename)
            info.size = len(encoded)
            info.mode = 0o644
            info.uid = 65534
            info.gid = 65534
            info.mtime = int(time.time())
            tar.addfile(info, io.BytesIO(encoded))
    return buffer.getvalue()


@dataclass
class SingleExecutionResult:
    status: Literal["AC", "WA", "TLE", "MLE", "RE", "SE"]
    stdout: str
    stderr: str
    runtime_ms: int
    exit_code: Optional[int] = None
    error_message: Optional[str] = None


class DockerSandboxRunner:
    """Executes untrusted Python/JS code inside hardened ephemeral Docker containers."""

    def __init__(self, client=None):
        self._client = client

    def _get_client(self):
        if self._client is None:
            self._client = docker.from_env()
        return self._client

    def ping(self) -> bool:
        try:
            self._get_client().ping()
            return True
        except Exception:
            return False

    def cleanup_orphaned_containers(self) -> int:
        removed = 0
        try:
            client = self._get_client()
            containers = client.containers.list(
                all=True,
                filters={"label": f"{MANAGED_LABEL_KEY}={MANAGED_LABEL_VAL}"},
            )
            for container in containers:
                try:
                    container.remove(force=True)
                    removed += 1
                except Exception as exc:
                    logger.warning("Failed to remove orphaned container %s: %s", container.id, exc)
        except Exception as exc:
            logger.debug("Skipping orphan container sweep (Docker unavailable): %s", exc)
        return removed

    def _image_and_filename(self, language: Literal["python", "javascript"]) -> Tuple[str, str, str]:
        if language == "python":
            return (
                settings.SANDBOX_PYTHON_IMAGE,
                "main.py",
                "python3 -I /tmp/main.py < /tmp/input.txt",
            )
        if language == "javascript":
            return (
                settings.SANDBOX_JS_IMAGE,
                "main.js",
                "node /tmp/main.js < /tmp/input.txt",
            )
        raise ValueError(f"Unsupported language: {language}")

    def execute_single_test(
        self,
        language: Literal["python", "javascript"],
        source_code: str,
        stdin_data: str,
        expected_output: Optional[str],
        time_limit_ms: int,
        memory_limit_mb: int,
    ) -> SingleExecutionResult:
        image, filename, exec_cmd = self._image_and_filename(language)
        timeout_sec = max(0.5, time_limit_ms / 1000.0)
        # Pass code & stdin via base64 env vars and decode into tmpfs /tmp before exec.
        # Works identically on Windows Docker Desktop (npipe), macOS, and Linux with read_only=True.
        code_b64 = base64.b64encode(source_code.encode("utf-8")).decode("ascii")
        input_b64 = base64.b64encode(stdin_data.encode("utf-8")).decode("ascii")
        target_path = f"/tmp/{filename}"
        bootstrap_cmd = (
            f"printf '%s' \"$CODE_B64\" | base64 -d > {target_path} && "
            "printf '%s' \"$INPUT_B64\" | base64 -d > /tmp/input.txt && "
            "unset CODE_B64 INPUT_B64 && "
            f"exec {exec_cmd}"
        )

        container = None
        try:
            client = self._get_client()
            mem_limit = f"{memory_limit_mb}m"
            container = client.containers.create(
                image=image,
                command=["sh", "-c", bootstrap_cmd],
                environment={"CODE_B64": code_b64, "INPUT_B64": input_b64},
                network_mode="none",
                read_only=True,
                tmpfs={"/tmp": "rw,noexec,nosuid,size=16m"},
                mem_limit=mem_limit,
                memswap_limit=mem_limit,
                nano_cpus=settings.SANDBOX_CPU_NANO,
                pids_limit=settings.SANDBOX_PIDS_LIMIT,
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                user="65534:65534",
                working_dir="/tmp",
                labels={MANAGED_LABEL_KEY: MANAGED_LABEL_VAL},
                detach=True,
                stdin_open=False,
                tty=False,
            )

            started_at = time.monotonic()
            container.start()

            try:
                wait_result = container.wait(timeout=timeout_sec)
            except (ReadTimeout, Timeout):
                runtime_ms = int((time.monotonic() - started_at) * 1000)
                return SingleExecutionResult(
                    status="TLE",
                    stdout="",
                    stderr=f"Time Limit Exceeded ({time_limit_ms} ms)",
                    runtime_ms=min(runtime_ms, time_limit_ms),
                    error_message=f"Time limit exceeded ({time_limit_ms} ms).",
                )
            except Exception as exc:
                msg = str(exc).lower()
                if "timed out" in msg or "timeout" in msg:
                    return SingleExecutionResult(
                        status="TLE",
                        stdout="",
                        stderr=f"Time Limit Exceeded ({time_limit_ms} ms)",
                        runtime_ms=time_limit_ms,
                        error_message=f"Time limit exceeded ({time_limit_ms} ms).",
                    )
                raise

            runtime_ms = int((time.monotonic() - started_at) * 1000)
            container.reload()
            state = container.attrs.get("State", {})
            oom_killed = bool(state.get("OOMKilled", False))
            exit_code = wait_result.get("StatusCode", -1)

            raw_stdout = container.logs(stdout=True, stderr=False) or b""
            raw_stderr = container.logs(stdout=False, stderr=True) or b""
            stdout_text, stdout_truncated = truncate_bytes(raw_stdout, settings.MAX_OUTPUT_BYTES)
            stderr_text, _ = truncate_bytes(raw_stderr, settings.MAX_OUTPUT_BYTES)
            if stdout_truncated:
                stderr_text = (stderr_text + "\n[Output truncated at MAX_OUTPUT_BYTES]").strip()

            if oom_killed or exit_code == 137:
                return SingleExecutionResult(
                    status="MLE",
                    stdout=stdout_text,
                    stderr=stderr_text or f"Memory Limit Exceeded ({memory_limit_mb} MB)",
                    runtime_ms=runtime_ms,
                    exit_code=exit_code,
                    error_message=f"Memory limit exceeded ({memory_limit_mb} MB).",
                )

            if exit_code != 0:
                return SingleExecutionResult(
                    status="RE",
                    stdout=stdout_text,
                    stderr=stderr_text or f"Process exited with code {exit_code}",
                    runtime_ms=runtime_ms,
                    exit_code=exit_code,
                    error_message=f"Runtime error (exit code {exit_code}).",
                )

            if expected_output is None:
                return SingleExecutionResult(
                    status="AC",
                    stdout=stdout_text,
                    stderr=stderr_text,
                    runtime_ms=runtime_ms,
                    exit_code=0,
                )

            if normalize_output(stdout_text) == normalize_output(expected_output):
                return SingleExecutionResult(
                    status="AC",
                    stdout=stdout_text,
                    stderr=stderr_text,
                    runtime_ms=runtime_ms,
                    exit_code=0,
                )

            return SingleExecutionResult(
                status="WA",
                stdout=stdout_text,
                stderr=stderr_text,
                runtime_ms=runtime_ms,
                exit_code=0,
            )

        except ImageNotFound:
            return SingleExecutionResult(
                status="SE",
                stdout="",
                stderr="",
                runtime_ms=0,
                error_message=f"Sandbox image '{image}' not found. Run backend/scripts/build_sandboxes.py.",
            )
        except (DockerException, APIError) as exc:
            logger.exception("Docker sandbox error: %s", exc)
            return SingleExecutionResult(
                status="SE",
                stdout="",
                stderr="",
                runtime_ms=0,
                error_message="Docker execution environment is unavailable.",
            )
        except Exception as exc:
            logger.exception("Unexpected sandbox runner error: %s", exc)
            return SingleExecutionResult(
                status="SE",
                stdout="",
                stderr="",
                runtime_ms=0,
                error_message=f"Sandbox error: {exc}",
            )
        finally:
            if container is not None:
                try:
                    container.remove(force=True)
                except Exception as exc:
                    logger.warning("Failed to remove container %s: %s", getattr(container, "id", "?"), exc)


sandbox_runner = DockerSandboxRunner()
