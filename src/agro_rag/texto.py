"""Funções de texto usadas na ingestão e na consulta."""

import re
import unicodedata

ESTADOS = {
    "Acre": "AC", "Alagoas": "AL", "Amapá": "AP", "Amazonas": "AM", "Bahia": "BA", "Ceará": "CE",
    "Distrito Federal": "DF", "Espírito Santo": "ES", "Goiás": "GO", "Maranhão": "MA",
    "Mato Grosso": "MT", "Mato Grosso do Sul": "MS", "Minas Gerais": "MG", "Pará": "PA",
    "Paraíba": "PB", "Paraná": "PR", "Pernambuco": "PE", "Piauí": "PI", "Rio de Janeiro": "RJ",
    "Rio Grande do Norte": "RN", "Rio Grande do Sul": "RS", "Rondônia": "RO", "Roraima": "RR",
    "Santa Catarina": "SC", "São Paulo": "SP", "Sergipe": "SE", "Tocantins": "TO",
}  # fmt: skip


def sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c))


# Sem acento, "Pará" vira a preposição "para", e "acre" também é medida de área.
AMBIGUOS = {"Pará", "Acre"}
_SIGLAS = {sem_acento(nome).lower(): sigla for nome, sigla in ESTADOS.items()}
# Os nomes longos vêm antes para "Mato Grosso do Sul" não contar como "Mato Grosso".
_LONGOS_ANTES = sorted(
    (sem_acento(n).lower() for n in ESTADOS if n not in AMBIGUOS), key=len, reverse=True
)
_NOMES = re.compile(rf"\b({'|'.join(_LONGOS_ANTES)})\b")
_NOMES_AMBIGUOS = re.compile(r"\b(Pará|PARÁ|pará|Acre|ACRE)\b|\b(?:no|do) (para|acre)\b(?! )")
# Só as siglas de estados produtores: "SE", "AM" e "AL" maiúsculas costumam ser outra coisa.
_PRODUTORES = "MS|MT|PR|RS|SC|GO|MG|SP|BA|TO|MA|PI|RO|PA|DF|RR"
_SIGLA = re.compile(rf"\b({_PRODUTORES})\b")
_SIGLA_MINUSCULA = re.compile(rf"\b(?:no|na|em|do|de) ({_PRODUTORES.lower()})\b")


def regioes(texto: str) -> list[str]:
    """UFs citadas, com ou sem acento e em maiúsculas ou minúsculas."""
    texto = unicodedata.normalize("NFC", " ".join(texto.split()))  # o nome pode quebrar de linha
    simples = sem_acento(texto).lower()
    achadas = set(_SIGLA.findall(texto))
    achadas |= {s.upper() for s in _SIGLA_MINUSCULA.findall(simples)}
    achadas |= {_SIGLAS[n] for n in _NOMES.findall(simples)}
    for a, b in _NOMES_AMBIGUOS.findall(texto.rstrip(" ?.!")):
        achadas.add(_SIGLAS[sem_acento(a or b).lower()])
    return sorted(achadas)
