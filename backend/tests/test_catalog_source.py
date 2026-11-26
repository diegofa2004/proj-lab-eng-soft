from sqlalchemy import create_engine, event

from app.api.endpoints.catalog import catalog


def test_catalog_filters_books_by_source():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def adapt_postgres_search_syntax(_conn, _cursor, statement, parameters, _context, _executemany):
        statement = statement.replace(" ILIKE ", " LIKE ")
        statement = statement.replace(
            "extract(year FROM b.data_publicacao)", "strftime('%Y', b.data_publicacao)"
        )
        return statement, parameters

    with engine.connect() as db:
        db.exec_driver_sql("ATTACH DATABASE ':memory:' AS plataforma")
        db.exec_driver_sql(
            "CREATE TABLE plataforma.v_catalogo_publico "
            "(id_livro INTEGER, titulo TEXT, origem TEXT, data_publicacao TEXT)"
        )
        db.exec_driver_sql(
            "CREATE TABLE plataforma.livro "
            "(id_livro INTEGER, ano_publicacao_original INTEGER, is_adult BOOLEAN)"
        )
        db.exec_driver_sql(
            "CREATE TABLE plataforma.livro_genero (id_livro INTEGER, id_genero INTEGER)"
        )
        db.exec_driver_sql(
            "CREATE TABLE plataforma.livro_autor (id_livro INTEGER, id_autor INTEGER)"
        )
        db.exec_driver_sql("CREATE TABLE plataforma.autor (id_autor INTEGER, nome TEXT)")
        db.exec_driver_sql(
            "INSERT INTO plataforma.v_catalogo_publico VALUES "
            "(1, 'Official book', 'catalogo', '2026-01-02'), "
            "(2, 'Community story', 'usuario', '2026-01-01')"
        )
        db.exec_driver_sql("INSERT INTO plataforma.livro VALUES (1, NULL, 0), (2, NULL, 0)")

        community = catalog(db, user=None, source="usuario")
        official = catalog(db, user=None, source="catalogo")
        all_books = catalog(db, user=None)

    assert [book["origem"] for book in community] == ["usuario"]
    assert [book["origem"] for book in official] == ["catalogo"]
    assert {book["origem"] for book in all_books} == {"catalogo", "usuario"}
