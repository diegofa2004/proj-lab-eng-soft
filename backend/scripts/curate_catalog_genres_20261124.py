"""Apply reviewed genre corrections for the current Gutenberg catalog.

Dry-run by default. Run with --apply after the reference-genre migration.
IDs and title prefixes are checked before any changes are committed.
"""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select

from app.db.base import GeneroCanonico, Livro, LivroGeneroCanonico
from app.db.session import SessionLocal

# Each list is ordered with the primary category first. Entries were reviewed
# against the catalog's title, original subjects and available synopsis.
CURATED = {
    2: ("Frankenstein", ["horror", "science-fiction"]),
    5: ("The Adventures of Sherlock Holmes", ["mystery-detective", "short-stories"]),
    6: ("Chambers's Twentieth Century Dictionary", ["dictionaries"]),
    13: ("The Blue Castle", ["literary-fiction", "romance"]),
    16: ("Little Women", ["literary-fiction", "children-young-adult"]),
    19: ("A Room with a View", ["literary-fiction", "romance"]),
    20: ("The Picture of Dorian Gray", ["literary-fiction", "horror"]),
    21: ("A Tale of Two Cities", ["historical-fiction", "literary-fiction"]),
    25: ("The Yellow Wallpaper", ["horror", "short-stories"]),
    26: ("Twenty years after", ["historical-fiction", "adventure"]),
    36: ("The String of Pearls", ["horror", "literary-fiction"]),
    37: ("The Scarlet Letter", ["historical-fiction", "literary-fiction"]),
    40: ("The Wonderful Wizard of Oz", ["children-young-adult", "fantasy"]),
    44: ("Grimms' Fairy Tales", ["fantasy", "children-young-adult", "short-stories"]),
    48: ("Sense and Sensibility", ["literary-fiction", "romance"]),
    53: ("The Confessions of St. Augustine", ["biography-memoir", "religion-spirituality"]),
    57: ("A Doll's House", ["drama-plays"]),
    59: ("The Legend of Sleepy Hollow", ["horror", "short-stories"]),
    61: ("Anne of Green Gables", ["children-young-adult", "literary-fiction"]),
    66: ("The call of Cthulhu", ["horror", "short-stories"]),
    67: ("The Souls of Black Folk", ["politics-society", "history"]),
    68: ("Poirot Investigates", ["mystery-detective", "short-stories"]),
    72: ("A Christmas Carol", ["fantasy", "literary-fiction"]),
    74: ("The problem of Cell 13", ["mystery-detective", "short-stories"]),
    79: ("The Republic", ["philosophy", "politics-society"]),
    81: ("Washington Confidential", ["politics-society"]),
    86: ("Peter Pan", ["children-young-adult", "fantasy"]),
    89: ("The innocence of Father Brown", ["mystery-detective", "short-stories"]),
    91: ("On Liberty", ["philosophy", "politics-society"]),
    92: ("The Swiss family Robinson", ["adventure", "children-young-adult"]),
    93: ("The anatomy of revolution", ["history", "politics-society"]),
    99: ("Præraphaelite diaries and letters", ["biography-memoir", "history"]),
    100: ("Arrian on coursing", ["manuals-guides", "history"]),
    103: ("The dogaressas of Venice", ["history", "biography-memoir"]),
    107: ("Field Artillery Training", ["manuals-guides"]),
    109: ("The cruise of the Nona", ["travel-writing", "biography-memoir"]),
    110: ("Cartels", ["politics-society"]),
    112: ("Blackwood's Edinburgh magazine", ["periodicals"]),
    113: ("Records of Captain Clapperton's last expedition", ["travel-writing", "history"]),
    116: ("The adventures of an ensign", ["adventure", "historical-fiction"]),
    118: ("Body-build and its inheritance", ["science-mathematics"]),
    120: ("Kate Mulhall", ["historical-fiction", "romance"]),
    121: ("An historical account of all the voyages", ["travel-writing", "history"]),
    124: ("Democracy—false or true?", ["politics-society", "philosophy"]),
    125: ("Great rivers of the world", ["travel-writing"]),
    128: ("Fawn in the wood", ["children-young-adult", "fantasy"]),
    130: ("An historical account of all the voyages", ["travel-writing", "history"]),
    131: ("An historical account of all the voyages", ["travel-writing", "history"]),
    134: ("Twelve years in the army", ["biography-memoir", "history"]),
    137: ("Khartoum, and the Blue and White Niles", ["travel-writing", "biography-memoir"]),
    141: ("A young man's story", ["romance", "short-stories"]),
    143: ("The servant's behaviour book", ["manuals-guides"]),
    146: ("Sandhills sketches", ["travel-writing"]),
    147: ("Records of Captain Clapperton's last expedition", ["travel-writing", "history"]),
    150: ("The yellow book", ["periodicals"]),
    151: ("The Return of Sherlock Holmes", ["mystery-detective", "short-stories"]),
    152: ("The Catholic Church and history", ["religion-spirituality", "history"]),
    154: ("The bitter tea of General Yen", ["literary-fiction", "romance"]),
    156: ("Khartoum, and the Blue and White Niles", ["travel-writing", "biography-memoir"]),
    159: ("Frankenstein", ["horror", "science-fiction"]),
    160: ("Borrowed feathers", ["romance", "short-stories"]),
    163: ("The hand of God", ["mystery-detective", "short-stories"]),
    164: ("Household words", ["periodicals"]),
    165: ("How to write Little Blue Books", ["manuals-guides"]),
    169: ("The story of Nelson", ["biography-memoir", "children-young-adult"]),
    174: ("Household words", ["periodicals"]),
    175: ("The vidiot", ["science-fiction", "short-stories"]),
    178: ("Two happy years in Ceylon", ["travel-writing", "biography-memoir"]),
    179: ("The Cask of Amontillado", ["horror", "short-stories"]),
    180: ("The secret of Father Brown", ["mystery-detective", "short-stories"]),
    182: ("At the mountains of madness", ["horror", "science-fiction"]),
    183: ("The Kama Sutra", ["manuals-guides"]),
    184: ("Little Women", ["literary-fiction", "children-young-adult"]),
    187: ("The Memoirs of Sherlock Holmes", ["mystery-detective", "short-stories"]),
    190: ("The case-book of Sherlock Holmes", ["mystery-detective", "short-stories"]),
    191: ("The Mystery of Edwin Drood", ["mystery-detective", "literary-fiction"]),
    193: ("The wisdom of Father Brown", ["mystery-detective", "short-stories"]),
    194: ("The Missing Will", ["mystery-detective", "short-stories"]),
    195: ("The Countess of Pembroke's Arcadia", ["literary-fiction", "adventure"]),
    197: ("The Nuttall encyclopædia", ["encyclopedias"]),
    208: ("Weird Tales, Volume 1, Number 1", ["periodicals", "horror", "fantasy", "short-stories"]),
    219: ("Weird Tales, Volume 1, Number 4", ["periodicals", "horror", "fantasy", "short-stories"]),
    220: ("Life on the Mississippi", ["biography-memoir", "travel-writing"]),
    294: ("A Woman's Way Through Unknown Labrador", ["travel-writing", "biography-memoir"]),
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup", type=Path, default=Path("/tmp/livrusp-genre-backup.json"))
    args = parser.parse_args()

    with SessionLocal() as db:
        genres = {g.slug: g for g in db.scalars(select(GeneroCanonico)) if g.ativo}
        required = {slug for _, slugs in CURATED.values() for slug in slugs}
        if missing := required - genres.keys():
            raise SystemExit(f"Missing active genres: {sorted(missing)}")
        books = {
            b.id_livro: b for b in db.scalars(select(Livro).where(Livro.id_livro.in_(CURATED)))
        }
        for book_id, (prefix, _) in CURATED.items():
            if book_id not in books or not books[book_id].titulo.casefold().startswith(
                prefix.casefold()
            ):
                raise SystemExit(
                    f"Book {book_id} does not match expected title {prefix!r}; no changes applied"
                )

        rows = db.scalars(
            select(LivroGeneroCanonico).where(LivroGeneroCanonico.id_livro.in_(CURATED))
        ).all()
        slugs_by_id = {g.id_genero_canonico: g.slug for g in genres.values()}
        current: dict[int, list[str]] = {book_id: [] for book_id in CURATED}
        backup = []
        for row in rows:
            current[row.id_livro].append(
                slugs_by_id.get(row.id_genero_canonico, f"id:{row.id_genero_canonico}")
            )
            backup.append(
                {
                    "id_livro": row.id_livro,
                    "id_genero_canonico": row.id_genero_canonico,
                    "confianca": row.confianca,
                    "origem": row.origem,
                    "principal": row.principal,
                    "classificado_em": row.classificado_em.isoformat(),
                }
            )
        changes = {
            book_id: slugs
            for book_id, (_, slugs) in CURATED.items()
            if set(current[book_id]) != set(slugs)
        }
        for book_id, slugs in changes.items():
            print(f"{book_id}: {books[book_id].titulo} | {current[book_id]} -> {slugs}")
        print(f"{len(changes)} books require changes; mode={'apply' if args.apply else 'dry-run'}")
        if not args.apply or not changes:
            return
        if args.backup.exists():
            raise SystemExit(f"Backup already exists: {args.backup}; choose a new path")
        args.backup.write_text(
            json.dumps(
                {"created_at": datetime.now(UTC).isoformat(), "rows": backup},
                ensure_ascii=False,
                indent=2,
            )
        )
        for book_id, slugs in changes.items():
            db.execute(delete(LivroGeneroCanonico).where(LivroGeneroCanonico.id_livro == book_id))
            for index, slug in enumerate(slugs):
                db.add(
                    LivroGeneroCanonico(
                        id_livro=book_id,
                        id_genero_canonico=genres[slug].id_genero_canonico,
                        confianca=1.0,
                        origem="manual",
                        principal=index == 0,
                    )
                )
        db.commit()
        print(f"Committed. Previous assignments saved to {args.backup}")


if __name__ == "__main__":
    main()
