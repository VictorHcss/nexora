from sqlalchemy import Boolean, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TenantScoped, Timestamps, UUIDPrimaryKey

DEFAULT_DEPARTMENTS: tuple[tuple[str, str], ...] = (
    ("Financeiro", "Boletos, pagamentos, notas fiscais e cobranças."),
    ("Comercial", "Orçamentos, planos, propostas e novas vendas."),
    ("Suporte", "Dúvidas de uso, problemas técnicos e reclamações."),
    ("Administrativo", "Cadastro, contratos, documentos e assuntos gerais."),
)


class Department(UUIDPrimaryKey, Timestamps, TenantScoped, Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("tenant_id", "name"),)

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
