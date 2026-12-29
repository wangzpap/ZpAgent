"""One SQLite record per LangChain tool run, shared by chat and approval resumes."""
import asyncio
import time

import aiosqlite
from langchain_core.callbacks import AsyncCallbackHandler

from sqlite_db import open_database


class ToolMetricsStore:
    async def initialize(self):
        self.db = await open_database()
        self.db.row_factory = aiosqlite.Row
        await self.db.executescript("""
            CREATE TABLE IF NOT EXISTS tool_runs (
                run_id TEXT PRIMARY KEY, name TEXT NOT NULL, server TEXT NOT NULL,
                started_at REAL NOT NULL, duration_ms REAL,
                status TEXT NOT NULL DEFAULT 'unconfirmed', error_type TEXT
            );
            CREATE INDEX IF NOT EXISTS tool_runs_started ON tool_runs(started_at);
            CREATE INDEX IF NOT EXISTS tool_runs_tool ON tool_runs(server, name, started_at);
        """)

    async def close(self):
        await self.db.close()

    async def start(self, run_id, name, server):
        await self.db.execute(
            "INSERT INTO tool_runs(run_id,name,server,started_at) VALUES (?,?,?,?)",
            (str(run_id), name, server, time.time()),
        )

    async def finish(self, run_id, duration, status, error_type):
        await self.db.execute(
            "UPDATE tool_runs SET duration_ms=?, status=?, error_type=? WHERE run_id=?",
            (duration, status, error_type, str(run_id)),
        )

    async def summary(self, hours, catalog, sources):
        # Nearest-rank P95. Unfinished attempts count towards calls, not latency.
        rows = await self.db.execute_fetchall("""
            WITH ranked AS (
                SELECT *, ROW_NUMBER() OVER (
                    PARTITION BY server,name ORDER BY duration_ms IS NULL,duration_ms
                ) AS position,
                COUNT(duration_ms) OVER (PARTITION BY server,name) AS measured
                FROM tool_runs WHERE started_at >= ?
            )
            SELECT server,name,COUNT(*) AS calls,SUM(status='success') AS successes,
                   SUM(status='failed') AS failures, AVG(duration_ms) AS average_ms,
                   MAX(CASE WHEN position=(95*measured+99)/100 THEN duration_ms END) AS p95_ms
            FROM ranked GROUP BY server,name
        """, (time.time() - hours * 3600,))
        empty = dict(calls=0, successes=0, failures=0, average_ms=None, p95_ms=None)
        tools = {}
        for tool in catalog:
            name, server = sources[tool.name]
            tools[(server, name)] = dict(empty, server=server, name=name, display_name=(
                name if tool.display_name == tool.name else tool.display_name
            ))
        for row in rows:
            key = (row["server"], row["name"])
            tools.setdefault(key, {"display_name": row["name"]}).update(dict(row))
        return list(tools.values())

    async def history(self, name, server, hours, offset, *, failed_only=False):
        rows = await self.db.execute_fetchall("""
            SELECT run_id,started_at,duration_ms,status,error_type FROM tool_runs
            WHERE server=? AND name=? AND started_at>=? AND (NOT ? OR status='failed')
            ORDER BY started_at DESC, run_id DESC LIMIT 26 OFFSET ?
        """, (server, name, time.time() - hours * 3600, failed_only, offset))
        return {"items": [dict(row) for row in rows[:25]], "has_more": len(rows) > 25}


class ToolMetricsCallback(AsyncCallbackHandler):
    def __init__(self, store, sources):
        self.store = store
        self.sources = sources
        self.started = {}

    async def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        name = (serialized or {}).get("name")
        if name in self.sources:
            original_name, server = self.sources[name]
            await self.store.start(run_id, original_name, server)
            self.started[run_id] = time.perf_counter()

    async def on_tool_end(self, output, *, run_id, **kwargs):
        failed = getattr(output, "status", None) == "error"
        await self._finish(run_id, "failed" if failed else "success", "ToolError" if failed else None)

    async def on_tool_error(self, error, *, run_id, **kwargs):
        status = "cancelled" if isinstance(error, asyncio.CancelledError) else "failed"
        await self._finish(run_id, status, type(error).__name__)

    async def _finish(self, run_id, status, error_type):
        start = self.started.pop(run_id, None)
        if start is not None:
            await self.store.finish(run_id, (time.perf_counter() - start) * 1000, status, error_type)
