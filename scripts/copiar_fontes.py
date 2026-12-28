"""Copia da Anvisa, do CFM e do Galeno as definições das ferramentas e os cartões (IAM-57).

    uv run python scripts/copiar_fontes.py <pasta-com-os-clones>             # copia
    uv run python scripts/copiar_fontes.py <pasta-com-os-clones> --conferir  # só compara

A conta sem plano leva 403 até para listar as ferramentas lá, então este servidor precisa
saber delas sem perguntar. Rodar sempre que uma ferramenta ou um cartão mudar na origem.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

DESTINO = Path(__file__).parent.parent / "src/iamed_mcp/mcp_server/fontes"
ORIGENS = {
    "anvisa-mcp": ("anvisa_mcp", "anvisa"),
    "radar-cfm-mcp": ("radar_cfm_mcp", "cfm"),
    # Só buscar_pcdt entra: a busca no PubMed não tem cartão e fica no galeno-mcp.
    "galeno-mcp": ("galeno_mcp", "galeno"),
}
LER = """
import asyncio, json
from mcp import Client
from {pacote}.mcp_server import server
async def main():
    async with Client(server.mcp) as c:
        saida = []
        for t in (await c.list_tools()).tools:
            uri = ((t.meta or {{}}).get("ui") or {{}}).get("resourceUri")
            if not uri:
                continue
            html = (await c.read_resource(uri)).contents[0].text
            saida.append(dict(nome=t.name, titulo=t.title, descricao=t.description,
                              entrada=t.input_schema, uri=uri, html=html))
        print(json.dumps(saida))
asyncio.run(main())
"""


def montar(raiz: Path) -> dict[str, str]:
    """Nome do arquivo para conteúdo, como a origem está agora."""
    arquivos: dict[str, str] = {}
    ferramentas: dict[str, object] = {}
    for repo, (pacote, prefixo) in ORIGENS.items():
        saida = subprocess.run(
            ["uv", "run", "--frozen", "python", "-c", LER.format(pacote=pacote)],
            cwd=raiz / repo,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for t in json.loads(saida.strip().splitlines()[-1]):
            cartao = f"{prefixo}-{t['uri'].rsplit('/', 1)[1]}"
            arquivos[f"{cartao}.html"] = t["html"]
            ferramentas[t["nome"]] = {
                "origem": repo,
                "titulo": t["titulo"],
                "descricao": t["descricao"],
                "cartao": cartao,
                "entrada": t["entrada"],
            }
    arquivos["definicoes.json"] = (
        json.dumps({"ferramentas": ferramentas}, ensure_ascii=False, indent=2) + "\n"
    )
    return arquivos


def main() -> int:
    arquivos = montar(Path(sys.argv[1]).expanduser())
    if "--conferir" in sys.argv:
        velhos = [
            n
            for n, c in arquivos.items()
            if not (DESTINO / n).exists() or (DESTINO / n).read_text(encoding="utf-8") != c
        ]
        print("diferente da origem: " + ", ".join(velhos) if velhos else "igual à origem")
        return 1 if velhos else 0
    for nome, conteudo in arquivos.items():
        (DESTINO / nome).write_text(conteudo, encoding="utf-8")
    print("copiado: " + ", ".join(arquivos))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
