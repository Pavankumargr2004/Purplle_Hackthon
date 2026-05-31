import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.storage import datastore

@pytest.fixture
def client():
    return TestClient(app)

@pytest.fixture(autouse=True)
def purge_datastore_state_boundaries():
    """
    Resets the in-memory store before every test run.
    Ensures zero cross-contamination between test cases.
    """
    datastore.clear_all()
    yield
    datastore.clear_all()
