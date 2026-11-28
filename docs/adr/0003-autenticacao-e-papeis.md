# ADR 0003 — Autenticação JWT via BFF e papéis fixos

- **Status:** aceita
- **Data:** 2026-11-27

## Decisão

**Autenticação.** Senhas com Argon2id (`pwdlib`). O backend emite um access token JWT (HS256,
60 min) com `sub` e `tid`. O login tem tempo constante para e-mails inexistentes e retorna a
mesma mensagem para e-mail ou senha errados (sem enumeração de usuários).

**Token fora do JavaScript.** O frontend Next.js atua como *backend-for-frontend*: as rotas
`/api/session*` trocam credenciais pelo token e o gravam em cookie `httpOnly`, `SameSite=Lax`
(e `Secure` em produção). O navegador chama `/api/backend/*`, que repassa ao FastAPI com o
header `Authorization`. Requisições que alteram estado exigem `Origin` igual ao do app (CSRF).
Assim, um XSS não consegue ler o token e o FastAPI não precisa ser exposto ao navegador.

**Papéis.** Três papéis fixos por membership — `owner`, `admin`, `agent` — mapeados para
permissões em código (`app/modules/auth/permissions.py`). Endpoints declaram a permissão
exigida com `Depends(require(Permission.X))`. Regras de atribuição:

| Papel | Pode atribuir | Observação |
|---|---|---|
| owner | admin, agent | criado apenas no cadastro da empresa |
| admin | agent | não gerencia outros admins |
| agent | — | somente leitura |

Ninguém altera a própria membership.

## Alternativas consideradas

- **Tabelas `roles`/`permissions` configuráveis** (previstas no briefing): adiadas até haver
  necessidade real de papéis customizados por empresa. O enum torna as permissões
  revisáveis em code review e evita estados inválidos no banco. A migração para tabelas é
  direta, pois o restante do código só depende de `Permission`.
- **Refresh tokens:** fora do MVP; ao expirar, o usuário entra novamente.

## Pendências

- Limite de tentativas de login (rate limiting) — Fase 6.
- Convites para usuários que já existem em outra empresa — hoje retorna 409.
