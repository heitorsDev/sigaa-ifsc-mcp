"""Login assistido: abre uma janela do navegador para o usuário logar e
captura o cookie JSESSIONID quando o portal do discente abre.

O navegador abre como um programa normal, sem automação: o usuário digita a
senha e resolve o CAPTCHA num navegador comum (um navegador controlado pelo
Playwright é recusado pelo Turnstile). Enquanto isso, este módulo só consulta
a lista de abas da porta de depuração local (sem se conectar às páginas).
Quando uma aba chega ao portal, ele se conecta, lê o cookie e fecha a janela.

Usa um perfil próprio e persistente, então o navegador pode lembrar a senha.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import socket
import subprocess
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

from .client import BASE_URL, HOST, STATE_DIR

LOGIN_URL = f"{BASE_URL}/sigaa/verTelaLogin.do"
TIMEOUT_S = int(os.environ.get("SIGAA_LOGIN_TIMEOUT", "300"))
# Caminho de um Chromium/Chrome/Edge (ex.: /usr/bin/chromium no Arch).
BROWSER_PATH = os.environ.get("SIGAA_BROWSER_PATH") or None
PROFILE_DIR = STATE_DIR / "browser-profile"
# Só para testes automatizados contra um servidor falso; o login real precisa da janela.
HEADLESS = os.environ.get("SIGAA_LOGIN_HEADLESS") == "1"

_CANDIDATES_WINDOWS = [
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
]
_CANDIDATES_UNIX = ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "microsoft-edge", "brave"]
_CANDIDATES_MAC = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]


def find_browser() -> str | None:
    """Um navegador baseado em Chromium instalado no sistema."""
    if BROWSER_PATH:
        return BROWSER_PATH
    if os.name == "nt":
        found = [os.path.expandvars(p) for p in _CANDIDATES_WINDOWS]
    else:
        found = _CANDIDATES_MAC + [shutil.which(n) or "" for n in _CANDIDATES_UNIX]
    return next((p for p in found if p and Path(p).is_file()), None)


async def _playwright_chromium() -> str | None:
    """Chromium baixado pelo Playwright (`sigaa-mcp install-browser`)."""
    async with async_playwright() as pw:
        path = pw.chromium.executable_path
    return path if path and Path(path).is_file() else None


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def _tab_urls(http: httpx.AsyncClient, port: int) -> list[str] | None:
    """URLs das abas, pela lista HTTP da porta de depuração. Não se conecta a
    nenhuma página. None se o navegador ainda não respondeu."""
    try:
        resp = await http.get(f"http://127.0.0.1:{port}/json/list")
        return [t.get("url", "") for t in resp.json() if t.get("type") == "page"]
    except (httpx.HTTPError, ValueError):
        return None


async def _read_cookie(port: int) -> str | None:
    async with async_playwright() as pw:
        browser = await pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
        try:
            # O SIGAA cria o cookie com Path=/sigaa; consultar só "/" não o devolve.
            for ctx in browser.contexts:
                for cookie in await ctx.cookies(f"{BASE_URL}/sigaa/portais/"):
                    if cookie["name"] == "JSESSIONID" and HOST in cookie.get("domain", HOST):
                        return cookie["value"]
            return None
        finally:
            try:
                session = await browser.new_browser_cdp_session()
                await session.send("Browser.close")
            except Exception:  # noqa: BLE001 - o navegador pode já ter fechado
                pass


async def capture_jsessionid() -> str | None:
    exe = find_browser() or await _playwright_chromium()
    if not exe:
        raise RuntimeError(
            "Nenhum navegador Chromium/Chrome/Edge encontrado. Instale um, defina "
            "SIGAA_BROWSER_PATH ou rode `sigaa-mcp install-browser`."
        )
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    port = _free_port()
    args = [
        exe,
        f"--user-data-dir={PROFILE_DIR}",
        f"--remote-debugging-port={port}",
        "--remote-allow-origins=http://127.0.0.1",
        "--no-first-run",
        "--no-default-browser-check",
        "--new-window",
    ]
    if HEADLESS:
        args.append("--headless=new")
    proc = subprocess.Popen(
        [*args, LOGIN_URL], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL
    )
    loop = asyncio.get_running_loop()
    deadline = loop.time() + TIMEOUT_S
    seen_tabs = False
    try:
        async with httpx.AsyncClient(timeout=3) as http:
            while loop.time() < deadline:
                urls = await _tab_urls(http, port)
                if urls is None:
                    if proc.poll() is not None:
                        # Saiu sem abrir a porta: outra janela com este perfil já
                        # estava aberta, ou o usuário fechou o navegador.
                        return None
                elif not urls and seen_tabs:
                    return None  # todas as abas fechadas
                else:
                    seen_tabs = seen_tabs or bool(urls)
                    # Vale qualquer aba que chegue ao portal (o usuário pode passar
                    # por avisos ou pela escolha de vínculo antes).
                    if any("/portais/" in u for u in urls):
                        return await _read_cookie(port)
                await asyncio.sleep(0.5)
        return None
    finally:
        if proc.poll() is None:
            try:
                await asyncio.to_thread(proc.wait, 5)
            except subprocess.TimeoutExpired:
                proc.terminate()
