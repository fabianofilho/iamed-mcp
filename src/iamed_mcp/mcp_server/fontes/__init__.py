"""As fontes vizinhas (Anvisa, CFM e Galeno) dentro deste conector (IAM-57, IAM-69).

A pessoa adiciona um conector só. Cada ferramenta daqui repassa o pedido ao servidor da
fonte, na mesma máquina, com o login de quem chamou, e é ele que confere o plano: a regra
fica num lugar só. A conta sem plano recebe um aviso de acesso, e a fonte fora do ar vira aviso,
sem derrubar o resto. Nenhum erro HTTP da fonte sobe para o Claude: um 401 dela faria o
Claude achar que o login deste conector caiu.

O token de quem chama vai só para endereço de loopback (config.py recusa outro) e nunca
entra em log nem em resposta.

`definicoes.json` e os `.html` são cópias da origem, feitas por scripts/copiar_fontes.py.
Não editar à mão.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Annotated, Any

import httpx
from mcp.server.mcpserver import Context, MCPServer
from mcp.types import CallToolResult, Icon, TextContent, ToolAnnotations
from pydantic import Field, ValidationError

from iamed_mcp.config import Config
from iamed_mcp.mcp_server.widgets import MIME, meta_da_tool

logger = logging.getLogger(__name__)

PASTA = Path(__file__).parent
PAGINA_DE_PLANOS = "https://app.iamed.cc/planos"
TIMEOUT_SEGUNDOS = 20.0
_CABECALHOS = {
    "accept": "application/json, text/event-stream",
    "mcp-protocol-version": "2025-06-18",
}

Registrador = Callable[..., None]


@dataclass(frozen=True)
class Fonte:
    nome: str
    plano: str
    assunto: str


ANVISA = Fonte("Anvisa", "Residente", "registro de medicamentos e dispositivos na Anvisa")
CFM = Fonte("CFM", "Residente", "resoluções do CFM")
GALENO = Fonte(
    "Protocolos do SUS", "Especialista", "protocolos clínicos do SUS (PCDT), só para consulta"
)


def instrucoes(ligadas: list[str]) -> str:
    """O que o conector diz de si, só com as fontes que estão ligadas."""
    fontes = [f for f in (ANVISA, CFM, GALENO) if f.nome in ligadas]
    lista = "; ".join(f"{f.assunto} (plano {f.plano} ou acima)" for f in fontes)
    return (
        f" Também consulta fontes brasileiras, com a ressalva que cada resposta traz: {lista}. "
        "Sem o plano, a ferramenta devolve um aviso de acesso, sem dado da fonte."
    )


@cache
def definicoes() -> dict[str, dict[str, Any]]:
    """Nome da ferramenta para título, descrição, esquema de entrada e cartão, como na origem."""
    dados: dict[str, dict[str, Any]] = json.loads(
        (PASTA / "definicoes.json").read_text(encoding="utf-8")
    )["ferramentas"]
    return dados


def _recado(texto: str, link: str | None = None, rotulo: str | None = None) -> CallToolResult:
    """Resposta sem dado: o texto para o modelo e o mesmo recado para o cartão."""
    recado: dict[str, Any] = {"texto": texto}
    if link:
        recado |= {"link": link, "rotulo": rotulo or "Abrir"}
    return CallToolResult(
        content=[TextContent(type="text", text=f"{texto} {link}" if link else texto)],
        structured_content={"recado": recado},
    )


def _convite(fonte: Fonte) -> CallToolResult:
    return _recado(
        f"Esta fonte ({fonte.nome}) pede o plano {fonte.plano} do IA.med ou acima. "
        "Nada foi consultado. O conteúdo do IA.med continua liberado nesta conta.",
        PAGINA_DE_PLANOS,
        "Ver planos",
    )


def _fora_do_ar(fonte: Fonte) -> CallToolResult:
    return _recado(
        f"A fonte {fonte.nome} não respondeu agora. Tente de novo em alguns minutos. "
        "Isto não diz nada sobre o que foi consultado."
    )


def _resultado(resposta: httpx.Response) -> dict[str, Any] | None:
    """O `result` do JSON-RPC, que vem em JSON ou num evento SSE. None quando não veio."""
    texto = resposta.text
    if resposta.headers.get("content-type", "").startswith("text/event-stream"):
        linhas = [li.removeprefix("data:").strip() for li in texto.splitlines() if "data:" in li]
    else:
        linhas = [texto]
    for linha in reversed(linhas):
        try:
            mensagem = json.loads(linha)
        except ValueError:
            continue
        if isinstance(mensagem, dict) and isinstance(mensagem.get("result"), dict):
            resultado: dict[str, Any] = mensagem["result"]
            return resultado
    return None


class Vizinho:
    """Um servidor MCP na mesma máquina."""

    def __init__(self, fonte: Fonte, url: str, cliente: httpx.AsyncClient | None = None) -> None:
        self.fonte = fonte
        self.url = url
        self._cliente = cliente

    async def chamar(self, ctx: Context, ferramenta: str, **argumentos: Any) -> CallToolResult:
        inicio = time.monotonic()
        # O cabeçalho vem do pedido que trouxe esta chamada, nunca de estado guardado: duas
        # pessoas ao mesmo tempo não podem trocar de login.
        autorizacao = (ctx.headers or {}).get("authorization", "")
        estado, resposta = await self._pedir(ferramenta, argumentos, autorizacao)
        logger.info(
            "fonte=%s tool=%s ms=%d resultado=%s",
            self.fonte.nome,
            ferramenta,
            int((time.monotonic() - inicio) * 1000),
            estado,
        )
        return resposta

    async def _pedir(
        self, ferramenta: str, argumentos: dict[str, Any], autorizacao: str
    ) -> tuple[str, CallToolResult]:
        corpo = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": ferramenta, "arguments": argumentos},
        }
        cliente = self._cliente or httpx.AsyncClient(timeout=TIMEOUT_SEGUNDOS)
        try:
            r = await cliente.post(
                self.url, json=corpo, headers={**_CABECALHOS, "authorization": autorizacao}
            )
        except httpx.HTTPError as erro:
            logger.warning("fonte %s fora do ar: %s", self.fonte.nome, type(erro).__name__)
            return "fora_do_ar", _fora_do_ar(self.fonte)
        finally:
            if self._cliente is None:
                await cliente.aclose()
        if r.status_code == 403:
            return "convite", _convite(self.fonte)
        if r.status_code == 429:
            return "limite", _recado(
                f"Muitas consultas à fonte {self.fonte.nome} em pouco tempo. "
                "Espere um minuto e tente de novo."
            )
        dados = _resultado(r) if r.status_code == 200 else None
        if dados is not None:
            try:
                return "ok", CallToolResult.model_validate(dados)
            except ValidationError:
                pass
        logger.warning("fonte %s devolveu HTTP %d sem resultado", self.fonte.nome, r.status_code)
        return "fora_do_ar", _fora_do_ar(self.fonte)


def _cartao(mcp: MCPServer, nome: str, titulo: str, icones: list[Icon]) -> str:
    """Cadastra o cartão copiado da origem e devolve o endereço dele neste servidor."""
    uri = f"ui://iamed/{nome}"
    pagina = (PASTA / f"{nome}.html").read_text(encoding="utf-8")

    @mcp.resource(
        uri,
        name=nome.replace("-", "_"),
        title=titulo,
        description=f"Cartão: {titulo} (MCP App).",
        mime_type=MIME,
        icons=icones,
    )
    def _ler() -> str:
        return pagina

    return uri


def com_titulo(anotacoes: ToolAnnotations, titulo: str) -> ToolAnnotations:
    """As mesmas marcas, com o título: o diretório do Claude lê o nome por aqui."""
    return anotacoes.model_copy(update={"title": titulo})


def _registrador(mcp: MCPServer, icones: list[Icon], anotacoes: ToolAnnotations) -> Registrador:
    def registrar(funcao: Callable[..., Any]) -> None:
        d = definicoes()[funcao.__name__]
        uri = _cartao(mcp, d["cartao"], d["titulo"], icones)
        mcp.add_tool(
            funcao,
            title=d["titulo"],
            description=d["descricao"],
            annotations=com_titulo(anotacoes, d["titulo"]),
            icons=icones,
            meta=meta_da_tool(uri),
        )

    return registrar


def _anvisa(registrar: Registrador, vizinho: Vizinho) -> None:
    async def consultar_status_medicamento(
        ctx: Context, termo: str, limite: Annotated[int, Field(ge=1, le=200)] = 20
    ) -> CallToolResult:
        return await vizinho.chamar(ctx, "consultar_status_medicamento", termo=termo, limite=limite)

    async def buscar_samd_recentes(
        ctx: Context,
        dias: Annotated[int, Field(ge=1, le=3650)] = 90,
        apenas_com_ia: bool = True,
        apenas_software: bool = True,
        limite: Annotated[int, Field(ge=1, le=200)] = 50,
    ) -> CallToolResult:
        return await vizinho.chamar(
            ctx,
            "buscar_samd_recentes",
            dias=dias,
            apenas_com_ia=apenas_com_ia,
            apenas_software=apenas_software,
            limite=limite,
        )

    registrar(consultar_status_medicamento)
    registrar(buscar_samd_recentes)


def _cfm(registrar: Registrador, vizinho: Vizinho) -> None:
    async def consultar_resolucao_cfm(
        ctx: Context,
        tema: str,
        apenas_vigentes: bool = True,
        limite: Annotated[int, Field(ge=1, le=100)] = 10,
        detalhe: Annotated[str | None, Field(max_length=200)] = None,
    ) -> CallToolResult:
        return await vizinho.chamar(
            ctx,
            "consultar_resolucao_cfm",
            tema=tema,
            apenas_vigentes=apenas_vigentes,
            limite=limite,
            **({"detalhe": detalhe} if detalhe else {}),
        )

    async def monitorar_novas_resolucoes(
        ctx: Context,
        dias: Annotated[int, Field(ge=1, le=3650)] = 30,
        filtrar_tema: bool = True,
        limite: Annotated[int, Field(ge=1, le=100)] = 50,
    ) -> CallToolResult:
        return await vizinho.chamar(
            ctx, "monitorar_novas_resolucoes", dias=dias, filtrar_tema=filtrar_tema, limite=limite
        )

    registrar(consultar_resolucao_cfm)
    registrar(monitorar_novas_resolucoes)


def _galeno(registrar: Registrador, vizinho: Vizinho) -> None:
    async def buscar_pcdt(
        ctx: Context,
        doenca_ou_condicao: str,
        limite: Annotated[int, Field(ge=1, le=100)] = 10,
        detalhe: Annotated[str | None, Field(max_length=200)] = None,
    ) -> CallToolResult:
        return await vizinho.chamar(
            ctx,
            "buscar_pcdt",
            doenca_ou_condicao=doenca_ou_condicao,
            limite=limite,
            **({"detalhe": detalhe} if detalhe else {}),
        )

    registrar(buscar_pcdt)


def ligar(
    mcp: MCPServer,
    config: Config,
    icones: list[Icon],
    anotacoes: ToolAnnotations,
    cliente: httpx.AsyncClient | None = None,
) -> list[str]:
    """Acrescenta as fontes configuradas. Devolve os nomes; lista vazia deixa tudo como era."""
    registrar = _registrador(mcp, icones, anotacoes)
    ligadas: list[str] = []
    for fonte, url, montar in (
        (ANVISA, config.fonte_anvisa_url, _anvisa),
        (CFM, config.fonte_cfm_url, _cfm),
        (GALENO, config.fonte_galeno_url, _galeno),
    ):
        if url:
            montar(registrar, Vizinho(fonte, url, cliente))
            ligadas.append(fonte.nome)
    return ligadas
