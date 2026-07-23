"""Tool-definition standards guard.

Holds every tool (base + the extended upgrade) to the OpenAI function-calling /
JSON-Schema conventions so a new or edited tool can't silently drift into a
shape that strict providers (HF/Groq/DeepSeek/Gemini) reject. Runs without a
live model.
"""
from __future__ import annotations

import re

from app.services import agent
from app.services import smartbell_agent_upgrade as upgrade

_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
_DESC_LIMIT = 1024  # OpenAI per-function description cap


def _all_tool_names():
    upgrade.install()
    return {t["function"]["name"] for t in agent.TOOLS}


def test_base_tool_defs_are_standard():
    assert agent.validate_tool_defs(agent.TOOL_DEFS) == []


def test_extended_tool_defs_are_standard():
    upgrade.install()
    assert agent.validate_tool_defs(agent.TOOL_DEFS) == []


def test_every_projected_tool_disallows_extra_args():
    upgrade.install()
    for t in agent.TOOLS:
        params = t["function"]["parameters"]
        assert params.get("type") == "object", t["function"]["name"]
        assert params.get("additionalProperties") is False, t["function"]["name"]


def test_names_and_description_limits():
    upgrade.install()
    for t in agent.TOOLS:
        fn = t["function"]
        assert _NAME_RE.match(fn["name"]), fn["name"]
        assert 0 < len(fn["description"]) <= _DESC_LIMIT, fn["name"]


def test_required_only_references_declared_properties():
    upgrade.install()
    for t in agent.TOOLS:
        fn = t["function"]
        props = fn["parameters"].get("properties", {})
        for rq in fn["parameters"].get("required", []):
            assert rq in props, f"{fn['name']}.{rq}"
