import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@pytest.fixture(scope="session")
def pipeline_outputs():
    """Run the whole pipeline once for the session."""
    from sqp import pipeline
    pipeline.main()
    return True
