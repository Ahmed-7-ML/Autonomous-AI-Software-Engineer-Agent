"""Pytest tests for the Task Manager package."""

import pytest

from taskmanager.manager import TaskManager, TaskNotFoundError


@pytest.fixture
def db_path(tmp_path):
    """Return a fresh SQLite database path inside the tmp directory."""
    return str(tmp_path / "tasks.db")


def test_add_task_returns_task_with_id(db_path):
    """Adding a task returns a Task with a non-None ID."""
    manager = TaskManager(db_path)
    task = manager.add_task("Write tests")
    assert task.id is not None
    assert task.title == "Write tests"
    assert task.completed is False
    manager.close()


def test_add_task_rejects_empty_title(db_path):
    """Adding a task with a blank title raises ValueError."""
    manager = TaskManager(db_path)
    with pytest.raises(ValueError):
        manager.add_task("   ")
    manager.close()


def test_list_tasks_returns_all(db_path):
    """list_tasks returns every added task in insertion order."""
    manager = TaskManager(db_path)
    manager.add_task("First")
    manager.add_task("Second")
    tasks = manager.list_tasks()
    assert [t.title for t in tasks] == ["First", "Second"]
    manager.close()


def test_list_tasks_excludes_completed(db_path):
    """list_tasks(include_completed=False) hides completed tasks."""
    manager = TaskManager(db_path)
    t2 = manager.add_task("Done")
    manager.complete_task(t2.id)
    remaining = manager.list_tasks(include_completed=False)
    assert [t.title for t in remaining] == []
    manager.close()


def test_complete_task_marks_completed(db_path):
    """complete_task marks the task as completed."""
    manager = TaskManager(db_path)
    task = manager.add_task("Finish")
    completed = manager.complete_task(task.id)
    assert completed.completed is True
    assert completed.id == task.id
    manager.close()


def test_complete_missing_task_raises(db_path):
    """Completing a non-existent task raises TaskNotFoundError."""
    manager = TaskManager(db_path)
    with pytest.raises(TaskNotFoundError):
        manager.complete_task(999)
    manager.close()


def test_delete_task_removes_task(db_path):
    """delete_task removes the task from the list."""
    manager = TaskManager(db_path)
    task = manager.add_task("Delete me")
    manager.delete_task(task.id)
    assert manager.list_tasks() == []
    manager.close()


def test_delete_missing_task_raises(db_path):
    """Deleting a non-existent task raises TaskNotFoundError."""
    manager = TaskManager(db_path)
    with pytest.raises(TaskNotFoundError):
        manager.delete_task(42)
    manager.close()


def test_data_persists_after_reopen(db_path):
    """Tasks persist across separate TaskManager instances (reopened DB)."""
    manager = TaskManager(db_path)
    task = manager.add_task("Persisted")
    manager.complete_task(task.id)
    manager.close()

    reopened = TaskManager(db_path)
    tasks = reopened.list_tasks()
    assert len(tasks) == 1
    assert tasks[0].title == "Persisted"
    assert tasks[0].completed is True
    reopened.close()