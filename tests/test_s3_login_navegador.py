"""S3 — Login assistido por janela (captura do JSESSIONID).

Roda o mesmo código do login real num navegador headless contra o SIGAA
falso, onde o "usuário" entra sozinho. Testa a mecânica (abrir, esperar o
portal, ler o cookie, validar e salvar); o CAPTCHA real só um humano resolve,
então isso fica para o teste manual descrito em SPECS.md."""

from __future__ import annotations

import importlib
import os
import shutil
from pathlib import Path

import pytest

pytestmark = pytest.mark.browser


def _browser_available() -> bool:
    if os.environ.get("SIGAA_BROWSER_PATH"):
        return True
    if os.name == "nt":
        return any(
            Path(p).exists()
            for p in (
                os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
                os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
            )
        )
    return bool(shutil.which("chromium") or shutil.which("google-chrome"))


@pytest.fixture
def browser_login(monkeypatch, tmp_path):
    if not _browser_available():
        pytest.skip("nenhum navegador para o Playwright")
    monkeypatch.setenv("SIGAA_LOGIN_HEADLESS", "1")
    monkeypatch.setenv("SIGAA_LOGIN_TIMEOUT", "20")
    from sigaa_mcp import browser_login

    module = importlib.reload(browser_login)
    monkeypatch.setattr(module, "PROFILE_DIR", tmp_path / "perfil")
    return module


async def test_s3_1_captura_o_cookie_depois_do_login(browser_login, fake_sigaa):
    assert await browser_login.capture_jsessionid() == "SESSAO-OK"


async def test_s3_2_login_via_ferramenta_valida_e_salva(browser_login, fake_sigaa, sigaa_client, monkeypatch):
    from sigaa_mcp import server

    monkeypatch.setattr(server, "capture_jsessionid", browser_login.capture_jsessionid)
    text = await server.login_navegador()
    assert "FULANA DE TAL" in text
    assert sigaa_client.jsessionid == "SESSAO-OK"


async def test_s3_3_tempo_esgotado_devolve_none(browser_login, fake_sigaa, monkeypatch):
    monkeypatch.setattr(browser_login, "TIMEOUT_S", 1)
    monkeypatch.setattr(browser_login, "LOGIN_URL", fake_sigaa.url + "/sigaa/expirada.jsp")
    assert await browser_login.capture_jsessionid() is None
