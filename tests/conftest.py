import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent))  # make `fakes` importable

from swe_agent.workspace import Workspace  # noqa: E402

@pytest.fixture
def workspace(tmp_path):
    return Workspace(tmp_path / "ws")
