import pytest
from sqlalchemy import create_engine, text

from atlas.db import session_scope


def test_session_scope_is_context_manager_and_commits() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE example (id INTEGER PRIMARY KEY, name TEXT)"))

    with session_scope(engine) as session:
        session.execute(text("INSERT INTO example (id, name) VALUES (1, 'committed')"))

    with engine.connect() as connection:
        assert connection.execute(text("SELECT name FROM example WHERE id = 1")).scalar_one() == (
            "committed"
        )


def test_session_scope_rolls_back_on_exception() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE example (id INTEGER PRIMARY KEY, name TEXT)"))

    with pytest.raises(RuntimeError, match="boom"):
        with session_scope(engine) as session:
            session.execute(text("INSERT INTO example (id, name) VALUES (1, 'rolled-back')"))
            raise RuntimeError("boom")

    with engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM example")).scalar_one() == 0
