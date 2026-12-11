import uuid
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tax_core.models import JobStatus

from workers import tasks


def test_task_failure_marks_job_failed_without_exposing_exception_text():
    job = SimpleNamespace(
        status=JobStatus.running,
        progress=35,
        message=None,
        result={"analysis_id": "sample"},
    )
    session = Mock()
    session.get.return_value = job
    session_context = Mock()
    session_context.__enter__ = Mock(return_value=session)
    session_context.__exit__ = Mock(return_value=False)
    job_id = uuid.uuid4()

    with patch.object(tasks, "SyncSession", return_value=session_context):
        tasks._mark_job_failed(job_id, "ValueError")

    assert job.status is JobStatus.failed
    assert job.progress == 35
    assert job.message == "Processing failed. Check the source file and try again or contact support."
    assert job.result == {"analysis_id": "sample", "failure_type": "ValueError"}
    session.commit.assert_called_once()


def test_failure_signal_ignores_non_worker_tasks():
    with patch.object(tasks, "_mark_job_failed") as mark_job_failed:
        tasks.mark_failed_job_from_task(
            sender=SimpleNamespace(name="other.task"),
            args=[str(uuid.uuid4())],
            exception=RuntimeError("secret details"),
        )

    mark_job_failed.assert_not_called()
