"""The six tools the agent can call. All of them are confined to a Workspace."""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List
from langchain_core.tools import BaseTool, tool

from swe_agent.workspace import Workspace

SECRET_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL")
MAX_READ_CHARS = 20_000
MAX_PYTEST_OUTPUT_CHARS = 8_000

def clean_environment(workspace_root: Path) -> Dict[str, str]:
    """Environment for generated code: no secrets, project root importable."""
    env = {k: v for k, v in os.environ.items() if not any(m in k.upper() for m in SECRET_MARKERS)}
    env["PYTHONPATH"] = str(workspace_root)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env

def run_pytest_in(workspace: Workspace, test_path: str = "tests", timeout: int = 90) -> str:
    """Run pytest on a file or folder in the workspace and return a formatted report.

    The report always contains a `STATUS:` line (PASSED, FAILED or NO TESTS COLLECTED).
    Executes project code: review generated files first.
    """
    try:
        target = workspace.resolve(test_path)
        if not target.exists():
            return f"Tests path does not exist: {test_path}"

        # An empty config file isolates the generated project from any pytest.ini or
        # pyproject.toml in a parent folder (for example this repository's own).
        with tempfile.TemporaryDirectory() as tmp:
            ini = Path(tmp) / "pytest.ini"
            ini.write_text("[pytest]\n", encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable, "-m", "pytest", str(target),
                    "-q", "--color=no", "--tb=short", "-p", "no:cacheprovider",
                    "-c", str(ini), f"--rootdir={workspace.root}",
                ],
                cwd=str(workspace.root),
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=False,
                env=clean_environment(workspace.root),
            )
        output = ((result.stdout or "") + (result.stderr or ""))[-MAX_PYTEST_OUTPUT_CHARS:]
        status = {0: "PASSED", 5: "NO TESTS COLLECTED"}.get(result.returncode, "FAILED")
        return f"PYTEST EXIT CODE: {result.returncode}\nSTATUS: {status}\nOUTPUT:\n{output}"
    except subprocess.TimeoutExpired:
        return f"PYTEST TIMEOUT: tests exceeded {timeout} seconds."
    except Exception as exc:  # report to the agent instead of crashing the run
        return f"ERROR: {type(exc).__name__}: {exc}"

def report_passed(pytest_report: str) -> bool:
    """True if a report produced by `run_pytest_in` says the tests passed."""
    return "STATUS: PASSED" in pytest_report

def build_tools(workspace: Workspace, pytest_timeout: int = 90) -> List[BaseTool]:
    """Create the agent's tools, bound to `workspace`."""

    @tool
    def create_directory(relative_path: str) -> str:
        """Create a directory inside the project workspace, for example 'src' or 'tests'."""
        try:
            workspace.resolve(relative_path).mkdir(parents=True, exist_ok=True)
            return f"Directory ready: {relative_path}"
        except Exception as exc:
            return f"ERROR: {type(exc).__name__}: {exc}"

    @tool
    def write_file(relative_path: str, content: str) -> str:
        """Write ONE complete Python or text file inside the workspace. Python files are syntax-checked first."""
        try:
            path = workspace.resolve(relative_path)
            if not content.strip():
                return "ERROR: Empty file content."

            if relative_path.endswith(".py"):
                try:
                    ast.parse(content)
                except SyntaxError as exc:
                    return (
                        f"ERROR: {relative_path} has a syntax error on line {exc.lineno}: {exc.msg}. "
                        "Nothing was written. Send the complete, valid file content again."
                    )

            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            return f"SUCCESS: {relative_path} written ({len(content)} chars)."
        except Exception as exc:
            return f"ERROR: {type(exc).__name__}: {exc}"

    @tool
    def read_file(relative_path: str) -> str:
        """Read a UTF-8 text file from inside the workspace."""
        try:
            path = workspace.resolve(relative_path)
            if not path.is_file():
                return f"File not found: {relative_path}"
            return path.read_text(encoding="utf-8")[:MAX_READ_CHARS]
        except Exception as exc:
            return f"ERROR: {type(exc).__name__}: {exc}"

    @tool
    def list_project_files() -> str:
        """List all files in the project workspace, including files inside sub-folders."""
        try:
            files = workspace.list_files()
            return json.dumps(files, indent=2) if files else "Workspace is empty."
        except Exception as exc:
            return f"ERROR: {type(exc).__name__}: {exc}"

    @tool
    def run_pytest(test_path: str = "tests") -> str:
        """Run pytest on a file or directory inside the workspace. This executes project code; review files first."""
        return run_pytest_in(workspace, test_path, timeout=pytest_timeout)

    @tool
    def write_qa_report(report_markdown: str) -> str:
        """Save the final QA report as QA_REPORT.md in the workspace."""
        try:
            workspace.resolve("QA_REPORT.md").write_text(
                report_markdown, encoding="utf-8")
            return "QA report saved: QA_REPORT.md"
        except Exception as exc:
            return f"ERROR: {type(exc).__name__}: {exc}"

    return [
        create_directory,
        write_file,
        read_file,
        list_project_files,
        run_pytest,
        write_qa_report
    ]
