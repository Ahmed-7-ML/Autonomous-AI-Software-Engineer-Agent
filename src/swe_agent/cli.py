"""Command-line interface: `swe-agent "Build a ..."` or `python -m swe_agent`."""
from __future__ import annotations

import argparse
import dataclasses
import os
import sys
from pathlib import Path
from typing import List, Optional

from swe_agent import __version__
from swe_agent.agent import available_models, build_agent, build_llm
from swe_agent.config import Settings
from swe_agent.runner import AgentRunner
from swe_agent.tools import build_tools, report_passed, run_pytest_in
from swe_agent.workspace import Workspace, WorkspaceError

EXIT_OK, EXIT_NOT_VERIFIED, EXIT_ERROR = 0, 1, 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="swe-agent",
        description="Turn plain-language requirements into a tested Python project.",
    )
    parser.add_argument("requirements", nargs="?",
                        help="Requirements text (or use --file, or pipe via stdin)")
    parser.add_argument(
        "-f", "--file", help="Read the requirements from a text/markdown file")
    parser.add_argument(
        "--model", help="Groq model id (default: $GROQ_MODEL or qwen/qwen3.8-27b)")
    parser.add_argument("--max-tokens", type=int,
                        help="Max output tokens per model call (default 4096)")
    parser.add_argument("--max-steps", type=int,
                        help="Recursion limit in graph steps (default 100)")
    parser.add_argument(
        "--workspace", help="Project folder (default: ./software_engineer_workspace)")
    parser.add_argument("--keep-workspace", action="store_true",
                        help="Do not empty the workspace before running")
    parser.add_argument("--no-verify", action="store_true",
                        help="Skip the independent pytest check after the run")
    parser.add_argument(
        "--list-models", action="store_true",
        help="Print the models available on your Groq account and exit",
    )
    parser.add_argument("--show-graph", action="store_true",
                        help="Print the agent graph as Mermaid text and exit")
    parser.add_argument("--version", action="version",
                        version=f"%(prog)s {__version__}")
    return parser


def _read_requirements(args: argparse.Namespace, parser: argparse.ArgumentParser) -> str:
    if args.file:
        return Path(args.file).read_text(encoding="utf-8")
    if args.requirements:
        return args.requirements
    if not sys.stdin.isatty():
        text = sys.stdin.read().strip()
        if text:
            return text
    parser.error(
        "provide the requirements as an argument, with --file, or on stdin")
    raise AssertionError("unreachable")  # parser.error exits


def _settings_from_args(args: argparse.Namespace) -> Settings:
    settings = Settings.from_env()
    overrides = {}
    if args.model:
        overrides["model"] = args.model
    if args.max_tokens:
        overrides["max_output_tokens"] = args.max_tokens
    if args.max_steps:
        overrides["max_recursion_steps"] = args.max_steps
    if args.workspace:
        overrides["workspace_dir"] = Path(
            args.workspace).expanduser().resolve()
    return dataclasses.replace(settings, **overrides)


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = _settings_from_args(args)

    try:
        os.environ["GROQ_API_KEY"] = load_groq_api_key()
    except MissingApiKeyError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.list_models:
        models = available_models()
        if models is None:
            print(
                "Could not list Groq models (check your key and network).", file=sys.stderr)
            return EXIT_ERROR
        print("\n".join(models))
        return EXIT_OK

    try:
        workspace = Workspace(settings.workspace_dir)
        tools = build_tools(workspace, settings.pytest_timeout)
        agent = build_agent(build_llm(settings), tools)
    except Exception as exc:
        print(
            f"ERROR: could not set up the agent: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.show_graph:
        print(agent.get_graph().draw_mermaid())
        return EXIT_OK

    requirements = _read_requirements(args, parser)

    if not args.keep_workspace:
        try:
            workspace.reset()
        except WorkspaceError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return EXIT_ERROR

    print(f"Model: {settings.model} | workspace: {workspace.root}")
    runner = AgentRunner(
        agent,
        max_recursion_steps=settings.max_recursion_steps,
        max_rate_limit_retries=settings.max_rate_limit_retries,
    )
    try:
        result = runner.run(requirements)
    except Exception as exc:
        print(
            f"ERROR: the agent run failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR

    print("\nGenerated files:")
    for path in workspace.list_files():
        print(f"  {path}")

    if args.no_verify:
        return EXIT_OK if result.completed else EXIT_NOT_VERIFIED

    print("\nIndependent verification (pytest):")
    report = run_pytest_in(workspace, "tests", settings.pytest_timeout)
    print(report)
    if result.completed and report_passed(report):
        print("\n✅ VERIFIED: the generated project's tests pass.")
        return EXIT_OK
    print("\n❌ NOT VERIFIED: the run did not complete or the tests did not pass.")
    return EXIT_NOT_VERIFIED


if __name__ == "__main__":
    raise SystemExit(main())
