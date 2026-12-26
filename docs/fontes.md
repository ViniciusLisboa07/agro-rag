# Fontes

Consultadas em 25/12/2026.

## O que entra na busca

25 publicações da Embrapa Soja (1.564 páginas), em [`dados/acervo.csv`](../dados/acervo.csv). Todas têm texto extraível, sem precisar de OCR.

Ficaram de fora: anais e resumos de eventos, atas, boletins do tempo e catálogos de cultivares, que vencem a cada safra.

**Etapa 1:** *Tecnologias de produção de soja* (2020, 348 p.), *Tecnologias de manejo da fertilidade do solo* (2023, 77 p.) e *Monitoramento da ferrugem, safra 2024/2025* (2025, 21 p.).

## APIs e dados

| Fonte | Para quê | Uso aqui |
|---|---|---|
| [Infoteca-e, OAI-PMH](https://www.infoteca.cnptia.embrapa.br/infoteca/interoperabilidade.jsp) | Metadados das publicações, sem cadastro | Sim. A Embrapa Soja é o conjunto `com_item_35`, com 1.563 itens |
| [Zarc, tábua de risco](https://dados.agricultura.gov.br/dataset/tabua-de-risco-zoneamento-agricola-de-risco-climatico) | Risco de plantio por município, solo e ciclo | Etapa 4. CSV aberto (CC BY), cerca de 264 MB na safra 2026/2027 |
| [Responde Agro](https://www.agroapi.cnptia.embrapa.br/portal/assets/docs/respondeagro.pdf) | Busca na coleção 500 Perguntas | Só na avaliação. Exige cadastro na AgroAPI |
| [Agritec](https://www.agroapi.cnptia.embrapa.br/portal/assets/docs/agritec.pdf) | Adubação, plantio e produtividade | Não. O plano gratuito é limitado, e o Zarc aberto cobre o plantio |
| Agrofit | Agrotóxicos registrados | Não. O assistente não recomenda produto nem dose |

## Direitos

- O Infoteca-e publica o acervo em [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/): com crédito, sem uso comercial e sem obras derivadas.
- Vários PDFs também trazem "Todos os direitos reservados".

Por isso, este repositório guarda **só a lista e os links**. PDFs, textos extraídos e perguntas do livro ficam fora do Git. A tela mostra trechos curtos, com crédito e link para o original. A única exceção é a captura de tela do README, que mostra uma página com os devidos créditos. Antes de abrir uma versão pública na internet, pedir autorização à Embrapa.

Projeto independente, sem vínculo com a Embrapa. Não substitui orientação de um engenheiro-agrônomo.
