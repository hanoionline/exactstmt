from __future__ import annotations

import asyncio
import logging
import time

from app.config import TMP_DIR, settings
from app.database import Database

logger = logging.getLogger(__name__)


def purge_old_temp_files() -> int:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    cutoff = time.time() - (settings.file_retention_minutes * 60)
    removed = 0
    for f in TMP_DIR.glob("*"):
        try:
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)
                removed += 1
        except Exception:
            continue
    return removed


async def zero_retention_loop(db: Database, interval_seconds: int = 120) -> None:
    """Zero-Retention Privacy Worker: purges expired statement payloads & temp files."""
    while True:
        try:
            purged_db = db.purge_expired_conversions()
            purged_files = purge_old_temp_files()
            if purged_db or purged_files:
                logger.info(
                    "Zero-retention cleanup purged %d DB conversions and %d temp files",
                    purged_db,
                    purged_files,
                )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Cleanup loop error: %s", exc)
        await asyncio.sleep(interval_seconds)
