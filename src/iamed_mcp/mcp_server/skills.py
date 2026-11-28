"""Skills servidas pelo MCP (extensão io.modelcontextprotocol/skills, SEP-2640).

Cada pasta em ``iamed_mcp/skills/`` com um ``SKILL.md`` vira uma skill. O
cliente descobre as skills por ``skills/list`` e ``skills/get`` e lê o arquivo
por ``resources/read`` em ``skill://<nome>/SKILL.md``. A skill ensina o modelo a
usar as três tools e a citar o que elas devolvem; não muda nada nas tools.

Só SKILL.md, sem arquivos de apoio, e sem leitura de diretório
(``directoryRead`` fica desligado). O conteúdo é lido uma vez, na importação, e
o digest sai dos mesmos bytes que o ``resources/read`` entrega.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp.server.context import ServerRequestContext
from mcp.server.extension import Extension, MethodBinding, ResourceBinding
from mcp.server.mcpserver.resources import TextResource
from mcp.shared.exceptions import MCPError
from mcp_types import INVALID_PARAMS, PaginatedRequestParams, RequestParams

IDENTIFICADOR = "io.modelcontextprotocol/skills"
PASTA = Path(__file__).parent.parent / "skills"
# Cinco minutos de cache no cliente: a skill muda pouco e o deploy reinicia o servidor.
TTL_MS = 300_000

_NOME_VALIDO = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


@dataclass(frozen=True)
class Skill:
    nome: str
    uri: str
    texto: str
    frontmatter: dict[str, Any]
    digest: str
    tamanho: int

    def entrada(self) -> dict[str, Any]:
        """Entrada de skills/list e skills/get."""
        return {
            "uri": self.uri,
            "frontmatter": self.frontmatter,
            "resources": [{"uri": self.uri, "digest": self.digest, "size": self.tamanho}],
        }


def ler_frontmatter(texto: str) -> dict[str, Any]:
    """Lê o frontmatter YAML do SKILL.md.

    Cobre só o que as skills daqui usam: ``chave: valor`` no topo e um nível de
    mapa aninhado (``metadata``). Aspas em volta do valor saem. Qualquer coisa
    fora disso levanta ValueError, para o erro aparecer no teste e não no cliente.
    """
    linhas = texto.split("\n")
    if not linhas or linhas[0].strip() != "---":
        raise ValueError("SKILL.md sem frontmatter")
    try:
        fim = linhas.index("---", 1)
    except ValueError as erro:
        raise ValueError("frontmatter sem fechamento") from erro

    dados: dict[str, Any] = {}
    mapa_atual: dict[str, str] | None = None
    for linha in linhas[1:fim]:
        if not linha.strip():
            continue
        aninhada = linha.startswith("  ")
        chave, sep, valor = linha.strip().partition(":")
        if not sep or not chave:
            raise ValueError(f"linha de frontmatter não entendida: {linha!r}")
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        if aninhada:
            if mapa_atual is None:
                raise ValueError(f"linha aninhada fora de um mapa: {linha!r}")
            mapa_atual[chave] = valor
        elif valor:
            dados[chave] = valor
            mapa_atual = None
        else:
            mapa_atual = {}
            dados[chave] = mapa_atual
    return dados


def carregar(pasta: Path = PASTA) -> list[Skill]:
    """Lê as skills da pasta e confere nome e descrição (regras da agentskills.io)."""
    skills: list[Skill] = []
    for arquivo in sorted(pasta.glob("*/SKILL.md")):
        bruto = arquivo.read_bytes()
        texto = bruto.decode("utf-8")
        frontmatter = ler_frontmatter(texto)
        nome = frontmatter.get("name", "")
        descricao = frontmatter.get("description", "")
        pasta_nome = arquivo.parent.name
        if nome != pasta_nome:
            raise ValueError(f"name {nome!r} diferente da pasta {pasta_nome!r}")
        if not (1 <= len(nome) <= 64 and _NOME_VALIDO.match(nome)):
            raise ValueError(f"name inválido: {nome!r}")
        if not (1 <= len(descricao) <= 1024):
            raise ValueError(f"description de {nome} fora de 1 a 1024 caracteres")
        skills.append(
            Skill(
                nome=nome,
                uri=f"skill://{nome}/SKILL.md",
                texto=texto,
                frontmatter=frontmatter,
                digest="sha256:" + hashlib.sha256(bruto).hexdigest(),
                tamanho=len(bruto),
            )
        )
    return skills


class SkillsGetParams(RequestParams):
    uri: str


class ExtensaoSkills(Extension):
    """Anuncia a extensão e serve skills/list, skills/get e os SKILL.md."""

    identifier = IDENTIFICADOR

    def __init__(self, skills: Sequence[Skill]) -> None:
        self._skills = {s.uri: s for s in skills}

    def settings(self) -> dict[str, Any]:
        # Sem directoryRead: cada skill tem um arquivo só.
        return {}

    def resources(self) -> Sequence[ResourceBinding]:
        return [
            ResourceBinding(
                TextResource(
                    uri=s.uri,
                    name=s.nome,
                    description=s.frontmatter["description"],
                    mime_type="text/markdown",
                    text=s.texto,
                )
            )
            for s in self._skills.values()
        ]

    def methods(self) -> Sequence[MethodBinding]:
        return [
            MethodBinding("skills/list", PaginatedRequestParams, self._listar),
            MethodBinding("skills/get", SkillsGetParams, self._obter),
        ]

    async def _listar(
        self, ctx: ServerRequestContext[Any, Any], params: PaginatedRequestParams
    ) -> dict[str, Any]:
        # Poucas skills: uma página só, sem nextCursor.
        return {
            "resultType": "complete",
            "skills": [s.entrada() for s in self._skills.values()],
            "ttlMs": TTL_MS,
            "cacheScope": "public",
        }

    async def _obter(
        self, ctx: ServerRequestContext[Any, Any], params: SkillsGetParams
    ) -> dict[str, Any]:
        skill = self._skills.get(params.uri)
        if skill is None:
            raise MCPError(INVALID_PARAMS, f"skill desconhecida: {params.uri}")
        return {
            "resultType": "complete",
            "skill": skill.entrada(),
            "ttlMs": TTL_MS,
            "cacheScope": "public",
        }
