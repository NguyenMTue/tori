from pathlib import Path

from sqlalchemy.orm import Session

from tori.db import database_engine
from tori.real_catalogue import seed_real_catalogue

catalogue_path = Path(__file__).resolve().parents[1] / "data" / "catalogue-real.json"
weights_path = catalogue_path.with_name("weights.csv")


def seed_demo(db: Session) -> int:
    return seed_real_catalogue(db, catalogue_path, weights_path)


if __name__ == "__main__":
    with Session(database_engine()) as session, session.begin():
        count = seed_demo(session)
    print(f"Added {count} real products with demo inventory.")
