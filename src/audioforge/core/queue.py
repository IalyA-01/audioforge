"""Manage conversion jobs and scheduling."""

from collections.abc import Callable
from dataclasses import dataclass
from threading import Event

from audioforge.core.models import Job


JobExecutor = Callable[[Job], object]
JobCallback = Callable[[Job], None]


@dataclass
class QueueSummary:
    pending: int
    running: int
    done: int
    failed: int
    cancelled: int
    skipped: int


class JobQueue:
    """A sequential queue for conversion jobs."""

    def __init__(self) -> None:
        self.jobs: list[Job] = []
        self._cancel_requested = Event()
        self._active_job: Job | None = None
        self.on_job_state: JobCallback | None = None
        self.on_progress: JobCallback | None = None

    def add(self, job: Job) -> None:
        if job.state not in {"pending", "running", "done", "failed", "cancelled", "skipped"}:
            raise ValueError(f"Unknown job state: {job.state}")
        if any(existing.id == job.id for existing in self.jobs):
            raise ValueError(f"Duplicate job id: {job.id}")
        self.jobs.append(job)

    def remove(self, job_id: str) -> bool:
        for index, job in enumerate(self.jobs):
            if job.id == job_id:
                if job is self._active_job:
                    self.cancel(job_id)
                    return True
                del self.jobs[index]
                return True
        return False

    def cancel(self, job_id: str) -> bool:
        for job in self.jobs:
            if job.id == job_id:
                if job.state in {"done", "failed", "skipped"}:
                    return False
                job.state = "cancelled"
                job.error = None
                job.progress = 0.0 if job.progress == 0.0 else job.progress
                if job is self._active_job:
                    self._cancel_requested.set()
                self._notify_state(job)
                return True
        return False

    def cancel_all(self) -> None:
        self._cancel_requested.set()
        for job in self.jobs:
            if job.state not in {"done", "failed", "skipped", "cancelled"}:
                job.state = "cancelled"
                job.error = None
                self._notify_state(job)

    def retry(self, job_id: str) -> bool:
        for job in self.jobs:
            if job.id == job_id:
                if job.state not in {"failed", "cancelled"}:
                    return False
                job.state = "pending"
                job.progress = 0.0
                job.error = None
                self._notify_state(job)
                return True
        return False

    def retry_failed(self) -> int:
        retried = 0
        for job in self.jobs:
            if job.state == "failed":
                job.state = "pending"
                job.progress = 0.0
                job.error = None
                self._notify_state(job)
                retried += 1
        return retried

    def skip(self, job_id: str) -> bool:
        for job in self.jobs:
            if job.id == job_id and job.state == "pending":
                job.state = "skipped"
                job.progress = 0.0
                job.error = None
                self._notify_state(job)
                return True
        return False

    def set_progress(self, job_id: str, progress: float) -> bool:
        for job in self.jobs:
            if job.id == job_id:
                job.progress = min(max(progress, 0.0), 1.0)
                if self.on_progress:
                    self.on_progress(job)
                return True
        return False

    @property
    def overall_progress(self) -> float:
        if not self.jobs:
            return 0.0
        return sum(job.progress for job in self.jobs) / len(self.jobs)

    @property
    def summary(self) -> QueueSummary:
        counts = {state: 0 for state in (
            "pending", "running", "done", "failed", "cancelled", "skipped"
        )}
        for job in self.jobs:
            counts[job.state] = counts.get(job.state, 0) + 1
        return QueueSummary(**counts)

    def clear_finished(self) -> int:
        before = len(self.jobs)
        self.jobs = [
            job for job in self.jobs
            if job.state not in {"done", "cancelled", "skipped"}
        ]
        return before - len(self.jobs)

    def run(self, executor: JobExecutor) -> None:
        """Run pending jobs sequentially, continuing after individual failures."""
        self._cancel_requested.clear()
        for job in self.jobs:
            if self._cancel_requested.is_set():
                if job.state == "pending":
                    job.state = "cancelled"
                    self._notify_state(job)
                continue

            if job.state not in {"pending", "failed", "cancelled"}:
                continue

            if job.state == "cancelled":
                continue

            job.state = "running"
            job.error = None
            self._active_job = job
            self._notify_state(job)

            try:
                executor(job)
                if self._cancel_requested.is_set() or job.state == "cancelled":
                    if job.state != "cancelled":
                        job.state = "cancelled"
                        self._notify_state(job)
                else:
                    job.state = "done"
                    job.progress = 1.0
                    self._notify_state(job)
            except Exception as error:
                if job.state != "cancelled":
                    job.state = "failed"
                    job.error = str(error)
                    self._notify_state(job)

        self._active_job = None

    def _notify_state(self, job: Job) -> None:
        if self.on_job_state:
            self.on_job_state(job)
