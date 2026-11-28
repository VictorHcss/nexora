# ADR 0002 — Multi-tenancy com banco compartilhado e guarda no ORM

- **Status:** aceita
- **Data:** 2026-11-27

## Contexto

Todas as empresas (tenants) compartilham o mesmo banco PostgreSQL. O briefing exige que
nenhuma consulta ignore o contexto da empresa, que o tenant venha da identidade
autenticada e nunca de um `tenant_id` enviado pelo cliente, e que haja testes de isolamento.

Filtrar `tenant_id` manualmente em cada query é frágil: basta um esquecimento para vazar dados.

## Decisão

1. **Coluna `tenant_id`** (FK para `tenants`, indexada, `NOT NULL`) em toda entidade que
   pertence a uma empresa, via o mixin `TenantScoped` (`app/core/db.py`).
2. **Tenant derivado do token.** O JWT carrega `sub` (usuário) e `tid` (tenant). A cada
   requisição, `get_context` (`app/core/context.py`) revalida no banco que a membership,
   o usuário e a empresa continuam ativos. Nenhum endpoint aceita `tenant_id` no corpo.
3. **Guarda automática no ORM** (`app/core/tenancy.py`), ligada à sessão da requisição:
   - `do_orm_execute` injeta `tenant_id = :tenant` em todo SELECT/UPDATE/DELETE que envolve
     um modelo `TenantScoped` (inclusive joins e lazy loads), com `with_loader_criteria`.
   - **Falha fechada:** consultar um modelo `TenantScoped` sem tenant vinculado lança
     `TenantContextMissing`. Exceções exigem `execution_options(skip_tenant_filter=True)`
     explícito — hoje usado só no login e na resolução da membership.
   - `before_flush` preenche o `tenant_id` de registros novos e rejeita gravações em outro
     tenant ou mudança de `tenant_id` (`CrossTenantWrite`).
   - Uma sessão vinculada a um tenant não pode ser revinculada a outro.
4. **Recursos de outro tenant respondem 404**, indistinguível de um id inexistente.
5. **Testes de isolamento** em `backend/tests/test_tenant_isolation.py` cobrem API e guarda do ORM.

## Row-Level Security (avaliada, adiada)

RLS no PostgreSQL seria uma segunda camada independente da aplicação. Foi avaliada e
**adiada para a Fase 6**, porque exige:

- um papel de banco sem `BYPASSRLS` e sem ser dono das tabelas para a aplicação (o
  superusuário do container ignora RLS), separado do papel de migração;
- `SET LOCAL app.tenant_id` por transação, compatível com o pool de conexões;
- políticas especiais para os fluxos que cruzam tenants por definição (login).

A guarda do ORM já centraliza a regra em um ponto, e os testes garantem o comportamento.
Quando houver processamento assíncrono (webhooks, IA), RLS passa a valer mais, pois mais
código acessará o banco fora do ciclo de requisição.

## Consequências

- Serviços escrevem queries naturais (`select(Department)`), e o isolamento é aplicado mesmo
  se o desenvolvedor esquecer o filtro.
- SQL bruto (`text(...)`) **não** passa pela guarda; deve ser evitado em código de domínio.
- Workers futuros (webhooks do WhatsApp) deverão vincular o tenant a partir do número de
  telefone validado da integração, antes de qualquer consulta.
