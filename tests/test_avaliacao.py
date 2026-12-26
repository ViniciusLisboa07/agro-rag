from agro_rag.acervo import listar
from agro_rag.avaliacao import paginas, perguntas, resumo


def test_paginas():
    assert paginas("1:82-83;2:5") == {("1", 82), ("1", 83), ("2", 5)}


def test_resumo():
    assert resumo([1, 2, None, None]) == (0.5, 0.375)


def test_perguntas_sao_consistentes():
    lista, docs = perguntas(), {d.id: d for d in listar(1)}
    assert len({p.id for p in lista}) == len({p.texto for p in lista}) == len(lista) >= 100
    for parte in ("ajuste", "reserva"):
        for estilo in ("tecnico", "produtor"):
            assert sum(p.parte == parte and p.estilo == estilo for p in lista) >= 20
    for p in lista:
        assert p.evidencia and all(1 <= n <= docs[d].paginas for d, n in p.paginas)
