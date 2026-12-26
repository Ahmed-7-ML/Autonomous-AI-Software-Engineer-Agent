"""Run the agent, stream a readable trace, and survive Groq rate limits."""
from __future__ import annotations

import re
import time
from pydantic import BaseModel, Field
from typing import Any, Callable, Dict, List, Optional
from langgraph.errors import GraphRecursionError

def _short(value: Any, limit: int = 120) -> str:
    """Shorten long values (such as whole files) for the console trace."""
    text = str(value)
    return text if len(text) <= limit else f"{text[:limit]}… ({len(text)} chars)"

def is_rate_limit(exc: BaseException) -> bool:
    """True for Groq 429 / rate-limit errors."""
    text = str(exc)
    return type(exc).__name__ == "RateLimitError" or "rate_limit_exceeded" in text or "Error code: 429" in text

def retry_delay(exc: BaseException) -> float:
    """Seconds to wait, read from 'try again in 3.36s' / '1m2.5s' / '250ms', plus a safety margin."""
    seconds = 10.0
    match = re.search(r"try again in (?:(\d+)m)?(\d+(?:\.\d+)?)(ms|s)", str(exc))
    if match:
        value = float(match.group(2)) / (1000 if match.group(3) == "ms" else 1)
        seconds = float(match.group(1) or 0) * 60 + value
    return min(max(seconds + 5, 8), 90)

def _count_tool_calls(messages: List[Any]) -> int:
    return sum(len(getattr(m, "tool_calls", None) or []) for m in messages if getattr(m, "type", "") == "ai")

class RunResult(BaseModel):
    """Outcome of one agent run."""

    completed: bool                      # False if it stopped at the recursion limit
    final_text: Optional[str]
    tool_calls: int
    elapsed_seconds: float
    messages: List[Any] = Field(default_factory=list)

class AgentRunner:
    """Drives an agent and keeps the conversation so a stopped run can be resumed."""

    def __init__(
        self,
        agent: Any,
        *,
        max_recursion_steps: int = 100,
        max_rate_limit_retries: int = 8,
        reporter: Callable[[str], None] = print,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.agent = agent
        self.max_recursion_steps = max_recursion_steps
        self.max_rate_limit_retries = max_rate_limit_retries
        self.reporter = reporter
        self.sleep = sleep
        self.messages: List[Any] = []   # the conversation so far

    # ------------------------------------------------------------------ public API
    def run(self, requirements: str) -> RunResult:
        """Start a NEW run from plain-language requirements."""
        self.messages = []
        bar = "=" * 80
        for line in (bar, "SOFTWARE REQUIREMENTS", bar, requirements, bar):
            self.reporter(line)
        inputs = {"messages": [{"role": "user", "content": requirements}]}
        return self._execute(inputs, seen_messages=0)

    def resume(self) -> RunResult:
        """CONTINUE the previous run from the conversation kept in memory."""
        if not self.messages:
            raise RuntimeError("Nothing to resume yet. Start a run first.")
        last = self.messages[-1]
        if getattr(last, "type", "") == "ai" and not getattr(last, "tool_calls", None):
            self.reporter("The last run already finished. Nothing to resume.")
            return RunResult(True, _as_text(last.content), _count_tool_calls(self.messages), 0.0, list(self.messages))
        self.reporter(
            f"Resuming the last run ({len(self.messages)} messages so far)...")
        return self._execute({"messages": list(self.messages)}, seen_messages=len(self.messages))

    # ------------------------------------------------------------------ internals
    def _report_new(self, new_messages: List[Any], tool_calls: int) -> int:
        for message in new_messages:
            kind = getattr(message, "type", "")
            if kind == "ai":
                text = _as_text(message.content)
                if text.strip():
                    self.reporter(f"MODEL: {text[:1500]}")
                for call in getattr(message, "tool_calls", None) or []:
                    tool_calls += 1
                    args: Dict[str, str] = {k: _short(v) for k, v in (
                        call.get("args") or {}).items()}
                    self.reporter(
                        f"TOOL CALL #{tool_calls}: {call.get('name')} | {args}")
            elif kind == "tool":
                self.reporter(
                    f"TOOL RESULT: {getattr(message, 'name', 'unknown')} | {_short(message.content, 600)}")
        return tool_calls

    def _execute(self, inputs: Dict[str, Any], seen_messages: int) -> RunResult:
        config = {"recursion_limit": self.max_recursion_steps}
        final_state: Optional[Dict[str, Any]] = None
        rate_limit_hits = 0
        # keeps numbering continuous when resuming
        tool_calls = _count_tool_calls(self.messages)
        started = time.time()

        while True:
            try:
                # stream_mode="values" yields the full state after each step
                for state in self.agent.stream(inputs, config=config, stream_mode="values"):
                    final_state = state
                    messages = state.get("messages", [])
                    if len(messages) > seen_messages:
                        rate_limit_hits = 0          # NEW messages = real progress
                    self.messages = list(messages)
                    tool_calls = self._report_new(
                        messages[seen_messages:], tool_calls)
                    seen_messages = max(seen_messages, len(messages))
                break  # finished normally

            except GraphRecursionError:
                self.reporter(
                    f"Agent stopped: recursion limit ({self.max_recursion_steps}) reached "
                    f"after {tool_calls} tool calls. The project may be incomplete."
                )
                return RunResult(False, None, tool_calls, time.time() - started, list(self.messages))

            except Exception as exc:
                if is_rate_limit(exc) and rate_limit_hits < self.max_rate_limit_retries:
                    rate_limit_hits += 1
                    wait = retry_delay(exc)
                    self.reporter(
                        f"⏳ Groq rate limit ({rate_limit_hits}/{self.max_rate_limit_retries}). "
                        f"Waiting {wait:.0f}s, then continuing where it stopped..."
                    )
                    self.sleep(wait)
                    if self.messages:
                        # re-send the conversation so far
                        inputs = {"messages": list(self.messages)}
                    continue
                self.reporter(
                    f"Agent execution failed: {type(exc).__name__}: {exc}")
                raise

        elapsed = time.time() - started
        if not final_state or not final_state.get("messages"):
            self.reporter("No final response was produced.")
            return RunResult(False, None, tool_calls, elapsed, list(self.messages))

        final_text = _as_text(final_state["messages"][-1].content)
        self.reporter(
            f"\nFINAL AGENT RESPONSE  ({tool_calls} tool calls, {elapsed:.0f}s)")
        self.reporter(final_text)
        return RunResult(True, final_text, tool_calls, elapsed, list(self.messages))

def _as_text(content: Any) -> str:
    return content if isinstance(content, str) else str(content)
