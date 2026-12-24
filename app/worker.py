"""Database-backed workers for deployments with shared persistent storage."""
import time
import click

from . import excel_runner, library, settings
from .db import get_db


def claim():
    db = get_db()
    rows = db.query("SELECT id FROM jobs WHERE status='queued' ORDER BY created_at, id LIMIT 10")
    for row in rows:
        changed = db.execute(
            "UPDATE jobs SET status='running', updated_at=? WHERE id=? AND status='queued'",
            (library.now_iso(), row["id"]),
        )
        if changed == 1:
            return row["id"]
    return None


@click.command("job-worker")
@click.option("--once", is_flag=True, help="Run at most one queued job and exit.")
@click.option("--resume", help="Resume one interrupted job after stopping its previous worker.")
def worker(once, resume):
    if not settings.worker_mode:
        raise click.ClickException("Enable SAC_JOB_WORKER on the web and worker processes.")
    if resume:
        count = get_db().execute(
            "UPDATE jobs SET status='queued', updated_at=? WHERE id=? AND status='running'",
            (library.now_iso(), resume),
        )
        if not count:
            raise click.ClickException("No interrupted running job with this ID.")
    while True:
        job_id = claim()
        if job_id:
            excel_runner._run(job_id)
        if once:
            return
        if not job_id:
            time.sleep(2)
