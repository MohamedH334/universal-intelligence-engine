"""Provider registry with explicit opt-in for remote execution."""

from app.orchestration.providers import (
    AgentProvider,
    DisabledRemoteProvider,
    ManualProvider,
)


def build_default_registry() -> dict[str, AgentProvider]:
    return {
        "manual": ManualProvider(),
        "gemini": DisabledRemoteProvider("gemini", ("research", "review", "implementation")),
        "claude": DisabledRemoteProvider("claude", ("research", "review", "implementation")),
        "opencode": DisabledRemoteProvider("opencode", ("implementation", "review")),
    }
