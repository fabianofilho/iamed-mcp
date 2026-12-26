"""Widgets MCP App: um HTML único e autocontido por widget.

O sandbox do host não deixa o HTML buscar nada fora, então o CSS e o JS vão
dentro do próprio arquivo, e a marca vai em data URI (o icone.svg do servidor,
sem redesenhar). Os fontes ficam em ``widgets/`` (base.css, ponte.js, lista.js,
item.js e os outros, um HTML por widget); aqui eles são montados uma vez. Os widgets só mostram
o que a tool devolveu: não fazem requisição e não escrevem nada. A exceção é o do
podcast, que toca o MP3 do IA.med: a origem dele vai na CSP do recurso.
"""

from __future__ import annotations

import base64
import re
from functools import cache
from pathlib import Path

PASTA = Path(__file__).parent / "widgets"
MIME = "text/html;profile=mcp-app"
URI_LISTA = "ui://iamed/lista"
URI_ITEM = "ui://iamed/item"
URI_AGENDA = "ui://iamed/agenda"
URI_SEMANA = "ui://iamed/semana"
URI_PARECIDOS = "ui://iamed/parecidos"
URI_PODCAST = "ui://iamed/podcast"
# Os hosts buscam o recurso a cada conversa: manter bem abaixo disto.
ORCAMENTO = 256 * 1024

_ARQUIVOS = {
    URI_LISTA: "lista",
    URI_ITEM: "item",
    URI_AGENDA: "agenda",
    URI_SEMANA: "semana",
    URI_PARECIDOS: "parecidos",
    URI_PODCAST: "podcast",
}


def meta_da_tool(uri: str) -> dict[str, object]:
    """`_meta` da tool que aponta para o widget (chave nova e a legada, para hosts antigos)."""
    return {"ui": {"resourceUri": uri}, "ui/resourceUri": uri}


def _imagem(nome: str) -> str:
    """Imagem da marca em data URI, o arquivo como é: marca.png, a mesma dos outros
    conectores, e capa-podcast.webp, a capa que os episódios têm no app e no Spotify."""
    dados = base64.b64encode((PASTA / nome).read_bytes()).decode()
    return f"data:image/{nome.rsplit('.', 1)[1]};base64,{dados}"


@cache
def html(uri: str) -> str:
    """O HTML do widget `uri`, com estilo, script e marca embutidos."""
    nome = _ARQUIVOS[uri]
    estilo = (PASTA / "base.css").read_text(encoding="utf-8")
    script = (
        (PASTA / "ponte.js").read_text(encoding="utf-8").replace("__MARCA__", _imagem("marca.png"))
    )
    script += "\n" + (PASTA / f"{nome}.js").read_text(encoding="utf-8")
    script = script.replace("__CAPA__", _imagem("capa-podcast.webp"))
    proprio = PASTA / f"{nome}.css"
    if proprio.exists():
        estilo += proprio.read_text(encoding="utf-8")
    # O JS vai dentro de <script>: o parser nunca pode ver o fechamento da tag nem "<!--".
    script = re.sub(r"</script", r"<\\/script", script, flags=re.IGNORECASE).replace(
        "<!--", "<\\!--"
    )
    estilo = re.sub(r"</style", r"<\\/style", estilo, flags=re.IGNORECASE)
    pagina = (PASTA / f"{nome}.html").read_text(encoding="utf-8")
    pagina = pagina.replace("/*__STYLE__*/", estilo).replace("/*__SCRIPT__*/", script)
    if len(pagina.encode()) > ORCAMENTO:
        raise RuntimeError(f"widget {nome} passou do orçamento de {ORCAMENTO} bytes")
    return pagina
