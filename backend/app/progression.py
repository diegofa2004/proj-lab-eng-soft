"""Shared progression rules for reading and profile customization."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.movimento_pontos import MovimentoPontos
from app.models.sessao_leitura import SessaoLeitura

SECONDS_PER_POINT = 600
PUBLISH_MIN_SECONDS = 5 * 60 * 60

ASSET_REQUIREMENTS = {
    "rings": {
        "subscriber": 0,
        "bronze": 6,
        "silver": 12,
        "gold": 24,
        "emerald": 36,
        "diamond": 48,
        "publisher": 0,
        "master": 84,
    },
    "backgrounds": {
        "editorial-paper": 0,
        "abstract-pages": 6,
        "literary-watercolor": 12,
        "dark-library": 24,
        "romance": 36,
        "noir-detective": 0,
        "cosmic-library": 66,
        "academic-education": 84,
    },
    "avatars": {
        "editorial-reader": 0,
        "researcher": 6,
        "explorer": 12,
        "literary-guardian": 24,
        "romantic-reader": 36,
        "detective": 48,
        "astronomer": 66,
        "academic": 0,
    },
}

PREMIUM_ASSETS = {
    "rings": ["subscriber"],
    "backgrounds": ["noir-detective"],
    "avatars": ["academic"],
}


def award_reading_time(db: Session, user_id: int) -> None:
    """Credit complete ten-minute intervals once, including partial sessions."""
    db.flush()
    seconds = (
        db.scalar(
            select(func.coalesce(func.sum(SessaoLeitura.tempo_ativo_segundos), 0)).where(
                SessaoLeitura.id_usuario == user_id
            )
        )
        or 0
    )
    credited = (
        db.scalar(
            select(func.coalesce(func.sum(MovimentoPontos.quantidade), 0)).where(
                MovimentoPontos.id_usuario == user_id, MovimentoPontos.motivo == "tempo_leitura"
            )
        )
        or 0
    )
    earned = int(seconds) // SECONDS_PER_POINT - int(credited)
    if earned > 0:
        db.add(
            MovimentoPontos(
                id_usuario=user_id,
                quantidade=earned,
                motivo="tempo_leitura",
                data_referencia=datetime.now(UTC).date(),
                chave_evento=f"reading-time:total:{user_id}:{int(credited) + earned}",
            )
        )
