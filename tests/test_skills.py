"""Skill iamed-consulta servida pela extensão io.modelcontextprotocol/skills."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest
from mcp import Client
from mcp.shared.exceptions import MCPError
from mcp_types import PaginatedRequestParams, Request, RequestParams
from pydantic import TypeAdapter

from iamed_mcp.mcp_server.server import mcp
from iamed_mcp.mcp_server.skills import (
    IDENTIFICADOR,
    SkillsGetParams,
    carregar,
    ler_frontmatter,
)

URI = "skill://iamed-consulta/SKILL.md"
_DICT: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])


async def _pedir(cliente: Client, metodo: str, params: RequestParams) -> dict[str, Any]:
    pedido: Request[Any, Any] = Request(method=metodo, params=params)
    return await cliente.session.send_request(pedido, _DICT)


def test_skill_carrega_com_nome_e_descricao_validos() -> None:
    skills = carregar()
    assert [s.nome for s in skills] == ["ia-na-medicina", "iamed-consulta"]
    skill = next(s for s in skills if s.nome == "iamed-consulta")
    assert skill.uri == URI
    assert skill.frontmatter["metadata"] == {"version": "1.2.0"}
    assert "buscar" in skill.texto and "link_app" in skill.texto
    # Texto do IA.med: sem travessão nem aspas curvas.
    assert not any(c in skill.texto for c in "—–“”‘’")


def test_skill_ia_na_medicina_e_complementar_a_de_consulta() -> None:
    skill = next(s for s in carregar() if s.nome == "ia-na-medicina")
    assert skill.uri == "skill://ia-na-medicina/SKILL.md"
    assert skill.frontmatter["metadata"] == {"version": "1.0.0"}
    # As duas skills se apontam: esta julga e cura, a outra consulta e cita.
    assert "iamed-consulta" in skill.texto
    assert "iamed-consulta" in skill.frontmatter["description"]
    # Só usa tools que existem.
    for tool in ("buscar", "listar_recentes", "abrir_item", "itens_parecidos"):
        assert f"`{tool}`" in skill.texto
    assert not any(c in skill.texto for c in "—–“”‘’")


def test_frontmatter_recusa_formato_desconhecido(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        ler_frontmatter("sem frontmatter")
    with pytest.raises(ValueError):
        ler_frontmatter("---\nname: x\n")
    pasta = tmp_path / "outro-nome"
    pasta.mkdir()
    (pasta / "SKILL.md").write_text("---\nname: x\ndescription: y\n---\n")
    with pytest.raises(ValueError, match="diferente da pasta"):
        carregar(tmp_path)


async def test_handshake_anuncia_skills_e_resources() -> None:
    async with Client(mcp) as cliente:
        capacidades = cliente.server_capabilities
        assert capacidades.resources is not None
        assert capacidades.prompts is None
        if capacidades.extensions is not None:
            assert IDENTIFICADOR in capacidades.extensions


async def test_skills_list_e_get_com_digest_do_arquivo_lido() -> None:
    async with Client(mcp) as cliente:
        lista = await _pedir(cliente, "skills/list", PaginatedRequestParams())
        assert lista["resultType"] == "complete"
        assert lista["cacheScope"] == "public"
        nomes = {e["frontmatter"]["name"] for e in lista["skills"]}
        assert nomes == {"iamed-consulta", "ia-na-medicina"}
        (entrada,) = (e for e in lista["skills"] if e["uri"] == URI)
        assert entrada["frontmatter"]["name"] == "iamed-consulta"

        obtida = await _pedir(cliente, "skills/get", SkillsGetParams(uri=URI))
        assert obtida["skill"] == entrada

        lido = await cliente.read_resource(URI)
        (conteudo,) = lido.contents
        assert conteudo.mime_type == "text/markdown"
        bruto = conteudo.text.encode()  # type: ignore[union-attr]
        (arquivo,) = entrada["resources"]
        assert arquivo["size"] == len(bruto)
        assert arquivo["digest"] == "sha256:" + hashlib.sha256(bruto).hexdigest()


async def test_skills_get_desconhecida_da_invalid_params() -> None:
    async with Client(mcp) as cliente:
        with pytest.raises(MCPError) as erro:
            await _pedir(cliente, "skills/get", SkillsGetParams(uri="skill://nada/SKILL.md"))
        assert erro.value.code == -32602
