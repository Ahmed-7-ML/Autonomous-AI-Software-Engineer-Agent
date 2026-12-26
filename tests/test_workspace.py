import pytest

from swe_agent.workspace import MARKER_NAME, Workspace, WorkspaceError


def test_resolve_accepts_nested_relative_paths(workspace):
    assert workspace.resolve("a/b/c.py") == workspace.root / "a" / "b" / "c.py"


@pytest.mark.parametrize("bad", ["../escape.txt", "a/../../escape.txt", "/etc/passwd"])
def test_resolve_rejects_paths_outside_workspace(workspace, bad):
    with pytest.raises(WorkspaceError, match="outside the permitted workspace"):
        workspace.resolve(bad)


def test_new_workspace_is_marked_and_reset_keeps_the_marker(workspace):
    assert workspace.is_managed
    (workspace.root / "pkg").mkdir()
    (workspace.root / "pkg" / "x.py").write_text("x = 1\n")
    (workspace.root / "README.md").write_text("hi")
    workspace.reset()
    assert [p.name for p in workspace.root.iterdir()] == [MARKER_NAME]


def test_reset_refuses_a_folder_it_did_not_create(tmp_path):
    existing = tmp_path / "my_real_project"
    existing.mkdir()
    (existing / "important.py").write_text("keep me")
    ws = Workspace(existing)          # allowed: the agent may extend an existing project...
    assert not ws.is_managed
    with pytest.raises(WorkspaceError, match="Refusing to clean"):
        ws.reset()                    # ...but it can never be wiped
    assert (existing / "important.py").read_text() == "keep me"


def test_list_files_is_recursive_and_ignores_noise(workspace):
    (workspace.root / "pkg" / "__pycache__").mkdir(parents=True)
    (workspace.root / "pkg" / "__pycache__" / "x.pyc").write_text("")
    (workspace.root / ".pytest_cache").mkdir()
    (workspace.root / ".pytest_cache" / "v").write_text("")
    (workspace.root / "pkg" / "mod.py").write_text("x = 1\n")
    (workspace.root / "README.md").write_text("hi")
    assert workspace.list_files() == ["README.md", "pkg/mod.py"]
