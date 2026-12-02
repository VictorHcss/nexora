"""multichannel conversations and webchat (ADR 0005)

Revision ID: 5e7a1c2d9f30
Revises: b81ea8365885
Create Date: 2026-12-01 21:00:00

Moves messages from "one row per WhatsApp contact" to customers -> channel identities ->
conversations -> messages, migrating existing WhatsApp messages, and adds WebChat widgets.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "5e7a1c2d9f30"
down_revision: str | None = "b81ea8365885"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def _tenant_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["tenant_id"], ["tenants.id"], name=f"fk_{table}_tenant_id_tenants", ondelete="CASCADE"
    )


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("name", sa.String(length=120), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        _tenant_fk("customers"),
        sa.PrimaryKeyConstraint("id", name="pk_customers"),
    )
    op.create_index("ix_customers_tenant_id", "customers", ["tenant_id"])

    op.create_table(
        "channel_identities",
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column(
            "channel",
            sa.Enum("whatsapp", "webchat", name="channel", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column("external_id", sa.String(length=128), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name="fk_channel_identities_customer_id_customers",
            ondelete="CASCADE",
        ),
        _tenant_fk("channel_identities"),
        sa.PrimaryKeyConstraint("id", name="pk_channel_identities"),
        sa.UniqueConstraint(
            "tenant_id",
            "channel",
            "external_id",
            name="uq_channel_identities_tenant_id_channel_external_id",
        ),
    )
    op.create_index("ix_channel_identities_customer_id", "channel_identities", ["customer_id"])
    op.create_index("ix_channel_identities_tenant_id", "channel_identities", ["tenant_id"])

    op.create_table(
        "conversations",
        sa.Column("identity_id", sa.Uuid(), nullable=False),
        sa.Column(
            "channel",
            sa.Enum("whatsapp", "webchat", name="channel", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("open", "closed", name="conversationstatus", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column(
            "mode",
            sa.Enum("bot", "human", name="conversationmode", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column("assigned_membership_id", sa.Uuid(), nullable=True),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_message_preview", sa.String(length=200), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["identity_id"],
            ["channel_identities.id"],
            name="fk_conversations_identity_id_channel_identities",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_membership_id"],
            ["memberships.id"],
            name="fk_conversations_assigned_membership_id_memberships",
            ondelete="SET NULL",
        ),
        _tenant_fk("conversations"),
        sa.PrimaryKeyConstraint("id", name="pk_conversations"),
    )
    op.create_index("ix_conversations_identity_id", "conversations", ["identity_id"])
    op.create_index(
        "ix_conversations_assigned_membership_id", "conversations", ["assigned_membership_id"]
    )
    op.create_index("ix_conversations_tenant_id", "conversations", ["tenant_id"])
    op.create_index(
        "ix_conversations_tenant_last_message", "conversations", ["tenant_id", "last_message_at"]
    )
    op.create_index(
        "uq_conversations_open_identity",
        "conversations",
        ["identity_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )

    op.create_table(
        "webchat_widgets",
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("public_key", sa.String(length=40), nullable=False),
        sa.Column("allowed_origins", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("greeting", sa.String(length=300), nullable=True),
        sa.Column("accent_color", sa.String(length=7), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        _tenant_fk("webchat_widgets"),
        sa.PrimaryKeyConstraint("id", name="pk_webchat_widgets"),
        sa.UniqueConstraint("public_key", name="uq_webchat_widgets_public_key"),
    )
    op.create_index("ix_webchat_widgets_tenant_id", "webchat_widgets", ["tenant_id"])

    # --- messages: attach to conversations ---------------------------------------------
    op.add_column("messages", sa.Column("conversation_id", sa.Uuid(), nullable=True))
    op.add_column(
        "messages",
        sa.Column(
            "sender_type",
            sa.Enum("customer", "agent", "bot", name="sendertype", native_enum=False, length=10),
            nullable=True,
        ),
    )

    # Backfill: one customer + WhatsApp identity + open conversation per existing contact.
    op.execute("""
        CREATE TEMP TABLE _contacts ON COMMIT DROP AS
        SELECT tenant_id, contact_wa_id,
               max(contact_name) AS name,
               max(occurred_at) AS last_at,
               gen_random_uuid() AS customer_id,
               gen_random_uuid() AS identity_id,
               gen_random_uuid() AS conversation_id
        FROM messages
        GROUP BY tenant_id, contact_wa_id
    """)
    op.execute("""
        INSERT INTO customers (id, tenant_id, name, phone)
        SELECT customer_id, tenant_id, name, contact_wa_id FROM _contacts
    """)
    op.execute("""
        INSERT INTO channel_identities (id, tenant_id, customer_id, channel, external_id,
                                        display_name)
        SELECT identity_id, tenant_id, customer_id, 'whatsapp', contact_wa_id, name
        FROM _contacts
    """)
    op.execute("""
        INSERT INTO conversations (id, tenant_id, identity_id, channel, status, mode,
                                   last_message_at, last_message_preview)
        SELECT c.conversation_id, c.tenant_id, c.identity_id, 'whatsapp', 'open', 'bot',
               c.last_at,
               (SELECT left(coalesce(m.body, '[' || m.message_type || ']'), 200)
                FROM messages m
                WHERE m.tenant_id = c.tenant_id AND m.contact_wa_id = c.contact_wa_id
                ORDER BY m.occurred_at DESC LIMIT 1)
        FROM _contacts c
    """)
    op.execute("""
        UPDATE messages m
        SET conversation_id = c.conversation_id,
            sender_type = CASE WHEN m.direction = 'inbound' THEN 'customer' ELSE 'agent' END
        FROM _contacts c
        WHERE m.tenant_id = c.tenant_id AND m.contact_wa_id = c.contact_wa_id
    """)
    # sent_by_user_id may point at users deleted since; keep the FK valid.
    op.execute("""
        UPDATE messages SET sent_by_user_id = NULL
        WHERE sent_by_user_id IS NOT NULL
          AND sent_by_user_id NOT IN (SELECT id FROM users)
    """)

    op.alter_column("messages", "conversation_id", nullable=False)
    op.alter_column("messages", "sender_type", nullable=False)
    op.create_foreign_key(
        "fk_messages_conversation_id_conversations",
        "messages",
        "conversations",
        ["conversation_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_messages_sent_by_user_id_users",
        "messages",
        "users",
        ["sent_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_messages_conversation_occurred", "messages", ["conversation_id", "occurred_at"]
    )
    op.drop_index("ix_messages_contact_wa_id", table_name="messages")
    op.drop_index("ix_messages_occurred_at", table_name="messages")
    op.drop_column("messages", "contact_wa_id")
    op.drop_column("messages", "contact_name")


def downgrade() -> None:
    op.add_column("messages", sa.Column("contact_name", sa.String(length=120), nullable=True))
    op.add_column("messages", sa.Column("contact_wa_id", sa.String(length=32), nullable=True))
    op.execute("""
        UPDATE messages m
        SET contact_wa_id = left(i.external_id, 32), contact_name = i.display_name
        FROM conversations c JOIN channel_identities i ON i.id = c.identity_id
        WHERE c.id = m.conversation_id
    """)
    # WebChat messages have no WhatsApp contact and cannot exist in the old model.
    op.execute(
        "DELETE FROM messages WHERE contact_wa_id IS NULL OR conversation_id IN "
        "(SELECT id FROM conversations WHERE channel <> 'whatsapp')"
    )
    op.alter_column("messages", "contact_wa_id", nullable=False)
    op.create_index("ix_messages_occurred_at", "messages", ["occurred_at"])
    op.create_index("ix_messages_contact_wa_id", "messages", ["contact_wa_id"])
    op.drop_index("ix_messages_conversation_occurred", table_name="messages")
    op.drop_constraint("fk_messages_sent_by_user_id_users", "messages", type_="foreignkey")
    op.drop_constraint("fk_messages_conversation_id_conversations", "messages", type_="foreignkey")
    op.drop_column("messages", "sender_type")
    op.drop_column("messages", "conversation_id")

    op.drop_index("ix_webchat_widgets_tenant_id", table_name="webchat_widgets")
    op.drop_table("webchat_widgets")
    op.drop_index("uq_conversations_open_identity", table_name="conversations")
    op.drop_index("ix_conversations_tenant_last_message", table_name="conversations")
    op.drop_index("ix_conversations_tenant_id", table_name="conversations")
    op.drop_index("ix_conversations_assigned_membership_id", table_name="conversations")
    op.drop_index("ix_conversations_identity_id", table_name="conversations")
    op.drop_table("conversations")
    op.drop_index("ix_channel_identities_tenant_id", table_name="channel_identities")
    op.drop_index("ix_channel_identities_customer_id", table_name="channel_identities")
    op.drop_table("channel_identities")
    op.drop_index("ix_customers_tenant_id", table_name="customers")
    op.drop_table("customers")
