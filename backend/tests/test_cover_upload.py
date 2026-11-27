import asyncio
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException, UploadFile

from app.api.endpoints import catalog
from app.db.base import CapaLivro


def test_upload_cover_stores_image_in_database(monkeypatch):
    book = SimpleNamespace(status_publicacao="rascunho", id_historia=None)
    monkeypatch.setattr(catalog, "owned_book", lambda db, user, book_id: book)
    monkeypatch.setattr(catalog, "grant_publish", lambda db, user: None)
    db = MagicMock()
    db.get.return_value = None
    image = b"\x89PNG\r\n\x1a\n" + b"sample-image-data"
    asyncio.run(catalog.upload_cover(7, db, object(), UploadFile(file=BytesIO(image))))
    saved = db.add.call_args.args[0]
    assert isinstance(saved, CapaLivro)
    assert saved.id_livro == 7
    assert saved.imagem == image
    assert saved.tipo_mime == "image/png"
    db.commit.assert_called_once()


def test_upload_cover_rejects_invalid_file(monkeypatch):
    book = SimpleNamespace(status_publicacao="rascunho", id_historia=None)
    monkeypatch.setattr(catalog, "owned_book", lambda db, user, book_id: book)
    monkeypatch.setattr(catalog, "grant_publish", lambda db, user: None)
    db = MagicMock()
    with pytest.raises(HTTPException) as error:
        asyncio.run(
            catalog.upload_cover(7, db, object(), UploadFile(file=BytesIO(b"not an image")))
        )
    assert error.value.status_code == 422
    db.commit.assert_not_called()


def test_publication_requires_cover():
    db = MagicMock()
    db.get.return_value = None
    book = SimpleNamespace(id_livro=7, origem="usuario")
    with pytest.raises(HTTPException, match="cover image"):
        catalog.metadata(db, book, SimpleNamespace(status_publicacao="publicado"))
