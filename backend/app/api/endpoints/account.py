from calendar import monthrange
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, func, select

from app.api.platform import DB, Reader, lock_reader, profile_stats, require, save
from app.content_rating import ADULT_GENRE_SLUG, is_adult
from app.core.config import settings
from app.db.base import (
    AssetPerfil,
    Assinatura,
    AssinaturaMembro,
    GeneroCanonico,
    Livro,
    MovimentoPontos,
    Nivel,
    Pagamento,
    Plano,
    PreferenciaGeneroUsuario,
)
from app.models.user import User
from app.progression import ASSET_REQUIREMENTS, PREMIUM_ASSETS
from app.schemas.assinatura import AssinaturaPublic
from app.schemas.common import PositiveId
from app.schemas.pagamento import PagamentoPublic
from app.schemas.preferencia_genero_usuario import (
    PreferenciasGeneroPublic,
    PreferenciasGeneroUpdate,
)

router = APIRouter(tags=["Account"])

ProfileRing = Literal[
    "subscriber",
    "bronze",
    "diamond",
    "emerald",
    "master",
    "gold",
    "silver",
    "publisher",
]

ProfileBackground = Literal[
    "editorial-paper",
    "abstract-pages",
    "dark-library",
    "cosmic-library",
    "literary-watercolor",
    "noir-detective",
    "romance",
    "academic-education",
]

ProfileAvatar = Literal[
    "editorial-reader",
    "researcher",
    "literary-guardian",
    "astronomer",
    "explorer",
    "detective",
    "romantic-reader",
    "academic",
]


class Profile(BaseModel):
    id_usuario: int
    nome_perfil: str
    email: str
    biografia: str
    id_avatar: int | None
    id_icone: int | None
    profile_ring: ProfileRing | None
    profile_background: ProfileBackground | None
    profile_avatar: ProfileAvatar | None
    is_admin: bool
    pontos_leitura: int
    id_nivel: int | None
    nivel: str | None
    numero_nivel: int
    tempo_leitura_segundos: int
    asset_requirements: dict[str, dict[str, int]]
    premium_assets: dict[str, list[str]]
    is_premium: bool
    can_subscribe: bool
    pode_publicar: bool
    has_published_book: bool
    onboarding_generos_concluido: bool


class ProfileEdit(BaseModel):
    biografia: str = Field(default="", max_length=5000)
    id_avatar: PositiveId | None = None
    id_icone: PositiveId | None = None
    profile_ring: ProfileRing | None = None
    profile_background: ProfileBackground | None = None
    profile_avatar: ProfileAvatar | None = None


class DemoProgressionAction(BaseModel):
    action: Literal["add_point", "remove_point", "level_up", "level_down"]


@router.post("/me/demo/progression", response_model=Profile)
def demo_progression(data: DemoProgressionAction, db: DB, user: Reader):
    """Adjust only the caller's points for the current demonstration."""
    lock_reader(db, user)
    balance = int(profile_stats(db, user)["pontos_leitura"])
    thresholds = (0, 6, 12, 24, 36, 48, 66, 84)
    if data.action == "add_point":
        target = balance + 1
    elif data.action == "remove_point":
        target = max(0, balance - 1)
    elif data.action == "level_up":
        target = next((threshold for threshold in thresholds if threshold > balance), balance)
    else:
        current = max(index for index, threshold in enumerate(thresholds) if threshold <= balance)
        target = thresholds[max(0, current - 1)] if current else balance
    if target != balance:
        save(
            db,
            MovimentoPontos(
                id_usuario=user.id,
                quantidade=target - balance,
                motivo="ajuste",
                chave_evento=f"demo-progression:{user.id}:{uuid4()}",
            ),
        )
    return profile(db, user)


@router.get("/me/profile", response_model=Profile)
def profile(db: DB, user: Reader):
    stats = profile_stats(db, user)
    has_publication = has_published_book(db, user.id)
    return dict(
        stats,
        email=user.email,
        biografia=user.biography,
        id_avatar=user.avatar_id,
        id_icone=user.icon_id,
        profile_ring=effective_ring(user.profile_ring, stats["is_premium"], has_publication),
        profile_background=effective_asset(
            user.profile_background, "backgrounds", stats["is_premium"]
        ),
        profile_avatar=effective_asset(user.profile_avatar, "avatars", stats["is_premium"]),
        onboarding_generos_concluido=user.genre_onboarding_complete,
        asset_requirements=ASSET_REQUIREMENTS,
        premium_assets=PREMIUM_ASSETS,
        has_published_book=has_publication,
        can_subscribe=is_adult(user),
    )


def has_published_book(db: DB, user_id: int) -> bool:
    return bool(
        db.scalar(
            select(Livro.id_livro)
            .where(Livro.id_publicador == user_id, Livro.status_publicacao == "publicado")
            .limit(1)
        )
    )


def effective_ring(value: str | None, is_premium: bool, has_publication: bool) -> str | None:
    if value == "publisher" and not has_publication:
        return None
    return effective_asset(value, "rings", is_premium)


def effective_asset(value: str | None, category: str, is_premium: bool) -> str | None:
    return None if not is_premium and value in PREMIUM_ASSETS[category] else value


@router.get("/me/genre-preferences", response_model=PreferenciasGeneroPublic)
def genre_preferences(db: DB, user: Reader):
    rows = db.execute(
        select(
            PreferenciaGeneroUsuario.id_genero_canonico,
            PreferenciaGeneroUsuario.tipo,
        )
        .join(
            GeneroCanonico,
            GeneroCanonico.id_genero_canonico == PreferenciaGeneroUsuario.id_genero_canonico,
        )
        .where(
            PreferenciaGeneroUsuario.id_usuario == user.id, GeneroCanonico.slug != ADULT_GENRE_SLUG
        )
    ).all()
    return {
        "concluido": user.genre_onboarding_complete,
        "interesses": [genre_id for genre_id, kind in rows if kind == "interesse"],
        "nao_interessa": [genre_id for genre_id, kind in rows if kind == "nao_interessa"],
    }


@router.put("/me/genre-preferences", response_model=PreferenciasGeneroPublic)
def update_genre_preferences(data: PreferenciasGeneroUpdate, db: DB, user: Reader):
    genre_ids = set(data.interesses) | set(data.nao_interessa)
    if genre_ids:
        existing = set(
            db.scalars(
                select(GeneroCanonico.id_genero_canonico).where(
                    GeneroCanonico.id_genero_canonico.in_(genre_ids),
                    GeneroCanonico.ativo.is_(True),
                    GeneroCanonico.slug != ADULT_GENRE_SLUG,
                )
            ).all()
        )
        if existing != genre_ids:
            raise HTTPException(422, "Unknown or inactive canonical genre")
    db.execute(
        delete(PreferenciaGeneroUsuario).where(PreferenciaGeneroUsuario.id_usuario == user.id)
    )
    db.add_all(
        PreferenciaGeneroUsuario(id_usuario=user.id, id_genero_canonico=genre_id, tipo="interesse")
        for genre_id in data.interesses
    )
    db.add_all(
        PreferenciaGeneroUsuario(
            id_usuario=user.id,
            id_genero_canonico=genre_id,
            tipo="nao_interessa",
        )
        for genre_id in data.nao_interessa
    )
    user.genre_onboarding_complete = True
    db.commit()
    return {
        "concluido": True,
        "interesses": data.interesses,
        "nao_interessa": data.nao_interessa,
    }


@router.patch("/me/profile", response_model=Profile)
def update_profile(data: ProfileEdit, db: DB, user: Reader):
    lock_reader(db, user)
    stats = profile_stats(db, user)
    changes = data.model_dump(exclude_unset=True)
    for field, kind, attr in [
        ("id_avatar", "avatar", "avatar_id"),
        ("id_icone", "icone", "icon_id"),
    ]:
        if field not in changes:
            continue
        value = changes[field]
        if value is not None:
            asset = require(db.get(AssetPerfil, value))
            if asset.tipo != kind:
                raise HTTPException(422, "Wrong asset type")
            level = db.get(Nivel, asset.id_nivel_minimo) if asset.id_nivel_minimo else None
            if (asset.exige_premium and not stats["is_premium"]) or (
                level and level.pontos_minimos > stats["pontos_leitura"]
            ):
                raise HTTPException(403, "Asset is locked")
        setattr(user, attr, value)
    if "biografia" in changes:
        user.biography = data.biografia
    for field, category in (
        ("profile_ring", "rings"),
        ("profile_background", "backgrounds"),
        ("profile_avatar", "avatars"),
    ):
        if field in changes:
            value = changes[field]
            if (
                field == "profile_ring"
                and value == "publisher"
                and not has_published_book(db, user.id)
            ):
                raise HTTPException(403, "Publish a book to unlock the Publisher ring")
            if value in PREMIUM_ASSETS[category] and not stats["is_premium"]:
                raise HTTPException(
                    403, "An active Premium subscription is required for this asset"
                )
            if (
                value is not None
                and value != getattr(user, field)
                and not user.is_admin
                and stats["pontos_leitura"] < ASSET_REQUIREMENTS[category][value]
            ):
                raise HTTPException(403, "Asset is locked for your level")
            setattr(user, field, value)
    save(db, user)
    return profile(db, user)


class Checkout(BaseModel):
    id_plano: PositiveId
    member_emails: list[EmailStr] = Field(default_factory=list, max_length=3)


class CheckoutResult(BaseModel):
    subscription: AssinaturaPublic
    payment: PagamentoPublic


@router.get("/billing/config")
def billing_config() -> dict[str, bool]:
    return {"demo_billing": settings.DEMO_BILLING}


@router.get("/me/subscriptions", response_model=list[AssinaturaPublic])
def subscriptions(db: DB, user: Reader):
    return db.scalars(
        select(Assinatura).filter_by(id_usuario=user.id).order_by(Assinatura.id_assinatura.desc())
    ).all()


@router.get("/me/payments", response_model=list[PagamentoPublic])
def payments(db: DB, user: Reader):
    return db.scalars(
        select(Pagamento)
        .join(Assinatura)
        .where(Assinatura.id_usuario == user.id)
        .order_by(Pagamento.id_pagamento.desc())
    ).all()


def cycle_end(now, plan):
    delta = 1 if plan.periodicidade == "mensal" else 12
    months = now.year * 12 + now.month - 1 + delta
    year, month = divmod(months, 12)
    return now.replace(year=year, month=month + 1, day=min(now.day, monthrange(year, month + 1)[1]))


@router.post("/me/checkout", response_model=CheckoutResult)
def checkout(data: Checkout, db: DB, user: Reader):
    return purchase_plan(
        db,
        user,
        data.id_plano,
        member_emails=data.member_emails,
    )


def _has_active_premium(db, user_id: int, now: datetime) -> bool:
    owned = db.scalar(
        select(Assinatura.id_assinatura).where(
            Assinatura.id_usuario == user_id,
            Assinatura.status == "ativa",
            Assinatura.inicio <= now,
            Assinatura.fim > now,
        )
    )
    if owned is not None:
        return True
    return (
        db.scalar(
            select(AssinaturaMembro.id_assinatura)
            .join(Assinatura, Assinatura.id_assinatura == AssinaturaMembro.id_assinatura)
            .where(
                AssinaturaMembro.id_usuario == user_id,
                Assinatura.status == "ativa",
                Assinatura.inicio <= now,
                Assinatura.fim > now,
            )
        )
        is not None
    )


def _family_members_for_checkout(db, user, member_emails: list[EmailStr], now: datetime):
    emails = [str(email).strip().lower() for email in member_emails]
    if len(set(emails)) != len(emails):
        raise HTTPException(422, "Each family member email must be unique")
    if user.email.lower() in emails:
        raise HTTPException(422, "The primary account holder cannot be added as a family member")
    if not emails:
        return []
    members = db.scalars(
        select(User).where(func.lower(User.email).in_(emails), User.is_blocked.is_(False))
    ).all()
    found_emails = {member.email.lower() for member in members}
    missing = set(emails) - found_emails
    if missing:
        raise HTTPException(422, "Every family member must be an active registered reader")
    for member in members:
        if _has_active_premium(db, member.id, now):
            raise HTTPException(
                409, "A selected family member already has an active Premium membership"
            )
    return members


def purchase_plan(
    db,
    user,
    plan_id,
    *,
    member_emails: list[EmailStr] | None = None,
):
    """Demo checkout shared by the legacy and v2 routes; legacy selects a default plan."""
    if not is_adult(user):
        raise HTTPException(403, "You must be at least 18 years old to subscribe to Premium")
    if not settings.DEMO_BILLING:
        raise HTTPException(503, "Payment provider not configured")
    lock_reader(db, user)
    active = db.scalar(select(Assinatura).filter_by(id_usuario=user.id, status="ativa"))
    now = datetime.now(UTC)
    if active and active.fim <= now:
        active.status = "expirada"
        db.flush()
    elif active:
        if plan_id is not None and active.id_plano != plan_id:
            raise HTTPException(409, "Cancel the current plan before switching")
        payment = db.scalar(select(Pagamento).filter_by(id_assinatura=active.id_assinatura))
        if payment is None and plan_id is not None:
            raise HTTPException(409, "An existing subscription has no payment record")
        return {"subscription": active, "payment": payment}
    plans = select(Plano).filter_by(ativo=True)
    if plan_id is None:
        plan = db.scalar(plans.order_by(Plano.id_plano).limit(1))
        if plan is None:
            raise HTTPException(503, "No active subscription plan is configured")
    else:
        plan = require(db.scalar(plans.filter_by(id_plano=plan_id)))
    members = []
    adult_confirmed_at = None
    if plan.tier == "family_and_friends":
        if not plan.requires_adult_holder:
            raise HTTPException(409, "Family plans must require an adult primary account holder")
        members = _family_members_for_checkout(db, user, member_emails or [], now)
        if not members:
            raise HTTPException(
                422, "A Family and Friends plan must include at least one additional reader"
            )
        if len(members) + 1 > plan.max_members:
            raise HTTPException(422, f"This plan covers at most {plan.max_members} people")
        adult_confirmed_at = now
    elif member_emails:
        raise HTTPException(422, "Family details can only be used with a Family and Friends plan")
    sub = Assinatura(
        id_usuario=user.id,
        id_plano=plan.id_plano,
        inicio=now,
        fim=cycle_end(now, plan),
        status="ativa",
        titular_adulto_confirmado_em=adult_confirmed_at,
    )
    db.add(sub)
    db.flush()
    db.add_all(
        AssinaturaMembro(id_assinatura=sub.id_assinatura, id_usuario=member.id)
        for member in members
    )
    payment = Pagamento(
        id_assinatura=sub.id_assinatura,
        valor=plan.preco,
        moeda=plan.moeda,
        status="aprovado",
        referencia_provedor=f"DEMO-{sub.id_assinatura}",
    )
    save(db, payment)
    return {"subscription": sub, "payment": payment}


@router.delete("/me/subscriptions/{sub_id}", response_model=AssinaturaPublic)
def cancel(sub_id: int, db: DB, user: Reader):
    lock_reader(db, user)
    sub = require(db.scalar(select(Assinatura).filter_by(id_assinatura=sub_id, id_usuario=user.id)))
    if sub.status in {"ativa", "pendente"}:
        sub.status = "cancelada"
        save(db, sub)
    return sub


class PublicProfile(BaseModel):
    id_usuario: int
    nome_perfil: str
    biografia: str
    id_avatar: int | None
    id_icone: int | None
    profile_ring: ProfileRing | None
    profile_background: ProfileBackground | None
    profile_avatar: ProfileAvatar | None
    nivel: str | None


@router.get("/profiles/{user_id}", response_model=PublicProfile)
def public_profile(user_id: int, db: DB):
    from app.models.user import User

    reader = require(db.scalar(select(User).filter_by(id=user_id, is_blocked=False)))
    stats = profile_stats(db, reader)
    return dict(
        stats,
        biografia=reader.biography,
        id_avatar=reader.avatar_id,
        id_icone=reader.icon_id,
        profile_ring=effective_ring(
            reader.profile_ring, stats["is_premium"], has_published_book(db, reader.id)
        ),
        profile_background=effective_asset(
            reader.profile_background, "backgrounds", stats["is_premium"]
        ),
        profile_avatar=effective_asset(reader.profile_avatar, "avatars", stats["is_premium"]),
    )
