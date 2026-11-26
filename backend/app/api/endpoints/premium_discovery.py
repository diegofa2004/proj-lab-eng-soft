"""Premium semantic discovery, curated themes, and personalized ranking."""

import hashlib
import json
import logging
import math
import os
from collections import defaultdict
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.api.endpoints.recommendations import (
    _book_context,
    _feed_book_payload,
    _public_books,
    _recommendation_excluded_ids,
)
from app.api.platform import DB, Reader, profile_stats
from app.content_rating import ADULT_GENRE_SLUG, is_adult
from app.db.base import (
    Avaliacao,
    BookEmbedding,
    Genero,
    GeneroCanonico,
    ItemLista,
    Livro,
    LivroGenero,
    PreferenciaGeneroUsuario,
    ProgressoLeitura,
    SessaoLeitura,
)

router = APIRouter(prefix="/premium/discovery", tags=["Premium Discovery"])
MODEL_ID = os.getenv("RECOMMENDER_MODEL_ID", "sentence-transformers/all-MiniLM-L6-v2")
FIELD_WEIGHTS = {
    "title": 0.10,
    "description": 0.40,
    "genres": 0.20,
    "gutenberg_subjects": 0.25,
    "authors": 0.05,
}
FIELD_MODEL_IDS = {field: f"{MODEL_ID}:{field}" for field in FIELD_WEIGHTS}
MIN_QUERY_SIMILARITY = 0.15
MAX_QUERY_SCORE_GAP = 0.10
MMR_RELEVANCE_WEIGHT = 0.80
# Diversity may reorder close results, but not promote a much weaker match.
MAX_DIVERSITY_RELEVANCE_GAP = 0.02
MAX_BOOKS_PER_AUTHOR = 2
MAX_DISCOVERY_RESULTS = 10
SEARCH_CANDIDATES = 30
RERANK_MIN_SCORE = 0.001
MAX_RERANK_DIVERSITY_GAP = 0.05
_VECTOR_INDEX_LOCK = Lock()
logger = logging.getLogger(__name__)

THEMES = [
    {
        "slug": "rainy-day-short-stories",
        "title": "Short stories to read on a rainy day",
        "description": "Atmospheric short fiction and story collections for a quiet afternoon.",
        "query": (
            "Atmospheric short stories and short fiction collections, reflective, rainy day, "
            "quiet mood."
        ),
        "format_terms": ("short stor", "short fiction", "story collection", "tales", "contos"),
    },
    {
        "slug": "dark-mysteries",
        "title": "Mysteries with a darker tone",
        "description": "Unsettling mysteries, noir investigations, and suspenseful fiction.",
        "query": "Dark mystery novels, noir detective fiction, unsettling investigation, suspense.",
    },
    {
        "slug": "hopeful-classics",
        "title": "Hopeful classics for a fresh start",
        "description": "Classic literature about resilience, change, and possibility.",
        "query": "Hopeful classic literature about resilience, personal growth, and a fresh start.",
    },
    {
        "slug": "thoughtful-scifi",
        "title": "Thoughtful science fiction",
        "description": "Science fiction that explores people, society, and possible futures.",
        "query": (
            "Thoughtful science fiction about humanity, society, technology, and possible futures."
        ),
    },
]


def _require_premium(db: DB, user: Reader) -> None:
    if user.is_admin:
        return
    if not profile_stats(db, user).get("is_premium", False):
        raise HTTPException(403, "LivrUSP Premium is required for discovery")


def _embed(texts: list[str]) -> list[list[float]]:
    service_url = os.getenv("RECOMMENDER_URL", "http://recommender:8001").rstrip("/")
    request = Request(
        f"{service_url}/v1/embeddings",
        data=json.dumps({"texts": texts}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=90) as response:
            payload = json.loads(response.read())
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        logger.warning("Local recommender request failed: %s", error)
        raise HTTPException(503, "Semantic discovery is temporarily unavailable") from error
    vectors = payload.get("embeddings")
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise HTTPException(503, "The local recommendation model returned an invalid response")
    return vectors


def _rerank(query: str, documents: list[str]) -> list[float]:
    if not documents:
        return []
    service_url = os.getenv("RECOMMENDER_URL", "http://recommender:8001").rstrip("/")
    request = Request(
        f"{service_url}/v1/rerank",
        data=json.dumps({"query": query, "documents": documents}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=90) as response:
            payload = json.loads(response.read())
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        logger.warning("Local reranker request failed: %s", error)
        raise HTTPException(503, "The local search reranker is temporarily unavailable") from error
    scores = payload.get("scores")
    if (
        not isinstance(scores, list)
        or len(scores) != len(documents)
        or any(not isinstance(score, (int, float)) or not math.isfinite(score) for score in scores)
    ):
        raise HTTPException(503, "The local search reranker returned an invalid response")
    return [float(score) for score in scores]


def _lexical_candidates(db: DB, query: str, can_view_adult: bool) -> list[int]:
    """Retrieve English full-text matches without requiring every query word."""
    statement = text("""
        WITH search_query AS (
            SELECT replace(plainto_tsquery('english', :query)::text, ' & ', ' | ')::tsquery AS q
        ), documents AS (
            SELECT b.id_livro,
                setweight(to_tsvector('english', coalesce(b.titulo, '')), 'A') ||
                setweight(to_tsvector('english', coalesce((
                    SELECT string_agg(g.nome, ' ')
                    FROM plataforma.livro_genero lg
                    JOIN plataforma.genero g ON g.id_genero = lg.id_genero
                    WHERE lg.id_livro = b.id_livro
                ), '')), 'B') ||
                setweight(to_tsvector('english', coalesce((
                    SELECT string_agg(gc.nome, ' ')
                    FROM plataforma.livro_genero_canonico lgc
                    JOIN plataforma.genero_canonico gc
                        ON gc.id_genero_canonico = lgc.id_genero_canonico
                    WHERE lgc.id_livro = b.id_livro AND gc.ativo
                ), '')), 'B') ||
                setweight(to_tsvector('english', coalesce((
                    SELECT string_agg(a.nome, ' ')
                    FROM plataforma.livro_autor la
                    JOIN plataforma.autor a ON a.id_autor = la.id_autor
                    WHERE la.id_livro = b.id_livro
                ), '')), 'C') ||
                setweight(to_tsvector('english', left(coalesce(b.descricao, ''), 2400)), 'D') AS doc
            FROM plataforma.livro b
            WHERE b.origem = 'catalogo' AND b.status_publicacao = 'publicado'
                AND NOT b.status_bloqueado
                AND (:can_view_adult OR NOT b.is_adult)
        )
        SELECT d.id_livro FROM documents d CROSS JOIN search_query s
        WHERE d.doc @@ s.q
        ORDER BY ts_rank_cd(d.doc, s.q, 32) DESC, d.id_livro DESC
        LIMIT :limit
    """)
    return list(
        db.scalars(
            statement,
            {"query": query, "limit": SEARCH_CANDIDATES, "can_view_adult": can_view_adult},
        ).all()
    )


def _book_documents(
    db: DB, books: list[Livro]
) -> tuple[
    dict[int, dict[str, str]],
    dict[int, list[tuple[int, str]]],
    dict[int, list[tuple[int, str]]],
]:
    if not books:
        return {}, {}, {}
    authors, genres, *_ = _book_context(db, books)
    gutenberg_ids = [book.id_livro for book in books if book.gutenberg_id is not None]
    subjects: dict[int, list[str]] = defaultdict(list)
    if gutenberg_ids:
        rows = db.execute(
            select(LivroGenero.id_livro, Genero.nome)
            .join(Genero, Genero.id_genero == LivroGenero.id_genero)
            .where(LivroGenero.id_livro.in_(gutenberg_ids))
            .order_by(LivroGenero.id_livro, Genero.nome)
        )
        for book_id, subject in rows:
            if subject.strip():
                subjects[book_id].append(subject.strip())
    documents: dict[int, dict[str, str]] = {}
    for book in books:
        book_id = book.id_livro
        author_names = [name for _, name in authors[book_id]]
        genre_names = [name for _, name in genres[book_id]]
        documents[book_id] = {
            "title": f"Title: {book.titulo}",
            "description": f"Description: {book.descricao[:2400]}",
        }
        if genre_names:
            documents[book_id]["genres"] = f"Genres: {', '.join(genre_names)}"
        if subjects[book_id]:
            documents[book_id]["gutenberg_subjects"] = f"Subjects: {', '.join(subjects[book_id])}"[
                :2400
            ]
        if author_names:
            documents[book_id]["authors"] = f"Authors: {', '.join(author_names)}"
    return documents, authors, genres


def _catalog_vectors(
    db: DB, books: list[Livro]
) -> tuple[
    dict[str, dict[int, list[float]]],
    dict[int, list[tuple[int, str]]],
    dict[int, list[tuple[int, str]]],
]:
    # Search, themes, and personalized recommendations are requested in
    # parallel by the page. Populate the shared catalog index once per API
    # process so the first visit doesn't launch three concurrent model batches.
    with _VECTOR_INDEX_LOCK:
        return _catalog_vectors_locked(db, books)


def _catalog_vectors_locked(
    db: DB, books: list[Livro]
) -> tuple[
    dict[str, dict[int, list[float]]],
    dict[int, list[tuple[int, str]]],
    dict[int, list[tuple[int, str]]],
]:
    documents, authors, genres = _book_documents(db, books)
    hashes = {
        book_id: {
            field: hashlib.sha256(text.encode()).hexdigest()
            for field, text in book_documents.items()
        }
        for book_id, book_documents in documents.items()
    }
    field_by_model_id = {model_id: field for field, model_id in FIELD_MODEL_IDS.items()}
    rows = (
        db.scalars(
            select(BookEmbedding).where(
                BookEmbedding.model_id.in_(list(FIELD_MODEL_IDS.values())),
                BookEmbedding.id_livro.in_(list(documents)),
            )
        ).all()
        if documents
        else []
    )
    stored = {(row.id_livro, field_by_model_id[row.model_id]): row for row in rows}
    vectors: dict[str, dict[int, list[float]]] = {field: {} for field in FIELD_WEIGHTS}
    for (book_id, field), row in stored.items():
        if row.content_hash == hashes[book_id].get(field):
            vectors[field][book_id] = row.embedding

    missing_fields = [
        (book_id, field)
        for book_id, book_documents in documents.items()
        for field in book_documents
        if (book_id, field) not in stored
        or stored[(book_id, field)].content_hash != hashes[book_id][field]
    ]
    for start in range(0, len(missing_fields), 16):
        batch_fields = missing_fields[start : start + 16]
        fresh_vectors = _embed([documents[book_id][field] for book_id, field in batch_fields])
        records = [
            {
                "id_livro": book_id,
                "model_id": FIELD_MODEL_IDS[field],
                "content_hash": hashes[book_id][field],
                "embedding": vector,
            }
            for (book_id, field), vector in zip(batch_fields, fresh_vectors, strict=True)
        ]
        statement = pg_insert(BookEmbedding).values(records)
        db.execute(
            statement.on_conflict_do_update(
                index_elements=[BookEmbedding.id_livro, BookEmbedding.model_id],
                set_={
                    "content_hash": statement.excluded.content_hash,
                    "embedding": statement.excluded.embedding,
                    "atualizado_em": func.current_timestamp(),
                },
            )
        )
        for (book_id, field), vector in zip(batch_fields, fresh_vectors, strict=True):
            vectors[field][book_id] = vector
    if missing_fields:
        db.commit()
    return vectors, authors, genres


def _cosine(left: list[float], right: list[float]) -> float:
    denominator = math.sqrt(sum(value * value for value in left)) * math.sqrt(
        sum(value * value for value in right)
    )
    if not denominator or len(left) != len(right):
        return 0.0
    return sum(a * b for a, b in zip(left, right, strict=True)) / denominator


def _book_field_vectors(
    vectors: dict[str, dict[int, list[float]]], book_id: int
) -> dict[str, list[float]]:
    return {
        field: field_vectors[book_id]
        for field, field_vectors in vectors.items()
        if book_id in field_vectors
    }


def _weighted_similarity(left: dict[str, list[float]], right: dict[str, list[float]]) -> float:
    shared_fields = left.keys() & right.keys()
    total_weight = sum(FIELD_WEIGHTS[field] for field in shared_fields)
    if not total_weight:
        return 0.0
    return (
        sum(FIELD_WEIGHTS[field] * _cosine(left[field], right[field]) for field in shared_fields)
        / total_weight
    )


def _results(db: DB, books: list[Livro], ranked: list[tuple[int, float, str]]) -> list[dict]:
    if not ranked:
        return []
    books_by_id = {book.id_livro: book for book in books}
    _, _, ratings, accesses, *_ = _book_context(db, books)
    payloads = _feed_book_payload(
        db, books_by_id, [book_id for book_id, _, _ in ranked], ratings, accesses
    )
    return [
        {"book": payloads[book_id], "similarity": round(score, 4), "reason": reason}
        for book_id, score, reason in ranked
    ]


def _rank(
    db: DB,
    books: list[Livro],
    vectors: dict[str, dict[int, list[float]]],
    query_vector: list[float],
    *,
    reason: str,
    format_terms: tuple[str, ...] = (),
    limit: int,
) -> list[dict]:
    docs, authors_by_book, _ = _book_documents(db, books)
    query_vectors = {field: query_vector for field in FIELD_WEIGHTS}
    ranked: list[tuple[float, int]] = []
    for book in books:
        if format_terms:
            field_text = " ".join(docs[book.id_livro].values())
            searchable = f"{book.titulo} {book.descricao} {field_text}".casefold()
            if not any(term in searchable for term in format_terms):
                continue
        score = _weighted_similarity(query_vectors, _book_field_vectors(vectors, book.id_livro))
        ranked.append((score, book.id_livro))
    ranked.sort(reverse=True)
    if not ranked:
        return []

    minimum_score = max(MIN_QUERY_SIMILARITY, ranked[0][0] - MAX_QUERY_SCORE_GAP)
    candidates = [item for item in ranked if item[0] >= minimum_score]
    if not candidates:
        return []

    selected: list[tuple[int, float]] = []
    author_counts: dict[int, int] = {}
    remaining = candidates.copy()
    while remaining and len(selected) < min(limit, MAX_DISCOVERY_RESULTS):
        eligible = [
            item
            for item in remaining
            if all(
                author_counts.get(author_id, 0) < MAX_BOOKS_PER_AUTHOR
                for author_id, _ in authors_by_book[item[1]]
            )
        ]
        if not eligible:
            break

        best_relevance = eligible[0][0]
        comparable = [
            item for item in eligible if item[0] >= best_relevance - MAX_DIVERSITY_RELEVANCE_GAP
        ]

        def mmr_score(item: tuple[float, int]) -> float:
            relevance, book_id = item
            redundancy = max(
                (
                    _weighted_similarity(
                        _book_field_vectors(vectors, book_id),
                        _book_field_vectors(vectors, selected_id),
                    )
                    for selected_id, _ in selected
                ),
                default=0.0,
            )
            return MMR_RELEVANCE_WEIGHT * relevance - (1 - MMR_RELEVANCE_WEIGHT) * redundancy

        choice = max(comparable, key=mmr_score)
        remaining.remove(choice)
        score, book_id = choice
        selected.append((book_id, score))
        for author_id, _ in authors_by_book[book_id]:
            author_counts[author_id] = author_counts.get(author_id, 0) + 1

    return _results(db, books, [(book_id, score, reason) for book_id, score in selected])


def _hybrid_search(
    db: DB,
    books: list[Livro],
    vectors: dict[str, dict[int, list[float]]],
    query: str,
    query_vector: list[float],
    limit: int,
    can_view_adult: bool = False,
) -> list[dict]:
    if not books:
        return []
    docs, authors, _ = _book_documents(db, books)
    query_fields = {field: query_vector for field in FIELD_WEIGHTS}
    semantic_scores = {
        book.id_livro: _weighted_similarity(
            query_fields, _book_field_vectors(vectors, book.id_livro)
        )
        for book in books
    }
    semantic_ids = sorted(semantic_scores, key=semantic_scores.get, reverse=True)[
        :SEARCH_CANDIDATES
    ]
    lexical_ids = _lexical_candidates(db, query, can_view_adult)
    # Reciprocal rank fusion combines independent scales without adding raw scores.
    fused: dict[int, float] = defaultdict(float)
    for ranking in (semantic_ids, lexical_ids):
        for position, book_id in enumerate(ranking, 1):
            if book_id in docs:
                fused[book_id] += 1 / (60 + position)
    candidate_ids = sorted(fused, key=lambda book_id: (fused[book_id], book_id), reverse=True)[
        :SEARCH_CANDIDATES
    ]
    documents = []
    for book_id in candidate_ids:
        fields = docs[book_id]
        documents.append(
            ". ".join(
                fields[field]
                for field in ("title", "genres", "gutenberg_subjects", "authors", "description")
                if field in fields
            )[:4000]
        )
    scores = _rerank(query, documents)
    remaining = sorted(
        (
            (score, book_id)
            for score, book_id in zip(scores, candidate_ids, strict=True)
            if score >= RERANK_MIN_SCORE
        ),
        reverse=True,
    )
    chosen: list[tuple[int, float]] = []
    author_counts: dict[int, int] = {}
    while remaining and len(chosen) < min(limit, MAX_DISCOVERY_RESULTS):
        eligible = [
            item
            for item in remaining
            if all(
                author_counts.get(author_id, 0) < MAX_BOOKS_PER_AUTHOR
                for author_id, _ in authors[item[1]]
            )
        ]
        if not eligible:
            break
        best = eligible[0][0]
        relevance_floor = max(best - MAX_RERANK_DIVERSITY_GAP, best * 0.8)
        comparable = [item for item in eligible if item[0] >= relevance_floor]

        def diversity_score(item: tuple[float, int]) -> float:
            relevance, book_id = item
            redundancy = max(
                (
                    _weighted_similarity(
                        _book_field_vectors(vectors, book_id),
                        _book_field_vectors(vectors, selected_id),
                    )
                    for selected_id, _ in chosen
                ),
                default=0.0,
            )
            return MMR_RELEVANCE_WEIGHT * relevance - (1 - MMR_RELEVANCE_WEIGHT) * redundancy

        selected = max(comparable, key=diversity_score)
        remaining.remove(selected)
        score, book_id = selected
        chosen.append((book_id, score))
        for author_id, _ in authors[book_id]:
            author_counts[author_id] = author_counts.get(author_id, 0) + 1
    results = _results(
        db,
        books,
        [(book_id, semantic_scores[book_id], f"Related to “{query}”") for book_id, _ in chosen],
    )
    for result, (_, score) in zip(results, chosen, strict=True):
        result["reranker_score"] = round(score, 6)
    return results


@router.get("/themes")
def get_themes(db: DB, user: Reader) -> list[dict]:
    _require_premium(db, user)
    return [
        {key: value for key, value in theme.items() if key != "query" and key != "format_terms"}
        for theme in THEMES
    ]


@router.get("/search")
def semantic_search(
    db: DB,
    user: Reader,
    q: str = Query(min_length=3, max_length=300),
    limit: int = Query(default=MAX_DISCOVERY_RESULTS, ge=1, le=MAX_DISCOVERY_RESULTS),
) -> dict:
    _require_premium(db, user)
    query = q.strip()
    if len(query) < 3:
        raise HTTPException(422, "Enter at least 3 non-space characters")
    books = _public_books(db, user)
    vectors, _, _ = _catalog_vectors(db, books)
    query_vector = _embed([query])[0]
    results = _hybrid_search(db, books, vectors, query, query_vector, limit, is_adult(user))
    return {"query": query, "results": results}


@router.get("/themes/{slug}/books")
def theme_books(
    slug: str,
    db: DB,
    user: Reader,
    limit: int = Query(default=MAX_DISCOVERY_RESULTS, ge=1, le=MAX_DISCOVERY_RESULTS),
) -> dict:
    _require_premium(db, user)
    theme = next((item for item in THEMES if item["slug"] == slug), None)
    if theme is None:
        raise HTTPException(404, "Discovery theme not found")
    books = _public_books(db, user)
    vectors, _, _ = _catalog_vectors(db, books)
    query_vector = _embed([theme["query"]])[0]
    results = _rank(
        db,
        books,
        vectors,
        query_vector,
        reason=theme["title"],
        format_terms=theme.get("format_terms", ()),
        limit=limit,
    )
    return {
        "theme": {
            key: value for key, value in theme.items() if key not in {"query", "format_terms"}
        },
        "results": results,
    }


@router.get("/recommendations")
def personalized_recommendations(
    db: DB,
    user: Reader,
    limit: int = Query(default=MAX_DISCOVERY_RESULTS, ge=1, le=MAX_DISCOVERY_RESULTS),
) -> dict:
    _require_premium(db, user)
    books = _public_books(db, user)
    if not books:
        return {
            "personalization_status": "ready",
            "message": "No published books are available yet.",
            "results": [],
        }
    vectors, authors_by_book, genres = _catalog_vectors(db, books)
    positive: dict[str, list[tuple[list[float], float]]] = {field: [] for field in FIELD_WEIGHTS}
    negative: dict[str, list[tuple[list[float], float]]] = {field: [] for field in FIELD_WEIGHTS}
    seen_ids = _recommendation_excluded_ids(db, user.id)

    def add_book_signal(
        target: dict[str, list[tuple[list[float], float]]], book_id: int, weight: float
    ) -> None:
        for field, field_vectors in vectors.items():
            if book_id in field_vectors:
                target[field].append((field_vectors[book_id], weight))

    for item in db.scalars(select(ItemLista).where(ItemLista.id_usuario == user.id)):
        if item.tipo == "favorito":
            add_book_signal(positive, item.id_livro, 3.0)
        else:
            add_book_signal(positive, item.id_livro, 0.8)
    for review in db.scalars(
        select(Avaliacao).where(Avaliacao.id_usuario == user.id, Avaliacao.is_removida.is_(False))
    ):
        if review.nota >= 4:
            add_book_signal(positive, review.id_livro, float(review.nota))
        elif review.nota == 3:
            add_book_signal(positive, review.id_livro, 0.6)
        elif review.nota <= 2:
            add_book_signal(negative, review.id_livro, float(3 - review.nota))
    for progress in db.scalars(
        select(ProgressoLeitura).where(ProgressoLeitura.id_usuario == user.id)
    ):
        add_book_signal(positive, progress.id_livro, 2.0 if progress.concluido_em else 0.8)
    for book_id, seconds in db.execute(
        select(SessaoLeitura.id_livro, func.sum(SessaoLeitura.tempo_ativo_segundos))
        .where(SessaoLeitura.id_usuario == user.id)
        .group_by(SessaoLeitura.id_livro)
    ):
        if seconds and seconds >= 300:
            add_book_signal(positive, book_id, min(float(seconds) / 1800, 1.5))

    preference_rows = db.execute(
        select(
            PreferenciaGeneroUsuario.id_genero_canonico,
            PreferenciaGeneroUsuario.tipo,
            GeneroCanonico.nome,
            GeneroCanonico.descricao,
        )
        .join(
            GeneroCanonico,
            GeneroCanonico.id_genero_canonico == PreferenciaGeneroUsuario.id_genero_canonico,
        )
        .where(
            PreferenciaGeneroUsuario.id_usuario == user.id,
            GeneroCanonico.ativo.is_(True),
            GeneroCanonico.slug != ADULT_GENRE_SLUG,
        )
    ).all()
    excluded_genres = {
        genre_id for genre_id, kind, _, _ in preference_rows if kind == "nao_interessa"
    }
    liked_genres = [
        (name, description) for _, kind, name, description in preference_rows if kind == "interesse"
    ]
    if liked_genres:
        genre_vectors = _embed(
            [f"Genre: {name}. {description}" for name, description in liked_genres]
        )
        positive["genres"].extend((vector, 3.5) for vector in genre_vectors)

    if not any(positive.values()):
        return {
            "personalization_status": "needs_preferences",
            "message": (
                "Choose a few genres or save and rate books to build your personal recommendations."
            ),
            "results": [],
        }
    profile_vectors: dict[str, list[float]] = {}
    for field, field_signals in positive.items():
        if not field_signals:
            continue
        positive_weight = sum(weight for _, weight in field_signals)
        profile_vector = [0.0] * len(field_signals[0][0])
        for vector, weight in field_signals:
            for index, value in enumerate(vector):
                profile_vector[index] += value * weight / positive_weight
        for vector, weight in negative[field]:
            for index, value in enumerate(vector):
                profile_vector[index] -= value * min(weight / positive_weight, 0.25)
        profile_vectors[field] = profile_vector

    candidate_books = [
        book
        for book in books
        if book.id_livro not in seen_ids
        and not {genre_id for genre_id, _ in genres[book.id_livro]}.intersection(excluded_genres)
    ]
    scored = [
        (
            book,
            _weighted_similarity(profile_vectors, _book_field_vectors(vectors, book.id_livro)),
        )
        for book in candidate_books
    ]
    scored.sort(key=lambda pair: (pair[1], pair[0].id_livro), reverse=True)
    selected: list[tuple[int, float]] = []
    author_counts: dict[int, int] = {}
    for book, score in scored:
        book_id = book.id_livro
        author_ids = [author_id for author_id, _ in authors_by_book[book_id]]
        if any(author_counts.get(author_id, 0) >= MAX_BOOKS_PER_AUTHOR for author_id in author_ids):
            continue
        selected.append((book_id, score))
        for author_id in author_ids:
            author_counts[author_id] = author_counts.get(author_id, 0) + 1
        if len(selected) == limit:
            break

    results = _results(
        db,
        books,
        [(book_id, score, "Based on your reading taste") for book_id, score in selected],
    )
    return {"personalization_status": "ready", "message": None, "results": results}
