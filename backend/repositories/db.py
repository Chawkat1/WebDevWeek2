from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.repositories.models import Base

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "app.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@event.listens_for(engine, "connect")
def _enable_foreign_keys(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    # create_all() only creates missing tables, it never alters existing ones -- this repo's
    # messages table predates the status column, so add it in place rather than requiring the
    # existing backend/data/app.db (real test chat history) to be deleted.
    with engine.connect() as conn:
        try:
            conn.exec_driver_sql("ALTER TABLE messages ADD COLUMN status TEXT DEFAULT 'complete'")
            conn.commit()
        except Exception:
            pass  # column already exists
