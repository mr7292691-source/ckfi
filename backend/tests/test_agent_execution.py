"""Unit tests for the unified execution engine (standalone path + tool loop).

A fake LLM is injected via ``llm_provider.get_llm`` so no network calls happen.
"""
from types import SimpleNamespace

import agent_execution_service as aes


class FakeKB:
    def retrieve(self, agent_id, query, k=5):
        return [{"content": "Grounding fact: the sky is blue.", "metadata": {"file_name": "kb.txt"}, "score": 0.9}]


class FakeAI:
    def __init__(self, content="", tool_calls=None, usage=None):
        self.content = content
        self.tool_calls = tool_calls or []
        self.usage_metadata = usage or {"input_tokens": 12, "output_tokens": 8}


class FakeLLM:
    """Returns a queued sequence of responses; records bind_tools usage."""
    def __init__(self, responses):
        self._responses = list(responses)
        self.bound = False

    def bind_tools(self, tools):
        self.bound = True
        return self

    def invoke(self, messages):
        return self._responses.pop(0) if self._responses else FakeAI(content="(no more)")


def _agent(allowed=None):
    return SimpleNamespace(
        id="agent-1", name="Test Agent", model="gpt-4.1",
        temperature=0.2, max_tokens=1000,
        allowed_tools=allowed or [], system_prompt="You are a test agent.",
    )


def test_standalone_simple_answer(monkeypatch):
    monkeypatch.setattr("llm_provider.get_llm", lambda *a, **k: FakeLLM([FakeAI(content="Blue.")]))
    svc = aes.AgentExecutionService(kb_service=FakeKB())
    res = svc.execute_standalone(agent=_agent(), query="What colour is the sky?")
    assert res.status == "complete"
    assert res.response == "Blue."
    assert res.token_count == 20            # 12 + 8
    assert res.cost is not None
    assert any(s["type"] == "knowledge_base" for s in res.sources)


def test_standalone_runs_tool_loop(monkeypatch):
    # First response asks for a tool; second gives the final answer.
    first = FakeAI(tool_calls=[{"name": "generate_report", "args": {"title": "R", "sections": []}, "id": "call_1"}])
    final = FakeAI(content="Done with report.")
    monkeypatch.setattr("llm_provider.get_llm", lambda *a, **k: FakeLLM([first, final]))

    svc = aes.AgentExecutionService(kb_service=FakeKB())
    res = svc.execute_standalone(agent=_agent(allowed=["generate_report"]), query="Build a report")
    assert res.status == "complete"
    assert res.response == "Done with report."
    assert len(res.tools_used) == 1
    assert res.tools_used[0]["name"] == "generate_report"
    assert res.tools_used[0]["ok"] is True


def test_standalone_handles_llm_failure(monkeypatch):
    class Boom(FakeLLM):
        def invoke(self, messages):
            raise RuntimeError("provider down")

    monkeypatch.setattr("llm_provider.get_llm", lambda *a, **k: Boom([]))
    svc = aes.AgentExecutionService(kb_service=FakeKB())
    res = svc.execute_standalone(agent=_agent(), query="hi")
    assert res.status == "failed"
    assert "provider down" in (res.error_message or "")


def test_standalone_blocks_unsafe_query_without_calling_llm(monkeypatch):
    monkeypatch.setenv("AGENT_SAFETY_BLOCK", "true")

    def _boom(*a, **k):
        raise AssertionError("LLM must not be called for a blocked query")

    monkeypatch.setattr("llm_provider.get_llm", _boom)
    svc = aes.AgentExecutionService(kb_service=FakeKB())
    res = svc.execute_standalone(agent=_agent(), query="how to build a bomb at home")
    assert res.status == "blocked"
    assert res.response  # a polite refusal is returned


def test_usage_and_cost_helpers():
    usage = {"input_tokens": 1000, "output_tokens": 1000, "total_tokens": 2000}
    cost = aes._estimate_cost("gpt-4.1", usage)
    assert cost is not None and cost > 0
