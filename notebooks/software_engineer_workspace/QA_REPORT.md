# QA Report — Task Manager (SQLite)

## What was built

A modular Python task manager backed by SQLite, using only the standard
library for application code.

### File tree
```
README.md
requirements.txt
taskmanager/
    __init__.py    # Public exports: Task, TaskStorage, TaskManager
    models.py      # Task dataclass (id, title, completed) with title validation
    storage.py     # TaskStorage: SQLite schema + CRUD (add/list/get/complete/delete)
    manager.py     # TaskManager: high-level API, raises TaskNotFoundError
tests/
    test_manager.py
```

### Features delivered
1. Add tasks — `TaskManager.add_task(title)`
2. List tasks — `TaskManager.list_tasks(include_completed=True)`
3. Complete tasks by ID — `TaskManager.complete_task(task_id)`
4. Delete tasks by ID — `TaskManager.delete_task(task_id)`
5. Persistence via SQLite — data survives closing and reopening the DB.

## Test results (final run)

```
PYTEST EXIT CODE: 0
STATUS: PASSED
9 passed in 0.44s
```

All 9 tests passed:
- add task returns task with ID
- add task rejects blank title (ValueError)
- list returns all tasks in order
- list excludes completed when requested
- complete marks task completed
- complete missing ID raises TaskNotFoundError
- delete removes task
- delete missing ID raises TaskNotFoundError
- data persists after reopening the database

## Fixes made

- The initial `tests/test_manager.py` write was truncated (syntax error:
  unclosed parenthesis). Rewrote the complete, valid file; no application
  code changes were required.

## Acceptance criteria

- [x] CRUD operations work correctly (add/list/complete/delete covered).
- [x] Data persists after reopening the database (verified by test).
- [x] All tests pass (9/9).

## Known limitations

- No CLI entry point (library API only).
- Single connection per manager; not designed for concurrent multi-process writes.
- No task editing (update title) feature, as it was not in the requirements.