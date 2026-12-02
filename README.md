# Nexora

Plataforma SaaS B2B de **atendimento inteligente**: interpreta mensagens recebidas pelo
WhatsApp com IA, identifica intenções, cria tickets e encaminha cada solicitação ao
departamento certo, com transferência para atendimento humano quando necessário.

> **Status:** Fases 1 a 3 concluídas. Empresas, autenticação, papéis, departamentos,
> auditoria e isolamento multi-tenant; central de conversas **multicanal** com WhatsApp
> (API oficial, Meta direta ou [Datafy](https://datafyapi.com.br)) e **chat para sites**
> (WebChat). IA e tickets estão nas próximas fases.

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
- **Webhook do WhatsApp assinado e idempotente.** HMAC-SHA256 validado com o segredo da
  integração, reenvios processados uma única vez e resposta antes do processamento. Dois
  provedores oficiais (Meta direta e Datafy) atrás de uma mesma interface. Credenciais de
  cada empresa criptografadas no banco.
  → [ADR 0004](docs/adr/0004-provedores-whatsapp.md)
- **Multicanal de verdade.** WhatsApp e WebChat são adaptadores; conversas, clientes e
  atendimento são compartilhados. Identidades por canal, uma conversa aberta por identidade
  (índice único parcial), atendente que responde assume a conversa e a automação silencia.
  → [ADR 0005](docs/adr/0005-arquitetura-multicanal-webchat.md)
- **Chat embutível seguro.** Uma linha de `<script>` no site do cliente; o chat roda num
  iframe com `Content-Security-Policy: frame-ancestors` por widget (o navegador bloqueia sites
  não autorizados), sessão anônima com token próprio e limites contra spam.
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
| `ENCRYPTION_KEY` | backend | Chave Fernet que criptografa tokens e segredos dos provedores |
| `META_GRAPH_VERSION` | backend | Versão da Graph API da Meta (padrão `v23.0`) |
| `DATAFY_BASE_URL` | backend | URL da API da Datafy (padrão `https://cloud.datafyapi.com.br`) |
| `LOG_LEVEL` | backend | `DEBUG`, `INFO`, `WARNING`... |
| `TEST_DATABASE_URL` | testes | Banco usado pelo pytest (padrão `nexora_test` em `localhost:5434`) |
| `BACKEND_URL` | frontend | URL do FastAPI, usada só pelo servidor Next.js |

## Conectando o WhatsApp

O Nexora usa a API oficial do WhatsApp, direto na Meta (padrão, gratuito no MVP) ou pela
[Datafy](https://datafyapi.com.br) (parceira da Meta, paga). Os dois precisam que a internet
alcance o backend por HTTPS. Em desenvolvimento, use um túnel:

```bash
cloudflared tunnel --url http://localhost:8000
```

### Meta direta (recomendado)

1. Em [developers.facebook.com/apps](https://developers.facebook.com/apps), crie um app do
   tipo **Empresa** e adicione o produto **WhatsApp**.
2. Em **WhatsApp → Configuração da API**: copie o **phone number ID** do número de teste e o
   **token de acesso** (o temporário dura 24 h; para uso contínuo, gere um token de usuário do
   sistema no Business Manager). Na lista **Para**, cadastre os números que vão receber
   mensagens (até 5).
3. Em **Configurações do app → Básico**, copie a **chave secreta do app**.
4. No Nexora, como proprietário ou administrador, abra **Canais**, escolha **Meta** e
   preencha os dados. O Nexora mostra a URL do webhook e um token de verificação.
5. Em **WhatsApp → Configuração → Webhook**, cole `https://<url-do-túnel>` + a URL mostrada e
   o token de verificação, salve e **assine o campo `messages`**.
6. Mande uma mensagem do seu celular para o número de teste: ela aparece em
   **Conversas**, e dá para responder.

### Datafy

1. Conecte o número no painel da Datafy e copie o token `sk_live_…`, o **phone number ID** e o
   segredo do webhook `whsec_…`.
2. No Nexora, escolha **Datafy** e preencha os dados.
3. Na aba **Webhooks** do número na Datafy, cadastre
   `https://<url-do-túnel>/api/v1/webhooks/datafy` com o evento `messages`.

Pela regra da Meta, respostas em texto livre só são aceitas até 24 horas depois da última
mensagem do cliente. Fora dessa janela a mensagem aparece como "Falhou" (erro 131047).

## Chat do site (WebChat)

1. Em **Canais → Chat do site**, crie um widget e informe os sites autorizados
   (ex.: `https://www.minhaloja.com.br`).
2. Copie a linha de `<script>` mostrada e cole antes do `</body>` do site.
3. Para testar sem site próprio, clique em **Testar na página demo**: abre
   `http://localhost:3000/demo?key=…`, uma loja fictícia com o chat instalado.
4. As mensagens chegam em **Conversas**, junto com as do WhatsApp.

## Testes

```bash
cd backend && pytest          # requer o PostgreSQL do compose rodando
cd frontend && npm test
```

O backend tem 77 testes, incluindo `tests/test_tenant_isolation.py` (listagens, acesso
por id, atualização e exclusão entre empresas, `tenant_id` forjado no corpo e a guarda
do ORM em si) e `tests/test_whatsapp.py` (assinatura, replay, webhooks duplicados,
roteamento do webhook para a empresa certa, falhas do provedor e status fora de ordem),
`tests/test_conversations.py` (ciclo de vida, assumir/transferir/encerrar, isolamento) e
`tests/test_webchat.py` (sessões anônimas, visitante só vê a própria conversa, tokens de
visitante e de equipe não se misturam, limites de mensagens e sessões). O CI (`.github/workflows/ci.yml`) roda lint, formatação, testes e build.

## API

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
| GET | `/conversations?status=&channel=&mine=` | `messages:read` |
| GET | `/conversations/{id}`, `/conversations/{id}/messages` | `messages:read` |
| POST | `/conversations/{id}/messages`, `/assign`, `/close` | `messages:send` |
| POST | `/conversations/whatsapp` (iniciar por número) | `messages:send` |
| GET / PUT / DELETE | `/whatsapp/integration` | `channels:manage` |
| GET / POST / PUT / DELETE | `/webchat/widgets` | `channels:manage` |
| GET | `/webchat/public/{key}/config` | pública |
| POST | `/webchat/public/{key}/sessions` | pública, com limite por IP e por widget |
| GET / POST | `/webchat/visitor/messages` | token de visitante (`X-Visitor-Token`) |
| GET / POST | `/webhooks/meta/{webhook_key}` | pública: handshake da Meta e mensagens (assinatura HMAC) |
| POST | `/webhooks/datafy` | pública, autenticada por assinatura HMAC |

## Documentação

- [Arquitetura, fluxo de requisição e modelo de dados](docs/arquitetura.md)
- [ADR 0001 — Monólito modular](docs/adr/0001-monolito-modular.md)
- [ADR 0002 — Multi-tenancy com banco compartilhado](docs/adr/0002-multi-tenancy-banco-compartilhado.md)
- [ADR 0003 — Autenticação e papéis](docs/adr/0003-autenticacao-e-papeis.md)
- [ADR 0004 — Provedores de WhatsApp (Meta e Datafy)](docs/adr/0004-provedores-whatsapp.md)
- [ADR 0005 — Arquitetura multicanal com WebChat](docs/adr/0005-arquitetura-multicanal-webchat.md)
