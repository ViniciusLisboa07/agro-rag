CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Texto sem acento, para "potassio" encontrar "potássio". O radicalizador do português precisa
-- do acento em algumas terminações e nas palavras vazias, então elas voltam à forma correta.
-- É IMMUTABLE para poder gerar a coluna de busca; o dicionário do unaccent é fixo.
CREATE OR REPLACE FUNCTION normalizar(texto text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
  SELECT regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(
    public.unaccent('public.unaccent'::regdictionary, lower(texto)),
    'cao\M', 'ção', 'g'),
    'coes\M', 'ções', 'g'),
    'ancia(s?)\M', 'ância\1', 'g'),
    'encia(s?)\M', 'ência\1', 'g'),
    '\mnao\M', 'não', 'g'),
    '\msao\M', 'são', 'g'),
    '\m(tamb)em\M', '\1ém', 'g')
$$;

CREATE TABLE documentos (
  id            text PRIMARY KEY,          -- número no Infoteca-e
  titulo        text NOT NULL,
  serie         text NOT NULL DEFAULT '',
  ano           int  NOT NULL,             -- alimenta o aviso de "documento antigo"
  paginas       int  NOT NULL,
  pagina_oficial text NOT NULL,
  pdf_url       text NOT NULL,
  deslocamento  int  NOT NULL DEFAULT 0    -- posição no PDF menos o número impresso na página
);

-- Um trecho nunca atravessa páginas: é isso que garante a citação correta.
CREATE TABLE trechos (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  documento_id text NOT NULL REFERENCES documentos ON DELETE CASCADE,
  pagina       int  NOT NULL CHECK (pagina > 0),
  ordem        int  NOT NULL,
  secao        text NOT NULL DEFAULT '', -- títulos abertos, do maior para o menor
  tipo         text NOT NULL DEFAULT 'texto' CHECK (tipo IN ('texto', 'tabela')),
  regioes      text[] NOT NULL DEFAULT '{}', -- UFs citadas no trecho, ex.: {MS,MT}
  texto        text NOT NULL,
  busca        tsvector GENERATED ALWAYS AS (to_tsvector('portuguese', normalizar(secao || ' ' || texto))) STORED,
  embedding    vector(384),                  -- multilingual-e5-small
  UNIQUE (documento_id, pagina, ordem)
);

CREATE INDEX trechos_busca ON trechos USING gin (busca);
-- Sem índice vetorial de propósito: com poucos milhares de trechos, a busca exata é rápida e não perde resultado.
