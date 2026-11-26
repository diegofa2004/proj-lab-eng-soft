from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.api.endpoints.account import purchase_plan
from app.core.config import settings
from app.db.session import Base
from app.models.assinatura import Assinatura, AssinaturaMembro
from app.models.pagamento import Pagamento
from app.models.plano import Plano
from app.models.user import User


@pytest.fixture()
def family_db(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path}/family-subscription.db",
        execution_options={"schema_translate_map": {"plataforma": None}},
    )
    Base.metadata.create_all(
        engine,
        tables=[
            User.__table__,
            Plano.__table__,
            Assinatura.__table__,
            AssinaturaMembro.__table__,
            Pagamento.__table__,
        ],
    )
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def create_reader(db, username: str, email: str, birth_date: date = date(1990, 1, 1)) -> User:
    reader = User(
        username=username,
        email=email,
        password_hash="not-a-real-password-hash",
        birth_date=birth_date,
    )
    db.add(reader)
    db.commit()
    return reader


def test_family_checkout_grants_premium_to_registered_members(family_db):
    owner = create_reader(family_db, "owner", "owner@example.com")
    member = create_reader(family_db, "member", "member@example.com", date.today())
    family_db.add(
        Plano(
            nome="Family",
            preco=29.90,
            moeda="BRL",
            periodicidade="mensal",
            tier="family_and_friends",
            max_members=4,
            requires_adult_holder=True,
        )
    )
    family_db.commit()
    plan = family_db.scalar(select(Plano))

    original_demo_billing = settings.DEMO_BILLING
    settings.DEMO_BILLING = True
    try:
        result = purchase_plan(
            family_db,
            owner,
            plan.id_plano,
            member_emails=[member.email],
        )
    finally:
        settings.DEMO_BILLING = original_demo_billing

    subscription = result["subscription"]
    assert subscription.titular_adulto_confirmado_em is not None
    assert family_db.scalar(
        select(AssinaturaMembro).where(
            AssinaturaMembro.id_assinatura == subscription.id_assinatura,
            AssinaturaMembro.id_usuario == member.id,
        )
    ) is not None


def test_family_checkout_rejects_underage_holder(family_db):
    owner = create_reader(family_db, "owner", "owner@example.com", date(2010, 1, 1))
    family_db.add(
        Plano(
            nome="Family",
            preco=29.90,
            moeda="BRL",
            periodicidade="mensal",
            tier="family_and_friends",
            max_members=4,
            requires_adult_holder=True,
        )
    )
    family_db.commit()
    plan = family_db.scalar(select(Plano))

    original_demo_billing = settings.DEMO_BILLING
    settings.DEMO_BILLING = True
    try:
        with pytest.raises(HTTPException, match="at least 18"):
            purchase_plan(
                family_db,
                owner,
                plan.id_plano,
            )
    finally:
        settings.DEMO_BILLING = original_demo_billing


@pytest.mark.parametrize("plan_id", [None, 1, 2])
def test_underage_reader_cannot_subscribe_even_through_legacy_checkout(plan_id):
    reader = User(birth_date=date.today())
    with pytest.raises(HTTPException, match="at least 18") as error:
        purchase_plan(None, reader, plan_id)
    assert error.value.status_code == 403


def test_family_checkout_requires_an_additional_registered_reader(family_db):
    owner = create_reader(family_db, "owner", "owner@example.com")
    family_db.add(
        Plano(
            nome="Family",
            preco=29.90,
            moeda="BRL",
            periodicidade="mensal",
            tier="family_and_friends",
            max_members=4,
            requires_adult_holder=True,
        )
    )
    family_db.commit()
    plan = family_db.scalar(select(Plano))

    original_demo_billing = settings.DEMO_BILLING
    settings.DEMO_BILLING = True
    try:
        with pytest.raises(HTTPException, match="at least one additional reader"):
            purchase_plan(
                family_db,
                owner,
                plan.id_plano,
            )
    finally:
        settings.DEMO_BILLING = original_demo_billing


def test_individual_checkout_rejects_family_member_details(family_db):
    owner = create_reader(family_db, "owner", "owner@example.com")
    member = create_reader(family_db, "member", "member@example.com")
    family_db.add(
        Plano(
            nome="Individual",
            preco=9.90,
            moeda="BRL",
            periodicidade="mensal",
            tier="individual",
            max_members=1,
            requires_adult_holder=False,
        )
    )
    family_db.commit()
    plan = family_db.scalar(select(Plano))

    original_demo_billing = settings.DEMO_BILLING
    settings.DEMO_BILLING = True
    try:
        with pytest.raises(HTTPException, match="Family details can only"):
            purchase_plan(
                family_db,
                owner,
                plan.id_plano,
                member_emails=[member.email],
            )
    finally:
        settings.DEMO_BILLING = original_demo_billing
