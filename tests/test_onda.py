"""A onda do player: forma certa, uma conta por episódio e falha que não derruba."""

from __future__ import annotations

import array
import asyncio
import io
import math
import wave

import httpx
import pytest

from iamed_mcp import onda
from iamed_mcp.onda import BARRAS, Onda, Ondas, analisar


def _som(segundos: int, hertz: int = 8000) -> bytes:
    """Metade em silêncio, metade com um tom. O decodificador lê WAV e MP3 pela mesma porta."""
    n = segundos * hertz
    tom = array.array("h", (0 if i < n // 2 else int(9000 * math.sin(i / 3)) for i in range(n)))
    arquivo = io.BytesIO()
    with wave.open(arquivo, "wb") as saida:
        saida.setparams((1, 2, hertz, n, "NONE", ""))
        saida.writeframes(tom.tobytes())
    return arquivo.getvalue()


def test_onda_acompanha_o_volume() -> None:
    resultado = analisar(_som(4))
    assert resultado.duracao == 4 and len(resultado.barras) == BARRAS
    assert set(resultado.barras[: BARRAS // 2]) == {"0"}
    assert set(resultado.barras[BARRAS // 2 :]) <= {"e", "f"}


async def test_cada_episodio_e_baixado_uma_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos: list[str] = []

    async def baixar(url: str) -> bytes:
        pedidos.append(url)
        return _som(1)

    monkeypatch.setattr(onda, "_baixar", baixar)
    ondas = Ondas()
    await asyncio.gather(ondas.obter(["a", "b"]), ondas.obter(["a"]))
    assert set(await ondas.obter(["a", "b"])) == {"a", "b"}
    assert sorted(pedidos) == ["a", "b"]


@pytest.mark.parametrize("dados", [b"nada de audio", None])
async def test_falha_nao_derruba_e_tenta_de_novo(
    monkeypatch: pytest.MonkeyPatch, dados: bytes | None
) -> None:
    async def baixar(url: str) -> bytes:
        if dados is None:
            raise httpx.ConnectError("caiu")
        return dados

    monkeypatch.setattr(onda, "_baixar", baixar)
    ondas = Ondas()
    assert await ondas.obter(["a"]) == {}
    ondas.prontas["a"] = Onda("0" * BARRAS, 1)
    assert set(await ondas.obter(["a"])) == {"a"}


async def test_resposta_nao_espera_alem_do_prazo(monkeypatch: pytest.MonkeyPatch) -> None:
    liberar = asyncio.Event()

    async def baixar(url: str) -> bytes:
        await liberar.wait()
        return _som(1)

    monkeypatch.setattr(onda, "_baixar", baixar)
    ondas = Ondas()
    assert await ondas.obter(["a"], espera=0.01) == {}
    liberar.set()
    assert set(await ondas.obter(["a"])) == {"a"}
