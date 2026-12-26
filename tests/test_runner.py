import pytest
from fakes import TOTAL_TOOL_CALLS, RateLimitError, ScriptedChatModel

from swe_agent.agent import build_agent
from swe_agent.runner import AgentRunner, is_rate_limit, retry_delay
from swe_agent.tools import build_tools, report_passed, run_pytest_in


def make_runner(workspace, **controls):
    model = ScriptedChatModel(controls=dict(controls))
    agent = build_agent(model, build_tools(workspace, pytest_timeout=60))
    waits, log = [], []
    runner = AgentRunner(agent, reporter=log.append, sleep=waits.append, max_rate_limit_retries=8)
    return model, runner, waits, log


# ---------------------------------------------------------------- helpers
@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Please try again in 3.36s.", 8.36),     # 3.36 + 5 margin
        ("try again in 1m2.5s", 67.5),            # minutes + seconds + margin
        ("try again in 250ms", 8),                # never below the 8 s floor
        ("try again in 600s", 90),                # never above the 90 s ceiling
        ("no hint in this message", 15),          # default 10 + margin
    ],
)
def test_retry_delay(message, expected):
    assert retry_delay(Exception(message)) == pytest.approx(expected)


def test_is_rate_limit_detection():
    assert is_rate_limit(RateLimitError("anything"))
    assert is_rate_limit(Exception("Error code: 429 - too many"))
    assert is_rate_limit(Exception("... 'code': 'rate_limit_exceeded' ..."))
    assert not is_rate_limit(ValueError("boom"))


# ---------------------------------------------------------------- full agent runs (offline)
def test_full_run_builds_fixes_and_verifies_the_project(workspace):
    _, runner, waits, _ = make_runner(workspace)
    result = runner.run("Build a task manager")

    assert result.completed and result.tool_calls == TOTAL_TOOL_CALLS
    assert waits == []
    assert (workspace.root / "QA_REPORT.md").exists()
    assert "taskmanager/manager.py" in workspace.list_files()
    assert report_passed(run_pytest_in(workspace))   # the agent's fix really made the tests pass


def test_trace_shows_the_failing_then_passing_test_cycle(workspace):
    _, runner, _, log = make_runner(workspace)
    runner.run("Build a task manager")
    pytest_results = [line for line in log if line.startswith("TOOL RESULT: run_pytest")]
    assert "STATUS: FAILED" in pytest_results[0] and "STATUS: PASSED" in pytest_results[1]


def test_recovers_from_consecutive_rate_limits_without_repeating_work(workspace):
    _, runner, waits, log = make_runner(workspace, fail_at=9, fail_times=2)
    result = runner.run("Build a task manager")

    assert result.completed
    assert waits == [pytest.approx(8.36), pytest.approx(8.36)]
    numbers = [int(line.split("#")[1].split(":")[0]) for line in log if line.startswith("TOOL CALL #")]
    assert numbers == list(range(1, TOTAL_TOOL_CALLS + 1))   # contiguous, no repeats


def test_recovers_when_the_very_first_call_is_rate_limited(workspace):
    _, runner, waits, _ = make_runner(workspace, fail_at=0, fail_times=2)
    assert runner.run("Build a task manager").completed
    assert len(waits) == 2


def test_gives_up_after_max_retries_then_resume_finishes_the_job(workspace):
    model, runner, waits, log = make_runner(workspace, fail_at=13, fail_times=999)
    with pytest.raises(RateLimitError):
        runner.run("Build a task manager")
    assert len(waits) == 8                                       # exactly max_rate_limit_retries
    assert any("rate limit (8/8)" in line for line in log)

    model.controls["fail_times"] = 0                             # the limit window has passed
    result = runner.resume()
    assert result.completed and result.tool_calls == TOTAL_TOOL_CALLS
    resumed_numbers = [int(line.split("#")[1].split(":")[0]) for line in log if line.startswith("TOOL CALL #")]
    assert resumed_numbers[-3:] == [14, 15, 16]                  # numbering continues after resume
    assert (workspace.root / "QA_REPORT.md").exists()


def test_non_rate_limit_errors_are_not_retried(workspace):
    model, runner, waits, _ = make_runner(workspace)
    model.script = [("write_file", {"relative_path": "a.py", "content": "x = 1\n"})]

    def boom(*args, **kwargs):
        raise ValueError("unrelated failure")

    model._generate = boom.__get__(model)  # type: ignore[method-assign]
    with pytest.raises(Exception, match="unrelated failure"):
        runner.run("anything")
    assert waits == []


def test_recursion_limit_returns_incomplete_result(workspace):
    model = ScriptedChatModel()
    agent = build_agent(model, build_tools(workspace))
    runner = AgentRunner(agent, max_recursion_steps=5, reporter=lambda s: None)
    result = runner.run("Build a task manager")
    assert result.completed is False


def test_resume_without_a_previous_run_raises(workspace):
    _, runner, _, _ = make_runner(workspace)
    with pytest.raises(RuntimeError, match="Nothing to resume"):
        runner.resume()


def test_resume_after_a_finished_run_does_nothing(workspace):
    _, runner, _, log = make_runner(workspace)
    runner.run("Build a task manager")
    result = runner.resume()
    assert result.completed and any("already finished" in line for line in log)
