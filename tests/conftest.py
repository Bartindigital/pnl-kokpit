import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "templates" / "scripts"))
sys.path.insert(0, str(REPO / "templates" / "parsers"))
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "testowo"


@pytest.fixture()
def testowo(tmp_path, monkeypatch):
    """Kopia projektu fixture w tmp (testy piszą do data/)."""
    proj = tmp_path / "testowo"
    shutil.copytree(FIXTURE, proj)
    monkeypatch.setenv("PNL_PROJECT", str(proj))
    return proj
