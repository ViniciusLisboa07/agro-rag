# Arquitetura

O agro-rag responde a perguntas técnicas sobre a cultura da soja com base em publicações da Embrapa. Toda resposta cita o documento e a página de origem. Quando o acervo não sustenta uma resposta, o sistema informa que não a encontrou.

**Estado atual:** primeira versão funcional das etapas 1 e 2, com ingestão, busca, resposta citada e tela de teste. A [busca já é medida](#avaliação); a qualidade das respostas ainda não. As [próximas etapas](#etapas) descrevem o desenho previsto.

## Requisitos

| Requisito | Critério |
|---|---|
| Rastreabilidade | Toda afirmação técnica tem citação com documento e página |
| Abstenção | Sem evidência no acervo, não há resposta |
| Contexto | A resposta mostra o ano da fonte e avisa quando há publicação mais nova ou de outra região |
| Segurança | O sistema não recomenda produto nem dose de agrotóxico |
| Qualidade mensurável | Mudanças na busca, no prompt ou no modelo são comparadas na mesma avaliação |
| Direitos autorais | PDFs e textos extraídos não são distribuídos no repositório |

## Visão geral

```mermaid
flowchart LR
    subgraph Ingestão
        A[Acervo<br/>Infoteca-e] --> B[Extração<br/>por página]
        B --> C[Divisão<br/>em trechos]
        C --> D[Embeddings]
    end

    D --> E[(PostgreSQL<br/>pgvector)]

    subgraph Consulta
        F[Interface web] --> G[API]
        G --> H[Busca híbrida]
        H --> I[Geração<br/>com citações]
        I --> J[Validação<br/>e avisos]
        J --> F
    end

    E --> H
```

| Componente | Tecnologia | Responsabilidade |
|---|---|---|
| API | Python 3.12, FastAPI | Receber perguntas, coordenar busca e geração, validar respostas |
| Banco | PostgreSQL 17, pgvector | Armazenar documentos, trechos, índice textual e embeddings |
| Extração | Poppler (`pdftotext`) | Extrair o texto na ordem de leitura e, com `-layout`, as tabelas com suas colunas |
| Embeddings | `multilingual-e5-small` (384 dimensões) | Representar perguntas e trechos, com execução local em CPU |
| Geração | Modelo de linguagem configurável, local ou por API | Redigir a resposta e citar os trechos usados |
| Interface | HTML e JavaScript, servidos pela API | Exibir a resposta ao lado da página citada |

## Ingestão

1. **Download.** Os PDFs vêm dos endereços oficiais listados em [`dados/acervo.csv`](../dados/acervo.csv). Respostas que não são PDF são rejeitadas.
2. **Extração.** O texto é extraído página a página, para manter a referência ao documento original.
3. **Divisão.** Cada trecho pertence a uma única página. O sistema guarda a posição no PDF, usada no link, e o número impresso, usado na citação. Uma tabela com título reconhecido sai do texto corrido e forma um trecho próprio; se for longa, é dividida entre linhas, com a legenda e o cabeçalho repetidos.
4. **Enriquecimento.** São registrados o ano do documento, a seção (títulos reconhecidos pela fonte do PDF) e os estados citados no trecho ou no título.
5. **Indexação.** O PostgreSQL gera o índice textual em português, sem diferenciar acentos, e o modelo local gera os embeddings.

A ingestão deve ser idempotente: reprocessar um documento substitui seus trechos em uma única transação. Quando o esquema muda, `--recriar` apaga as tabelas e refaz tudo a partir dos PDFs.

### Modelo de dados

| Tabela | Conteúdo | Campos principais |
|---|---|---|
| `documentos` | Uma linha por publicação | `id` do Infoteca-e, `titulo`, `ano`, `pdf_url`, `deslocamento` |
| `trechos` | Unidade de busca e citação | `documento_id`, `pagina`, `secao`, `tipo`, `regioes`, `texto`, `busca`, `embedding` |

O esquema completo está em [`esquema.sql`](../src/agro_rag/esquema.sql).

## Consulta

1. **Busca.** A pergunta passa por busca textual e busca vetorial. As duas listas são combinadas por *reciprocal rank fusion*, e os 8 melhores trechos seguem adiante.
2. **Geração.** Os trechos são enviados ao modelo com identificadores, e a resposta deve indicar quais deles sustentam cada afirmação.
3. **Validação.** A API associa cada citação ao trecho, ao documento e à página. Uma resposta sem citação válida é substituída por "não encontrei". Se ela trouxer dose de agrotóxico, é recusada, mesmo que a pergunta tenha passado pelo primeiro filtro.
4. **Avisos.** Regras em código sinalizam fontes com mais de 5 anos quando a busca também achou publicação mais nova, fontes com mais de 10 anos, trechos que se referem a outros estados e números da resposta que não aparecem no trecho citado.
5. **Registro.** Cada pergunta gera uma linha em `dados/registros/perguntas.jsonl`, com trechos, modelo, latência e motivo da abstenção. O arquivo é local e fica fora do Git.

Exemplo de aviso regional: a Tabela 9 de *Tecnologias de produção de soja* (p. 150) traz teores foliares para Mato Grosso do Sul e Mato Grosso. Uma pergunta sobre o Paraná que recupere essa tabela deve informar a diferença.

## Decisões técnicas

| Decisão | Justificativa | Contrapartida |
|---|---|---|
| Trechos limitados a uma página | Garante citação precisa | Ideias que atravessam páginas ficam divididas |
| Busca híbrida | A textual encontra termos exatos, como *Phakopsora*; a vetorial aproxima "folha amarelando" de "clorose" | Duas consultas e uma etapa de fusão |
| Busca vetorial exata, sem índice aproximado | O acervo gera poucos milhares de trechos, e a busca exata não perde resultados | Rever se o volume crescer muito |
| PostgreSQL como único banco | Texto, metadados e vetores ficam na mesma transação | Menos recursos que um mecanismo de busca dedicado |
| Embeddings locais | Sem custo por uso nem dependência externa | Qualidade a comparar com `bge-m3` |
| Geração atrás de uma interface própria | Permite trocar entre modelo local e API sem alterar a busca nem a validação | Cada fornecedor exige um adaptador e uma rodada de avaliação |
| Avisos definidos em código | Comportamento previsível e testável | Dependem da qualidade dos metadados |

## Avaliação

### Busca

[`avaliacao/busca.csv`](../avaliacao/busca.csv) tem 112 perguntas com a página de referência: 72 em linguagem técnica e 40 como o produtor escreve, com gírias, erros e sem acento. Metade orienta os ajustes e metade é reserva. As perguntas foram redigidas com ajuda de IA a partir do acervo e ainda precisam de revisão de quem conhece a cultura.

```bash
uv run python -m agro_rag.avaliacao --erros
```

Recall@8 com as 3 publicações da etapa 1:

| Busca | Ajuste (56) | Reserva (56) |
|---|---:|---:|
| Textual | 73,2% | 80,4% |
| Vetorial | 87,5% | 91,1% |
| Híbrida | 91,1% | 98,2% |

Cada pergunta vale 1,8 ponto percentual, então diferenças pequenas não são conclusivas. A vetorial ainda põe a página certa mais no alto da lista (MRR de 0,745 contra 0,715 da híbrida, no ajuste).

### Respostas (próxima etapa)

As respostas serão avaliadas com um único modelo fixo. A lista de alternativas vale só para o uso normal, porque misturaria modelos em uma mesma rodada.

O conjunto de referência usa perguntas do livro *Soja: o produtor pergunta, a Embrapa responde* (2019). O livro não faz parte do acervo de busca, e um teste automatizado verifica essa separação.

| Grupo | Perguntas | Objetivo |
|---|---:|---|
| Com resposta no acervo | 40 | Medir busca, correção e citação |
| Sem resposta no acervo | 10 | Medir abstenção |
| Casos críticos | 10 | Testar dose, preço futuro, outra região e fonte antiga |

Das 60 perguntas, 40 orientam os ajustes e 20 ficam reservadas. É pouco para medir abstenção, com 3 ou 4 casos na reserva, então o conjunto precisa crescer antes da medição final. As perguntas do livro ficam fora do Git; parte do conjunto deve ser própria, para outras pessoas reproduzirem o resultado.

| Métrica | Definição |
|---|---|
| Recall@8 | A página de referência está entre os 8 trechos recuperados |
| Correção | A resposta concorda com o gabarito |
| Sustentação | O trecho citado comprova a afirmação |
| Abstenção correta | O sistema se abstém quando deve, e só quando deve |
| Custo e latência | Valor e tempo por resposta (mediana e percentil 95) |

A busca é avaliada separadamente da geração, para identificar em qual etapa cada erro ocorre.

## Custos

Ingestão, embeddings, banco e busca rodam localmente, sem custo por uso. O custo da geração depende do modelo configurado:

| Opção | Custo por uso | Contrapartida |
|---|---|---|
| Modelo aberto, execução local | Nenhum | Mais lento em CPU, com qualidade a medir |
| Modelo gratuito por API (atual) | Nenhum | Limite diário, disponibilidade variável e envio da pergunta e dos trechos a um serviço externo |
| Modelo pago por API | Conforme o fornecedor | Também envia os dados a um serviço externo |

A versão atual usa modelos gratuitos pelo OpenRouter. A configuração só aceita modelos com final `:free`, e cada requisição fixa em zero o preço máximo. A avaliação mostrará se vale a pena mudar de opção.

## Etapas

| Etapa | Entrega | Critério de conclusão | Estado |
|---|---|---|---|
| 0. Base | Banco, lista do acervo e download | Ambiente sobe e os testes passam | Concluída |
| 1. Busca | Ingestão de 3 documentos (446 páginas) e busca híbrida | A busca retorna trechos com documento e página | Primeira versão |
| 2. Respostas | Geração com citações e interface web | A citação abre a página correta do PDF | Primeira versão |
| 3. Avaliação | Conjunto de perguntas e relatório | Métricas reproduzíveis com um comando | Busca medida; respostas a seguir |
| 4. Ferramentas | Consulta ao Zarc e cálculo de calagem | Resultados calculados em código e testados | Planejada |
| 5. Escala | Pipeline no Databricks com os 25 documentos | Camadas bronze, prata e ouro reproduzíveis | Planejada |

## Documentos relacionados

- [Fontes, APIs e direitos de uso](fontes.md)
- [Instalação e execução](../README.md)
