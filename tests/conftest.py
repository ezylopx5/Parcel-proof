"""Test setup: every test run gets its own data and secrets dirs, and stub model providers."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

_TMP = Path(tempfile.mkdtemp(prefix="pp-test-"))
os.environ["PP_DATA_DIR"] = str(_TMP / "data")
os.environ["PP_SECRETS_DIR"] = str(_TMP / "secrets")
os.environ["DETECTOR"] = "stub"
os.environ["VERIFIER"] = "stub"
os.environ["AGENT"] = "template"
os.environ["MODEL_HOST_URL"] = ""
os.environ["MODEL_HOST_TOKEN"] = ""
os.environ["PP_S3_BUCKET"] = ""  # never upload to a real bucket from tests


@pytest.fixture()
def conn(tmp_path):
    from parcelproof.core import db

    c = db.connect(tmp_path / "test.db")
    db.init_db(c)
    yield c
    c.close()
