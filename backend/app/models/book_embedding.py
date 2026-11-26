from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.common import SCHEMA


class BookEmbedding(Base):
    __tablename__ = "book_embedding"
    __table_args__ = {"schema": SCHEMA}

    id_livro: Mapped[int] = mapped_column(
        ForeignKey(f"{SCHEMA}.livro.id_livro", ondelete="CASCADE"), primary_key=True
    )
    model_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding: Mapped[list[float]] = mapped_column(JSON, nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
