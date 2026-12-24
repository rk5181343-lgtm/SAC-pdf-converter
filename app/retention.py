"""Scheduled maintenance for isolated firm deployments. Preview by default."""
from datetime import datetime, timedelta, timezone
import click
from . import library
from .db import get_db


@click.command("expire-batches")
@click.option("--hours", default=24, type=click.IntRange(1, 87600), show_default=True)
@click.option("--apply", is_flag=True, help="Delete eligible batches and their documents.")
def expire(hours, apply):
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    db = get_db()
    predicate = """updated_at < ? AND status IN ('open','done','failed')
                 AND NOT EXISTS (SELECT 1 FROM jobs WHERE batch_id=batches.id
                                 AND status IN ('queued','running'))"""
    batches = db.query("SELECT id FROM batches WHERE " + predicate, (cutoff,))
    click.echo(f"{len(batches)} batches eligible before {cutoff}")
    if apply:
        removed = 0
        for batch in batches:
            key = batch["id"]
            if db.query_one("SELECT id FROM batches WHERE id=? AND " + predicate, (key, cutoff)):
                removed += int(library.delete_batch(key))
        click.echo(f"Removed {removed} batches")
