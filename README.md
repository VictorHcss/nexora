# Nexora

Plataforma SaaS B2B de **atendimento inteligente**: interpreta mensagens recebidas pelo
WhatsApp com IA, identifica intenções, cria tickets e encaminha cada solicitação ao
departamento certo, com transferência para atendimento humano quando necessário.

> **Status:** Fase 1 (Fundação) concluída. Empresas, autenticação, usuários com papéis,
> departamentos, auditoria e isolamento multi-tenant testado. WhatsApp, IA e tickets
> estão nas próximas fases ([roteiro](#roteiro)).

## Stack

| Camada | Tecnologias |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic |
| Banco | PostgreSQL 17 |
| Frontend | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS 4 |
| Testes | Pytest (backend, contra PostgreSQL real), Vitest (frontend) |
| Infra | Docker Compose, GitHub Actions |

## Destaques técnicos

- **Isolamento multi-tenant no ORM, com falha fechada.** Toda query em entidade de empresa
  recebe `tenant_id` automaticamente; consultar sem tenant vinculado lança erro; gravações
  em outro tenant são bloqueadas. O tenant vem só do token. → [ADR 0002](docs/adr/0002-multi-tenancy-banco-compartilhado.md)
- **Token fora do alcance do JavaScript.** O Next.js atua como BFF e guarda o JWT em cookie
  `httpOnly`; o navegador nunca fala com o FastAPI diretamente. → [ADR 0003](docs/adr/0003-autenticacao-e-papeis.md)
- **Autorização revalidada a cada requisição.** Desativar um usuário corta o acesso
  imediatamente, mesmo com token válido.
- **Auditoria transacional.** Operações sensíveis gravam `audit_logs` na mesma transação da mudança.
- **Migrações testadas.** A suíte de testes monta o banco pelas migrações do Alembic.
- **Logs JSON** com `request_id` propagado no header `x-request-id`.

## Como rodar

Pré-requisitos: Docker. Para desenvolvimento local fora do Docker: Python 3.12+ e Node 22+.

### Tudo com Docker

```bash
cp .env.example .env        # e troque JWT_SECRET
docker compose up --build
```

- Frontend: http://localhost:3000
- API e documentação interativa (OpenAPI): http://localhost:8000/docs

O PostgreSQL fica exposto em `localhost:5434` (porta escolhida para não conflitar com
outras instâncias locais).

### Desenvolvimento local

```bash
docker compose up -d db

# Backend
cd backend
python -m venv .venv
.venv/Scripts/activate      # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -e ".[dev]"
cp ../.env .env
alembic upgrade head
uvicorn app.main:app --reload

# Frontend (outro terminal)
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

## Variáveis de ambiente

| Variável | Onde | Descrição |
|---|---|---|
| `DATABASE_URL` | backend | URL SQLAlchemy do PostgreSQL (`postgresql+psycopg://...`) |
| `JWT_SECRET` | backend | Segredo de assinatura dos tokens, mínimo 32 caracteres |
| `ACCESS_TOKEN_TTL_MINUTES` | backend | Validade do token (padrão 60) |
| `CORS_ORIGINS` | backend | Lista JSON de origens permitidas |
| `LOG_LEVEL` | backend | `DEBUG`, `INFO`, `WARNING`... |
| `TEST_DATABASE_URL` | testes | Banco usado pelo pytest (padrão `nexora_test` em `localhost:5434`) |
| `BACKEND_URL` | frontend | URL do FastAPI, usada só pelo servidor Next.js |

## Testes

```bash
cd backend && pytest          # requer o PostgreSQL do compose rodando
cd frontend && npm test
```

O backend tem 28 testes, incluindo `tests/test_tenant_isolation.py`: listagens, acesso
por id, atualização e exclusão entre empresas, `tenant_id` forjado no corpo e a guarda
do ORM em si. O CI (`.github/workflows/ci.yml`) roda lint, formatação, testes e build.

## API (Fase 1)

Todas as rotas ficam sob `/api/v1`. A referência completa está em `/docs`.

| Método | Rota | Permissão |
|---|---|---|
| POST | `/auth/register` | pública: cria empresa, proprietário e 4 departamentos padrão |
| POST | `/auth/login` | pública |
| GET | `/auth/me` | autenticado |
| GET / PATCH | `/tenant` | `tenant:read` / `tenant:manage` |
| GET / POST | `/users` | `users:read` / `users:manage` |
| GET / PATCH | `/users/{membership_id}` | `users:read` / `users:manage` |
| GET / POST | `/departments` | `departments:read` / `departments:manage` |
| GET / PATCH / DELETE | `/departments/{id}` | `departments:read` / `departments:manage` |
| GET | `/audit-logs` | `audit:read` |

## Documentação

- [Arquitetura, fluxo de requisição e modelo de dados](docs/arquitetura.md)
- [ADR 0001 — Monólito modular](docs/adr/0001-monolito-modular.md)
- [ADR 0002 — Multi-tenancy com banco compartilhado](docs/adr/0002-multi-tenancy-banco-compartilhado.md)
- [ADR 0003 — Autenticação e papéis](docs/adr/0003-autenticacao-e-papeis.md)

## Roteiro

- [x] **Fase 1 — Fundação:** autenticação, empresas, usuários, departamentos, isolamento
- [ ] **Fase 2 — WhatsApp:** webhook verificado, envio/recebimento, idempotência
- [ ] **Fase 3 — Conversas:** clientes, histórico, central de atendimento
- [ ] **Fase 4 — IA:** Gemini com saídas estruturadas, múltiplas intenções, fallback
- [ ] **Fase 5 — Tickets:** encaminhamento por departamento, atendimento humano
- [ ] **Fase 6 — Qualidade:** RLS, rate limiting, testes ampliados, deploy
