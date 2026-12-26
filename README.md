# agro-rag

Assistente técnico de soja que responde com publicações da Embrapa, cita a página e admite quando não sabe.

![Pergunta sobre deficiência de potássio, com a resposta citada à esquerda e a página da publicação à direita](docs/imagens/tela.png)

<sub>Na imagem: <a href="https://www.infoteca.cnptia.embrapa.br/infoteca/handle/doc/1160226"><i>Tecnologias de manejo da fertilidade do solo e avaliação do estado nutricional da soja</i></a> (Embrapa Soja, Documentos 458, 2023). Fotos: Cesar de Castro e Ruan F. Firmano.</sub>

> **Em construção.** A primeira versão já responde com citações. A busca acha a página certa em 98% das 56 perguntas de reserva; a qualidade das respostas ainda não foi medida.

## Rodar

Precisa de [uv](https://docs.astral.sh/uv/), Docker e `pdftotext` e `pdftohtml` (pacote `poppler-utils`).

```bash
uv sync
cp .env.example .env                           # preencha a chave do OpenRouter
docker compose up -d --wait
uv run python -m agro_rag.ingestao --etapa 1   # baixa e processa 3 documentos; leva alguns minutos
uv run uvicorn agro_rag.api:app                # http://localhost:8000
```

Só são aceitos modelos gratuitos do OpenRouter. As perguntas e os trechos são enviados a esse serviço, então não digite dados pessoais.

Só a busca, sem modelo de linguagem: `uv run python -m agro_rag.busca "sua pergunta"`

Avaliação da busca: `uv run python -m agro_rag.avaliacao --erros`

Testes: `uv run pytest` e `uv run ruff check .`

Se o banco foi criado antes de uma mudança no esquema, rode a ingestão com `--recriar`.

Cada pergunta fica registrada em `dados/registros/`, só na sua máquina.

## Documentação

- [Arquitetura, etapas e avaliação](docs/arquitetura.md)
- [Fontes, APIs e direitos de uso](docs/fontes.md)

Projeto independente, sem vínculo com a Embrapa. Não substitui orientação de um engenheiro-agrônomo.
