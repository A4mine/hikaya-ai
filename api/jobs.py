"""
api/jobs.py - Background jobs. Generating a film takes minutes, so the API starts the work
in a separate thread and immediately returns a job id that the interface can poll.
"""
import threading
import time
import traceback
import uuid

JOBS: dict = {}
_LOCK = threading.Lock()
_ONE_FILM = threading.Lock()          # one film at a time: two renders together would be very slow


def _update(job_id: str, **fields):
    with _LOCK:
        JOBS[job_id].update(fields)


def start(function, *args, **kwargs) -> str:
    job_id = uuid.uuid4().hex[:10]
    JOBS[job_id] = {"job_id": job_id, "status": "queued", "progress": 0.0, "message": "Waiting",
                    "result": None, "error": None, "created": time.time()}

    def worker():
        with _ONE_FILM:
            _update(job_id, status="running")
            try:
                def progress(fraction, message):
                    _update(job_id, progress=round(float(fraction), 3), message=message)
                result = function(*args, progress=progress, **kwargs)
                _update(job_id, status="done", progress=1.0, message="Finished", result=result)
            except Exception as error:
                traceback.print_exc()
                _update(job_id, status="error", error=str(error), message="Failed")

    threading.Thread(target=worker, daemon=True).start()
    return job_id


def get(job_id: str):
    """The state of a job; "ahead" = how many films are before it in the queue."""
    job = JOBS.get(job_id)
    if job is None:
        return None
    ahead = sum(j["status"] in ("queued", "running") and j["created"] < job["created"] for j in JOBS.values())
    return {**job, "ahead": ahead if job["status"] == "queued" else 0}
