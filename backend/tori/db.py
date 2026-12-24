import os
from collections.abc import Iterator
from functools import cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import MetaData, create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def database_engine() -> Engine:
    return engine_for(os.environ["DATABASE_URL"])


@cache
def engine_for(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True, hide_parameters=True)


def db_session() -> Iterator[Session]:
    with Session(database_engine()) as session:
        yield session


Database = Annotated[Session, Depends(db_session)]
