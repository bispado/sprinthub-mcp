"""Cliente HTTP para a API do SprintHub.

A documentação do SprintHub é inconsistente quanto à autenticação: algumas
páginas usam `apitoken` na query string, outras no header `apitoken`, outras
`Authorization: Bearer`. Para funcionar em todos os endpoints, enviamos as três
formas em toda requisição. A instância vai como `?i=` e no header `origin`.
"""

from __future__ import annotations

import asyncio
import os
import random
from typing import Any

import httpx
from mcp.server.mcpserver.exceptions import ToolError

from . import __version__

DEFAULT_BASE_URL = "https://sprinthub-api-master.sprinthub.app"
RETRY_STATUS = {429, 502, 503, 504}
MAX_ERROR_CHARS = 2000


class SprintHubError(ToolError):
    """Erro previsto: a mensagem chega ao modelo."""


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


class SprintHubClient:
    def __init__(
        self,
        token: str | None = None,
        instance: str | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> None:
        self.token = (token or os.environ.get("SPRINTHUB_API_TOKEN", "")).strip()
        self.instance = (instance or os.environ.get("SPRINTHUB_INSTANCE", "")).strip()
        self.base_url = (base_url or os.environ.get("SPRINTHUB_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout if timeout is not None else _env_float("SPRINTHUB_TIMEOUT", 30.0)
        self.max_retries = max_retries if max_retries is not None else int(_env_float("SPRINTHUB_MAX_RETRIES", 3))
        self._http: httpx.AsyncClient | None = None

    def _client(self) -> httpx.AsyncClient:
        if self._http is None or self._http.is_closed:
            self._http = httpx.AsyncClient(
                timeout=self.timeout,
                headers={"User-Agent": f"sprinthub-mcp/{__version__}"},
            )
        return self._http

    async def aclose(self) -> None:
        if self._http is not None:
            await self._http.aclose()

    def _check_config(self, auth: bool) -> None:
        missing = []
        if not self.instance:
            missing.append("SPRINTHUB_INSTANCE")
        if auth and not self.token:
            missing.append("SPRINTHUB_API_TOKEN")
        if missing:
            raise SprintHubError(
                "Configuração ausente: defina " + ", ".join(missing) + " nas variáveis de ambiente do servidor MCP."
            )

    def _redact(self, text: str) -> str:
        return text.replace(self.token, "***") if self.token else text

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any = None,
        auth: bool = True,
    ) -> Any:
        self._check_config(auth)
        method = method.upper()
        query: dict[str, Any] = {"i": self.instance}
        headers = {"Content-Type": "application/json", "Accept": "application/json", "origin": self.instance}
        if auth:
            query["apitoken"] = self.token
            headers["apitoken"] = self.token
            headers["Authorization"] = f"Bearer {self.token}"
        if params:
            query.update({k: v for k, v in params.items() if v is not None})

        url = f"{self.base_url}/{path.lstrip('/')}"
        attempt = 0
        while True:
            try:
                resp = await self._client().request(method, url, params=query, json=json, headers=headers)
            except httpx.HTTPError as e:
                # Repete só leituras: uma escrita pode ter sido aplicada antes da falha.
                if method == "GET" and attempt < self.max_retries:
                    attempt += 1
                    await asyncio.sleep(self._backoff(attempt))
                    continue
                # Não repassa a URL: ela contém o token.
                raise SprintHubError(f"Falha de rede ao chamar o SprintHub ({type(e).__name__}).") from None

            # 429 significa que a requisição não foi processada, então é seguro repetir qualquer método.
            retryable = resp.status_code == 429 or (method == "GET" and resp.status_code in RETRY_STATUS)
            if retryable and attempt < self.max_retries:
                attempt += 1
                await asyncio.sleep(self._backoff(attempt, resp.headers.get("Retry-After")))
                continue
            break

        try:
            data: Any = resp.json()
        except ValueError:
            data = resp.text

        if resp.status_code >= 400:
            hint = {
                401: " (token inválido/expirado ou instância errada)",
                403: " (a chave de API não tem permissão para este recurso)",
                404: " (recurso não encontrado)",
                429: " (limite de requisições atingido; tente mais tarde)",
            }.get(resp.status_code, "")
            detail = self._redact(str(data))[:MAX_ERROR_CHARS]
            raise SprintHubError(f"SprintHub respondeu HTTP {resp.status_code}{hint}: {detail}")
        return data

    @staticmethod
    def _backoff(attempt: int, retry_after: str | None = None) -> float:
        if retry_after:
            try:
                return min(float(retry_after), 60.0)
            except ValueError:
                pass
        return min(2 ** (attempt - 1), 10) + random.uniform(0, 0.5)
