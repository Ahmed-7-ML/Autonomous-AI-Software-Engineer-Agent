"""Offline test doubles: a scripted chat model that "writes" a small SQLite task manager.

The script makes the same tool calls a real model would: build the project with a deliberate
persistence bug, run the tests, read the failure, fix the bug, re-test, write the QA report.
"""
from typing import Any, Dict, List

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

DB = '''"""SQLite persistence layer for the task manager."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    completed INTEGER NOT NULL DEFAULT 0
)"""


def connect(db_path: str | Path = "tasks.db") -> sqlite3.Connection:
    """Open (and initialise) the database at ``db_path``."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    conn.commit()
    return conn
'''

def manager(commit_on_delete: bool) -> str:
    delete_commit = "        self._conn.commit()\n" if commit_on_delete else ""
    return f'''"""Business logic for the task manager."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from taskmanager.database import connect


@dataclass
class Task:
    """A single to-do item."""

    id: int
    title: str
    completed: bool = False


class TaskManager:
    """CRUD operations over a SQLite-backed task list."""

    def __init__(self, db_path: str | Path = "tasks.db") -> None:
        self._conn = connect(db_path)

    def add_task(self, title: str) -> Task:
        """Add a task and return it."""
        if not title.strip():
            raise ValueError("Task title must not be empty")
        cur = self._conn.execute("INSERT INTO tasks (title) VALUES (?)", (title.strip(),))
        self._conn.commit()
        return Task(id=cur.lastrowid, title=title.strip())

    def list_tasks(self) -> list[Task]:
        """Return all tasks ordered by id."""
        rows = self._conn.execute("SELECT id, title, completed FROM tasks ORDER BY id").fetchall()
        return [Task(r["id"], r["title"], bool(r["completed"])) for r in rows]

    def complete_task(self, task_id: int) -> bool:
        """Mark a task complete. Returns False if the id does not exist."""
        cur = self._conn.execute("UPDATE tasks SET completed = 1 WHERE id = ?", (task_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def delete_task(self, task_id: int) -> bool:
        """Delete a task. Returns False if the id does not exist."""
        cur = self._conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
{delete_commit}        return cur.rowcount > 0

    def close(self) -> None:
        """Close the database connection."""
        self._conn.close()
'''

CLI = '''"""Command-line interface for the task manager."""
from __future__ import annotations

import argparse

from taskmanager.manager import TaskManager


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(prog="tasks")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    sub.add_parser("add").add_argument("title")
    sub.add_parser("done").add_argument("task_id", type=int)
    sub.add_parser("delete").add_argument("task_id", type=int)
    args = parser.parse_args(argv)
    tm = TaskManager()
    if args.cmd == "add":
        print(f"Added #{tm.add_task(args.title).id}")
    elif args.cmd == "list":
        for t in tm.list_tasks():
            print(f"[{'x' if t.completed else ' '}] {t.id}: {t.title}")
    elif args.cmd == "done":
        print("Done" if tm.complete_task(args.task_id) else "Not found")
    elif args.cmd == "delete":
        print("Deleted" if tm.delete_task(args.task_id) else "Not found")
    tm.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

TESTS = '''import pytest

from taskmanager.manager import TaskManager


def make(tmp_path):
    return TaskManager(tmp_path / "t.db")


def test_add_and_list(tmp_path):
    tm = make(tmp_path)
    tm.add_task("write code")
    assert [t.title for t in tm.list_tasks()] == ["write code"]


def test_complete_task(tmp_path):
    tm = make(tmp_path)
    t = tm.add_task("a")
    assert tm.complete_task(t.id) is True
    assert tm.list_tasks()[0].completed is True


def test_delete_task(tmp_path):
    tm = make(tmp_path)
    t = tm.add_task("a")
    assert tm.delete_task(t.id) is True
    assert tm.list_tasks() == []


def test_persistence_after_reopen(tmp_path):
    tm = make(tmp_path)
    tm.add_task("keep me")
    tm.close()
    assert [t.title for t in make(tmp_path).list_tasks()] == ["keep me"]


def test_delete_persists_after_reopen(tmp_path):
    tm = make(tmp_path)
    t = tm.add_task("temp")
    tm.delete_task(t.id)
    tm.close()
    assert make(tmp_path).list_tasks() == []


def test_unknown_id_returns_false(tmp_path):
    tm = make(tmp_path)
    assert tm.complete_task(999) is False
    assert tm.delete_task(999) is False


def test_empty_title_rejected(tmp_path):
    with pytest.raises(ValueError):
        make(tmp_path).add_task("   ")
'''

def W(path, content): return ("write_file", {"relative_path": path, "content": content})

SCRIPT = [
    ("list_project_files", {}),
    ("create_directory", {"relative_path": "taskmanager"}),
    ("create_directory", {"relative_path": "tests"}),
    W("README.md", "# Task Manager\n\nSQLite-backed CLI task manager.\n\nUsage: `python -m taskmanager.cli add \"title\"`\n"),
    W("requirements.txt", "pytest>=7\n"),
    W("taskmanager/__init__.py", '"""Task manager package."""\n'),
    W("taskmanager/database.py", DB),
    W("taskmanager/manager.py", manager(commit_on_delete=False)),   # <- deliberate bug
    W("taskmanager/cli.py", CLI),
    W("tests/test_manager.py", TESTS),
    ("run_pytest", {"test_path": "tests"}),                          # fails
    ("read_file", {"relative_path": "taskmanager/manager.py"}),
    W("taskmanager/manager.py", manager(commit_on_delete=True)),     # fix
    ("run_pytest", {"test_path": "tests"}),                          # passes
    ("list_project_files", {}),
    ("write_qa_report", {"report_markdown": "# QA Report\n\n- 7 tests, all passing after 1 fix cycle.\n- Bug fixed: delete_task did not commit.\n"}),
]


RATE_LIMIT_MESSAGE = (
    "Error code: 429 - {'error': {'message': 'Rate limit reached for model `qwen/qwen3.8-27b` "
    "on output tokens per minute (OTPM): Limit 1000, Used 308, Requested 748. "
    "Please try again in 3.36s.', 'type': 'tokens', 'code': 'rate_limit_exceeded'}}"
)


class RateLimitError(Exception):
    """Same class name as groq.RateLimitError, which is how the runner recognises it."""


class ScriptedChatModel(BaseChatModel):
    """Plays back SCRIPT, one tool call per turn.

    `controls` can hold {"fail_at": N, "fail_times": K}: the model raises a 429 K times
    when it is asked for turn N (N = number of tool results so far).
    """

    script: List[Any] = Field(default_factory=lambda: list(SCRIPT))
    controls: Dict[str, int] = Field(default_factory=dict)

    @property
    def _llm_type(self) -> str:
        return "scripted-test-model"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedChatModel":
        return self

    def _generate(self, messages: List[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        n = sum(isinstance(m, ToolMessage) for m in messages)
        if self.controls.get("fail_times", 0) > 0 and n == self.controls.get("fail_at", -1):
            self.controls["fail_times"] -= 1
            raise RateLimitError(RATE_LIMIT_MESSAGE)
        if n < len(self.script):
            name, args = self.script[n]
            msg = AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{n}", "type": "tool_call"}])
        else:
            msg = AIMessage(content="Project built: all tests passing. See QA_REPORT.md.")
        return ChatResult(generations=[ChatGeneration(message=msg)])


TOTAL_TOOL_CALLS = len(SCRIPT)
