# Arquitetura

## Visão geral

```mermaid
flowchart LR
    browser[Navegador] -->|cookie httpOnly| next[Next.js<br/>páginas + BFF /api/*]
    next -->|Bearer JWT| api[FastAPI<br/>monólito modular]
    api --> pg[(PostgreSQL)]
    wa[WhatsApp Cloud API] -.->|webhook · Fase 2| api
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
│   └── audit/       # trilha de auditoria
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

### Planejado (Fases 2–5)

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
