"""Unit tests for the tool-calling framework (registry pattern + gating)."""
from agent_tools import ToolContext, ToolRegistry, registry


def test_builtin_tools_registered():
    names = registry.names()
    for expected in ("search_code", "search_logs", "query_database", "generate_report", "create_work_item"):
        assert expected in names


def test_openai_schema_shape():
    schema = registry.get("generate_report").openai_schema()
    assert schema["type"] == "function"
    assert schema["function"]["name"] == "generate_report"
    assert "parameters" in schema["function"]


def test_per_agent_gating_blocks_unlisted_tool():
    ctx = ToolContext(agent_id="a1")
    res = registry.execute("generate_report", {"title": "t", "sections": []}, ctx, allowed=["search_code"])
    assert res.ok is False
    assert "not permitted" in res.error


def test_requires_project_enforced():
    ctx = ToolContext(agent_id="a1", project_id=None)
    res = registry.execute("search_code", {"query": "x"}, ctx, allowed=["search_code"])
    assert res.ok is False
    assert "project" in res.error.lower()


def test_generate_report_executes():
    ctx = ToolContext(agent_id="a1")
    res = registry.execute(
        "generate_report",
        {"title": "My Report", "sections": [{"heading": "H", "body": "B"}]},
        ctx,
        allowed=["generate_report"],
    )
    assert res.ok is True
    assert "# My Report" in res.output["markdown"]
    assert "## H" in res.output["markdown"]


def test_create_work_item_executes():
    ctx = ToolContext(agent_id="a1")
    res = registry.execute("create_work_item", {"title": "Fix bug", "priority": "high"}, ctx, allowed=["create_work_item"])
    assert res.ok is True
    assert res.output["ref"].startswith("WI-")
    assert res.output["priority"] == "high"


def test_openai_tools_filters_project_tools_without_project():
    schemas = registry.openai_tools(["search_code", "generate_report"], has_project=False)
    names = {s["function"]["name"] for s in schemas}
    assert "generate_report" in names
    assert "search_code" not in names  # requires_project filtered out


def test_isolated_registry_decorator():
    reg = ToolRegistry()

    @reg.tool(name="echo", description="echo", parameters={"type": "object", "properties": {}})
    def _echo(args, ctx):
        return {"got": args}

    res = reg.execute("echo", {"k": 1}, ToolContext(), allowed=["echo"])
    assert res.ok and res.output == {"got": {"k": 1}}
