import sys

import pytest
from fakes import ScriptedChatModel

from swe_agent import cli


@pytest.fixture
def fake_llm(monkeypatch):
    monkeypatch.setattr(cli, "build_llm", lambda settings: ScriptedChatModel())
    monkeypatch.setenv("GROQ_API_KEY", "test-key")


def test_end_to_end_run_is_verified(fake_llm, tmp_path, capsys):
    rc = cli.main(["--workspace", str(tmp_path / "ws"), "Build a task manager"])
    out = capsys.readouterr().out
    assert rc == cli.EXIT_OK
    assert "✅ VERIFIED" in out and "taskmanager/manager.py" in out


def test_requirements_from_file(fake_llm, tmp_path):
    req = tmp_path / "req.md"
    req.write_text("Build a task manager")
    assert cli.main(["--workspace", str(tmp_path / "ws"), "--file", str(req)]) == cli.EXIT_OK


def test_missing_api_key_exits_with_error(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)                       # no .env here
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert cli.main(["x"]) == cli.EXIT_ERROR
    assert "GROQ_API_KEY is not set" in capsys.readouterr().err


def test_refuses_to_clean_a_folder_it_did_not_create(fake_llm, tmp_path, capsys):
    existing = tmp_path / "real_project"
    existing.mkdir()
    (existing / "keep.py").write_text("x = 1\n")
    assert cli.main(["--workspace", str(existing), "Build a task manager"]) == cli.EXIT_ERROR
    assert (existing / "keep.py").exists()
    assert "Refusing to clean" in capsys.readouterr().err


def test_keep_workspace_allows_existing_folder(fake_llm, tmp_path):
    existing = tmp_path / "real_project"
    existing.mkdir()
    (existing / "keep.py").write_text("x = 1\n")
    rc = cli.main(["--workspace", str(existing), "--keep-workspace", "--no-verify", "Build a task manager"])
    assert rc == cli.EXIT_OK and (existing / "keep.py").exists()


def test_show_graph_prints_mermaid(fake_llm, tmp_path, capsys):
    assert cli.main(["--workspace", str(tmp_path / "ws"), "--show-graph"]) == cli.EXIT_OK
    assert "graph" in capsys.readouterr().out.lower()
