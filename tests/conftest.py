"""Isola os testes: estado em pasta temporária, SIGAA falso local, sem
login automático (nunca abre janela) e sem keepalive.

As variáveis precisam existir antes do primeiro import de sigaa_mcp, porque
o pacote lê a configuração no import."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from fake_moodle import FakeMoodle  # noqa: E402
from fake_sigaa import FakeSigaa  # noqa: E402

FAKE_SIGAA = FakeSigaa()
STATE_DIR = Path(tempfile.mkdtemp(prefix="sigaa-mcp-test-"))

TEST_ENV = {
    "SIGAA_BASE_URL": FAKE_SIGAA.url,
    "SIGAA_STATE_DIR": str(STATE_DIR / "state"),
    "SIGAA_DOWNLOAD_DIR": str(STATE_DIR / "downloads"),
    "SIGAA_AUTO_LOGIN": "0",
    "SIGAA_KEEPALIVE_MIN": "0",
    "MOODLE_URL": "https://moodle.test",
    "MOODLE_LEGACY_URL": "https://moodle-antigo.test",
}
for _k in ("SIGAA_JSESSIONID", "MOODLE_TOKEN"):
    os.environ.pop(_k, None)
os.environ.update(TEST_ENV)


@pytest.fixture
def fake_sigaa() -> FakeSigaa:
    FAKE_SIGAA.requests.clear()
    return FAKE_SIGAA


@pytest.fixture
def sigaa_client():
    """O cliente global do servidor, sem sessão."""
    from sigaa_mcp import server

    server.client.clear()
    server.client._http = None
    yield server.client
    server.client.clear()


@pytest.fixture
def fake_moodle():
    from sigaa_mcp import moodle_tools

    fake = FakeMoodle()
    moodle_tools._clients.clear()
    fake.install(moodle_tools.moodle("atual"))
    yield fake
    moodle_tools._clients.clear()
