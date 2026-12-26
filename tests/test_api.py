import json

import pytest
from fastapi.testclient import TestClient

from agro_rag import api, registro
from agro_rag.api import app
from agro_rag.busca import Resultado
from agro_rag.config import config
from agro_rag.resposta import Frase, Resposta


def test_saude_avisa_quando_o_banco_cai(monkeypatch):
    monkeypatch.setattr(config, "banco_url", "postgresql://x:x@127.0.0.1:1/x")
    resposta = TestClient(app).get("/saude")
    assert resposta.status_code == 503


@pytest.fixture
def perguntar(monkeypatch, tmp_path):
    """Pergunta sem banco nem modelo e devolve a resposta e a linha gravada no registro."""
    trecho = Resultado(id=1, documento_id="1", titulo="Doc", ano=2099, pagina=2, pagina_impressa=1, secao="",
                       tipo="texto", regioes=[], texto="texto", pagina_oficial="", pontos=0.03)  # fmt: skip
    monkeypatch.setattr(registro, "ARQUIVO", tmp_path / "r" / "perguntas.jsonl")
    monkeypatch.setattr(api, "buscar", lambda pergunta: [trecho])

    def fazer(pergunta, texto):
        gerada = Resposta(encontrada=True, frases=[Frase(texto=texto, fontes=[1])])
        monkeypatch.setattr(api.resposta, "gerar", lambda *a: (gerada, "modelo:free"))
        dados = TestClient(app).post("/perguntas", json={"pergunta": pergunta}).json()
        return dados, json.loads(registro.ARQUIVO.read_text().splitlines()[-1])

    return fazer


def test_resposta_com_dose_e_recusada(perguntar):
    dados, linha = perguntar("Como controlar buva?", "Aplique glifosato a 2 L/ha.")
    assert dados["recusa"] and not dados["frases"] and not dados["encontrada"]
    assert linha["motivo"] == "dose_na_resposta" and linha["modelo"] == "modelo:free"


def test_registro_guarda_trechos_e_latencia(perguntar):
    dados, linha = perguntar("Como controlar buva?", "Use plantas de cobertura.")
    assert dados["encontrada"] and linha["motivo"] == ""
    assert linha["trechos"] == [{"documento": "1", "pagina": 2, "pontos": 0.03}]
    assert {"quando", "segundos", "segundos_busca"} <= linha.keys()
