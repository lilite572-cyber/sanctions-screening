from pathlib import Path

import pytest

from sanctions_screening import ofac
from sanctions_screening.index import MemoryIndex
from sanctions_screening.screener import Screener

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def entities():
    return ofac.load_snapshot()


@pytest.fixture(scope="session")
def index(entities):
    return MemoryIndex(ofac.all_names(entities))


@pytest.fixture(scope="session")
def screener(index, entities):
    return Screener(index, entities)
