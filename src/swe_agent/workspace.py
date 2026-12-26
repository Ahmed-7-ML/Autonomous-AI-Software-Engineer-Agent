"""A restricted project folder that every agent tool operates inside."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import List, Union

MARKER_NAME = ".swe_agent_workspace"
IGNORED_DIRS = frozenset({"__pycache__", ".pytest_cache", ".git", ".venv", "venv", "node_modules"})
IGNORED_FILES = frozenset({MARKER_NAME})

class WorkspaceError(Exception):
    """Raised for unsafe or invalid workspace operations."""

class Workspace:
    """The only place the agent may read or write.

    A new or empty folder is stamped with a marker file. `reset()` refuses to delete
    anything in a folder that does not carry the marker, so pointing the workspace at
    an existing project can never wipe it.
    """

    def __init__(self, root: Union[str, Path]) -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        marker = self.root / MARKER_NAME
        if not marker.exists() and not any(self.root.iterdir()):
            marker.write_text("Managed by swe_agent. reset() may delete this folder's contents.\n", encoding="utf-8")

    @property
    def is_managed(self) -> bool:
        return (self.root / MARKER_NAME).is_file()

    def resolve(self, relative_path: str) -> Path:
        """Resolve a relative path, rejecting anything that escapes the workspace."""
        candidate = (self.root / relative_path).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError:
            raise WorkspaceError("Path is outside the permitted workspace.") from None
        return candidate

    def reset(self) -> None:
        """Delete everything inside the workspace (only if this tool created it)."""
        if not self.is_managed:
            raise WorkspaceError(
                f"Refusing to clean '{self.root}': it was not created by swe_agent "
                "(no marker file). Use an empty folder, or keep its contents."
            )
        for child in self.root.iterdir():
            if child.name == MARKER_NAME:
                continue
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()

    def list_files(self) -> List[str]:
        """All files (including those in sub-folders), relative to the root, sorted."""
        return sorted(
            p.relative_to(self.root).as_posix()
            for p in self.root.rglob("*")
            if p.is_file()
            and p.name not in IGNORED_FILES
            and not (set(p.relative_to(self.root).parts) & IGNORED_DIRS)
        )
