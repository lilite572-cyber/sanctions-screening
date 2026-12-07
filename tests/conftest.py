from pathlib import Path

import pytest

from sanctions_screening import ofac

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def entities():
    return ofac.load_snapshot()
