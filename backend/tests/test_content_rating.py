from datetime import date
from types import SimpleNamespace

from app.content_rating import can_view_book, is_adult


def test_adult_access_starts_on_eighteenth_birthday():
    user = SimpleNamespace(birth_date=date(2008, 11, 26))
    assert not is_adult(user, date(2026, 11, 25))
    assert is_adult(user, date(2026, 11, 26))
    assert not is_adult(None, date(2026, 11, 26))
    assert not is_adult(SimpleNamespace(birth_date=None), date(2026, 11, 26))


def test_adult_books_are_not_visible_to_visitors_or_minors():
    book = SimpleNamespace(is_adult=True)
    minor = SimpleNamespace(birth_date=date.today())
    adult = SimpleNamespace(birth_date=date(1900, 1, 1))
    assert not can_view_book(book, None)
    assert not can_view_book(book, minor)
    assert can_view_book(book, adult)
    assert can_view_book(SimpleNamespace(is_adult=False), minor)
