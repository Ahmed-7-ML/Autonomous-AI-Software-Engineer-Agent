# Task Manager

A modular Python task manager backed by SQLite.

## Features

- Add tasks
- List tasks (optionally excluding completed ones)
- Complete tasks by ID
- Delete tasks by ID
- Persist data using SQLite

## Architecture

```
taskmanager/
    __init__.py    # Public package exports
    models.py      # Task dataclass
    storage.py     # SQLite persistence layer (TaskStorage)
    manager.py     # High-level API (TaskManager)
tests/
    test_manager.py
```

- `Task` (models.py): a dataclass representing a single task.
- `TaskStorage` (storage.py): thin SQLite wrapper handling schema and CRUD.
- `TaskManager` (manager.py): user-facing API that raises `TaskNotFoundError`
  for missing IDs.

## Usage

```python
from taskmanager import TaskManager

manager = TaskManager("tasks.db")
task = manager.add_task("Write tests")
manager.complete_task(task.id)
manager.list_tasks()
manager.delete_task(task.id)
manager.close()
```

## Running the tests

```bash
pip install -r requirements.txt
pytest
```

## Requirements

Python 3.8+ (standard library only for application code; pytest for tests).