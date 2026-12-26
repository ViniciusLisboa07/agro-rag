import pytest

from agro_rag.ingestao import (
    ALVO_TABELA,
    deslocamento,
    dividir,
    dividir_tabela,
    e_bibliografia,
    titulos_do_xml,
)
from agro_rag.texto import regioes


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


def test_bibliografia_fica_fora_da_busca():
    lista = "SANTOS, H. P.; REIS, E. M. Rotação de culturas. GARCIA, A.; TORRES, E. Soja no Paraná. Londrina, 2011."
    assert e_bibliografia(lista) and dividir([lista], [lista]) == []
    assert not e_bibliografia("A aveia-preta aumenta a produtividade da soja (Santos; Reis, 2001).")


@pytest.mark.parametrize("texto,esperado", [
    ("quando plantar soja no parana?", ["PR"]),
    ("ADUBAÇÃO NO PARANÁ", ["PR"]),
    ("soja em rondonia e em Rondônia", ["RO"]),
    ("lavouras do Pará", ["PA"]),
    ("plantar soja no para?", ["PA"]),
    ("adubo para soja, bom para o solo", []),
    ("quantos sacos por acre", []),
    ("soja no pr e no mt", ["MT", "PR"]),
    ("Rio Grande do Norte", ["RN"]),
])  # fmt: skip
def test_estado_com_ou_sem_acento(texto, esperado):
    assert regioes(texto) == esperado


def test_tabela_nao_entra_de_novo_como_texto():
    prosa = "O texto corrido explica a tabela com uma frase longa o bastante para ser prosa.\n" * 4
    layout = (
        prosa
        + "\nTabela 9. Teores de nutrientes nas folhas de soja para o MS.\n   N      <36,8      >46,9\n   P      <2,3      >3,4\nFonte: X.\n"
    )
    corrido = (
        prosa
        + "\nTabela 9. Teores de nutrientes nas folhas de soja para o MS.\n\nN\n\n<36,8\n\n>46,9\n\nP\n\n<2,3\n\n>3,4\n\nFonte: X.\n"
    )
    trechos = dividir([corrido], [layout])
    assert [t.tipo for t in trechos] == ["texto", "tabela"]
    assert "46,9" not in trechos[0].texto and "46,9" in trechos[1].texto


def test_texto_depois_da_tabela_nao_vira_tabela():
    prosa = "Este parágrafo vem logo depois da tabela e deve continuar como texto corrido.\n" * 4
    pagina = (
        "Tabela 1. Quantidades de cada item em dois níveis de produtividade.\n   A      1      2\n   B      3      4\n   C      5      6\n"
        + prosa
    )
    corrido = (
        "Tabela 1. Quantidades de cada item em dois níveis de produtividade.\n\nA\n\n1\n\n2\n\n"
        + prosa
    )
    trechos = dividir([corrido], [pagina])
    assert "parágrafo" not in next(t.texto for t in trechos if t.tipo == "tabela")
    assert any("parágrafo" in t.texto for t in trechos if t.tipo == "texto")


def test_tabela_longa_e_dividida_com_legenda():
    linhas = [f"Item {n}  |  {n},5  |  {n},9" for n in range(300)]
    tabela = "\n".join(["Tabela 3. Doses por item.", "Item  |  Mínimo  |  Máximo", *linhas])
    partes = dividir_tabela(tabela)
    assert len(partes) > 1 and all(len(p) <= ALVO_TABELA for p in partes)
    assert all(p.startswith("Tabela 3. Doses por item.\nItem  |  Mínimo") for p in partes)
    assert all(any(x in p for p in partes) for x in linhas)


def test_secao_segue_os_titulos_entre_paginas():
    corpo = (
        "A calagem corrige a acidez do solo e deve seguir a análise feita antes do plantio da soja."
    )
    paginas = ["capa", f"Calagem\n{corpo}\nEstado do Paraná\n{corpo}", corpo]
    trechos = dividir(paginas, paginas, [{}, {"Calagem": 20, "EstadodoParaná": 17}, {}])
    assert [t.secao for t in trechos] == ["Calagem", *["Calagem > Estado do Paraná"] * 2]
    assert [t.regioes for t in trechos] == [[], ["PR"], ["PR"]]


def test_titulo_e_reconhecido_pela_fonte():
    def linha(topo, fonte, texto):
        return f'<text top="{topo}" left="1" width="9" height="9" font="{fonte}">{texto}</text>'

    xml = (
        '<page number="1"><fontspec id="0" size="15" family="A" color="#000000"/>'
        '<fontspec id="1" size="20" family="A" color="#000000"/>'
        + linha(1, 1, "<b>Mofo-branco (</b>") + linha(2, 1, "<i><b>Sclerotinia</b></i>")
        + linha(30, 0, "Texto comum bem mais longo que o título, para definir a fonte do corpo.")
    )  # fmt: skip
    assert titulos_do_xml(xml) == [{"Mofo-branco(Sclerotinia": 20}]
