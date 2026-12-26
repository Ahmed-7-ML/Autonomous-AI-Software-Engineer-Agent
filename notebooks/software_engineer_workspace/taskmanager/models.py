"""Data models for the Task Manager."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class Task:
    """A single task with an optional ID and completion flag.

    Attributes:
        id: Database primary key (None until persisted).
        title: Human-readable task title.
        completed: Whether the task is done.
    """

    id: Optional[int]
    title: str
    completed: bool = False

    def __post_init__(self) -> None:
        """Validate the title on construction."""
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("Task title must be a non-empty string")
        self.title = self.title.strip()