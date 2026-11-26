import os

os.environ["DATABASE_URL"] = "sqlite:////tmp/livrusp-test-lifespan.db"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-at-least-32-bytes-long"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.session import Base, get_db
from app.main import app
from app.models.asset_perfil import AssetPerfil
from app.models.leitura_diaria import LeituraDiaria
from app.models.movimento_pontos import MovimentoPontos
from app.models.nivel import Nivel
from app.models.user import User


@pytest.fixture()
def client(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path}/test.db",
        connect_args={"check_same_thread": False},
        execution_options={"schema_translate_map": {"plataforma": None}},
    )
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(
        bind=engine,
        tables=[
            Nivel.__table__, AssetPerfil.__table__, User.__table__,
            MovimentoPontos.__table__, LeituraDiaria.__table__,
        ],
    )

    def override_get_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
