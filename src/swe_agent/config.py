"""Settings and API Key Loading"""

from __future__ import annotations
import os
import sys
from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache
from python_dotenv import load_dotenv
from pathlib import Path
from typing import Optional

load_dotenv()
DEFAULT_WORKSPACE: str = "software_engineer_workspace"

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file='.env',
        env_file_encoding='utf-8',
        extra='ignore'
    )
    
    # LLM
    groq_api_key: str | None = None
    max_output_tokens: int = 4096
    temperature: float = 0.1
    request_timeout: int = 120
    sdk_max_retries: int = 6             # retries done inside the Groq SDK
    max_recursion_steps: int = 100       # each tool call costs ~2 graph steps
    # consecutive 429s without progress before giving up
    max_rate_limit_retries: int = 8
    
    # Testing
    pytest_timeout: int = 90
    
    # Workspace
    workspace_dir: Path = Path(DEFAULT_WORKSPACE).resolve()
    
@lru_cache
def get_settings() -> Settings:
    return Settings()
