"""Test the frontier SSE streaming path in run_agent (MR-1)."""
from __future__ import annotations
from datetime import date
import pytest
from sqlalchemy import select
from app.models.db_models import User
from app.models.enums import Role
from app.services import agent, pending_actions, week_generator
from app.services.agent import run_agent
CONV = "conv-stream"


@pytest.fixture
def active_db(seeded_db):
    week_generator.generate_active_week(seeded_db, force=True)
    week_generator.generate_next_week(seeded_db, force=True)
    pending_actions._reset()
    return seeded_db


def _admin(db):
    return db.scalar(select(User).where(User.role == Role.SYSTEM_ADMIN))


async def _empty_stream(*a, **k):
    """Simulates a model that returns nothing but a finish; used to keep tests offline."""
    if False:
        yield {}
    yield {"type": "content_delta", "text": "hello"}
    yield {"type": "content_delta", "text": " world"}
    yield {"type": "finish", "reason": "stop"}


@pytest.mark.asyncio
async def test_frontier_streams_content_deltas_live(active_db, monkeypatch):
    """Frontier mode: content deltas surface as token events in order, and the
    non-streaming _call_llm is not called."""
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "frontier")
    monkeypatch.setattr(agent.settings, "LLM_STREAM", "auto")
    monkeypatch.setattr(agent, "_call_llm_stream", _empty_stream)
    async def _boom(*a, **k):
        raise AssertionError("_call_llm must NOT be called in frontier/stream mode")
    monkeypatch.setattr(agent, "_call_llm", _boom)
    events = []
    async for ev in run_agent(active_db, _admin(active_db), "hi", conversation_id=CONV):
        events.append(ev)
    tokens = [e.content for e in events if e.type == "token"]
    assert tokens == ["hello", " world"], tokens
    assert events[-1].type == "done"


async def _tool_call_then_content(*a, **k):
    """First turn: emit a lookup_person tool call in deltas. Second turn: content."""
    call_num = _tool_call_then_content.n
    _tool_call_then_content.n += 1
    if call_num == 0:
        # Simulate an OpenAI-style split of the tool call across two chunks.
        yield {"type": "tool_call_delta", "index": 0, "id": "call_1", "name": "lookup_person", "arguments": ""}
        yield {"type": "tool_call_delta", "index": 0, "id": "", "name": "", "arguments": "{\"name\": \"admin\"}"}
        yield {"type": "finish", "reason": "tool_calls"}
    else:
        yield {"type": "content_delta", "text": "The admin is Mr Samuel Kingsam."}
        yield {"type": "finish", "reason": "stop"}
_tool_call_then_content.n = 0


@pytest.mark.asyncio
async def test_frontier_streams_tool_call_deltas_and_dispatches(active_db, monkeypatch):
    """Frontier mode: tool call deltas are accumulated by index and dispatched;
    run_agent yields a tool_call event, then continues to the next model turn."""
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "frontier")
    monkeypatch.setattr(agent.settings, "LLM_STREAM", "auto")
    _tool_call_then_content.n = 0
    monkeypatch.setattr(agent, "_call_llm_stream", _tool_call_then_content)
    async def _boom(*a, **k):
        raise AssertionError("_call_llm must NOT be called in stream mode")
    monkeypatch.setattr(agent, "_call_llm", _boom)
    events = []
    async for ev in run_agent(active_db, _admin(active_db), "who is admin?", conversation_id=CONV):
        events.append(ev)
    tool_calls = [e for e in events if e.type == "tool_call"]
    assert len(tool_calls) == 1
    assert tool_calls[0].tool_name == "lookup_person"
    assert tool_calls[0].tool_args == {"name": "admin"}
    results = [e for e in events if e.type == "tool_result"]
    assert len(results) == 1
    tokens = [e.content for e in events if e.type == "token"]
    assert "".join(tokens) == "The admin is Mr Samuel Kingsam."
    assert events[-1].type == "done"


@pytest.mark.asyncio
async def test_compact_still_uses_nonstream_path(active_db, monkeypatch):
    """Compact mode must not touch _call_llm_stream (the streaming SSE path)."""
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "compact")
    monkeypatch.setattr(agent.settings, "LLM_STREAM", "auto")
    async def _boom(*a, **k):
        raise AssertionError("_call_llm_stream must NOT run in compact mode")
        yield {}
    monkeypatch.setattr(agent, "_call_llm_stream", _boom)
    async def _fake_llm(messages, use_tools=True):
        return {"choices": [{"message": {"content": "compact reply", "tool_calls": []}}]}
    monkeypatch.setattr(agent, "_call_llm", _fake_llm)
    events = []
    async for ev in run_agent(active_db, _admin(active_db), "hi", conversation_id=CONV):
        events.append(ev)
    tokens = "".join(e.content for e in events if e.type == "token")
    assert tokens.strip() == "compact reply"
    assert events[-1].type == "done"


@pytest.mark.asyncio
async def test_frontier_stream_error_maps_to_error_event(active_db, monkeypatch):
    """If the stream fails with a context-overflow error, run_agent emits the same
    user-facing error message as the non-stream path."""
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "frontier")
    async def _overflow_stream(*a, **k):
        yield {"type": "error", "detail": "context length exceeded", "kind": "context_overflow"}
    monkeypatch.setattr(agent, "_call_llm_stream", _overflow_stream)
    events = []
    async for ev in run_agent(active_db, _admin(active_db), "very long", conversation_id=CONV):
        events.append(ev)
    errs = [e for e in events if e.type == "error"]
    assert len(errs) == 1
    assert "too long" in errs[0].content.lower()


def test_use_streaming_flag_matrix(monkeypatch):
    """_use_streaming(): explicit LLM_STREAM overrides; auto follows AGENT_MODE."""
    from app.services.agent import _use_streaming
    monkeypatch.setattr(agent.settings, "LLM_STREAM", "auto")
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "frontier")
    assert _use_streaming() is True
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "compact")
    assert _use_streaming() is False
    monkeypatch.setattr(agent.settings, "LLM_STREAM", "true")
    assert _use_streaming() is True
    monkeypatch.setattr(agent.settings, "LLM_STREAM", "false")
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "frontier")
    assert _use_streaming() is False


def test_lazy_tools_off_in_frontier_by_default(monkeypatch):
    """Frontier mode disables lazy tool-loading so the full catalogue is sent."""
    from app.services.agent import _lazy_tools_enabled
    monkeypatch.delenv("AGENT_LAZY_TOOLS", raising=False)
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "frontier")
    assert _lazy_tools_enabled() is False
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "compact")
    assert _lazy_tools_enabled() is True


def test_lazy_tools_env_override_wins_over_mode(monkeypatch):
    """An explicit AGENT_LAZY_TOOLS env var always wins over AGENT_MODE default."""
    from app.services.agent import _lazy_tools_enabled
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "frontier")
    monkeypatch.setenv("AGENT_LAZY_TOOLS", "true")
    assert _lazy_tools_enabled() is True # override wins even though frontier default is off
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "compact")
    monkeypatch.setenv("AGENT_LAZY_TOOLS", "false")
    assert _lazy_tools_enabled() is False # override wins even though compact default is on


@pytest.mark.asyncio
async def test_frontier_preserves_long_history_messages(active_db, monkeypatch):
    """In frontier mode a rendered timetable (>4000 chars) in history is preserved,
    not truncated to the compact cap. Guarantees GPT-5.x can reason back over the
    timetable it just showed the user."""
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "frontier")
    monkeypatch.setattr(agent.settings, "LLM_STREAM", "false") # use non-stream path to inspect messages
    big_table = "|A|B|C|\\n" + ("|1|2|3|\\n" * 800) #  7500 chars
    assert len(big_table) > 4000
    history = [{"role": "assistant", "content": big_table}]
    seen = {}
    async def _capture(messages, use_tools=True):
        seen["messages"] = list(messages)
        return {"choices": [{"message": {"content": "ack", "tool_calls": []}}]}
    monkeypatch.setattr(agent, "_call_llm", _capture)
    async for _ in run_agent(active_db, _admin(active_db), "hi", history=history, conversation_id=CONV):
        pass
    asst_msgs = [m for m in seen.get("messages", []) if m.get("role") == "assistant"]
    assert asst_msgs, "expected the assistant history message to be forwarded"
    assert len(asst_msgs[0]["content"]) > 4000, "frontier mode must not truncate to the compact cap"



def test_frontier_prompt_includes_memory_block(active_db, monkeypatch):
    """When the user has stored memories, build_agentic_system_prompt includes a
    REMEMBERED block so the model honours standing preferences proactively."""
    from app.services import agent_memory
    from app.services.smartbell_agent_upgrade.extended_context import build_agentic_system_prompt
    u = _admin(active_db)
    agent_memory.remember(active_db, key="preferred_greeting", value="Habari", user_id=u.id, scope="user")
    agent_memory.remember(active_db, key="table_style", value="always list Status column", user_id=u.id, scope="user")
    prompt = build_agentic_system_prompt(active_db, u)
    assert "REMEMBERED ABOUT " + u.display_name in prompt
    assert "preferred_greeting: Habari" in prompt
    assert "table_style: always list Status column" in prompt
    agent_memory.forget(active_db, key="preferred_greeting", user_id=u.id, scope="user")
    agent_memory.forget(active_db, key="table_style", user_id=u.id, scope="user")
    clean = build_agentic_system_prompt(active_db, u)
    assert "REMEMBERED ABOUT" not in clean
