from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.api.books import catalog_books
from app.api.platform import DB, Reader, profile_stats
from app.content_rating import visible_book_filter
from app.models.amizade import Amizade
from app.models.livro import Livro
from app.models.progresso_leitura import ProgressoLeitura
from app.models.user import User

router = APIRouter(prefix="/friends", tags=["Friends"])


def relationship(db: DB, me: int, other: int, *, lock: bool = False):
    low, high = sorted((me, other))
    statement = select(Amizade).where(Amizade.usuario_menor == low, Amizade.usuario_maior == high)
    if lock:
        statement = statement.with_for_update()
    return db.scalar(statement)


def status_for(friendship: Amizade | None, me: int) -> str:
    if not friendship:
        return "none"
    if friendship.status == "accepted":
        return "friends"
    return "sent" if friendship.solicitante == me else "received"


def published_ring_owners(db: DB, users: list[User]) -> set[int]:
    ids = [user.id for user in users if user.profile_ring == "publisher"]
    if not ids:
        return set()
    return set(
        db.scalars(
            select(Livro.id_publicador).where(
                Livro.id_publicador.in_(ids), Livro.status_publicacao == "publicado"
            )
        ).all()
    )


def reader_summary(user: User, friendship: Amizade | None, me: int, published: set[int]) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "status": status_for(friendship, me),
        "profile_avatar": user.profile_avatar,
        "profile_ring": None
        if user.profile_ring == "publisher" and user.id not in published
        else user.profile_ring,
    }


@router.get("")
def list_friends(db: DB, user: Reader):
    rows = db.execute(
        select(Amizade, User)
        .join(
            User,
            or_(
                (Amizade.usuario_menor == user.id) & (User.id == Amizade.usuario_maior),
                (Amizade.usuario_maior == user.id) & (User.id == Amizade.usuario_menor),
            ),
        )
        .where(User.is_blocked.is_(False))
        .order_by(User.username)
    ).all()
    result = {"friends": [], "received": [], "sent": []}
    published = published_ring_owners(db, [other for _, other in rows])
    for friendship, other in rows:
        summary = reader_summary(other, friendship, user.id, published)
        result[summary["status"]].append(summary)
    return result


@router.get("/search")
def search_users(db: DB, user: Reader, q: str = Query(min_length=1, max_length=100)):
    q = q.strip()
    if not q:
        return []
    # Escape LIKE wildcards so a search remains a literal name search.
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    users = db.scalars(
        select(User)
        .where(
            User.id != user.id,
            User.is_blocked.is_(False),
            User.username.ilike(f"%{escaped}%", escape="\\"),
        )
        .order_by(User.username)
        .limit(30)
    ).all()
    ids = [other.id for other in users]
    friendships = (
        db.scalars(
            select(Amizade).where(
                or_(
                    (Amizade.usuario_menor == user.id) & Amizade.usuario_maior.in_(ids),
                    (Amizade.usuario_maior == user.id) & Amizade.usuario_menor.in_(ids),
                )
            )
        ).all()
        if ids
        else []
    )
    by_user = {
        f.usuario_maior if f.usuario_menor == user.id else f.usuario_menor: f for f in friendships
    }
    published = published_ring_owners(db, list(users))
    return [reader_summary(other, by_user.get(other.id), user.id, published) for other in users]


@router.post("/{other_id}", status_code=201)
def send_request(other_id: int, db: DB, user: Reader):
    if other_id == user.id:
        raise HTTPException(422, "You cannot add yourself.")
    other = db.get(User, other_id)
    if not other or other.is_blocked:
        raise HTTPException(404, "Reader not found.")
    low, high = sorted((user.id, other_id))
    db.add(Amizade(usuario_menor=low, usuario_maior=high, solicitante=user.id, status="pending"))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A friendship or request already exists.") from None
    return {"status": "sent"}


@router.post("/{other_id}/accept")
def accept_request(other_id: int, db: DB, user: Reader):
    friendship = relationship(db, user.id, other_id, lock=True)
    if not friendship or friendship.status != "pending" or friendship.solicitante == user.id:
        raise HTTPException(404, "Received request not found.")
    friendship.status = "accepted"
    db.commit()
    return {"status": "friends"}


@router.delete("/{other_id}")
def remove_friendship(other_id: int, db: DB, user: Reader):
    friendship = relationship(db, user.id, other_id, lock=True)
    if not friendship:
        raise HTTPException(404, "Friendship or request not found.")
    db.delete(friendship)
    db.commit()
    return {"status": "none"}


@router.get("/{other_id}/profile")
def friend_profile(other_id: int, db: DB, user: Reader):
    friendship = relationship(db, user.id, other_id)
    other = db.get(User, other_id)
    if not friendship or friendship.status != "accepted" or not other or other.is_blocked:
        raise HTTPException(404, "Friend profile not found.")
    stats = profile_stats(db, other)
    published = db.scalars(
        select(Livro)
        .where(
            Livro.id_publicador == other_id,
            Livro.status_publicacao == "publicado",
            Livro.status_bloqueado.is_(False),
            visible_book_filter(user),
        )
        .order_by(Livro.data_publicacao.desc().nullslast())
    ).all()
    reading_rows = db.execute(
        select(Livro, ProgressoLeitura.concluido_em)
        .join(ProgressoLeitura, ProgressoLeitura.id_livro == Livro.id_livro)
        .where(
            ProgressoLeitura.id_usuario == other_id,
            or_(
                ProgressoLeitura.paginas_distintas_lidas > 0,
                ProgressoLeitura.ultima_posicao.is_not(None),
                ProgressoLeitura.concluido_em.is_not(None),
            ),
            Livro.status_publicacao == "publicado",
            Livro.status_bloqueado.is_(False),
            visible_book_filter(user),
        )
        .order_by(Livro.titulo)
    ).all()
    reading_books = catalog_books(db, [row[0] for row in reading_rows])
    return {
        "id": other.id,
        "username": other.username,
        "biography": other.biography,
        "profile_avatar": other.profile_avatar,
        "profile_ring": other.profile_ring
        if other.profile_ring != "publisher" or other.id in published_ring_owners(db, [other])
        else None,
        "level": stats["nivel"],
        "level_number": stats["numero_nivel"],
        "published": catalog_books(db, list(published)),
        "reading": [
            {"book": book, "completed": row[1] is not None}
            for book, row in zip(reading_books, reading_rows)
        ],
    }
