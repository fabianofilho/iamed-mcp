"""Episódios do "IA.med da semana": o áudio próprio e os capítulos da descrição.

Só sai o MP3 do podcast do IA.med (pasta `podcast/` do bucket público
`article-audio`), que também está aberto no Spotify. O áudio das indicações de
fora e a leitura em voz alta dos artigos não casam com o padrão e ficam de fora.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from iamed_mcp.saida import Tipo, limpar_texto, link_app, normalizar_id

# A origem vai na CSP do cartão, então é fixa, e não a SUPABASE_URL da configuração.
AUDIO_ORIGEM = "https://iutwiaxeienjhvkvrcul.supabase.co"
_AUDIO = re.compile(
    re.escape(AUDIO_ORIGEM) + r"/storage/v1/object/public/article-audio/podcast/[A-Za-z0-9_-]+\.mp3"
)
# A linha que o app grava: "- 00:26 · [Título](/news/<id>)", com ou sem link.
_CAPITULO = re.compile(
    r"^\s*[-*]\s+((?:\d{1,2}:)?\d{1,3}:\d{2})\s+·\s+(?:\[(.+)\]\((\S+)\)|(.+?))\s*$"
)
_TITULO_DA_LISTA = re.compile(r"^\s*\*\*Neste episódio\*\*\s*$", re.IGNORECASE)
_HREF = re.compile(r"^/(artigos|news|repos|eventos|aulas)/([0-9a-fA-F-]{32,36})$")
_TIPO_DO_HREF: dict[str, Tipo] = {
    "artigos": "artigo",
    "news": "news",
    "repos": "repo",
    "eventos": "evento",
    "aulas": "aula",
}
TITULO_CAPITULO = 300


@dataclass(frozen=True)
class Marca:
    """Um capítulo: onde começa, em segundos, e o item do IA.med de que ele trata."""

    inicio: int
    titulo: str
    link_app: str | None


def audio_proprio(url: str | None) -> str | None:
    """A URL, se for o MP3 do podcast do IA.med; senão None."""
    return url if url and _AUDIO.fullmatch(url) else None


def _segundos(relogio: str) -> int:
    total = 0
    for parte in relogio.split(":"):
        total = total * 60 + int(parte)
    return total


def _link(href: str | None) -> str | None:
    casa = _HREF.match(href or "")
    id_ = normalizar_id(casa[2]) if casa else None
    return link_app(_TIPO_DO_HREF[casa[1]], id_) if casa and id_ else None


def separar_capitulos(descricao: str) -> tuple[str, list[Marca]]:
    """A descrição sem a lista de capítulos, e os capítulos.

    A mesma regra do app (podcastChapters.ts): só vale com dois ou mais, em ordem
    crescente de tempo. Fora disso, volta a descrição inteira e nenhum capítulo.
    """
    resto: list[str] = []
    marcas: list[Marca] = []
    for linha in descricao.split("\n"):
        casa = _CAPITULO.match(linha)
        if casa is None:
            resto.append(linha)
            continue
        titulo = re.sub(r"\\([\[\]])", r"\1", casa[2] or casa[4] or "")
        marcas.append(
            Marca(_segundos(casa[1]), limpar_texto(titulo, TITULO_CAPITULO)[0], _link(casa[3]))
        )
    tempos = [m.inicio for m in marcas]
    if len(marcas) < 2 or any(b <= a for a, b in zip(tempos, tempos[1:], strict=False)):
        return descricao, []
    return "\n".join(li for li in resto if not _TITULO_DA_LISTA.match(li)), marcas
