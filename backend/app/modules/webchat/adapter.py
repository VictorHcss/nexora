from sqlalchemy.orm import Session

from app.modules.conversations.models import Conversation, Message


class WebChatAdapter:
    """Outbound side of WebChat: the message is already stored; the visitor's widget polls it."""

    def deliver(self, db: Session, conversation: Conversation, message: Message) -> str | None:
        return None
