import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTA_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("NOTA_RENDERS", str(tmp_path / "renders"))
    os.environ.pop("NOTA_NOW", None)
    monkeypatch.setenv("NOTA_UPDATE_CHECK", "off")  # unit tests never check GitHub for updates
    yield tmp_path
