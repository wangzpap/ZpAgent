from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from checkpoint.base import CheckpointStore
from sqlite_db import open_database


class SQLiteCheckpointStore(CheckpointStore):
    async def initialize(self):
        self.db = await open_database(isolation_level="DEFERRED")
        self.saver = AsyncSqliteSaver(self.db)
        await self.saver.setup()

    def get_checkpointer(self):
        return self.saver

    async def close(self):
        await self.db.close()
