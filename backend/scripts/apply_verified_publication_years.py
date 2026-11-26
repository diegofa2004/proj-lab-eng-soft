"""Import reviewed original years without overwriting existing publication metadata."""

import argparse
import json
from pathlib import Path

from sqlalchemy import update

from app.db.session import SessionLocal
from app.models.livro import Livro

MANIFEST = Path(__file__).with_name("publication_years_verified_20261124.json")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write verified years to the database")
    args = parser.parse_args()
    records = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if not args.apply:
        print(f"{len(records)} reviewed publication years ready; use --apply to save")
        return
    changed = 0
    with SessionLocal.begin() as db:
        for row in records:
            year = row["year"]
            if not isinstance(year, int) or not 1450 <= year <= 2026:
                raise ValueError(f"Invalid publication year for book {row['id_livro']}")
            statement = (
                update(Livro)
                .where(
                    Livro.id_livro == row["id_livro"],
                    Livro.gutenberg_id == row["gutenberg_id"],
                    Livro.data_publicacao.is_(None),
                    Livro.ano_publicacao_original.is_(None),
                )
                .values(ano_publicacao_original=year)
            )
            changed += db.execute(statement).rowcount or 0
    print(f"Saved {changed} years; skipped {len(records) - changed} existing or changed records")


if __name__ == "__main__":
    main()
