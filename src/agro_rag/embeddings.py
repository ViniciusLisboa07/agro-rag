"""Embeddings locais com multilingual-e5-small (ONNX, CPU)."""

from functools import lru_cache

import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from tokenizers import CompiledTokenizer, Padding, Tokenizer, Truncation

from agro_rag.config import RAIZ

REPOSITORIO = "intfloat/multilingual-e5-small"
PASTA = RAIZ / "dados" / "modelos" / "e5-small"
MAXIMO_TOKENS = 512


@lru_cache(maxsize=1)
def _modelo() -> tuple[CompiledTokenizer, ort.InferenceSession]:
    for arquivo in ("tokenizer.json", "onnx/model.onnx"):
        if not (PASTA / arquivo).exists():
            hf_hub_download(REPOSITORIO, arquivo, local_dir=PASTA)
    tokenizador = Tokenizer.from_file(str(PASTA / "tokenizer.json"))
    tokenizador.truncation = Truncation(MAXIMO_TOKENS)
    tokenizador.padding = Padding(pad_id=1, pad_token="<pad>")
    opcoes = ort.SessionOptions()
    opcoes.intra_op_num_threads = 6
    sessao = ort.InferenceSession(
        str(PASTA / "onnx" / "model.onnx"), opcoes, providers=["CPUExecutionProvider"]
    )
    return tokenizador.compile(), sessao


def _calcular(textos: list[str]) -> np.ndarray:
    tokenizador, sessao = _modelo()
    itens = tokenizador.encode_batch(textos)
    ids = np.array([i.ids for i in itens], dtype=np.int64)
    mascara = np.array([i.attention_mask for i in itens], dtype=np.int64)
    entradas = {
        "input_ids": ids,
        "attention_mask": mascara,
        "token_type_ids": np.zeros_like(ids),
    }
    aceitas = {e.name for e in sessao.get_inputs()}
    saida = sessao.run(None, {k: v for k, v in entradas.items() if k in aceitas})[0]
    peso = mascara[..., None]
    media = (saida * peso).sum(axis=1) / peso.sum(axis=1)
    return media / np.linalg.norm(media, axis=1, keepdims=True)


# O e5 foi treinado com estes prefixos; sem eles a busca piora.
def da_pergunta(texto: str) -> np.ndarray:
    return _calcular([f"query: {texto}"])[0]


def dos_trechos(textos: list[str], lote: int = 16) -> list[np.ndarray]:
    ordem = sorted(range(len(textos)), key=lambda i: len(textos[i]))
    saida: list[np.ndarray] = [None] * len(textos)
    for k in range(0, len(ordem), lote):
        indices = ordem[k : k + lote]
        vetores = _calcular([f"passage: {textos[i]}" for i in indices])
        for i, vetor in zip(indices, vetores, strict=True):
            saida[i] = vetor
    return saida
