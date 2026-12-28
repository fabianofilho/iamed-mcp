"""O caminho real do modo conector: main() com as fontes ligadas, do initialize ao cartão.

Roda em processo à parte porque `mcp` é um só por processo, e ligar as fontes nele mudaria
os outros testes.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

ROTEIRO = """
import asyncio, json
import httpx, uvicorn
from iamed_mcp.mcp_server import fontes, server

apps = []
uvicorn.run = lambda app, **_: apps.append(app)
# O login tem testes próprios (test_login.py); aqui interessa o que está atrás dele.
server.LoginSupabase = lambda **_: type("SemLogin", (), {"proteger": lambda self, app: app})()
server.main()

async def main():
    cab = {"accept": "application/json, text/event-stream", "mcp-protocol-version": "2025-06-18"}
    base = "http://127.0.0.1:8107"
    transporte = httpx.ASGITransport(app=apps[0])
    async with server.mcp.session_manager.run(), httpx.AsyncClient(
        transport=transporte, base_url=base, headers=cab
    ) as c:
        async def pedir(metodo, **params):
            corpo = {"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params}
            r = await c.post("/mcp", json=corpo)
            assert r.status_code == 200, (metodo, r.status_code, r.text[:200])
            return fontes._resultado(r)
        ini = await pedir("initialize", protocolVersion="2025-06-18", capabilities={},
                          clientInfo={"name": "teste", "version": "1"})
        ferramentas = (await pedir("tools/list"))["tools"]
        cartoes = {}
        for t in ferramentas:
            uri = (t.get("_meta") or {}).get("ui", {}).get("resourceUri")
            if uri:
                lido = (await pedir("resources/read", uri=uri))["contents"][0]
                cartoes[t["name"]] = [uri, lido["mimeType"], len(lido["text"])]
        print(json.dumps({"instrucoes": ini.get("instructions"), "capacidades": ini["capabilities"],
                          "ferramentas": [t["name"] for t in ferramentas], "cartoes": cartoes}))
asyncio.run(main())
"""


def _subir(**extra: str) -> dict[str, object]:
    ambiente = os.environ | {
        "TRANSPORTE": "streamable-http",
        "SUPABASE_ANON_KEY": "sb_publishable_teste",
        "MCP_LOGIN": "supabase",
        "MCP_LOGIN_RECURSO": "https://host.exemplo/iamed/mcp",
        "FONTE_ANVISA_URL": "",
        "FONTE_CFM_URL": "",
        "FONTE_GALENO_URL": "",
    }
    saida = subprocess.run(
        [sys.executable, "-c", ROTEIRO],
        env=ambiente | extra,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert saida.returncode == 0, saida.stderr[-2000:]
    dados: dict[str, object] = json.loads(saida.stdout.strip().splitlines()[-1])
    return dados


FONTES = {
    "consultar_status_medicamento",
    "buscar_samd_recentes",
    "consultar_resolucao_cfm",
    "monitorar_novas_resolucoes",
    "buscar_pcdt",
}


def test_com_as_fontes_o_conector_anuncia_tudo_e_entrega_os_cartoes() -> None:
    dados = _subir(
        FONTE_ANVISA_URL="http://127.0.0.1:8101/mcp",
        FONTE_CFM_URL="http://127.0.0.1:8102/mcp",
        FONTE_GALENO_URL="http://127.0.0.1:8104/mcp",
    )
    ferramentas, cartoes = dados["ferramentas"], dados["cartoes"]
    assert isinstance(ferramentas, list) and isinstance(cartoes, dict)
    assert set(ferramentas) >= FONTES | {"buscar", "listar_recentes"}
    assert "Anvisa" in str(dados["instrucoes"]) and "aviso de acesso" in str(dados["instrucoes"])
    assert "resources" in dados["capacidades"]  # type: ignore[operator]
    for nome in FONTES:
        uri, mime, tamanho = cartoes[nome]
        assert uri.startswith("ui://iamed/")
        assert mime == "text/html;profile=mcp-app"
        assert tamanho > 40_000


def test_sem_as_fontes_o_conector_continua_o_mesmo() -> None:
    dados = _subir()
    ferramentas = dados["ferramentas"]
    assert isinstance(ferramentas, list) and not FONTES & set(ferramentas)
    assert "Anvisa" not in str(dados["instrucoes"])
