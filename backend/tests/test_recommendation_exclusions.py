from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.api.endpoints.recommendations import _recommendation_excluded_ids


def test_excludes_read_saved_and_reviewed_books_only_for_the_current_user():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("ATTACH DATABASE ':memory:' AS plataforma"))
        for table in ("progresso_leitura", "sessao_leitura", "item_lista"):
            connection.execute(
                text(f"CREATE TABLE plataforma.{table} (id_usuario integer, id_livro integer)")
            )
        connection.execute(text("""
            CREATE TABLE plataforma.avaliacao
              (id_usuario integer, id_livro integer, is_removida boolean)
        """))
        connection.execute(text("INSERT INTO plataforma.progresso_leitura VALUES (1, 10), (2, 99)"))
        connection.execute(text("INSERT INTO plataforma.sessao_leitura VALUES (1, 11), (2, 98)"))
        connection.execute(
            text("INSERT INTO plataforma.item_lista VALUES (1, 12), (1, 13), (2, 97)")
        )
        connection.execute(text("INSERT INTO plataforma.avaliacao VALUES (1, 14, 0), (1, 15, 1)"))
        with Session(connection) as db:
            assert _recommendation_excluded_ids(db, 1) == {10, 11, 12, 13, 14}
            assert _recommendation_excluded_ids(db, 2) == {97, 98, 99}
    engine.dispose()
