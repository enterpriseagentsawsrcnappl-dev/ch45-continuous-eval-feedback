import pytest

from app.agent import EvaluationWorkflow
from app.config import Settings
from app.llm import build_judge
from app.seed import seed
from app.store import MemoryStore


@pytest.fixture
def store():
    s = MemoryStore()
    seed(s)
    return s


@pytest.fixture
def settings():
    return Settings(sample_rate=0.02)


@pytest.fixture
def workflow(store, settings):
    return EvaluationWorkflow(store, build_judge(), settings)
