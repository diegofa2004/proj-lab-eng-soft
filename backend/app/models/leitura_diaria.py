from datetime import date

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.common import SCHEMA


class LeituraDiaria(Base):
    __tablename__ = "leitura_diaria"
    __table_args__ = (
        CheckConstraint("tempo_ativo_segundos >= 0", name="ck_leitura_diaria_tempo"),
        {"schema": SCHEMA},
    )

    id_usuario: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.usuario.id_usuario", ondelete="CASCADE"),
        primary_key=True,
    )
    data_referencia: Mapped[date] = mapped_column(Date, primary_key=True)
    tempo_ativo_segundos: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0")
    )
