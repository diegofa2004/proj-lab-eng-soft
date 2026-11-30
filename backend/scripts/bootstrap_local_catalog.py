"""Restore the reviewed Gutenberg catalog into the isolated development database.

The snapshot is metadata, not a database backup. Existing books are never
replaced. EPUBs and covers in /legacy-books are read only; local copies use the
new database IDs. Missing EPUBs are downloaded from a Gutenberg mirror.
"""

import csv
import json
import shutil
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

from fastapi import HTTPException
from sqlalchemy import func, select

from app.api.endpoints.catalog import CONTENT, validate_epub
from app.content_rating import ADULT_GENRE_SLUG, ADULT_GUTENBERG_IDS
from app.db.base import (
    Autor,
    CapaLivro,
    Genero,
    GeneroCanonico,
    Livro,
    LivroAutor,
    LivroGenero,
    LivroGeneroCanonico,
)
from app.db.session import SessionLocal
from app.epub_progress import _epub_text_metrics

SNAPSHOT = Path("/app/catalog-snapshot.csv")
LEGACY = Path("/legacy-books")
MAX_EPUB_SIZE = 50 * 1024 * 1024
REVIEWED_YEARS = {
    row["gutenberg_id"]: row["year"]
    for row in json.loads(
        Path(__file__)
        .with_name("publication_years_verified_20261124.json")
        .read_text(encoding="utf-8")
    )
}


def download_epub(gutenberg_id: int, destination: Path) -> None:
    base = f"https://gutenberg.pglaf.org/cache/epub/{gutenberg_id}/pg{gutenberg_id}"
    last_error = None
    for suffix in ("-images-3.epub", "-noimages-3.epub", ".epub"):
        request = Request(
            base + suffix, headers={"User-Agent": "LivrUSP academic local catalog restore"}
        )
        try:
            with urlopen(request, timeout=12) as response, destination.open("wb") as out:
                size = 0
                while chunk := response.read(65536):
                    size += len(chunk)
                    if size > MAX_EPUB_SIZE:
                        raise ValueError("EPUB exceeds 50 MB")
                    out.write(chunk)
            validate_epub(destination)
            return
        except (OSError, ValueError, HTTPException) as exc:
            last_error = exc
    raise ValueError(f"No valid Gutenberg EPUB could be downloaded: {last_error}")


def get_or_create(db, model, name):
    obj = db.scalar(select(model).where(func.lower(model.nome) == name.lower()))
    if obj is None:
        obj = model(nome=name)
        db.add(obj)
        db.flush()
    return obj


def restore_book(row):
    gutenberg_id = int(row["gutenberg"].rstrip("/").rsplit("/", 1)[-1])
    source_id = int(row["id_livro"])
    with SessionLocal() as db:
        if db.scalar(select(Livro.id_livro).where(Livro.gutenberg_id == gutenberg_id)):
            return False
    CONTENT.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CONTENT, suffix=".epub", delete=False) as temp:
        tmp = Path(temp.name)
    target = None
    try:
        legacy_epub = LEGACY / f"{source_id}.epub"
        if legacy_epub.is_file():
            shutil.copyfile(legacy_epub, tmp)
        else:
            download_epub(gutenberg_id, tmp)
        validate_epub(tmp)
        chars, words = _epub_text_metrics(tmp)
        synopsis = row["sinopse_inicial"].strip()
        if len(row["sinopse_inicial"]) == 500 and synopsis[-1:] not in ".!?":
            synopsis = synopsis.rstrip() + "…"
        with SessionLocal.begin() as db:
            if db.scalar(select(Livro.id_livro).where(Livro.gutenberg_id == gutenberg_id)):
                return False
            book = Livro(
                titulo=row["titulo"][:300],
                descricao=synopsis,
                gutenberg_id=gutenberg_id,
                ano_publicacao_original=REVIEWED_YEARS.get(gutenberg_id),
                is_adult=gutenberg_id in ADULT_GUTENBERG_IDS,
                arquivo_conteudo="pending",
                total_paginas=max(1, (chars + 1599) // 1600),
                paginas_padrao=max(1, (words + 299) // 300),
                origem="catalogo",
                status_publicacao="publicado",
            )
            db.add(book)
            db.flush()
            target = CONTENT / f"{book.id_livro}.epub"
            tmp.replace(target)
            book.arquivo_conteudo = f"/v2/books/{book.id_livro}/content"
            for name in dict.fromkeys(part.strip() for part in row["autores"].split(";")):
                if name:
                    author = get_or_create(db, Autor, name[:200])
                    db.add(LivroAutor(id_livro=book.id_livro, id_autor=author.id_autor))
            for name in dict.fromkeys(
                part.strip() for part in row["assuntos_do_gutenberg"].split(";")
            ):
                if name:
                    genre = get_or_create(db, Genero, name[:100])
                    db.add(LivroGenero(id_livro=book.id_livro, id_genero=genre.id_genero))
            labels = list(
                dict.fromkeys(
                    part.strip() for part in row["generos_livrusp"].split(";") if part.strip()
                )
            )
            if book.is_adult:
                adult = db.scalar(
                    select(GeneroCanonico).where(GeneroCanonico.slug == ADULT_GENRE_SLUG)
                )
                if adult and adult.nome not in labels:
                    labels.append(adult.nome)
            for index, name in enumerate(labels):
                canonical = db.scalar(
                    select(GeneroCanonico).where(func.lower(GeneroCanonico.nome) == name.lower())
                )
                if canonical is None:
                    raise ValueError(f"Unknown canonical genre: {name}")
                db.add(
                    LivroGeneroCanonico(
                        id_livro=book.id_livro,
                        id_genero_canonico=canonical.id_genero_canonico,
                        origem="manual",
                        confianca=1,
                        principal=index == 0,
                    )
                )
            legacy_cover = LEGACY / "covers" / f"{source_id}.jpg"
            if legacy_cover.is_file():
                image = legacy_cover.read_bytes()
                if image.startswith(b"\xff\xd8\xff"):
                    db.add(
                        CapaLivro(
                            id_livro=book.id_livro,
                            arquivo=f"/v2/books/{book.id_livro}/cover",
                            tipo_mime="image/jpeg",
                            imagem=image,
                        )
                    )
        return True
    except Exception:
        if target is not None:
            target.unlink(missing_ok=True)
        raise
    finally:
        tmp.unlink(missing_ok=True)


def main():
    with SNAPSHOT.open(encoding="utf-8-sig", newline="") as stream:
        rows = [row for row in csv.DictReader(stream, delimiter=";") if row["origem"] == "catalogo"]
    imported = skipped = failed = 0
    for row in rows:
        try:
            if restore_book(row):
                imported += 1
            else:
                skipped += 1
        except Exception as exc:
            failed += 1
            book_id = row["gutenberg"].rsplit("/", 1)[-1]
            print(
                f"Local catalog: could not restore Gutenberg #{book_id}: {exc}",
                flush=True,
            )
    print(
        f"Local catalog: {imported} imported, {skipped} already present, {failed} unavailable.",
        flush=True,
    )
    if failed:
        print("Restart the local stack to retry unavailable books.", flush=True)


if __name__ == "__main__":
    main()
