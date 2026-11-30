from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock
from urllib.error import HTTPError

from scripts import bootstrap_local_catalog, restore_local_covers


def test_epub_download_retries_alternative_gutenberg_formats(monkeypatch, tmp_path):
    attempts = []

    def fake_open(request, timeout):
        attempts.append(request.full_url)
        if len(attempts) == 1:
            raise HTTPError(request.full_url, 404, "missing", {}, None)
        return BytesIO(b"epub-data")

    monkeypatch.setattr(bootstrap_local_catalog, "urlopen", fake_open)
    monkeypatch.setattr(bootstrap_local_catalog, "validate_epub", lambda path: None)
    destination = tmp_path / "book.epub"
    bootstrap_local_catalog.download_epub(84, destination)
    assert attempts[0].endswith("pg84-images-3.epub")
    assert attempts[1].endswith("pg84-noimages-3.epub")
    assert destination.read_bytes() == b"epub-data"


def test_synopsis_enrichment_does_not_overwrite_manual_edits(monkeypatch):
    rdf = (
        b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
        b'xmlns:pgterms="http://www.gutenberg.org/2009/pgterms/">'
        b"<pgterms:ebook><pgterms:marc520>Full summary.</pgterms:marc520></pgterms:ebook></rdf:RDF>"
    )
    monkeypatch.setattr(restore_local_covers, "urlopen", lambda request, timeout: BytesIO(rdf))
    book = SimpleNamespace(descricao="My edited description")
    db = MagicMock()
    db.get.return_value = book
    transaction = MagicMock()
    transaction.__enter__.return_value = db
    monkeypatch.setattr(restore_local_covers.SessionLocal, "begin", lambda: transaction)
    assert not restore_local_covers.complete_synopsis((1, 84, "Old excerpt…"))
    assert book.descricao == "My edited description"
