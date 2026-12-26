"""SQLite persistence layer for tasks."""

import sqlite3
from typing import List, Optional

from taskmanager.models import Task

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    completed INTEGER NOT NULL DEFAULT 0
);
"""


class TaskStorage:
    """Thin wrapper around a SQLite database storing tasks."""

    def __init__(self, db_path: str) -> None:
        """Open (or create) the database and ensure the schema exists.

        Args:
            db_path: File path of the SQLite database.
        """
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(_SCHEMA)
        self._conn.commit()

    def add(self, task: Task) -> Task:
        """Insert a task and return it with its assigned ID."""
        cur = self._conn.execute(
            "INSERT INTO tasks (title, completed) VALUES (?, ?)",
            (task.title, int(task.completed)),
        )
        self._conn.commit()
        task.id = cur.lastrowid
        return task

    def list(self) -> List[Task]:
        """Return all tasks ordered by ID."""
        rows = self._conn.execute(
            "SELECT id, title, completed FROM tasks ORDER BY id"
        ).fetchall()
        return [self._row_to_task(r) for r in rows]

    def get(self, task_id: int) -> Optional[Task]:
        """Return the task with the given ID, or None."""
        row = self._conn.execute(
            "SELECT id, title, completed FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        return self._row_to_task(row) if row else None

    def complete(self, task_id: int) -> Optional[Task]:
        """Mark a task as completed; return the updated task or None."""
        task = self.get(task_id)
        if task is None:
            return None
        self._conn.execute(
            "UPDATE tasks SET completed = 1 WHERE id = ?", (task_id,)
        )
        self._conn.commit()
        task.completed = True
        return task

    def delete(self, task_id: int) -> bool:
        """Delete a task by ID. Return True if a row was removed."""
        cur = self._conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def close(self) -> None:
        """Close the underlying database connection."""
        self._conn.close()

    @staticmethod
    def _row_to_task(row: sqlite3.Row) -> Task:
        """Convert a database row into a Task instance."""
        return Task(id=row["id"], title=row["title"], completed=bool(row["completed"]))