"""Never write tests to the user's profile or connect to external services."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
from eval.score import offline


@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    monkeypatch.setenv("SPYGLASS_DATA",str(tmp_path))
    monkeypatch.setenv("SPYGLASS_DEVICE","cpu")
    monkeypatch.setenv("HF_HUB_OFFLINE","1")
    monkeypatch.setenv("TRANSFORMERS_OFFLINE","1")


@pytest.fixture
def client(isolated):
    from fastapi.testclient import TestClient
    from backend.main import app
    # Start the in-process async portal before socket denial. Windows asyncio uses
    # a loopback socket pair internally. No HTTP server or local model is launched.
    with TestClient(app,base_url="http://127.0.0.1:8715") as c, offline():
        yield c


@pytest.fixture
def sample():
    return ("The map shows a turn by the bridge, but the path ends at a locked gate. "
            "I walked back to the trail marker and took a picture of its faded label. "
            "A few metres beyond it the creek crosses the road. We counted six ducks, "
            "all moving downstream despite the wind. I told my sister about the gate. "
            "She said the farmer moved it last week, after the rain washed gravel onto the track. "
            "The council should mark the detour so walkers can plan a route before they get here.")
