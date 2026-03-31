from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker


SQLALCHEMY_DATABASE_URL = "sqlite:///./microblog.db"


engine = create_engine(
	SQLALCHEMY_DATABASE_URL,
	connect_args={"check_same_thread": False},  # Needed only for SQLite
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
	"""Yield a database session for FastAPI dependencies."""

	db = SessionLocal()
	try:
		yield db
	finally:
		db.close()


def init_db() -> None:
	"""Create database tables.

	Call this once at startup (e.g., from main.py).
	"""

	# Import models so that they are registered with SQLAlchemy's metadata
	from . import models  # noqa: F401

	Base.metadata.create_all(bind=engine)

