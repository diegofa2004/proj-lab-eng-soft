from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.session import get_db
from app.models.leitura_diaria import LeituraDiaria
from app.models.movimento_pontos import MovimentoPontos
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def record_activity(db: Session, user: User) -> None:
    """Charge completed UTC days with no reading points, once per day."""
    today = datetime.now(UTC).date()
    yesterday = today - timedelta(days=1)
    checked = user.inactivity_checked_through
    if (
        checked is not None
        and checked >= yesterday
        and user.last_activity.astimezone(UTC).date() >= today
    ):
        return
    user = db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    checked = user.inactivity_checked_through or yesterday
    balance = (
        db.scalar(
            select(func.coalesce(func.sum(MovimentoPontos.quantidade), 0)).where(
                MovimentoPontos.id_usuario == user.id
            )
        )
        or 0
    )
    remaining = max(0, int(balance))
    if checked < yesterday and remaining:
        day_expression = func.coalesce(
            MovimentoPontos.data_referencia,
            cast(func.timezone("UTC", MovimentoPontos.data_hora), Date),
        )
        earned_days = set(
            db.scalars(
                select(day_expression)
                .where(
                    MovimentoPontos.id_usuario == user.id,
                    MovimentoPontos.motivo == "leitura",
                    MovimentoPontos.quantidade > 0,
                    day_expression > checked,
                    day_expression <= yesterday,
                )
                .distinct()
            )
        )
        earned_days.update(
            db.scalars(
                select(LeituraDiaria.data_referencia).where(
                    LeituraDiaria.id_usuario == user.id,
                    LeituraDiaria.tempo_ativo_segundos >= 600,
                    LeituraDiaria.data_referencia > checked,
                    LeituraDiaria.data_referencia <= yesterday,
                )
            )
        )
        day = checked + timedelta(days=1)
        while day <= yesterday and remaining:
            if day not in earned_days:
                db.add(
                    MovimentoPontos(
                        id_usuario=user.id,
                        quantidade=-1,
                        motivo="inatividade",
                        data_referencia=day,
                        chave_evento=f"reading-inactivity:{user.id}:{day.isoformat()}",
                    )
                )
                remaining -= 1
            day += timedelta(days=1)
    user.inactivity_checked_through = yesterday
    user.last_activity = datetime.now(UTC)
    db.commit()


def unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise unauthorized("Not authenticated.")

    try:
        payload = decode_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise unauthorized("Session has expired.")
    except jwt.PyJWTError:
        raise unauthorized("Invalid session.")

    if payload.get("type") != "access":
        raise unauthorized("Invalid session.")

    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise unauthorized("Invalid session.")

    user = db.get(User, user_id)
    if user is None:
        raise unauthorized("Invalid session.")
    if user.is_blocked:
        raise HTTPException(403, "Account blocked.")
    record_activity(db, user)
    return user


def get_current_admin(current_user: User = Depends(get_current_user)) -> User:
    from app.content_rating import is_adult

    if not current_user.is_admin or current_user.is_blocked or not is_adult(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Administrator privileges required."
        )
    return current_user


def optional_reader(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    return get_current_user(credentials, db) if credentials else None
