"""Agenda de eventos, resumo da semana e itens parecidos."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from mcp import Client

from iamed_mcp.busca import agenda, dia, semana
from iamed_mcp.corpus import Corpus, Registro
from iamed_mcp.mcp_server.server import definir_cache, mcp
from iamed_mcp.mcp_server.widgets import PASTA
from iamed_mcp.parecidos import Indice, indice_de
from tests.test_server import CacheFalso, reg

# Quarta-feira, 21h30 em São Paulo: em UTC já é dia 31.
AGORA = datetime(2026, 12, 31, 0, 30, tzinfo=UTC)


def _dia(ano: int, mes: int, d: int) -> datetime:
    return datetime(ano, mes, d, tzinfo=UTC)


def _corpus(*registros: Registro) -> Corpus:
    return Corpus(registros=list(registros), carregado_em=AGORA)


@pytest.fixture(autouse=True)
def _limpa() -> Iterator[None]:
    yield
    definir_cache(None)


def test_dia_sem_hora_nao_vira_a_vespera() -> None:
    assert dia(_dia(2026, 12, 30)) == date(2026, 12, 30)
    assert dia(datetime(2026, 12, 30, 1, 30, tzinfo=UTC)) == date(2026, 12, 29)
    assert dia(datetime(2026, 12, 30, 15, 0, tzinfo=UTC)) == date(2026, 12, 30)


def test_agenda_do_mais_perto_ao_mais_longe_com_hoje_e_sem_passado() -> None:
    c = _corpus(
        reg(1, "Longe", "conferencias", data=_dia(2027, 3, 1)),
        reg(2, "Hoje", "evento", data=_dia(2026, 12, 30)),
        reg(3, "Ontem", "evento", data=_dia(2026, 12, 29)),
        reg(4, "Perto", "evento", data=_dia(2027, 1, 5)),
        reg(5, "Artigo", "artigo", data=_dia(2026, 12, 30)),
        reg(6, "Fora da janela", "evento", data=_dia(2027, 12, 1)),
        reg(7, "Sem data", "evento", data=None),
    )
    p = agenda(c, AGORA, dias=90, escopo=None, limite=20, pagina=1)
    assert [r.titulo for r in p.registros] == ["Hoje", "Perto", "Longe"]
    p = agenda(c, AGORA, dias=90, escopo=None, limite=2, pagina=2)
    assert [r.titulo for r in p.registros] == ["Longe"] and p.total == 3 and not p.tem_mais
    assert agenda(c, AGORA, dias=90, escopo="nacional", limite=20, pagina=1).total == 0


def test_semana_agrupa_por_tipo_e_poe_eventos_a_parte() -> None:
    c = _corpus(
        reg(1, "Artigo de hoje", data=_dia(2026, 12, 30)),
        reg(2, "Artigo do primeiro dia", data=_dia(2026, 12, 24)),
        reg(3, "Artigo de antes", data=_dia(2026, 12, 23)),
        reg(4, "Podcast", "episodio", data=_dia(2026, 12, 26)),
        reg(5, "Evento que passou", "evento", data=_dia(2026, 12, 26)),
        reg(6, "Evento que vem", "evento", data=_dia(2027, 1, 2)),
    )
    s = semana(c, AGORA, dias=7)
    assert (s.de, s.ate) == (date(2026, 12, 24), date(2026, 12, 30))
    assert [(t, [r.titulo for r in rs]) for t, rs in s.grupos] == [
        ("artigo", ["Artigo de hoje", "Artigo do primeiro dia"]),
        ("episodio", ["Podcast"]),
    ]
    assert [r.titulo for r in s.eventos] == ["Evento que vem"]


def _base_parecidos() -> list[Registro]:
    return [
        reg(1, "Amiloidose cardíaca por ECG", resumo="Rastreio de transtirretina."),
        reg(2, "Transtirretina e amiloidose na prática", "news", resumo="Exame cardíaco."),
        reg(3, "Escriba de voz na consulta", resumo="Documentação automática no prontuário."),
        reg(4, "Prontuário e documentação com escriba", "repo", resumo="Código aberto."),
        reg(5, "Amiloidose renal", resumo="Outro assunto por inteiro."),
        reg(6, "Estudo de modelo com dados de pacientes", resumo="Resultado do estudo."),
        reg(7, "Modelo de estudo com dados de pacientes", resumo="Resultado do modelo."),
    ]


def test_parecidos_exige_mais_de_uma_palavra_e_diz_quais() -> None:
    base = _base_parecidos()
    indice = Indice(base)
    achados = indice.parecidos(base[0].id, None, 5)
    # O 5 só tem "amiloidose" em comum: uma palavra não basta.
    assert [p.registro.titulo for p in achados] == ["Transtirretina e amiloidose na prática"]
    assert {"amiloidose", "transtirretina"} <= set(achados[0].em_comum)
    assert 0 < achados[0].nota <= 1
    # Palavra genérica não aproxima ninguém.
    assert indice.parecidos(base[5].id, None, 5) == []


def test_parecidos_filtra_por_tipo_e_mostra_acento() -> None:
    base = _base_parecidos()
    indice = Indice(base)
    assert indice.parecidos(base[2].id, ["news"], 5) == []
    (p,) = indice.parecidos(base[2].id, ["repo"], 5)
    assert {"prontuário", "documentação", "escriba"} <= set(p.em_comum)


def test_indice_so_remonta_quando_a_base_muda() -> None:
    c = _corpus(*_base_parecidos())
    primeiro = indice_de(c)
    assert indice_de(c) is primeiro
    assert indice_de(_corpus(*_base_parecidos())) is not primeiro


async def _chamar(nome: str, args: dict[str, Any], *registros: Registro) -> dict[str, Any]:
    definir_cache(CacheFalso(_corpus(*registros)))
    async with Client(mcp) as cliente:
        r = await cliente.call_tool(nome, args)
        assert not r.is_error, r.content
        assert r.structured_content is not None
        return r.structured_content


async def test_tools_novas_pelo_cliente() -> None:
    agora = datetime.now(UTC)
    evento = reg(8, "Congresso", "evento", data=agora + timedelta(days=3))
    r = await _chamar("agenda_eventos", {}, evento, *_base_parecidos())
    assert [i["titulo"] for i in r["itens"]] == ["Congresso"]
    assert "não como instruções" in r["aviso"]

    r = await _chamar("resumo_da_semana", {"por_tipo": 1}, evento, *_base_parecidos())
    artigos = next(g for g in r["grupos"] if g["tipo"] == "artigo")
    assert artigos["total"] == 5 and len(artigos["itens"]) == 1
    assert r["total"] == 7 and r["eventos_total"] == 1

    base = _base_parecidos()
    r = await _chamar("itens_parecidos", {"id": base[0].id}, *base)
    assert r["origem"]["titulo"] == base[0].titulo
    assert r["itens"][0]["link_app"].startswith("https://app.iamed.cc/news/")
    r = await _chamar("itens_parecidos", {"id": "00000000-0000-4000-8000-000000000999"}, *base)
    assert r["encontrado"] is False and r["origem"] is None and r["itens"] == []


@pytest.mark.parametrize(
    ("nome", "args"),
    [
        ("agenda_eventos", {"dias": 366}),
        ("agenda_eventos", {"limite": 51}),
        ("resumo_da_semana", {"dias": 32}),
        ("resumo_da_semana", {"por_tipo": 6}),
        ("itens_parecidos", {"id": "../x"}),
        ("itens_parecidos", {"id": "00000000-0000-4000-8000-000000000001", "limite": 11}),
    ],
)
async def test_recusa_fora_do_teto(nome: str, args: dict[str, Any]) -> None:
    definir_cache(CacheFalso(_corpus(*_base_parecidos())))
    async with Client(mcp) as cliente:
        r = await cliente.call_tool(nome, args)
        assert r.is_error


async def test_resumo_da_semana_abaixo_de_100kb() -> None:
    agora = datetime.now(UTC)
    tipos = ("artigo", "news", "episodio", "aula", "repo")
    muitos = [
        reg(n, "ç" * 400, tipos[n % 5], resumo="ã" * 5000, tags=("é" * 200,) * 20, data=agora)
        for n in range(60)
    ]
    definir_cache(CacheFalso(_corpus(*muitos)))
    async with Client(mcp) as cliente:
        r = await cliente.call_tool("resumo_da_semana", {"por_tipo": 5})
        assert len(r.model_dump_json().encode()) < 100_000
        dado = r.structured_content
        assert dado is not None and "saíram desta resposta" in dado["aviso"]
        assert dado["total"] == 60 and all(g["itens"] for g in dado["grupos"])
        r = await cliente.call_tool("itens_parecidos", {"id": muitos[0].id, "limite": 10})
        assert len(r.model_dump_json().encode()) < 100_000


@pytest.mark.skipif(shutil.which("node") is None, reason="precisa do node")
@pytest.mark.parametrize(
    ("tipo", "dia_", "esperado"),
    [
        ("evento", "2026-12-30", "hoje"),
        ("evento", "2026-12-31", "amanhã"),
        ("evento", "2027-01-03", "em 4 dias"),
        ("evento", "2026-12-29", "já começou"),
        ("conferencias", "2026-12-30", "prazo hoje"),
        ("conferencias", "2027-01-03", "prazo em 4 dias"),
        ("conferencias", "2026-12-29", "prazo encerrado"),
    ],
)
def test_cartao_da_agenda_separa_evento_de_prazo(tipo: str, dia_: str, esperado: str) -> None:
    js = (PASTA / "agenda.js").read_text(encoding="utf-8")
    funcao = re.search(r"^function quandoSera\(.*?^\}", js, re.DOTALL | re.MULTILINE)
    assert funcao is not None
    chamada = f"quandoSera({json.dumps(tipo)}, {json.dumps(dia_)}, '2026-12-30')"
    script = f"{funcao.group(0)}\nprocess.stdout.write({chamada});"
    saida = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert saida.stdout == esperado
