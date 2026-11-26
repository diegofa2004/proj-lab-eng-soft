from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import case, column, delete, func, or_, select, table
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.endpoints.catalog import grant_publish
from app.api.platform import lock_reader, save
from app.api.reading_progress import apply_reading_progress
from app.content_rating import visible_book_filter
from app.core.deps import get_current_user, optional_reader
from app.db.session import get_db
from app.models.acesso_livro import AcessoLivro
from app.models.autor import Autor
from app.models.avaliacao import Avaliacao
from app.models.capa_livro import CapaLivro
from app.models.genero import Genero
from app.models.genero_canonico import GeneroCanonico
from app.models.item_lista import ItemLista
from app.models.livro import Livro
from app.models.livro_autor import LivroAutor
from app.models.livro_genero import LivroGenero
from app.models.livro_genero_canonico import LivroGeneroCanonico
from app.models.nota_pessoal import NotaPessoal
from app.models.progresso_leitura import ProgressoLeitura
from app.models.user import User
from app.schemas.autor import AutorPublic
from app.schemas.avaliacao import AvaliacaoCreate, AvaliacaoPublic
from app.schemas.genero import GeneroPublic
from app.schemas.genero_canonico import GeneroCanonicoPublic
from app.schemas.item_lista import ItemListaCreate, ItemListaPublic
from app.schemas.livro import LivroCreate, LivroPublic
from app.schemas.nota_pessoal import NotaPessoalCreate, NotaPessoalPublic, NotaPessoalUpdate
from app.schemas.progresso_leitura import ProgressoLeituraPublic, ProgressoLeituraUpdate

router = APIRouter(prefix="/books", tags=["books"])
reviews_router = APIRouter(prefix="/reviews", tags=["reviews"])
notes_router = APIRouter(prefix="/notes", tags=["notes"])
users_router = APIRouter(prefix="/users/me", tags=["users"])


class CatalogBookPublic(LivroPublic):
    capa_url: str | None = None
    autores: list[AutorPublic] = Field(default_factory=list)
    generos: list[GeneroPublic] = Field(default_factory=list)
    generos_canonicos: list[GeneroCanonicoPublic] = Field(default_factory=list)


class CatalogSearchBook(CatalogBookPublic):
    nota_media: float
    total_avaliacoes: int
    total_acessos: int


class CatalogSearchPage(BaseModel):
    items: list[CatalogSearchBook]
    total: int
    page: int
    page_size: int


def catalog_books(db: Session, books: list[Livro]) -> list[dict]:
    if not books:
        return []
    ids = [book.id_livro for book in books]
    covered_ids = set(
        db.scalars(select(CapaLivro.id_livro).where(CapaLivro.id_livro.in_(ids))).all()
    )
    authors: dict[int, list[Autor]] = {book_id: [] for book_id in ids}
    genres: dict[int, list[Genero]] = {book_id: [] for book_id in ids}
    canonical_genres: dict[int, list[GeneroCanonico]] = {book_id: [] for book_id in ids}
    for book_id, author in db.execute(
        select(LivroAutor.id_livro, Autor)
        .join(Autor, LivroAutor.id_autor == Autor.id_autor)
        .where(LivroAutor.id_livro.in_(ids))
        .order_by(Autor.nome)
    ):
        authors[book_id].append(author)
    for book_id, genre in db.execute(
        select(LivroGenero.id_livro, Genero)
        .join(Genero, LivroGenero.id_genero == Genero.id_genero)
        .where(LivroGenero.id_livro.in_(ids))
        .order_by(Genero.nome)
    ):
        genres[book_id].append(genre)
    for book_id, genre in db.execute(
        select(LivroGeneroCanonico.id_livro, GeneroCanonico)
        .join(
            GeneroCanonico,
            LivroGeneroCanonico.id_genero_canonico == GeneroCanonico.id_genero_canonico,
        )
        .where(
            LivroGeneroCanonico.id_livro.in_(ids),
            GeneroCanonico.ativo.is_(True),
        )
        .order_by(
            LivroGeneroCanonico.principal.desc(),
            LivroGeneroCanonico.confianca.desc(),
            GeneroCanonico.ordem_exibicao,
        )
    ):
        canonical_genres[book_id].append(genre)
    return [
        {
            **LivroPublic.model_validate(book).model_dump(),
            "capa_url": (
                f"/v2/books/{book.id_livro}/cover" if book.id_livro in covered_ids else None
            ),
            "autores": authors[book.id_livro],
            "generos": genres[book.id_livro],
            "generos_canonicos": canonical_genres[book.id_livro],
        }
        for book in books
    ]


def get_public_book(db: Session, book_id: int, user: User | None = None) -> Livro:
    book = db.scalar(
        select(Livro).where(
            Livro.id_livro == book_id,
            Livro.status_publicacao == "publicado",
            Livro.status_bloqueado.is_(False),
            visible_book_filter(user),
        )
    )
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")
    return book


def book_response(book: Livro) -> dict:
    result = LivroPublic.model_validate(book).model_dump()
    result["rating"] = result.pop("nota_media", 0) if "nota_media" in result else 0
    return result


@router.get("", response_model=list[CatalogBookPublic])
def search_books(
    q: str | None = None,
    title: str | None = None,
    author: str | None = None,
    genre: str | None = None,
    publication_date: date | None = None,
    sort: str | None = Query(default=None, pattern="^(popularity|rating)$"),
    db: Session = Depends(get_db),
    user: User | None = Depends(optional_reader),
) -> list[dict]:
    query = select(Livro).where(
        Livro.status_publicacao == "publicado",
        Livro.status_bloqueado.is_(False),
        visible_book_filter(user),
    )
    if title:
        query = query.where(Livro.titulo.ilike(f"%{title}%"))
    if q:
        query = query.where(
            or_(
                Livro.titulo.ilike(f"%{q}%"),
                Livro.id_livro.in_(
                    select(LivroAutor.id_livro)
                    .join(Autor, LivroAutor.id_autor == Autor.id_autor)
                    .where(Autor.nome.ilike(f"%{q}%"))
                ),
            )
        )
    if publication_date:
        query = query.where(Livro.data_publicacao == publication_date)
    if author:
        query = query.where(
            Livro.id_livro.in_(
                select(LivroAutor.id_livro).join(Autor).where(Autor.nome.ilike(f"%{author}%"))
            )
        )
    if genre:
        query = query.where(
            Livro.id_livro.in_(
                select(LivroGeneroCanonico.id_livro)
                .join(GeneroCanonico)
                .where(
                    or_(
                        GeneroCanonico.nome.ilike(genre),
                        GeneroCanonico.slug.ilike(genre),
                    ),
                    GeneroCanonico.ativo.is_(True),
                )
            )
        )
    publication_year = func.coalesce(
        func.extract("year", Livro.data_publicacao), Livro.ano_publicacao_original
    )
    if sort == "popularity":
        count = (
            select(func.count(AcessoLivro.id_acesso))
            .where(AcessoLivro.id_livro == Livro.id_livro)
            .correlate(Livro)
            .scalar_subquery()
        )
        query = query.order_by(count.desc(), Livro.id_livro.desc())
    elif sort == "rating":
        average = (
            select(func.avg(Avaliacao.nota))
            .where(Avaliacao.id_livro == Livro.id_livro, Avaliacao.is_removida.is_(False))
            .correlate(Livro)
            .scalar_subquery()
        )
        query = query.order_by(func.coalesce(average, 0).desc(), Livro.id_livro.desc())
    else:
        query = query.order_by(
            publication_year.desc().nullslast(),
            Livro.data_publicacao.desc().nullslast(),
            Livro.id_livro.desc(),
        )
    return catalog_books(db, list(db.scalars(query).all()))


@router.get("/search", response_model=CatalogSearchPage)
def search_catalog_page(
    db: Session = Depends(get_db),
    user: User | None = Depends(optional_reader),
    q: str = Query(default="", max_length=200),
    author: str = Query(default="", max_length=200),
    genre: str = Query(default="", max_length=200),
    source: Literal["catalogo", "usuario"] | None = None,
    min_rating: int = Query(default=0, ge=0, le=5),
    sort: Literal["relevance", "popularity", "rating", "newest", "oldest", "title"] = "relevance",
    page: int = Query(default=1, ge=1, le=1000000),
    page_size: int = Query(default=12, ge=1, le=100),
) -> dict:
    public = table(
        "v_catalogo_publico",
        column("id_livro"),
        column("nota_media"),
        column("total_avaliacoes"),
        column("total_acessos"),
        schema="plataforma",
    )
    base = (
        select(Livro, public.c.nota_media, public.c.total_avaliacoes, public.c.total_acessos)
        .join(public, Livro.id_livro == public.c.id_livro)
        .where(visible_book_filter(user))
    )
    if q:
        base = base.where(
            or_(
                Livro.titulo.ilike(f"%{q}%"),
                Livro.id_livro.in_(
                    select(LivroAutor.id_livro).join(Autor).where(Autor.nome.ilike(f"%{q}%"))
                ),
            )
        )
    if author:
        base = base.where(
            Livro.id_livro.in_(
                select(LivroAutor.id_livro).join(Autor).where(Autor.nome.ilike(f"%{author}%"))
            )
        )
    if genre:
        base = base.where(
            Livro.id_livro.in_(
                select(LivroGeneroCanonico.id_livro)
                .join(GeneroCanonico)
                .where(
                    or_(GeneroCanonico.nome.ilike(genre), GeneroCanonico.slug.ilike(genre)),
                    GeneroCanonico.ativo.is_(True),
                )
            )
        )
    if source:
        base = base.where(Livro.origem == source)
    if min_rating:
        base = base.where(public.c.nota_media >= min_rating)

    publication_year = func.coalesce(
        func.extract("year", Livro.data_publicacao), Livro.ano_publicacao_original
    )
    orders = {
        "popularity": (
            public.c.total_acessos.desc(),
            public.c.nota_media.desc(),
            Livro.id_livro.desc(),
        ),
        "rating": (
            public.c.nota_media.desc(),
            public.c.total_avaliacoes.desc(),
            public.c.total_acessos.desc(),
            Livro.id_livro.desc(),
        ),
        "newest": (
            publication_year.desc().nullslast(),
            Livro.data_publicacao.desc().nullslast(),
            Livro.id_livro.asc(),
        ),
        "oldest": (
            publication_year.asc().nullslast(),
            Livro.data_publicacao.asc().nullslast(),
            Livro.id_livro.asc(),
        ),
        "title": (func.lower(Livro.titulo).asc(), Livro.id_livro.asc()),
    }
    default_order = (
        publication_year.desc().nullslast(),
        Livro.data_publicacao.desc().nullslast(),
        Livro.id_livro.desc(),
    )
    if q:
        default_order = (case((Livro.titulo.ilike(f"{q}%"), 0), else_=1), *default_order)
    query = (
        base.add_columns(func.count().over().label("total"))
        .order_by(*orders.get(sort, default_order))
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    rows = db.execute(query).all()
    total = (
        int(rows[0].total)
        if rows
        else int(db.scalar(base.with_only_columns(func.count()).order_by(None)) or 0)
    )
    books = catalog_books(db, [row[0] for row in rows])
    for book, row in zip(books, rows):
        book.update(
            nota_media=float(row[1]), total_avaliacoes=int(row[2]), total_acessos=int(row[3])
        )
    return {"items": books, "total": total, "page": page, "page_size": page_size}


@router.get("/{book_id}", response_model=CatalogBookPublic)
def get_book(
    book_id: int, db: Session = Depends(get_db), user: User | None = Depends(optional_reader)
) -> dict:
    return catalog_books(db, [get_public_book(db, book_id, user)])[0]


@router.post("", response_model=LivroPublic, status_code=status.HTTP_201_CREATED)
def publish_book(
    payload: LivroCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Livro:
    grant_publish(db, user)
    if payload.id_publicador is not None and payload.id_publicador != user.id:
        raise HTTPException(status_code=422, detail="Publisher must be the authenticated user")
    if payload.arquivo_conteudo is not None:
        raise HTTPException(status_code=422, detail="Upload content through /v2/books/{id}/content")
    book = Livro(
        titulo=payload.titulo,
        descricao=payload.descricao,
        data_publicacao=payload.data_publicacao,
        arquivo_conteudo="pending",
        total_paginas=payload.total_paginas,
        origem="usuario",
        status_publicacao="rascunho",
        id_publicador=user.id,
    )
    db.add(book)
    db.flush()
    book.arquivo_conteudo = f"/v2/books/{book.id_livro}/content"
    db.commit()
    db.refresh(book)
    return book


@router.get("/{book_id}/read", response_model=LivroPublic)
def read_book(
    book_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Livro:
    return get_public_book(db, book_id, user)


@router.get("/{book_id}/reviews", response_model=list[AvaliacaoPublic])
def get_reviews(
    book_id: int, db: Session = Depends(get_db), user: User | None = Depends(optional_reader)
) -> list[Avaliacao]:
    get_public_book(db, book_id, user)
    return list(
        db.scalars(
            select(Avaliacao).where(Avaliacao.id_livro == book_id, Avaliacao.is_removida.is_(False))
        ).all()
    )


@router.post(
    "/{book_id}/reviews", response_model=AvaliacaoPublic, status_code=status.HTTP_201_CREATED
)
def create_review(
    book_id: int,
    payload: AvaliacaoCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Avaliacao:
    get_public_book(db, book_id, user)
    review = Avaliacao(
        id_usuario=user.id, id_livro=book_id, nota=payload.nota, texto_revisao=payload.texto_revisao
    )
    db.add(review)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Review already exists or conflicts with book constraints"
        ) from error
    db.refresh(review)
    return review


@reviews_router.delete("/{review_id}")
def delete_review(
    review_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    review = db.scalar(
        select(Avaliacao)
        .join(Livro)
        .where(Avaliacao.id_avaliacao == review_id, visible_book_filter(user))
    )
    if review is None or review.is_removida:
        raise HTTPException(status_code=404, detail="Review not found")
    if review.id_usuario != user.id and not user.is_admin:
        raise HTTPException(status_code=403, detail="You cannot delete this review")
    review.is_removida = True
    db.commit()
    return {"message": "Review deleted"}


@users_router.get("/favorites", response_model=list[ItemListaPublic])
def get_favorites(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[ItemLista]:
    return list(
        db.scalars(
            select(ItemLista)
            .join(Livro)
            .where(
                ItemLista.id_usuario == user.id,
                ItemLista.tipo == "favorito",
                visible_book_filter(user),
            )
        ).all()
    )


@users_router.get("/to-read", response_model=list[ItemListaPublic])
def get_to_read(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[ItemLista]:
    return list(
        db.scalars(
            select(ItemLista)
            .join(Livro)
            .where(
                ItemLista.id_usuario == user.id,
                ItemLista.tipo == "ler_depois",
                visible_book_filter(user),
            )
        ).all()
    )


@users_router.post("/lists", response_model=ItemListaPublic, status_code=status.HTTP_201_CREATED)
def add_to_list(
    payload: ItemListaCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ItemLista:
    get_public_book(db, payload.id_livro, user)
    item = ItemLista(id_usuario=user.id, id_livro=payload.id_livro, tipo=payload.tipo)
    db.add(item)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Book is already in this list") from error
    db.refresh(item)
    return item


@users_router.delete("/lists/{book_id}/{list_type}")
def remove_from_list(
    book_id: int,
    list_type: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    if list_type not in {"favorito", "ler_depois"}:
        raise HTTPException(status_code=422, detail="Invalid list type")
    result = db.execute(
        delete(ItemLista).where(
            ItemLista.id_usuario == user.id,
            ItemLista.id_livro == book_id,
            ItemLista.tipo == list_type,
        )
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="List item not found")
    db.commit()
    return {"message": "Book removed from list"}


@users_router.get("/notes", response_model=list[NotaPessoalPublic])
def get_notes(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[NotaPessoal]:
    return list(
        db.scalars(
            select(NotaPessoal)
            .join(Livro)
            .where(NotaPessoal.id_usuario == user.id, visible_book_filter(user))
        ).all()
    )


@users_router.post("/notes", response_model=NotaPessoalPublic, status_code=status.HTTP_201_CREATED)
def create_note(
    payload: NotaPessoalCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> NotaPessoal:
    get_public_book(db, payload.id_livro, user)
    note = NotaPessoal(id_usuario=user.id, **payload.model_dump())
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


@notes_router.patch("/{note_id}", response_model=NotaPessoalPublic)
def update_note(
    note_id: int,
    payload: NotaPessoalUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> NotaPessoal:
    note = db.scalar(
        select(NotaPessoal)
        .join(Livro)
        .where(
            NotaPessoal.id_nota == note_id,
            NotaPessoal.id_usuario == user.id,
            visible_book_filter(user),
        )
    )
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(note, key, value)
    db.commit()
    db.refresh(note)
    return note


@notes_router.delete("/{note_id}")
def delete_note(
    note_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict[str, str]:
    note = db.scalar(
        select(NotaPessoal)
        .join(Livro)
        .where(
            NotaPessoal.id_nota == note_id,
            NotaPessoal.id_usuario == user.id,
            visible_book_filter(user),
        )
    )
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found")
    db.delete(note)
    db.commit()
    return {"message": "Note deleted"}


@router.get("/{book_id}/progress", response_model=ProgressoLeituraPublic)
def get_progress(
    book_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ProgressoLeitura:
    get_public_book(db, book_id, user)
    progress = db.scalar(
        select(ProgressoLeitura).where(
            ProgressoLeitura.id_livro == book_id, ProgressoLeitura.id_usuario == user.id
        )
    )
    if progress is None:
        raise HTTPException(status_code=404, detail="Reading progress not found")
    return progress


@router.patch("/{book_id}/progress", response_model=ProgressoLeituraPublic)
def update_progress(
    book_id: int,
    payload: ProgressoLeituraUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProgressoLeitura:
    book = get_public_book(db, book_id, user)
    if "concluido_em" in payload.model_fields_set:
        raise HTTPException(
            status_code=422, detail="Completion is calculated from reading progress"
        )
    lock_reader(db, user)
    progress = db.scalar(
        select(ProgressoLeitura).where(
            ProgressoLeitura.id_livro == book_id, ProgressoLeitura.id_usuario == user.id
        )
    )
    values = payload.model_dump(exclude_unset=True)
    progress = apply_reading_progress(
        db,
        user,
        book,
        progress,
        values.get("paginas_distintas_lidas"),
        values.get("ultima_posicao"),
        set_position="ultima_posicao" in values,
    )
    return save(db, progress)
