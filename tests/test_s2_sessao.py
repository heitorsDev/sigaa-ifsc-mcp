"""S2 — Sessão do SIGAA (cookie JSESSIONID).

Normaliza o cookie colado, valida no portal antes de salvar, não perde a
sessão boa quando uma nova falha, detecta sessão expirada e as páginas de
bloqueio (Turnstile, Radware) com mensagens claras, e o keepalive."""

from __future__ import annotations

import json

import pytest
from sigaa_mcp import client as client_mod
from sigaa_mcp.client import SessionExpired, SigaaError, _normalize_cookie


@pytest.mark.parametrize(
    "raw",
    ["SESSAO-OK", " 'SESSAO-OK' ", "JSESSIONID=SESSAO-OK", "JSESSIONID=SESSAO-OK; Path=/sigaa; HttpOnly",
     "outro=1; JSESSIONID=SESSAO-OK; __uzma=x"],
)
def test_s2_1_normaliza_formatos_de_cookie(raw):
    assert _normalize_cookie(raw) == "SESSAO-OK"


async def test_s2_2_cookie_valido_e_salvo_com_permissao_restrita(sigaa_client, fake_sigaa):
    page = await sigaa_client.set_cookie("JSESSIONID=SESSAO-OK")
    assert "FULANA" in page.html
    saved = json.loads(client_mod.SESSION_FILE.read_text(encoding="utf-8"))
    assert saved["jsessionid"] == "SESSAO-OK"


async def test_s2_3_cookie_invalido_nao_apaga_o_bom(sigaa_client, fake_sigaa):
    await sigaa_client.set_cookie("SESSAO-OK")
    with pytest.raises(SessionExpired):
        await sigaa_client.set_cookie("COOKIE-VELHO")
    assert sigaa_client.jsessionid == "SESSAO-OK"
    assert json.loads(client_mod.SESSION_FILE.read_text(encoding="utf-8"))["jsessionid"] == "SESSAO-OK"


async def test_s2_4_sem_cookie_pede_login(sigaa_client):
    with pytest.raises(SessionExpired, match="Nenhum cookie"):
        await sigaa_client.get(client_mod.PORTAL_PATH)


async def test_s2_5_radware_vira_mensagem_clara(sigaa_client, fake_sigaa):
    await sigaa_client.set_cookie("SESSAO-OK")
    with pytest.raises(SigaaError, match="Radware"):
        await sigaa_client.get("/sigaa/bloqueio-radware")


async def test_s2_6_turnstile_vira_mensagem_clara(sigaa_client, fake_sigaa):
    await sigaa_client.set_cookie("SESSAO-OK")
    with pytest.raises(SigaaError, match="Turnstile"):
        await sigaa_client.get("/sigaa/bloqueio-turnstile")


async def test_s2_7_estado_jsf_invalido(sigaa_client, fake_sigaa):
    await sigaa_client.set_cookie("SESSAO-OK")
    with pytest.raises(SigaaError, match="Comportamento Inesperado"):
        await sigaa_client.get("/sigaa/erro-jsf")


async def test_s2_8_keepalive(sigaa_client, fake_sigaa):
    assert await sigaa_client.keepalive() is False  # sem cookie, nem tenta
    await sigaa_client.set_cookie("SESSAO-OK")
    assert await sigaa_client.keepalive() is True
    sigaa_client.jsessionid = "EXPIROU"
    assert await sigaa_client.keepalive() is False


async def test_s2_9_user_agent_identifica_o_cliente(sigaa_client, fake_sigaa):
    """O cliente se identifica honestamente; não finge ser navegador."""
    await sigaa_client.set_cookie("SESSAO-OK")
    assert all(ua and ua.startswith("sigaa-ifsc-mcp/") for _, _, ua in fake_sigaa.requests)


async def test_s2_10_ferramenta_traduz_sessao_expirada(sigaa_client, fake_sigaa):
    from sigaa_mcp import server

    sigaa_client.jsessionid = "EXPIROU"
    text = await server.perfil()
    assert "expirou" in text and "login_navegador" in text


async def test_s2_11_login_automatico_responde_na_hora(sigaa_client, fake_sigaa, monkeypatch):
    """Sessão expirada abre a janela em segundo plano; a ferramenta não espera o usuário."""
    import asyncio

    from sigaa_mcp import server

    liberar = asyncio.Event()

    async def usuario_lento():
        await liberar.wait()
        return "SESSAO-OK"

    monkeypatch.setattr(server, "AUTO_LOGIN", True)
    monkeypatch.setattr(server, "capture_jsessionid", usuario_lento)
    monkeypatch.setattr(server, "_login_task", None)
    sigaa_client.jsessionid = "EXPIROU"

    assert await asyncio.wait_for(server.perfil(), 5) == server.LOGIN_STARTED
    assert await server.perfil() == server.LOGIN_PENDING
    assert await server.status() == server.LOGIN_PENDING

    liberar.set()
    await asyncio.wait_for(server._login_task, 5)
    assert "FULANA DE TAL" in server._login_result
    assert "2026000001" in await server.perfil()


async def test_s2_12_moodle_nao_espera_a_trava_do_sigaa(sigaa_client, fake_moodle):
    import asyncio

    from sigaa_mcp import moodle_tools

    async with sigaa_client.lock:  # SIGAA ocupado (ex.: requisição lenta)
        text = await asyncio.wait_for(moodle_tools.moodle_status(), 5)
    assert text.startswith("Moodle OK")
