"""Mede a busca com perguntas de página conhecida. Não usa modelo de linguagem.

uv run python -m agro_rag.avaliacao             # perguntas de ajuste
uv run python -m agro_rag.avaliacao --reserva   # só para a medição final
"""

import argparse
import csv
import re
from collections.abc import Callable
from dataclasses import dataclass

import psycopg

from agro_rag.busca import MODOS, buscar
from agro_rag.config import RAIZ, config

PERGUNTAS = RAIZ / "avaliacao" / "busca.csv"
LIMITE = 8


@dataclass(frozen=True)
class Pergunta:
    id: int
    parte: str
    estilo: str
    texto: str
    paginas: frozenset[tuple[str, int]]  # documento e posição no PDF
    evidencia: str


def paginas(referencias: str) -> frozenset[tuple[str, int]]:
    """ "1123928:82-83;1160226:33" vira {("1123928", 82), ("1123928", 83), ("1160226", 33)}."""
    saida = set()
    for item in referencias.split(";"):
        doc, faixa = item.split(":")
        inicio, _, fim = faixa.partition("-")
        saida |= {(doc, n) for n in range(int(inicio), int(fim or inicio) + 1)}
    return frozenset(saida)


def perguntas() -> list[Pergunta]:
    with PERGUNTAS.open(encoding="utf-8", newline="") as f:
        return [
            Pergunta(
                int(x["id"]), x["parte"], x["estilo"], x["pergunta"],
                paginas(x["referencias"]), x["evidencia"],
            )
            for x in csv.DictReader(f)
        ]  # fmt: skip


def posicao(p: Pergunta, modo: str) -> int | None:
    """Posição do primeiro trecho que está em uma página de referência."""
    achados = buscar(p.texto, LIMITE, modo)
    return next(
        (n for n, t in enumerate(achados, 1) if (t.documento_id, t.pagina) in p.paginas), None
    )


def resumo(posicoes: list[int | None]) -> tuple[float, float]:
    """Recall@8 e MRR (média de 1/posição do primeiro acerto)."""
    total = len(posicoes)
    return sum(p is not None for p in posicoes) / total, sum(1 / p for p in posicoes if p) / total


def sem_evidencia(lista: list[Pergunta], texto_da_pagina: Callable[[str, int], str]) -> list[int]:
    """Perguntas cujo termo de evidência não aparece em nenhuma página de referência."""
    return [
        p.id
        for p in lista
        if not any(re.search(p.evidencia, texto_da_pagina(*ref), re.I) for ref in p.paginas)
    ]


def main() -> None:
    args = argparse.ArgumentParser(description="Avalia a busca")
    args.add_argument("--reserva", action="store_true", help="usa as perguntas reservadas")
    args.add_argument("--erros", action="store_true", help="lista as perguntas sem acerto")
    args.add_argument("--piso", type=float, help="falha se o recall@8 da híbrida ficar abaixo")
    opcoes = args.parse_args()
    parte = "reserva" if opcoes.reserva else "ajuste"
    lista = [p for p in perguntas() if p.parte == parte]

    with psycopg.connect(config.banco_url, connect_timeout=3) as conexao:
        ingeridos = {linha[0] for linha in conexao.execute("SELECT id FROM documentos")}
    faltam = {doc for p in lista for doc, _ in p.paginas} - ingeridos
    if faltam:
        raise SystemExit(f"Rode a ingestão antes. Faltam: {', '.join(sorted(faltam))}")

    print(f"{len(lista)} perguntas ({parte})\n")
    print(f"{'busca':10} {'estilo':10} {'n':>4} {'recall@8':>9} {'MRR':>6}")
    erros, recall_final = [], 0.0
    for modo in MODOS:
        posicoes = {p: posicao(p, modo) for p in lista}
        for estilo in ("todos", "tecnico", "produtor"):
            grupo = [n for p, n in posicoes.items() if estilo in ("todos", p.estilo)]
            recall, mrr = resumo(grupo)
            print(f"{modo:10} {estilo:10} {len(grupo):4} {recall:9.1%} {mrr:6.3f}")
        if modo == "hibrida":
            erros = [p for p, n in posicoes.items() if n is None]
            recall_final = resumo(list(posicoes.values()))[0]
    if opcoes.erros:
        print("\nSem acerto na busca híbrida:")
        for p in erros:
            print(f"  {p.id:3} {p.texto}")
    if opcoes.piso and recall_final < opcoes.piso:
        raise SystemExit(f"\nRecall@8 de {recall_final:.1%}, abaixo do piso de {opcoes.piso:.0%}")


if __name__ == "__main__":
    main()
