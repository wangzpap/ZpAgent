"""Shared local database location and connection settings."""
from pathlib import Path

import aiosqlite

from config import settings


async def open_database(*, isolation_level=None):
    path = Path(__file__).resolve().parent / Path(settings.SQLITE_PATH).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = await aiosqlite.connect(path, timeout=10, isolation_level=isolation_level)
    try:
        async with db.execute("PRAGMA journal_mode=WAL"):
            pass
        return db
    except BaseException:
        await db.close()
        raise
