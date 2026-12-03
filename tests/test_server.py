"""Testes offline: nenhuma chamada sai para a API real."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable

import httpx
import pytest
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from sprinthub_mcp import server
from sprinthub_mcp.client import SprintHubClient, SprintHubError

pytestmark = pytest.mark.anyio
TOKEN = "tok-123-secret"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def mock_api(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[httpx.Request]]:
    """Troca o cliente do servidor por um com transporte falso. Retorna a lista de requisições feitas."""

    def install(handler: Callable[[httpx.Request], httpx.Response]) -> list[httpx.Request]:
        calls: list[httpx.Request] = []

        def record(req: httpx.Request) -> httpx.Response:
            calls.append(req)
            return handler(req)

        api = SprintHubClient(token=TOKEN, instance="minhainst", max_retries=2)
        api._http = httpx.AsyncClient(transport=httpx.MockTransport(record))
        monkeypatch.setattr(server, "api", api)
        monkeypatch.setattr(SprintHubClient, "_backoff", staticmethod(lambda *a: 0))
        return calls

    return install


def ok(_req: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"ok": True})


# --------------------------------------------------------------------------- protocolo (stdio)


async def _stdio_tools(env: dict[str, str]) -> tuple[list[str], str]:
    params = StdioServerParameters(command=sys.executable, args=["-m", "sprinthub_mcp"], env=env)
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        names = [t.name for t in (await s.list_tools()).tools]
        res = await s.call_tool("list_tags", {})
        return names, res.content[0].text


async def test_stdio_lists_tools_and_reports_missing_config() -> None:
    names, text = await _stdio_tools({})
    assert len(names) == 33
    assert "SPRINTHUB_INSTANCE" in text and "SPRINTHUB_API_TOKEN" in text


async def test_read_only_mode_hides_write_tools() -> None:
    names, _ = await _stdio_tools({"SPRINTHUB_READ_ONLY": "true", "SPRINTHUB_DISABLED_TOOLS": "get_report"})
    assert "list_leads" in names and "search_leads" in names
    for write in ("create_lead", "update_lead", "delete_lead", "set_lead_tags", "sprinthub_request", "get_report"):
        assert write not in names


# --------------------------------------------------------------------------- montagem das requisições


async def test_auth_and_instance_sent_everywhere(mock_api) -> None:
    calls = mock_api(ok)
    await server.search_leads("ana@x.com")
    r = calls[-1]
    assert r.method == "POST" and r.url.path == "/leadsadvanced"
    assert r.url.params["i"] == "minhainst" and r.headers["origin"] == "minhainst"
    assert r.url.params["apitoken"] == TOKEN and r.headers["apitoken"] == TOKEN
    assert r.headers["authorization"] == f"Bearer {TOKEN}"
    assert json.loads(r.content)["query"] == "{leads{id,fullname,email,whatsapp,mobile}}"


async def test_list_leads_pagination(mock_api) -> None:
    calls = mock_api(ok)
    await server.list_leads(page=3, limit=20)
    assert calls[-1].url.params["page"] == "3" and calls[-1].url.params["limit"] == "20"


async def test_add_and_remove_tags_keep_existing(mock_api) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.method == "GET":
            return httpx.Response(200, json={"data": {"tags": [{"id": 1}, {"id": 2}]}})
        return httpx.Response(200, json={"ok": True})

    calls = mock_api(handler)
    assert (await server.add_lead_tags(10, [2, 3]))["tags_enviadas"] == [1, 2, 3]
    assert json.loads(calls[-1].content) == {"tags": [1, 2, 3]}
    assert (await server.remove_lead_tags(10, [1]))["tags_enviadas"] == [2]


async def test_funnel_filters(mock_api) -> None:
    calls = mock_api(ok)
    await server.list_funnel_opportunities(
        5, column_id=19, status=["open"], limit=500, created_between=("2026-01-01", "2026-01-31"),
        custom_field_filters=[{"field": "Origem", "value": "Site"}],
    )
    b = json.loads(calls[-1].content)
    assert calls[-1].url.path == "/crm/opportunities/5"
    assert b["limit"] == 100 and b["columnId"] == 19 and b["filterByStatus"] == ["open"]
    assert b["filterByCreateDate"] == {"start": "2026-01-01", "end": "2026-01-31"}
    assert b["filters"][0]["filterType"] == "opField" and b["filters"][0]["properties"]["field"] == "Origem"


async def test_create_opportunity(mock_api) -> None:
    calls = mock_api(ok)
    await server.create_opportunity(funnel_id=33, lead_id=1, column_id=39, title="Teste", value=1500)
    r = calls[-1]
    assert r.url.path == "/crmopportunity" and r.url.params["id"] == "33"
    assert json.loads(r.content) == {
        "title": "Teste", "value": 1500, "crm_column": 39, "lead_id": 1, "sequence": 0, "status": "open",
    }


async def test_schedule_meeting_is_public(mock_api) -> None:
    calls = mock_api(ok)
    await server.schedule_meeting("abc", "2026-12-10T15:30:00.000Z", firstname="Ana", email="a@x.com")
    r = calls[-1]
    assert "apitoken" not in r.url.params and "apitoken" not in r.headers and "authorization" not in r.headers
    body = json.loads(r.content)
    assert body["leadId"] is None and body["formData"] == {"firstname": "Ana", "email": "a@x.com"}


async def test_schedule_meeting_requires_lead_data(mock_api) -> None:
    mock_api(ok)
    with pytest.raises(SprintHubError):
        await server.schedule_meeting("abc", "2026-12-10T15:30:00.000Z")


async def test_generic_request_rejects_full_urls(mock_api) -> None:
    calls = mock_api(ok)
    with pytest.raises(SprintHubError):
        await server.sprinthub_request("GET", "https://evil.example/steal")
    assert calls == []


# --------------------------------------------------------------------------- erros, retry e segurança


async def test_http_error_is_readable_and_redacted(mock_api) -> None:
    mock_api(lambda req: httpx.Response(401, json={"error": "bad token", "echo": TOKEN}))
    with pytest.raises(SprintHubError) as e:
        await server.get_lead(1)
    assert "401" in str(e.value) and TOKEN not in str(e.value)


async def test_get_retries_on_503(mock_api) -> None:
    responses = iter([httpx.Response(503), httpx.Response(200, json={"ok": 1})])
    calls = mock_api(lambda req: next(responses))
    assert await server.list_tags() == {"ok": 1}
    assert len(calls) == 2


async def test_write_is_not_retried_on_503(mock_api) -> None:
    calls = mock_api(lambda req: httpx.Response(503))
    with pytest.raises(SprintHubError):
        await server.create_lead(firstname="Ana")
    assert len(calls) == 1


async def test_write_is_retried_on_429(mock_api) -> None:
    responses = iter([httpx.Response(429), httpx.Response(200, json={"id": 9})])
    calls = mock_api(lambda req: next(responses))
    assert await server.create_lead(firstname="Ana") == {"id": 9}
    assert len(calls) == 2


async def test_network_error_does_not_leak_token(mock_api) -> None:
    def boom(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot connect to {req.url}")

    mock_api(boom)
    with pytest.raises(SprintHubError) as e:
        await server.list_tags()
    assert TOKEN not in str(e.value) and "ConnectError" in str(e.value)
