"""Podcast do IA.med: só o áudio próprio sai, e os capítulos viram dado."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import timedelta
from typing import Any

import httpx
import pytest
from mcp import Client

from iamed_mcp import onda
from iamed_mcp.corpus import montar_registros
from iamed_mcp.fonte import Carga
from iamed_mcp.mcp_server import server
from iamed_mcp.mcp_server.server import definir_cache, mcp
from iamed_mcp.mcp_server.widgets import PASTA, URI_PODCAST, URI_SEMANA
from iamed_mcp.onda import Onda, Ondas
from iamed_mcp.podcast import AUDIO_ORIGEM, audio_proprio, separar_capitulos
from tests.test_server import AGORA, CacheFalso, _corpus

BALDE = AUDIO_ORIGEM + "/storage/v1/object/public/article-audio/"
ID_ARTIGO = "43a34afb-03ec-81d2-9eeb-eb1833f00b6f"
DESCRICAO = f"""O resumo em áudio da semana.

**Neste episódio**

- 00:30 · [Viés \\[anti-IA\\]](/artigos/{ID_ARTIGO})
- 01:13 · [Fora do app](https://exemplo.org/x)
- 1:02:10 · Sem link

Outros 6 itens estão no app."""


@pytest.mark.parametrize(
    ("url", "sai"),
    [
        (BALDE + "podcast/2026-12-25.mp3", True),
        (BALDE + "podcast/2026-10-16-v5.mp3", True),
        (BALDE + "artigo-lido.mp3", False),
        (BALDE + "podcast/../artigo.mp3", False),
        (BALDE + "podcast/a.mp3?token=x", False),
        (BALDE + "podcast/a.mp3\n", False),
        ("https://iutwiaxeienjhvkvrcul.supabase.co.mal.org/podcast/a.mp3", False),
        ("https://www.buzzsprout.com/1/episodes/2.mp3", False),
        ("", False),
        (None, False),
    ],
)
def test_so_o_audio_do_podcast_proprio(url: str | None, sai: bool) -> None:
    assert audio_proprio(url) == (url if sai else None)


def test_capitulos_saem_da_descricao() -> None:
    resumo, capitulos = separar_capitulos(DESCRICAO)
    assert [(c.inicio, c.titulo) for c in capitulos] == [
        (30, "Viés [anti-IA]"),
        (73, "Fora do app"),
        (3730, "Sem link"),
    ]
    assert capitulos[0].link_app == f"https://app.iamed.cc/artigos/{ID_ARTIGO}"
    assert capitulos[1].link_app is None and capitulos[2].link_app is None
    assert "Neste episódio" not in resumo and "00:30" not in resumo
    assert "Outros 6 itens" in resumo


@pytest.mark.parametrize("descricao", ["Sem lista.", "- 00:30 · Um só", "- 01:00 · B\n- 00:30 · A"])
def test_sem_lista_valida_fica_a_descricao(descricao: str) -> None:
    assert separar_capitulos(descricao) == (descricao, [])


def _linha(n: int, dias: int, audio: str | None) -> dict[str, Any]:
    return {
        "id": f"00000000-0000-4000-8000-{n:012d}",
        "title": f"Episódio {n}",
        "description": DESCRICAO,
        "audio_url": audio,
        "spotify_url": f"https://open.spotify.com/episode/{n}",
        "published_at": (AGORA - timedelta(days=dias)).isoformat(),
    }


@pytest.fixture
def base_podcast(monkeypatch: pytest.MonkeyPatch) -> None:
    ondas = Ondas(prontas={BALDE + "podcast/c.mp3": Onda("0f" * 32, 475)})

    async def sem_rede(url: str) -> bytes:
        raise httpx.ConnectError("sem rede no teste")

    monkeypatch.setattr(onda, "_baixar", sem_rede)
    monkeypatch.setattr(server, "_ondas", ondas)
    linhas = [
        _linha(1, 9, BALDE + "podcast/a.mp3"),
        _linha(2, 1, "https://www.buzzsprout.com/1/episodes/2.mp3"),
        _linha(3, 2, BALDE + "podcast/c.mp3"),
        _linha(4, 3, None),
    ]
    registros = montar_registros(Carga(tabelas={"episodes": linhas}), AGORA)
    definir_cache(CacheFalso(_corpus(*registros)))


async def test_ouvir_podcast_traz_so_os_proprios_do_mais_novo(base_podcast: None) -> None:
    async with Client(mcp) as cliente:
        dados = (await cliente.call_tool("ouvir_podcast", {})).structured_content
        assert dados is not None
        assert [e["titulo"] for e in dados["episodios"]] == ["Episódio 3", "Episódio 1"]
        assert dados["total"] == 2
        assert dados["episodios"][0]["audio"] == BALDE + "podcast/c.mp3"
        assert len(dados["episodios"][0]["capitulos"]) == 3
        # A onda que não veio não derruba o episódio.
        assert [(e["onda"], e["duracao"]) for e in dados["episodios"]] == [
            ("0f" * 32, 475),
            (None, None),
        ]
        um = (await cliente.call_tool("ouvir_podcast", {"limite": 1})).structured_content
        assert um is not None and len(um["episodios"]) == 1 and um["total"] == 2
        assert (await cliente.call_tool("ouvir_podcast", {"limite": 11})).is_error


async def test_audio_de_fora_nao_sai_por_nenhuma_tool(base_podcast: None) -> None:
    async with Client(mcp) as cliente:
        for tool, args in (("listar_recentes", {}), ("buscar", {"tema": "episódio"})):
            assert "buzzsprout" not in str((await cliente.call_tool(tool, args)).content)


async def test_cartao_declara_so_a_origem_do_audio(base_podcast: None) -> None:
    esperado = {"ui": {"csp": {"resourceDomains": [AUDIO_ORIGEM]}}}
    async with Client(mcp) as cliente:
        for uri in (URI_PODCAST, URI_SEMANA):
            assert (await cliente.read_resource(uri)).contents[0].meta == esperado


async def test_semana_leva_so_o_audio_proprio(base_podcast: None) -> None:
    async with Client(mcp) as cliente:
        r = await cliente.call_tool("resumo_da_semana", {"dias": 31, "por_tipo": 5})
        dados = r.structured_content
        assert dados is not None
        assert dados["audios"] == {
            f"00000000-0000-4000-8000-{1:012d}": BALDE + "podcast/a.mp3",
            f"00000000-0000-4000-8000-{3:012d}": BALDE + "podcast/c.mp3",
        }
        assert "buzzsprout" not in str(r.content)
        # Fora do que foi mostrado, o áudio não vai.
        um = (
            await cliente.call_tool("resumo_da_semana", {"dias": 31, "por_tipo": 1})
        ).structured_content
        assert um is not None and um["audios"] == {}


@pytest.mark.skipif(shutil.which("node") is None, reason="precisa do node")
def test_relogio_e_capitulo_atual() -> None:
    fonte = (PASTA / "podcast.js").read_text(encoding="utf-8")
    funcoes = fonte[fonte.index("function relogio") : fonte.index("/* O play()")]
    js = funcoes + (
        "var c = [{ inicio: 30 }, { inicio: 73 }];"
        "console.log(JSON.stringify([[30, 73, 3730].map(relogio),"
        "[0, 30, 72, 99].map(function (s) { return capituloEm(c, s); })]));"
    )
    saida = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
    assert json.loads(saida) == [["00:30", "01:13", "1:02:10"], [-1, 0, 0, 1]]
