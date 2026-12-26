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
    validar,
)


def trecho(**campos) -> Resultado:
    base = dict(id=1, documento_id="1", titulo="Doc", ano=2099, pagina=151, pagina_impressa=150, tipo="texto",
                regioes=[], texto="de 3 a 5 cm", pagina_oficial="", pontos=1.0)  # fmt: skip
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
])  # fmt: skip
def test_dose_de_agrotoxico(pergunta, esperado):
    assert pede_dose(pergunta) is esperado


def test_avisos_de_ano_regiao_e_numero():
    r = Resposta(encontrada=True, frases=[Frase(texto="Use de 3 a 7 cm.", fontes=[1])])
    saida = avisos("E no Paraná?", r, [trecho(ano=2008, regioes=["MS", "MT"])])
    assert len(saida) == 3
    assert (
        avisos(
            "E no Paraná?",
            Resposta(encontrada=True, frases=[Frase(texto="3 cm", fontes=[1])]),
            [trecho(regioes=["PR"])],
        )
        == []
    )
