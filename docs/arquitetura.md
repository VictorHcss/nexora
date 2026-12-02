# Arquitetura

## Visão geral

```mermaid
flowchart LR
    browser[Navegador] -->|cookie httpOnly| next[Next.js<br/>páginas + BFF /api/*]
    next -->|Bearer JWT| api[FastAPI<br/>monólito modular]
    api --> pg[(PostgreSQL)]
    wa[WhatsApp Cloud API · Meta] -->|webhook assinado| api
    api -->|envio| wa
    datafy[Datafy · opcional] <-.->|proxy da Cloud API| wa
    site[Site da empresa] -->|iframe /widget/key| next
    api -.->|Fase 4| gemini[Google Gemini]
```

O navegador nunca fala diretamente com o FastAPI nem vê o token (ver
[ADR 0003](adr/0003-autenticacao-e-papeis.md)).

## Backend

```
backend/app/
├── core/            # infraestrutura transversal
│   ├── config.py    # settings via variáveis de ambiente
│   ├── db.py        # Base declarativa e mixins (UUID, timestamps, TenantScoped)
│   ├── tenancy.py   # guarda de isolamento multi-tenant no ORM
│   ├── session.py   # engine e sessão por requisição
│   ├── context.py   # TenantContext + dependência require(Permission)
│   ├── security.py  # Argon2id e JWT
│   ├── errors.py    # erros de domínio → respostas HTTP
│   └── logging.py   # logs JSON com request_id
├── modules/
│   ├── auth/        # cadastro, login, /me, papéis e permissões
│   ├── tenants/     # dados da empresa atual
│   ├── users/       # usuários e memberships
│   ├── departments/ # departamentos da empresa
│   ├── audit/       # trilha de auditoria
│   ├── conversations/ # clientes, identidades, conversas, mensagens (multicanal)
│   ├── webchat/     # widgets, sessões de visitante, adaptador do chat do site
│   └── whatsapp/    # provedores (Meta, Datafy), webhook, adaptador do WhatsApp
└── main.py          # composição da aplicação
```

### Ciclo de uma requisição autenticada

```mermaid
sequenceDiagram
    participant B as Navegador
    participant N as Next.js BFF
    participant F as FastAPI
    participant D as PostgreSQL
    B->>N: PATCH /api/backend/departments/{id} (cookie)
    N->>N: valida Origin, lê cookie
    N->>F: PATCH /api/v1/departments/{id} (Bearer)
    F->>F: decodifica JWT (sub, tid)
    F->>D: membership + tenant ativos? (único acesso sem filtro de tenant)
    F->>F: bind_tenant(sessão, tid) · checa permissão
    F->>D: SELECT ... WHERE id = :id AND tenant_id = :tid (injetado pela guarda)
    F->>D: UPDATE + INSERT audit_logs (mesma transação)
    F-->>N: 200 JSON
    N-->>B: 200 JSON
```

## Modelo de dados

### Implementado (Fase 1)

```mermaid
erDiagram
    tenants ||--o{ memberships : possui
    users ||--o{ memberships : participa
    tenants ||--o{ departments : possui
    tenants ||--o{ audit_logs : registra
    users |o--o{ audit_logs : "executou"

    tenants {
        uuid id PK
        string name
        string slug UK
        bool is_active
    }
    users {
        uuid id PK
        string email UK
        string full_name
        string password_hash
        bool is_active
    }
    memberships {
        uuid id PK
        uuid tenant_id FK
        uuid user_id FK
        string role "owner | admin | agent"
        bool is_active
    }
    departments {
        uuid id PK
        uuid tenant_id FK
        string name "único por tenant"
        string description
        bool is_active
    }
    audit_logs {
        uuid id PK
        uuid tenant_id FK
        uuid actor_user_id FK
        string action
        string entity_type
        uuid entity_id
        jsonb details
    }
```

Restrições relevantes: `uq_memberships_tenant_id_user_id`, `uq_departments_tenant_id_name`,
`ON DELETE CASCADE` a partir de `tenants`, índices em todo `tenant_id`.

### Fluxo de uma mensagem recebida (Fase 2)

```mermaid
sequenceDiagram
    participant C as Cliente (WhatsApp)
    participant D as Meta
    participant F as FastAPI
    participant P as PostgreSQL
    C->>D: "Bom dia, meu pedido já saiu?"
    D->>F: POST /webhooks/meta/{webhook_key} (X-Hub-Signature-256)
    F->>P: integração pela webhook_key (sem filtro de tenant)
    F->>F: valida HMAC com o app secret da integração
    F->>F: bind_tenant(tenant da integração)
    F->>P: INSERT webhook_events ... ON CONFLICT DO NOTHING
    F-->>D: 200 (antes de processar)
    F->>P: background: INSERT messages, evento → processed
```

### Modelo multicanal (Fase 3)

```mermaid
erDiagram
    customers ||--o{ channel_identities : "aparece como"
    channel_identities ||--o{ conversations : abre
    conversations ||--o{ messages : contém
    memberships |o--o{ conversations : "responsável"
    tenants ||--o{ webchat_widgets : publica

    channel_identities {
        uuid id PK
        string channel "whatsapp | webchat"
        string external_id "número ou id do visitante"
        string display_name
    }
    conversations {
        uuid id PK
        string status "open | closed"
        string mode "bot | human"
        uuid assigned_membership_id FK
        timestamptz last_message_at
    }
    messages {
        uuid id PK
        uuid conversation_id FK
        string direction "inbound | outbound"
        string sender_type "customer | agent | bot"
        string provider_message_id UK
        string status
    }
    webchat_widgets {
        uuid id PK
        string public_key UK
        jsonb allowed_origins
    }
```

`(tenant, channel, external_id)` é único em `channel_identities`, e um índice único parcial
(`WHERE status = 'open'`) garante no máximo uma conversa aberta por identidade.

### Implementado na Fase 2

`whatsapp_integrations` (um número por empresa, provedor `meta` ou `datafy`,
`phone_number_id` e `webhook_key` únicos globais, token e segredo criptografados), `webhook_events` (único por `provider` + `external_id`) e
`messages` (na Fase 3, ligadas a conversas).

### Planejado (Fases 4–5)

Todas as entidades abaixo serão `TenantScoped`.

```mermaid
erDiagram
    tenants ||--o{ whatsapp_integrations : configura
    whatsapp_integrations ||--o{ webhook_events : recebe
    tenants ||--o{ customers : atende
    customers ||--o{ conversations : inicia
    conversations ||--o{ messages : contém
    messages ||--o{ intents : "interpretada em"
    intents |o--o| tickets : gera
    departments ||--o{ tickets : recebe
    tickets ||--o{ assignments : "atribuído via"
    memberships ||--o{ assignments : responsável
    conversations ||--o{ ai_executions : registra

    whatsapp_integrations {
        uuid id PK
        string phone_number_id UK "resolve o tenant do webhook"
        string access_token_encrypted
        string app_secret_encrypted
    }
    webhook_events {
        uuid id PK
        string provider_event_id UK "idempotência"
        jsonb payload
        string status
    }
    customers {
        uuid id PK
        string phone "único por tenant"
        string name
    }
    conversations {
        uuid id PK
        uuid customer_id FK
        string status "bot | human | closed"
        uuid assigned_membership_id FK
    }
    messages {
        uuid id PK
        uuid conversation_id FK
        string direction "inbound | outbound"
        string provider_message_id UK
        text body
    }
    intents {
        uuid id PK
        uuid message_id FK
        string category
        float confidence
        jsonb entities
    }
    tickets {
        uuid id PK
        uuid conversation_id FK
        uuid department_id FK
        string priority
        string status
    }
    ai_executions {
        uuid id PK
        string model
        jsonb input
        jsonb output
        string outcome "ok | invalid | timeout"
    }
```
