# ADR 0005 — Adoção de arquitetura multicanal com WebChat

- **Status:** aceita
- **Data:** 2026-12-01

> Escrito originalmente como "ADR-002"; renumerado para seguir a sequência do repositório.

## Contexto

Inicialmente, o Nexora foi planejado para operar exclusivamente por meio do WhatsApp Cloud API.

Durante o planejamento do produto, identificou-se a oportunidade de incorporar um canal próprio
de atendimento por meio de um widget de chat instalável nos sites das empresas.

A inclusão desse canal permite demonstrar o funcionamento do produto sem depender de uma conta
externa do WhatsApp, além de ampliar as possibilidades de integração.

## Decisão

O Nexora adotará uma arquitetura multicanal, inicialmente contemplando:

- WhatsApp Cloud API.
- WebChat incorporável.

Os canais serão implementados por meio de adaptadores responsáveis pela comunicação externa e
normalização dos eventos.

Os serviços de conversas, mensagens, inteligência artificial, tickets e departamentos serão
compartilhados entre os canais.

O WebChat permitirá que visitantes iniciem conversas sem cadastro prévio, utilizando sessões
anônimas protegidas.

## Consequências positivas

- Menor acoplamento entre canais e regras de negócio.
- Reutilização do motor de IA.
- Centralização do atendimento.
- Demonstração pública mais simples.
- Facilidade para adicionar novos canais futuramente.

## Consequências e desafios

- Maior complexidade na modelagem de conversas e identidades.
- Necessidade de proteger sessões anônimas.
- Controle de domínios autorizados.
- Proteção contra spam e abuso.
- Gerenciamento de estados e eventos de diferentes canais.

## Alternativas consideradas

- Manter somente WhatsApp.
- Desenvolver chat interno entre atendentes.
- Criar apenas um simulador de IA dentro do painel.

## Justificativa

O WebChat incorporável apresenta maior alinhamento com a proposta comercial do Nexora e com os
objetivos de demonstração técnica do projeto.

## Implementação

**Modelo de dados.** `customers` é a pessoa; `channel_identities` liga o cliente a um
identificador externo por canal (número do WhatsApp, id do visitante do WebChat), único por
`(tenant, canal, identificador)`. `conversations` pertence a uma identidade, tem `channel`,
`status` (`open`/`closed`), `mode` (`bot`/`human`) e responsável. `messages` pertence à
conversa. Uma identidade tem no máximo uma conversa aberta; uma mensagem nova após o
encerramento abre outra conversa.

**Adaptadores.** O serviço de conversas recebe eventos já normalizados (`ingest_inbound`) e
envia respostas por um registro `canal → adaptador` (`deliver`). O adaptador do WhatsApp usa o
provedor configurado (Meta ou Datafy); o do WebChat só grava a mensagem, que o visitante
recebe por polling.

**Sessões anônimas.** Cada widget tem uma chave pública (ela fica no HTML do site, então só
identifica a empresa). Ao abrir o chat, o visitante recebe um token assinado (JWT do tipo
`visitor`) que dá acesso apenas à própria identidade, e o widget é revalidado a cada chamada.

**Domínios autorizados.** O chat roda num iframe servido pelo Nexora. A página do iframe envia
`Content-Security-Policy: frame-ancestors` com os domínios cadastrados no widget, então o
próprio navegador impede que outros sites o incorporem.

**Spam e abuso.** Limite de mensagens por visitante (contado no banco) e de sessões novas por
IP e widget (em memória, por processo; em produção com várias instâncias, mover para Redis).
Tamanho máximo de mensagem e de nome.
