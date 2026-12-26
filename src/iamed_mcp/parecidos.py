"""Itens parecidos: o que um item tem em comum com os outros da base (puro, sem rede).

Cada item vira um saco de palavras: termo do título pesa 3, do resumo pesa 1, e termo raro
na base pesa mais que termo comum (TF-IDF, similaridade de cosseno). Sem LLM e sem
embeddings: a máquina é pequena, e as palavras em comum saem na resposta para quem lê
poder julgar. Melhor devolver pouco do que completar a lista com coisa solta: um par só
entra com duas palavras em comum, uma delas no título dos dois (ou com três em qualquer
lugar), e uma nota mínima.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from iamed_mcp.busca import PALAVRAS_DO_DOMINIO, PALAVRAS_VAZIAS
from iamed_mcp.corpus import Corpus, Registro, normalizar
from iamed_mcp.saida import Tipo

PESO_TITULO = 3
NOTA_MINIMA = 0.14
TERMOS_EM_COMUM = 4

# Palavras que aparecem em qualquer assunto da base e não dizem do que o item trata.
# Levantadas em 26/12/2026 entre as que mais aproximavam itens sem relação.
PALAVRAS_GENERICAS: frozenset[str] = frozenset(
    # ligação e apoio, em português e inglês
    "an at as be been by can from has have how is it its may not or our that their these this "
    "those using via was we were which who will within than but also into use used new pre pro "
    "ser ter pode podem cada tambem nao ate apos ainda esta este essa esse isso dela dele ele ela "
    "eles elas foi foram sao era mas quem maior menor melhor pior quase apena apenas ante contra "
    "segundo dentro fora durante enquanto porque dois duas tres quatro cinco seis sete oito dez "
    "mil milhao milhoe bilhao bilhoe zero ano anos mes mese semana dia hoje today "
    "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro "
    # verbos de manchete e de resumo
    "acompanham ajuda alcanca alerta amplia apoiar apresenta aprova atinge avalia avaliar avaliou "
    "busca chega compara descreve detecta discute discutir eleva entra estima expandir explica "
    "inclui instala integra lanca lancou levantou melhora mostra mostrou ocorre oferece ouvir "
    "permite prever preve propoe propoem publica publicado reduz reune reunindo supera testa "
    "testou traz treinado usa usam usar uso vale "
    # estudo, método e avaliação em geral
    "analise artigo autor autore avaliacao base beneficio caso conjunto curva dado data dataset "
    "desempenho descoberta erro escala escore especificidade estudo estudos evidence evidencia "
    "externa falha metodo metrica modelo modelos model models nivel nota paper parametro "
    "participante performance pergunta pesquisa pesquisador pesquisadore precisao projeto "
    "publicacao real relevante research resposta resultado review revisao sensibilidade serie "
    "sistematica study tarefa tema teste tipo treinamento treino validacao valor acuracia auroc "
    # tecnologia em geral
    "agente agent algoritmo algorithm aprendizado automatica biblioteca clinic clinical codigo "
    "code conda deep digital ferramenta framework fundacao foundation generativa geracao "
    "intelligence install language large learning linguagem llm local machine multi open "
    "pacote pip pipeline plataforma python readme repositorio requirement servidor sistema "
    "source tecnologia texto toolkit tool txt "
    # saúde e instituições em geral
    "adulto apoio atencao atendimento brasil brasileira brasileiro care consulta cuidado decisao "
    "decisoe decision diagnostico doctor doenca especialista eua global healthcare hospital "
    "hospitai hospitalar human humana humano internacional maior nacional paciente paise patient "
    "pessoa pratica profissional profissionai qualidade registro risco rotina saudavel setor "
    "suporte tratamento "
    # formato e veículo
    "call conference conferencia conversa conversation curso debate edicao empresa episodio evento "
    "grand google journal lab med nature news oficial parceria podcast ponto portal reportagem "
    "room round science semana summit video "
    # avulsas
    "aberto adocao alta ambiente beneficiario carga central competencia custo dominio eficiente "
    "estruturado face fluxo gestore inteira interessa leitura mensagen modalidade parte partir "
    "peso processamento pronto recuperacao regular supervisao tempo unificado universal vigor "
    "importa importam divide dividem libera liberado liberados cresce crescem top perde perdem "
    "grupo grupos treinar instalacao linha combina combinando baseado baseada reais investimento "
    "multicentrico retrospectivo aceito aceitos especifico especificos configuracao configuracoes "
    "argumenta argumento discussao lidera segura util estao prova arte academy when before after "
    "meets seven gap gaps "
    "visao forma primeiro primeira ultima novo nova".split()
)


def _termos(texto: str) -> list[str]:
    saida: list[str] = []
    for palavra in re.findall(r"[a-z][a-z0-9]+", normalizar(texto)):
        if palavra in PALAVRAS_GENERICAS:
            continue
        if len(palavra) > 4 and palavra.endswith("s"):
            palavra = palavra[:-1]
        if (
            len(palavra) < 3
            or palavra in PALAVRAS_VAZIAS
            or palavra in PALAVRAS_DO_DOMINIO
            or palavra in PALAVRAS_GENERICAS
        ):
            continue
        saida.append(palavra)
    return saida


@dataclass
class Parecido:
    """Um item parecido, a nota (0 a 1) e os termos que os dois têm em comum."""

    registro: Registro
    nota: float
    em_comum: list[str]


class Indice:
    """Pesos de cada item e índice invertido, montados uma vez por carga da base."""

    def __init__(self, registros: list[Registro]) -> None:
        self.registros = registros
        self.posicao = {r.id: i for i, r in enumerate(registros)}
        self.titulos = [set(_termos(r.titulo)) for r in registros]
        frequencias: list[Counter[str]] = []
        self._forma: dict[str, str] = {}
        for r in registros:
            f: Counter[str] = Counter()
            for termo in _termos(r.titulo):
                f[termo] += PESO_TITULO
            f.update(_termos(r.resumo))
            frequencias.append(f)
            self._guardar_forma(r)
        em_quantos = Counter(termo for f in frequencias for termo in f)
        total = len(registros)
        self.pesos: list[dict[str, float]] = []
        self.invertido: dict[str, list[tuple[int, float]]] = defaultdict(list)
        for i, f in enumerate(frequencias):
            bruto = {
                t: (1 + math.log(n)) * math.log(total / em_quantos[t])
                for t, n in f.items()
                if em_quantos[t] > 1
            }
            norma = math.sqrt(sum(p * p for p in bruto.values())) or 1.0
            pesos = {t: p / norma for t, p in bruto.items()}
            self.pesos.append(pesos)
            for t, p in pesos.items():
                self.invertido[t].append((i, p))

    def _guardar_forma(self, r: Registro) -> None:
        """A palavra como foi escrita (com acento), para mostrar no lugar do termo sem acento."""
        for palavra in re.findall(r"[^\W\d_][\w]+", f"{r.titulo} {r.resumo}"):
            for termo in _termos(palavra):
                self._forma.setdefault(termo, palavra if palavra.isupper() else palavra.lower())

    def parecidos(self, id_: str, tipos: list[Tipo] | None, limite: int) -> list[Parecido]:
        """Os `limite` itens mais parecidos com `id_`, do mais para o menos."""
        origem = self.posicao[id_]
        meus = self.pesos[origem]
        notas: dict[int, float] = defaultdict(float)
        for termo, peso in meus.items():
            for i, outro in self.invertido[termo]:
                if i != origem:
                    notas[i] += peso * outro
        saida: list[Parecido] = []
        for i, nota in sorted(notas.items(), key=lambda par: (-par[1], par[0])):
            if nota < NOTA_MINIMA or len(saida) >= limite:
                break
            registro = self.registros[i]
            if tipos and registro.tipo not in tipos:
                continue
            comuns = sorted(
                meus.keys() & self.pesos[i].keys(), key=lambda t: (-meus[t] * self.pesos[i][t], t)
            )
            no_titulo = self.titulos[origem] & self.titulos[i]
            if len(comuns) < 2 or (len(comuns) < 3 and not no_titulo):
                continue
            formas = [self._forma.get(t, t) for t in comuns[:TERMOS_EM_COMUM]]
            saida.append(Parecido(registro, round(nota, 3), formas))
        return saida


_ultimo: tuple[list[Registro], Indice] | None = None


def indice_de(corpus: Corpus) -> Indice:
    """O índice da carga atual; remonta só quando a base é recarregada."""
    global _ultimo
    if _ultimo is None or _ultimo[0] is not corpus.registros:
        _ultimo = (corpus.registros, Indice(corpus.registros))
    return _ultimo[1]
