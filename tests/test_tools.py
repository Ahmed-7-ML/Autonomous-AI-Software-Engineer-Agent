import json

import pytest

from swe_agent.tools import build_tools, report_passed, run_pytest_in

PASSING_TEST = "def test_ok():\n    assert 1 + 1 == 2\n"
FAILING_TEST = "def test_bad():\n    assert 1 + 1 == 3\n"


@pytest.fixture
def tools(workspace):
    return {t.name: t for t in build_tools(workspace, pytest_timeout=20)}


def test_exposes_the_six_expected_tools(tools):
    assert set(tools) == {
        "create_directory", "write_file", "read_file",
        "list_project_files", "run_pytest", "write_qa_report",
    }


def test_write_and_read_round_trip_with_nested_path(tools):
    assert tools["write_file"].invoke({"relative_path": "pkg/a.txt", "content": "hello"}).startswith("SUCCESS")
    assert tools["read_file"].invoke({"relative_path": "pkg/a.txt"}) == "hello"


def test_write_file_blocks_escape_and_empty_content(tools, workspace):
    out = tools["write_file"].invoke({"relative_path": "../evil.txt", "content": "x"})
    assert "outside the permitted workspace" in out
    assert not (workspace.root.parent / "evil.txt").exists()
    assert tools["write_file"].invoke({"relative_path": "a.txt", "content": "   "}).startswith("ERROR: Empty")


def test_write_file_rejects_invalid_python_and_writes_nothing(tools, workspace):
    out = tools["write_file"].invoke({"relative_path": "bad.py", "content": "def broken(:\n    pass\n"})
    assert out.startswith("ERROR") and "syntax error on line 1" in out
    assert not (workspace.root / "bad.py").exists()


def test_write_file_accepts_non_python_without_syntax_check(tools):
    assert tools["write_file"].invoke({"relative_path": "notes.md", "content": "def broken(:"}).startswith("SUCCESS")


def test_list_project_files_sees_subfolders(tools):
    assert tools["list_project_files"].invoke({}) == "Workspace is empty."
    tools["write_file"].invoke({"relative_path": "src/pkg/mod.py", "content": "x = 1\n"})
    assert json.loads(tools["list_project_files"].invoke({})) == ["src/pkg/mod.py"]


def test_read_file_missing(tools):
    assert tools["read_file"].invoke({"relative_path": "nope.txt"}) == "File not found: nope.txt"


def test_create_directory_and_qa_report(tools, workspace):
    assert "Directory ready" in tools["create_directory"].invoke({"relative_path": "a/b"})
    assert (workspace.root / "a" / "b").is_dir()
    assert "saved" in tools["write_qa_report"].invoke({"report_markdown": "# QA"})
    assert (workspace.root / "QA_REPORT.md").read_text() == "# QA"


def test_run_pytest_passed_failed_and_empty(tools, workspace):
    (workspace.root / "tests").mkdir()
    assert "STATUS: NO TESTS COLLECTED" in tools["run_pytest"].invoke({})
    (workspace.root / "tests" / "test_ok.py").write_text(PASSING_TEST)
    ok = tools["run_pytest"].invoke({})
    assert report_passed(ok) and "1 passed" in ok and "\x1b[" not in ok   # no ANSI colour codes
    (workspace.root / "tests" / "test_bad.py").write_text(FAILING_TEST)
    bad = tools["run_pytest"].invoke({})
    assert "STATUS: FAILED" in bad and not report_passed(bad)


def test_run_pytest_missing_path(tools):
    assert tools["run_pytest"].invoke({"test_path": "nope"}).startswith("Tests path does not exist")


def test_run_pytest_hides_secrets_from_generated_code(workspace, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "super-secret")
    monkeypatch.setenv("MY_PASSWORD", "hunter2")
    (workspace.root / "tests").mkdir()
    (workspace.root / "tests" / "test_env.py").write_text(
        "import os\n\n\ndef test_no_secrets():\n"
        "    assert 'GROQ_API_KEY' not in os.environ\n"
        "    assert 'MY_PASSWORD' not in os.environ\n"
    )
    assert report_passed(run_pytest_in(workspace))


def test_run_pytest_times_out(workspace):
    (workspace.root / "tests").mkdir()
    (workspace.root / "tests" / "test_slow.py").write_text("import time\n\n\ndef test_slow():\n    time.sleep(10)\n")
    assert "PYTEST TIMEOUT" in run_pytest_in(workspace, timeout=1)


def test_project_package_is_importable_from_tests(workspace):
    (workspace.root / "mypkg").mkdir()
    (workspace.root / "mypkg" / "__init__.py").write_text("VALUE = 7\n")
    (workspace.root / "tests").mkdir()
    test_source = "from mypkg import VALUE\n\n\ndef test_v():\n    assert VALUE == 7\n"
    (workspace.root / "tests" / "test_pkg.py").write_text(test_source)
    assert report_passed(run_pytest_in(workspace))


def test_parent_pytest_config_does_not_leak_into_generated_tests(tmp_path):
    """A pytest.ini in a parent folder (e.g. this repo's) must not affect generated projects."""
    from swe_agent.workspace import Workspace

    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = --this-flag-does-not-exist\n")
    ws = Workspace(tmp_path / "software_engineer_workspace")
    (ws.root / "tests").mkdir()
    (ws.root / "tests" / "test_ok.py").write_text(PASSING_TEST)
    assert report_passed(run_pytest_in(ws))
