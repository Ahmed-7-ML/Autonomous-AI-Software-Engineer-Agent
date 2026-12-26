
# Autonomous AI Software Engineer Agent

A single LLM agent that turns plain-language requirements into a **tested Python project**. It plans the design, writes the files one by one, runs `pytest`, reads the failures, fixes its own bugs, and finishes with a QA report.

Built with **LangChain** (`create_agent`), **LangGraph**, and **Groq** (open-weight models, default `qwen/qwen3.8-27b`). Everything lives in one Jupyter notebook so you can read it top to bottom and watch every tool call.

> **You give it:** "Build a modular Python Task Manager using SQLite, with tests."
> **It gives back:** a working package, a `tests/` folder that passes, a `README.md`, a `requirements.txt`, and a `QA_REPORT.md`, all inside a sandboxed workspace folder.

---

## Contents

- [How it works](#how-it-works)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Using your own requirements](#using-your-own-requirements)
- [Sample run](#sample-run)
- [Safety model and limitations](#safety-model-and-limitations)
- [Troubleshooting](#troubleshooting)
- [Tested versions](#tested-versions)
- [Roadmap](#roadmap)

---

## How it works

This is a **single ReAct-style agent**. The model decides what to do next, calls a tool, reads the result, and repeats until it produces a final answer. The tools are capabilities, not separate agents.

```mermaid
flowchart LR
    R(["Plain-language requirements"]) --> A

    subgraph Loop["ReAct agent loop"]
        A["LLM agent<br/>(ChatGroq)"] -->|tool call| T["Tools"]
        T -->|result| A
    end

    A -->|final answer| P(["Project in software_engineer_workspace/"])
    T -.->|reads and writes| W[("Workspace folder")]
```

### The agent's workflow (defined in the system prompt)

1. **Requirements:** identify goals, constraints, and acceptance criteria; state assumptions and proceed.
2. **Plan:** a short plan and file tree, proportional to the task.
3. **Implement:** one complete file per `write_file` call, small focused modules, type hints and docstrings.
4. **Test and self-correct:** write pytest tests for each acceptance criterion, run them, read failures, fix the *code* (never weaken a correct test). **Maximum 3 fix cycles.**
5. **Verify:** list the files, run the tests one last time, and save `QA_REPORT.md`.

The agent is told it may never claim tests passed unless the last `run_pytest` returned `STATUS: PASSED`.

### Tools

| Tool                   | What it does                                | Built-in guard                                                                                                            |
| ---------------------- | ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `create_directory`   | Creates a folder in the workspace           | Path must stay inside the workspace                                                                                       |
| `write_file`         | Writes one complete file                    | Python files are checked with `ast.parse` first; a syntax error returns the exact line and **nothing is written** |
| `read_file`          | Reads a text file (first 20,000 characters) | Path must stay inside the workspace                                                                                       |
| `list_project_files` | Lists every file, including sub-folders     | Ignores `__pycache__`, `.pytest_cache`, `.git`, virtual environments                                                |
| `run_pytest`         | Runs pytest on a file or folder             | 90 s timeout, `shell=False`, API keys and tokens removed from the environment, no color codes in the output             |
| `write_qa_report`    | Saves `QA_REPORT.md`                      | Fixed filename inside the workspace                                                                                       |

### Built-in resilience

- **Rate-limit recovery:** on a Groq `429`, the runner reads the suggested wait time (for example "try again in 3.36s"), sleeps, and continues by re-sending the conversation so far. Files already written stay on disk, so nothing is redone. The retry counter resets whenever the agent makes progress, and it gives up after 8 consecutive failures.
- **Resume cell:** if a run stops early, set `RESUME_LAST_RUN = True` and run that cell to continue instead of starting over (works while the notebook session is alive).
- **Recursion limit:** set to 100 graph steps. Each tool call costs about two steps, and a small project needs 15 or more tool calls.
- **Independent verification:** after the agent finishes, the notebook re-runs pytest itself and prints a verdict, so you don't have to trust the agent's own summary.

---

## Quick start

### Prerequisites

- Python 3.10 or newer
- A free Groq API key from [console.groq.com](https://console.groq.com)
- Jupyter (local) or a Google Colab account

### Option A: Local Jupyter

```bash
git clone <your-repo-url>
cd <your-repo-folder>

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install "langchain>=1.0" langchain-groq "langgraph>=1.0" pytest pydantic python-dotenv jupyter

echo "GROQ_API_KEY=your-key-here" > .env

jupyter notebook Autonomous_AI_Software_Engineer_Agent.ipynb
```

Then choose **Run All**. (The first cell also installs the dependencies, so the manual `pip install` is optional.)

### Option B: Google Colab

1. Upload the notebook to Colab.
2. Open the key icon (Secrets), add `GROQ_API_KEY`, and enable notebook access.
3. Choose **Runtime → Run all**.

### How the API key is found

The key loader checks, in order: **Colab secret → `GROQ_API_KEY` environment variable → `.env` file → interactive prompt.** The key is never printed.

### Where the output goes

The generated project appears in `software_engineer_workspace/` next to the notebook (`/content/software_engineer_workspace/` on Colab).

> ⚠️ With `CLEAN_WORKSPACE = True` (the default) the workspace folder is **emptied at the start of every demo run**. Copy anything you want to keep.

Recommended `.gitignore`:

```gitignore
.env
.venv/
software_engineer_workspace/
__pycache__/
.ipynb_checkpoints/
```

---

## Configuration

| Name                       | Where to set it                        | Default              | Purpose                                                                                        |
| -------------------------- | -------------------------------------- | -------------------- | ---------------------------------------------------------------------------------------------- |
| `GROQ_API_KEY`           | Colab secret, environment, or `.env` | none (required)      | Authenticates with Groq                                                                        |
| `GROQ_MODEL`             | Environment variable                   | `qwen/qwen3.8-27b` | Model used by the agent. Must support tool calling                                             |
| `GROQ_MAX_TOKENS`        | Environment variable                   | `4096`             | Max output tokens per model call. Must be large enough to hold a whole file inside a tool call |
| `MAX_RECURSION_STEPS`    | Notebook constant (Step 8)             | `100`              | Hard stop against runaway loops                                                                |
| `MAX_RATE_LIMIT_RETRIES` | Notebook constant (Step 8)             | `8`                | Consecutive `429` retries before giving up                                                   |
| `CLEAN_WORKSPACE`        | Notebook constant (Step 9)             | `True`             | Empty the workspace before each demo run                                                       |
| `RESUME_LAST_RUN`        | Notebook constant (resume cell)        | `False`            | Continue the previous run instead of starting a new one                                        |

The cell after Step 3 compares `GROQ_MODEL` against the models available on your Groq account and lists them if the name is not found.

---

## Using your own requirements

In Step 9, edit `TASK_MANAGER_REQUIREMENTS` (or define a new string) and run the cell below it:

```python
MY_REQUIREMENTS = '''
Build a Python CLI tool that converts temperatures between Celsius,
Fahrenheit and Kelvin.

Requirements:
- Standard library only for application code.
- Type hints and docstrings.
- Pytest unit tests, including invalid input.
- README.md and requirements.txt.

Acceptance criteria:
- Conversions are correct to 2 decimal places.
- Invalid units raise a clear error.
- All tests pass.
'''

final_report = run_software_engineer(MY_REQUIREMENTS)
```

Tips for good results:

- **Start small.** A calculator, a todo CLI, or a URL shortener works well. "An e-commerce site" does not.
- **Write testable acceptance criteria.** "Deleting an unknown id returns False" is better than "the app is robust".
- **State the constraints** (standard library only, Python version, file layout) in the requirements.

---

## Sample run

Requirements: the SQLite Task Manager from Step 9, run with `qwen/qwen3.8-27b`. The agent created these files:

```
README.md
requirements.txt
taskmanager/__init__.py
taskmanager/models.py
taskmanager/repository.py
taskmanager/manager.py
taskmanager/cli.py
tests/test_manager.py
```

and its first `pytest` run finished with **10 passed**. The trace also shows the tool guards at work: when the model's first attempt at one file came back cut off, `write_file` rejected it with the exact syntax error, wrote nothing, and the model resent a smaller complete version.

This is one observed run, not a benchmark. Results vary by model and by run (see [Roadmap](#roadmap) for the planned evaluation set).

---

## Safety model and limitations

### Safety

The agent only gets narrowly scoped tools. It cannot run arbitrary shell commands, and every file path is resolved and rejected if it falls outside the workspace (this also blocks `../` tricks and absolute paths).

**This is not a full sandbox.** `run_pytest` executes Python code written by an LLM on your machine, including test fixtures and any configuration the agent creates.

- Review the generated files before trusting them.
- Prefer running in Colab, a container, or a VM.
- Never point the workspace at your home directory, an important repository, or a folder containing credentials.
- API keys and tokens (any environment variable whose name contains `KEY`, `TOKEN`, `SECRET`, `PASSWORD`, or `CREDENTIAL`) are removed from the environment passed to pytest, but generated code can still access the network and your files.

### Known limitations

- **Single agent:** the same agent writes the code *and* the tests, so it can write tests that are too easy. An independent QA agent would be a stronger check.
- **Output quality depends on the model.** Weaker models truncate files, ignore the prompt, or loop.
- **Free-tier limits:** Groq caps output tokens per minute per model, and the cap can be very low. Runs still finish, but slower, because the notebook waits and resumes.
- **Python projects only**, and only those that can be verified with pytest.
- **Resume works in memory:** if the notebook kernel restarts, the conversation is lost (the files on disk remain).
- **No evaluation suite yet:** there are no pass-rate numbers across multiple tasks.

---

## Troubleshooting

| Symptom                                                     | Likely cause                                          | Fix                                                                                                                                                                                        |
| ----------------------------------------------------------- | ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `429 ... rate_limit_exceeded`                             | Groq output-token-per-minute limit                    | The runner waits and retries automatically. If it still stops, wait a minute and use the resume cell, try another `GROQ_MODEL`, or check your limits at console.groq.com/settings/limits |
| `⚠️ '<model>' was not found`                            | Model name changed or is not enabled for your account | Pick a name from the list the notebook prints and set `GROQ_MODEL`                                                                                                                       |
| `write_file` errors about syntax or truncated files       | Model output hit `max_tokens`                       | Increase `GROQ_MAX_TOKENS`, or switch to a stronger model. If you hit rate limits instead, lower it a little                                                                             |
| "Agent stopped: recursion limit reached"                    | Task needs more steps than `MAX_RECURSION_STEPS`    | Raise it, or use a smaller task                                                                                                                                                            |
| Step 11 prints `❌ NOT VERIFIED`                          | Generated tests fail                                  | Read the pytest output, then re-run with clearer acceptance criteria or a stronger model                                                                                                   |
| Architecture diagram shows Mermaid text instead of an image | `draw_mermaid_png()` needs internet access          | Paste the printed Mermaid source into [mermaid.live](https://mermaid.live)                                                                                                                  |
| Odd behavior after editing cells                            | Stale cells in the kernel                             | Restart the kernel and run all cells from the top                                                                                                                                          |

---

## Tested versions

```text
langchain        1.7.0
langchain-core   1.9.5
langchain-groq   1.2.1
langgraph        1.3.5
groq             1.7.0
pytest           9.2.0
pydantic         2.14.4
```

Developed on Python 3.12; the notebook also runs on Colab's Python 3.13. For fully reproducible installs, pin these versions in a `requirements.txt` (`pip freeze > requirements.txt` from a working environment).

---

## Roadmap

- [ ] `edit_file` tool (replace a snippet instead of rewriting a whole file): cheaper fix cycles and fewer rate-limit hits
- [ ] Static checks as tools: `ruff` (lint), `mypy` (types), `pytest --cov` (coverage)
- [ ] Evaluation set of 8 to 10 requirements with a results table (pass/fail, fix cycles, tokens, time) per model
- [ ] Split into **Design → Developer → QA** agents in LangGraph with a retry loop, and compare against this single-agent baseline
- [ ] Independent test generation from the requirements only (so tests cannot be bent to fit the code)
- [ ] Docker sandbox for test execution (no network, CPU and memory limits)
- [ ] Human approval step after the design phase
- [ ] Move from notebook to a Python package (`schemas`, `tools/`, `agents/`, `graph`, CLI) plus a Streamlit UI
- [ ] MCP filesystem server for tools; A2A as a stretch goal
