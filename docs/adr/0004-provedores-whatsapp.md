# ADR 0004 — WhatsApp: Meta direta por padrão, Datafy como alternativa

- **Status:** aceita
- **Data:** 2026-11-29

## Contexto

O briefing exige a API oficial do WhatsApp. Há duas formas oficiais de usá-la:

- **Meta direta (Cloud API).** Não cobra plataforma; o número de teste do app é grátis e envia
  para até 5 números cadastrados. Exige criar um app no Meta for Developers.
- **Parceiro da Meta (BSP), como a [Datafy](https://developers.datafyapi.com.br).** Repassa
  as chamadas para a mesma Cloud API e simplifica a conexão do número, mas cobra mensalidade
  por número.

APIs não oficiais (conexão por QR Code, como Evolution API ou WAHA) foram descartadas: violam
os termos do WhatsApp, arriscam banimento do número e contrariam o briefing.

Os dois caminhos oficiais usam **o mesmo formato** de envio e de webhook. Diferem em:

| | Meta direta | Datafy |
|---|---|---|
| URL de envio | `graph.facebook.com/{versão}/{phone_number_id}/messages` | `cloud.datafyapi.com.br/v1/{phone_number_id}/messages` |
| Token | token do app / usuário do sistema | `sk_live_…` por número |
| Assinatura do webhook | `X-Hub-Signature-256` = HMAC(corpo, *app secret*) | `x-datafy-signature-256` = HMAC(`{timestamp}.{corpo}`, `whsec_…`) |
| Proteção contra replay | não há timestamp: idempotência por evento | timestamp com no máximo 300 s |
| Configuração do webhook | por app, com handshake GET (`hub.challenge`) | por número, no painel da Datafy |

## Decisão

- **Meta direta é o padrão**, por ser gratuita no MVP e ser a API que o briefing pede. A
  Datafy continua disponível para quem preferir não lidar com o painel da Meta.
- `app/modules/whatsapp/providers.py`: `CloudApiProvider` faz o envio; `MetaCloudProvider` e
  `DatafyProvider` só mudam URL e prefixo. O parser de webhook é único (formato Cloud API).
  Cada empresa escolhe o provedor na integração.
- **Webhook da Meta por integração:** `GET/POST /api/v1/webhooks/meta/{webhook_key}`, com
  `webhook_key` e `verify_token` aleatórios gerados pelo Nexora. Como o webhook da Meta é
  configurado por app e o GET de verificação não traz o número, a chave na URL identifica a
  integração antes de qualquer dado do corpo ser usado. O POST é validado com o app secret
  daquela integração, e itens de outros números são descartados.
- **Webhook da Datafy:** `POST /api/v1/webhooks/datafy`. O tenant vem do `phone_number_id`
  do payload, e a assinatura é validada com o segredo **daquele número**.
- Credenciais por empresa (token e segredo) ficam criptografadas com Fernet (`ENCRYPTION_KEY`),
  são somente escrita na API e nunca vão para logs ou auditoria.
- Cada item de webhook vira um `webhook_events` com chave única `(provider, external_id)`:
  reenvios são gravados e processados uma única vez. A resposta 200 sai antes do
  processamento, que roda em background e marca o evento `processed`, `ignored` ou `failed`.
- Status de entrega só avançam (`sent` → `delivered` → `read`, ou `failed`), porque a ordem de
  chegada não é garantida.

## Consequências

- Um provedor novo compatível com a Cloud API custa uma classe de envio e uma verificação de
  assinatura; tenancy, idempotência, mensagens e interface não mudam.
- O token temporário do painel da Meta expira em 24 horas. Para uso contínuo, gerar um token
  de usuário do sistema no Business Manager.
- O número de teste da Meta só envia para números cadastrados na lista de destinatários do app
  (erro 131030 caso contrário).
- O processamento em background usa `BackgroundTasks` do FastAPI: se o processo cair entre o
  200 e o processamento, o evento fica `pending`. Um worker com reprocessamento entra na
  Fase 4, quando a IA tornar o processamento lento.
- Mensagens enviadas pelo app do celular (eventos de eco) ainda não são importadas.
