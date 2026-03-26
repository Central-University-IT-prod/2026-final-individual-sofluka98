import pytest
import os
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from src.main import app
from src.utils import init_db

# Use a file-backed db so multiprocessing Pool in timeout_query doesn't hang
TEST_DB_URL = "sqlite:///test.sqlite3"


@pytest.fixture(scope="function")
def client():
    # Create a fresh engine per test
    test_engine = create_engine(
        TEST_DB_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    import src.utils
    src.utils.engine = test_engine

    # Initialize DB schema
    init_db()

    with TestClient(app) as c:
        yield c

    # Dispose engine and remove DB file
    test_engine.dispose()
    try:
        os.remove("test.sqlite3")
    except OSError:
        pass
