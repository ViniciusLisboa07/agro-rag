from agro_rag.ingestao import deslocamento, dividir, regioes


def test_trecho_nunca_atravessa_paginas():
    paginas = ["Primeira página. " * 120, "Segunda página. " * 120]
    trechos = dividir(paginas, paginas)
    assert {t.pagina for t in trechos} == {1, 2}
    for t in trechos:
        assert ("Primeira" in t.texto) != ("Segunda" in t.texto)
        assert len(t.texto) <= 1100


def test_junta_palavra_hifenizada_e_tira_numero_da_pagina():
    pagina = "150\n\nA aduba-\nção da soja deve seguir a análise de solo feita antes do plantio, sempre que possível."
    (t,) = dividir([pagina], [pagina])
    assert t.texto.startswith("A adubação da soja") and "150" not in t.texto


def test_tabela_fica_inteira_com_titulo():
    tabela = "Tabela 9. Teores para o MS e MT.\n   N      <36,8      >46,9\n   P      <2,3      >3,4\n   K      <17,3      >25,7\nFonte: Kurihara et al. (2008).\n\nOutro texto"
    (t,) = [t for t in dividir([""], [tabela]) if t.tipo == "tabela"]
    assert "Tabela 9" in t.texto and "46,9" in t.texto and "Outro texto" not in t.texto
    assert t.regioes == ["MS", "MT"]


def test_mato_grosso_do_sul_nao_vira_mato_grosso():
    assert regioes("lavouras em Mato Grosso do Sul") == ["MS"]
    assert regioes("no Paraná e em Mato Grosso") == ["MT", "PR"]
    assert regioes("Estado de São\nPaulo") == ["SP"]


def test_deslocamento_entre_pdf_e_numero_impresso():
    corpo = "\n\nTexto com 12 plantas por metro.\nFim do texto."
    com_capa = ["Capa"] + [f"{n}      DOCUMENTOS 458{corpo}" for n in range(1, 9)]
    assert deslocamento(com_capa) == 1
    assert deslocamento([f"Título longo      {n}{corpo}" for n in range(1, 9)]) == 0
    assert deslocamento(["Sem número"] * 5) == 0
