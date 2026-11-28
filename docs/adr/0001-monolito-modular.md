# ADR 0001 — Monólito modular

- **Status:** aceita
- **Data:** 2026-11-27

## Contexto

O Nexora é um MVP desenvolvido por uma pessoa, com domínio ainda em descoberta
(atendimento, IA, tickets, WhatsApp). Microsserviços trariam custo de rede, deploy,
observabilidade e consistência distribuída sem benefício nesta escala.

## Decisão

Um único backend FastAPI, organizado em módulos de domínio em `backend/app/modules/`
(`auth`, `tenants`, `users`, `departments`, `audit`, e futuramente `whatsapp`,
`conversations`, `ai`, `tickets`). Cada módulo tem `models.py`, `schemas.py`,
`service.py` e `router.py`:

- **router** — HTTP apenas: validação de entrada, dependências de autorização, códigos de status.
- **service** — regras de negócio; não conhece HTTP, lança erros de domínio (`app/core/errors.py`).
- **models / schemas** — persistência (SQLAlchemy) e contratos de API (Pydantic) separados.

Infraestrutura transversal fica em `app/core/` (configuração, sessão, segurança,
isolamento de tenant, logs).

## Consequências

- Deploy, testes e transações simples (uma base, um processo).
- Fronteiras de módulo são convenção, não rede: é preciso disciplina para que módulos
  conversem por `service`, não acessando modelos uns dos outros livremente.
- Se um módulo precisar escalar separadamente (ex.: processamento de webhooks), ele pode
  ser extraído para um worker sem reescrever o domínio.
