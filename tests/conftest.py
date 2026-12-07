from pathlib import Path

import pytest

from sanctions_screening import ofac

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def entities():
    return ofac.load_snapshot()


@pytest.fixture(scope="session")
def index(entities):
    from sanctions_screening.index import MemoryIndex

    return MemoryIndex(ofac.all_names(entities))
