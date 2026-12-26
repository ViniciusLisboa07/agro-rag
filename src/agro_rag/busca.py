"""Busca híbrida: palavras e sentido, unidas por posição.

uv run python -m agro_rag.busca "qual a profundidade de semeadura?"
"""

import sys
from dataclasses import dataclass

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import class_row

from agro_rag import embeddings
from agro_rag.config import config

MODOS = ("textual", "vetorial", "hibrida")

SQL = """
WITH consulta AS (
  SELECT replace(
    plainto_tsquery('portuguese', normalizar(%(pergunta)s))::text, '&', '|'
  )::tsquery AS q
), textual AS (
  SELECT id, row_number() OVER (ORDER BY ts_rank_cd(busca, q, 1) DESC, id) AS posicao
  FROM trechos, consulta WHERE busca @@ q ORDER BY posicao LIMIT 30
), vetorial AS (
  SELECT id, row_number() OVER (ORDER BY embedding <=> %(vetor)s, id) AS posicao
  FROM trechos ORDER BY posicao LIMIT 30
), fusao AS (
  SELECT id, sum(1.0 / (60 + posicao)) AS pontos
  FROM (
    SELECT * FROM textual WHERE %(modo)s <> 'vetorial'
    UNION ALL
    SELECT * FROM vetorial WHERE %(modo)s <> 'textual'
  ) AS listas
  GROUP BY id ORDER BY pontos DESC, id LIMIT %(limite)s
)
SELECT t.id, t.documento_id, d.titulo, d.ano, t.pagina,
       CASE WHEN t.pagina > d.deslocamento THEN t.pagina - d.deslocamento ELSE t.pagina END
         AS pagina_impressa, t.secao, t.tipo, t.regioes, t.texto,
       d.pagina_oficial, f.pontos::float AS pontos
FROM fusao f JOIN trechos t USING (id) JOIN documentos d ON d.id = t.documento_id
ORDER BY f.pontos DESC, t.id
"""


@dataclass(frozen=True)
class Resultado:
    id: int
    documento_id: str
    titulo: str
    ano: int
    pagina: int  # posição no arquivo PDF, usada no link
    pagina_impressa: int  # número que o leitor vê na página, usado na citação
    secao: str
    tipo: str
    regioes: list[str]
    texto: str
    pagina_oficial: str
    pontos: float


def buscar(pergunta: str, limite: int = 8, modo: str = "hibrida") -> list[Resultado]:
    vetor = embeddings.da_pergunta(pergunta)
    with psycopg.connect(config.banco_url, connect_timeout=3) as conexao:
        register_vector(conexao)
        with conexao.cursor(row_factory=class_row(Resultado)) as cursor:
            parametros = {"pergunta": pergunta, "vetor": vetor, "limite": limite, "modo": modo}
            return cursor.execute(SQL, parametros).fetchall()


if __name__ == "__main__":
    for r in buscar(" ".join(sys.argv[1:])):
        print(
            f"{r.pontos:.4f} p.{r.pagina_impressa:<4}{r.tipo:7} {r.titulo[:45]} | {r.texto[:110]!r}"
        )
