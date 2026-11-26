from types import SimpleNamespace

from app.api.endpoints import recommendations as module


class FakeRows(list):
    def all(self):
        return self


class FakeDB:
    def __init__(self, preferences, genres):
        self.execute_results = iter([preferences, []])
        self.scalar_results = iter([[], [], [], genres])

    def execute(self, _query):
        return FakeRows(next(self.execute_results))

    def scalars(self, _query):
        return iter(next(self.scalar_results))


def test_shelves_prioritize_interest_and_exclude_disliked_genres(monkeypatch):
    books = [SimpleNamespace(id_livro=number) for number in range(1, 5)]
    authors = {number: [] for number in range(1, 5)}
    book_genres = {
        1: [(1, "Fantasy")],
        2: [(1, "Fantasy")],
        3: [(2, "History")],
        4: [(1, "Fantasy"), (3, "Horror")],
    }
    ratings = {1: (5, 10), 2: (2, 10), 3: (5, 10), 4: (5, 10)}
    accesses = {1: 30, 2: 1, 3: 200, 4: 500}
    genres = [
        SimpleNamespace(id_genero_canonico=number, nome=name)
        for number, name in [(1, "Fantasy"), (2, "History"), (3, "Horror")]
    ]
    monkeypatch.setattr(module, "_public_books", lambda _db, _user=None: books)
    monkeypatch.setattr(
        module, "_book_context", lambda *_: (authors, book_genres, ratings, accesses, {}, {})
    )
    monkeypatch.setattr(
        module, "_feed_book_payload", lambda _db, _books, ids, *_: {i: {"id_livro": i} for i in ids}
    )

    shelves = module.genre_shelves(
        FakeDB([(1, "interesse"), (3, "nao_interessa")], genres), SimpleNamespace(id=1)
    )

    assert shelves[0]["genre"].nome == "Fantasy"
    assert [book["id_livro"] for book in shelves[0]["books"]] == [1, 2]
    assert all(shelf["genre"].nome != "Horror" for shelf in shelves)


def test_shelves_use_popularity_without_reading_history(monkeypatch):
    books = [SimpleNamespace(id_livro=1), SimpleNamespace(id_livro=2)]
    genres = [SimpleNamespace(id_genero_canonico=1, nome="Fantasy")]
    monkeypatch.setattr(module, "_public_books", lambda _db, _user=None: books)
    monkeypatch.setattr(
        module,
        "_book_context",
        lambda *_: (
            {1: [], 2: []},
            {1: [(1, "Fantasy")], 2: [(1, "Fantasy")]},
            {},
            {1: 1, 2: 50},
            {},
            {},
        ),
    )
    monkeypatch.setattr(
        module, "_feed_book_payload", lambda _db, _books, ids, *_: {i: {"id_livro": i} for i in ids}
    )

    shelves = module.genre_shelves(FakeDB([], genres), SimpleNamespace(id=1))

    assert [book["id_livro"] for book in shelves[0]["books"]] == [2, 1]


def test_shelves_use_reader_ratings_when_popularity_is_equal(monkeypatch):
    books = [SimpleNamespace(id_livro=1), SimpleNamespace(id_livro=2)]
    genres = [SimpleNamespace(id_genero_canonico=1, nome="Fantasy")]
    monkeypatch.setattr(module, "_public_books", lambda _db, _user=None: books)
    monkeypatch.setattr(
        module,
        "_book_context",
        lambda *_: (
            {1: [], 2: []},
            {1: [(1, "Fantasy")], 2: [(1, "Fantasy")]},
            {1: (5, 10), 2: (2, 10)},
            {1: 10, 2: 10},
            {},
            {},
        ),
    )
    monkeypatch.setattr(
        module,
        "_feed_book_payload",
        lambda _db, _books, ids, *_: {i: {"id_livro": i} for i in ids},
    )

    shelves = module.genre_shelves(FakeDB([], genres), SimpleNamespace(id=1))

    assert [book["id_livro"] for book in shelves[0]["books"]] == [1, 2]
