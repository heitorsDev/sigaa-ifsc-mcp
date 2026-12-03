"""Login assistido: abre uma janela do navegador para o usuário logar e
captura o cookie JSESSIONID quando o portal do discente abre.

O usuário digita a senha e resolve o CAPTCHA; este módulo só espera e lê o
cookie. Usa um perfil próprio e persistente, então o navegador pode lembrar a
senha e os próximos logins ficam mais rápidos.
"""

from __future__ import annotations

import asyncio
import os

from playwright.async_api import async_playwright

from .client import BASE_URL, HOST, STATE_DIR

LOGIN_URL = f"{BASE_URL}/sigaa/verTelaLogin.do"
TIMEOUT_S = int(os.environ.get("SIGAA_LOGIN_TIMEOUT", "300"))
# Edge já vem no Windows; em outros sistemas usa o Chromium do Playwright.
CHANNEL = os.environ.get("SIGAA_BROWSER_CHANNEL", "msedge" if os.name == "nt" else "") or None
# Caminho de um Chromium/Chrome do sistema (ex.: /usr/bin/chromium no Arch).
BROWSER_PATH = os.environ.get("SIGAA_BROWSER_PATH") or None
PROFILE_DIR = STATE_DIR / "browser-profile"
# Só para testes automatizados contra um servidor falso; o login real precisa da janela.
HEADLESS = os.environ.get("SIGAA_LOGIN_HEADLESS") == "1"


async def capture_jsessionid() -> str | None:
    async with async_playwright() as pw:
        ctx = await pw.chromium.launch_persistent_context(
            str(PROFILE_DIR),
            headless=HEADLESS,
            channel=None if BROWSER_PATH else CHANNEL,
            executable_path=BROWSER_PATH,
            locale="pt-BR",
        )
        try:
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()
            await page.goto(LOGIN_URL)
            loop = asyncio.get_running_loop()
            deadline = loop.time() + TIMEOUT_S
            # O usuário pode abrir outras abas ou passar por telas intermediárias
            # (avisos, escolha de vínculo); vale qualquer aba que chegue ao portal.
            while not any("/portais/" in p.url for p in ctx.pages):
                if not ctx.pages or loop.time() > deadline:
                    return None
                await asyncio.sleep(0.5)
            # O SIGAA cria o cookie com Path=/sigaa; consultar só BASE_URL ("/")
            # não o devolve.
            for cookie in await ctx.cookies(f"{BASE_URL}/sigaa/portais/"):
                if cookie["name"] == "JSESSIONID" and HOST in cookie.get("domain", HOST):
                    return cookie["value"]
            return None
        finally:
            await ctx.close()
