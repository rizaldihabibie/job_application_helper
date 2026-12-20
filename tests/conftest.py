import os
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

SCRIPTS_DIR = PROJECT_ROOT / "scripts"
for path in (
    SCRIPTS_DIR,
    SCRIPTS_DIR / "job",
    SCRIPTS_DIR / "cv" / "extraction",
    SCRIPTS_DIR / "cv" / "knowledge_base",
):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


@pytest.fixture(autouse=True)
def clean_model_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith(("KB_", "JM_")):
            monkeypatch.delenv(name, raising=False)
