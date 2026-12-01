from collectflow_common.app import make_engine, make_session_factory
from customer_service.config import settings
from customer_service.models import Base  # noqa: F401

engine = make_engine(settings.database_url)
SessionLocal = make_session_factory(engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
