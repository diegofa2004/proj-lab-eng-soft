"""Fetch missing covers and full synopses in the background; safe to retry."""

import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from sqlalchemy import select

from app.db.base import CapaLivro, Livro
from app.db.session import SessionLocal
from app.gutenberg_metadata import synopsis_from_rdf
from scripts.bootstrap_local_catalog import SNAPSHOT

MAX_BYTES = 10 * 1024 * 1024


def download(item):
    book_id, gutenberg_id = item
    url = f"https://gutenberg.pglaf.org/cache/epub/{gutenberg_id}/pg{gutenberg_id}.cover.medium.jpg"
    request = Request(url, headers={"User-Agent": "LivrUSP academic local catalog restore"})
    try:
        with urlopen(request, timeout=12) as response:
            image = response.read(MAX_BYTES + 1)
        if len(image) > MAX_BYTES or not image.startswith(b"\xff\xd8\xff"):
            return False
        with SessionLocal.begin() as db:
            if db.get(CapaLivro, book_id) is None:
                db.add(
                    CapaLivro(
                        id_livro=book_id,
                        arquivo=f"/v2/books/{book_id}/cover",
                        tipo_mime="image/jpeg",
                        fonte_url=url,
                        imagem=image,
                    )
                )
        return True
    except Exception:
        return False


def complete_synopsis(item):
    book_id, gutenberg_id, excerpt = item
    url = f"https://gutenberg.pglaf.org/cache/epub/{gutenberg_id}/pg{gutenberg_id}.rdf"
    request = Request(url, headers={"User-Agent": "LivrUSP academic local catalog restore"})
    try:
        with urlopen(request, timeout=12) as response:
            data = response.read(2 * 1024 * 1024 + 1)
        if len(data) > 2 * 1024 * 1024:
            return False
        synopsis = synopsis_from_rdf(ElementTree.fromstring(data))
        if not synopsis:
            return False
        with SessionLocal.begin() as db:
            book = db.get(Livro, book_id)
            # Never overwrite a reader's or administrator's subsequent edit.
            if book and book.descricao == excerpt:
                book.descricao = synopsis
                return True
        return False
    except Exception:
        return False


def main():
    with SNAPSHOT.open(encoding="utf-8-sig", newline="") as stream:
        excerpts = {
            int(row["gutenberg"].rsplit("/", 1)[-1]): {
                row["sinopse_inicial"].strip(),
                row["sinopse_inicial"].strip() + "…",
            }
            for row in csv.DictReader(stream, delimiter=";")
            if row["origem"] == "catalogo"
            and len(row["sinopse_inicial"]) == 500
            and row["sinopse_inicial"].strip()[-1:] not in ".!?"
        }
    with SessionLocal() as db:
        items = list(
            db.execute(
                select(Livro.id_livro, Livro.gutenberg_id)
                .outerjoin(CapaLivro, CapaLivro.id_livro == Livro.id_livro)
                .where(Livro.gutenberg_id.is_not(None), CapaLivro.id_livro.is_(None))
            )
        )
        candidates = [
            (book_id, gutenberg_id, description)
            for book_id, gutenberg_id, description in db.execute(
                select(Livro.id_livro, Livro.gutenberg_id, Livro.descricao).where(
                    Livro.gutenberg_id.is_not(None)
                )
            )
            if description in excerpts.get(gutenberg_id, set())
        ]
    if not items and not candidates:
        return
    print(
        f"Local catalog: fetching {len(items)} covers and {len(candidates)} complete synopses "
        "in the background.",
        flush=True,
    )
    covers = summaries = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {pool.submit(download, item): "cover" for item in items}
        jobs.update({pool.submit(complete_synopsis, item): "synopsis" for item in candidates})
        for future in as_completed(jobs):
            if future.result():
                if jobs[future] == "cover":
                    covers += 1
                else:
                    summaries += 1
    print(
        f"Local catalog: downloaded {covers}/{len(items)} covers and "
        f"{summaries}/{len(candidates)} complete synopses; retry failures on next start.",
        flush=True,
    )


if __name__ == "__main__":
    main()
