import io

import pytest

from agro_rag import acervo


def test_lista_e_consistente():
    docs = acervo.listar()
    assert len({d.id for d in docs}) == len(docs) == 25
    assert len(acervo.listar(1)) == 3
    for d in docs:
        assert d.titulo and d.paginas > 0 and 2018 <= d.ano <= 2026
        assert f"/doc/{d.id}/" in d.pdf and d.pagina_oficial.endswith(d.id)


def test_livro_da_prova_fica_fora_do_acervo():
    # Se o livro entrar na busca, a avaliação passa a medir cola.
    assert not {"1118408", "1011664"} & {d.id for d in acervo.listar()}
    assert not any("500 perguntas" in d.titulo.lower() for d in acervo.listar())


def test_nao_salva_resposta_que_nao_e_pdf(tmp_path, monkeypatch):
    monkeypatch.setattr(acervo, "PDFS", tmp_path)
    monkeypatch.setattr(acervo.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"<html>"))
    with pytest.raises(ValueError):
        acervo.baixar(acervo.listar(1)[0])
    assert list(tmp_path.iterdir()) == []
