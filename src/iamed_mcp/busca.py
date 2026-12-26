"""Filtros, listagem e busca sobre o corpus em memória (puro, sem rede).

A busca compara sem acento dos dois lados, o que o ILIKE do Postgres não faz,
e segue o ranqueamento do chat do Hub do app: termo no título vale 3, no resumo
ou nas tags vale 1, mais um bônus de recência.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from datetime import time as hora
from zoneinfo import ZoneInfo

from iamed_mcp.corpus import Corpus, Registro, normalizar
from iamed_mcp.saida import Tipo
from iamed_mcp.sinonimos import GRUPOS

POUCOS_CLASSIFICADOS = 5
RECENCIA_DIAS = 90
RECENCIA_PESO = 2.0
FUSO = ZoneInfo("America/Sao_Paulo")
TIPOS_DE_EVENTO: tuple[Tipo, ...] = ("evento", "conferencias")
# Ordem do resumo da semana; eventos ficam à parte, porque a data deles é a do evento.
TIPOS_DA_SEMANA: tuple[Tipo, ...] = ("artigo", "news", "episodio", "aula", "repo")

PALAVRAS_VAZIAS: frozenset[str] = frozenset(
    "a o as os um uma uns umas de do da dos das em no na nos nas por pelo pela pelos pelas "
    "para pra com sem sobre entre e ou que qual quais como quando onde ao aos se sua seu suas "
    "seus mais menos muito novo nova novos novas ultimo ultima ultimos ultimas recente recentes "
    "recentemente saiu sairam tem ha the of and in on for to with".split()
)
# A base inteira é IA na medicina: estes termos casariam com tudo.
PALAVRAS_DO_DOMINIO: frozenset[str] = frozenset(
    "ia ai saude medicina medico medica medicos medicas clinica clinico clinicas clinicos "
    "inteligencia artificial health medicine medical".split()
)


@dataclass
class Pagina:
    """Uma página de resultados e os avisos para quem pediu."""

    registros: list[Registro]
    total: int
    pagina: int
    tem_mais: bool
    avisos: list[str] = field(default_factory=list)


def termos(tema: str) -> list[str]:
    """Termos úteis do tema: sem palavra vazia ou do domínio, sem o "s" final."""
    saida: list[str] = []
    for palavra in re.findall(r"[a-z0-9]+", normalizar(tema)):
        if palavra in PALAVRAS_VAZIAS or palavra in PALAVRAS_DO_DOMINIO:
            continue
        if len(palavra) > 3 and palavra.endswith("s"):
            palavra = palavra[:-1]
        if palavra not in saida:
            saida.append(palavra)
    return saida


def _padrao(termo: str) -> re.Pattern[str]:
    if len(termo) <= 3:
        return re.compile(rf"\b{re.escape(termo)}s?\b")
    return re.compile(rf"\b{re.escape(termo)}")


# Entre duas palavras de uma expressão: qualquer coisa que não seja letra nem número,
# então "raio x" casa com "raio-x".
_ENTRE_PALAVRAS = r"[^a-z0-9]+"


def _palavras_inteiras(expressao: str) -> str:
    """Cada palavra da expressão inteira, com "s" opcional no fim."""
    return _ENTRE_PALAVRAS.join(rf"\b{re.escape(p)}s?\b" for p in expressao.split())


def _padrao_do_grupo(grupo: tuple[str, ...]) -> re.Pattern[str]:
    """Casa com qualquer expressão do grupo: de uma palavra pela regra de `_padrao`, de mais
    de uma pela de `_palavras_inteiras`.
    """
    partes = [_padrao(e).pattern if " " not in e else _palavras_inteiras(e) for e in grupo]
    return re.compile("|".join(f"(?:{parte})" for parte in partes))


# Montados uma vez, na carga do módulo: o padrão que casa cada grupo na base e o que acha
# cada expressão dele no tema.
_PADROES_DE_GRUPO: tuple[re.Pattern[str], ...] = tuple(_padrao_do_grupo(g) for g in GRUPOS)
_DETECTORES: tuple[tuple[re.Pattern[str], int], ...] = tuple(
    (re.compile(_palavras_inteiras(e)), i) for i, g in enumerate(GRUPOS) for e in g
)


def criterios(tema: str) -> list[re.Pattern[str]]:
    """Um padrão por grupo de termos equivalentes citado no tema, mais um por palavra que sobrou.

    No tema, a expressão do grupo vale como palavras inteiras, com "s" opcional. Onde uma
    expressão se atravessa com outra, fica a mais longa ("ensaio clinico randomizado" é o
    grupo do ensaio randomizado, e não o do ensaio clinico), e cada grupo entra uma vez só.
    """
    texto = normalizar(tema)
    # Começo, fim e grupo de cada expressão de grupo que aparece no tema.
    achados: list[tuple[int, int, int]] = []
    for detector, grupo in _DETECTORES:
        achados.extend((m.start(), m.end(), grupo) for m in detector.finditer(texto))
    achados.sort(key=lambda a: (a[0] - a[1], a[0]))  # a mais longa primeiro
    grupos: list[int] = []
    cobertos: list[tuple[int, int]] = []
    for inicio, fim, grupo in achados:
        if any(inicio < f and c < fim for c, f in cobertos):
            continue
        cobertos.append((inicio, fim))
        if grupo not in grupos:
            grupos.append(grupo)
    # Tira do tema as expressões aceitas, do fim para o começo, para sobrarem só as palavras.
    for inicio, fim in sorted(cobertos, reverse=True):
        texto = texto[:inicio] + " " + texto[fim:]
    return [_PADROES_DE_GRUPO[g] for g in grupos] + [_padrao(t) for t in termos(texto)]


def _filtrar_especialidade(
    corpus: Corpus, registros: list[Registro], especialidade: str | None, avisos: list[str]
) -> list[Registro] | None:
    """Filtra por especialidade (nota do Jev). None quando a especialidade não existe."""
    if not especialidade:
        return registros
    alvo = normalizar(especialidade)
    nome = next((e for e in corpus.especialidades_conhecidas if normalizar(e) == alvo), None)
    if nome is None:
        conhecidas = ", ".join(corpus.especialidades_conhecidas) or "nenhuma"
        avisos.append(
            f"Especialidade '{especialidade[:60]}' não reconhecida. "
            f"Especialidades com itens classificados: {conhecidas}."
        )
        return None
    return [r for r in registros if nome in r.especialidades]


def _paginar(registros: list[Registro], limite: int, pagina: int, avisos: list[str]) -> Pagina:
    inicio = (pagina - 1) * limite
    return Pagina(
        registros=registros[inicio : inicio + limite],
        total=len(registros),
        pagina=pagina,
        tem_mais=inicio + limite < len(registros),
        avisos=avisos,
    )


def _aviso_poucos(especialidade: str | None, total: int, avisos: list[str]) -> None:
    if especialidade and total < POUCOS_CLASSIFICADOS:
        avisos.append(
            "Poucos itens da base estão classificados por especialidade. "
            "Para achar mais, use buscar com o tema (por exemplo, o nome da especialidade)."
        )


def _por_tipo(registros: list[Registro], tipos: list[Tipo] | None) -> list[Registro]:
    return [r for r in registros if not tipos or r.tipo in tipos]


def listar(
    corpus: Corpus,
    agora: datetime,
    *,
    tipos: list[Tipo] | None,
    dias: int,
    especialidade: str | None,
    escopo: str | None,
    limite: int,
    pagina: int,
) -> Pagina:
    """O que saiu na janela de `dias`, do mais novo para o mais antigo.

    Eventos e conferências entram também até `dias` à frente; os próximos vêm
    primeiro, do mais perto para o mais longe.
    """
    avisos: list[str] = []
    inicio, fim = agora - timedelta(days=dias), agora + timedelta(days=dias)
    candidatos: list[Registro] = []
    for r in _por_tipo(corpus.registros, tipos):
        if r.data is None or r.data < inicio:
            continue
        evento = r.tipo in ("evento", "conferencias")
        if r.data > (fim if evento else agora):
            continue
        if escopo and r.escopo != normalizar(escopo):
            continue
        candidatos.append(r)
    filtrados = _filtrar_especialidade(corpus, candidatos, especialidade, avisos)
    if filtrados is None:
        return _paginar([], limite, pagina, avisos)

    def chave(r: Registro) -> tuple[int, float]:
        assert r.data is not None
        if r.data > agora:
            return (0, (r.data - agora).total_seconds())
        return (1, (agora - r.data).total_seconds())

    filtrados.sort(key=chave)
    _aviso_poucos(especialidade, len(filtrados), avisos)
    return _paginar(filtrados, limite, pagina, avisos)


def dia(data: datetime) -> date:
    """O dia do item no calendário de São Paulo.

    Data sem hora chega como meia-noite UTC e já é o dia: convertida para o fuso de São
    Paulo, viraria a véspera.
    """
    em_utc = data.astimezone(UTC)
    return em_utc.date() if em_utc.time() == hora(0) else data.astimezone(FUSO).date()


def agenda(
    corpus: Corpus,
    agora: datetime,
    *,
    dias: int,
    escopo: str | None,
    limite: int,
    pagina: int,
) -> Pagina:
    """Eventos e prazos de conferência de hoje até `dias` à frente, do mais perto ao mais longe."""
    hoje = agora.astimezone(FUSO).date()
    fim = hoje + timedelta(days=dias)
    achados: list[tuple[date, str, Registro]] = []
    for r in _por_tipo(corpus.registros, list(TIPOS_DE_EVENTO)):
        if r.data is None or (escopo and r.escopo != normalizar(escopo)):
            continue
        if hoje <= dia(r.data) <= fim:
            achados.append((dia(r.data), r.titulo_norm, r))
    achados.sort(key=lambda t: (t[0], t[1]))
    return _paginar([r for _, _, r in achados], limite, pagina, [])


@dataclass
class Semana:
    """O que saiu em cada tipo no período e os eventos dos próximos dias."""

    de: date
    ate: date
    grupos: list[tuple[Tipo, list[Registro]]]
    eventos: list[Registro]


def semana(corpus: Corpus, agora: datetime, *, dias: int) -> Semana:
    """Itens com data nos últimos `dias` (hoje incluído), por tipo, do mais novo para trás."""
    ate = agora.astimezone(FUSO).date()
    de = ate - timedelta(days=dias - 1)
    por_tipo: dict[Tipo, list[tuple[datetime, Registro]]] = {t: [] for t in TIPOS_DA_SEMANA}
    for r in corpus.registros:
        if r.tipo in por_tipo and r.data is not None and de <= dia(r.data) <= ate:
            por_tipo[r.tipo].append((r.data, r))
    grupos: list[tuple[Tipo, list[Registro]]] = []
    for tipo, achados in por_tipo.items():
        achados.sort(key=lambda t: t[0], reverse=True)
        if achados:
            grupos.append((tipo, [r for _, r in achados]))
    proximos = agenda(corpus, agora, dias=dias, escopo=None, limite=1000, pagina=1).registros
    return Semana(de=de, ate=ate, grupos=grupos, eventos=proximos)


def buscar(
    corpus: Corpus,
    agora: datetime,
    *,
    tema: str,
    tipos: list[Tipo] | None,
    especialidade: str | None,
    dias: int | None,
    limite: int,
    pagina: int,
) -> Pagina:
    """Itens que casam com o tema, do mais relevante para o menos."""
    avisos: list[str] = []
    padroes = criterios(tema)
    if not padroes:
        avisos.append(
            "O tema não tem palavras para buscar (só palavras genéricas como 'IA' ou "
            "'medicina'). Use um assunto mais específico ou listar_recentes."
        )
        return _paginar([], limite, pagina, avisos)

    candidatos = _por_tipo(corpus.registros, tipos)
    if dias is not None:
        inicio = agora - timedelta(days=dias)
        candidatos = [r for r in candidatos if r.data is not None and r.data >= inicio]
    filtrados = _filtrar_especialidade(corpus, candidatos, especialidade, avisos)
    if filtrados is None:
        return _paginar([], limite, pagina, avisos)

    pontuados: list[tuple[float, float, Registro]] = []
    for r in filtrados:
        pontos = 0.0
        for padrao in padroes:
            if padrao.search(r.titulo_norm):
                pontos += 3
            elif padrao.search(r.texto_norm):
                pontos += 1
        if pontos == 0:
            continue
        idade = (agora - r.data).total_seconds() / 86400 if r.data else float("inf")
        pontos += RECENCIA_PESO * max(0.0, 1 - max(idade, 0) / RECENCIA_DIAS)
        pontuados.append((pontos, r.data.timestamp() if r.data else 0.0, r))
    pontuados.sort(key=lambda t: (t[0], t[1]), reverse=True)
    resultado = [r for _, _, r in pontuados]
    _aviso_poucos(especialidade, len(resultado), avisos)
    return _paginar(resultado, limite, pagina, avisos)
