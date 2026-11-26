from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.common import SCHEMA, primary_key_column


class Amizade(Base):
    __tablename__ = "amizade"
    __table_args__ = (
        UniqueConstraint("usuario_menor", "usuario_maior", name="uq_amizade_par"),
        CheckConstraint("usuario_menor < usuario_maior", name="ck_amizade_ordem"),
        CheckConstraint(
            "solicitante IN (usuario_menor, usuario_maior)", name="ck_amizade_solicitante"
        ),
        CheckConstraint("status IN ('pending', 'accepted')", name="ck_amizade_status"),
        {"schema": SCHEMA},
    )
    id_amizade: Mapped[int] = primary_key_column()
    usuario_menor: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(f"{SCHEMA}.usuario.id_usuario", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    usuario_maior: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(f"{SCHEMA}.usuario.id_usuario", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    solicitante: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.usuario.id_usuario", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(10), nullable=False, server_default=text("'pending'")
    )
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
