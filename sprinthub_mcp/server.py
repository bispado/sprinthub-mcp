"""Servidor MCP para o CRM SprintHub (https://docs.sprinthub.com/en/topics/api)."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import __version__
from .client import SprintHubClient, SprintHubError

mcp = MCPServer(
    name="sprinthub",
    title="SprintHub CRM",
    version=__version__,
    instructions=(
        "Ferramentas para o CRM SprintHub: leads, tags, funis/oportunidades, atendimentos (SAC360), "
        "objetos personalizados, relatórios e agenda. Para achar o ID de um lead use search_leads "
        "(busca por nome, e-mail ou telefone). Para listar oportunidades de um funil, chame list_funnels "
        "primeiro para obter os IDs de funil e de etapa (columnId). set_lead_tags SUBSTITUI todas as tags; "
        "para acrescentar use add_lead_tags. delete_lead é permanente. Se um endpoint não estiver coberto, "
        "use sprinthub_request."
    ),
)

api = SprintHubClient()

# O httpx registra a URL completa (com o apitoken) em INFO; não deixe o token ir para os logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

READ = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True)
OVERWRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=True)
DESTRUCTIVE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=True)

Status = Literal["open", "gain", "lost"]


def _clean(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if v is not None}


# --------------------------------------------------------------------------- leads


@mcp.tool(annotations=READ)
async def list_leads(page: int = 0, limit: int = 100) -> Any:
    """Lista os leads da instância (id, fullname, email) e o total, paginado.

    Args:
        page: página, começando em 0.
        limit: itens por página (padrão da API: 100).
    """
    return await api.request("GET", "/leads", params={"page": page, "limit": limit})


@mcp.tool(annotations=READ)
async def search_leads(
    search: str,
    fields: str = "id,fullname,email,whatsapp,mobile",
    page: int = 0,
    limit: int = 15,
) -> Any:
    """Busca leads por nome, sobrenome, telefone ou e-mail. Use para descobrir o ID de um lead.

    Args:
        search: texto a procurar (ex.: e-mail, telefone ou nome; uma letra só não retorna nada).
        fields: campos a retornar, separados por vírgula.
        page: página, começando em 0.
        limit: itens por página.
    """
    body = {"query": "{leads{" + fields + "}}", "search": search, "page": page, "limit": limit}
    return await api.request("POST", "/leadsadvanced", json=body)


@mcp.tool(annotations=READ)
async def get_lead(lead_id: int, all_fields: bool = True, fields: str | None = None) -> Any:
    """Retorna os dados de um lead.

    Args:
        lead_id: ID do lead.
        all_fields: se true, inclui campos personalizados.
        fields: alternativa: seleção de campos fixos, ex. "firstname,lastname,email,tags{id,tag,color}".
            Quando informado, ignora all_fields.
    """
    params: dict[str, Any] = {}
    if fields:
        params["query"] = "{lead{" + fields + "}}"
    elif all_fields:
        params["allFields"] = 1
    return await api.request("GET", f"/leads/{lead_id}", params=params)


@mcp.tool(annotations=WRITE)
async def create_lead(
    firstname: str | None = None,
    lastname: str | None = None,
    email: str | None = None,
    whatsapp: str | None = None,
    mobile: str | None = None,
    phone: str | None = None,
    country: str | None = None,
    state: str | None = None,
    city: str | None = None,
    address: str | None = None,
    zipcode: str | None = None,
    timezone: str | None = None,
    preferred_locale: str | None = None,
    extra_fields: dict[str, Any] | None = None,
) -> Any:
    """Cria um lead.

    Telefones no formato "+55 11 97107 1713"; country em inglês (ex. "Brazil");
    timezone ex. "America/Sao_Paulo"; preferred_locale ex. "pt-BR".
    extra_fields: campos personalizados, usando o alias do campo como chave.
    """
    body = _clean(
        dict(
            firstname=firstname, lastname=lastname, email=email, whatsapp=whatsapp, mobile=mobile,
            phone=phone, country=country, state=state, city=city, address=address, zipcode=zipcode,
            timezone=timezone, preferred_locale=preferred_locale,
        )
    )
    body.update(extra_fields or {})
    return await api.request("POST", "/leads", json=body)


@mcp.tool(annotations=WRITE)
async def update_lead(lead_id: int, fields: dict[str, Any]) -> Any:
    """Atualiza campos de um lead pelo ID. `fields` usa os aliases dos campos
    (ex. {"firstname": "Ana", "city": "Recife"}); campos personalizados também pelo alias."""
    return await api.request("PUT", f"/leads/{lead_id}", json=fields)


@mcp.tool(annotations=WRITE)
async def update_lead_by_field(field: str, value: str, fields: dict[str, Any]) -> Any:
    """Atualiza lead(s) localizando-os por um campo, ex. field="email", value="ana@x.com".

    Atenção: TODOS os leads com esse valor serão alterados — use um campo único (e-mail, telefone).
    """
    return await api.request("PUT", f"/leadsbyfield/{field}/{value}", json=fields)


@mcp.tool(annotations=WRITE)
async def update_lead_utms(
    lead_id: int,
    utm_source: str | None = None,
    utm_medium: str | None = None,
    utm_campaign: str | None = None,
    utm_content: str | None = None,
    utm_term: str | None = None,
) -> Any:
    """Registra UTMs em um lead (cada chamada adiciona uma nova linha na aba de UTMs do lead)."""
    body = _clean(
        dict(utm_source=utm_source, utm_medium=utm_medium, utm_campaign=utm_campaign,
             utm_content=utm_content, utm_term=utm_term)
    )
    return await api.request("PUT", f"/leads/utm/{lead_id}", json=body)


@mcp.tool(annotations=READ)
async def get_archived_lead(lead_id: int) -> Any:
    """Consulta um lead arquivado."""
    return await api.request("POST", "/lead/archive", json={"archived": True, "id": lead_id})


@mcp.tool(annotations=DESTRUCTIVE)
async def delete_lead(lead_id: int) -> Any:
    """EXCLUI PERMANENTEMENTE um lead. Não pode ser desfeito — confirme com o usuário antes."""
    return await api.request("DELETE", f"/leads/{lead_id}")


# --------------------------------------------------------------------------- tags


@mcp.tool(annotations=READ)
async def list_tags() -> Any:
    """Lista todas as tags da instância (IDs e nomes)."""
    return await api.request("GET", "/tags")


@mcp.tool(annotations=READ)
async def get_lead_tags(lead_id: int) -> Any:
    """Retorna as tags atuais de um lead (id, tag, color)."""
    return await api.request("GET", f"/leads/{lead_id}", params={"query": "{tags{id,tag,color}}"})


@mcp.tool(annotations=OVERWRITE)
async def set_lead_tags(lead_id: int, tag_ids: list[int]) -> Any:
    """SUBSTITUI todas as tags do lead pela lista informada. Para só acrescentar, use add_lead_tags."""
    return await api.request("PUT", f"/leads/{lead_id}", json={"tags": tag_ids})


def _extract_tag_ids(data: Any) -> list[int]:
    """Procura uma lista de tags {id,...} em qualquer nível da resposta."""
    if isinstance(data, dict):
        tags = data.get("tags")
        if isinstance(tags, list):
            return [t["id"] if isinstance(t, dict) else t for t in tags]
        for v in data.values():
            found = _extract_tag_ids(v)
            if found:
                return found
    return []


@mcp.tool(annotations=WRITE)
async def add_lead_tags(lead_id: int, tag_ids: list[int]) -> Any:
    """Acrescenta tags ao lead mantendo as existentes."""
    current = _extract_tag_ids(await get_lead_tags(lead_id))
    merged = list(dict.fromkeys([*current, *tag_ids]))
    result = await api.request("PUT", f"/leads/{lead_id}", json={"tags": merged})
    return {"tags_enviadas": merged, "resposta": result}


@mcp.tool(annotations=WRITE)
async def remove_lead_tags(lead_id: int, tag_ids: list[int]) -> Any:
    """Remove as tags informadas do lead mantendo as demais."""
    current = _extract_tag_ids(await get_lead_tags(lead_id))
    remaining = [t for t in current if t not in set(tag_ids)]
    result = await api.request("PUT", f"/leads/{lead_id}", json={"tags": remaining})
    return {"tags_enviadas": remaining, "resposta": result}


# --------------------------------------------------------------------------- CRM / oportunidades


@mcp.tool(annotations=READ)
async def list_funnels() -> Any:
    """Lista os funis (pipelines) do CRM com suas etapas (`columns`). Use os IDs em
    list_funnel_opportunities (funnel_id e column_id) e create_opportunity."""
    return await api.request("GET", "/crm")


@mcp.tool(annotations=READ)
async def list_funnel_opportunities(
    funnel_id: int,
    column_id: int | None = None,
    page: int = 0,
    limit: int = 50,
    status: list[Status] | None = None,
    user_ids: list[int] | None = None,
    search: str = "",
    search_by: Literal["lead", "opportunity"] = "lead",
    created_between: tuple[str, str] | None = None,
    expected_close_between: tuple[str, str] | None = None,
    custom_field_filters: list[dict[str, Any]] | None = None,
) -> Any:
    """Lista oportunidades de um funil com filtros.

    Sem column_id a resposta vem por etapa (kanban) e a paginação é ignorada; com column_id
    vem uma lista plana paginada daquela etapa.

    Args:
        funnel_id: ID do funil (de list_funnels).
        column_id: ID da etapa, opcional.
        page: página, começando em 0 (só pagina quando column_id é informado).
        limit: máx. 100.
        status: subconjunto de ["open", "gain", "lost"]; vazio = todos.
        user_ids: IDs dos responsáveis; vazio = todos.
        search: busca por nome/telefone/e-mail do lead (não busca campos personalizados).
        search_by: "lead" ou "opportunity".
        created_between / expected_close_between: ("YYYY-MM-DD", "YYYY-MM-DD").
        custom_field_filters: lista de {"field": <nome do campo como aparece no CRM>,
            "value": <valor>, "operator": "=" | "!=" | "contains"}.
            Campo inexistente no funil retorna lista vazia sem erro.
    """
    filters = [
        {
            "operator": "AND",
            "category": "opportunity",
            "filterType": "opField",
            "properties": {
                "field": f["field"],
                "fieldType": f.get("fieldType", "text"),
                "operator": f.get("operator", "="),
                "value": str(f["value"]),
            },
        }
        for f in (custom_field_filters or [])
    ]

    def _range(r: tuple[str, str] | None) -> dict[str, str] | None:
        return {"start": r[0], "end": r[1]} if r else None

    body: dict[str, Any] = {
        "filterByUsers": user_ids or [],
        "filterByStatus": status or [],
        "filterByCreateDate": _range(created_between),
        "filterByExpectedCloseDate": _range(expected_close_between),
        "filters": filters,
        "search": search,
        "searchBy": search_by,
        "page": page,
        "limit": min(limit, 100),
    }
    if column_id is not None:
        body["columnId"] = column_id
    return await api.request("POST", f"/crm/opportunities/{funnel_id}", json=body)


@mcp.tool(annotations=READ)
async def list_lead_opportunities(lead_id: int) -> Any:
    """Lista todas as oportunidades de um lead."""
    return await api.request("GET", f"/listopportunitysleadcomplete/{lead_id}")


@mcp.tool(annotations=READ)
async def get_opportunity(opportunity_id: int) -> Any:
    """Retorna os dados de uma oportunidade."""
    return await api.request("GET", f"/crmopportunity/{opportunity_id}")


def _opportunity_body(**kw: Any) -> dict[str, Any]:
    fields = kw.pop("fields", None)
    body = _clean(kw)
    if fields:
        body["fields"] = fields
    return body


@mcp.tool(annotations=WRITE)
async def create_opportunity(
    funnel_id: int,
    lead_id: int,
    column_id: int,
    title: str,
    value: float = 0,
    status: Status = "open",
    user_id: int | None = None,
    expected_close_date: str | None = None,
    sequence: int = 0,
    fields: dict[str, Any] | None = None,
) -> Any:
    """Cria uma oportunidade (negócio) num funil.

    Args:
        funnel_id: ID do funil. column_id: ID da etapa (ambos de list_funnels).
        user_id: ID do usuário responsável.
        expected_close_date: ISO 8601, ex. "2026-12-31T15:00:00.000Z".
        fields: campos personalizados da oportunidade, pelo nome.
    """
    body = _opportunity_body(
        title=title, value=value, crm_column=column_id, lead_id=lead_id, sequence=sequence,
        status=status, user=user_id, expectedCloseDate=expected_close_date, fields=fields,
    )
    return await api.request("POST", "/crmopportunity", params={"id": funnel_id}, json=body)


@mcp.tool(annotations=WRITE)
async def update_opportunity(
    opportunity_id: int,
    funnel_id: int,
    title: str | None = None,
    value: float | None = None,
    column_id: int | None = None,
    status: Status | None = None,
    user_id: int | None = None,
    expected_close_date: str | None = None,
    sequence: int | None = None,
    fields: dict[str, Any] | None = None,
) -> Any:
    """Atualiza uma oportunidade (mover de etapa = column_id; ganhar/perder = status)."""
    body = _opportunity_body(
        title=title, value=value, crm_column=column_id, sequence=sequence, status=status,
        user=user_id, expectedCloseDate=expected_close_date, fields=fields,
    )
    return await api.request("PUT", f"/crmopportunity/{opportunity_id}", params={"id": funnel_id}, json=body)


# --------------------------------------------------------------------------- atendimentos (SAC360)


@mcp.tool(annotations=READ)
async def list_lead_services(lead_id: int) -> Any:
    """Lista os atendimentos (SAC360: WhatsApp, chat etc.) de um lead."""
    return await api.request("GET", f"/sac360/lead/{lead_id}")


@mcp.tool(annotations=READ)
async def list_lead_files(lead_id: int) -> Any:
    """Lista os arquivos trocados em todos os atendimentos de um lead (URLs podem expirar)."""
    return await api.request("GET", f"/sac360/list_file_lead/{lead_id}")


@mcp.tool(annotations=READ)
async def list_service_files(service_id: int) -> Any:
    """Lista os arquivos de um atendimento específico."""
    return await api.request("GET", f"/sac360/list_file_attendance/{service_id}")


# --------------------------------------------------------------------------- objetos personalizados

DEF_QUERY = (
    "{definitions{id,name,pluralName,relationship{id},isPublished,allowDynamicInsert,"
    "fields{label,alias,defaultValue,type,required,uniqueIdentifier,properties}}}"
)


@mcp.tool(annotations=READ)
async def list_custom_object_definitions() -> Any:
    """Lista as definições de objetos personalizados e seus campos (use `alias` como chave ao criar)."""
    return await api.request("GET", "/customobjects/def", params={"query": DEF_QUERY})


@mcp.tool(annotations=READ)
async def get_lead_custom_objects(lead_id: int) -> Any:
    """Lista os objetos personalizados vinculados a um lead."""
    return await api.request("GET", f"/lead/customobjects/{lead_id}")


@mcp.tool(annotations=WRITE)
async def create_custom_object(definition_id: int, data: dict[str, Any], link_to_lead_id: int | None = None) -> Any:
    """Cria um objeto personalizado. `data` usa o alias de cada campo como chave.
    Se link_to_lead_id for informado, já vincula o objeto criado ao lead."""
    created = await api.request("POST", f"/customobjects/objects/{definition_id}", json=data)
    if link_to_lead_id is None:
        return created
    obj_id = created.get("id") if isinstance(created, dict) else None
    if obj_id is None and isinstance(created, dict) and isinstance(created.get("data"), dict):
        obj_id = created["data"].get("id")
    if obj_id is None:
        return {"objeto": created, "aviso": "Não encontrei o ID do objeto na resposta; use link_custom_object."}
    link = await link_custom_object(obj_id, link_to_lead_id)
    return {"objeto": created, "vinculo": link}


@mcp.tool(annotations=WRITE)
async def link_custom_object(object_id: int, lead_id: int) -> Any:
    """Vincula um objeto personalizado existente a um lead/contato."""
    body = {"objectId": object_id, "linkType": "lead", "targetId": lead_id, "amount": 1}
    return await api.request("POST", "/customobjects/link", json=body)


# --------------------------------------------------------------------------- relatórios


@mcp.tool(annotations=READ)
async def list_reports() -> Any:
    """Lista os relatórios personalizados (avançados) criados na interface."""
    return await api.request("GET", "/advancedreports")


@mcp.tool(annotations=READ)
async def get_report(report_id: int) -> Any:
    """Retorna os dados de um relatório. O SprintHub recomenda no máx. ~3 chamadas por relatório por dia."""
    return await api.request("GET", f"/reportchart/{report_id}")


# --------------------------------------------------------------------------- agenda


@mcp.tool(annotations=READ)
async def list_calendars() -> Any:
    """Lista os calendários (id, name, publicId, nextMeeting...)."""
    q = "{calendars{id,name,isPublished,createDate,userId,updateDate,publicId,nextMeeting}}"
    return await api.request("GET", "/pcalendar", params={"query": q})


@mcp.tool(annotations=READ)
async def list_calendar_meetings(calendar_id: int, from_date: str, page: int = 0) -> Any:
    """Lista reuniões de um calendário a partir de uma data (ISO 8601 UTC, ex. "2026-12-01T03:00:00.000Z")."""
    return await api.request("GET", f"/calendarmeeting/{calendar_id}", params={"page": page, "from": from_date})


@mcp.tool(annotations=WRITE)
async def schedule_meeting(
    calendar_key: str,
    date: str,
    lead_id: int | None = None,
    firstname: str | None = None,
    email: str | None = None,
    extra_form_data: dict[str, Any] | None = None,
    opportunity_id: int | None = None,
) -> Any:
    """Agenda uma reunião num calendário público.

    Args:
        calendar_key: final do link público do calendário (.../calendar/<calendar_key>).
        date: horário em ISO 8601 UTC, ex. "2026-12-10T15:30:00.000Z". O horário precisa estar livre.
        lead_id: lead existente. Se omitido, informe firstname/email para criar um lead novo.
    """
    form: dict[str, Any] = {}
    if lead_id is None:
        form = _clean({"firstname": firstname, "email": email})
        form.update(extra_form_data or {})
        if not form:
            raise SprintHubError("Sem lead_id, informe firstname/email (ou extra_form_data) para criar o lead.")
    body = {
        "keyName": calendar_key,
        "leadId": lead_id,
        "opportunityId": opportunity_id,
        "date": date,
        "formData": form,
        "properties": {},
    }
    return await api.request("POST", "/calendarmeeting", json=body, auth=False)


# --------------------------------------------------------------------------- genérico


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=True))
async def sprinthub_request(
    method: Literal["GET", "POST", "PUT", "DELETE"],
    path: str,
    query: dict[str, Any] | None = None,
    body: Any = None,
) -> Any:
    """Chamada livre à API do SprintHub, para endpoints não cobertos pelas outras ferramentas.
    `path` relativo ao host da API (ex. "/leads/123"). Instância e token são adicionados automaticamente."""
    if path.startswith("http"):
        raise SprintHubError("Informe apenas o caminho (ex. /leads/123), não a URL completa.")
    return await api.request(method, path, params=query, json=body)


def _truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "sim", "on"}


async def _apply_tool_filters() -> list[str]:
    """Remove ferramentas conforme SPRINTHUB_READ_ONLY e SPRINTHUB_DISABLED_TOOLS. Retorna as removidas."""
    disabled = {t.strip() for t in os.environ.get("SPRINTHUB_DISABLED_TOOLS", "").split(",") if t.strip()}
    read_only = _truthy("SPRINTHUB_READ_ONLY")
    removed = []
    for tool in await mcp.list_tools():
        is_write = not (tool.annotations and tool.annotations.read_only_hint)
        if tool.name in disabled or (read_only and is_write):
            mcp.remove_tool(tool.name)
            removed.append(tool.name)
    return removed


def main() -> None:
    if any(a in ("--version", "-V") for a in sys.argv[1:]):
        print(f"sprinthub-mcp {__version__}")
        return
    removed = asyncio.run(_apply_tool_filters())
    if removed:
        print(f"sprinthub-mcp: ferramentas desativadas: {', '.join(removed)}", file=sys.stderr)
    mcp.run()


if __name__ == "__main__":
    main()
