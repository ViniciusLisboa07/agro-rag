"""Transforma os PDFs em trechos pesquisáveis.

uv run python -m agro_rag.ingestao --etapa 1
"""

import argparse
import html
import re
import subprocess
import textwrap
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

from agro_rag import embeddings
from agro_rag.acervo import Documento, baixar, listar
from agro_rag.config import config
from agro_rag.texto import regioes

ALVO = 1000  # caracteres por trecho
MINIMO = 80
ALVO_TABELA = 900  # números rendem mais tokens por caractere, e o modelo só lê 512
ESQUEMA = Path(__file__).with_name("esquema.sql")

# Autor em bibliografia: "SANTOS, H. P.; REIS, E. M."
AUTOR = re.compile(r"\b[A-ZÀ-Ú][A-ZÀ-Ú-]{2,}(?: [A-ZÀ-Ú]+)*, (?:[A-Z]\.|[A-Z]-)")
LEGENDA = re.compile(r"\s*Tabela (\d+)\.")


@dataclass(frozen=True)
class Trecho:
    pagina: int
    ordem: int
    tipo: str
    texto: str
    regioes: list[str]
    secao: str = ""


def e_bibliografia(texto: str) -> bool:
    """Referências repetem as palavras da pergunta, mas nunca trazem a resposta."""
    return len(AUTOR.findall(texto)) >= 4


def ler_paginas(pdf: Path, layout: bool = False) -> list[str]:
    comando = ["pdftotext", *(["-layout"] if layout else []), str(pdf), "-"]
    saida = subprocess.run(comando, capture_output=True, text=True, check=True).stdout
    return saida.split("\f")[:-1]


def _colado(texto: str) -> str:
    """Sem espaços, para comparar extrações que espaçam o mesmo texto de formas diferentes."""
    return "".join(texto.split())


def titulos_do_xml(xml: str) -> list[dict[str, int]]:
    """Por página, as linhas de título e o tamanho da fonte, que dá o nível."""
    fontes, linhas, letras = {}, [], Counter()
    for pagina in xml.split("<page ")[1:]:
        for f in re.finditer(r'<fontspec id="(\d+)" size="(\d+)"[^>]*color="([^"]*)"', pagina):
            fontes[f[1]] = (int(f[2]), f[3])
        desta = []
        for t in re.finditer(r'<text top="(-?\d+)"[^>]*font="(\d+)">(.*?)</text>', pagina, re.S):
            texto = html.unescape(re.sub(r"<[^>]+>", "", t[3]))
            desta.append((int(t[1]), *fontes[t[2]], "<b>" in t[3], texto))
            letras[fontes[t[2]]] += len(texto)
        linhas.append(desta)
    if not letras:
        return [{} for _ in linhas]
    corpo, cor_do_corpo = letras.most_common(1)[0][0]

    def e_titulo(tamanho: int, cor: str, negrito: bool) -> bool:
        if cor == "#ffffff":  # cabeçalho de tabela
            return False
        destaque = tamanho >= corpo + 2 or (tamanho == corpo and cor != cor_do_corpo)
        return (negrito and destaque) or tamanho >= corpo + 6

    saida = []
    for desta in linhas:
        achados, anterior = [], None
        for topo, tamanho, cor, negrito, texto in desta:
            if not e_titulo(tamanho, cor, negrito):
                anterior = None
            elif anterior and anterior[0] == tamanho and abs(anterior[1] - topo) <= 4:
                achados[-1][0] += texto  # nome científico em itálico divide a linha em pedaços
            else:
                achados.append([texto, tamanho])
                anterior = (tamanho, topo)
        saida.append({_colado(t): n for t, n in achados if len(re.findall(r"[^\W\d]", t)) >= 4})
    return saida


def ler_titulos(pdf: Path) -> list[dict[str, int]]:
    comando = ["pdftohtml", "-xml", "-i", "-stdout", str(pdf)]
    saida = subprocess.run(comando, capture_output=True, check=True).stdout
    return titulos_do_xml(saida.decode("utf-8", errors="replace"))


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


def _blocos(pagina: str, ignorar: set[str], titulos: dict[str, int]) -> list[tuple[int, list[str]]]:
    """Blocos de linhas na ordem de leitura. O nível é 0 no texto e o tamanho da fonte no título."""
    blocos, nivel_atual = [], None
    for linha in (x.strip() for x in pagina.splitlines()):
        if not linha or linha in ignorar or re.fullmatch(r"\d{1,3}", linha):
            nivel_atual = nivel_atual or None  # título de várias linhas continua após o espaço
            continue
        nivel = titulos.get(_colado(linha), 0)
        if nivel != nivel_atual or LEGENDA.match(linha):
            blocos.append((nivel, []))
        blocos[-1][1].append(linha)
        nivel_atual = nivel
    return blocos


def _e_prosa(linhas: list[str]) -> bool:
    total = sum(map(len, linhas))
    return total >= 250 and total / len(linhas) >= 40 and not LEGENDA.match(linhas[0])


def _juntar(linhas: list[str]) -> str:
    texto = re.sub(r"(?<=\w)[-\xad]\n(?=[a-zà-ú])", "", "\n".join(linhas))
    return " ".join(texto.split())


def _dividir_longo(texto: str) -> list[str]:
    partes, atual = [], ""
    frases = re.split(r"(?<=[.;:])\s+", texto)
    for frase in (p for f in frases for p in textwrap.wrap(f, ALVO, break_on_hyphens=False)):
        if atual and len(atual) + len(frase) > ALVO:
            partes.append(atual)
            atual = ""
        atual = f"{atual} {frase}".strip()
    return [*partes, atual] if atual else partes


def _tabelas(pagina_layout: str, prosa: str = "") -> list[str]:
    """Do título até a fonte, o próximo título, três linhas em branco ou o texto corrido."""
    linhas, saida, i = pagina_layout.splitlines(), [], 0
    while i < len(linhas):
        if not LEGENDA.match(linhas[i]):
            i += 1
            continue
        bloco, vazias = [linhas[i]], 0
        i += 1
        while i < len(linhas) and not LEGENDA.match(linhas[i]):
            vazias = 0 if linhas[i].strip() else vazias + 1
            celulas = (_colado(c) for c in re.split(r"\s{3,}", linhas[i]))
            if vazias >= 3 or any(len(c) >= 25 and c in prosa for c in celulas):
                break
            bloco.append(linhas[i])
            i += 1
            if re.match(r"\s*Fonte:", bloco[-1]):
                break
        uteis = [re.sub(r" {3,}", "  |  ", x.strip()) for x in bloco if x.strip()]
        texto = "\n".join(uteis)
        if len(texto) >= MINIMO and len(uteis) > 3:
            saida.append(texto)
    return saida


def dividir_tabela(texto: str) -> list[str]:
    """Divide entre linhas e repete a legenda e o cabeçalho, para cada parte fazer sentido."""
    if len(texto) <= ALVO_TABELA:
        return [texto]
    linhas = texto.splitlines()
    legenda = next((n for n, x in enumerate(linhas) if "  |  " in x), 1) or 1
    topo = legenda
    while topo < min(legenda + 4, len(linhas)) and not re.search(r"\d", linhas[topo]):
        topo += 1
    cabecalho = "\n".join(linhas[:topo])
    if len(cabecalho) > ALVO_TABELA / 2:
        cabecalho, topo = "\n".join(linhas[:legenda])[: ALVO_TABELA // 2], legenda
    partes, atual = [], cabecalho
    for linha in linhas[topo:]:
        if len(atual) + len(linha) > ALVO_TABELA and atual != cabecalho:
            partes.append(atual)
            atual = cabecalho
        atual = f"{atual}\n{linha}"
    return [*partes, atual]


def _repete(linhas: list[str], tabelas: str) -> bool:
    """O texto corrido traz de novo as células da tabela, uma por linha."""
    dentro = sum(_colado(x) in tabelas for x in linhas)
    return not _e_prosa(linhas) and dentro / len(linhas) >= 0.7


def dividir(
    paginas: list[str], paginas_layout: list[str], titulos: list[dict[str, int]] | None = None
) -> list[Trecho]:
    ignorar, trechos = _cabecalhos(paginas), []
    titulos = titulos or [{} for _ in paginas]
    niveis: dict[int, str] = {}  # título aberto em cada nível, vale de uma página para outra
    legendas: dict[str, str] = {}

    def secao() -> str:
        return " > ".join(niveis[n] for n in sorted(niveis, reverse=True))

    for numero, (pagina, layout, da_pagina) in enumerate(
        zip(paginas, paginas_layout, titulos, strict=True), 1
    ):
        if pagina.count("....") > 5 or re.search(r"\bISBN\b|Ficha catalográfica", pagina):
            niveis = {}  # os títulos da capa não valem para o miolo
            continue  # sumário e ficha técnica
        blocos = _blocos(pagina, ignorar, da_pagina)
        prosa = "\n".join(_colado("".join(b)) for nivel, b in blocos if not nivel and _e_prosa(b))
        tabelas = _tabelas(layout, prosa)
        celulas = "\n".join(_colado(t.replace("  |  ", "")) for t in tabelas)

        partes: list[tuple[str, list[str]]] = [(secao(), [])]
        secao_da_tabela = {}
        for nivel, linhas in blocos:
            if nivel:
                titulo = _juntar(linhas)
                capa = numero == 1 and nivel == max(da_pagina.values())
                if capa or re.fullmatch(r"Capítulo \d+", titulo):
                    continue
                # "Estado do Paraná" encerra "Estado de Mato Grosso" mesmo com fonte menor.
                estado = titulo.startswith("Estado")
                niveis = {
                    n: t
                    for n, t in niveis.items()
                    if n > nivel and not (estado and t.startswith("Estado"))
                }
                niveis[nivel] = titulo
                partes.append((secao(), []))
                continue
            if legenda := LEGENDA.match(linhas[0]):
                secao_da_tabela[legenda[1]] = secao()
            if not _repete(linhas, celulas):
                partes[-1][1].extend(_dividir_longo(_juntar(linhas)))

        itens = []
        for nome, paragrafos in partes:
            textos, atual = [], ""
            for p in paragrafos:
                if atual and len(atual) + len(p) > ALVO:
                    textos.append(atual)
                    atual = ""
                atual = f"{atual}\n{p}".strip()
            itens += [
                ("texto", nome, t)
                for t in [*textos, atual]
                if len(t) >= MINIMO and not e_bibliografia(t)
            ]
        for tabela in tabelas:
            n = LEGENDA.match(tabela)[1]
            primeira, _, resto = tabela.partition("\n")
            if "Continuação" in primeira and n in legendas:
                tabela = f"{legendas[n]} (continuação)\n{resto}"
            else:
                legendas[n] = primeira
            nome = secao_da_tabela.get(n, secao())
            itens += [("tabela", nome, t) for t in dividir_tabela(tabela)]
        trechos += [
            Trecho(numero, k, tipo, t, regioes(f"{nome} {t}"), nome)
            for k, (tipo, nome, t) in enumerate(itens)
        ]
    return trechos


def texto_do_embedding(titulo: str, trecho: Trecho) -> str:
    return ". ".join(x for x in (titulo, trecho.secao, trecho.texto) if x)


def ingerir(conexao: psycopg.Connection, doc: Documento) -> int:
    layout = ler_paginas(doc.arquivo, layout=True)
    trechos = dividir(ler_paginas(doc.arquivo), layout, ler_titulos(doc.arquivo))
    vetores = embeddings.dos_trechos([texto_do_embedding(doc.titulo, t) for t in trechos])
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
            "INSERT INTO trechos (documento_id, pagina, ordem, secao, tipo, regioes, texto,"
            " embedding) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (doc.id, t.pagina, t.ordem, t.secao, t.tipo, t.regioes, t.texto, v)
                for t, v in zip(trechos, vetores, strict=True)
            ],
        )
    return len(trechos)


def main() -> None:
    args = argparse.ArgumentParser(description="Processa os documentos do acervo")
    args.add_argument("--etapa", type=int, choices=(1, 2), default=1)
    args.add_argument("--refazer", action="store_true", help="processa de novo o que já existe")
    args.add_argument(
        "--recriar", action="store_true", help="apaga as tabelas e aplica o esquema atual"
    )
    opcoes = args.parse_args()
    with psycopg.connect(config.banco_url, autocommit=True) as conexao:
        if opcoes.recriar:
            with conexao.transaction():
                conexao.execute("DROP TABLE IF EXISTS trechos, documentos")
                conexao.execute(ESQUEMA.read_text(encoding="utf-8"))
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
