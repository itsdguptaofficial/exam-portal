import logging
import queue
import threading
from dataclasses import dataclass
from typing import List, Optional

from backend.config import settings
from backend.models.submission import SubmissionRecord, TestResultItem, VerdictType
from backend.services.sandbox_runner import DockerSandboxRunner, preview_text, sandbox_runner
from backend.storage.repositories import (
    exams_repo,
    list_test_cases_for_problem,
    problems_repo,
    sessions_repo,
    submissions_repo,
    utc_now_iso,
)

logger = logging.getLogger(__name__)


@dataclass
class ExecutionJob:
    submission_id: str
    custom_input: Optional[str] = None


class ExecutionQueueManager:
    """In-memory queue.Queue with configurable daemon worker pool for code execution."""

    def __init__(
        self,
        runner: DockerSandboxRunner = sandbox_runner,
        worker_count: Optional[int] = None,
        max_size: Optional[int] = None,
    ):
        self.runner = runner
        self.worker_count = worker_count or settings.EXECUTION_WORKER_COUNT
        self.max_size = max_size or settings.EXECUTION_QUEUE_MAX_SIZE
        self._queue: queue.Queue = queue.Queue(maxsize=self.max_size)
        self._workers: List[threading.Thread] = []
        self._stop_event = threading.Event()
        self._started = False
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            if self._started:
                return
            self._stop_event.clear()
            self._workers = []
            for idx in range(self.worker_count):
                worker = threading.Thread(
                    target=self._worker_loop,
                    name=f"exec-worker-{idx + 1}",
                    daemon=True,
                )
                worker.start()
                self._workers.append(worker)
            self._started = True
            logger.info("Started %d execution queue worker(s).", self.worker_count)

    def stop(self, timeout: float = 5.0) -> None:
        with self._lock:
            if not self._started:
                return
            self._stop_event.set()
            for _ in self._workers:
                try:
                    self._queue.put_nowait(None)
                except queue.Full:
                    pass
            workers = list(self._workers)
            self._workers = []
            self._started = False

        for worker in workers:
            worker.join(timeout=timeout)

    def qsize(self) -> int:
        return self._queue.qsize()

    def enqueue(self, submission_id: str, custom_input: Optional[str] = None) -> bool:
        try:
            self._queue.put_nowait(ExecutionJob(submission_id=submission_id, custom_input=custom_input))
            return True
        except queue.Full:
            return False

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                job = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            if job is None:
                self._queue.task_done()
                break
            try:
                self.process_job(job)
            except Exception as exc:
                logger.exception("Execution worker failed on submission %s: %s", job.submission_id, exc)
                self._mark_system_error(job.submission_id, str(exc))
            finally:
                self._queue.task_done()

    def _mark_system_error(self, submission_id: str, message: str) -> None:
        now_iso = utc_now_iso()

        def _update(items: dict) -> None:
            entry = items.get(submission_id)
            if entry is not None:
                entry["verdict"] = "SE"
                entry["error_message"] = message[:500]
                entry["completed_at"] = now_iso

        submissions_repo.transaction(_update)

    def process_job(self, job: ExecutionJob) -> Optional[SubmissionRecord]:
        submission = submissions_repo.get(job.submission_id)
        if submission is None:
            return None

        def _mark_running(items: dict) -> None:
            entry = items.get(submission.id)
            if entry is not None:
                entry["verdict"] = "RUNNING"

        submissions_repo.transaction(_mark_running)

        problem = problems_repo.get(submission.problem_id)
        exam = exams_repo.get(submission.exam_id)
        if problem is None or exam is None:
            self._mark_system_error(submission.id, "Problem or exam no longer exists.")
            return submissions_repo.get(submission.id)

        time_limit_ms = problem.time_limit_ms or (settings.SANDBOX_DEFAULT_TIMEOUT_SEC * 1000)
        memory_limit_mb = problem.memory_limit_mb or settings.SANDBOX_DEFAULT_MEMORY_MB

        test_results: List[TestResultItem] = []
        passed_tests = 0
        passed_weight = 0
        total_weight = 0
        max_runtime = 0
        overall_verdict: Optional[VerdictType] = None
        error_message: Optional[str] = None

        if submission.mode == "run" and job.custom_input is not None:
            result = self.runner.execute_single_test(
                language=submission.language,
                source_code=submission.source_code,
                stdin_data=job.custom_input,
                expected_output=None,
                time_limit_ms=time_limit_ms,
                memory_limit_mb=memory_limit_mb,
            )
            max_runtime = result.runtime_ms
            if result.status == "SE":
                overall_verdict = "SE"
                error_message = result.error_message
            else:
                test_results.append(
                    TestResultItem(
                        test_case_id="custom",
                        is_sample=True,
                        status=result.status,
                        runtime_ms=result.runtime_ms,
                        stdout_preview=preview_text(result.stdout),
                        expected_preview=None,
                        stderr_preview=preview_text(result.stderr) if result.stderr else None,
                    )
                )
                overall_verdict = result.status
                passed_tests = 1 if result.status == "AC" else 0
                total_tests = 1
                error_message = result.error_message
        else:
            sample_only = submission.mode == "run"
            cases = list_test_cases_for_problem(problem.id, sample_only=sample_only)
            total_tests = len(cases)
            if total_tests == 0:
                overall_verdict = "SE"
                error_message = "No test cases configured for this problem."
            else:
                for tc in cases:
                    total_weight += tc.weight
                    result = self.runner.execute_single_test(
                        language=submission.language,
                        source_code=submission.source_code,
                        stdin_data=tc.input_data,
                        expected_output=tc.expected_output,
                        time_limit_ms=time_limit_ms,
                        memory_limit_mb=memory_limit_mb,
                    )
                    max_runtime = max(max_runtime, result.runtime_ms)

                    if result.status == "SE":
                        overall_verdict = "SE"
                        error_message = result.error_message
                        break

                    if result.status == "AC":
                        passed_tests += 1
                        passed_weight += tc.weight
                    elif overall_verdict is None:
                        overall_verdict = result.status
                        if result.error_message:
                            error_message = result.error_message

                    show_io = tc.is_sample
                    show_err = tc.is_sample or result.status == "RE"
                    test_results.append(
                        TestResultItem(
                            test_case_id=tc.id,
                            is_sample=tc.is_sample,
                            status=result.status,
                            runtime_ms=result.runtime_ms,
                            stdout_preview=preview_text(result.stdout) if show_io else None,
                            expected_preview=preview_text(tc.expected_output) if show_io else None,
                            stderr_preview=(preview_text(result.stderr) if (show_err and result.stderr) else None),
                        )
                    )

                if overall_verdict is None:
                    overall_verdict = "AC"

        earned_points = 0.0
        if submission.mode == "submit" and overall_verdict != "SE" and total_weight > 0:
            problem_ref = next((ref for ref in exam.problems if ref.problem_id == problem.id), None)
            max_points = float(problem_ref.points) if problem_ref else 0.0
            earned_points = round(max_points * (passed_weight / total_weight), 2)

            def _update_session_score(items: dict) -> None:
                entry = items.get(submission.session_id)
                if entry is None:
                    return
                best = entry.setdefault("best_problem_scores", {})
                prev = float(best.get(problem.id, 0.0))
                if earned_points > prev:
                    best[problem.id] = earned_points
                entry["total_score"] = round(sum(float(v) for v in best.values()), 2)

            sessions_repo.transaction(_update_session_score)

        completed_iso = utc_now_iso()

        def _finalize(items: dict) -> SubmissionRecord:
            entry = items.get(submission.id)
            if entry is None:
                raise RuntimeError(f"Submission {submission.id} disappeared during execution.")
            entry["verdict"] = overall_verdict
            entry["passed_tests"] = passed_tests
            entry["total_tests"] = len(test_results) if submission.mode == "run" and job.custom_input is not None else total_tests
            entry["earned_points"] = earned_points
            entry["runtime_ms"] = max_runtime
            entry["error_message"] = error_message
            entry["test_results"] = [item.model_dump() for item in test_results]
            entry["completed_at"] = completed_iso
            return SubmissionRecord.model_validate(entry)

        return submissions_repo.transaction(_finalize)


execution_queue = ExecutionQueueManager()
