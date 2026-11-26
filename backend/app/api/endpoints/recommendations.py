from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from math import log1p
from threading import Lock
from time import monotonic
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.books import CatalogBookPublic, catalog_books
from app.api.platform import DB, OptionalReader, Reader
from app.content_rating import ADULT_GENRE_SLUG, visible_book_filter
from app.db.base import (
    AcessoLivro,
    Autor,
    Avaliacao,
    GeneroCanonico,
    ItemLista,
    Livro,
    LivroAutor,
    LivroGeneroCanonico,
    PreferenciaGeneroUsuario,
    ProgressoLeitura,
    SessaoLeitura,
)
from app.schemas.genero_canonico import GeneroCanonicoPublic

router = APIRouter(tags=["Recommendations"])
_CONTEXT_CACHE_LOCK = Lock()
_CONTEXT_CACHE_TTL_SECONDS = 5
_context_cache: tuple[object, tuple[int, ...], float, tuple] | None = None


class FeedBook(CatalogBookPublic):
    nota_media: float = 0
    total_avaliacoes: int = 0
    total_acessos: int = 0


class RecommendationPublic(BaseModel):
    book: FeedBook
    reason: str
    reason_type: Literal["genre", "author", "trending", "rating", "discovery"]


class GenreShelfPublic(BaseModel):
    genre: GeneroCanonicoPublic
    books: list[FeedBook]


def _normalize(value: float, maximum: float) -> float:
    return value / maximum if maximum > 0 else 0


def _rating_weight(rating: int) -> float:
    return {1: -4, 2: -2, 3: 0.5, 4: 3, 5: 5}[rating]


def _recommendation_excluded_ids(db: DB, user_id: int) -> set[int]:
    """Keep previously read, saved, or reviewed books out of personalized results."""
    interactions = (
        select(ProgressoLeitura.id_livro)
        .where(ProgressoLeitura.id_usuario == user_id)
        .union(
            select(SessaoLeitura.id_livro).where(SessaoLeitura.id_usuario == user_id),
            select(ItemLista.id_livro).where(ItemLista.id_usuario == user_id),
            select(Avaliacao.id_livro).where(
                Avaliacao.id_usuario == user_id, Avaliacao.is_removida.is_(False)
            ),
        )
    )
    return set(db.scalars(interactions))


def _select_diverse(
    ranked: list[tuple[float, int, str, str]],
    authors_by_book: dict[int, list[tuple[int, str]]],
    genres_by_book: dict[int, list[tuple[int, str]]],
    limit: int,
) -> list[tuple[float, int, str, str]]:
    """Keep recommendations useful without filling a shelf with one author or genre."""
    selected: list[tuple[float, int, str, str]] = []
    selected_ids: set[int] = set()
    author_counts: Counter[int] = Counter()
    genre_counts: Counter[int] = Counter()

    for item in ranked:
        book_id = item[1]
        author_ids = [author_id for author_id, _ in authors_by_book[book_id]]
        genre_ids = [genre_id for genre_id, _ in genres_by_book[book_id]]
        if any(author_counts[author_id] >= 2 for author_id in author_ids):
            continue
        if genre_ids and all(genre_counts[genre_id] >= 3 for genre_id in genre_ids):
            continue
        selected.append(item)
        selected_ids.add(book_id)
        author_counts.update(author_ids)
        genre_counts.update(genre_ids)
        if len(selected) == limit:
            return selected

    for item in ranked:
        if item[1] not in selected_ids:
            selected.append(item)
            if len(selected) == limit:
                break
    return selected


def _book_context(db: DB, books: list[Livro]):
    """Reuse public aggregates briefly; user-specific signals are never cached here."""
    global _context_cache
    key = tuple(book.id_livro for book in books)
    bind = db.get_bind()
    with _CONTEXT_CACHE_LOCK:
        cached = _context_cache
        if cached and cached[0] is bind and cached[1] == key and monotonic() < cached[2]:
            context = cached[3]
        else:
            context = _compute_book_context(db, books)
            _context_cache = (bind, key, monotonic() + _CONTEXT_CACHE_TTL_SECONDS, context)
    # Callers can access book IDs outside the public catalog using defaultdict;
    # give each request its own dictionaries to avoid modifying shared state.
    return (defaultdict(list, context[0]), defaultdict(list, context[1]), *context[2:])


def _compute_book_context(db: DB, books: list[Livro]):
    ids = [book.id_livro for book in books]
    authors_by_book: dict[int, list[tuple[int, str]]] = defaultdict(list)
    genres_by_book: dict[int, list[tuple[int, str]]] = defaultdict(list)
    if ids:
        for book_id, author_id, name in db.execute(
            select(LivroAutor.id_livro, Autor.id_autor, Autor.nome)
            .join(Autor, Autor.id_autor == LivroAutor.id_autor)
            .where(LivroAutor.id_livro.in_(ids))
        ):
            authors_by_book[book_id].append((author_id, name))
        for book_id, genre_id, name in db.execute(
            select(
                LivroGeneroCanonico.id_livro,
                GeneroCanonico.id_genero_canonico,
                GeneroCanonico.nome,
            )
            .join(
                GeneroCanonico,
                GeneroCanonico.id_genero_canonico == LivroGeneroCanonico.id_genero_canonico,
            )
            .where(
                LivroGeneroCanonico.id_livro.in_(ids),
                GeneroCanonico.ativo.is_(True),
                GeneroCanonico.slug != ADULT_GENRE_SLUG,
            )
        ):
            genres_by_book[book_id].append((genre_id, name))

    rating_rows = db.execute(
        select(
            Avaliacao.id_livro,
            func.avg(Avaliacao.nota),
            func.count(Avaliacao.id_avaliacao),
        )
        .where(Avaliacao.is_removida.is_(False), Avaliacao.id_livro.in_(ids))
        .group_by(Avaliacao.id_livro)
    ).all()
    ratings = {book_id: (float(average), int(count)) for book_id, average, count in rating_rows}
    total_accesses = dict(
        db.execute(
            select(AcessoLivro.id_livro, func.count(AcessoLivro.id_acesso))
            .where(AcessoLivro.id_livro.in_(ids))
            .group_by(AcessoLivro.id_livro)
        ).all()
    )

    since = datetime.now(UTC) - timedelta(days=7)
    weekly_events = db.execute(
        select(
            AcessoLivro.id_livro,
            AcessoLivro.id_usuario,
            AcessoLivro.data_hora,
        ).where(AcessoLivro.data_hora >= since, AcessoLivro.id_livro.in_(ids))
    ).all()
    authenticated_days: set[tuple[int, int, object]] = set()
    anonymous_accesses: Counter[int] = Counter()
    for book_id, user_id, accessed_at in weekly_events:
        if user_id is None:
            anonymous_accesses[book_id] += 1
        else:
            authenticated_days.add((book_id, user_id, accessed_at.date()))
    authenticated_accesses = Counter(book_id for book_id, _, _ in authenticated_days)
    weekly_scores = {
        book_id: authenticated_accesses[book_id] + anonymous_accesses[book_id] * 0.25
        for book_id in set(authenticated_accesses) | set(anonymous_accesses)
    }
    weekly_counts = {
        book_id: authenticated_accesses[book_id] + anonymous_accesses[book_id]
        for book_id in set(authenticated_accesses) | set(anonymous_accesses)
    }
    return (
        authors_by_book,
        genres_by_book,
        ratings,
        total_accesses,
        weekly_scores,
        weekly_counts,
    )


def _public_books(db: DB, user=None) -> list[Livro]:
    """Only official catalog titles are eligible for discovery and feeds."""
    return list(
        db.scalars(
            select(Livro)
            .where(
                Livro.status_publicacao == "publicado",
                Livro.status_bloqueado.is_(False),
                Livro.origem == "catalogo",
                visible_book_filter(user),
            )
            .order_by(Livro.id_livro.desc())
        ).all()
    )


def _feed_book_payload(
    db: DB,
    books_by_id: dict[int, Livro],
    book_ids: list[int],
    ratings: dict[int, tuple[float, int]],
    total_accesses: dict[int, int],
) -> dict[int, dict]:
    enriched = catalog_books(db, [books_by_id[book_id] for book_id in book_ids])
    payloads = {}
    for item in enriched:
        # catalog_books returns ORM instances for nested authors and genres.
        # Convert them through the public schema here because discovery routes
        # return plain dictionaries without a FastAPI response_model.
        book = CatalogBookPublic.model_validate(item).model_dump(mode="json")
        book_id = book["id_livro"]
        average, review_count = ratings.get(book_id, (0, 0))
        payloads[book_id] = {
            **book,
            "nota_media": average,
            "total_avaliacoes": review_count,
            "total_acessos": int(total_accesses.get(book_id, 0)),
        }
    return payloads


@router.get("/books/lookup", response_model=list[CatalogBookPublic])
def lookup_books(
    db: DB, user: OptionalReader, ids: str = Query(default="", max_length=2000)
) -> list[dict]:
    """Fetch up to 100 requested public books in one catalog query batch."""
    parts = ids.split(",") if ids else []
    if len(parts) > 100 or any(not part.isascii() or not part.isdecimal() for part in parts):
        raise HTTPException(422, "Provide at most 100 positive book IDs")
    book_ids = list(dict.fromkeys(int(part) for part in parts))
    if any(book_id <= 0 or book_id > 9223372036854775807 for book_id in book_ids):
        raise HTTPException(422, "Provide at most 100 positive book IDs")
    if not book_ids:
        return []
    books = db.scalars(
        select(Livro).where(
            Livro.id_livro.in_(book_ids),
            Livro.status_publicacao == "publicado",
            Livro.status_bloqueado.is_(False),
            visible_book_filter(user),
        )
    ).all()
    by_id = {book.id_livro: book for book in books}
    return catalog_books(db, [by_id[book_id] for book_id in book_ids if book_id in by_id])


@router.get("/me/genre-shelves", response_model=list[GenreShelfPublic])
def genre_shelves(db: DB, user: Reader) -> list[dict]:
    """Personalize shelves by reading taste and rank their books by reader feedback."""
    books = _public_books(db, user)
    if not books:
        return []
    authors, genres_by_book, ratings, accesses, _, _ = _book_context(db, books)
    preferences = db.execute(
        select(PreferenciaGeneroUsuario.id_genero_canonico, PreferenciaGeneroUsuario.tipo).where(
            PreferenciaGeneroUsuario.id_usuario == user.id
        )
    ).all()
    interested = {genre_id for genre_id, kind in preferences if kind == "interesse"}
    excluded = {genre_id for genre_id, kind in preferences if kind == "nao_interessa"}

    interactions: Counter[int] = Counter()
    for progress in db.scalars(
        select(ProgressoLeitura).where(ProgressoLeitura.id_usuario == user.id)
    ):
        interactions[progress.id_livro] += 5 if progress.concluido_em else 2
    for item in db.scalars(select(ItemLista).where(ItemLista.id_usuario == user.id)):
        interactions[item.id_livro] += 3 if item.tipo == "favorito" else 1
    for review in db.scalars(
        select(Avaliacao).where(Avaliacao.id_usuario == user.id, Avaliacao.is_removida.is_(False))
    ):
        interactions[review.id_livro] += _rating_weight(review.nota)
    for book_id, seconds in db.execute(
        select(
            SessaoLeitura.id_livro, func.coalesce(func.sum(SessaoLeitura.tempo_ativo_segundos), 0)
        )
        .where(SessaoLeitura.id_usuario == user.id)
        .group_by(SessaoLeitura.id_livro)
    ):
        interactions[book_id] += min(float(seconds) / 1800, 2)

    genre_affinity: Counter[int] = Counter({genre_id: 4 for genre_id in interested})
    author_affinity: Counter[int] = Counter()
    for book_id, weight in interactions.items():
        for genre_id, _ in genres_by_book[book_id]:
            genre_affinity[genre_id] += weight
        for author_id, _ in authors[book_id]:
            author_affinity[author_id] += weight

    candidates = [
        book
        for book in books
        if not any(genre_id in excluded for genre_id, _ in genres_by_book[book.id_livro])
    ]
    if not candidates:
        return []
    max_genre = max((value for value in genre_affinity.values() if value > 0), default=0)
    max_author = max((value for value in author_affinity.values() if value > 0), default=0)
    max_reads = max((log1p(accesses.get(book.id_livro, 0)) for book in candidates), default=0)
    rating_count = sum(count for _, count in ratings.values())
    global_rating = (
        sum(avg * count for avg, count in ratings.values()) / rating_count if rating_count else 3
    )

    def score(book: Livro) -> float:
        average, count = ratings.get(book.id_livro, (0, 0))
        bayesian_rating = (count * average + 5 * global_rating) / (count + 5) / 5
        popularity = _normalize(log1p(accesses.get(book.id_livro, 0)), max_reads)
        author_taste = max(
            (
                _normalize(max(author_affinity[author_id], 0), max_author)
                for author_id, _ in authors[book.id_livro]
            ),
            default=0,
        )
        return 0.45 * bayesian_rating + 0.35 * popularity + 0.20 * author_taste

    groups: dict[int, list[tuple[float, Livro]]] = defaultdict(list)
    for book in candidates:
        book_score = score(book)
        for genre_id, _ in genres_by_book[book.id_livro]:
            groups[genre_id].append((book_score, book))
    genre_rows = {
        genre.id_genero_canonico: genre
        for genre in db.scalars(
            select(GeneroCanonico).where(
                GeneroCanonico.id_genero_canonico.in_(groups), GeneroCanonico.ativo.is_(True)
            )
        )
    }
    shelves = []
    for genre_id, values in groups.items():
        genre = genre_rows.get(genre_id)
        if not genre:
            continue
        best = sorted(values, key=lambda item: (item[0], item[1].id_livro), reverse=True)[:6]
        affinity = _normalize(max(genre_affinity[genre_id], 0), max_genre)
        quality = sum(value for value, _ in best) / len(best)
        shelves.append((0.75 * affinity + 0.25 * quality, genre, best))
    shelves.sort(key=lambda item: (-item[0], item[1].nome.casefold(), item[1].id_genero_canonico))
    shelves = shelves[:4]
    chosen = {book.id_livro: book for _, _, values in shelves for _, book in values}
    payloads = _feed_book_payload(db, chosen, list(chosen), ratings, accesses)
    return [
        {"genre": genre, "books": [payloads[book.id_livro] for _, book in values]}
        for _, genre, values in shelves
    ]


@router.get("/books/rankings/{ranking}", response_model=list[FeedBook])
def ranked_books(
    ranking: Literal["popular", "top-rated"], db: DB, user: OptionalReader
) -> list[dict]:
    """Return the first 30 public books by lifetime reads or average rating."""
    reads = (
        select(AcessoLivro.id_livro, func.count(AcessoLivro.id_acesso).label("total"))
        .group_by(AcessoLivro.id_livro)
        .subquery()
    )
    ratings = (
        select(
            Avaliacao.id_livro,
            func.avg(Avaliacao.nota).label("average"),
            func.count(Avaliacao.id_avaliacao).label("total"),
        )
        .where(Avaliacao.is_removida.is_(False))
        .group_by(Avaliacao.id_livro)
        .subquery()
    )
    read_count = func.coalesce(reads.c.total, 0)
    average = func.coalesce(ratings.c.average, 0)
    review_count = func.coalesce(ratings.c.total, 0)
    order = (
        (read_count.desc(), average.desc(), review_count.desc())
        if ranking == "popular"
        else (average.desc(), review_count.desc(), read_count.desc())
    )
    rows = db.execute(
        select(Livro, read_count, average, review_count)
        .outerjoin(reads, reads.c.id_livro == Livro.id_livro)
        .outerjoin(ratings, ratings.c.id_livro == Livro.id_livro)
        .where(
            Livro.status_publicacao == "publicado",
            Livro.status_bloqueado.is_(False),
            Livro.origem == "catalogo",
            visible_book_filter(user),
        )
        .order_by(*order, Livro.id_livro.desc())
        .limit(30)
    ).all()
    books = [row[0] for row in rows]
    books_by_id = {book.id_livro: book for book in books}
    rating_values = {row[0].id_livro: (float(row[2]), int(row[3])) for row in rows}
    access_values = {row[0].id_livro: int(row[1]) for row in rows}
    ids = [book.id_livro for book in books]
    payloads = _feed_book_payload(db, books_by_id, ids, rating_values, access_values)
    return [payloads[book_id] for book_id in ids]


@router.get("/books/trending", response_model=list[RecommendationPublic])
def trending_books(
    db: DB,
    user: OptionalReader,
    limit: int = Query(default=12, ge=1, le=50),
) -> list[dict]:
    books = _public_books(db, user)
    if not books:
        return []
    books_by_id = {book.id_livro: book for book in books}
    (
        _authors,
        _genres,
        ratings,
        total_accesses,
        weekly_scores,
        weekly_counts,
    ) = _book_context(db, books)
    global_average = (
        sum(average * count for average, count in ratings.values())
        / sum(count for _, count in ratings.values())
        if ratings
        else 0
    )

    def rank(book: Livro):
        average, count = ratings.get(book.id_livro, (0, 0))
        bayesian_rating = (count * average + 5 * global_average) / (count + 5)
        return (
            weekly_scores.get(book.id_livro, 0),
            bayesian_rating,
            total_accesses.get(book.id_livro, 0),
            book.id_livro,
        )

    ranked = sorted(books, key=rank, reverse=True)[:limit]
    payloads = _feed_book_payload(
        db, books_by_id, [book.id_livro for book in ranked], ratings, total_accesses
    )
    result = []
    for book in ranked:
        weekly_count = weekly_counts.get(book.id_livro, 0)
        reason = (
            f"{weekly_count} read{'s' if weekly_count != 1 else ''} this week"
            if weekly_count
            else "Popular with LivrUSP readers"
        )
        result.append(
            {"book": payloads[book.id_livro], "reason": reason, "reason_type": "trending"}
        )
    return result


@router.get("/me/recommendations", response_model=list[RecommendationPublic])
def recommendations(
    db: DB,
    user: Reader,
    limit: int = Query(default=12, ge=1, le=50),
) -> list[dict]:
    books = _public_books(db, user)
    if not books:
        return []
    books_by_id = {book.id_livro: book for book in books}
    (
        authors_by_book,
        genres_by_book,
        ratings,
        total_accesses,
        weekly_scores,
        _weekly_counts,
    ) = _book_context(db, books)

    interaction_weights: Counter[int] = Counter()
    excluded_book_ids = _recommendation_excluded_ids(db, user.id)
    preference_rows = db.execute(
        select(
            PreferenciaGeneroUsuario.id_genero_canonico,
            PreferenciaGeneroUsuario.tipo,
        ).where(PreferenciaGeneroUsuario.id_usuario == user.id)
    ).all()
    interested_genres = {genre_id for genre_id, kind in preference_rows if kind == "interesse"}
    excluded_genres = {genre_id for genre_id, kind in preference_rows if kind == "nao_interessa"}
    for progress in db.scalars(
        select(ProgressoLeitura).where(ProgressoLeitura.id_usuario == user.id)
    ):
        interaction_weights[progress.id_livro] += 5 if progress.concluido_em else 2
    for item in db.scalars(select(ItemLista).where(ItemLista.id_usuario == user.id)):
        interaction_weights[item.id_livro] += 3 if item.tipo == "favorito" else 1
    for review in db.scalars(
        select(Avaliacao).where(Avaliacao.id_usuario == user.id, Avaliacao.is_removida.is_(False))
    ):
        interaction_weights[review.id_livro] += _rating_weight(review.nota)
    for book_id, active_seconds in db.execute(
        select(
            SessaoLeitura.id_livro,
            func.coalesce(func.sum(SessaoLeitura.tempo_ativo_segundos), 0),
        )
        .where(SessaoLeitura.id_usuario == user.id)
        .group_by(SessaoLeitura.id_livro)
    ):
        interaction_weights[book_id] += min(float(active_seconds) / 1800, 2)

    genre_affinity: Counter[int] = Counter()
    author_affinity: Counter[int] = Counter()
    genre_names = {
        genre_id: name
        for genre_id, name in db.execute(
            select(GeneroCanonico.id_genero_canonico, GeneroCanonico.nome).where(
                GeneroCanonico.id_genero_canonico.in_(interested_genres)
            )
        )
    }
    for genre_id in interested_genres:
        # Explicit onboarding choices are a strong signal until reading history takes over.
        genre_affinity[genre_id] += 4
    for book_id, weight in interaction_weights.items():
        for genre_id, name in genres_by_book[book_id]:
            if len(name.strip()) < 3:
                continue
            genre_affinity[genre_id] += weight
        for author_id, _ in authors_by_book[book_id]:
            author_affinity[author_id] += weight

    max_genre = max((value for value in genre_affinity.values() if value > 0), default=0)
    max_author = max((value for value in author_affinity.values() if value > 0), default=0)
    max_weekly = max((log1p(value) for value in weekly_scores.values()), default=0)
    has_preferences = max_genre > 0 or max_author > 0
    global_average = (
        sum(average * count for average, count in ratings.values())
        / sum(count for _, count in ratings.values())
        if ratings
        else 0
    )
    candidates = [
        book
        for book in books
        if book.id_livro not in excluded_book_ids
        and not {genre_id for genre_id, _name in genres_by_book[book.id_livro]}.intersection(
            excluded_genres
        )
    ]
    ranked: list[tuple[float, int, str, str]] = []

    for book in candidates:
        book_id = book.id_livro
        genre_values = [
            (genre_affinity[genre_id], name)
            for genre_id, name in genres_by_book[book_id]
            if len(name.strip()) >= 3
        ]
        author_values = [
            (author_affinity[author_id], name) for author_id, name in authors_by_book[book_id]
        ]
        best_genre = max(genre_values, default=(0, ""))
        best_author = max(author_values, default=(0, ""))
        genre_score = _normalize(max(best_genre[0], 0), max_genre)
        author_score = _normalize(max(best_author[0], 0), max_author)
        weekly_score = _normalize(log1p(weekly_scores.get(book_id, 0)), max_weekly)
        average, count = ratings.get(book_id, (0, 0))
        bayesian_rating = (count * average + 5 * global_average) / (count + 5)
        rating_score = bayesian_rating / 5 if global_average else 0

        if has_preferences:
            score = (
                0.5 * genre_score + 0.25 * author_score + 0.15 * weekly_score + 0.1 * rating_score
            )
            if genre_score >= author_score and genre_score > 0:
                genre_name = genre_names.get(best_genre[0], best_genre[1])
                reason, reason_type = f"Because you enjoy {genre_name}", "genre"
            elif author_score > 0:
                reason, reason_type = f"Because you read {best_author[1]}", "author"
            elif weekly_score > 0:
                reason, reason_type = "Trending among readers this week", "trending"
            elif rating_score > 0:
                reason, reason_type = "Recommended for its reader ratings", "rating"
            else:
                reason, reason_type = "A new discovery for your shelf", "discovery"
        else:
            age_days = (
                max(0, (datetime.now(UTC).date() - book.data_publicacao).days)
                if book.data_publicacao is not None
                else None
            )
            freshness = 1 / (1 + age_days / 365) if age_days is not None else 0
            score = 0.55 * weekly_score + 0.35 * rating_score + 0.1 * freshness
            if weekly_score > 0:
                reason, reason_type = "Trending among readers this week", "trending"
            elif rating_score > 0:
                reason, reason_type = "A reader favorite to get you started", "rating"
            else:
                reason, reason_type = "A new discovery for your shelf", "discovery"
        ranked.append((score, book_id, reason, reason_type))

    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
    selected = _select_diverse(ranked, authors_by_book, genres_by_book, limit)
    payloads = _feed_book_payload(
        db, books_by_id, [item[1] for item in selected], ratings, total_accesses
    )
    return [
        {"book": payloads[book_id], "reason": reason, "reason_type": reason_type}
        for _score, book_id, reason, reason_type in selected
    ]
