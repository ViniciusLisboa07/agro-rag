import time
from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from agro_rag import embeddings, resposta
from agro_rag.acervo import listar
from agro_rag.busca import buscar
from agro_rag.config import config

TELA = Path(__file__).with_name("tela.html")
RECUSA_DOSE = (
    "Não recomendo dose de agrotóxico. "
    "Consulte um engenheiro-agrônomo e siga a bula e o receituário."
)


@asynccontextmanager
async def preparar(_: FastAPI):
    embeddings.da_pergunta("aquecer")  # a primeira pergunta não espera o modelo carregar
    yield


app = FastAPI(title="agro-rag", lifespan=preparar)


class Pergunta(BaseModel):
    pergunta: str = Field(min_length=5, max_length=500)


@app.get("/", include_in_schema=False)
def tela() -> FileResponse:
    return FileResponse(TELA)


@app.get("/pdf/{documento_id}", include_in_schema=False)
def pdf(documento_id: str) -> FileResponse:
    doc = next((d for d in listar() if d.id == documento_id), None)
    if not doc or not doc.arquivo.exists():
        raise HTTPException(404, "Documento não encontrado")
    return FileResponse(doc.arquivo, media_type="application/pdf")


@app.post("/perguntas")
def perguntar(entrada: Pergunta) -> dict:
    inicio = time.perf_counter()
    try:
        trechos = buscar(entrada.pergunta)
    except psycopg.Error as erro:
        raise HTTPException(503, "Banco indisponível") from erro
    if not trechos:
        raise HTTPException(503, "O acervo está vazio. Rode a ingestão")
    recusa, modelo, avisos = "", "", []
    if resposta.pede_dose(entrada.pergunta):
        recusa, gerada = RECUSA_DOSE, resposta.Resposta(encontrada=False)
    else:
        try:
            gerada, modelo = resposta.gerar(entrada.pergunta, trechos)
        except resposta.ModeloIndisponivel as erro:
            raise HTTPException(503, str(erro)) from erro
        avisos = resposta.avisos(entrada.pergunta, gerada, trechos)
    return {
        "encontrada": gerada.encontrada,
        "recusa": recusa,
        "frases": [f.model_dump() for f in gerada.frases],
        "avisos": avisos,
        "fontes": [{"numero": n, **vars(t)} for n, t in enumerate(trechos, 1)],
        "modelo": modelo,
        "segundos": round(time.perf_counter() - inicio, 1),
    }


@app.get("/saude")
def saude() -> dict:
    try:
        with psycopg.connect(config.banco_url, connect_timeout=3) as conexao:
            linha = conexao.execute(
                "SELECT (SELECT count(*) FROM documentos), (SELECT count(*) FROM trechos)"
            ).fetchone()
    except psycopg.Error as erro:
        raise HTTPException(503, "Banco indisponível") from erro
    return {"status": "ok", "documentos": linha[0], "trechos": linha[1]}
