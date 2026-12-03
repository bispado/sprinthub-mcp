# SprintHub MCP

[![CI](https://github.com/bispado/sprinthub-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/bispado/sprinthub-mcp/actions/workflows/ci.yml)

Servidor [MCP](https://modelcontextprotocol.io) que conecta o Claude (ou qualquer cliente MCP) ao
CRM **SprintHub**: leads, tags, funis e oportunidades, atendimentos, objetos personalizados, relatórios e agenda.

> Projeto da comunidade, não oficial. Usa a [API pública do SprintHub](https://docs.sprinthub.com/en/topics/api).

## 1. Pegue sua chave de API

No SprintHub: ⚙️ **Configurações → Documentação e chave de API → Gerar nova chave**.
Escolha o usuário cujas permissões a chave vai usar e os recursos liberados (Contatos, Leads, Negócios…).

Você também vai precisar do **nome da instância**: o subdomínio de `https://<instancia>.sprinthub.app`.

## 2. Instale

Requer Python 3.10+. A forma mais simples é com [uv](https://docs.astral.sh/uv/), que roda direto do GitHub sem instalação manual:

```bash
uvx --from git+https://github.com/bispado/sprinthub-mcp sprinthub-mcp --version
```

Ou com pip:

```bash
pip install git+https://github.com/bispado/sprinthub-mcp
```

## 3. Configure no seu cliente MCP

### Claude Desktop

Edite `claude_desktop_config.json` (Configurações → Desenvolvedor → Editar configuração):

```json
{
  "mcpServers": {
    "sprinthub": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/bispado/sprinthub-mcp", "sprinthub-mcp"],
      "env": {
        "SPRINTHUB_API_TOKEN": "sua-chave",
        "SPRINTHUB_INSTANCE": "sua-instancia"
      }
    }
  }
}
```

Se instalou com pip, use `"command": "sprinthub-mcp"` e `"args": []`.

### Claude Code

```bash
claude mcp add sprinthub \
  -e SPRINTHUB_API_TOKEN=sua-chave \
  -e SPRINTHUB_INSTANCE=sua-instancia \
  -- uvx --from git+https://github.com/bispado/sprinthub-mcp sprinthub-mcp
```

### Outros clientes (Cursor, Windsurf, VS Code…)

Qualquer cliente que aceite servidores MCP via **stdio**: comando `sprinthub-mcp` (ou o `uvx` acima) com as variáveis de ambiente abaixo.

## Variáveis de ambiente

| Variável | Obrigatória | Descrição |
|---|---|---|
| `SPRINTHUB_API_TOKEN` | sim | Chave de API |
| `SPRINTHUB_INSTANCE` | sim | Nome da instância |
| `SPRINTHUB_READ_ONLY` | não | `true` expõe só ferramentas de leitura (recomendado para começar) |
| `SPRINTHUB_DISABLED_TOOLS` | não | Lista separada por vírgula, ex. `delete_lead,sprinthub_request` |
| `SPRINTHUB_TIMEOUT` | não | Timeout por requisição em segundos (padrão 30) |
| `SPRINTHUB_MAX_RETRIES` | não | Novas tentativas em 429/5xx (padrão 3) |
| `SPRINTHUB_BASE_URL` | não | Padrão `https://sprinthub-api-master.sprinthub.app` |

## Ferramentas (33)

| Área | Leitura | Escrita |
|---|---|---|
| Leads | `list_leads`, `search_leads`, `get_lead`, `get_archived_lead` | `create_lead`, `update_lead`, `update_lead_by_field`, `update_lead_utms`, `delete_lead` ⚠️ |
| Tags | `list_tags`, `get_lead_tags` | `add_lead_tags`, `remove_lead_tags`, `set_lead_tags` (substitui todas) |
| CRM | `list_funnels`, `list_funnel_opportunities`, `list_lead_opportunities`, `get_opportunity` | `create_opportunity`, `update_opportunity` |
| Atendimentos (SAC360) | `list_lead_services`, `list_lead_files`, `list_service_files` | |
| Objetos personalizados | `list_custom_object_definitions`, `get_lead_custom_objects` | `create_custom_object`, `link_custom_object` |
| Relatórios | `list_reports`, `get_report` | |
| Agenda | `list_calendars`, `list_calendar_meetings` | `schedule_meeting` |
| Genérico | | `sprinthub_request` (qualquer endpoint da API) |

Exemplos de pedidos: *"liste os leads chamados Rodrigo"*, *"quantas oportunidades abertas há em cada etapa do funil Vendas?"*,
*"adicione a tag VIP ao lead 2193"*, *"mova a oportunidade 3934 para a etapa Proposta"*.

## Segurança

- O token fica só nas variáveis de ambiente do seu cliente MCP. Não é registrado em log e é removido das mensagens de erro.
- Todas as ferramentas têm anotações MCP (`readOnlyHint`, `destructiveHint`), para o cliente pedir confirmação antes de escrever.
- `delete_lead` é permanente. Use `SPRINTHUB_READ_ONLY=true` ou `SPRINTHUB_DISABLED_TOOLS` para restringir.
- A chave herda as permissões do usuário escolhido no SprintHub: crie uma chave só com os recursos necessários.
- Escritas não são repetidas automaticamente em falhas de rede/5xx (para não duplicar dados); só em HTTP 429.

## Estado da validação

Validado contra uma instância real (somente leitura): `list_funnels`, `list_tags`, `list_leads`, `search_leads`,
`get_lead`, `get_lead_tags`, `list_lead_opportunities`, `list_lead_services`, `list_reports`, `list_calendars`,
`list_custom_object_definitions`, `list_funnel_opportunities`.

As ferramentas de escrita seguem a documentação oficial, mas ainda não foram exercitadas contra a API real.
Pontos em que a documentação é ambígua:

- **Autenticação**: as páginas usam formatos diferentes; o cliente envia `apitoken` na query, no header `apitoken` e como `Authorization: Bearer`, e a instância como `?i=` e no header `origin`.
- **`update_lead`** usa `PUT /leads/{id}` (padrão da página de tags); a página "Updating lead fields" mostra `PUT /leads` sem ID.
- Respostas de criar/atualizar não estão documentadas em texto; as ferramentas devolvem o JSON bruto da API.

Não incluídos: webhook de VoIP (é o provedor de telefonia que chama) e script de tracking (JavaScript de navegador).

Encontrou um comportamento diferente? Abra uma [issue](https://github.com/bispado/sprinthub-mcp/issues).

## Desenvolvimento

```bash
git clone https://github.com/bispado/sprinthub-mcp
cd sprinthub-mcp
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest                        # testes offline, sem chamar a API
```

## Licença

MIT
