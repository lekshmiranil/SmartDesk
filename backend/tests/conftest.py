import os
import tempfile
from pathlib import Path

# Must be set before the app is imported: tests run against a throwaway SQLite file,
# never the real smartdesk.db.
_tmp = Path(tempfile.mkdtemp()) / "test.db"
os.environ["SMARTDESK_DATABASE_URL"] = f"sqlite:///{_tmp}"

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:  # runs lifespan: create tables + seed
        yield c
