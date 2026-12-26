"""A onda sonora de cada episódio do podcast, para o player desenhar.

O MP3 é baixado e decodificado uma vez por processo, um de cada vez (a máquina é
pequena), e só a forma da onda fica em memória. Sem onda o player funciona
igual, com uma barra lisa: nada aqui pode derrubar a resposta da ferramenta.
"""

from __future__ import annotations

import asyncio
import logging
import math
from dataclasses import dataclass, field

import httpx
import miniaudio  # type: ignore[import-untyped]

logger = logging.getLogger(__name__)

BARRAS = 64
TAMANHO_MAXIMO = 40 * 1024 * 1024
# Quanto a resposta espera pela onda que falta; o resto termina em segundo plano.
ESPERA = 4.0
_HERTZ = 8000
# Uma amostra em cada quatro basta para o volume de um trecho de vários segundos.
_PASSO = 4


@dataclass(frozen=True)
class Onda:
    """Volume em BARRAS partes iguais, um dígito hexadecimal cada, e a duração em segundos."""

    barras: str
    duracao: int


def analisar(mp3: bytes) -> Onda:
    """A onda do MP3. Levanta miniaudio.DecodeError se o arquivo não for áudio."""
    som = miniaudio.decode(
        mp3,
        output_format=miniaudio.SampleFormat.SIGNED16,
        nchannels=1,
        sample_rate=_HERTZ,
    ).samples
    n = len(som)
    if n < BARRAS * _PASSO:
        raise ValueError("áudio curto demais")
    volumes = []
    for i in range(BARRAS):
        trecho = som[i * n // BARRAS : (i + 1) * n // BARRAS : _PASSO]
        volumes.append(math.sqrt(sum(v * v for v in trecho) / len(trecho)))
    menor, maior = min(volumes), max(volumes)
    faixa = maior - menor or 1.0
    barras = "".join(f"{round(15 * (v - menor) / faixa):x}" for v in volumes)
    return Onda(barras, round(n / _HERTZ))


async def _baixar(url: str) -> bytes:
    async with (
        httpx.AsyncClient(timeout=20, follow_redirects=False) as cliente,
        cliente.stream("GET", url) as resposta,
    ):
        resposta.raise_for_status()
        dados = bytearray()
        async for pedaco in resposta.aiter_bytes():
            dados += pedaco
            if len(dados) > TAMANHO_MAXIMO:
                raise ValueError("áudio grande demais")
        return bytes(dados)


@dataclass
class Ondas:
    """As ondas já calculadas, por URL, e as que estão em andamento."""

    prontas: dict[str, Onda] = field(default_factory=dict)
    _tarefas: dict[str, asyncio.Task[None]] = field(default_factory=dict)
    _vez: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def _calcular(self, url: str) -> None:
        try:
            async with self._vez:
                mp3 = await _baixar(url)
                self.prontas[url] = await asyncio.to_thread(analisar, mp3)
        except (httpx.HTTPError, miniaudio.DecodeError, ValueError) as erro:
            # O player cai na barra lisa, e a próxima chamada tenta de novo.
            logger.warning("onda do podcast falhou: %s", type(erro).__name__)
        finally:
            self._tarefas.pop(url, None)

    async def obter(self, urls: list[str], espera: float = ESPERA) -> dict[str, Onda]:
        """As ondas de `urls` que ficarem prontas em até `espera` segundos."""
        for url in urls:
            if url not in self.prontas and url not in self._tarefas:
                self._tarefas[url] = asyncio.create_task(self._calcular(url))
        esperar = [self._tarefas[u] for u in urls if u in self._tarefas]
        if esperar:
            await asyncio.wait(esperar, timeout=espera)
        return {u: self.prontas[u] for u in urls if u in self.prontas}
