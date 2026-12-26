"""Transforma os PDFs em trechos pesquisáveis.

uv run python -m agro_rag.ingestao --etapa 1
"""

import argparse
import re
import subprocess
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

from agro_rag import embeddings
from agro_rag.acervo import Documento, baixar, listar
from agro_rag.config import config

ALVO = 1000  # caracteres por trecho
MINIMO = 80

# Os nomes compostos vêm antes para "Mato Grosso do Sul" não contar como "Mato Grosso".
ESTADOS = {
    "Mato Grosso do Sul": "MS", "Rio Grande do Sul": "RS", "Santa Catarina": "SC",
    "Minas Gerais": "MG", "Mato Grosso": "MT", "São Paulo": "SP", "Tocantins": "TO",
    "Maranhão": "MA", "Paraná": "PR", "Goiás": "GO", "Bahia": "BA", "Piauí": "PI",
}  # fmt: skip
SIGLAS = re.compile(r"\b(MS|MT|PR|RS|SC|GO|MG|SP|BA)\b")


@dataclass(frozen=True)
class Trecho:
    pagina: int
    ordem: int
    tipo: str
    texto: str
    regioes: list[str]


def regioes(texto: str) -> list[str]:
    texto = " ".join(texto.split())  # o nome pode estar quebrado em duas linhas
    achadas = set(SIGLAS.findall(texto))
    for nome, sigla in ESTADOS.items():
        if nome in texto:
            achadas.add(sigla)
            texto = texto.replace(nome, " ")
    return sorted(achadas)


def ler_paginas(pdf: Path, layout: bool = False) -> list[str]:
    comando = ["pdftotext", *(["-layout"] if layout else []), str(pdf), "-"]
    saida = subprocess.run(comando, capture_output=True, text=True, check=True).stdout
    return saida.split("\f")[:-1]


def deslocamento(paginas_layout: list[str]) -> int:
    """Diferença entre a posição no PDF e o número impresso, quando a maioria concorda."""
    contagem = Counter()
    for posicao, pagina in enumerate(paginas_layout, 1):
        linhas = [s for x in pagina.splitlines() if (s := x.strip())]
        bordas = linhas[:2] + linhas[-2:]
        numeros = {
            int(n) for x in bordas for n in re.findall(r"^\d{1,3}(?=\s{2,}|$)|(?<=\s\s)\d{1,3}$", x)
        }
        contagem.update({posicao - n for n in numeros})
    if not contagem:
        return 0
    valor, vezes = contagem.most_common(1)[0]
    return valor if vezes > len(paginas_layout) / 2 else 0


def _cabecalhos(paginas: list[str]) -> set[str]:
    """Linhas curtas repetidas em muitas páginas são cabeçalho ou rodapé."""
    contagem = Counter(
        linha for p in paginas for linha in {x.strip() for x in p.splitlines()} if linha
    )
    return {linha for linha, n in contagem.items() if n > max(3, len(paginas) * 0.15)}


def _paragrafos(pagina: str, ignorar: set[str]) -> list[str]:
    linhas = [
        "" if (s := x.strip()) in ignorar or re.fullmatch(r"\d{1,3}", s) else s
        for x in pagina.splitlines()
    ]
    blocos = re.split(r"\n\s*\n", "\n".join(linhas))
    unidos = (re.sub(r"(?<=\w)[-\xad]\n(?=[a-zà-ú])", "", b) for b in blocos)
    return [t for b in unidos if (t := " ".join(b.split()))]


def _dividir_longo(texto: str) -> list[str]:
    partes, atual = [], ""
    for frase in re.split(r"(?<=[.;:])\s+", texto):
        if atual and len(atual) + len(frase) > ALVO:
            partes.append(atual)
            atual = ""
        atual = f"{atual} {frase}".strip()
    return [*partes, atual] if atual else partes


def _tabelas(pagina_layout: str) -> list[str]:
    """Do título da tabela até a fonte, o próximo título ou três linhas em branco."""
    linhas, saida, i = pagina_layout.splitlines(), [], 0
    while i < len(linhas):
        if not re.match(r"\s*Tabela \d+\.", linhas[i]):
            i += 1
            continue
        bloco, vazias = [linhas[i]], 0
        i += 1
        while i < len(linhas) and not re.match(r"\s*Tabela \d+\.", linhas[i]):
            vazias = 0 if linhas[i].strip() else vazias + 1
            if vazias >= 3:
                break
            bloco.append(linhas[i])
            i += 1
            if re.match(r"\s*Fonte:", bloco[-1]):
                break
        texto = "\n".join(re.sub(r" {3,}", "  |  ", x.strip()) for x in bloco if x.strip())
        if len(texto) >= MINIMO and len(bloco) > 3:
            saida.append(texto)
    return saida


def dividir(paginas: list[str], paginas_layout: list[str]) -> list[Trecho]:
    ignorar, trechos = _cabecalhos(paginas), []
    for numero, (pagina, layout) in enumerate(zip(paginas, paginas_layout, strict=True), 1):
        if pagina.count("....") > 5 or re.search(r"\bISBN\b|Ficha catalográfica", pagina):
            continue  # sumário e ficha técnica
        textos, atual = [], ""
        for p in (q for par in _paragrafos(pagina, ignorar) for q in _dividir_longo(par)):
            if atual and len(atual) + len(p) > ALVO:
                textos.append(atual)
                atual = ""
            atual = f"{atual}\n{p}".strip()
        if atual:
            textos.append(atual)
        itens = [("texto", t) for t in textos if len(t) >= MINIMO]
        itens += [("tabela", t) for t in _tabelas(layout)]
        trechos += [Trecho(numero, k, tipo, t, regioes(t)) for k, (tipo, t) in enumerate(itens)]
    return trechos


def ingerir(conexao: psycopg.Connection, doc: Documento) -> int:
    layout = ler_paginas(doc.arquivo, layout=True)
    trechos = dividir(ler_paginas(doc.arquivo), layout)
    vetores = embeddings.dos_trechos([f"{doc.titulo}. {t.texto}" for t in trechos])
    with conexao.transaction(), conexao.cursor() as cursor:
        cursor.execute("DELETE FROM documentos WHERE id = %s", [doc.id])
        cursor.execute(
            "INSERT INTO documentos VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            [
                doc.id,
                doc.titulo,
                doc.serie,
                doc.ano,
                doc.paginas,
                doc.pagina_oficial,
                doc.pdf,
                deslocamento(layout),
            ],
        )
        cursor.executemany(
            "INSERT INTO trechos (documento_id, pagina, ordem, tipo, regioes, texto, embedding)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [
                (doc.id, t.pagina, t.ordem, t.tipo, t.regioes, t.texto, v)
                for t, v in zip(trechos, vetores, strict=True)
            ],
        )
    return len(trechos)


def main() -> None:
    args = argparse.ArgumentParser(description="Processa os documentos do acervo")
    args.add_argument("--etapa", type=int, choices=(1, 2), default=1)
    args.add_argument("--refazer", action="store_true", help="processa de novo o que já existe")
    opcoes = args.parse_args()
    with psycopg.connect(config.banco_url, autocommit=True) as conexao:
        register_vector(conexao)
        prontos = {linha[0] for linha in conexao.execute("SELECT id FROM documentos")}
        for doc in listar(opcoes.etapa):
            if doc.id in prontos and not opcoes.refazer:
                print(f"   já pronto  {doc.titulo}")
                continue
            baixar(doc)
            print(f"{ingerir(conexao, doc):5} trechos  {doc.titulo}", flush=True)


if __name__ == "__main__":
    main()
