"""Trigger a classification run (like the `run` CLI command) and report its outcome."""

import threading
from collections import Counter
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from loguru import logger

from mailtag.config import CONFIG

from ..schemas import ErrorResponse, RunStatus

router = APIRouter()

RUN_THREAD = "mailtag-run"

_busy = threading.Lock()
_status = RunStatus(state="idle")


def reset() -> None:
    """Forget the last run (tests)."""
    global _status
    _status = RunStatus(state="idle")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _worker(run: RunStatus, provider: str, validate: bool) -> None:
    # src/ is on the path both in the container (PYTHONPATH) and under pytest
    from main import start_classification_run

    errors: list[str] = []
    counts: Counter[str] = Counter()
    # run_classification logs connection failures instead of raising: count them as errors
    sink = logger.add(
        lambda m: errors.append(m.record["message"]),
        level="ERROR",
        filter=lambda r: r["thread"].name == RUN_THREAD,
    )
    try:
        ok = start_classification_run(provider, validate, counts=counts)
        if not ok and not errors:  # e.g. an unreadable folder, only logged as a warning
            errors.append("Some mail or folders could not be processed, see the log")
    except Exception as exc:  # noqa: BLE001 - the outcome is reported through /run/status
        logger.exception("Run failed")
        errors.append(f"{type(exc).__name__}: {exc}")
    finally:
        logger.remove(sink)
        run.finished_at = _now()
        run.error = "; ".join(errors) or None
        run.sorted, run.review, run.archived = counts["sorted"], counts["review"], counts["archived"]
        run.state = "error" if errors else "ok"  # last: a reader that sees it sees the rest
        _busy.release()


@router.post(
    "/run",
    status_code=202,
    response_model=RunStatus,
    responses={
        200: {"model": RunStatus, "description": "The run is over (`wait=true`)"},
        403: {"model": ErrorResponse, "description": "Move operations disabled"},
        409: {"model": ErrorResponse, "description": "A run is already in progress"},
    },
    summary="Start a classification run",
)
def start_run(
    response: Response,
    provider: Literal["imap", "gmail", "all"] = "all",
    validate: bool = False,
    wait: bool = False,
):
    """Run `main.py run --provider <provider> [--validate]`.

    Answers 202 at once; poll `/run/status` for the outcome. With `wait=true`, answers 200 with the
    outcome when the run is over: check `state`, and give the client a long timeout. A client that
    disconnects does not stop the run.

    `validate=true` is the read-only dry run. A real run moves mail, so it needs `allow_move`.
    """
    global _status
    if not validate and not CONFIG.webhook.allow_move:
        raise HTTPException(status_code=403, detail="Move operations are disabled")
    if not _busy.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A run is already in progress")

    run = RunStatus(state="running", provider=provider, validate_only=validate, started_at=_now())
    _status = run
    thread = threading.Thread(target=_worker, args=(run, provider, validate), name=RUN_THREAD, daemon=True)
    thread.start()
    if wait:
        thread.join()
        response.status_code = 200
    return run


@router.get("/run/status", response_model=RunStatus, summary="Outcome of the last run")
def run_status():
    """`idle` before any run since startup, then `running`, `ok` or `error`."""
    return _status
