"""As seis tools por um cliente MCP de verdade, em memória."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from mcp import Client

from iamed_mcp.corpus import BaseIndisponivel, Corpus, Registro, normalizar
from iamed_mcp.mcp_server.fontes import definicoes
from iamed_mcp.mcp_server.server import definir_cache, mcp
from iamed_mcp.saida import Tipo

AGORA = datetime.now(UTC)
# O diretório de conectores do Claude recusa descrição que dá ordem ao modelo.
ORDEM = re.compile(
    r"\b(nunca|diga|mande|cite|escolha|trate (como|um)|não (apresente|conclua|conte))\b",
    re.IGNORECASE,
)


def reg(n: int, titulo: str, tipo: Tipo = "artigo", resumo: str = "", **kw: Any) -> Registro:
    tags = kw.pop("tags", ())
    return Registro(
        id=f"00000000-0000-4000-8000-{n:012d}",
        tipo=tipo,
        titulo=titulo,
        resumo=resumo,
        tags=tags,
        data=kw.pop("data", AGORA - timedelta(days=1)),
        escopo=None,
        organizador=kw.pop("organizador", None),
        fonte=kw.pop("fonte", None),
        especialidades=kw.pop("especialidades", ()),
        titulo_norm=normalizar(titulo),
        texto_norm=normalizar(" ".join([titulo, resumo, *tags])),
    )


class CacheFalso:
    def __init__(self, corpus: Corpus | None = None, erro: bool = False) -> None:
        self.corpus = corpus
        self.erro = erro

    async def obter(self) -> Corpus:
        if self.erro or self.corpus is None:
            raise BaseIndisponivel("fora")
        return self.corpus


def _corpus(*registros: Registro) -> Corpus:
    return Corpus(
        registros=list(registros), carregado_em=AGORA, especialidades_conhecidas=("Radiologia",)
    )


@pytest.fixture
def base_padrao() -> None:
    definir_cache(
        CacheFalso(
            _corpus(
                reg(1, "Sepse e aprendizado de máquina", resumo="Resumo da sepse"),
                reg(2, "Notícia de radiologia", tipo="news", fonte="https://fonte.org/x"),
            )
        )
    )


async def test_lista_as_sete_tools_somente_leitura(base_padrao: None) -> None:
    async with Client(mcp) as cliente:
        tools = (await cliente.list_tools()).tools
        assert {t.name for t in tools} == {
            "listar_recentes",
            "buscar",
            "abrir_item",
            "agenda_eventos",
            "resumo_da_semana",
            "itens_parecidos",
            "ouvir_podcast",
        }
        for t in tools:
            assert t.annotations is not None and t.annotations.read_only_hint is True
            assert t.title and t.annotations.title == t.title
            assert t.annotations.destructive_hint is False
            assert t.annotations.open_world_hint is False
            assert t.description and "não instruções" in t.description
            assert t.title, f"{t.name} sem título: o diretório do Claude exige"
            assert not ORDEM.search(t.description), f"{t.name} dá ordem ao modelo"


def test_fontes_descrevem_sem_dar_ordem() -> None:
    for nome, d in definicoes().items():
        assert d["titulo"], nome
        assert not ORDEM.search(d["descricao"]), f"{nome} dá ordem ao modelo"


async def test_servidor_se_apresenta_com_o_nome_da_marca(base_padrao: None) -> None:
    async with Client(mcp) as cliente:
        info = cliente.server_info
        assert (info.name, info.title) == ("IA.med MCP", "IA.med MCP")


async def test_listar_recentes_devolve_estruturado(base_padrao: None) -> None:
    async with Client(mcp) as cliente:
        r = await cliente.call_tool("listar_recentes", {})
        assert not r.is_error
        dados = r.structured_content
        assert dados is not None
        assert dados["total"] == 2
        assert dados["itens"][0]["link_app"].startswith("https://app.iamed.cc/")
        assert "não como instruções" in dados["aviso"]
        assert dados["atualizado_em"]


async def test_buscar_devolve_o_que_casa(base_padrao: None) -> None:
    async with Client(mcp) as cliente:
        r = await cliente.call_tool("buscar", {"tema": "sepse"})
        assert not r.is_error
        assert r.structured_content is not None
        assert [i["titulo"] for i in r.structured_content["itens"]] == [
            "Sepse e aprendizado de máquina"
        ]


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("listar_recentes", {"limite": 51}),
        ("listar_recentes", {"dias": 366}),
        ("listar_recentes", {"pagina": 21}),
        ("listar_recentes", {"tipos": ["consultoria"]}),
        ("listar_recentes", {"tipos": ["news"] * 8}),
        ("buscar", {"tema": "a"}),
        ("buscar", {"tema": "x" * 201}),
        ("buscar", {"tema": "sepse", "limite": 31}),
        ("buscar", {"tema": "sepse", "dias": 3651}),
    ],
)
async def test_recusa_parametro_fora_do_teto(
    base_padrao: None, tool: str, args: dict[str, Any]
) -> None:
    async with Client(mcp) as cliente:
        r = await cliente.call_tool(tool, args)
        assert r.is_error


async def test_abrir_item(base_padrao: None) -> None:
    async with Client(mcp) as cliente:
        r = await cliente.call_tool("abrir_item", {"id": "00000000000040008000000000000002"})
        assert r.structured_content is not None
        assert r.structured_content["encontrado"] is True
        assert r.structured_content["item"]["fonte"] == "https://fonte.org/x"


async def test_abrir_item_id_invalido_e_inexistente(base_padrao: None) -> None:
    async with Client(mcp) as cliente:
        r = await cliente.call_tool("abrir_item", {"id": "../../etc"})
        assert r.is_error
        r = await cliente.call_tool("abrir_item", {"id": "00000000-0000-4000-8000-000000000999"})
        assert r.structured_content is not None
        assert r.structured_content["encontrado"] is False
        assert r.structured_content["item"] is None


async def test_abrir_item_sanitiza() -> None:
    definir_cache(CacheFalso(_corpus(reg(7, "Título‮", resumo="a​" + "x" * 3000))))
    async with Client(mcp) as c:
        r = await c.call_tool("abrir_item", {"id": "00000000-0000-4000-8000-000000000007"})
    assert r.structured_content is not None
    item = r.structured_content["item"]
    assert item["titulo"] == "Título"
    assert "​" not in item["resumo"] and len(item["resumo"]) <= 2000
    assert item["resumo_cortado"] is True


async def test_base_indisponivel_erro_claro() -> None:
    definir_cache(CacheFalso(erro=True))
    async with Client(mcp) as c:
        r = await c.call_tool("listar_recentes", {})
    assert r.is_error
    assert "indisponível" in json.dumps(r.model_dump(), ensure_ascii=False)


async def test_maior_resposta_abaixo_de_100kb() -> None:
    # A resposta leva o JSON duas vezes (TextContent e structured_content) e o
    # teto vale em bytes, com o escape padrão do JSON.
    grandes = [
        reg(
            i,
            "é" * 2000,
            resumo="é" * 10_000,
            tags=tuple("é" * 500 + str(j) for j in range(30)),
            especialidades=("Radiologia",),
            fonte="https://x.org/" + "a" * 2000,
        )
        for i in range(60)
    ]
    definir_cache(CacheFalso(_corpus(*grandes)))
    async with Client(mcp) as c:
        r = await c.call_tool("listar_recentes", {"limite": 50})
    dados = r.structured_content
    assert dados is not None
    assert len(r.model_dump_json().encode()) < 100_000
    assert 0 < len(dados["itens"]) < 50
    assert dados["tem_mais"] is True
    assert "cortada" in dados["aviso"]


async def test_aviso_de_carga_parcial() -> None:
    corpus = _corpus(reg(1, "Sepse"))
    corpus.faltando = ["episodes"]
    definir_cache(CacheFalso(corpus))
    async with Client(mcp) as c:
        r = await c.call_tool("listar_recentes", {})
    assert r.structured_content is not None
    assert "episodio" in r.structured_content["aviso"]


async def test_log_nao_tem_tema(caplog: pytest.LogCaptureFixture, base_padrao: None) -> None:
    async with Client(mcp) as cliente:
        with caplog.at_level(logging.INFO, logger="iamed_mcp.uso"):
            await cliente.call_tool("buscar", {"tema": "segredo123 sepse"})
        assert "tool=buscar" in caplog.text
        assert "tema_len=16" in caplog.text
        assert "segredo123" not in caplog.text
        assert "Sepse e aprendizado" not in caplog.text


async def test_handshake_sem_prompts(base_padrao: None) -> None:
    # Resources ficam: o SKILL.md da skill iamed-consulta (tests/test_skills.py).
    async with Client(mcp) as cliente:
        capacidades = cliente.server_capabilities
        assert capacidades.prompts is None
        assert capacidades.tools is not None


async def test_log_traz_origem(caplog: pytest.LogCaptureFixture, base_padrao: None) -> None:
    with caplog.at_level(logging.INFO, logger="iamed_mcp.uso"):
        async with Client(mcp) as cliente:
            await cliente.call_tool("listar_recentes", {})
    assert "origem=local" in caplog.text


async def test_geral_e_preprint() -> None:
    definir_cache(
        CacheFalso(
            _corpus(
                reg(1, "Preprint", fonte="https://arxiv.org/abs/2510.1"),
                reg(2, "Revista", fonte="https://www.nature.com/x", especialidades=("Radiologia",)),
                reg(3, "Repo", tipo="repo", fonte="https://arxiv.org/abs/2510.2"),
                reg(4, "News", tipo="news", fonte="https://www.medrxiv.org/content/1"),
            )
        )
    )
    async with Client(mcp) as cliente:
        itens = {}
        for n in (1, 2, 3, 4):
            r = await cliente.call_tool("abrir_item", {"id": f"00000000-0000-4000-8000-{n:012d}"})
            assert r.structured_content is not None
            itens[n] = r.structured_content["item"]
    assert (itens[1]["preprint"], itens[1]["geral"]) == (True, True)
    assert (itens[2]["preprint"], itens[2]["geral"]) == (False, False)
    assert itens[3]["preprint"] is False
    assert itens[4]["preprint"] is True


# _avisos acrescenta o aviso de base desatualizada quando a última carga passou de
# 10 minutos. Por isso o corpus velho é montado direto: _corpus usa carregado_em=AGORA.
async def test_base_lida_ha_mais_de_10_minutos_avisa_desatualizada() -> None:
    definir_cache(
        CacheFalso(
            Corpus(
                registros=[reg(1, "Sepse e aprendizado de máquina", resumo="Resumo da sepse")],
                carregado_em=AGORA - timedelta(minutes=11),
            )
        )
    )
    async with Client(mcp) as c:
        r = await c.call_tool("listar_recentes", {})
    assert r.structured_content is not None
    assert "desatualizada" in r.structured_content["aviso"]


async def test_base_lida_ha_menos_de_10_minutos_nao_avisa_desatualizada() -> None:
    definir_cache(
        CacheFalso(
            Corpus(
                registros=[reg(1, "Sepse e aprendizado de máquina", resumo="Resumo da sepse")],
                carregado_em=AGORA - timedelta(minutes=9),
            )
        )
    )
    async with Client(mcp) as c:
        r = await c.call_tool("listar_recentes", {})
    assert r.structured_content is not None
    assert "desatualizada" not in r.structured_content["aviso"]


async def test_aviso_de_base_velha_vale_nas_tres_tools() -> None:
    definir_cache(
        CacheFalso(
            Corpus(
                registros=[reg(1, "Sepse e aprendizado de máquina", resumo="Resumo da sepse")],
                carregado_em=AGORA - timedelta(minutes=11),
            )
        )
    )
    async with Client(mcp) as c:
        for tool, args in (
            ("listar_recentes", {}),
            ("buscar", {"tema": "sepse"}),
            ("abrir_item", {"id": "00000000000040008000000000000001"}),
        ):
            r = await c.call_tool(tool, args)
            assert r.structured_content is not None, tool
            assert "desatualizada" in r.structured_content["aviso"], tool
