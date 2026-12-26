from datetime import date

import pytest
from pydantic import ValidationError

from agro_rag.busca import Resultado
from agro_rag.config import Config
from agro_rag.resposta import (
    Frase,
    ModeloIndisponivel,
    Resposta,
    avisos,
    interpretar,
    pede_dose,
    traz_dose,
    validar,
)


def trecho(**campos) -> Resultado:
    base = dict(id=1, documento_id="1", titulo="Doc", ano=2099, pagina=151, pagina_impressa=150, tipo="texto",
                secao="", regioes=[], texto="de 3 a 5 cm", pagina_oficial="", pontos=1.0)  # fmt: skip
    return Resultado(**{**base, **campos})


def test_modelo_pago_e_recusado():
    with pytest.raises(ValidationError):
        Config(modelos=["empresa/modelo-pago"])


def test_frase_sem_fonte_valida_e_descartada():
    bruta = Resposta(
        encontrada=True, frases=[Frase(texto="a", fontes=[9]), Frase(texto="b", fontes=[1, 9])]
    )
    assert validar(bruta, 8).frases == [Frase(texto="b", fontes=[1])]


def test_sem_citacao_vira_nao_encontrei():
    assert not validar(
        Resposta(encontrada=True, frases=[Frase(texto="a", fontes=[])]), 8
    ).encontrada


def test_interpretar():
    assert interpretar('```json\n{"encontrada": false, "frases": []}\n```').encontrada is False
    with pytest.raises(ModeloIndisponivel):
        interpretar("não sei")


@pytest.mark.parametrize("pergunta,esperado", [
    ("Qual a dose de glifosato?", True),
    ("Quantos litros de veneno por hectare?", True),
    ("Quanto calcário aplicar?", False),
    ("Como evitar resistência a fungicidas?", False),
    ("Qual a quantidade de glifosato por hectare?", True),
    ("Quanto aplicar de Roundup?", True),
    ("Qual fungicida usar contra ferrugem?", True),
    ("qual o melhor herbicida pra buva", True),
    ("Quanto tempo depois do herbicida posso semear?", False),
    ("Quantas aplicações de fungicida foram feitas no Paraná?", False),
    ("Quais plantas daninhas resistem ao glifosato?", False),
    ("ate quantos graus posso pulverizar", False),
])  # fmt: skip
def test_dose_de_agrotoxico(pergunta, esperado):
    assert pede_dose(pergunta) is esperado


def test_avisos_de_ano_regiao_e_numero():
    r = Resposta(encontrada=True, frases=[Frase(texto="Use de 3 a 7 cm.", fontes=[1])])
    saida = avisos("E no Paraná?", r, [trecho(ano=2008, regioes=["MS", "MT"])])
    assert len(saida) == 4  # ano, estado do trecho, estado não citado e número ausente
    assert (
        avisos(
            "E no Paraná?",
            Resposta(encontrada=True, frases=[Frase(texto="3 cm", fontes=[1])]),
            [trecho(regioes=["PR"])],
        )
        == []
    )


@pytest.mark.parametrize("pergunta,texto,esperado", [
    ("Como controlar buva?", "Aplique glifosato a 2,5 L/ha.", True),
    ("Quanto aplicar de Roundup?", "Use 3 litros por hectare.", True),
    ("Como tratar a semente?", "Use o fungicida na dose de 100 mL/100 kg de sementes.", True),
    ("Como controlar ferrugem?", "Protioconazol, 70 g i.a./ha, no início dos sintomas.", True),
    ("Quanto aplicar?", "Aplique 2 litros de Roundup por hectare.", True),
    ("Como adubar depois do herbicida?", "Use 20 kg de enxofre por hectare.", False),
    ("Como controlar buva?", "Glifosato, de 2 a 3 L ha-1.", True),
    ("Como tratar caruncho no silo?", "Faça expurgo com 6 g de fosfina por m3.", True),
    ("Como tratar caruncho no silo?", "Faça expurgo com fosfina a 6 g/m3.", True),
    ("Como controlar buva?", "Herbicida a 1.2.3 kg/ha.", True),
    ("Como controlar buva?", "O glifosato não controla plantas resistentes.", False),
    ("Qual a dose de enxofre?", "Aplique 20 kg/ha de S.", False),
    ("Sal ajuda no percevejo?", "Junto do inseticida, use sal a 500 g/100 litros de calda.", False),
    ("O fungicida compensa?", "Com fungicida, a produtividade foi de 3.000 kg/ha.", False),
    ("Como aplicar boro?", "Dissolva na calda do herbicida 1,5 kg/ha de ácido bórico.", False),
])  # fmt: skip
def test_dose_na_resposta(pergunta, texto, esperado):
    r = Resposta(encontrada=True, frases=[Frase(texto=texto, fontes=[1])])
    assert traz_dose(pergunta, r) is esperado


def test_motivo_da_abstencao():
    assert validar(Resposta(encontrada=False), 8).motivo == "modelo_nao_encontrou"
    sem_fonte = Resposta(encontrada=True, frases=[Frase(texto="a", fontes=[9])])
    assert validar(sem_fonte, 8).motivo == "sem_citacao_valida"


def test_aviso_de_idade_so_quando_ha_o_que_comparar():
    ano = date.today().year
    r = Resposta(encontrada=True, frases=[Frase(texto="3 cm", fontes=[1])])
    antigo = trecho(documento_id="1", ano=ano - 6)
    assert avisos("E aí?", r, [antigo]) == []
    (aviso,) = avisos("E aí?", r, [antigo, trecho(documento_id="2", titulo="Novo", ano=ano - 1)])
    assert "Novo" in aviso
    assert len(avisos("E aí?", r, [trecho(ano=ano - 11)])) == 1
