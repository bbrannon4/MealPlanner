# File: core/db.py
import os
from contextlib import contextmanager
from sqlalchemy.engine import make_url
from sqlmodel import SQLModel, create_engine, Session


def _get_database_url() -> str:
    """Return the database URL from env var, Streamlit secrets, or local SQLite fallback."""
    # Environment variable (lets a script target a specific database)
    url = os.environ.get("DATABASE_URL")
    if url:
        return url

    # Streamlit secrets (Streamlit Cloud, or .streamlit/secrets.toml locally)
    try:
        import streamlit as st
        url = st.secrets.get("DATABASE_URL")
        if url:
            return url
    except Exception:
        pass

    # Local SQLite fallback for offline dev
    from pathlib import Path
    db_path = Path(__file__).parent.parent / "data" / "mealplanner.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{db_path}"


def _normalize_url(url: str):
    """Force the installed Postgres driver (psycopg2), whatever form the URL takes.

    Supabase and other tools hand out 'postgres://', 'postgresql://' or
    'postgresql+psycopg://' URLs; only psycopg2 is in requirements.txt.
    """
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    u = make_url(url)
    if u.get_backend_name() == "postgresql":
        u = u.set(drivername="postgresql+psycopg2")
    return u


def init_engine():
    """Build an engine from the current settings.

    Not cached here on purpose: app.py caches it with st.cache_resource only
    once it connects, so a fixed DATABASE_URL secret takes effect on the next
    page load instead of sticking with a broken engine until a reboot.
    """
    url = _normalize_url(_get_database_url())
    kwargs = {"echo": False}
    if url.get_backend_name() == "postgresql":
        # Keep connections alive across Streamlit reruns
        kwargs["pool_pre_ping"] = True
    return create_engine(url, **kwargs)


def init_db(engine):
    from . import schema  # ensure models are imported
    SQLModel.metadata.create_all(engine)


@contextmanager
def get_session(engine):
    with Session(engine) as session:
        yield session

