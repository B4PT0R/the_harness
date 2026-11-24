"""General-purpose primary agent declaration."""

import asyncio

from the_framework.agent import AgentSpec
from the_framework.agent.runtime.protocol import PromptRequest

from .prompts import compaction_instructions, install_assistant_instructions
from .turn_timing import TurnTiming
from .quota_gate import wait_for_quota


async def measure_turn(agent, command, call_next):
    """Product middleware keeping wall-clock timing out of the core worker."""
    timing = getattr(agent, "turn_timing", None)
    if not isinstance(command, PromptRequest) or timing is None:
        async for event in call_next(command):
            yield event
        return
    timing.begin()
    try:
        async for event in call_next(command):
            yield event
    finally:
        await asyncio.to_thread(timing.finish)


def configure_assistant(agent):
    agent.turn_timing = TurnTiming(agent.session_root / "session.turn-timing.json" if agent.session_root else None)
    agent.configs.compaction.instructions = compaction_instructions(
        agent.configs.compaction.instructions
    )
    install_assistant_instructions(agent)
    return agent


def assistant_resources(session_root):
    from .assistant_runtime import runtime_resources

    return runtime_resources(session_root)


ASSISTANT_AGENT = AgentSpec(
    name="assistant",
    description=(
        "Pandora, general-purpose local agent and sole owner of canonical conversation "
        "history."
    ),
    configuration={
        "model": "gpt-6.1-sol",
        "compaction": {
            "model": "gpt-6.1-terra",
            "context_token_limit": 475_000,
            "trigger_ratio": 0.95,
        },
        "memory": {
            "model": "gpt-6.1-terra",
            "curator_context_token_limit": 475_000,
            "curator_trigger_ratio": 0.95,
            "memory_token_budget": 250_000,
            "max_entries": 800,
        },
    },
    initializers=(configure_assistant,),
    command_middleware=(wait_for_quota, measure_turn),
    resources=assistant_resources,
)


__all__ = ["ASSISTANT_AGENT"]
