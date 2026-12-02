import secrets

from sqlalchemy import Boolean, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TenantScoped, Timestamps, UUIDPrimaryKey


def new_public_key() -> str:
    return "wc_" + secrets.token_urlsafe(18)


class WebChatWidget(UUIDPrimaryKey, Timestamps, TenantScoped, Base):
    """A chat widget a company embeds on its site.

    `public_key` is visible in the site's HTML, so it only *identifies* the widget; it never
    grants access to tenant data. `allowed_origins` feeds the iframe's CSP frame-ancestors.
    """

    __tablename__ = "webchat_widgets"

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    public_key: Mapped[str] = mapped_column(
        String(40), nullable=False, unique=True, default=new_public_key
    )
    allowed_origins: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    greeting: Mapped[str | None] = mapped_column(String(300))
    accent_color: Mapped[str] = mapped_column(String(7), nullable=False, default="#3b54d9")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
