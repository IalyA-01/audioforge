from pathlib import Path

from audioforge.core.models import AudioInfo, ConvertSettings, Job
from audioforge.core.queue import JobQueue


def _job(job_id: str, tmp_path: Path) -> Job:
    source = AudioInfo(
        path=tmp_path / f"{job_id}.wav",
        codec="pcm_s16le",
        container="wav",
        duration_s=1.0,
        bitrate_kbps=706,
        sample_rate=44100,
        channels=2,
        bit_depth=16,
        lossless=True,
        has_cover=False,
        tags={},
    )
    return Job(
        id=job_id,
        source=source,
        settings=ConvertSettings(format="mp3", mode="cbr", bitrate_kbps=192),
        output_path=tmp_path / f"{job_id}.mp3",
    )


def test_queue_runs_jobs_sequentially(tmp_path) -> None:
    queue = JobQueue()
    queue.add(_job("one", tmp_path))
    queue.add(_job("two", tmp_path))
    active: list[str] = []

    def execute(job: Job) -> str:
        active.append(job.id)
        return "ok"

    queue.run(execute)

    assert active == ["one", "two"]
    assert [job.state for job in queue.jobs] == ["done", "done"]


def test_failed_job_does_not_stop_queue(tmp_path) -> None:
    queue = JobQueue()
    queue.add(_job("bad", tmp_path))
    queue.add(_job("good", tmp_path))

    def execute(job: Job) -> str:
        if job.id == "bad":
            raise RuntimeError("conversion failed")
        return "ok"

    queue.run(execute)

    assert queue.jobs[0].state == "failed"
    assert queue.jobs[0].error == "conversion failed"
    assert queue.jobs[1].state == "done"


def test_cancel_one_job(tmp_path) -> None:
    queue = JobQueue()
    job = _job("one", tmp_path)
    queue.add(job)

    queue.cancel(job.id)

    assert job.state == "cancelled"


def test_cancel_all_leaves_pending_and_running_jobs_cancelled(tmp_path) -> None:
    queue = JobQueue()
    queue.add(_job("one", tmp_path))
    queue.add(_job("two", tmp_path))

    queue.cancel_all()

    assert [job.state for job in queue.jobs] == ["cancelled", "cancelled"]


def test_retry_failed_job(tmp_path) -> None:
    queue = JobQueue()
    job = _job("retry", tmp_path)
    job.state = "failed"
    job.error = "old error"
    queue.add(job)

    assert queue.retry(job.id)
    assert job.state == "pending"
    assert job.error is None


def test_remove_and_progress(tmp_path) -> None:
    queue = JobQueue()
    job = _job("remove", tmp_path)
    queue.add(job)
    job.progress = 0.5

    assert queue.overall_progress == 0.5
    assert queue.remove(job.id)
    assert queue.jobs == []


def test_progress_callback_and_summary(tmp_path) -> None:
    queue = JobQueue()
    states: list[str] = []
    progress_updates: list[tuple[str, float]] = []
    queue.on_job_state = lambda job: states.append(job.state)
    queue.on_progress = lambda job: progress_updates.append((job.id, job.progress))

    job = _job("progress", tmp_path)
    queue.add(job)

    assert queue.set_progress(job.id, 0.75)
    queue.run(lambda current: None)

    assert progress_updates == [("progress", 0.75)]
    assert queue.summary.done == 1
    assert queue.overall_progress == 1.0
    assert "running" in states
    assert "done" in states


def test_retry_failed_job_then_run(tmp_path) -> None:
    queue = JobQueue()
    job = _job("retry-run", tmp_path)
    queue.add(job)
    attempts = 0

    def execute(_job: Job) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("try again")

    queue.run(execute)
    assert job.state == "failed"

    assert queue.retry(job.id)
    queue.run(execute)

    assert attempts == 2
    assert job.state == "done"
