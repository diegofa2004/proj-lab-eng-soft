from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, aliased

from app.api.endpoints.catalog import (
    CONTENT,
    book_chapter_sources,
    generate_book_epub,
    grant_publish,
    is_archived_story_edition,
    owned_book,
)
from app.api.platform import DB, Reader, profile_stats, require, save
from app.content_rating import visible_book_filter
from app.db.base import (
    Autor,
    CapaLivro,
    Capitulo,
    Genero,
    GeneroCanonico,
    Livro,
    LivroAutor,
    LivroGenero,
    LivroGeneroCanonico,
)
from app.models.user import User
from app.schemas.capitulo import (
    CapituloCreate,
    CapituloPublic,
    CapituloReorder,
    CapituloUpdate,
    OwnedBookDetail,
    OwnedBookSummary,
)
from app.schemas.epub import EpubPreview
from app.writing import MAX_CHAPTERS, book_metrics, summary_payload

router = APIRouter(tags=["Writing"])

EDITABLE_STATUSES = {"rascunho", "arquivado"}
CONTENT_DIR = Path(CONTENT)


def _require_editable(db: Session, book: Livro) -> None:
    if book.status_publicacao not in EDITABLE_STATUSES or is_archived_story_edition(db, book):
        raise HTTPException(409, "Published books cannot be edited")


def _lock_book(db: Session, book: Livro) -> None:
    db.scalar(
        select(Livro)
        .where(Livro.id_livro == book.id_livro)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _book_chapters(db: Session, book_id: int) -> list[Capitulo]:
    return list(
        db.scalars(select(Capitulo).where(Capitulo.id_livro == book_id).order_by(Capitulo.ordem))
    )


def _book_detail(db: Session, book: Livro, user: User) -> dict:
    metrics = book_metrics(db, [book])[book.id_livro]
    cover = db.get(CapaLivro, book.id_livro)
    return {
        **summary_payload(
            book,
            metrics,
            bool(user.is_admin or profile_stats(db, user)["pode_publicar"]),
            CONTENT_DIR,
        ),
        "edicao_antiga": is_archived_story_edition(db, book),
        "tem_capa": bool(
            cover and (cover.imagem or (CONTENT_DIR / "covers" / f"{book.id_livro}.jpg").is_file())
        ),
        "autores": db.scalars(
            select(Autor)
            .join(LivroAutor, LivroAutor.id_autor == Autor.id_autor)
            .where(LivroAutor.id_livro == book.id_livro)
            .order_by(Autor.nome)
        ).all(),
        "generos": db.scalars(
            select(Genero)
            .join(LivroGenero, LivroGenero.id_genero == Genero.id_genero)
            .where(LivroGenero.id_livro == book.id_livro)
            .order_by(Genero.nome)
        ).all(),
        "generos_canonicos": db.scalars(
            select(GeneroCanonico)
            .join(
                LivroGeneroCanonico,
                LivroGeneroCanonico.id_genero_canonico == GeneroCanonico.id_genero_canonico,
            )
            .where(LivroGeneroCanonico.id_livro == book.id_livro, GeneroCanonico.ativo.is_(True))
            .order_by(LivroGeneroCanonico.principal.desc(), GeneroCanonico.nome)
        ).all(),
        "capitulos": _book_chapters(db, book.id_livro),
    }


@router.get("/me/books", response_model=list[OwnedBookSummary])
def my_books(db: DB, user: Reader):
    other_edition = aliased(Livro)
    superseded = (
        select(other_edition.id_livro)
        .where(
            other_edition.id_historia == Livro.id_historia,
            other_edition.id_livro != Livro.id_livro,
        )
        .correlate(Livro)
        .exists()
    )
    books = list(
        db.scalars(
            select(Livro)
            .where(
                Livro.id_publicador == user.id,
                visible_book_filter(user),
                or_(
                    Livro.status_publicacao != "arquivado", Livro.id_historia.is_(None), ~superseded
                ),
            )
            .order_by(Livro.id_livro.desc())
        )
    )
    metrics = book_metrics(db, books)
    can_publish = bool(user.is_admin or profile_stats(db, user)["pode_publicar"])
    return [
        summary_payload(book, metrics[book.id_livro], can_publish, CONTENT_DIR) for book in books
    ]


@router.get("/me/books/{book_id}", response_model=OwnedBookDetail)
def owned_book_detail(book_id: int, db: DB, user: Reader):
    return _book_detail(db, owned_book(db, user, book_id), user)


@router.post("/books/{book_id}/epub", response_model=EpubPreview)
def preview_epub(book_id: int, db: DB, user: Reader):
    grant_publish(db, user)
    book = owned_book(db, user, book_id)
    chapters = book_chapter_sources(db, book_id)
    if not chapters:
        raise HTTPException(422, "Write at least one chapter before generating an EPUB")
    authors = ", ".join(
        author.nome
        for author in db.scalars(
            select(Autor)
            .join(LivroAutor, LivroAutor.id_autor == Autor.id_autor)
            .where(LivroAutor.id_livro == book.id_livro)
        )
    )
    result, path = generate_book_epub(book.id_livro, book.titulo, chapters, authors)
    try:
        return {"total_palavras": result.total_palavras, "total_paginas": result.total_paginas}
    finally:
        path.unlink(missing_ok=True)


@router.delete("/books/{book_id}/publication")
def remove_publication(book_id: int, db: DB, user: Reader):
    book = owned_book(db, user, book_id)
    _lock_book(db, book)
    if book.id_publicador != user.id:
        raise HTTPException(404, "Not found")
    if book.status_publicacao != "publicado":
        raise HTTPException(409, "This story is not currently published")
    chapters = _book_chapters(db, book_id)
    if not chapters:
        raise HTTPException(
            409, "Only stories written in the writing studio can be restored to drafts"
        )
    story_id = book.id_historia or book.id_livro
    book.id_historia = story_id
    book.status_publicacao = "arquivado"
    db.flush()
    draft = Livro(
        titulo=book.titulo,
        descricao=book.descricao,
        data_publicacao=book.data_publicacao,
        arquivo_conteudo="pending",
        total_paginas=book.total_paginas,
        paginas_padrao=book.paginas_padrao,
        origem=book.origem,
        status_publicacao="rascunho",
        id_publicador=book.id_publicador,
        id_historia=story_id,
    )
    db.add(draft)
    db.flush()
    draft.arquivo_conteudo = f"/v2/books/{draft.id_livro}/content"
    for chapter in chapters:
        db.add(
            Capitulo(
                id_livro=draft.id_livro,
                ordem=chapter.ordem,
                titulo=chapter.titulo,
                conteudo=chapter.conteudo,
            )
        )
    for author_id in db.scalars(select(LivroAutor.id_autor).where(LivroAutor.id_livro == book_id)):
        db.add(LivroAutor(id_livro=draft.id_livro, id_autor=author_id))
    for genre_id in db.scalars(
        select(LivroGenero.id_genero).where(LivroGenero.id_livro == book_id)
    ):
        db.add(LivroGenero(id_livro=draft.id_livro, id_genero=genre_id))
    for genre in db.scalars(
        select(LivroGeneroCanonico).where(LivroGeneroCanonico.id_livro == book_id)
    ):
        db.add(
            LivroGeneroCanonico(
                id_livro=draft.id_livro,
                id_genero_canonico=genre.id_genero_canonico,
                confianca=genre.confianca,
                origem=genre.origem,
                principal=genre.principal,
            )
        )
    cover = db.get(CapaLivro, book_id)
    if cover:
        image = cover.imagem
        if image is None:
            cover_path = CONTENT_DIR / "covers" / f"{book_id}.jpg"
            image = cover_path.read_bytes() if cover_path.is_file() else None
        if image is not None:
            db.add(
                CapaLivro(
                    id_livro=draft.id_livro,
                    arquivo=f"/v2/books/{draft.id_livro}/cover",
                    tipo_mime=cover.tipo_mime,
                    fonte_url=cover.fonte_url,
                    imagem=image,
                )
            )
    db.commit()
    return {"id_rascunho": draft.id_livro}


@router.post("/books/{book_id}/chapters", response_model=CapituloPublic, status_code=201)
def create_chapter(book_id: int, data: CapituloCreate, db: DB, user: Reader):
    grant_publish(db, user)
    book = owned_book(db, user, book_id)
    _lock_book(db, book)
    _require_editable(db, book)
    if book.id_historia is None:
        book.id_historia = book.id_livro

    total = db.scalar(
        select(func.count()).select_from(Capitulo).where(Capitulo.id_livro == book_id)
    )
    if total is not None and total >= MAX_CHAPTERS:
        raise HTTPException(422, f"A book can have at most {MAX_CHAPTERS} chapters")
    last_order = (
        db.scalar(select(func.max(Capitulo.ordem)).where(Capitulo.id_livro == book_id)) or 0
    )
    chapter = Capitulo(
        id_livro=book_id,
        ordem=last_order + 1,
        titulo=data.titulo,
        conteudo=data.conteudo,
    )
    return save(db, chapter)


@router.patch("/books/{book_id}/chapters/{chapter_id}", response_model=CapituloPublic)
def update_chapter(book_id: int, chapter_id: int, data: CapituloUpdate, db: DB, user: Reader):
    grant_publish(db, user)
    book = owned_book(db, user, book_id)
    _lock_book(db, book)
    _require_editable(db, book)
    chapter = require(
        db.scalar(
            select(Capitulo)
            .where(Capitulo.id_capitulo == chapter_id, Capitulo.id_livro == book_id)
            .execution_options(populate_existing=True)
        )
    )
    if data.versao != chapter.versao:
        raise HTTPException(409, "Chapter was updated by another session")

    for key, value in data.model_dump(exclude_unset=True, exclude={"versao"}).items():
        setattr(chapter, key, value)
    chapter.versao += 1
    chapter.atualizado_em = datetime.now(UTC)
    return save(db, chapter)


@router.delete("/books/{book_id}/chapters/{chapter_id}", status_code=204)
def delete_chapter(book_id: int, chapter_id: int, db: DB, user: Reader):
    grant_publish(db, user)
    book = owned_book(db, user, book_id)
    _lock_book(db, book)
    _require_editable(db, book)
    chapter = require(
        db.scalar(
            select(Capitulo).where(Capitulo.id_capitulo == chapter_id, Capitulo.id_livro == book_id)
        )
    )
    removed_order = chapter.ordem
    max_order = (
        db.scalar(select(func.max(Capitulo.ordem)).where(Capitulo.id_livro == book_id))
        or removed_order
    )
    db.delete(chapter)
    db.flush()
    # Move the tail out of the way before compacting to avoid transient
    # collisions on the unique (id_livro, ordem) index.
    db.execute(
        update(Capitulo)
        .where(Capitulo.id_livro == book_id, Capitulo.ordem > removed_order)
        .values(ordem=Capitulo.ordem + max_order + 1)
    )
    db.flush()
    db.execute(
        update(Capitulo)
        .where(Capitulo.id_livro == book_id, Capitulo.ordem > max_order)
        .values(ordem=Capitulo.ordem - max_order - 2)
    )
    db.commit()


@router.put("/books/{book_id}/chapters/reorder", response_model=list[CapituloPublic])
def reorder_chapters(book_id: int, data: CapituloReorder, db: DB, user: Reader):
    grant_publish(db, user)
    book = owned_book(db, user, book_id)
    _lock_book(db, book)
    _require_editable(db, book)

    chapters = _book_chapters(db, book_id)
    expected = {chapter.id_capitulo for chapter in chapters}
    if len(data.capitulos) != len(expected) or set(data.capitulos) != expected:
        raise HTTPException(422, "Reorder must contain exactly the book chapter ids")

    offset = (max((chapter.ordem for chapter in chapters), default=0)) + 1000
    for index, chapter in enumerate(chapters):
        chapter.ordem = offset + index
    db.flush()

    by_id = {chapter.id_capitulo: chapter for chapter in chapters}
    for index, chapter_id in enumerate(data.capitulos, start=1):
        by_id[chapter_id].ordem = index
    db.commit()
    return sorted(chapters, key=lambda chapter: chapter.ordem)
