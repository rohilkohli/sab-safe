import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.ai.offline_provider import OfflineProvider  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def sample_images():
    if not (config.SAMPLES_DIR / "fashion-corner_baseline.jpg").exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_sample_images.py")], check=True)


@pytest.fixture()
def app(tmp_path):
    return create_app(data_dir=tmp_path, provider=OfflineProvider())


@pytest.fixture()
def client(app):
    return TestClient(app)


def sample_bytes(name: str) -> bytes:
    return (config.SAMPLES_DIR / f"{name}.jpg").read_bytes()
