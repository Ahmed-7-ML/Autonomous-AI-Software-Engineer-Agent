"""High-level Task Manager API."""

from typing import List, Optional

from taskmanager.models import Task
from taskmanager.storage import TaskStorage


class TaskNotFoundError(Exception):
    """Raised when an operation references a task ID that does not exist."""


class TaskManager:
    """User-facing API for managing tasks backed by SQLite."""

    def __init__(self, db_path: str) -> None:
        """Create a manager over the given SQLite database file.

        Args:
            db_path: Path to the SQLite database file.
        """
        self._storage = TaskStorage(db_path)

    def add_task(self, title: str) -> Task:
        """Add a new task and return the persisted Task."""
        return self._storage.add(Task(id=None, title=title))

    def list_tasks(self, include_completed: bool = True) -> List[Task]:
        """Return all tasks, optionally excluding completed ones."""
        tasks = self._storage.list()
        if not include_completed:
            tasks = [t for t in tasks if not t.completed]
        return tasks

    def complete_task(self, task_id: int) -> Task:
        """Mark a task as completed and return it.

        Raises:
            TaskNotFoundError: If no task has the given ID.
        """
        task = self._storage.complete(task_id)
        if task is None:
            raise TaskNotFoundError(f"No task with id {task_id}")
        return task

    def delete_task(self, task_id: int) -> None:
        """Delete a task by ID.

        Raises:
            TaskNotFoundError: If no task has the given ID.
        """
        if not self._storage.delete(task_id):
            raise TaskNotFoundError(f"No task with id {task_id}")

    def close(self) -> None:
        """Close the underlying database connection."""
        self._storage.close()