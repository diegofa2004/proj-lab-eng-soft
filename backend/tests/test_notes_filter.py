from datetime import date
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.endpoints.reading import notes


def test_notes_filter_by_book_after_join():
    engine = create_engine(
        "sqlite://", execution_options={"schema_translate_map": {"plataforma": None}}
    )
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE livro (id_livro INTEGER PRIMARY KEY, is_adult BOOLEAN)"
        )
        connection.exec_driver_sql("""CREATE TABLE nota_pessoal (
            id_nota INTEGER PRIMARY KEY, id_usuario INTEGER, id_livro INTEGER,
            texto TEXT, localizacao TEXT, data_criacao DATETIME, data_atualizacao DATETIME
        )""")
        connection.exec_driver_sql("INSERT INTO livro VALUES (1, 0), (2, 0)")
        connection.exec_driver_sql("""INSERT INTO nota_pessoal VALUES
            (1, 5, 1, 'first', NULL, '2026-01-01', '2026-01-01'),
            (2, 5, 2, 'second', NULL, '2026-01-01', '2026-01-01')""")
    with Session(engine) as db:
        found = notes(db, SimpleNamespace(id=5, birth_date=date(1990, 1, 1)), book_id=1)
        assert [note.texto for note in found] == ["first"]
