from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.conversations.models import Conversation, Message
from app.modules.conversations.service import DeliveryError
from app.modules.whatsapp import service
from app.modules.whatsapp.models import WhatsAppIntegration
from app.modules.whatsapp.providers import ProviderError


class WhatsAppAdapter:
    """Outbound side of the WhatsApp channel: sends through the tenant's provider."""

    def deliver(self, db: Session, conversation: Conversation, message: Message) -> str | None:
        integration = db.scalar(select(WhatsAppIntegration))  # tenant-scoped by the guard
        if integration is None or not integration.is_active:
            raise DeliveryError("No active WhatsApp number is connected")
        try:
            sent = service.provider_factory(integration).send_text(
                to=conversation.identity.external_id, body=message.body or ""
            )
        except ProviderError as exc:
            raise DeliveryError(exc.message) from exc
        return sent.provider_message_id
