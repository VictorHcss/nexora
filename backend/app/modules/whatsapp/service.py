from collections.abc import Callable

from sqlalchemy import select

from app.core.context import TenantContext
from app.core.crypto import decrypt, encrypt, mask
from app.core.errors import Conflict, DomainError, NotFound
from app.core.tenancy import SKIP_TENANT_FILTER
from app.modules.audit import service as audit
from app.modules.whatsapp.models import Provider, WhatsAppIntegration
from app.modules.whatsapp.providers import (
    DatafyProvider,
    MetaCloudProvider,
    WhatsAppProvider,
)
from app.modules.whatsapp.schemas import IntegrationOut, IntegrationUpsert

_SENDERS = {Provider.META: MetaCloudProvider, Provider.DATAFY: DatafyProvider}


def webhook_path(integration: WhatsAppIntegration) -> str:
    if integration.provider == Provider.META:
        return f"/api/v1/webhooks/meta/{integration.webhook_key}"
    return "/api/v1/webhooks/datafy"


def default_provider_factory(integration: WhatsAppIntegration) -> WhatsAppProvider:
    return _SENDERS[integration.provider](
        access_token=decrypt(integration.access_token_encrypted),
        phone_number_id=integration.phone_number_id,
    )


# Swappable in tests.
provider_factory: Callable[[WhatsAppIntegration], WhatsAppProvider] = default_provider_factory


# --- Integration -------------------------------------------------------------------------


def to_out(integration: WhatsAppIntegration) -> IntegrationOut:
    return IntegrationOut(
        id=integration.id,
        provider=integration.provider,
        phone_number_id=integration.phone_number_id,
        display_phone_number=integration.display_phone_number,
        access_token_hint=integration.access_token_hint,
        is_active=integration.is_active,
        webhook_path=webhook_path(integration),
        verify_token=integration.verify_token if integration.provider == Provider.META else None,
        updated_at=integration.updated_at,
    )


def find_integration(ctx: TenantContext) -> WhatsAppIntegration | None:
    return ctx.db.scalar(select(WhatsAppIntegration))


def get_integration(ctx: TenantContext) -> WhatsAppIntegration:
    integration = find_integration(ctx)
    if integration is None:
        raise NotFound("WhatsApp is not connected yet")
    return integration


def upsert_integration(ctx: TenantContext, body: IntegrationUpsert) -> WhatsAppIntegration:
    # phone_number_id is global: it routes webhooks to a tenant, so it cannot be shared.
    owner = ctx.db.scalar(
        select(WhatsAppIntegration.tenant_id)
        .where(WhatsAppIntegration.phone_number_id == body.phone_number_id)
        .execution_options(**{SKIP_TENANT_FILTER: True})
    )
    if owner is not None and owner != ctx.tenant_id:
        raise Conflict("This number is already connected to another account")

    integration = find_integration(ctx)
    created = integration is None
    switching = not created and integration.provider != body.provider
    if (created or switching) and not (body.access_token and body.webhook_secret):
        raise DomainError(
            "access_token and webhook_secret are required when connecting or changing provider"
        )
    if created:
        integration = WhatsAppIntegration(provider=body.provider)
        ctx.db.add(integration)

    integration.provider = body.provider
    integration.phone_number_id = body.phone_number_id
    integration.display_phone_number = body.display_phone_number
    integration.is_active = body.is_active
    changed = ["provider", "phone_number_id", "display_phone_number", "is_active"]
    if body.access_token:
        integration.access_token_encrypted = encrypt(body.access_token)
        integration.access_token_hint = mask(body.access_token)
        changed.append("access_token")
    if body.webhook_secret:
        integration.webhook_secret_encrypted = encrypt(body.webhook_secret)
        changed.append("webhook_secret")

    ctx.db.flush()
    audit.record(
        ctx.db,
        action="whatsapp.connected" if created else "whatsapp.updated",
        entity_type="whatsapp_integration",
        entity_id=integration.id,
        actor_user_id=ctx.user.id,
        details={  # never secrets
            "fields": changed,
            "provider": body.provider,
            "phone_number_id": body.phone_number_id,
        },
    )
    ctx.db.commit()
    return integration


def delete_integration(ctx: TenantContext) -> None:
    integration = get_integration(ctx)
    ctx.db.delete(integration)
    audit.record(
        ctx.db,
        action="whatsapp.disconnected",
        entity_type="whatsapp_integration",
        entity_id=integration.id,
        actor_user_id=ctx.user.id,
    )
    ctx.db.commit()
