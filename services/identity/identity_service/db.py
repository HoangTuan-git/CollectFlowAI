from sqlalchemy.orm import DeclarativeBase

from collectflow_common.app import make_engine, make_session_factory
from identity_service.config import settings


class Base(DeclarativeBase):
    pass


engine = make_engine(settings.database_url)
SessionLocal = make_session_factory(engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
