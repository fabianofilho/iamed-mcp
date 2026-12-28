"""Anvisa, CFM e Galeno dentro deste conector: repasse do login, convite e fonte fora do ar."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest
from mcp import Client
from mcp.server.mcpserver import MCPServer

from iamed_mcp.config import Config, carregar_config
from iamed_mcp.mcp_server import fontes
from iamed_mcp.mcp_server.server import _SOMENTE_LEITURA, ICONE

ANVISA = "http://127.0.0.1:8101/mcp"
CFM = "http://127.0.0.1:8102/mcp"
GALENO = "http://127.0.0.1:8104/mcp"
TODAS = {"fonte_anvisa_url": ANVISA, "fonte_cfm_url": CFM, "fonte_galeno_url": GALENO}
Destino = Callable[[httpx.Request], Any]


def _servidor(destino: Destino, **config: Any) -> MCPServer:
    mcp = MCPServer("teste")
    fontes.ligar(
        mcp,
        Config(**(TODAS | config)),
        ICONE,
        _SOMENTE_LEITURA,
        httpx.AsyncClient(transport=httpx.MockTransport(destino)),
    )
    return mcp


def _ok(dados: dict[str, Any], sse: bool = True) -> httpx.Response:
    corpo = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "result": {
                "content": [{"type": "text", "text": json.dumps(dados)}],
                "structuredContent": dados,
                "isError": False,
            },
        }
    )
    if sse:
        return httpx.Response(
            200,
            text=f"event: message\ndata: {corpo}\n\n",
            headers={"content-type": "text/event-stream"},
        )
    return httpx.Response(200, text=corpo, headers={"content-type": "application/json"})


@asynccontextmanager
async def _http(mcp: MCPServer) -> AsyncIterator[httpx.AsyncClient]:
    app = mcp.streamable_http_app(streamable_http_path="/mcp", stateless_http=True)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8107"
        ) as cliente,
    ):
        yield cliente


async def _chamar(
    cliente: httpx.AsyncClient, token: str, ferramenta: str, **argumentos: Any
) -> dict[str, Any]:
    r = await cliente.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": ferramenta, "arguments": argumentos},
        },
        headers={
            "authorization": f"Bearer {token}",
            "accept": "application/json, text/event-stream",
            "mcp-protocol-version": "2025-06-18",
        },
    )
    assert r.status_code == 200, r.text
    resultado = fontes._resultado(r)
    assert resultado is not None, r.text
    return resultado


async def test_cada_pessoa_chega_na_fonte_com_o_proprio_login() -> None:
    async def destino(req: httpx.Request) -> httpx.Response:
        termo = json.loads(req.content)["params"]["arguments"]["termo"]
        # Quem chegou primeiro responde por último: embaralha as chamadas em voo.
        await asyncio.sleep(0.05 - int(termo) / 1000)
        return _ok({"termo": termo, "visto": req.headers["authorization"]})

    async with _http(_servidor(destino)) as c:
        respostas = await asyncio.gather(
            *[
                _chamar(c, f"token-{i}", "consultar_status_medicamento", termo=str(i))
                for i in range(40)
            ]
        )
    for i, r in enumerate(respostas):
        assert r["structuredContent"] == {"termo": str(i), "visto": f"Bearer token-{i}"}


@pytest.mark.parametrize("sse", [True, False])
async def test_resposta_da_fonte_chega_igual(sse: bool) -> None:
    pedidos: list[dict[str, Any]] = []

    def destino(req: httpx.Request) -> httpx.Response:
        pedidos.append(json.loads(req.content)["params"] | {"url": str(req.url)})
        return _ok({"total": 3}, sse)

    async with _http(_servidor(destino)) as c:
        r = await _chamar(c, "t", "consultar_resolucao_cfm", tema="telemedicina", limite=2)
    assert r["structuredContent"] == {"total": 3}
    assert pedidos == [
        {
            "name": "consultar_resolucao_cfm",
            "arguments": {"tema": "telemedicina", "apenas_vigentes": True, "limite": 2},
            "url": CFM,
        }
    ]


async def test_detalhe_da_norma_segue_para_o_cfm() -> None:
    vistos: list[dict[str, Any]] = []

    def destino(req: httpx.Request) -> httpx.Response:
        vistos.append(json.loads(req.content)["params"]["arguments"])
        return _ok({"total": 1}, False)

    async with _http(_servidor(destino)) as c:
        await _chamar(c, "t", "consultar_resolucao_cfm", tema="x", detalhe="consulta presencial")
    assert vistos[0]["detalhe"] == "consulta presencial"


async def test_sem_plano_recebe_aviso_de_acesso_e_nao_erro() -> None:
    async with _http(_servidor(lambda _r: httpx.Response(403, json={"erro": "x"}))) as c:
        r = await _chamar(c, "t", "buscar_samd_recentes")
    recado = r["structuredContent"]["recado"]
    assert recado["link"] == "https://app.iamed.cc/planos"
    assert "Residente" in recado["texto"] and "Anvisa" in recado["texto"]
    assert "Nada foi consultado" in recado["texto"]
    assert recado["link"] in r["content"][0]["text"], "quem não vê cartão recebe o link no texto"
    assert not r.get("isError")


async def test_protocolo_vai_ao_galeno_e_pede_o_plano_especialista() -> None:
    vistos: list[dict[str, Any]] = []

    def destino(req: httpx.Request) -> httpx.Response:
        vistos.append(json.loads(req.content)["params"] | {"url": str(req.url)})
        return httpx.Response(403, json={"erro": "x"})

    async with _http(_servidor(destino)) as c:
        r = await _chamar(c, "t", "buscar_pcdt", doenca_ou_condicao="asma", detalhe="inclusão")
    assert vistos == [
        {
            "name": "buscar_pcdt",
            "arguments": {"doenca_ou_condicao": "asma", "limite": 10, "detalhe": "inclusão"},
            "url": GALENO,
        }
    ]
    texto = r["structuredContent"]["recado"]["texto"]
    assert "Protocolos do SUS" in texto and "plano Especialista" in texto


def test_instrucoes_so_falam_das_fontes_ligadas() -> None:
    sem = fontes.instrucoes(["Anvisa", "CFM"])
    assert "Anvisa (plano Residente" in sem and "PCDT" not in sem
    assert "só para consulta (plano Especialista" in fontes.instrucoes(["Protocolos do SUS"])


def _cai(_r: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("recusado")


@pytest.mark.parametrize(
    ("destino", "trecho"),
    [
        (_cai, "não respondeu agora"),
        (lambda _r: httpx.Response(401, json={"erro": "x"}), "não respondeu agora"),
        (lambda _r: httpx.Response(503, text="x"), "não respondeu agora"),
        (lambda _r: httpx.Response(200, text="<html>"), "não respondeu agora"),
        (lambda _r: httpx.Response(429, json={"erro": "x"}), "Espere um minuto"),
    ],
)
async def test_falha_da_fonte_vira_recado_sem_derrubar_o_login(
    destino: Destino, trecho: str
) -> None:
    async with _http(_servidor(destino)) as c:
        r = await _chamar(c, "t", "monitorar_novas_resolucoes")
    assert trecho in r["structuredContent"]["recado"]["texto"]
    assert "link" not in r["structuredContent"]["recado"]


async def test_token_nao_entra_em_log_nem_em_resposta(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    for destino in (_cai, lambda _r: httpx.Response(500), lambda _r: _ok({"a": 1})):
        async with _http(_servidor(destino)) as c:
            r = await _chamar(c, "segredo-abc", "consultar_status_medicamento", termo="x")
        assert "segredo-abc" not in json.dumps(r)
    assert "segredo-abc" not in caplog.text


async def test_ferramentas_iguais_as_da_origem_e_cartao_legivel() -> None:
    async with Client(_servidor(lambda _r: _ok({}))) as c:
        ferramentas = {t.name: t for t in (await c.list_tools()).tools}
        assert set(ferramentas) == set(fontes.definicoes())
        for nome, d in fontes.definicoes().items():
            t = ferramentas[nome]
            assert (t.title, t.description) == (d["titulo"], d["descricao"])
            assert t.input_schema["properties"] == d["entrada"]["properties"], nome
            assert t.input_schema.get("required") == d["entrada"].get("required"), nome
            assert t.annotations is not None and t.annotations.read_only_hint is True
            assert t.title and t.annotations.title == t.title
            assert t.meta is not None
            pagina = (await c.read_resource(t.meta["ui"]["resourceUri"])).contents[0]
            assert pagina.mime_type == "text/html;profile=mcp-app"
            assert "if (d.recado)" in pagina.text  # type: ignore[union-attr]


async def test_sem_url_nada_muda() -> None:
    mcp = _servidor(_cai, fonte_anvisa_url="", fonte_cfm_url="", fonte_galeno_url="")
    async with Client(mcp) as c:
        assert (await c.list_tools()).tools == []


@pytest.mark.parametrize(
    ("ambiente", "trecho"),
    [
        ({"FONTE_ANVISA_URL": "https://mcp.exemplo.com/mcp"}, "loopback"),
        ({"FONTE_CFM_URL": "http://127.0.0.1.exemplo.com/mcp"}, "loopback"),
        ({"FONTE_CFM_URL": CFM, "MCP_LOGIN": ""}, "exige MCP_LOGIN"),
        ({"FONTE_GALENO_URL": "https://mcp.exemplo.com/mcp"}, "loopback"),
        ({"FONTE_GALENO_URL": GALENO, "MCP_LOGIN": ""}, "exige MCP_LOGIN"),
    ],
)
def test_token_nao_sai_da_maquina(
    monkeypatch: pytest.MonkeyPatch, ambiente: dict[str, str], trecho: str
) -> None:
    base = {
        "SUPABASE_ANON_KEY": "sb_publishable_teste",
        "MCP_LOGIN": "supabase",
        "MCP_LOGIN_RECURSO": "https://host.exemplo/iamed/mcp",
    }
    for nome, valor in (base | ambiente).items():
        monkeypatch.setenv(nome, valor)
    with pytest.raises(ValueError, match=trecho):
        carregar_config()
