"""Registro local de cada pergunta, uma linha JSON por vez. Fica fora do Git."""

import json
import logging
from datetime import UTC, datetime

from agro_rag.config import RAIZ

ARQUIVO = RAIZ / "dados" / "registros" / "perguntas.jsonl"


def gravar(linha: dict) -> None:
    linha = {"quando": datetime.now(UTC).isoformat(timespec="seconds"), **linha}
    try:
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        with ARQUIVO.open("a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")
    except OSError:  # falha no registro não pode derrubar a resposta
        logging.getLogger(__name__).exception("Não foi possível gravar o registro")
