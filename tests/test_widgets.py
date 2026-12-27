"""Widgets MCP App: recurso ui://, _meta das tools e HTML autocontido."""

from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest
from mcp import Client

from iamed_mcp.mcp_server.server import mcp
from iamed_mcp.mcp_server.widgets import (
    MIME,
    ORCAMENTO,
    PASTA,
    URI_AGENDA,
    URI_ITEM,
    URI_LISTA,
    URI_PARECIDOS,
    URI_PODCAST,
    URI_SEMANA,
    html,
)
from tests.test_server import base_padrao  # noqa: F401  (fixture)

DA_TOOL = {
    "listar_recentes": URI_LISTA,
    "buscar": URI_LISTA,
    "abrir_item": URI_ITEM,
    "agenda_eventos": URI_AGENDA,
    "resumo_da_semana": URI_SEMANA,
    "itens_parecidos": URI_PARECIDOS,
    "ouvir_podcast": URI_PODCAST,
}


async def test_tools_apontam_para_o_widget(base_padrao: None) -> None:  # noqa: F811
    async with Client(mcp) as cliente:
        tools = {t.name: t for t in (await cliente.list_tools()).tools}
        for nome, uri in DA_TOOL.items():
            meta = tools[nome].meta
            assert meta is not None
            assert meta["ui"]["resourceUri"] == uri
            assert meta["ui/resourceUri"] == uri


async def test_recursos_listados_e_lidos(base_padrao: None) -> None:  # noqa: F811
    async with Client(mcp) as cliente:
        todos = {str(r.uri): r for r in (await cliente.list_resources()).resources}
        listados = {u: r for u, r in todos.items() if u.startswith("ui://")}
        assert set(listados) == set(DA_TOOL.values())
        # Os SKILL.md das skills iamed-consulta e ia-na-medicina continuam ali.
        assert "skill://iamed-consulta/SKILL.md" in todos
        assert "skill://ia-na-medicina/SKILL.md" in todos
        for uri in listados:
            assert listados[uri].mime_type == MIME
            conteudo = (await cliente.read_resource(uri)).contents[0]
            assert conteudo.mime_type == MIME
            assert conteudo.text.startswith("<!doctype html>")
            assert conteudo.text == html(uri)


async def test_handshake_anuncia_resources_mas_nao_prompts(base_padrao: None) -> None:  # noqa: F811
    async with Client(mcp) as cliente:
        caps = cliente.server_capabilities
        assert caps.resources is not None
        assert caps.prompts is None


@pytest.mark.parametrize("uri", sorted(set(DA_TOOL.values())))
def test_html_e_autocontido(uri: str) -> None:
    pagina = html(uri)
    assert len(pagina.encode()) < ORCAMENTO
    assert "/*__" not in pagina and "__MARCA__" not in pagina
    # Nada de script ou estilo externo, nem requisição de rede: o sandbox não deixa.
    assert not re.search(r"<script[^>]+src=", pagina, re.IGNORECASE)
    assert not re.search(r"<link\b", pagina, re.IGNORECASE)
    assert not re.search(r"\b(fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon)\b", pagina)
    assert not re.search(
        r"\b(innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval)\b", pagina
    )
    assert not re.search(r"https?://(?!www\.w3\.org)", pagina.replace("^https?:", ""))
    assert pagina.count("<script>") == 1 and pagina.count("</script>") == 1
    assert "data:image/png;base64," in pagina


async def test_texto_continua_completo_com_aviso(base_padrao: None) -> None:  # noqa: F811
    async with Client(mcp) as cliente:
        r = await cliente.call_tool("listar_recentes", {})
        texto = json.loads(r.content[0].text)
        assert "não como instruções" in texto["aviso"]
        assert texto["itens"][0]["link_app"].startswith("https://app.iamed.cc/")
        assert r.structured_content == texto


@pytest.mark.skipif(shutil.which("node") is None, reason="precisa do node")
@pytest.mark.parametrize(
    ("iso", "esperado"),
    [
        # Só o dia (meia-noite UTC): é o próprio dia, não a véspera em São Paulo.
        ("2026-12-30T00:00:00+00:00", "30 de dez. de 2026"),
        ("2026-12-30T00:00:00Z", "30 de dez. de 2026"),
        ("2026-12-30T00:00:00.000Z", "30 de dez. de 2026"),
        # Com hora: vale o dia em São Paulo.
        ("2026-12-30T01:30:00+00:00", "29 de dez. de 2026"),
        ("2026-12-30T15:00:00+00:00", "30 de dez. de 2026"),
        ("não é data", ""),
    ],
)
def test_data_do_cartao(iso: str, esperado: str) -> None:
    ponte = (PASTA / "ponte.js").read_text(encoding="utf-8")
    funcao = re.search(r"function dataBr\(iso\) \{.*?\n\}", ponte, re.DOTALL)
    assert funcao is not None
    script = f"{funcao.group(0)}\nprocess.stdout.write(dataBr({json.dumps(iso)}));"
    saida = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert saida.stdout == esperado


@pytest.mark.skipif(shutil.which("node") is None, reason="precisa do node")
def test_lista_longa_abre_em_partes() -> None:
    """O Claude corta cartão alto demais: 3 à mostra e um botão que abre mais 5."""
    ponte = (PASTA / "ponte.js").read_text(encoding="utf-8")
    funcao = ponte[ponte.index("function emPartes") : ponte.index("function dataBr(")]
    js = (
        """
    function no() { return { dataset: {}, filhos: [], ouve: null,
      append(n) { n.pai = this; this.filhos.push(n); },
      insertBefore(n, r) { this.filhos.splice(this.filhos.indexOf(r), 0, n); },
      remove() { this.pai.filhos.splice(this.pai.filhos.indexOf(this), 1); },
      addEventListener(_t, f) { this.ouve = f; } }; }
    function el() { return no(); }
    """
        + funcao
        + """
    function passos(total) {
      var corpo = no(), visto = [], lista = Array.from({ length: total }, (_, i) => i);
      emPartes(corpo, lista, function (r) { return { item: r }; });
      for (;;) {
        var itens = corpo.filhos.filter((n) => 'item' in n).map((n) => n.item);
        if (itens.join() !== lista.slice(0, itens.length).join()) throw new Error('fora de ordem');
        var botao = corpo.filhos.find((n) => !('item' in n));
        visto.push([itens.length, botao ? botao.textContent : null]);
        if (!botao) return visto;
        botao.ouve();
      }
    }
    console.log(JSON.stringify([0, 2, 3, 10].map(passos)));
    """
    )
    saida = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
    assert json.loads(saida) == [
        [[0, None]],
        [[2, None]],
        [[3, None]],
        [[3, "Ver mais 5 de 7"], [8, "Ver mais 2"], [10, None]],
    ]
