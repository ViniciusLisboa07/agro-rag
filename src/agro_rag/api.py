import time
from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from agro_rag import embeddings, registro, resposta
from agro_rag.acervo import listar
from agro_rag.busca import buscar
from agro_rag.config import config

TELA = Path(__file__).with_name("tela.html")
RECUSA_DOSE = (
    "Não recomendo produto nem dose de agrotóxico. "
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
    linha = {"pergunta": entrada.pergunta, "trechos": [], "modelo": "", "motivo": ""}
    try:
        return _responder(entrada.pergunta, inicio, linha)
    except HTTPException as erro:
        linha["motivo"] = f"erro: {erro.detail}"
        raise
    finally:
        registro.gravar({**linha, "segundos": round(time.perf_counter() - inicio, 2)})


def _responder(pergunta: str, inicio: float, linha: dict) -> dict:
    try:
        trechos = buscar(pergunta)
    except psycopg.Error as erro:
        raise HTTPException(503, "Banco indisponível") from erro
    if not trechos:
        raise HTTPException(503, "O acervo está vazio. Rode a ingestão")
    linha["segundos_busca"] = round(time.perf_counter() - inicio, 2)
    linha["trechos"] = [
        {"documento": t.documento_id, "pagina": t.pagina, "pontos": round(t.pontos, 4)}
        for t in trechos
    ]
    recusa, modelo, avisos = "", "", []
    if resposta.pede_dose(pergunta):
        gerada = resposta.Resposta(encontrada=False, motivo="dose_na_pergunta")
    else:
        try:
            gerada, modelo = resposta.gerar(pergunta, trechos)
        except resposta.ModeloIndisponivel as erro:
            raise HTTPException(503, str(erro)) from erro
        if resposta.traz_dose(pergunta, gerada):
            gerada = resposta.Resposta(encontrada=False, motivo="dose_na_resposta")
        avisos = resposta.avisos(pergunta, gerada, trechos)
    if gerada.motivo.startswith("dose_"):
        recusa = RECUSA_DOSE
    linha |= {"modelo": modelo, "motivo": gerada.motivo}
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
