from datetime import datetime
from uuid import uuid4

import aiosqlite

from conversation.base import ConversationStore
from sqlite_db import open_database


class SQLiteConversationStore(ConversationStore):
    async def initialize(self):
        self.db = await open_database()
        self.db.row_factory = aiosqlite.Row
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL, pinned_at TEXT
            )
        """)

    async def close(self):
        await self.db.close()

    async def create_conversation(self):
        conversation_id = str(uuid4())
        now = datetime.now().isoformat()
        await self.db.execute(
            "INSERT INTO conversations (id,title,created_at,updated_at) VALUES (?,?,?,?)",
            (conversation_id, "新对话", now, now),
        )
        return conversation_id

    async def get_conversations(self):
        rows = await self.db.execute_fetchall(
            "SELECT * FROM conversations ORDER BY pinned_at DESC, updated_at DESC"
        )
        return [dict(row) for row in rows]

    async def get_conversation(self, conversation_id):
        async with self.db.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)) as cursor:
            row = await cursor.fetchone()
        return dict(row) if row else None

    async def delete_conversation(self, conversation_id):
        async with self.db.execute("DELETE FROM conversations WHERE id=?", (conversation_id,)) as cursor:
            return cursor.rowcount > 0

    async def conversation_exists(self, conversation_id):
        return await self.get_conversation(conversation_id) is not None

    async def update_title(self, conversation_id, title):
        await self.db.execute("UPDATE conversations SET title=? WHERE id=?", (title, conversation_id))

    async def pin(self, conversation_id):
        return await self._set_pin(conversation_id, datetime.now().isoformat())

    async def unpin(self, conversation_id):
        return await self._set_pin(conversation_id, None)

    async def _set_pin(self, conversation_id, timestamp):
        async with self.db.execute(
            "UPDATE conversations SET pinned_at=? WHERE id=?", (timestamp, conversation_id)
        ) as cursor:
            return cursor.rowcount > 0

    async def touch(self, conversation_id):
        await self.db.execute(
            "UPDATE conversations SET updated_at=? WHERE id=?", (datetime.now().isoformat(), conversation_id)
        )
