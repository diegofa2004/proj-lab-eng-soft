"""Visibility rules for content explicitly classified for adults."""

from datetime import date

from sqlalchemy import true

from app.models.livro import Livro
from app.models.user import User

ADULT_GENRE_SLUG = "adult-18-plus"
ADULT_GUTENBERG_IDS = frozenset({30254, 27827, 601, 4300, 79, 63469, 76178, 78102, 57641})


def is_adult(user: User | None, today: date | None = None) -> bool:
    if user is None or user.birth_date is None:
        return False
    today = today or date.today()
    born = user.birth_date
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day)) >= 18


def visible_book_filter(user: User | None):
    return true() if is_adult(user) else Livro.is_adult.is_(False)


def can_view_book(book: Livro, user: User | None) -> bool:
    return not book.is_adult or is_adult(user)
