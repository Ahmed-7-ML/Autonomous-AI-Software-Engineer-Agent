"""Model and agent construction."""
from __future__ import annotations

from typing import Any, List, Optional, Sequence

from swe_agent.config import Settings
from swe_agent.prompts import SYSTEM_PROMPT

def build_llm(settings: Settings) -> Any:
    """Create the Groq chat model (needs GROQ_API_KEY in the environment)."""
    from langchain_groq import ChatGroq

    return ChatGroq(
        model=settings.model,
        temperature=settings.temperature,
        max_tokens=settings.max_output_tokens,
        timeout=settings.request_timeout,
        max_retries=settings.sdk_max_retries,
    )

def build_agent(llm: Any, tools: Sequence[Any], system_prompt: str = SYSTEM_PROMPT) -> Any:
    """Create the single tool-calling agent (LangChain 1.x, falling back to LangGraph's prebuilt)."""
    try:
        from langchain.agents import create_agent
    except ImportError:  # older versions
        from langgraph.prebuilt import create_react_agent
        return create_react_agent(model=llm, tools=list(tools), prompt=system_prompt)
    return create_agent(model=llm, tools=list(tools), system_prompt=system_prompt)

def available_models() -> Optional[List[str]]:
    """Model ids available to this Groq account, or None if the list cannot be fetched."""
    try:
        from groq import Groq

        return sorted(m.id for m in Groq(max_retries=0, timeout=10).models.list().data)
    except Exception:
        return None
