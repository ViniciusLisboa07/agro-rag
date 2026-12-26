from fastapi.testclient import TestClient

from agro_rag.api import app
from agro_rag.config import config


def test_saude_avisa_quando_o_banco_cai(monkeypatch):
    monkeypatch.setattr(config, "banco_url", "postgresql://x:x@127.0.0.1:1/x")
    resposta = TestClient(app).get("/saude")
    assert resposta.status_code == 503
