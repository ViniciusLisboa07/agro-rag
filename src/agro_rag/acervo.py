"""Lista de publicações usadas e download dos PDFs oficiais.

uv run python -m agro_rag.acervo --etapa 1
"""

import argparse
import csv
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from agro_rag.config import RAIZ

LISTA = RAIZ / "dados" / "acervo.csv"
PDFS = RAIZ / "dados" / "pdfs"


@dataclass(frozen=True)
class Documento:
    id: str
    etapa: int
    ano: int
    paginas: int
    titulo: str
    serie: str
    pagina_oficial: str
    pdf: str

    @property
    def arquivo(self) -> Path:
        return PDFS / f"{self.id}.pdf"


def listar(ate_etapa: int = 2) -> list[Documento]:
    with LISTA.open(encoding="utf-8", newline="") as f:
        docs = [
            Documento(**{**linha, **{c: int(linha[c]) for c in ("etapa", "ano", "paginas")}})
            for linha in csv.DictReader(f)
        ]
    return [d for d in docs if d.etapa <= ate_etapa]


def baixar(doc: Documento) -> bool:
    """Baixa o PDF se ainda não existir. Devolve True se baixou."""
    if doc.arquivo.exists():
        return False
    PDFS.mkdir(parents=True, exist_ok=True)
    pedido = urllib.request.Request(doc.pdf, headers={"User-Agent": "agro-rag/0.1"})
    with urllib.request.urlopen(pedido, timeout=60) as resposta:
        conteudo = resposta.read()
    if not conteudo.startswith(b"%PDF"):
        raise ValueError(f"{doc.id}: a resposta não é um PDF")
    parcial = doc.arquivo.with_suffix(".parcial")
    parcial.write_bytes(conteudo)
    parcial.rename(doc.arquivo)
    return True


def main() -> None:
    args = argparse.ArgumentParser(description="Baixa os PDFs do acervo")
    args.add_argument("--etapa", type=int, choices=(1, 2), default=1)
    for doc in listar(args.parse_args().etapa):
        baixou = baixar(doc)
        print("baixado " if baixou else "já tinha", doc.id, doc.titulo)
        if baixou:
            time.sleep(1)  # gentileza com o servidor da Embrapa


if __name__ == "__main__":
    main()
